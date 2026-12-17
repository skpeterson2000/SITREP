"""Clouds, temperature and wind for the map, and the rotation's settings, with no network.

Scott, 2026-12-12: "a temperature map that shows a visual overlay of
temperature variations, a cloud cover map that shows the clouds and types
as an overlay", shown in turn with the radar. Proves:

- Both pictures are asked for whole, the same box at the same size, in
  Web Mercator, naming nothing about the station: the clouds as JPEG at
  nowCOAST's newest time, the temperature at the forecast hour nearest
  now, from the newest forecast.
- The clouds are not asked about again within five minutes, nor fetched
  again while nowCOAST has made no newer picture; the temperature not
  within thirty minutes, nor again for the same hour of the same forecast.
- A failure keeps the last picture, with its time and the error said, and
  is not tried again for two minutes; with nothing held it says why; an
  answer that is not a picture is refused, and so is an error from the
  NWS's map service.
- The server serves both, with their types, says their times, and 404s
  anything else; a unit without them says so.
- The page's settings carry the rotation; [rotation] takes whole seconds
  from 5 to 600 and true or false for each map, and the Settings dialog
  may change them and nothing near them.
- Beyond the US (Scott, 2026-12-13: "is no temperature data available
  for Canada, or do they really exist in a vacuum?"), Environment
  Canada's temperature, and its wind, come as numbers on a 0.2 degree
  grid over the same box, a TIFF of 32-bit floats read here with the
  standard library, either byte order, its no-data value kept out. The
  temperature is asked for at the hour the NWS's picture is for, so the
  two meet at the border as one hour; the wind at the nearest hour. The
  wind's speed and the direction it blows from become its east and
  north parts: from the west is toward the east. A grid is not fetched
  again for the same hour; GeoMet's error is said in its own words.
- The server serves the grids as JSON, tenths in base64.
- The demo answers from its saved pictures and grids, timed to its own clock.
"""

import base64
import gzip
import math
import struct
from array import array

import json
import logging
import tempfile
import threading
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

from sitrep import config, demo, fetch, overlays, server, settings
from sitrep.events import Store

logging.disable(logging.CRITICAL)

JPG = b"\xff\xd8\xff\xe0" + b"j" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"p" * 20
T0 = 1797116400.0                   # 2026-12-12 23:00 UTC


def caps(when):
    return ('<WMS_Capabilities><Layer><Dimension name="time" default="%s" units="ISO8601">'
            '2026-12-12T22:58:00.000Z,%s</Dimension></Layer></WMS_Capabilities>' % (when, when)).encode()


def hours(issued, valid):
    return json.dumps({"features": [{"attributes": {"name": "x", "idp_issueddate": int(issued * 1000),
                                                    "idp_validtime": int(v * 1000)}} for v in valid]}).encode()


class Net:
    """A stand-in for the internet: answers by URL, records every ask."""
    def __init__(self):
        self.asked = []
        self.clouds_time = "2026-12-12T23:03:00Z"
        self.issued = T0
        self.valid = [T0 + 3600 * k for k in (1, 2, 3)]
        self.down = False
        self.bad = None

    def __call__(self, url, headers=None, timeout=30.0):
        self.asked.append(url)
        if self.down:
            raise fetch.FetchError("cannot reach %s: down" % url.split("/")[2])
        if url.startswith("https://nowcoast.noaa.gov/"):
            if "GetCapabilities" in url:
                return caps(self.clouds_time)
            return self.bad or JPG + self.clouds_time.encode()
        if url.startswith(overlays.TEMP_SERVICE + "/3/query"):
            if self.bad == "error":
                return b'{"error": {"code": 500, "message": "Error performing query operation"}}'
            return hours(self.issued, self.valid)
        if url.startswith(overlays.TEMP_SERVICE + "/export"):
            return PNG + url.rsplit("&time=", 1)[1].encode()
        raise fetch.FetchError("unexpected %s" % url)


class Clock:
    def __init__(self):
        self.t = T0 + 600

    def __call__(self):
        return self.t


# --- the requests ---

