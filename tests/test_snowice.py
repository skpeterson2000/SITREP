"""Snow cover and sea ice: the National Ice Center's IMS grid, with no network.

Proves that the newest day is found in NSIDC's listing; that the grid's
cells land where NSIDC's own table puts them, and known places read as
they should (Greenland snow, the Pole ice, the Atlantic open water, the
Sahara bare land); that the fill picture is white over snow and ice and
clear elsewhere, in Web Mercator; that the lines are made and never jump
across the map at 180 degrees; that the listing is asked no more than once
an hour, the day's file only when the listing names a new one, and that a
failure keeps the last day, says so, leaves a line in the log, and is not
retried for ten minutes; that in early January last year's listing is
used; and that the server serves all of it, and says when a unit has none.
"""

import json
import logging
import math
import socket
import tempfile
import threading
import urllib.error
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path

from _check import check, finish

from sitrep import config, fetch, server, snowice
from sitrep.events import Store

DEMO = Path(__file__).resolve().parent.parent / "sitrep" / "data" / "demo"
DAY = (DEMO / "ims2026311_00UTC_24km_v1.3.asc.gz").read_bytes()
LISTING = (DEMO / "ims_listing.html").read_text()
NAME = "ims2026311_00UTC_24km_v1.3.asc.gz"


class Logged(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


logged = Logged()
logging.getLogger("sitrep.snowice").addHandler(logged)
logging.getLogger("sitrep.snowice").setLevel(logging.INFO)
logging.getLogger("sitrep.snowice").propagate = False


# --- the listing and the grid ---

check("newest day in the listing", snowice.newest(LISTING), (NAME, "2026-11-07"))
check("a listing with no IMS file", snowice.newest("<html><a href='x.gz'>x</a></html>"), None)

grid = snowice.parse(DAY)
check("1024 rows of 1024 cells", (len(grid), {len(r) for r in grid}), (1024, {1024}))
try:
    snowice.parse(b"not gzip at all")
    got = "parsed"
except ValueError:
    got = "refused"
check("something other than a grid is refused", got, "refused")

# NSIDC's tables (imslat_24km.bin, imslon_24km.bin) give each cell's lower
# left corner; these are the two bottom corners of the cell Pequot Lakes is in.
for (r, c), want in (((705, 462), (46.485542, -94.45138)), ((705, 463), (46.534233, -94.17408))):
    lat, lon = snowice.latlon(r, c)
    check("corner (%d, %d) within 0.2 degrees of NSIDC's table" % (r, c),
          (abs(lat - want[0]) < 0.2, abs(lon - want[1]) < 0.2), (True, True))
check("and Pequot Lakes is in that cell", snowice.cell(46.6, -94.3), (705, 462))
bad = [(r, c) for r in range(30, 1000, 97) for c in range(30, 1000, 89)
       if snowice.cell(*snowice.latlon(r + 0.5, c + 0.5)) != (r, c)]
check("a cell's center falls back in that cell", bad, [])


def at(lat, lon):
    r, c = snowice.cell(lat, lon)
    return grid[r][c]


check("the Greenland ice cap is snow", at(72, -40), snowice.SNOW)
check("the Pole is ice", at(89, 0), snowice.ICE)
check("the Atlantic off Bermuda is open water", at(35, -40), snowice.WATER)
check("the Sahara is bare land", at(23, 10), snowice.LAND)

# --- the fill ---


def decode(png):
    """The 1-bit PNG snowice makes, as rows of 0 and 1."""
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    i, idat, w, h = 8, b"", 0, 0
    while i < len(png):
        n = int.from_bytes(png[i:i + 4], "big")
        kind, data = png[i + 4:i + 8], png[i + 8:i + 8 + n]
        if kind == b"IHDR":
            w, h = int.from_bytes(data[:4], "big"), int.from_bytes(data[4:8], "big")
        elif kind == b"IDAT":
            idat += data
        i += 12 + n
    raw, stride = zlib.decompress(idat), (w + 7) // 8 + 1
    return [[(raw[j * stride + 1 + (k >> 3)] >> (7 - (k & 7))) & 1 for k in range(w)] for j in range(h)]


lines, png = snowice.draw(grid)
pix = decode(png)
check("the fill is the size it says", (len(pix), len(pix[0])), (snowice.FILL_H, snowice.FILL_W))


def lit(lat, lon):
    i = int((lon + 180) / 360 * snowice.FILL_W)
    j = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * snowice.FILL_H)
    return pix[j][i]


