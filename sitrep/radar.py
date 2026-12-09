"""Weather radar for the map: NOAA's mosaic for the US, RainViewer's
elsewhere.

Asked for only while a display has the radar switched on: the page asks
this unit, and this unit asks outside, so a display needs nothing but the
unit, and several displays share one picture.

NOAA's nowCOAST (nowcoast.noaa.gov) serves the National Weather Service's
base reflectivity mosaic, rain and snow now, a new picture about every
four minutes, for five regions: the lower 48, Alaska, Hawaii, the
Caribbean and Guam. Public domain (weather.gov/disclaimer). A region is
asked for whole, in Web Mercator, the map's own projection, so it lays
straight onto the map and the request names the region and nothing else:
where the station is never goes with it. The region's capabilities say
when its newest picture was made, and a picture already held is not asked
for again. This is ELMER's radar (radar.py there), drawn on a Leaflet map.

RainViewer (rainviewer.com) composites the world's national radars into
map tiles, free for personal and educational use with credit to RainViewer,
to zoom 7, a picture every ten minutes, at most 100 requests a minute from
one address. Tiles are asked for as the map shows them, so RainViewer sees
the area being viewed, as a tile server does. They are kept here for the
ten minutes a picture lasts, and asked for no faster than 90 a minute.

For the lower 48 the page also paints the radar by what is falling
(Scott, 2026-12-09): rain in greens, yellows and reds, snow in blues, as
most people expect a radar to look. The type is the NWS's Multi-Radar
Multi-Sensor (MRMS) surface precipitation type, a 1 km picture every two
minutes from opengeo.ncep.noaa.gov, the server behind radar.weather.gov.
It is asked for with the lower 48's reflectivity, for the same box at the
same size, so the two line up pixel for pixel, at the time nearest the
reflectivity's and no more than TYPE_WITHIN_S from it; otherwise the
reflectivity is shown as it comes. Its colors were read against airport
reports (tools/ptype_check.py, DESIGN.md): grey is snow, dark blue rain,
cyan rain too, and red hail. MRMS says rain, snow or hail; it does not
say freezing rain or sleet.

What the map draws from either is SITREP's drawing, not an official
product. A fetch that fails keeps the last picture, with its time, and
leaves a line in the log; after a failure the same thing is not asked for
again for two minutes.
"""

import json
import logging
import math
import re
import threading
import time
from collections import OrderedDict, deque
from datetime import datetime

from . import fetch

log = logging.getLogger("sitrep.radar")

NOAA_BASE = "https://nowcoast.noaa.gov/geoserver/weather_radar/{layer}/ows"
NOAA_CAPS = NOAA_BASE + "?service=WMS&version=1.3.0&request=GetCapabilities"
NOAA_MAP = (NOAA_BASE + "?service=WMS&version=1.3.0&request=GetMap&layers={layer}&styles="
            "&crs=EPSG:3857&bbox={x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}&width={width}&height={height}"
            "&format=image/png&transparent=true&time={time}")
TYPE_BASE = "https://opengeo.ncep.noaa.gov/geoserver/conus/{layer}/ows"
TYPE_CAPS = TYPE_BASE + "?service=WMS&version=1.3.0&request=GetCapabilities"
TYPE_MAP = (TYPE_BASE + "?service=WMS&version=1.3.0&request=GetMap&layers={layer}&styles="
            "&crs=EPSG:3857&bbox={x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}&width={width}&height={height}"
            "&format=image/png&transparent=true&time={time}")
TYPE_WITHIN_S = 300     # a type picture this far from the reflectivity's time, or nearer
WORLD_MAPS = "https://api.rainviewer.com/public/weather-maps.json"
# {host}{path}/{size}/{z}/{x}/{y}/{color}/{smooth}_{snow}.png; color 2,
# Universal Blue, is the only scheme RainViewer still serves.
WORLD_TILE = "{host}{path}/256/{z}/{x}/{y}/2/1_1.png"
WORLD_MAX_ZOOM = 7

# Each region as nowCOAST bounds it, west, east, south, north (its
# capabilities, read 2026-12-01 for ELMER), and the width it is asked for,
# about a pixel every 2 km; the height follows from the projection.
REGIONS = (
    {"key": "conus", "name": "the lower 48", "layer": "conus_base_reflectivity_mosaic",
     "box": (-130.0, -60.0, 20.0, 55.0), "width": 4000, "types": "conus_pcpn_typ"},
    {"key": "alaska", "name": "Alaska", "layer": "alaska_base_reflectivity_mosaic",
     "box": (-176.0, -126.0, 50.0, 72.0), "width": 2600},
    {"key": "hawaii", "name": "Hawaii", "layer": "hawaii_base_reflectivity_mosaic",
     "box": (-164.0, -151.0, 15.0, 26.0), "width": 1300},
    {"key": "caribbean", "name": "the Caribbean", "layer": "caribbean_base_reflectivity_mosaic",
     "box": (-90.0, -60.0, 10.0, 25.0), "width": 1600},
    {"key": "guam", "name": "Guam", "layer": "guam_base_reflectivity_mosaic",
     "box": (140.0, 150.0, 9.0, 18.0), "width": 1000},
)
BY_KEY = {r["key"]: r for r in REGIONS}

