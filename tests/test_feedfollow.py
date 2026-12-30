"""The feed panel goes to the feed of the alert being shown.

Scott, 2026-12-30: "when a flood warning arrives after the alerts tab
closes, it is posting it to the OP25 feed. It should re-open the alerts
tab to the correct tab to show the reason for the alert, while showing it
on the map. This is the same behavior that should happen when a user
clicks on a specific alert in the tab, when following one type or
another." The panel had put itself away, or was on another feed, and the
warning was to be found only in the list at the right, among the radio's
calls. Proves, in a real browser:

- With the panel on Quakes and its world map up, an event of another
  feed pressed in the list takes the panel to that feed, open, with the
  event's row marked; the world map is left for the map of the event,
  which is selected on it.
- A quake pressed in the list takes the panel back to Quakes and the
  world, and the map does not fly in.
- With the panel put away by itself, a warning that arrives is shown by
  the monitor: the panel opens on Weather with the warning's row marked,
  and the warning is selected on the map.
- When the visit is over the panel is as it was: on Quakes, put away.
- A touch during the visit leaves the panel on the warning's feed.
- With the monitor off, a warning that arrives while the panel has put
  itself away still brings the panel back on Weather, its row marked;
  the map is left alone. A panel open on another feed is left on it.

The events are made up, about Iowa towns that are nobody's.
"""

import json
import threading
import types

from _check import check, finish

import _browser
from sitrep import config, demo, server
from sitrep.events import Event, Store

NOW = 1_800_000_000.0
SOURCES = [("usgs", "Quakes", ""), ("nws", "NWS", "weather"), ("nhc", "Hurricanes", "weather"), ("kaaa", "KAAA 5", "news")]


def source(name, label, group):
    return types.SimpleNamespace(name=name, label=label, group=group,
                                 status=lambda now: {"name": name, "label": label, "group": group or None,
                                                     "state": "live", "events": 0, "error": None})


def ev(src, eid, title, age_min, pos, severity=1, kind="quake"):
    return Event(id=eid, source=src, kind=kind, title=title, time=NOW - 60 * age_min, severity=severity,
                 points=[pos] if pos else [], place="")


store = Store(station=demo.STATION, max_age_hours=48)
for name, _, _ in SOURCES:
    store.replace(name, [], NOW - 7200)
store.replace("usgs", [ev("usgs", "1", "M 3.1 - 5 km N of Ames, Iowa", 200, (42.08, -93.62), 1),
                       ev("usgs", "2", "M 5.4 - Fiji region", 300, (-17.9, 178.4), 2)], NOW - 3600)
store.replace("nws", [ev("nws", "1", "Wind Advisory", 90, (41.60, -93.60), 1, "weather")], NOW - 3600)
store.replace("kaaa", [ev("kaaa", "1", "Barn fire near Nevada, no one hurt", 50, None, 0, "news")], NOW - 3600)

port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [source(*s) for s in SOURCES], config.load(None),
                            clock=lambda: NOW, demo=True)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

