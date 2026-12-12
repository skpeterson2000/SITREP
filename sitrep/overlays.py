"""Clouds and temperature over the lower 48, for the map (Scott,
2026-12-12: "a temperature map that shows a visual overlay of temperature
variations, a cloud cover map that shows the clouds and types as an
overlay").

Asked for only while a display shows one, like the radar: the page asks
this unit, and this unit asks outside, so several displays share one
picture. Each is asked for whole, the same box at the same size, in Web
Mercator, the map's own projection, so the two lay straight onto the map
and line up pixel for pixel, and a request names the box and nothing
else: where the station is never goes with it. Public domain, both
(weather.gov/disclaimer).

- Clouds: GOES-East and GOES-West's longwave infrared (band 14,
  11.2 um) from NOAA nowCOAST, a picture every five minutes, the same
  service as the radar. Infrared sees the clouds by night as well as by
  day: the colder a cloud's top, the higher the cloud. nowCOAST draws it
  white for cold, black for warm; it is asked for as JPEG, about 200 KB
  where PNG is over 1 MB, since the page reads its grey levels and has no
  use for nowCOAST's transparency. nowCOAST's composite reaches 50.5 N,
  the box's north edge.
- Temperature: the National Digital Forecast Database's air temperature,
  2.5 km, from the NWS's map service (mapservices.weather.noaa.gov), the
  forecast hour nearest now from the newest forecast, drawn in the NWS's
  own colors, a degree Fahrenheit a step. It is a forecast, never a
  measurement, and the page says so.

The page paints the clouds from the two together (app.js, DESIGN.md):
a pixel is cloud where the infrared is colder than the air there by a
margin, so snow-covered ground on a winter night, as cold as a low cloud,
is not drawn as one.

A fetch that fails keeps the last picture, with its time, and leaves a
line in the log; after a failure the same thing is not asked for again for
two minutes. Standard library only.
"""

import json
import logging
import threading
import time
import urllib.parse

from . import fetch
from .radar import latest_time, mercator

log = logging.getLogger("sitrep.overlays")

# West, east, south, north: the lower 48 to the top of nowCOAST's GOES
# composite (its capabilities, read 2026-12-12), and the width asked for,
# about a pixel every 3.5 km, near GOES's 2 km and NDFD's 2.5 km at the
# zooms a Regional view uses. The height follows from the projection.
BOX = (-130.0, -60.0, 20.0, 50.5)
WIDTH = 2000

CLOUDS_LAYER = "goes_longwave_imagery"
CLOUDS_BASE = "https://nowcoast.noaa.gov/geoserver/satellite/{layer}/ows"
CLOUDS_CAPS = CLOUDS_BASE + "?service=WMS&version=1.3.0&request=GetCapabilities"
CLOUDS_MAP = (CLOUDS_BASE + "?service=WMS&version=1.3.0&request=GetMap&layers={layer}&styles="
              "&crs=EPSG:3857&bbox={x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}&width={width}&height={height}"
              "&format=image/jpeg&bgcolor=0x000000&time={time}")

TEMP_SERVICE = "https://mapservices.weather.noaa.gov/raster/rest/services/NDFD/NDFD_temp/MapServer"
# The service's 0 to 24 hour mosaic: its footprints (3) say which hours
# the newest forecast holds; its image (4) is drawn for one of them.
TEMP_HOURS = (TEMP_SERVICE + "/3/query?where=1%3D1&outFields=name,idp_validtime,idp_issueddate"
              "&returnGeometry=false&f=json")
TEMP_MAP = (TEMP_SERVICE + "/export?bbox={x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}&bboxSR=3857&imageSR=3857"
            "&size={width},{height}&format=png32&transparent=true&layers=show:4"
            "&time={ms},{ms}&f=image")

KINDS = ("clouds", "temperature")
FRESH_S = {"clouds": 300, "temperature": 1800}   # a picture younger is not asked about again
RETRY_S = 120           # after a failure, no sooner than this
CREDIT = {"clouds": "Clouds: GOES-East and West infrared, from NOAA nowCOAST",
          "temperature": "Temperature: NWS National Digital Forecast Database"}


def size():
    """The width and height every picture is asked for at."""
    w, e, s, n = BOX
    x0, y0 = mercator(w, s)
    x1, y1 = mercator(e, n)
    return WIDTH, round(WIDTH * (y1 - y0) / (x1 - x0))