FRESH_S = 300           # a picture younger than this is not asked about again
RETRY_S = 120           # after a failure, no sooner than this
WORLD_PER_MIN = 90      # under RainViewer's 100 a minute from one address
TILES_KEPT = 400        # about 5 MB of mostly empty tiles
R = 6378137.0           # the sphere Web Mercator is drawn on


def mercator(lon, lat):
    """Web Mercator (EPSG:3857) meters for a longitude and latitude."""
    lat = max(-85.0511, min(85.0511, lat))
    return (math.radians(lon) * R,
            math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * R)


def region_request(region, when, types=False):
    """The GetMap URL for a whole region at a time, and its size: its
    reflectivity from nowCOAST, or with types, its precipitation type from
    MRMS, for the same box at the same size."""
    w, e, s, n = region["box"]
    x0, y0 = mercator(w, s)
    x1, y1 = mercator(e, n)
    width = region["width"]
    height = round(width * (y1 - y0) / (x1 - x0))
    url = (TYPE_MAP if types else NOAA_MAP).format(
        layer=region["types"] if types else region["layer"], x0=x0, y0=y0, x1=x1, y1=y1,
        width=width, height=height, time=when)
    return url, (width, height)


def _when(text):
    """An ISO 8601 time as seconds, or None."""
    try:
        return datetime.fromisoformat(text.strip().replace("Z", "+00:00")).timestamp()
    except (ValueError, AttributeError):
        return None


def nearest_time(capabilities, when, within=TYPE_WITHIN_S):
    """Of the times in a layer's capabilities, the one nearest `when`, as
    the capabilities write it, if it is within `within` seconds; else None."""
    target = _when(when)
    if target is None:
        return None
    best = None
    for body in re.findall(r"<Dimension\b[^>]*\bname=\"time\"[^>]*>([^<]*)</Dimension>", capabilities or ""):
        for t in body.split(","):
            s = _when(t)
            if s is not None and abs(s - target) <= within and (best is None or abs(s - target) < best[0]):
                best = (abs(s - target), t.strip())
    return best[1] if best else None


def latest_time(capabilities):
    """When the newest picture was made: the time dimension's default in
    the layer's capabilities, as nowCOAST gives it. None if not there."""
    for tag in re.findall(r"<Dimension\b[^>]*>", capabilities or ""):
        if re.search(r'\bname="time"', tag):
            m = re.search(r'\bdefault="([^"]+)"', tag)
            if m:
                return m.group(1)
    return None


def newest_world(maps):
    """The newest past picture in RainViewer's weather-maps.json, as
    (host, path, time), or None."""
    try:
        past = maps["radar"]["past"]
        host = maps["host"]
    except (KeyError, TypeError):
        return None
    good = [p for p in past if isinstance(p, dict) and isinstance(p.get("path"), str)
            and re.fullmatch(r"/v2/radar/[A-Za-z0-9]+", p["path"])
            and isinstance(p.get("time"), (int, float))]
    if not good or not isinstance(host, str) or not re.fullmatch(r"https://[a-z0-9.-]+", host):
        return None
    p = max(good, key=lambda p: p["time"])
    return host, p["path"], p["time"]


class Refused(Exception):
    """A request this unit will not pass on: not a region, a tile outside
    the world or past RainViewer's zoom."""


class Unavailable(Exception):
    """Nothing to show yet: the fetch failed and nothing is held."""