check("white over the Greenland ice cap", lit(72, -40), 1)
check("white over the Arctic Ocean's ice", lit(84, -150), 1)
check("clear over the open Atlantic", lit(35, -40), 0)
check("clear over the Sahara", lit(23, 10), 0)
check("the fill is a few KB", len(png) < 20000, True)

# --- the lines ---

check("snow lines and ice lines both made", (len(lines["snow"]) > 20, len(lines["ice"]) > 2), (True, True))
jumps = [ln for kind in ("snow", "ice") for ln in lines[kind]
         if any(abs(a[1] - b[1]) > 180 for a, b in zip(ln, ln[1:]))]
check("no line jumps across the map at 180 degrees", jumps, [])
check("every line has two points or more",
      all(len(ln) >= 2 for kind in ("snow", "ice") for ln in lines[kind]), True)
check("every point is in the Northern Hemisphere",
      all(0 <= p[0] <= 90 and -180 <= p[1] <= 180 for kind in ("snow", "ice") for ln in lines[kind] for p in ln),
      True)

# --- asked for, and held ---


class Net:
    """A stand-in for NSIDC: answers by URL, records every ask."""
    def __init__(self):
        self.asked = []
        self.down = False
        self.listings = {2026: LISTING}

    def __call__(self, url, headers=None, timeout=30.0):
        self.asked.append(url)
        if self.down:
            raise fetch.FetchError("cannot reach %s: down" % url)
        for year, body in self.listings.items():
            base = snowice.LISTING.format(year=year)
            if url == base:
                return body.encode()
            if url == base + NAME:
                return DAY
        if url.endswith("/"):
            return b"<html>empty</html>"
        raise fetch.FetchError("unexpected %s" % url)


class Clock:
    def __init__(self, when):
        self.t = when.timestamp()

    def __call__(self):
        return self.t


DEC = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)
net, clock = Net(), Clock(DEC)
s = snowice.SnowIce(getter=net, clock=clock)
net.down = True
pic = s.picture()
check("nothing held and NSIDC down: not available", pic["available"], False)
check("and it says why", "down" in pic["why"], True)
check("and the log says so", any("nothing to show yet" in ln for ln in logged.lines), True)
try:
    s.fill()
    got = "served"
except snowice.Unavailable:
    got = "unavailable"
check("and there is no fill", got, "unavailable")

net.down = False
net.asked.clear()
s.picture()
check("not asked again within ten minutes of a failure", net.asked, [])

clock.t += 601
pic = s.picture()
check("asked again after ten minutes: the listing, then the day",
      net.asked, [snowice.LISTING.format(year=2026), snowice.LISTING.format(year=2026) + NAME])
check("the day held", (pic["available"], pic["date"], pic["error"]), (True, "2026-11-07", None))
check("the lines are the ones drawn", (len(pic["snow"]), len(pic["ice"])),
      (len(lines["snow"]), len(lines["ice"])))
check("the fill's corners", pic["fill"], {"south": 0.0, "north": 85.0511, "west": -180.0, "east": 180.0})
check("the fill is the picture drawn", s.fill(), png)
check("everything asked of NSIDC's own address",
      all(u.startswith("https://noaadata.apps.nsidc.org/NOAA/G02156/24km/") for u in net.asked), True)
check("the log names the day", any("IMS of 2026-11-07" in ln for ln in logged.lines), True)

net.asked.clear()
clock.t += 3599
s.picture()
check("not asked again within the hour", net.asked, [])
clock.t += 2
s.picture()
check("after an hour, the listing only: it names the day held", net.asked, [snowice.LISTING.format(year=2026)])

