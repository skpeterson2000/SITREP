"""Road conditions on the Street map, with no network (Scott, 2026-12-11).

Proves:
- Each layer's page is read as the publisher gives it: the Midwest layer's
  class number and the state's own words, the Iowa layer's class by name,
  the line as [lat, lon]; a segment with no class, an inactive one, or one
  with no line is left out, and the state's words are dropped when they
  only repeat the class.
- What leaves the unit: every page asks for the whole layer (where 1=1),
  the same for everyone, never the station's area, and the pages stop at
  the first short one.
- Asked only when a page asks, on a thread of its own, so the first asking
  is answered at once ("asking the state DOTs"); not again within 10
  minutes; a failure keeps the reports held, says so, leaves a line in the
  log, and is not retried for 5 minutes. The reports are kept in the state
  folder, so a start with ArcGIS down still draws them.
- The view: only the segments in it, and zoomed out past FULL_ZOOM only
  those worse than Seasonal.
- The server's /api/roads takes the view and says when a unit has none.
- In a real browser, on the demo: Street draws the roads and a key, the
  radar and snow rows are dimmed there (Scott: the Dark map shows them
  best) and the radar says where it went; a touch on a road opens its
  report at once; Dark takes the roads, the key and their credit away.
"""

import json
import logging
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import config, fetch, roads, server
from sitrep.events import Store

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())


def line(*pts):
    return {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in pts]}


def midwest(c, status="ACTIVE-CURRENT", said="Damp Pavement With Slick Spots", geom=None, name="MN 89"):
    return {"type": "Feature", "geometry": geom if geom is not None else line((48.9, -95.3), (48.99, -95.25)),
            "properties": {"ROUTE_NAME": name, "SEGMENT_NAME": name + ", between MN 11 and Canadian Border",
                           "ROAD_CONDITION": c, "HEADLINE": said, "DESCRIPTION": said,
                           "REPORT_UPDATED": 1797048000000, "STATUS": status, "SOURCE": "Minnesota DOT",
                           "SOURCE_LINK": "https://511mn.org/event/MNSEG-4944810"}}


def iowa(cond, lat=41.59):
    return {"type": "Feature", "geometry": line((lat, -93.78), (lat, -93.70)),
            "properties": {"ROUTE_NAME": "I-235", "LONG_NAME": "I-235, between Exit 122 and Exit 4",
                           "ROAD_CONDITION": cond, "HL_PAVEMENT_CONDITION": cond,
                           "PH_PAVEMENT_CONDITION": None, "CARS_MSG_UPDATE_DATE": 1797044428000}}


def page(*features):
    return json.dumps({"type": "FeatureCollection", "features": list(features)}).encode()


# -- reading a page --
segs, n = roads.parse(page(midwest(2), midwest(1, said="Normal Driving Conditions"), midwest(None),
                           midwest(0), midwest(3, status="INACTIVE-STALE"), midwest(4, geom={})))
check("the Midwest layer: a class, the state's words, the line as [lat, lon]",
      (n, len(segs), segs[0]["c"], segs[0]["said"], segs[0]["line"], segs[0]["src"], segs[0]["link"], segs[0]["t"]),
      (6, 2, 2, "Damp Pavement With Slick Spots", [[[48.9, -95.3], [48.99, -95.25]]], "Minnesota DOT",
       "https://511mn.org/event/MNSEG-4944810", 1797048000.0))
check("  no class, class 0, inactive, or no line: left out", [s["c"] for s in segs], [2, 1])
stale = roads.parse(page(midwest(2, status="ACTIVE-STALE")))[0][0]
check("  a stale report is kept, and marked", stale["stale"], True)
ia, _ = roads.parse(page(iowa("Completely Covered"), iowa("Seasonal"), iowa("Unknown")), iowa=True)
check("the Iowa layer: its class by name, its words dropped when they repeat it",
      [(s["c"], s["said"], s["src"], s["route"]) for s in ia],
      [(3, "", "Iowa DOT", "I-235"), (1, "", "Iowa DOT", "I-235")])
for bad in (b"<html>", b'{"error": {"message": "Invalid query"}}'):
    try:
        roads.parse(bad)
        check("a page that is not one is refused", "parsed", "ValueError")
    except ValueError as e:
        check("a page that is not one is refused: %s" % str(e)[:30], True, True)