def request(kind, when):
    """The URL for the whole box: clouds at nowCOAST's time `when` (as its
    capabilities write it), temperature at the valid time `when` (ms)."""
    w, e, s, n = BOX
    x0, y0 = mercator(w, s)
    x1, y1 = mercator(e, n)
    width, height = size()
    if kind == "clouds":
        return CLOUDS_MAP.format(layer=CLOUDS_LAYER, x0=x0, y0=y0, x1=x1, y1=y1,
                                 width=width, height=height, time=urllib.parse.quote(when, safe=":-."))
    return TEMP_MAP.format(x0=x0, y0=y0, x1=x1, y1=y1, width=width, height=height, ms=int(when))


def nearest_hour(answer, now):
    """Of the hours the newest forecast holds (the footprints' query),
    the one valid nearest `now` (seconds), as (valid ms, issued ms); None
    if it holds none."""
    try:
        feats = answer["features"]
    except (KeyError, TypeError):
        return None
    best = None
    for f in feats if isinstance(feats, list) else []:
        a = f.get("attributes") if isinstance(f, dict) else None
        if not isinstance(a, dict):
            continue
        valid, issued = a.get("idp_validtime"), a.get("idp_issueddate")
        if isinstance(valid, bool) or not isinstance(valid, (int, float)):
            continue
        if isinstance(issued, bool) or not isinstance(issued, (int, float)):
            issued = None
        d = abs(valid / 1000.0 - now)
        if best is None or d < best[0]:
            best = (d, int(valid), int(issued) if issued is not None else None)
    return best[1:] if best else None


def iso(ms):
    """Milliseconds since 1970 as an ISO 8601 time in UTC."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000.0))


class Refused(Exception):
    """Not a picture this unit serves."""


class Unavailable(Exception):
    """Nothing to show yet: the fetch failed and nothing is held."""


class Overlays:
    def __init__(self, getter=None, clock=None):
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        # kind -> {"time", "issued", "data", "checked", "tried", "error"}
        self._held = {k: {"time": None, "issued": None, "data": None, "checked": 0.0,
                          "tried": 0.0, "error": None} for k in KINDS}
        self._locks = {k: threading.Lock() for k in KINDS}

    def picture(self, kind):
        """The newest picture of `kind` as bytes, and its content type,
        asking outside only when the one held is old and a newer one has
        been made."""
        if kind not in KINDS:
            raise Refused("no overlay %r" % kind)
        with self._locks[kind]:
            held = self._held[kind]
            now = self.clock()
            if now - held["checked"] >= FRESH_S[kind] and now - held["tried"] >= RETRY_S:
                held["tried"] = now
                try:
                    (self._clouds if kind == "clouds" else self._temperature)(held, now)
                    held.update(checked=now, error=None)
                except (fetch.FetchError, ValueError) as e:
                    held["error"] = str(e)
                    log.warning("%s: %s; %s", kind, e, "keeping the picture of %s" % held["time"]
                                if held["data"] else "no picture yet")
            if held["data"] is None:
                raise Unavailable(held["error"] or "no picture yet")
            return held["data"], ("image/jpeg" if kind == "clouds" else "image/png")

    def _clouds(self, held, now):
        caps = self.getter(CLOUDS_CAPS.format(layer=CLOUDS_LAYER)).decode("utf-8", "replace")
        when = latest_time(caps)
        if when is None:
            raise fetch.FetchError("no time in nowCOAST's capabilities for the clouds")
        if when != held["time"] or held["data"] is None:
            jpg = self.getter(request("clouds", when))
            if not jpg.startswith(b"\xff\xd8"):
                raise fetch.FetchError("nowCOAST sent something other than a picture of the clouds")
            held.update(time=when, data=jpg)

    def _temperature(self, held, now):
        answer = json.loads(self.getter(TEMP_HOURS))
        if isinstance(answer, dict) and answer.get("error"):
            raise fetch.FetchError("the NWS map service: %s" % (answer["error"].get("message")
                                                                 if isinstance(answer["error"], dict)
                                                                 else answer["error"]))
        hour = nearest_hour(answer, now)
        if hour is None:
            raise fetch.FetchError("the NWS map service lists no forecast hours")
        valid, issued = hour
        issued = iso(issued) if issued else None
        if iso(valid) != held["time"] or issued != held["issued"] or held["data"] is None:
            png = self.getter(request("temperature", valid))
            if not png.startswith(b"\x89PNG"):
                raise fetch.FetchError("the NWS map service sent something other than a picture"
                                       " of the temperature")
            held.update(time=iso(valid), issued=issued, data=png)

    def status(self):
        """What the page needs: the box and size every picture is drawn
        for, and each picture's time. Asks nothing outside."""
        width, height = size()
        out = {"available": True, "box": list(BOX), "size": [width, height]}
        for k in KINDS:
            held = self._held[k]
            out[k] = {"time": held["time"], "issued": held["issued"], "error": held["error"],
                      "credit": CREDIT[k]}
        return out