net.asked.clear()
net.down = True
clock.t += 3601
pic = s.picture()
check("NSIDC down: the day held is kept", (pic["available"], pic["date"]), (True, "2026-11-07"))
check("and the page is told", "down" in (pic["error"] or ""), True)
check("and the log says it kept it", any("keeping the IMS of 2026-11-07" in ln for ln in logged.lines), True)

# Kept in the state folder, so a restart while NSIDC is down still draws it
keep = Path(tempfile.mkdtemp(prefix="sitrep-snow-")) / "snowice"
net = Net()
s = snowice.SnowIce(getter=net, clock=Clock(DEC), keep=keep)
s.picture()
check("the day's file is kept in the state folder, and only it", sorted(p.name for p in keep.iterdir()), [NAME])
(keep / "ims2026300_00UTC_24km_v1.3.asc.gz").write_bytes(b"older")
net.down = True
logged.lines.clear()
s2 = snowice.SnowIce(getter=net, clock=Clock(DEC), keep=keep)
pic = s2.picture()
check("started again, NSIDC down: the kept day is drawn, the newest kept",
      (pic["available"], pic["date"], len(pic["snow"]), "down" in (pic["error"] or "")),
      (True, "2026-11-07", len(lines["snow"]), True))
check("  its fill too", s2.fill(), png)
check("  and the log says where it came from",
      any("IMS of 2026-11-07 kept from before this start" in ln for ln in logged.lines), True)
net.down = False
net.asked.clear()
s3 = snowice.SnowIce(getter=net, clock=Clock(DEC), keep=keep)
s3.picture()
check("  NSIDC up: the listing asked, the day it names not fetched again", net.asked,
      [snowice.LISTING.format(year=2026)])
(keep / NAME).write_bytes(b"not a grid")
net.down = True
s4 = snowice.SnowIce(getter=net, clock=Clock(DEC), keep=keep)
check("  a kept file that is not a grid is not drawn, and does not raise", s4.picture()["available"], False)

# The first days of January: this year's listing has nothing yet.
net = Net()
s = snowice.SnowIce(getter=net, clock=Clock(datetime(2027, 1, 1, 6, 0, tzinfo=timezone.utc)))
pic = s.picture()
check("in early January, last year's listing", net.asked,
      [snowice.LISTING.format(year=2027), snowice.LISTING.format(year=2026),
       snowice.LISTING.format(year=2026) + NAME])
check("and its newest day", pic["date"], "2026-11-07")

# --- the server ---


def free_port():
    sock = socket.create_server(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def get(base, path):
    try:
        with urllib.request.urlopen(base + path, timeout=5) as resp:
            return resp.status, resp.headers.get("Content-Type"), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, None, e.read()


cfg = config.load(None)
down = Net()
down.down = True
for name, snow in (("none", None), ("down", snowice.SnowIce(getter=down, clock=Clock(DEC))),
                   ("unit", snowice.SnowIce(getter=Net(), clock=Clock(DEC)))):
    port = free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [], cfg, snow=snow)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port
    code, _, body = get(base, "/api/snowice")
    pic = json.loads(body)
    if name == "none":
        check("a unit without it says so", pic, {"available": False, "why": "not on this unit"})
        check("and serves no fill", get(base, "/api/snowice.png")[0], 404)
    elif name == "down":
        check("nothing yet: the page is told why", (code, pic["available"], "down" in pic["why"]),
              (200, False, True))
        code, _, body = get(base, "/api/snowice.png")
        check("and the fill is unavailable, saying why", (code, "down" in json.loads(body)["error"]),
              (503, True))
    else:
        check("the day served", (code, pic["available"], pic["date"]), (200, True, "2026-11-07"))
        code, kind, body = get(base, "/api/snowice.png")
        check("the fill served as a PNG", (code, kind, body), (200, "image/png", png))
    httpd.shutdown()

finish()