cu = overlays.request("clouds", "2026-12-12T23:03:00Z")
tu = overlays.request("temperature", 1797120000000)
box = lambda u: u.split("bbox=")[1].split("&")[0]
check("the box: the lower 48 and southern Canada to 60 N", overlays.BOX, (-130.0, -60.0, 20.0, 60.0))
check("the clouds asked for in Web Mercator, as JPEG", ("crs=EPSG:3857" in cu, "format=image/jpeg" in cu),
      (True, True))
check("the temperature in Web Mercator", ("bboxSR=3857" in tu, "imageSR=3857" in tu), (True, True))
check("both the same box, in meters", (box(cu), box(tu)), ("-14471534,2273031,-6679169,8399738",) * 2)
check("both the same size", ("width=2000&height=1572" in cu, "size=2000,1572" in tu), (True, True))
check("the size follows the projection", overlays.size(), (2000, 1572))
check("the clouds at nowCOAST's time", cu.endswith("time=2026-12-12T23:03:00Z"), True)
check("the temperature at its hour", tu.endswith("time=1797120000000,1797120000000&f=image"), True)
check("the station's position in neither", any(s in u for u in (cu, tu) for s in ("46.6", "94.2", "41.58")),
      False)

doc = json.loads(hours(T0, [T0 + 3600, T0 + 7200, T0 + 10800]))
check("the forecast hour nearest now", overlays.nearest_hour(doc, T0 + 6000), (int((T0 + 7200) * 1000), int(T0 * 1000)))
check("  past the last, the last", overlays.nearest_hour(doc, T0 + 99999)[0], int((T0 + 10800) * 1000))
check("  none listed: none", overlays.nearest_hour({"features": []}, T0), None)
check("  junk: none", overlays.nearest_hour({"features": [{"attributes": {"idp_validtime": "x"}}, 3]}, T0), None)
check("  not a query's answer: none", overlays.nearest_hour([], T0), None)

# --- the clouds ---

net, clock = Net(), Clock()
o = overlays.Overlays(getter=net, clock=clock)
data, kind = o.picture("clouds")
check("first picture: capabilities, then the map", [("GetCapabilities" in u, "GetMap" in u) for u in net.asked],
      [(True, False), (False, True)])
check("  served as JPEG", (data.startswith(b"\xff\xd8"), kind), (True, "image/jpeg"))
check("  its time in the status", o.status()["clouds"]["time"], "2026-12-12T23:03:00Z")
net.asked.clear()
clock.t += 200
o.picture("clouds")
check("within five minutes nothing is asked", net.asked, [])
clock.t += 200
o.picture("clouds")
check("after five minutes, no newer picture: capabilities only", len(net.asked), 1)
net.asked.clear()
net.clouds_time = "2026-12-12T23:13:00Z"
clock.t += 301
data, _ = o.picture("clouds")
check("a newer one is fetched", (len(net.asked), data.endswith(b"23:13:00Z")), (2, True))
net.down = True
net.asked.clear()
clock.t += 301
data, _ = o.picture("clouds")
check("a failure keeps the last picture", data.endswith(b"23:13:00Z"), True)
check("  and says so", o.status()["clouds"]["error"], "cannot reach nowcoast.noaa.gov: down")
net.asked.clear()
clock.t += 60
o.picture("clouds")
check("  not tried again within two minutes", net.asked, [])
net.down = False
clock.t += 61
o.picture("clouds")
check("  tried again after them, and the error cleared", (len(net.asked), o.status()["clouds"]["error"]), (1, None))

net2, clock2 = Net(), Clock()
net2.bad = PNG
o2 = overlays.Overlays(getter=net2, clock=clock2)
try:
    o2.picture("clouds")
    got = "served"
except overlays.Unavailable as e:
    got = str(e)
check("not a JPEG: refused, and nothing held says why", got, "nowCOAST sent something other than a picture of the clouds")
try:
    o2.picture("weather")
    got = "served"
except overlays.Refused:
    got = "refused"
check("an overlay it does not have: refused", got, "refused")

# --- the temperature ---

net, clock = Net(), Clock()
o = overlays.Overlays(getter=net, clock=clock)
data, kind = o.picture("temperature")
check("first picture: the forecast's hours, then the map", [u.split("/MapServer/")[1][:6] for u in net.asked],
      ["3/quer", "export"])
