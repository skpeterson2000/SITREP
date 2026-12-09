"""The weather radar: NOAA's regions and RainViewer's tiles, with no network.

Proves that a NOAA region is asked for whole and in Web Mercator, naming
nothing about the station; that a picture is not asked for again within
five minutes, nor again at all while nowCOAST has made no newer one; that
a failure keeps the last picture and is not retried for two minutes; that
RainViewer's newest picture is chosen and its tiles kept, refused past
zoom 7 or outside the world, and asked for no faster than 90 a minute;
and that the server serves all of it, and says the demo has no radar.

For the lower 48 it proves too that MRMS's precipitation type is asked
for with each new picture, at the time nearest the reflectivity's, for the
same box at the same size; that none is used when MRMS has none within
five minutes; that a failure there costs the colors and never the radar;
and that only the lower 48 has one.
"""

import json
import logging
import socket
import threading
import urllib.error
import urllib.request

from _check import check, finish

from sitrep import config, fetch, radar, server
from sitrep.events import Store

logging.disable(logging.CRITICAL)

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


def caps(when):
    return ('<WMS_Capabilities><Layer><Dimension name="time" units="ISO8601" default="%s">'
            '2026-12-08T04:00:00.000Z,%s</Dimension></Layer></WMS_Capabilities>' % (when, when)).encode()


class Net:
    """A stand-in for the internet: answers by URL, records every ask."""
    def __init__(self):
        self.asked = []
        self.noaa_time = "2026-12-08T05:00:00.000Z"
        self.down = False
        self.type_down = False
        self.type_times = ["2026-12-08T04:58:00.000Z", "2026-12-08T05:00:00.000Z", "2026-12-08T05:02:00.000Z"]
        self.world = {"version": "2.0", "host": "https://tilecache.rainviewer.com",
                      "radar": {"past": [{"time": 1796709600, "path": "/v2/radar/a46acb76c716"},
                                         {"time": 1796710200, "path": "/v2/radar/3a08052b6936"}],
                                "nowcast": []}}

    def __call__(self, url, headers=None, timeout=30.0):
        self.asked.append(url)
        if self.down:
            raise fetch.FetchError("cannot reach %s: down" % url)
        if url.startswith("https://opengeo.ncep.noaa.gov/"):
            if self.type_down:
                raise fetch.FetchError("cannot reach %s: type down" % url)
            if "GetCapabilities" in url:
                return ('<WMS_Capabilities><Layer><Dimension name="time" default="%s" units="ISO8601" '
                        'nearestValue="1">%s</Dimension></Layer></WMS_Capabilities>'
                        % (self.type_times[-1], ",".join(self.type_times))).encode()
            return PNG + b"type " + url.rsplit("time=", 1)[1].encode()
        if "GetCapabilities" in url:
            return caps(self.noaa_time)
        if "GetMap" in url:
            return PNG + self.noaa_time.encode()
        if url == radar.WORLD_MAPS:
            return json.dumps(self.world).encode()
        if url.startswith("https://tilecache.rainviewer.com/"):
            return PNG + url.encode()
        raise fetch.FetchError("unexpected %s" % url)


class Clock:
    def __init__(self):
        self.t = 1796710000.0

    def __call__(self):
        return self.t


# --- the request ---

url, (w, h) = radar.region_request(radar.BY_KEY["conus"], "2026-12-08T05:00:00.000Z")
check("the lower 48 asked for in Web Mercator", "crs=EPSG:3857" in url, True)
check("the lower 48's height follows the projection", (w, h), (4000, 2612))
check("the whole region's box, in meters", "bbox=-14471534,2273031,-6679169,7361866" in url, True)
check("the time asked for", url.endswith("time=2026-12-08T05:00:00.000Z"), True)
check("the station's position never in it", "46.6" in url or "94.29" in url, False)
check("newest time from the capabilities",
      radar.latest_time(caps("2026-12-08T05:04:00.000Z").decode()), "2026-12-08T05:04:00.000Z")
check("no time dimension", radar.latest_time("<WMS_Capabilities/>"), None)

# --- NOAA ---

