"""An earthquake's map, and the world map's place in the rotation.

Scott, 2026-12-17: "what are the circumstances that trigger the global or
any earthquake map to cycle with the rotation of maps? Which maps would
best be included?" Nothing did; both were built. Proves, with a saved
ShakeMap (tests/data/shakemap_cont_mmi_us7000u61t.json, the M 5.4 near
Dingxi, China, as the USGS had it that day) and no network:

- The ShakeMap's lines are read weakest first, each with the USGS's own
  color, as [lat, lon]; what is not a line is passed over.
- The unit asks the USGS twice for a quake, once, and keeps the answer:
  a second display asks nothing. A quake with no ShakeMap says so; lines
  that are not at the USGS are not fetched; an id that is none is not
  asked about at all; a USGS that cannot be reached is said, and the last
  good answer kept.
- The server answers only for an earthquake the unit holds, with its
  shaking, the other quakes within 300 km and its tsunami flag; the demo
  asks the USGS nothing.
- The page, when there is a Chromium: the world map is in the turn only
  while a great earthquake or disaster is new, first in it, and can be
  switched off; an earthquake opened shows its lines and its caption, and
  closed, takes them away.
"""

import json
import socket
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from _check import check, finish  # noqa: E402
from sitrep import config, fetch, quakes, server  # noqa: E402
from sitrep.events import Event, Store  # noqa: E402

body = (HERE / "data" / "shakemap_cont_mmi_us7000u61t.json").read_bytes()
got = quakes.lines(body)
check("the ShakeMap's lines: weakest first, each with the USGS's color, as lat and lon",
      ([c["mmi"] for c in got], got[0]["color"], [len(c["lines"]) for c in got],
       all(30 < lat < 40 and 100 < lon < 110 for c in got for line in c["lines"] for lat, lon in line)),
      ([3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0], "#a0e5ff", [2, 2, 2, 1, 1, 1, 1], True))
odd = json.dumps({"features": [
    {"properties": {"value": 4, "color": "javascript:x"}, "geometry": {"type": "LineString",
                                                                       "coordinates": [[10, 20], [11, 21]]}},
    {"properties": {"value": 5}, "geometry": {"type": "Point", "coordinates": [10, 20]}},
    {"properties": {}, "geometry": {"type": "LineString", "coordinates": [[10, 20], [11, 21]]}},
    {"properties": {"value": 6}, "geometry": {"type": "LineString", "coordinates": [[10, 200], [11, 21]]}}, 7]})
check("  a color that is none is white, and what is not a line of a known strength is passed over",
      quakes.lines(odd), [{"mmi": 4.0, "color": "#ffffff", "lines": [[[20.0, 10.0], [21.0, 11.0]]]}])
try:
    quakes.lines("[]")
    said = None
except ValueError as e:
    said = str(e)
check("  what is not a ShakeMap's lines is said to be", said, "not a ShakeMap's lines")

LINES = "https://earthquake.usgs.gov/pdl/products/x/contents/download/cont_mmi.json"


def detail(url=LINES, maxmmi=6.435):
    return json.dumps({"properties": {"products": {"shakemap": [{
        "properties": {"maxmmi": maxmmi}, "contents": {"download/cont_mmi.json": {"url": url}}}]}}}).encode()


asked = []


def getter(url, **kw):
    asked.append(url)
    if url == LINES:
        return body
    if url.endswith("/us7000u61t.geojson"):
        return detail()
    if url.endswith("/small0001.geojson"):
        return json.dumps({"properties": {"products": {"origin": [{}]}}}).encode()
    if url.endswith("/elsewhere1.geojson"):
        return detail("https://example.org/cont_mmi.json")
    raise fetch.FetchError("no route to host")


now = [1000.0]
sh = quakes.Shaking(getter=getter, clock=lambda: now[0])
ans = sh.get("us7000u61t")
check("the unit asks the USGS for the quake and then for the lines it names",
      (ans["available"], ans["max"], ans["felt"], len(ans["contours"]), asked),
      (True, 6.4, "strong", 7, [quakes.DETAIL % "us7000u61t", LINES]))
sh.get("us7000u61t")
check("  and keeps the answer: a second display asks nothing", len(asked), 2)
check("  a quake with no ShakeMap says so, and is not asked about again within the hour",
      (sh.get("small0001"), sh.get("small0001"), len(asked)),
      ({"available": False, "why": "the USGS has drawn no shaking map for this one"},) * 2 + (3,))
check("  lines that are not at the USGS are not fetched",
      (sh.get("elsewhere1")["available"], asked[-1]), (False, quakes.DETAIL % "elsewhere1"))
n = len(asked)
check("  an id that is none is not asked about at all",
      ([sh.get(x)["available"] for x in ("../etc/passwd", "US7000", "", "a" * 30)], len(asked)), ([False] * 4, n))
check("  a USGS that cannot be reached is said", sh.get("offline01"),
      {"available": False, "why": "the USGS could not be asked"})
now[0] += quakes.KEEP_S + 1


def down(url, **kw):
    raise fetch.FetchError("timed out")


sh.getter = down
check("  an hour on and the USGS not answering: the last good answer is still given",
      sh.get("us7000u61t")["available"], True)

