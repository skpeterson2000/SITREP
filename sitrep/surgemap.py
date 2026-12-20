"""The Hurricane Center's Potential Storm Surge Flooding Map, for the
coast a display is looking at (Scott, 2026-12-20: "add the potential
storm surge flooding map").

It is NHC's picture of where the surge could put water on normally dry
ground and how deep, block by block: above ground more than 1 foot,
more than 3, more than 6, more than 9, at 30 m a cell. NHC draws it for
a storm that threatens a US coast, and the list of storms says when a
storm has one (sources/nhc.py). It is the
reasonable worst case, the depth that has a 1 in 10 chance of being
exceeded there, not the forecast of what will happen, and the page says
so. The areas a tide covers on an ordinary day (the intertidal zone and
the estuarine wetlands) are gray, and so are leveed areas, where NHC
draws no depth.

NHC offers the map to download whole: a GeoTIFF of the coast, 40 to 55
MB an advisory, four advisories a day. A unit on a phone's data cannot
have that, and a unit has no use for the coast nobody is looking at. So
it is asked for as the radar's world tiles are: the page asks this unit
for the 256-pixel tiles its map shows, and this unit asks NOAA's map
service for the picture of each tile's box,

    mapservices.weather.noaa.gov/tropical/.../NHC_tropical_weather/MapServer

the host the temperature map already comes from (overlays.py). A tile is a few
hundred bytes of sea or a few KB of coast. Nothing is asked for until a
display zooms in on a coast whose storm has a map; a request names the
tile's box and a layer and nothing else, so NOAA learns which coast is
being looked at and never where the station is.

The service keeps a set of layers for each of NHC's bins, "AT1" to
"AT5" in the Atlantic, "EP1" to "EP5", "CP1" to "CP5": the bin a storm
is filed under is in the list (binNumber). The picture with the
intertidal mask is the layer named "Image_TMask_AT4"; its number is
looked up from the service's own list of layers, once a day, never
assumed.

A tile is kept while its advisory stands (the page names the advisory
in the address). A fetch that fails leaves a line in the log and the
tile undrawn; the page asks again when the map next moves. No more than
PER_MIN tiles are asked of NOAA in a minute. Standard library only.

Nothing was active on 2026-12-20, when this was written: the service's
layers were there and answered with an empty picture. The colors and
the classes are from the service's legend and from the archived GeoTIFF
of Milton's advisory 12, which is what the demo's tiles are cut from
(tools/surgemapdemo.py).
"""

import json
import logging
import math
import re
import threading
from collections import OrderedDict, deque

from . import fetch

log = logging.getLogger("sitrep.surgemap")

SERVICE = "https://mapservices.weather.noaa.gov/tropical/rest/services/tropical/NHC_tropical_weather/MapServer"
LAYERS = SERVICE + "?f=json"
EXPORT = (SERVICE + "/export?bbox={w:.2f},{s:.2f},{e:.2f},{n:.2f}&bboxSR=3857&imageSR=3857&size=256,256"
          "&format=png32&transparent=true&layers=show:{layer}&f=image")
BIN = re.compile(r"^(AT|EP|CP)[1-5]$")
LAYER_NAME = "Image_TMask_%s"
# Below 8 a tile is a state wide and the map's 30 m cells are lost in it;
# the page draws the coast's own lines there. Past 13 the page stretches
# the tiles it has.
MIN_ZOOM, MAX_ZOOM = 8, 13
PER_MIN = 240
TILES_KEPT = 600
LAYERS_FOR_S = 24 * 3600
RETRY_S = 120
R = 6378137.0
PNG = b"\x89PNG\r\n\x1a\n"
# The key, as the service's legend has it: what is drawn, and its color.
KEY = [
    {"label": "more than 9 ft above ground", "color": "#ff0000"},
    {"label": "more than 6 ft", "color": "#ffaa00"},
    {"label": "more than 3 ft", "color": "#ffff00"},
    {"label": "more than 1 ft", "color": "#0070ff"},
    {"label": "tidal wetland or leveed area: no depth drawn", "color": "#9c9c9c"},
]
SAYS = ("NHC's reasonable worst case: water this deep has about a 1 in 10 chance of being exceeded here. "
        "Always follow your local officials' evacuation orders, whatever this map shows.")


class Refused(Exception):
    """Not a tile this unit will ask for."""


class Unavailable(Exception):
    """The tile could not be had just now."""