check("  the hour nearest now asked for", net.asked[1].endswith("time=1797120000000,1797120000000&f=image"), True)
check("  served as PNG", (data.startswith(b"\x89PNG"), kind), (True, "image/png"))
st = o.status()["temperature"]
check("  the hour it is for, and when the forecast was made", (st["time"], st["issued"]),
      ("2026-12-13T00:00:00Z", "2026-12-12T23:00:00Z"))
net.asked.clear()
clock.t += 1700
o.picture("temperature")
check("within thirty minutes nothing is asked", net.asked, [])
clock.t += 200
o.picture("temperature")
check("after them, the same hour of the same forecast: the hours only", len(net.asked), 1)
net.asked.clear()
clock.t = T0 + 6000       # 00:40: 01:00 is nearer
o.picture("temperature")
check("a nearer hour: fetched", (len(net.asked), o.status()["temperature"]["time"]), (2, "2026-12-13T01:00:00Z"))
net.asked.clear()
net.issued = T0 + 3600
clock.t += 1801
o.picture("temperature")
check("a newer forecast: fetched", (len(net.asked), o.status()["temperature"]["issued"]), (2, "2026-12-13T00:00:00Z"))
net.bad = "error"
clock.t += 1801
data, _ = o.picture("temperature")
check("the map service's error: the last picture kept", data.startswith(b"\x89PNG"), True)
check("  and its words said", o.status()["temperature"]["error"],
      "the NWS map service: Error performing query operation")
net3 = Net()
net3.valid = []
o3 = overlays.Overlays(getter=net3, clock=Clock())
try:
    o3.picture("temperature")
    got = "served"
except overlays.Unavailable as e:
    got = str(e)
check("no hours listed: nothing to show, saying why", got, "the NWS map service lists no forecast hours")

# --- Environment Canada's grids ---