net, clock = Net(), Clock()
r = radar.Radar(getter=net, clock=clock)
png = r.noaa_png("conus")
check("first picture: capabilities, then the map, then the same for the type",
      [(u.split("/")[2], "GetCapabilities" in u, "GetMap" in u) for u in net.asked],
      [("nowcoast.noaa.gov", True, False), ("nowcoast.noaa.gov", False, True),
       ("opengeo.ncep.noaa.gov", True, False), ("opengeo.ncep.noaa.gov", False, True)])
ref_map, type_map = net.asked[1], net.asked[3]
check("the type asked for the same box at the same size",
      [u.split("&crs=")[1].split("&time=")[0] for u in (ref_map, type_map)],
      [ref_map.split("&crs=")[1].split("&time=")[0]] * 2)
check("  its own layer, at the time nearest the reflectivity's",
      ("layers=conus_pcpn_typ" in type_map, type_map.endswith("time=2026-12-08T05:00:00.000Z")), (True, True))
check("  and nothing about the station", "46.6" in type_map or "94.29" in type_map, False)
check("the type picture served", r.noaa_type_png("conus"), PNG + b"type 2026-12-08T05:00:00.000Z")
check("  and its time in the status", r.status()["noaa"][0]["type_time"], "2026-12-08T05:00:00.000Z")
check("the picture is served", png.startswith(b"\x89PNG"), True)
net.asked.clear()
clock.t += 200
r.noaa_png("conus")
check("within five minutes nothing is asked", net.asked, [])
clock.t += 200
r.noaa_png("conus")
check("after five minutes, no newer picture: capabilities only", len(net.asked), 1)
net.asked.clear()
net.noaa_time = "2026-12-08T05:08:00.000Z"
clock.t += 301
png = r.noaa_png("conus")
check("a newer picture is asked for, with no type near it", (len(net.asked), png.endswith(b"05:08:00.000Z")), (3, True))
check("  so none is used: the radar shown as it comes", r.status()["noaa"][0]["type_time"], None)
try:
    r.noaa_type_png("conus")
    got = "served"
except radar.Unavailable as e:
    got = "unavailable: " + str(e)
check("  and none served, saying why", got, "unavailable: no precipitation type within 5 minutes of 2026-12-08T05:08:00.000Z")
st = {x["key"]: x for x in r.status()["noaa"]}
check("status says the picture's time", st["conus"]["time"], "2026-12-08T05:08:00.000Z")
check("status lists every region", sorted(st), ["alaska", "caribbean", "conus", "guam", "hawaii"])

net.down = True
net.asked.clear()
clock.t += 301
png = r.noaa_png("conus")
check("a failure keeps the last picture", png.endswith(b"05:08:00.000Z"), True)
check("and says why", "down" in (r.status()["noaa"][0]["error"] or ""), True)
net.asked.clear()
clock.t += 60
r.noaa_png("conus")
check("not asked again within two minutes of a failure", net.asked, [])
try:
    r.noaa_png("alaska")
    got = "served"
except radar.Unavailable:
    got = "unavailable"
check("a region never fetched, failing: nothing to show", got, "unavailable")
try:
    r.noaa_png("mars")
    got = "served"
except radar.Refused:
    got = "refused"
check("not a region: refused", got, "refused")
try:
    r.noaa_type_png("alaska")
    got = "served"
except radar.Refused:
    got = "refused"
check("only the lower 48 has a type picture", got, "refused")

# The type's own failures.
check("nearest time: the one within five minutes",
      radar.nearest_time('<Dimension name="time">2026-12-08T05:00:00Z,2026-12-08T05:02:00Z</Dimension>',
                         "2026-12-08T05:01:40Z"), "2026-12-08T05:02:00Z")
check("nearest time: none within five minutes",
      radar.nearest_time('<Dimension name="time">2026-12-08T05:00:00Z</Dimension>', "2026-12-08T05:06:00Z"), None)
check("nearest time: a time that is not one", radar.nearest_time("<x/>", "soon"), None)
net, clock = Net(), Clock()
net.type_down = True
r = radar.Radar(getter=net, clock=clock)
logged = []
handler = logging.Handler()
handler.emit = lambda rec: logged.append(rec.getMessage())
logging.disable(logging.NOTSET)
logging.getLogger("sitrep.radar").addHandler(handler)
png = r.noaa_png("conus")
logging.getLogger("sitrep.radar").removeHandler(handler)
logging.disable(logging.CRITICAL)
check("MRMS down: the radar still shown", png, PNG + b"2026-12-08T05:00:00.000Z")
check("  with no type", r.status()["noaa"][0]["type_time"], None)
check("  and a line in the log", any("precipitation type" in m and "type down" in m for m in logged), True)