# -- what leaves the unit, and when --
class Net:
    """The two layers, as pages; counts what is asked."""

    def __init__(self):
        self.asked = []
        self.down = False
        self.midwest = [midwest(2)] * roads.PAGE + [midwest(1)] * 3
        self.iowa = [iowa("Seasonal"), iowa("Partially Covered", lat=43.0)]

    def __call__(self, url, headers=None, **_):
        self.asked.append(url)
        if self.down:
            raise fetch.FetchError("services.arcgis.com: timed out")
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        rows = self.midwest if "Midwest" in url else self.iowa
        off = int(q["resultOffset"][0])
        return page(*rows[off:off + int(q["resultRecordCount"][0])])


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelname, record.getMessage()))


lines = Lines()
logging.getLogger("sitrep.roads").addHandler(lines)
logging.getLogger("sitrep.roads").setLevel(logging.INFO)
logging.getLogger("sitrep.roads").propagate = False


def settle(r):
    for _ in range(100):
        with r._lock:
            if not r._busy:
                return
        time.sleep(0.02)


net, clock = Net(), Clock(1797048600.0)
r = roads.Roads(getter=net, clock=clock, keep=TMP / "keep")
first = r.view(40, -100, 50, -90, 9)
check("the first asking is answered at once, while the unit asks",
      (first["available"], first["why"], first["busy"]), (False, "asking the state DOTs", True))
settle(r)
qs = [urllib.parse.parse_qs(urllib.parse.urlsplit(u).query) for u in net.asked]
check("every page asks for the whole layer, the same for everyone",
      ({q["where"][0] for q in qs}, any("geometry" in q for q in qs)), ({"1=1"}, False))
check("  pages until a short one: two of the Midwest, one of Iowa",
      [("Midwest" in u, q["resultOffset"][0]) for u, q in zip(net.asked, qs)],
      [(True, "0"), (True, "2000"), (False, "0")])
v = r.view(40, -100, 50, -90, 9)
check("then the view: every segment in it", (v["available"], len(v["segments"])), (True, 2005))
check("  only those in the view", len(r.view(42.5, -94, 43.5, -93, 9)["segments"]), 1)
check("  zoomed out, only those worse than Seasonal",
      (r.view(40, -100, 50, -90, 6)["only_bad"], {s["c"] for s in r.view(40, -100, 50, -90, 6)["segments"]}),
      (True, {2}))
asked = len(net.asked)
clock.t += 300
r.view(40, -100, 50, -90, 9)
settle(r)
check("not asked again within 10 minutes", len(net.asked), asked)
clock.t += 400
net.down = True
lines.lines.clear()
r.view(40, -100, 50, -90, 9)
settle(r)
v = r.view(40, -100, 50, -90, 9)
check("a failure keeps what is held, and says so",
      (v["available"], len(v["segments"]), v["error"]), (True, 2005, "services.arcgis.com: timed out"))
check("  with a line in the log", [lvl for lvl, m in lines.lines if "keeping the reports" in m], ["WARNING"])
asked = len(net.asked)
clock.t += 60
r.view(40, -100, 50, -90, 9)
settle(r)
check("  and is not tried again for 5 minutes", len(net.asked), asked)

again = roads.Roads(getter=net, clock=Clock(clock.t + 3600), keep=TMP / "keep")
v = again.view(40, -100, 50, -90, 9)
settle(again)
check("a start with ArcGIS down draws what the last one kept",
      (v["available"], len(v["segments"]), v["fetched"]), (True, 2005, 1797048600.0))

# -- the server --
cfg = config.load(None)
check("map.roads is on by default", cfg["map"]["roads"], True)


def get(base, path):
    try:
        with urllib.request.urlopen(base + path, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


for name, rd in (("none", None), ("unit", r)):
    port = _browser._free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [], cfg, roads=rd)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port
    if name == "none":
        check("a unit without it says so", get(base, "/api/roads?s=40&w=-100&n=50&e=-90&z=9"),
              (200, {"available": False, "why": "not on this unit"}))
        check("  and its page knows", get(base, "/api/settings")[1]["roads"], False)
    else:
        code, v = get(base, "/api/roads?s=42.5&w=-94&n=43.5&e=-93&z=9")
        check("/api/roads: the segments in the view asked", (code, len(v["segments"]), v["credit"]),
              (200, 1, roads.CREDIT))
        check("  a view that is not numbers is refused", get(base, "/api/roads?s=x")[0], 400)
        check("  and the page knows there are roads", get(base, "/api/settings")[1]["roads"], True)
    httpd.shutdown()
    httpd.server_close()