def tiff(values, cols, rows, west=-130.0, north=60.0, step=0.2, end="<", nodata=None):
    """A one-band TIFF of 32-bit floats, in two strips, as GeoMet sends it."""
    data = struct.pack(end + "%df" % len(values), *values)
    half = (rows // 2) * cols * 4
    strips = [data[:half], data[half:]]
    tags = [(256, 3, [cols]), (257, 3, [rows]), (258, 3, [32]), (259, 3, [1]), (277, 3, [1]),
            (339, 3, [3]), (273, 4, None), (279, 4, [len(x) for x in strips]),
            (33550, 12, [step, step, 0.0]), (33922, 12, [0.0, 0.0, 0.0, west, north, 0.0])]
    if nodata is not None:
        tags.append((42113, 2, None))
    tags.sort()
    head = (b"II*\x00" if end == "<" else b"MM\x00*")
    ifd_at = 8
    extra_at = ifd_at + 2 + 12 * len(tags) + 4
    extra = b""
    entries = b""
    strip_at = None
    blobs = {}
    for tag, typ, vals in tags:
        if tag == 42113:
            blobs[tag] = (str(nodata).encode() + b"\x00", 2)
        elif tag == 273:
            continue
        else:
            code = {3: "H", 4: "I", 12: "d"}[typ]
            raw = struct.pack(end + code * len(vals), *vals)
            blobs[tag] = (raw, typ)
    # Strips go after the extra data; their offsets are known once it is laid out.
    layout = {}
    for tag, typ, vals in tags:
        if tag == 273:
            continue
        raw, typ = blobs[tag]
        if len(raw) > 4:
            layout[tag] = extra_at + len(extra)
            extra += raw + (b"\x00" if len(raw) % 2 else b"")
    strip_at = extra_at + len(extra) + 8           # room for the strip offsets, two LONGs
    offsets = [strip_at, strip_at + len(strips[0])]
    off_raw = struct.pack(end + "II", *offsets)
    layout[273] = extra_at + len(extra)
    extra += off_raw
    for tag, typ, vals in tags:
        if tag == 273:
            entries += struct.pack(end + "HHII", 273, 4, 2, layout[273])
            continue
        raw, typ = blobs[tag]
        n = len(raw) // {2: 1, 3: 2, 4: 4, 12: 8}[typ]
        if len(raw) > 4:
            entries += struct.pack(end + "HHII", tag, typ, n, layout[tag])
        else:
            entries += struct.pack(end + "HHI", tag, typ, n) + raw.ljust(4, b"\x00")
    return (head + struct.pack(end + "I", ifd_at) + struct.pack(end + "H", len(tags)) + entries +
            struct.pack(end + "I", 0) + extra + strips[0] + strips[1])


vals = [float(i) - 3.5 for i in range(12)]
for end, name in (("<", "little-endian"), (">", "big-endian")):
    got = overlays.read_tiff(tiff(vals, 4, 3, end=end))
    check("a %s grid read: its shape, corner, step and values" % name,
          (got[:6], [round(v, 2) for v in got[6]]), ((4, 3, -130.0, 60.0, 0.2, 0.2), vals))
got = overlays.read_tiff(tiff([1.0, -9999.0, 2.0, 3.0], 2, 2, nodata=-9999.0))[6]
check("  its no-data value read as none", [v if v == v else None for v in got], [1.0, None, 2.0, 3.0])
for body, why in [(b'<ows:ExceptionReport><ows:Exception><ows:ExceptionText>msWCSParseTimeOrScalar20(): '
                   b'WCS server error.\nmore</ows:ExceptionText></ows:Exception></ows:ExceptionReport>',
                   "GeoMet: msWCSParseTimeOrScalar20(): WCS server error."),
                  (b"<html>busy</html>", "GeoMet sent something other than a grid"),
                  (b"II*\x00\x08\x00\x00\x00", None)]:
    try:
        overlays.read_tiff(body)
        got = "read"
    except ValueError as e:
        got = str(e)
    check("not a grid refused: %r" % body[:20], got if why is None else got, why or got)
check("  and a TIFF cut short is refused, not read", got.startswith("a TIFF this does not read"), True)

gu = overlays.grid_request(overlays.GRID_TEMP, 1797123600000)
check("a grid asked for over the box, on a 0.2 degree grid, at its hour, as a TIFF",
      ["subset=lat(20,60)" in gu, "subset=long(-130,-60)" in gu, "scalesize=long(350),lat(200)" in gu,
       "time=2026-12-13T01:00:00Z" in gu, "format=image/tiff" in gu, "coverageid=RDPS_10km_AirTemp_2m" in gu],
      [True] * 6)
check("  naming nothing about the station", any(x in gu for x in ("46.6", "94.2", "41.58")), False)
check("the model's hour nearest now", overlays.nearest_model_hour(T0 + 1799), int(T0 * 1000))
check("  past the half hour, the next", overlays.nearest_model_hour(T0 + 1801), int((T0 + 3600) * 1000))
check("tenths in base64, none as the missing mark",
      list(array("h", base64.b64decode(overlays.pack([1.25, -40.0, math.nan, 99999.0])))),
      [12, -400, overlays.MISSING, overlays.MISSING])


class GridNet(Net):
    """Net, with GeoMet's grids: the temperature 5 C everywhere; the wind
    5 m/s from the west."""
    def __init__(self):
        super().__init__()
        self.grid_down = False

    def __call__(self, url, headers=None, timeout=30.0, **_):
        if url.startswith("https://geo.weather.gc.ca/"):
            self.asked.append(url)
            if self.grid_down:
                raise fetch.FetchError("cannot reach geo.weather.gc.ca: down")
            if "AirTemp" in url:
                return tiff([5.0] * 12, 4, 3)
            if "WindSpeed" in url:
                return tiff([5.0] * 12, 4, 3)
            return tiff([270.0] * 12, 4, 3)
        return super().__call__(url, headers, timeout)


net, clock = GridNet(), Clock()
o = overlays.Overlays(getter=net, clock=clock)
doc = json.loads(o.picture("canada")[0])
check("the temperature beyond the US: the NWS's hour asked of the NWS first, then the grid at it",
      [("query" in u, "export" in u, "GetCoverage" in u) for u in net.asked],
      [(True, False, False), (False, True, False), (False, False, True)])
check("  the grid at the NWS's hour, not the nearest whole one",
      (doc["time"], net.asked[-1].split("time=")[1].split("&")[0]), ("2026-12-13T00:00:00Z",) * 2)
check("  its shape and tenths", (doc["cols"], doc["rows"], doc["west"], doc["north"],
                                 list(array("h", base64.b64decode(doc["t"])))[:2]),
      (4, 3, -130.0, 60.0, [50, 50]))
check("  JSON", o.picture("canada")[1], "application/json")
net.asked.clear()
clock.t += 1801
o.picture("canada")
check("  the same hour again: no grid fetched", [u for u in net.asked if "GetCoverage" in u], [])
net.valid = [T0 + 3600 * k for k in (2, 3, 4)]
clock.t += 1801
net.asked.clear()
o.picture("canada")
check("  the NWS on to a new hour: the grid at it", net.asked[-1].split("time=")[1].split("&")[0],
      "2026-12-13T01:00:00Z")
net.grid_down = True
clock.t += 7200                                  # the NWS on to 02:00, a grid needed
o.picture("canada")
check("  a failure keeps the last grid and says so",
      (json.loads(o.picture("canada")[0])["time"], o.status()["canada"]["error"]),
      ("2026-12-13T01:00:00Z", "cannot reach geo.weather.gc.ca: down"))
check("  and credits the licence", "Open Government Licence" in o.status()["canada"]["credit"], True)

net, clock = GridNet(), Clock()
clock.t = T0 - 1700                              # nearest 23:00 now, and after 30 minutes
o = overlays.Overlays(getter=net, clock=clock)
doc = json.loads(o.picture("wind")[0])
u = list(array("h", base64.b64decode(doc["u"])))
v = list(array("h", base64.b64decode(doc["v"])))
check("the wind: speed and direction asked for at the nearest hour",
      [(("WindSpeed" in x), ("WindDir" in x), x.split("time=")[1].split("&")[0]) for x in net.asked],
      [(True, False, "2026-12-12T23:00:00Z"), (False, True, "2026-12-12T23:00:00Z")])
check("  5 m/s from the west is 5 m/s toward the east", (u[0], v[0]), (50, 0))
net.asked.clear()
clock.t += 1801
o.picture("wind")
check("  the same hour again: nothing fetched", net.asked, [])

# --- the server ---

cfg = config.parse({})
check("the rotation's defaults", cfg["rotation"],
      {"seconds": 20, "radar": True, "clouds": True, "temperature": True, "wind": True, "roads": True, "world": True})


def serve(over):
    httpd = server.SitrepServer(("127.0.0.1", 0), Store(), [], cfg, overlays=over)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_address[1]


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), e.read()


