"""A watch or warning near the station takes the distant ones' place.

Scott, 2026-12-21, at a unit whose own area was under a winter storm
watch while the All tab's list was nothing but warnings a thousand miles
off, and whose Regional tab read "3" over "Nothing in this tier right
now": "when the regional area or local area are under a watch or
warning, that should supplant any distant watches or warnings included
in the program".

Proves, in a real browser on the demo, with the picture's events set
here:

- With no watch or warning in the Local or Regional ring, every weather
  alert is on the map and in the list, however far, and nothing says
  otherwise.
- With one, the Weather Service's and the world's weather alerts beyond
  the Regional ring are set aside: not shown, not listed, not in the
  tabs' counts. A far earthquake, a far hurricane, a far alert near a
  place the unit follows and one followed by hand are not.
- A line over the list says what the area is under and how many are set
  aside. Its button shows them again, and sets them aside again.
- An advisory in the ring, which is neither a watch nor a warning, sets
  nothing aside.
- The monitor does not visit a far weather alert while the area is
  under its own, shown or not, and does once it is clear.
- When the area is clear they are back, and the next watch sets them
  aside afresh.
- A display opened with ?far=on sets nothing aside.
- On a wide screen, a tab whose alerts are all on the bar says so in
  place of "Nothing in this tier right now".
"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from _check import check, finish

import _browser

TMP = Path(tempfile.mkdtemp(prefix="sitrep-aside-test-"))
conf = TMP / "sitrep.toml"
conf.write_text("")
port = _browser._free_port()
proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", "--demo-town", "Des Moines, IA",
                         "--port", str(port), "--config", str(conf)], cwd=str(ROOT),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d/" % port
for _ in range(100):
    try:
        urllib.request.urlopen(base + "api/events", timeout=1).read()
        break
    except OSError:
        time.sleep(0.2)

PAGE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 40000);
  await until(() => picture && settings && picture.events.length > 5, 30000);
  poll = async () => {};            // the picture is this test's from here on
  const base = picture;
  const ev = (key, o) => Object.assign({ key: key, id: key, source: "nws", kind: "weather", title: key, severity: 3,
    tier: "national", lat: 40, lon: -110, time: Date.now() / 1000, pinned: false, pin: null, near: [], followed: false,
    distance_km: 1500, summary: "", url: "", track: null, expires: null }, o);
  const FAR = [ev("Winter Storm Warning", {}), ev("Wind Advisory", { severity: 2 }),
               ev("Red warning, Spain", { source: "wmo", tier: "global", lat: 40, lon: -3 })];
  const KEPT = [ev("M 7.1 quake", { source: "usgs", kind: "quake", tier: "global", severity: 4 }),
                ev("Hurricane Far", { source: "nhc", tier: "global" }),
                ev("Flood Warning by a place", { near: ["Cabin"] }),
                ev("Followed Warning", { followed: true })];
  const WATCH = ev("Winter Storm Watch", { tier: "local", lat: 41.7, lon: -93.2, distance_km: 40, pinned: true, pin: "near" });
  const ADVISORY = ev("Winter Weather Advisory", { tier: "regional", severity: 2, lat: 41.9, lon: -93.0, distance_km: 90,
                                                   pinned: true, pin: "near" });
  const set = (evs, t) => { picture = Object.assign({}, base, { events: evs }); tier = t || "all"; drawMarkers(); drawList(); };
  const names = (evs) => evs.map(e => e.key);
  const line = () => { const b = document.getElementById("aside");
    return b.hidden ? null : [b.querySelector("span").textContent, b.querySelector("button").textContent]; };
  const state = () => ({ shown: names(picture.events.filter(shown)),
    list: [...document.querySelectorAll("#list li")].map(li => li.dataset.key).sort(),
    all: +document.querySelector('#tiers [data-tier="all"] b').textContent,
    national: +document.querySelector('#tiers [data-tier="national"] b').textContent, line: line() });

  set(FAR.concat(KEPT));
  out.clear = state();
  set(FAR.concat(KEPT, [ADVISORY]));
  out.advisory = state();
  set(FAR.concat(KEPT, [WATCH]));
  out.under = state();
  out.monitorUnder = FAR.concat(KEPT).map(monitorCounts);
  document.querySelector("#aside button").click();
  out.shownAgain = state();
  out.monitorShown = FAR.map(monitorCounts);
  document.querySelector("#aside button").click();
  out.asideAgain = state().line;
  set(FAR.concat(KEPT, [WATCH, ADVISORY]));
  out.two = line();
  set(FAR.concat(KEPT, [WATCH, ev("Winter Storm Warning near", { title: "Winter Storm Warning", tier: "regional", lat: 42.5,
                                                               lon: -93.0, distance_km: 120, pinned: true, pin: "near" })]));
  out.warning = line();
  set(FAR.concat(KEPT, [WATCH, ADVISORY]));
  document.querySelector("#aside button").click();
  set(FAR.concat(KEPT));
  out.cleared = [state().shown.length, line(), FAR.map(monitorCounts)];
  set(FAR.concat(KEPT, [WATCH]));
  out.afresh = state().line;
  set([FAR[0], WATCH]);
  out.one = line();
  // A tab whose alerts are all on the bar: what the empty list says.
  const wide = RAIL.matches;
  set([WATCH, ADVISORY], "regional");
  const e = document.getElementById("empty");
  out.onBar = [wide, e.hidden, e.textContent, document.querySelector('#tiers [data-tier="regional"] b').textContent];
  set([WATCH], "local");
  out.oneOnBar = e.textContent;
  set([], "local");
  out.nothing = [e.hidden, e.textContent];
  // A display opened with ?far=on sets nothing aside.
  aside.never = true;
  set(FAR.concat(KEPT, [WATCH]));
  out.never = [state().shown.length, line(), FAR.map(monitorCounts)];
  resolve(JSON.stringify(out));
})
"""
try:
    got = json.loads(_browser.evaluate(base, PAGE, width=1920, height=1080) or "{}")