# -- in a real browser, on the demo --
LOOK = r"""
new Promise(async (resolve) => {
  const nap = (ms) => new Promise(r => setTimeout(r, ms));
  const out = {};
  const count = (sel) => document.querySelectorAll(sel).length;
  const text = (id) => document.getElementById(id).textContent;
  try {
    map.setView([41.59, -93.62], 10, { animate: false });
    for (let i = 0; i < 40 && !count(".leaflet-roads-pane path.road"); i++) await nap(250);
    out.drawn = [count(".leaflet-roads-pane path.road") > 50,
                 count(".leaflet-roads-pane path.road") === count(".leaflet-roads-pane path.road-hit")];
    out.say = text("roads-say");
    out.key = [document.getElementById("roads-key").hidden, document.getElementById("roads-key").children.length];
    out.credit = document.querySelector(".leaflet-control-attribution").textContent.includes("gathered by Iowa DOT");
    out.dim = ["row-radar", "row-snow"].map((id) => [document.getElementById(id).classList.contains("dim"),
      [...document.querySelectorAll("#" + id + " input")].every((i) => i.disabled)]);
    out.radarSay = text("radar-say");
    // A touch on a road, where it is: its own report, at once.
    const hit = [...document.querySelectorAll(".leaflet-roads-pane path.road-hit")].find((p) => {
      const b = p.getBoundingClientRect(); return b.width > 20 && b.left > 50 && b.top > 300; });
    const pt = hit.getPointAtLength(hit.getTotalLength() / 2), m = hit.getScreenCTM();
    const x = pt.x * m.a + m.e, y = pt.y * m.d + m.f;
    const top = document.elementFromPoint(x, y);
    out.top = top === hit;
    const t0 = performance.now();
    top.dispatchEvent(new MouseEvent("click", { bubbles: true, clientX: x, clientY: y }));
    const pop = document.querySelector(".leaflet-popup .road-pop");
    out.pop = pop ? [pop.querySelector("b").textContent !== "", pop.querySelector(".cls").textContent,
                     /^Reported .*, Iowa DOT$/.test(pop.querySelector(".when").textContent),
                     performance.now() - t0 < 200] : null;
    map.closePopup();
    map.setView([41.59, -93.62], 6, { animate: false });
    for (let i = 0; i < 20 && count(".leaflet-roads-pane path.road"); i++) await nap(250);
    out.wide = [text("roads-say").includes("none worse than seasonal"), count(".leaflet-roads-pane path.road")];
    document.querySelector('input[name="mapctl-map"][value="dark"]').click();
    await nap(500);
    out.dark = [count(".leaflet-roads-pane path"), document.getElementById("roads-key").hidden, text("roads-say"),
                document.getElementById("row-radar").classList.contains("dim"),
                document.querySelector(".leaflet-control-attribution").textContent.includes("Iowa DOT"),
                text("radar-say").includes("on the Dark map")];
  } catch (e) { out.error = String(e.stack || e); }
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    port = _browser._free_port()
    empty = TMP / "sitrep.toml"
    empty.write_text("")
    srv = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo", "--demo-town", "Des Moines, IA", "--port", str(port),
                            "--config", str(empty)],
                           cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = "http://127.0.0.1:%d/" % port
        for _ in range(100):
            try:
                urllib.request.urlopen(base + "api/events", timeout=1).read()
                break
            except OSError:
                time.sleep(0.2)
        got = json.loads(_browser.evaluate(base + "?map=street&radar=on&snow=on", LOOK) or "{}")
        check("no error on the page", got.get("error"), None)
        check("Street draws the demo's roads round Des Moines, each with a wider line to touch", got.get("drawn"), [True, True])
        check("  says whose and how old", got.get("say"), "Roads: state DOTs via Iowa DOT, just now")
        check("  with the key and the credit", (got.get("key"), got.get("credit")), ([False, 5], True))
        check("the radar and snow rows dimmed on Street, their switches off limits",
              got.get("dim"), [[True, True], [True, True]])
        check("  the radar, switched on, says where it went", got.get("radarSay"), "Radar: on the Dark map")
        check("a touch on a road lands on it", got.get("top"), True)
        check("  and opens its report at once: its route, class, when and whose",
              got.get("pop"), [True, "Seasonal (normal for the season)", True, True])
        check("zoomed out, only the roads worse than seasonal, and the demo's day had none",
              got.get("wide"), [True, 0])
        check("Dark takes the roads, the key, the line and the credit away, and the radar row back",
              got.get("dark"), [0, True, "", False, False, False])
    finally:
        srv.terminate()
        srv.wait()

finish()