class Radar:
    def __init__(self, getter=None, clock=None):
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        self._lock = threading.Lock()
        # region key -> {"time", "png", "checked", "tried", "error"}, and
        # for the lower 48 "type_time", "type_png", "type_error"
        self._noaa = {}
        self._noaa_locks = {}
        self._world = {"maps": None, "checked": 0.0, "tried": 0.0, "error": None}
        self._tiles = OrderedDict()     # (path, z, x, y) -> png
        self._asked = deque()           # when each recent tile fetch went out
        self._throttled_logged = 0.0

    # --- NOAA ---

    def noaa_png(self, key):
        """The region's newest picture, as PNG bytes, asking nowCOAST only
        when the one held is more than five minutes old and a newer one
        has been made."""
        region = BY_KEY.get(key)
        if region is None:
            raise Refused("no radar region %r" % key)
        # A lock of its own a region, so a slow nowCOAST holds up neither
        # the world's tiles nor another region.
        with self._lock:
            lock = self._noaa_locks.setdefault(key, threading.Lock())
        with lock:
            held = self._noaa.setdefault(key, {"time": None, "png": None, "checked": 0.0,
                                               "tried": 0.0, "error": None})
            now = self.clock()
            if now - held["checked"] >= FRESH_S and now - held["tried"] >= RETRY_S:
                held["tried"] = now
                try:
                    caps = self.getter(NOAA_CAPS.format(layer=region["layer"])).decode("utf-8", "replace")
                    when = latest_time(caps)
                    if when is None:
                        raise fetch.FetchError("no time in nowCOAST's capabilities for %s" % key)
                    if when != held["time"] or held["png"] is None:
                        url, _ = region_request(region, when)
                        png = self.getter(url)
                        if not png.startswith(b"\x89PNG"):
                            raise fetch.FetchError("nowCOAST sent something other than a picture"
                                                   " for %s" % key)
                        held.update(time=when, png=png, type_time=None, type_png=None)
                        if region.get("types"):
                            self._types(region, held)
                    held.update(checked=now, error=None)
                except fetch.FetchError as e:
                    held["error"] = str(e)
                    log.warning("radar: %s; %s", e, "keeping the picture of %s" % held["time"]
                                if held["png"] else "no picture yet")
            if held["png"] is None:
                raise Unavailable(held["error"] or "no picture yet")
            return held["png"]

    def _types(self, region, held):
        """The precipitation type picture to go with the reflectivity just
        fetched, or none: a failure here costs the colors, not the radar."""
        try:
            caps = self.getter(TYPE_CAPS.format(layer=region["types"])).decode("utf-8", "replace")
            when = nearest_time(caps, held["time"])
            if when is None:
                raise fetch.FetchError("no precipitation type within %d minutes of %s"
                                       % (TYPE_WITHIN_S // 60, held["time"]))
            png = self.getter(region_request(region, when, types=True)[0])
            if not png.startswith(b"\x89PNG"):
                raise fetch.FetchError("MRMS sent something other than a picture")
            held.update(type_time=when, type_png=png, type_error=None)
        except fetch.FetchError as e:
            held["type_error"] = str(e)
            log.warning("radar: precipitation type for %s: %s; the radar shown as it comes",
                        region["key"], e)

    def noaa_type_png(self, key):
        """The precipitation type picture that goes with the region's
        reflectivity held now, as PNG bytes."""
        region = BY_KEY.get(key)
        if region is None or not region.get("types"):
            raise Refused("no precipitation type for %r" % key)
        with self._lock:
            lock = self._noaa_locks.setdefault(key, threading.Lock())
        with lock:
            held = self._noaa.get(key) or {}
            if not held.get("type_png"):
                raise Unavailable(held.get("type_error") or "no precipitation type yet")
            return held["type_png"]

    # --- RainViewer ---

    def _world_maps(self):
        """RainViewer's newest picture (host, path, time), asked for again
        after five minutes. Called with the lock held."""
        w = self._world
        now = self.clock()
        if now - w["checked"] >= FRESH_S and now - w["tried"] >= RETRY_S:
            w["tried"] = now
            try:
                newest = newest_world(json.loads(self.getter(WORLD_MAPS)))
                if newest is None:
                    raise fetch.FetchError("RainViewer's list of pictures has none in it")
                w.update(maps=newest, checked=now, error=None)
            except (fetch.FetchError, ValueError) as e:
                w["error"] = str(e)
                log.warning("radar: RainViewer: %s", e)
        return w["maps"]

    def world_tile(self, z, x, y):
        """A RainViewer tile of the newest picture, as PNG bytes."""
        if not (0 <= z <= WORLD_MAX_ZOOM and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
            raise Refused("no tile %d/%d/%d" % (z, x, y))
        with self._lock:
            maps = self._world_maps()
            if maps is None:
                raise Unavailable(self._world["error"] or "no picture yet")
            host, path, _ = maps
            key = (path, z, x, y)
            if key in self._tiles:
                self._tiles.move_to_end(key)
                return self._tiles[key]
            now = self.clock()
            while self._asked and now - self._asked[0] >= 60:
                self._asked.popleft()
            if len(self._asked) >= WORLD_PER_MIN:
                if now - self._throttled_logged >= 60:
                    self._throttled_logged = now
                    log.info("radar: holding RainViewer tiles to %d a minute", WORLD_PER_MIN)
                raise Unavailable("asked for %d tiles this minute" % WORLD_PER_MIN)
            self._asked.append(now)
        # Outside the lock: a slow tile does not hold up the others.
        try:
            png = self.getter(WORLD_TILE.format(host=host, path=path, z=z, x=x, y=y))
        except fetch.FetchError as e:
            log.warning("radar: RainViewer tile: %s", e)
            raise Unavailable(str(e)) from None
        with self._lock:
            self._tiles[key] = png
            while len(self._tiles) > TILES_KEPT:
                self._tiles.popitem(last=False)
        return png

    # --- for the page ---

    def status(self):
        """What the page needs to draw the radar and say how old it is.
        Asks RainViewer for its list of pictures if that is old; NOAA's
        regions are asked for only when the page shows one."""
        with self._lock:
            maps = self._world_maps()
            regions = []
            for r in REGIONS:
                held = self._noaa.get(r["key"], {})
                regions.append({"key": r["key"], "name": r["name"], "box": list(r["box"]),
                                "time": held.get("time"), "error": held.get("error"),
                                "type_time": held.get("type_time")})
            return {
                "available": True,
                "noaa": regions,
                "world": {"time": maps[2] if maps else None, "error": self._world["error"],
                          "max_zoom": WORLD_MAX_ZOOM},
            }