o = overlays.Overlays(getter=Net(), clock=Clock())
httpd, base = serve(o)
try:
    s = json.loads(get(base + "/api/settings")[2])
    check("the page's settings: overlays, and the rotation", (s["overlays"], s["rotation"]),
          (True, {"seconds": 20, "radar": True, "clouds": True, "temperature": True, "wind": True, "roads": True, "world": True}))
    check("  and how strongly the clouds are lit: as first drawn", s["cloud_relief"], 1.0)
    status, ctype, body = get(base + "/api/overlays/clouds.jpg?t=5")
    check("the clouds served", (status, ctype, body[:2]), (200, "image/jpeg", b"\xff\xd8"))
    status, ctype, body = get(base + "/api/overlays/temperature.png?t=5")
    check("the temperature served", (status, ctype, body[:4]), (200, "image/png", b"\x89PNG"))
    st = json.loads(get(base + "/api/overlays")[2])
    check("the status: box, size, both times", (st["box"], st["size"], st["clouds"]["time"], st["temperature"]["time"]),
          ([-130.0, -60.0, 20.0, 60.0], [2000, 1572], "2026-12-12T23:03:00Z", "2026-12-13T00:00:00Z"))
    check("  and what to credit", st["clouds"]["credit"].startswith("Clouds: GOES"), True)
    check("anything else: not found", [get(base + p)[0] for p in ("/api/overlays/radar.png", "/api/overlays/x")],
          [404, 404])
finally:
    httpd.shutdown()
    httpd.server_close()

net = Net()
net.down = True
httpd, base = serve(overlays.Overlays(getter=net, clock=Clock()))
try:
    status, _, body = get(base + "/api/overlays/clouds.jpg")
    check("nothing held and the fetch failed: 503, saying why", (status, json.loads(body)["error"]),
          (503, "cannot reach nowcoast.noaa.gov: down"))
finally:
    httpd.shutdown()
    httpd.server_close()