net.down = False
odd = Net()
odd_r = radar.Radar(getter=lambda u, **k: b"<html>oops" if "GetMap" in u else odd(u), clock=Clock())
try:
    odd_r.noaa_png("conus")
    got = "served"
except radar.Unavailable:
    got = "unavailable"
check("something other than a picture is not served", got, "unavailable")

# --- RainViewer ---

net, clock = Net(), Clock()
r = radar.Radar(getter=net, clock=clock)
check("newest of RainViewer's pictures", radar.newest_world(net.world),
      ("https://tilecache.rainviewer.com", "/v2/radar/3a08052b6936", 1796710200))
check("a list with a strange host is not used",
      radar.newest_world(dict(net.world, host="http://evil.example")), None)
check("a list with nothing in it", radar.newest_world({"host": "https://x.com", "radar": {"past": []}}), None)
tile = r.world_tile(3, 2, 2)
check("tile asked for at RainViewer's address",
      net.asked[-1], "https://tilecache.rainviewer.com/v2/radar/3a08052b6936/256/3/2/2/2/1_1.png")
n = len(net.asked)
check("a tile held is not asked for again", (r.world_tile(3, 2, 2), len(net.asked)), (tile, n))
for z, x, y in ((8, 0, 0), (3, 8, 0), (3, 0, -1)):
    try:
        r.world_tile(z, x, y)
        got = "served"
    except radar.Refused:
        got = "refused"
    check("tile %d/%d/%d refused" % (z, x, y), got, "refused")
check("status gives RainViewer's time and zoom", (r.status()["world"]["time"], r.status()["world"]["max_zoom"]),
      (1796710200, 7))
served = 0
for i in range(120):
    try:
        r.world_tile(7, i, 0)
        served += 1
    except radar.Unavailable:
        pass
check("no more than 90 tiles a minute asked for", served, 89)   # one went out above
clock.t += 61
r.world_tile(7, 0, 1)
check("the next minute, more", net.asked[-1].endswith("/7/0/1/2/1_1.png"), True)

# --- the server ---


def free_port():
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def get(base, path):
    try:
        with urllib.request.urlopen(base + path, timeout=5) as resp:
            return resp.status, resp.headers.get("Content-Type"), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, None, b""


cfg = config.load(None)
for name, rad in (("demo", None), ("unit", radar.Radar(getter=Net(), clock=Clock()))):
    port = free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [], cfg,
                                demo=rad is None, radar=rad)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port
    code, _, body = get(base, "/api/radar")
    if rad is None:
        check("the demo says it has no radar", json.loads(body)["available"], False)
        check("and serves no picture", get(base, "/api/radar/noaa/conus.png")[0], 404)
    else:
        check("a unit offers the radar", json.loads(body)["available"], True)
        code, ctype, body = get(base, "/api/radar/noaa/conus.png?t=5")
        check("serves a region's picture", (code, ctype, body[:4]), (200, "image/png", b"\x89PNG"))
        code, ctype, body = get(base, "/api/radar/type/conus.png?t=2026-12-08T05%3A00%3A00.000Z")
        check("serves the lower 48's type picture", (code, ctype, body), (200, "image/png", PNG + b"type 2026-12-08T05:00:00.000Z"))
        check("  and no other region's", get(base, "/api/radar/type/alaska.png")[0], 404)
        code, ctype, body = get(base, "/api/radar/world/3/2/2.png?t=1796710200")
        check("serves a world tile", (code, ctype), (200, "image/png"))
        check("refuses a tile past zoom 7", get(base, "/api/radar/world/8/0/0.png")[0], 404)
        check("refuses a region that is not one", get(base, "/api/radar/noaa/mars.png")[0], 404)
        check("refuses a strange path", get(base, "/api/radar/noaa/../../sitrep.py")[0], 404)
    httpd.shutdown()
    httpd.server_close()

finish()