PAGE = """new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 8000); while (!f() && Date.now() < t) await nap(50); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 40000);
  const extra = [];
  const realFetch = window.fetch;
  window.fetch = async (u, o) => {
    const r = await realFetch(u, o);
    if (!String(u).includes("api/events") || !extra.length) return r;
    const j = await r.json();
    j.events = extra.concat(j.events);
    return new Response(JSON.stringify(j), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  localStorage.removeItem("sitrep-feedpanel");
  localStorage.removeItem("sitrep-view");
  await until(() => typeof picture !== "undefined" && picture && stationMarker && document.querySelectorAll("#sources .src").length);
  const col = document.getElementById("newscol");
  const chip = (name) => [...document.querySelectorAll("#sources .src")].find(c => c.textContent.startsWith(name));
  const lit = () => [...document.querySelectorAll("#sources .src.on")].map(c => c.textContent.replace(/ \\d+$/, ""));
  const marked = () => [...document.querySelectorAll("#news-col li.sel .nc-title")].map(x => x.textContent.replace(/^NEW/, "").slice(0, 13));
  const world = () => Math.round(256 * Math.pow(2, map.getZoom())) === map.getSize().x;
  const state = () => ({ open: !col.hidden, tag: col.querySelector(".nl-tag").textContent, lit: lit(), marked: marked(), world: world(),
                         selected: (picture.events.find(e => e.key === selected) || {}).title || null });
  const inList = (text) => [...document.querySelectorAll("#list li")].find(li => li.textContent.includes(text));
  document.querySelector('#tiers button[data-tier="all"]').click();
  await nap(1200);
  chip("Quakes").click();
  out.quakes = state();
  inList("Wind Advisory").click();
  await nap(1200);
  out.pressed = state();
  out.pressedZoom = map.getZoom() > 3;
  inList("Fiji").click();
  await nap(300);
  out.quakePressed = state();
  // Put away by itself: hides when quiet, and nothing touched for ten minutes.
  document.getElementById("feed-auto").click();
  feedp.touched = Date.now() - 11 * 60 * 1000;
  drawNews();
  out.away = state();
  await until(() => monitor.seen);
  out.monitorOn = monitor.on;
  monitor.visitMs = 1500;
  const base = picture.events.find(e => e.source === "nws");
  const arrive = async (n, title) => {
    const a = Object.assign({}, base, { key: "nws:test-" + n, title: title, severity: 3, tier: "local", new: true, pinned: false,
                                        time: picture.time, first_seen: picture.time });
    extra.push(a);
    poll();
    await until(() => monitor.visiting === a.key);
    await nap(300);
    return a;
  };
  const flood = await arrive(1, "Flood Warning");
  out.visit = Object.assign(state(), { visiting: monitor.visiting === flood.key });
  await until(() => !monitor.visiting && !monitor.touring, 12000);
  await nap(300);
  out.after = Object.assign(state(), { kept: JSON.parse(localStorage.getItem("sitrep-feedpanel")).sel });
  const second = await arrive(2, "Flash Flood Warning");
  document.getElementById("map").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  await nap(400);
  out.touched = Object.assign(state(), { visiting: monitor.visiting, was: second.title });
  // The monitor off.
  monitor.on = false;
  const quiet = async (n, title) => {
    const a = Object.assign({}, base, { key: "nws:test-" + n, title: title, severity: 3, tier: "local", new: true, pinned: false,
                                        time: picture.time, first_seen: picture.time });
    extra.push(a);
    poll();
    await until(() => monitor.seen.has(a.key));
    await nap(300);
  };
  chip("Quakes").click();
  await quiet(3, "Tornado Watch");
  out.reading = state();
  feedp.touched = Date.now() - 11 * 60 * 1000;
  drawNews();
  const view = [map.getCenter().lat, map.getZoom()];
  out.awayAgain = !col.hidden;
  await quiet(4, "Tornado Warning");
  out.offArrival = Object.assign(state(), { still: view[0] !== map.getCenter().lat || view[1] !== map.getZoom(), visiting: monitor.visiting });
  localStorage.removeItem("sitrep-feedpanel");
  localStorage.removeItem("sitrep-view");
  resolve(JSON.stringify(out));
})"""

if _browser.available():
    raw = _browser.evaluate("http://127.0.0.1:%d/?monitor=on" % port, PAGE, width=1920, height=1080)
    try:
        got = json.loads(raw or "{}")
    except ValueError:
        print("the page answered:", str(raw)[:600])
        got = {}
    check("the test ran to its end", got.get("unfinished"), None)

    def at(name, *keys):
        return tuple((got.get(name) or {}).get(k) for k in keys)

    check("to begin: the panel on Quakes, the world on the map",
          at("quakes", "open", "tag", "lit", "world"), (True, "QUAKES", ["Quakes"], True))
    check("an advisory pressed in the list: the panel on Weather, open, its row marked, the chip lit",
          at("pressed", "open", "tag", "lit", "marked"), (True, "WEATHER", ["Weather"], ["Wind Advisory"]))
    check("  the world map left for the advisory's own, where it is selected",
          at("pressed", "world", "selected") + (got.get("pressedZoom"),), (False, "Wind Advisory", True))
    check("a quake pressed in the list: back to Quakes and the world, its row marked, and no flight in",
          at("quakePressed", "tag", "lit", "world", "marked", "selected"),
          ("QUAKES", ["Quakes"], True, ["M 5.4 - Fiji "], "M 5.4 - Fiji region"))
    check("the panel put away by itself, the map the person's own again", at("away", "open", "world"), (False, False))
    check("the monitor is on", got.get("monitorOn"), True)
    check("a flood warning arrives: the panel opens on Weather with the warning's row marked, shown on the map",
          at("visit", "visiting", "open", "tag", "lit", "marked", "selected"),
          (True, True, "WEATHER", ["Weather"], ["Flood Warning"], "Flood Warning"))
    check("the visit over: the panel as it was, on Quakes and put away, and that is what the display keeps",
          at("after", "open", "lit", "kept", "world"), (False, ["Quakes"], "usgs", False))
    check("a touch during a visit ends it there and leaves the panel on the warning's feed",
          at("touched", "visiting", "open", "tag"), (None, True, "WEATHER"))
    check("the monitor off, a watch arrives while Quakes is being read: the panel is left on Quakes",
          at("reading", "open", "tag"), (True, "QUAKES"))
    check("  the panel put away again by itself", got.get("awayAgain"), False)
    check("  then a warning arrives: the panel comes back on Weather, its row marked, and nothing is visited",
          at("offArrival", "open", "tag", "marked", "visiting"), (True, "WEATHER", ["Tornado Warni"], None))
else:
    check("a browser to try the page in (chromium or chrome on PATH)", False, True)
httpd.shutdown()
finish()