finally:
    proc.terminate()
    proc.wait(timeout=10)

FAR = ["Winter Storm Warning", "Wind Advisory", "Red warning, Spain"]
KEPT = ["M 7.1 quake", "Hurricane Far", "Flood Warning by a place", "Followed Warning"]
check("the page ran to its end", got.get("unfinished"), None)
c = got.get("clear") or {}
check("with the area clear every weather alert is shown and listed, however far, and no line says otherwise",
      (c.get("shown"), c.get("list"), c.get("all"), c.get("line")), (FAR + KEPT, sorted(FAR + KEPT), 7, None))
a = got.get("advisory") or {}
check("an advisory in the ring is neither a watch nor a warning: nothing is set aside",
      (a.get("shown"), a.get("all"), a.get("line")), (FAR + KEPT + ["Winter Weather Advisory"], 8, None))
u = got.get("under") or {}
check("under a watch, the Weather Service's and the world's weather alerts beyond the Regional ring are not shown;"
      " a far earthquake, a far hurricane, an alert near a followed place, a followed one and the watch are",
      u.get("shown"), KEPT + ["Winter Storm Watch"])
check("  nor listed, the watch itself being on the bar of a wide screen", u.get("list"), sorted(KEPT))
check("  nor counted on the tabs", (u.get("all"), u.get("national")), (5, 3))
check("  and a line over the list says what the area is under and how many are set aside, with a button to show them",
      u.get("line"), ["Your area is under a Winter Storm Watch. 3 weather alerts farther off are set aside.", "Show"])
check("the monitor does not visit far weather while the area is under its own; the quake, the hurricane, the alert"
      " by the followed place and the followed one it still does",
      got.get("monitorUnder"), [False, False, False, True, True, True, True])
s = got.get("shownAgain") or {}
check("the button shows them again: on the map, in the list, counted, and the line says so",
      (s.get("shown"), s.get("all"), s.get("line")),
      (FAR + KEPT + ["Winter Storm Watch"], 8,
       ["Your area is under a Winter Storm Watch. 3 weather alerts farther off are shown.", "Set aside"]))
check("  shown, the monitor still leaves them be", got.get("monitorShown"), [False, False, False])
check("  and sets them aside again", got.get("asideAgain"),
      ["Your area is under a Winter Storm Watch. 3 weather alerts farther off are set aside.", "Show"])
check("an advisory beside a watch is not counted with it",
      got.get("two"), ["Your area is under a Winter Storm Watch. 3 weather alerts farther off are set aside.", "Show"])
check("a warning in the ring is named before a nearer watch", got.get("warning"),
      ["Your area is under a Winter Storm Warning and 1 more. 3 weather alerts farther off are set aside.", "Show"])
check("when the area is clear they are back, the line gone, and the monitor visits the far warning again",
      got.get("cleared"), [7, None, [True, False, False]])
check("the next watch sets them aside afresh, though they had been shown", got.get("afresh"),
      ["Your area is under a Winter Storm Watch. 3 weather alerts farther off are set aside.", "Show"])
check("one alert set aside is said in the singular", got.get("one"),
      ["Your area is under a Winter Storm Watch. 1 weather alert farther off is set aside.", "Show"])
check("on a wide screen a tab whose alerts are all on the bar says so, not that there is nothing",
      got.get("onBar"), [True, False, "The 2 alerts here are on the bar under the map.", "2"])
check("  one alert in the singular", got.get("oneOnBar"), "The one alert here is on the bar under the map.")
check("  and an empty ring still says there is nothing", got.get("nothing"), [False, "Nothing in this tier right now."])
check("a display opened with ?far=on sets nothing aside, says nothing, and its monitor visits far weather",
      got.get("never"), [8, None, [True, False, False]])
finish()
