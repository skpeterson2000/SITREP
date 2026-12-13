"""Clouds, temperature and wind for the map (Scott, 2026-12-12: "a
temperature map that shows a visual overlay of temperature variations, a
cloud cover map that shows the clouds and types as an overlay"; and
2026-12-13: "The maps should include a wind map, and is no temperature
data available for Canada, or do they really exist in a vacuum?").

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

- Beyond the US: the NWS's forecast covers the US only, so the rest of
  the box (Canada, Mexico, the sea) is filled from Environment and
  Climate Change Canada's Regional Deterministic Prediction System, its
  air temperature 2 m above the ground, the hour nearest now. It comes
  from MSC GeoMet's coverage service as numbers, not a picture: a TIFF of
  32-bit floats in degrees C on a 0.2 degree grid, about 280 KB. GeoMet
  draws its pictures only in its own colors, which step 5 C; the page
  paints the numbers in the NWS's colors, so the map has one key.
- Wind: the same model's wind 10 m above the ground, speed (m/s) and the
  direction it blows from (degrees true), two such grids. They are turned
  into the wind's east and north parts here, so the page can blend
  between grid points without the direction wrapping at north, and the
  page draws its own arrows, sharp at any zoom, in the display's units.

The two grids go to the page as JSON, each value a 16-bit whole number
of tenths, in base64: about 100 KB each. Environment Canada's data is
under the Open Government Licence - Canada, and the map says so.

The page paints the clouds from the two together (app.js, DESIGN.md):
a pixel is cloud where the infrared is colder than the air there by a
margin, so snow-covered ground on a winter night, as cold as a low cloud,
is not drawn as one.

A fetch that fails keeps the last picture, with its time, and leaves a
line in the log; after a failure the same thing is not asked for again for
two minutes. Standard library only.
"""

import base64
import calendar
import json
import logging
import math
import re
import struct
import threading
import time
import urllib.parse
from array import array

from . import fetch
from .radar import latest_time, mercator

log = logging.getLogger("sitrep.overlays")

# West, east, south, north: the lower 48 and southern Canada to 60 N,
# and the width asked for, about a pixel every 3.5 km, near GOES's 2 km
# and NDFD's 2.5 km at the zooms a Regional view uses. The height follows
# from the projection. nowCOAST's GOES composite stops at 50.5 N (its
# capabilities, read 2026-12-12), so the clouds' picture is black, warm
# ground, and drawn as no cloud, north of that.
BOX = (-130.0, -60.0, 20.0, 60.0)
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

# Environment Canada's RDPS, as numbers on a grid over the same box.
GRID_URL = ("https://geo.weather.gc.ca/geomet?service=WCS&version=2.0.1&request=GetCoverage"
            "&coverageid={coverage}&subset=lat({s:g},{n:g})&subset=long({w:g},{e:g})&time={time}"
            "&scalesize=long({cols}),lat({rows})&format=image/tiff")
GRID_STEP = 0.2         # degrees: about 15 by 22 km at 46 N; RDPS's own is 10 km
GRID_TEMP = "RDPS_10km_AirTemp_2m"
GRID_SPEED = "RDPS_10km_WindSpeed_10m"
GRID_DIR = "RDPS_10km_WindDir_10m"
MISSING = -32768        # a grid value the model does not have

KINDS = ("clouds", "temperature", "canada", "wind")
FRESH_S = {"clouds": 300, "temperature": 1800, "canada": 1800, "wind": 1800}  # younger is not asked about again
RETRY_S = 120           # after a failure, no sooner than this
OGL = "Contains information licensed under the Open Government Licence \u2013 Canada"
CREDIT = {"clouds": "Clouds: GOES-East and West infrared, from NOAA nowCOAST",
          "temperature": "Temperature: NWS National Digital Forecast Database",
          "canada": "Temperature beyond the US: Environment and Climate Change Canada's RDPS. " + OGL,
          "wind": "Wind: Environment and Climate Change Canada's RDPS, 10 m above the ground. " + OGL}
TYPES = {"clouds": "image/jpeg", "temperature": "image/png", "canada": "application/json",
         "wind": "application/json"}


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


def grid_shape():
    """The grid's columns and rows: one every GRID_STEP degrees over the box."""
    w, e, s, n = BOX
    return round((e - w) / GRID_STEP), round((n - s) / GRID_STEP)


def grid_request(coverage, hour_ms):
    """The URL for one RDPS grid over the box, at the valid hour `hour_ms`."""
    w, e, s, n = BOX
    cols, rows = grid_shape()
    return GRID_URL.format(coverage=coverage, w=w, e=e, s=s, n=n, cols=cols, rows=rows,
                           time=iso(hour_ms))


def nearest_model_hour(now):
    """The whole hour nearest `now` (seconds), in ms: RDPS has every hour."""
    return int(round(now / 3600.0) * 3600 * 1000)