def tile_box(z, x, y):
    """A tile's box in Web Mercator meters: west, south, east, north."""
    span = 2 * math.pi * R / 2 ** z
    west = -math.pi * R + x * span
    north = math.pi * R - y * span
    return west, north - span, west + span, north


def layer_ids(body):
    """{bin: layer number} of the flooding picture with its tidal mask,
    from the map service's description of itself."""
    data = json.loads(body)
    out = {}
    for layer in data.get("layers") or []:
        m = re.fullmatch(r"Image_TMask_((?:AT|EP|CP)[1-5])", str(layer.get("name") or ""))
        if m and isinstance(layer.get("id"), int):
            out[m.group(1)] = layer["id"]
    return out


class SurgeMap:
    """The flooding map's tiles, asked of NOAA only when a page asks.

    current is a callable giving {bin: which advisory's} for the storms
    that have a map now; a tile of any other bin is refused, so nothing
    is asked of NOAA for a storm that has none."""

    def __init__(self, current, getter=None, clock=None, max_zoom=MAX_ZOOM):
        import time
        self.current = current
        # The deepest zoom asked for; the page stretches that zoom's tiles
        # past it. The demo's saved tiles stop sooner than NOAA's.
        self.max_zoom = min(MAX_ZOOM, int(max_zoom))
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        self._lock = threading.Lock()
        self._layers = {"ids": None, "checked": 0.0, "tried": 0.0, "error": None}
        self._tiles = OrderedDict()
        self._asked = deque()
        self._throttled_logged = 0.0

    def _ids(self):
        """The layer numbers, looked up once a day. Called with the lock
        held; a lookup that fails is not tried again for two minutes."""
        s = self._layers
        now = self.clock()
        fresh = s["ids"] is not None and now - s["checked"] < LAYERS_FOR_S
        if not fresh and now - s["tried"] >= RETRY_S:
            s["tried"] = now
            try:
                ids = layer_ids(self.getter(LAYERS))
                if not ids:
                    raise ValueError("no flooding layers in its list")
                s.update(ids=ids, checked=now, error=None)
            except (fetch.FetchError, ValueError, AttributeError, TypeError) as e:
                s["error"] = str(e)
                log.warning("surge map: NOAA's map service did not list its layers: %s (%s)", e,
                            "using yesterday's" if s["ids"] else "no flooding map until it does")
        return s["ids"]

    def tile(self, bin_, z, x, y):
        """A tile of the flooding map of the storm in a bin, as PNG."""
        bin_ = str(bin_).upper()
        if not BIN.match(bin_) or not (MIN_ZOOM <= z <= self.max_zoom and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
            raise Refused("no tile %s/%d/%d/%d" % (bin_, z, x, y))
        which = (self.current() or {}).get(bin_)
        if not which:
            raise Refused("no storm in %s has a flooding map" % bin_)
        with self._lock:
            key = (bin_, which, z, x, y)
            if key in self._tiles:
                self._tiles.move_to_end(key)
                return self._tiles[key]
            ids = self._ids()
            if not ids or bin_ not in ids:
                raise Unavailable(self._layers["error"] or "NOAA's map service lists no layer for %s" % bin_)
            now = self.clock()
            while self._asked and now - self._asked[0] >= 60:
                self._asked.popleft()
            if len(self._asked) >= PER_MIN:
                if now - self._throttled_logged >= 60:
                    self._throttled_logged = now
                    log.info("surge map: holding NOAA's tiles to %d a minute", PER_MIN)
                raise Unavailable("asked for %d tiles this minute" % PER_MIN)
            self._asked.append(now)
            layer = ids[bin_]
        w, s, e, n = tile_box(z, x, y)
        # Outside the lock: a slow tile does not hold up the others.
        try:
            png = self.getter(EXPORT.format(w=w, s=s, e=e, n=n, layer=layer))
            if not png.startswith(PNG):
                raise fetch.FetchError("not a picture: %r" % png[:60])
        except fetch.FetchError as e:
            log.warning("surge map: tile %s %d/%d/%d: %s", bin_, z, x, y, e)
            raise Unavailable(str(e)) from None
        with self._lock:
            self._tiles[key] = png
            while len(self._tiles) > TILES_KEPT:
                self._tiles.popitem(last=False)
        return png

    def status(self):
        """For the page: which bins have a map now, the zooms, the key."""
        with self._lock:
            error = self._layers["error"]
        return {"available": True, "bins": dict(self.current() or {}), "min_zoom": MIN_ZOOM,
                "max_zoom": self.max_zoom, "key": KEY, "says": SAYS, "error": error}