NOW = 1797500000.0
store = Store(station=(41.59, -93.62))
store.replace("usgs", [
    Event(id="us7000u61t", source="usgs", kind="quake", title="M 5.4 - 73 km ENE of Dingxi, China", time=NOW,
          severity=2, points=[(35.9, 105.3)], summary="depth 10 km; tsunami flag set: check the tsunami warning centers"),
    Event(id="near1", source="usgs", kind="quake", title="M 4.1", time=NOW, severity=1, points=[(36.5, 106.0)]),
    Event(id="far1", source="usgs", kind="quake", title="M 4.4", time=NOW, severity=1, points=[(10.0, 10.0)]),
], NOW)
store.replace("nws", [Event(id="w1", source="nws", kind="weather", title="Wind Advisory", time=NOW, severity=1,
                            points=[(36.0, 105.0)])], NOW)
snap = store.snapshot(NOW)
check("the other earthquakes within 300 km of one: quakes only, not itself, not the far one",
      quakes.nearby(next(e for e in snap if e["key"] == "usgs:us7000u61t"), snap), 1)


def serve(shaking):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    httpd = server.SitrepServer(("127.0.0.1", port), store, [], config.load(None), clock=lambda: NOW,
                                shaking=shaking)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % port


def ask(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


sh = quakes.Shaking(getter=getter)
httpd, base = serve(sh)
code, got = ask(base + "/api/quake?key=usgs:us7000u61t")
check("the server answers for an earthquake it holds: its shaking, the quakes round it, its tsunami flag",
      (code, got["shaking"]["available"], got["shaking"]["max"], got["nearby"], got["nearby_km"], got["tsunami"]),
      (200, True, 6.4, 1, 300.0, True))
check("  and for nothing else: a weather alert, a quake it does not hold, no key",
      [ask(base + "/api/quake?key=" + k)[0] for k in ("nws:w1", "usgs:nosuch", "")], [404, 404, 404])

import _browser  # noqa: E402

if not _browser.available():
    print("skipped: no Chromium here, so the page's world map and earthquake map are not looked at")
else:
    LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 150));
  for (let i = 0; i < 60 && !(typeof picture !== "undefined" && picture && markers.size); i++) await nap();
  const out = {};
  const t = picture.time;
  const ev = (o) => Object.assign({ lat: 1, lon: 2, severity: 3, time: t - 3600, source: "usgs" }, o);
  out.counts = [worldCounts(ev({})), worldCounts(ev({ source: "gdacs", severity: 4 })),
                worldCounts(ev({ severity: 2 })), worldCounts(ev({ time: t - 49 * 3600 })),
                worldCounts(ev({ source: "wmo", severity: 4 })), worldCounts(ev({ source: "nws", severity: 4 })),
                worldCounts(ev({ lat: null }))];
  out.quiet = rotSlides().includes("world");
  const real = picture.events;
  picture.events = real.concat([ev({ key: "usgs:big", title: "M 7.1 - somewhere", kind: "quake", tier: "global",
                                     severity: 4, near: [], place: "" })]);
  out.joined = rotSlides()[0];
  settings.rotation.world = false;
  out.off = rotSlides().includes("world");
  settings.rotation.world = true;
  const home = [map.getCenter().lat.toFixed(3), map.getZoom()];
  rotSet(true);
  out.onWorld = [rot.slides[rot.i], !!rot.away, map.getZoom() < home[1]];
  out.shownThere = [shown(picture.events[picture.events.length - 1]), shown(real[1])];
  picture.events = real;
  rot.holdUntil = 0; rotStep();
  await nap(300);
  out.back = [rot.slides.includes("world"), !!rot.away, map.getCenter().lat.toFixed(3) === home[0], map.getZoom() === home[1]];
  rotSet(false);
  select("usgs:us7000u61t", false);
  for (let i = 0; i < 40 && !quake.info; i++) await nap();
  out.quake = [quake.key, quake.group ? quake.group.getLayers().length : 0];
  out.cap = document.getElementById("quake-cap").innerText.replace(/\\s+/g, " ");
  map.closePopup();
  await nap(400);
  out.closed = [quake.key, !!quake.group, document.getElementById("quake-cap").hidden];
  resolve(JSON.stringify(out));
})
"""
    seen = json.loads(_browser.evaluate(base + "/?tier=global", LOOK, 1200, 800) or "{}")
    check("the page: the world map is for a great earthquake or disaster that is new: not a moderate one, an old one, "
          "a weather warning, one with no position",
          seen.get("counts"), [True, True, False, False, False, False, False])
    check("  not in the turn on a quiet day; first in it when one arrives; and not when switched off in Settings",
          (seen.get("quiet"), seen.get("joined"), seen.get("off")), (False, "world", False))
    check("  up, the map is the world's, zoomed out, showing what it is up for and nothing else",
          (seen.get("onWorld"), seen.get("shownThere")), (["world", True, True], [True, False]))
    check("  and when it leaves the turn the map is back exactly where it was",
          seen.get("back"), [False, False, True, True])
    check("  an earthquake opened: its lines on the map, on the world's copies to each side too",
          seen.get("quake"), ["usgs:us7000u61t", 30])
    check("  its caption: the strongest shaking in words, the key, the quakes round it, the tsunami flag",
          seen.get("cap"),
          "Shaking strongest 6.4, strong (Mercalli intensity, USGS ShakeMap) 3 3.5 4 4.5 5 5.5 6 1 other quake within "
          "186 mi on the map · TSUNAMI FLAG SET: check the tsunami warning centers")
    check("  closed, the lines and the caption are gone", seen.get("closed"), [None, False, True])
httpd.shutdown()

httpd, base = serve(None)
check("the demo, which has no one to ask, says so and still counts the quakes round it",
      (lambda g: (g["shaking"], g["nearby"]))(ask(base + "/api/quake?key=usgs:us7000u61t")[1]),
      ({"available": False, "why": "the demo asks the USGS nothing"}, 1))
httpd.shutdown()
finish()