def read_tiff(body):
    """A one-band TIFF of 32-bit floats, uncompressed, in strips, as GeoMet
    sends it: (columns, rows, west, north, dx, dy, values), the values row
    by row from the north-west corner, NaN where there is none. Raises
    ValueError for anything else."""
    if body[:4] == b"II*\x00":
        end = "<"
    elif body[:4] == b"MM\x00*":
        end = ">"
    else:
        msg = re.search(rb"<ows:ExceptionText>(.*?)</ows:ExceptionText>", body or b"", re.S)
        raise ValueError("GeoMet: %s" % msg.group(1).decode("utf-8", "replace").split("\n")[0][:200]
                         if msg else "GeoMet sent something other than a grid")
    try:
        (ifd,) = struct.unpack_from(end + "I", body, 4)
        (count,) = struct.unpack_from(end + "H", body, ifd)
        sizes = {1: 1, 2: 1, 3: 2, 4: 4, 11: 4, 12: 8, 16: 8}
        codes = {1: "B", 2: "c", 3: "H", 4: "I", 11: "f", 12: "d", 16: "Q"}
        tags = {}
        for i in range(count):
            tag, typ, n, at = struct.unpack_from(end + "HHI4s", body, ifd + 2 + 12 * i)
            if typ not in sizes:
                continue
            raw = at if sizes[typ] * n <= 4 else body[struct.unpack(end + "I", at)[0]:][:sizes[typ] * n]
            vals = struct.unpack(end + codes[typ] * n, raw[:sizes[typ] * n])
            tags[tag] = b"".join(vals).decode("ascii", "replace").strip("\x00 ") if typ == 2 else vals
        cols, rows = tags[256][0], tags[257][0]
        if (tags.get(258, (0,))[0] != 32 or tags.get(339, (1,))[0] != 3 or tags.get(259, (1,))[0] != 1
                or tags.get(277, (1,))[0] != 1 or 322 in tags):
            raise ValueError("not a grid of 32-bit floats in strips, uncompressed")
        dx, dy = tags[33550][0], tags[33550][1]
        west, north = tags[33922][3], tags[33922][4]
        data = b"".join(body[o:o + c] for o, c in zip(tags[273], tags[279]))
    except (KeyError, IndexError, struct.error) as e:
        raise ValueError("a TIFF this does not read: %s" % e) from None
    if len(data) < cols * rows * 4:
        raise ValueError("the grid is short: %d bytes for %d by %d" % (len(data), cols, rows))
    values = array("f")
    values.frombytes(data[:cols * rows * 4])
    if (end == "<") != (struct.pack("=H", 1) == b"\x01\x00"):
        values.byteswap()
    nodata = tags.get(42113)
    try:
        nodata = float(nodata) if isinstance(nodata, str) and nodata else None
    except ValueError:
        nodata = None
    if nodata is not None:
        for i, v in enumerate(values):
            if v == nodata:
                values[i] = math.nan
    return cols, rows, west, north, dx, dy, values


def pack(values, scale=10):
    """Values as 16-bit whole numbers of tenths, little-endian, in base64;
    NaN, or out of range, as MISSING."""
    out = array("h")
    for v in values:
        if v != v or not -3276.7 <= v <= 3276.7:
            out.append(MISSING)
        else:
            out.append(int(round(v * scale)))
    if struct.pack("=H", 1) != b"\x01\x00":
        out.byteswap()
    return base64.b64encode(out.tobytes()).decode("ascii")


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
        been made. The grids, canada and wind, are JSON."""
        if kind not in KINDS:
            raise Refused("no overlay %r" % kind)
        with self._locks[kind]:
            held = self._held[kind]
            now = self.clock()
            if now - held["checked"] >= FRESH_S[kind] and now - held["tried"] >= RETRY_S:
                held["tried"] = now
                try:
                    {"clouds": self._clouds, "temperature": self._temperature,
                     "canada": self._canada, "wind": self._wind}[kind](held, now)
                    held.update(checked=now, error=None)
                except (fetch.FetchError, ValueError) as e:
                    held["error"] = str(e)
                    log.warning("%s: %s; %s", kind, e, "keeping the picture of %s" % held["time"]
                                if held["data"] else "no picture yet")
            if held["data"] is None:
                raise Unavailable(held["error"] or "no picture yet")
            return held["data"], TYPES[kind]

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

    def _grid(self, coverage, hour):
        cols, rows, west, north, dx, dy, values = read_tiff(self.getter(grid_request(coverage, hour)))
        return {"cols": cols, "rows": rows, "west": west, "north": north, "dx": dx, "dy": dy}, values

    def _canada(self, held, now):
        # The hour the NWS's picture is for, so the two meet at the border
        # as one forecast hour; the nearest whole hour when it has none.
        nws = self._held["temperature"]
        if nws["time"] is None or now - nws["checked"] >= FRESH_S["temperature"]:
            try:
                self.picture("temperature")
            except Unavailable:
                pass
        hour = nearest_model_hour(now)
        if nws["time"]:
            at = calendar.timegm(time.strptime(nws["time"], "%Y-%m-%dT%H:%M:%SZ")) * 1000
            if abs(at / 1000.0 - now) <= 6 * 3600 and at % 3600000 == 0:
                hour = at
        if iso(hour) == held["time"] and held["data"] is not None:
            return
        shape, t = self._grid(GRID_TEMP, hour)
        doc = dict(shape, time=iso(hour), t=pack(t))
        held.update(time=iso(hour), data=json.dumps(doc).encode())

    def _wind(self, held, now):
        hour = nearest_model_hour(now)
        if iso(hour) == held["time"] and held["data"] is not None:
            return
        shape, speed = self._grid(GRID_SPEED, hour)
        shape2, frm = self._grid(GRID_DIR, hour)
        if shape2 != shape:
            raise ValueError("GeoMet's speed and direction grids differ in shape")
        # The way the wind blows: from `frm` degrees, so toward the opposite.
        u, v = array("f"), array("f")
        for s_, d in zip(speed, frm):
            r = math.radians(d)
            u.append(-s_ * math.sin(r))
            v.append(-s_ * math.cos(r))
        doc = dict(shape, time=iso(hour), u=pack(u), v=pack(v))
        held.update(time=iso(hour), data=json.dumps(doc).encode())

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
