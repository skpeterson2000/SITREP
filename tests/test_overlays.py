"""Clouds and temperature over the lower 48, and the rotation's settings, with no network.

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
- The demo answers from its saved pictures, timed to its own clock.
"""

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
check("the box: the lower 48 to 50.5 N", overlays.BOX, (-130.0, -60.0, 20.0, 50.5))
check("the clouds asked for in Web Mercator, as JPEG", ("crs=EPSG:3857" in cu, "format=image/jpeg" in cu),
      (True, True))
check("the temperature in Web Mercator", ("bboxSR=3857" in tu, "imageSR=3857" in tu), (True, True))
check("both the same box, in meters", (box(cu), box(tu)), ("-14471534,2273031,-6679169,6533322",) * 2)
check("both the same size", ("width=2000&height=1093" in cu, "size=2000,1093" in tu), (True, True))
check("the size follows the projection", overlays.size(), (2000, 1093))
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

# --- the server ---

cfg = config.parse({})
check("the rotation's defaults", cfg["rotation"],
      {"seconds": 20, "radar": True, "clouds": True, "temperature": True, "roads": True})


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
          (True, {"seconds": 20, "radar": True, "clouds": True, "temperature": True, "roads": True}))
    status, ctype, body = get(base + "/api/overlays/clouds.jpg?t=5")
    check("the clouds served", (status, ctype, body[:2]), (200, "image/jpeg", b"\xff\xd8"))
    status, ctype, body = get(base + "/api/overlays/temperature.png?t=5")
    check("the temperature served", (status, ctype, body[:4]), (200, "image/png", b"\x89PNG"))
    st = json.loads(get(base + "/api/overlays")[2])
    check("the status: box, size, both times", (st["box"], st["size"], st["clouds"]["time"], st["temperature"]["time"]),
          ([-130.0, -60.0, 20.0, 50.5], [2000, 1093], "2026-12-12T23:03:00Z", "2026-12-13T00:00:00Z"))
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
                 ({"roads": 1}, "rotation.roads must be true or false")]:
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
      {"seconds": 30, "radar": False, "clouds": True, "temperature": True, "roads": False})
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

finish()