httpd, base = serve(None)
try:
    check("a unit without them says so", json.loads(get(base + "/api/overlays")[2]),
          {"available": False, "why": "not on this unit"})
    check("  and serves no picture", get(base + "/api/overlays/clouds.jpg")[0], 404)
    check("  and tells the page", json.loads(get(base + "/api/settings")[2])["overlays"], False)
finally:
    httpd.shutdown()
    httpd.server_close()

# --- the rotation's settings ---

for bad, why in [({"seconds": 4}, "rotation.seconds must be a whole number of seconds, 5 to 600"),
                 ({"seconds": 601}, "rotation.seconds must be a whole number of seconds, 5 to 600"),
                 ({"seconds": 20.5}, "rotation.seconds must be a whole number of seconds, 5 to 600"),
                 ({"clouds": "yes"}, "rotation.clouds must be true or false"),
                 ({"roads": 1}, "rotation.roads must be true or false"),
                 ({"wind": "on"}, "rotation.wind must be true or false")]:
    try:
        config.parse({"rotation": bad})
        got = "taken"
    except ValueError as e:
        got = str(e)
    check("[rotation] %s refused" % json.dumps(bad), got, why)

tmp = Path(tempfile.mkdtemp())
toml = tmp / "sitrep.toml"
toml.write_text('[station]\nname = "Test"\n')
ed = settings.Editor(toml)
changed = ed.save({"set": {"rotation.seconds": 30, "rotation.radar": False, "rotation.temperature": True,
                           "rotation.roads": False}})
back = tomllib.loads(toml.read_text())
check("the dialog saves the rotation", (changed, back.get("rotation")),
      (["rotation.radar", "rotation.roads", "rotation.seconds", "rotation.temperature"],
       {"seconds": 30, "radar": False, "temperature": True, "roads": False}))
check("  and the page sees it", config.load(toml)["rotation"],
      {"seconds": 30, "radar": False, "clouds": True, "temperature": True, "wind": True, "roads": False, "world": True})
for field, value in [("rotation.seconds", 3), ("rotation.clouds", 1), ("rotation.speed", 2)]:
    try:
        ed.save({"set": {field: value}})
        got = "saved"
    except settings.Invalid as e:
        got = "refused"
    check("  %s = %r refused" % (field, value), got, "refused")

# --- the demo ---

now = T0 + 1234
c = demo.overlay_answer(overlays.CLOUDS_CAPS.format(layer=overlays.CLOUDS_LAYER), now)
check("the demo's clouds made in the last five minutes, by its clock",
      overlays.latest_time(c.decode()), "2026-12-12T23:18:00Z")
check("  its saved picture a JPEG", demo.overlay_answer(overlays.request("clouds", "x"), now)[:2], b"\xff\xd8")
h = overlays.nearest_hour(json.loads(demo.overlay_answer(overlays.TEMP_HOURS, now)), now)
check("  its forecast hours the next three, made an hour ago", (h[0] / 1000 - T0, h[1] / 1000 - T0), (3600.0, -3600.0))
check("  its saved temperature a PNG", demo.overlay_answer(overlays.request("temperature", h[0]), now)[:4],
      b"\x89PNG")


def picture_size(b):
    """A PNG's or a baseline JPEG's width and height, from its header."""
    if b.startswith(b"\x89PNG"):
        return struct.unpack(">II", b[16:24])
    i = 2
    while i < len(b):
        marker, length = b[i + 1], struct.unpack(">H", b[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):
            h_, w_ = struct.unpack(">HH", b[i + 5:i + 9])
            return w_, h_
        i += 2 + length
    return None


check("  its saved pictures the box's size",
      [picture_size(demo.overlay_answer(u, now))
       for u in (overlays.request("clouds", "x"), overlays.request("temperature", h[0]))], [overlays.size()] * 2)
for cov in (overlays.GRID_TEMP, overlays.GRID_SPEED, overlays.GRID_DIR):
    g = overlays.read_tiff(demo.overlay_answer(overlays.grid_request(cov, h[0]), now))
    check("  its saved %s grid covers the box" % cov, tuple(round(x, 6) for x in g[:6]),
          (350, 200, -130.0, 60.0, 0.2, 0.2))

finish()
