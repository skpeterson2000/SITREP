"""A weather alert's visit shows its maps in turn, and the visit has buttons.

Scott, 2026-12-16: "When weather related alerts arrive, (eg 'Tornado',
'Severe Thunderstorm', 'Blizzard', etc. ) I'd like the map screen to cycle
through the pertinent maps before returning to the home page. For times
that this monitoring is not needed or obtrusive, we should add buttons to
turn it off (might already have that?), and one to ignore a current
warning (returns to home screen and may be asked to ignore updates for
this storm front." And of the alerts' new voice: "a bit louder than the
rest of the program."

Proves, in a real browser on the demo:

- The words of an alert's title name its maps: a blizzard the radar, wind
  and temperature; a tornado the radar and clouds; a wind chill the
  temperature and wind; fog none; and only a weather alert has any.
- A weather alert's visit shows each map in turn, the caption saying
  which and what for, lasts as long as the maps take, and leaves the
  map's layers as they were.
- A weather alert whose place is already on the map is visited too.
- The bar on the map names the alert, with Ignore and Monitor off;
  touching the bar does not end the visit as a touch of the map does.
- Ignore ends the visit, and of a weather alert asks about its storm. Yes:
  a later alert of that kind of weather sharing a county, or near it, gets
  no visit, and the storm is followed to the new place; another kind of
  weather there is still shown. The Map button's panel says the storm and
  Stop ends it. An alert that is not weather is not asked about.
- Monitor off on the bar turns the Monitor switch off, and it is kept.
- An alert that arrives while the map is flying back from a visit is
  judged against the view it is going back to, not the ground it crosses,
  and its visit goes back there too.
- [voice] alert_level, a percent, reaches the page as a factor, kept
  between 10 and 150; 100 when not given.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="sitrep-wxvisit-test-"))


def start(conf):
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
    return proc, base


def level(text):
    conf = TMP / "level.toml"
    conf.write_text(text)
    proc, base = start(conf)
    try:
        return json.loads(urllib.request.urlopen(base + "api/settings", timeout=10).read()).get("alert_level")
    finally:
        proc.terminate()
        proc.wait(timeout=10)


check("the alerts' level: 100 percent when not given", level(""), 1.0)
check("  70 percent is 0.7 to the page", level("[voice]\nalert_level = 70\n"), 0.7)
check("  kept between 10 and 150", (level("[voice]\nalert_level = 0\n"), level("[voice]\nalert_level = 900\n")),
      (0.1, 1.5))

VISITS = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const extra = [];
  const realFetch = window.fetch;
  window.fetch = async (u, o) => {
    const r = await realFetch(u, o);
    if (!String(u).includes("api/events") || !extra.length) return r;
    const j = await r.json();
    j.events = extra.concat(j.events);
    return new Response(JSON.stringify(j), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 50000);     // what it got to, not a silence
  await until(() => picture && stationMarker && monitor.seen && settings, 30000);
  const w = (title, kind) => { const r = wxRule({ kind: kind || "weather", title }); return r ? r[0] + ": " + wxMaps({ kind: kind || "weather", title }).join(" ") : "none"; };
  out.rules = ["Blizzard Warning", "Winter Storm Watch", "Tornado Warning", "Severe Thunderstorm Warning", "Flood Warning",
               "Wind Chill Warning", "High Wind Warning", "Gale Warning", "Hurricane Warning", "Dense Fog Advisory"].map(t => w(t));
  out.notWeather = w("Tornado Warning", "quake");

  document.querySelector('#tiers button[data-tier="regional"]').click();     // Seattle off the map
  await nap(1500);
  monitor.visitMs = 1500;
  monitor.wxMs = 1200;
  const base = picture.events.find(e => e.source === "nws" && e.lat !== null);
  const home = map.getCenter();
  let n = 0;
  const arrive = async (over) => {
    const ev = Object.assign({}, base, { key: "nws:test-" + (++n), kind: "weather", severity: 4, tier: "national",
      mark: null, counties: [], shape: [], figure: null, icon: "", new: true, pinned: false,
      time: picture.time, first_seen: picture.time }, over);
    extra.push(ev);
    poll();
    await until(() => monitor.seen.has(ev.key));
    await nap(200);
    return ev;
  };
  const bar = document.getElementById("mon-bar"), cap = document.getElementById("rot-cap");
  const press = (text) => { const b = Array.from(bar.querySelectorAll("button")).find(x => x.textContent === text); if (b) b.click(); return !!b; };
  const layers = () => Object.entries(layersNow()).filter(([, v]) => v).map(([k]) => k).join(" ");

  // A blizzard off the map: its maps in turn.
  const before = layers(), visits0 = monitor.visits;
  const bliz = await arrive({ title: "Blizzard Warning", place: "King, WA", lat: 47.6, lon: -122.3 });
  out.blizzard = { visiting: monitor.visiting === bliz.key, maps: monitor.wx && monitor.wx.maps.join(" "), seen: [] };
  out.bar = { hidden: bar.hidden, what: (bar.querySelector(".mb-what") || {}).textContent,
              buttons: Array.from(bar.querySelectorAll("button")).map(b => b.textContent) };
  const t0 = Date.now();
  while (monitor.visiting === bliz.key && Date.now() - t0 < 15000) {
    const now = layers() + " | " + cap.querySelector(".rc-head").textContent;
    if (out.blizzard.seen[out.blizzard.seen.length - 1] !== now) out.blizzard.seen.push(now);
    await nap(100);
  }
  out.blizzard.lasted = Date.now() - t0 >= 3000;
  await nap(300);
  out.blizzard.after = [monitor.wx, layers() === before, bar.hidden];

  // A thunderstorm where the map already is: visited too. The bar is not a touch that ends it.
  const here = { lat: home.lat, lon: home.lng };
  monitor.visitMs = 60000;
  const storm = await arrive(Object.assign({ title: "Severe Thunderstorm Warning", place: "Polk, IA", counties: ["19153"] }, here));
  out.inView = monitor.visiting === storm.key;
  bar.querySelector(".mb-what").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  await nap(200);
  out.barTouch = monitor.visiting === storm.key;
  // Ignore: the visit over, and the question; Yes.
  press("Ignore");
  await nap(300);
  out.ignored = [monitor.visiting, !!monitor.ask, (bar.querySelector(".mb-ask .mb-what") || {}).textContent];
  press("Yes");
  await nap(200);
  out.storms = monitor.storms.map(s => [s.family, s.title, s.counties.join(" ")]);
  out.stormSay = document.getElementById("storm-say").textContent.replace(/until .*$/, "until");
  out.kept = JSON.parse(localStorage.getItem("sitrep-storms")).length;
  // Its news: the next county over, sharing one; then a tornado warning 100 km on, no county shared.
  const v1 = monitor.visits;
  await arrive(Object.assign({ title: "Severe Thunderstorm Warning", place: "Polk, IA; Story, IA", counties: ["19153", "19169"] }, here));
  await arrive({ title: "Tornado Warning", place: "Marshall, IA", counties: ["19127"], lat: home.lat + 0.6, lon: home.lng + 0.9 });
  out.news = [monitor.visits - v1, monitor.visiting, monitor.storms[0].counties.join(" "), monitor.storms[0].points.length];
  // Another kind of weather there is shown.
  const cold = await arrive(Object.assign({ title: "Wind Chill Warning", place: "Polk, IA", counties: ["19153"] }, here));
  out.otherKind = [monitor.visiting === cold.key, monitor.wx && monitor.wx.maps.join(" ")];
  press("Ignore");
  await nap(200);
  press("No");
  await nap(200);
  out.no = [monitor.storms.length, !!monitor.ask, bar.hidden];
  // Stop, in the panel.
  document.querySelector("#storm-say button").click();
  await nap(200);
  out.stopped = [monitor.storms.length, document.getElementById("storm-say").textContent, localStorage.getItem("sitrep-storms")];
  // An alert that is not weather: the bar, no maps, and no question.
  const quake = await arrive({ title: "M 6.1 - near Seattle", kind: "quake", source: "usgs", place: "", lat: 47.6, lon: -122.3 });
  out.quake = [monitor.visiting === quake.key, monitor.wx, bar.hidden];
  press("Ignore");
  await nap(200);
  out.quakeIgnored = [monitor.visiting, !!monitor.ask];
  await nap(1500);
  const c = map.getCenter();
  out.homeKept = [Math.abs(c.lat - home.lat) < 0.1, Math.abs(c.lng - home.lng) < 0.1];
  // A touch of the map still ends a visit; and Monitor off.
  const again = await arrive({ title: "Blizzard Warning", place: "King, WA", lat: 47.6, lon: -122.3 });
  document.getElementById("map").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  await nap(200);
  out.mapTouch = [monitor.visiting, monitor.wx];
  const last = await arrive({ title: "Tornado Warning", place: "King, WA", lat: 47.6, lon: -122.3 });
  out.lastVisit = monitor.visiting === last.key;
  press("Monitor off");
  await nap(300);
  out.off = [monitor.on, monitor.visiting, monitor.wx, localStorage.getItem("sitrep-monitor"),
             document.querySelector('input[name="mapctl-monitor"][value="off"]').checked, bar.hidden];
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    empty = TMP / "empty.toml"
    empty.write_text("")
    proc, base = start(empty)
    try:
        got = json.loads(_browser.evaluate(base + "?far=on&monitor=on&map=dark", VISITS, gesture=True) or "{}")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    check("an alert's title names its maps",
          got.get("rules"),
          ["winter: radar wind temperature", "winter: radar wind temperature", "storm: radar clouds",
           "storm: radar clouds", "storm: radar clouds", "cold: temperature wind", "wind: wind radar",
           "wind: wind radar", "tropical: radar clouds wind", "none"])
    check("  and only a weather alert has any", got.get("notWeather"), "none")
    b = got.get("blizzard") or {}
    check("a blizzard off the map is visited with its maps", (b.get("visiting"), b.get("maps")),
          (True, "radar wind temperature"))
    check("  each shown in turn, the caption saying which and what for", b.get("seen"),
          ["radar snow | Radar1 of 3for the Blizzard Warning", "wind | Wind2 of 3for the Blizzard Warning",
           "temperature | Temperature3 of 3for the Blizzard Warning"])
    check("  the visit as long as its maps take", b.get("lasted"), True)
    check("  and the map's layers as they were after it, the bar gone", b.get("after"), [None, True, True])
    check("the bar names the alert, with Ignore and Monitor off", got.get("bar"),
          {"hidden": False, "what": "Blizzard Warning · King, WA", "buttons": ["Ignore", "Monitor off"]})
    check("a weather alert already on the map is visited too", got.get("inView"), True)
    check("  touching the bar does not end the visit", got.get("barTouch"), True)
    check("Ignore ends the visit and asks about the storm", got.get("ignored"),
          [None, True, "Ignore updates for this storm too? Severe Thunderstorm Warning, Polk, IA"])
    check("  Yes: the storm is kept, by this display", (got.get("storms"), got.get("kept")),
          ([["storm", "Severe Thunderstorm Warning", "19153"]], 1))
    check("  and said under Map", got.get("stormSay"),
          "Monitor: ignoring updates for the Severe Thunderstorm Warning, Polk, IA, until")
    check("  its news gets no visit: a shared county, then a tornado warning near it; the storm followed there",
          got.get("news"), [0, None, "19153 19169 19127", 2])
    check("  another kind of weather there is shown", got.get("otherKind"), [True, "temperature wind"])
    check("  No: nothing more is ignored, and the question goes", got.get("no"), [1, False, True])
    check("  Stop ends it", got.get("stopped"), [0, "", "[]"])
    check("an alert that is not weather: the bar, no maps", got.get("quake"), [True, None, False])
    check("  and Ignore asks nothing", got.get("quakeIgnored"), [None, False])
    check("  after visits that began while the map was flying back, it is where it was left", got.get("homeKept"),
          [True, True])
    check("a touch of the map ends a weather visit and its maps", got.get("mapTouch"), [None, None])
    check("Monitor off on the bar: the switch off, kept, the visit over",
          (got.get("lastVisit"), got.get("off")), (True, [False, None, None, "off", True, True]))

import shutil
shutil.rmtree(TMP, ignore_errors=True)
finish()
