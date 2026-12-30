"""The Quakes feed's world map: the whole world once, every earthquake in
its severity's color, beating by how long ago it struck.

Scott, 2026-12-30: "when a user selects Quakes, the map should switch to
the global view (zoomed to include as little overlap as possible ...).
The quakes should be represented on the map with their corresponding
alert color, and current activity can flash or blink (maybe a progression
from flash to blink to steady?) to indicate timeliness of the area in
review." Proves, in a real browser:

- Before the chip is pressed the map is the tab's own view, and an
  earthquake far outside the tab's ring is not on it.
- Quakes pressed: the world is exactly as wide as the map, so none of it
  is drawn twice, and every earthquake held is on the map, wherever it
  is. What is not an earthquake is off the map; the list at the right
  keeps what its tab shows. The base map is drawn to that same width,
  edge to edge (it was not, on the Pi, when it redrew itself).
- Each dot is in its severity's color. One that struck in the last hour
  flashes, one of the last six hours blinks slowly, an older one is
  steady; the flash changes twice as often as the slow blink.
- The panel says what the beats mean.
- An entry pressed in the panel opens there and the world stays in view.
- Another chip pressed, or the panel put away, brings back the view that
  was left; a tab chosen while the world was up is framed instead.
- The view left is the one kept for next time, never the world.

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
store.replace("usgs", [ev("usgs", "1", "M 3.1 - 5 km N of Ames, Iowa", 20, (42.08, -93.62), 1),
                       ev("usgs", "2", "M 5.4 - Fiji region", 200, (-17.9, 178.4), 2),
                       ev("usgs", "3", "M 6.3 - near Santiago, Chile", 900, (-33.4, -70.6), 3),
                       ev("usgs", "4", "M 7.1 - Hokkaido, Japan region", 59, (43.0, 142.0), 4)], NOW - 900)
store.replace("nws", [ev("nws", "1", "Winter Storm Warning", 30, (41.60, -93.60), 3, "alert")], NOW - 900)
store.replace("kaaa", [ev("kaaa", "1", "Barn fire near Nevada, no one hurt", 50, None, 0, "news")], NOW - 900)

port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [source(*s) for s in SOURCES], config.load(None),
                            clock=lambda: NOW, demo=True)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

PAGE = """(async () => {
  const until = async (what) => { for (let i = 0; i < 100 && !what(); i++) await new Promise(r => setTimeout(r, 50)); };
  const wait = (ms) => new Promise(r => setTimeout(r, ms));
  const chip = (name) => [...document.querySelectorAll("#sources .src")].find(c => c.textContent.startsWith(name));
  const view = () => [+map.getCenter().lat.toFixed(2), +map.getCenter().lng.toFixed(2), +map.getZoom().toFixed(3)];
  const title = (key) => (picture.events.find(e => e.key === key) || {}).title || key;
  const dots = () => Object.fromEntries([...markers.entries()].filter(([, m]) => m.getElement && m.getElement()).map(([k, m]) =>
    [title(k).slice(0, 5), [m.options.color, BEATS.find(c => m.getElement().classList.contains(c)) || "steady"]]));
  const onMap = () => [...markers.keys()].map(k => title(k).slice(0, 5)).sort();
  localStorage.removeItem("sitrep-feedpanel");
  localStorage.removeItem("sitrep-view");
  await until(() => typeof picture !== "undefined" && picture && document.querySelectorAll("#sources .src").length && stationMarker);
  const out = {};
  document.querySelector('#tiers button[data-tier="regional"]').click();
  await wait(1200);                                  // the flight to the ring
  out.before = { view: view(), onMap: onMap(), key: document.getElementById("feed-key").hidden };
  const home = view();
  chip("Quakes").click();
  const world = 256 * Math.pow(2, map.getZoom());
  out.world = { width: Math.round(world), map: map.getSize().x, center: view().slice(0, 2), onMap: onMap(), dots: dots(),
                list: [...document.querySelectorAll("#list li .title")].map(t => t.textContent.slice(0, 5)).sort(),
                key: [document.getElementById("feed-key").hidden, document.getElementById("feed-key").textContent],
                saved: localStorage.getItem("sitrep-view") && JSON.parse(localStorage.getItem("sitrep-view")).zoom };
  await wait(700);                                   // the base map redraws itself as its files arrive
  const cans = [...document.querySelectorAll("#map .leaflet-tile-pane canvas")].map(c => c.getBoundingClientRect());
  const box = document.getElementById("map").getBoundingClientRect();
  out.ground = { width: [...new Set(cans.map(r => Math.round(r.width)))],
                 left: Math.round(Math.min(...cans.map(r => r.left)) - box.left),
                 right: Math.round(Math.max(...cans.map(r => r.right)) - box.left), map: Math.round(box.width) };
  // The beats: how often each dot's .hi changes over 3.4 seconds.
  const count = {};
  const els = Object.fromEntries([...markers.entries()].map(([k, m]) => [title(k).slice(0, 5), m.getElement()]));
  const last = {};
  for (let t = 0; t < 68; t++) {
    for (const [k, e] of Object.entries(els)) {
      const hi = e.classList.contains("hi");
      if (last[k] !== undefined && last[k] !== hi) count[k] = (count[k] || 0) + 1;
      last[k] = hi;
    }
    await wait(50);
  }
  out.changes = count;
  [...document.querySelectorAll("#news-col li")].find(li => li.textContent.includes("Fiji")).click();
  await wait(300);
  out.pressed = { selected: title(selected).slice(0, 5), zoom: +map.getZoom().toFixed(3) === +Math.log2(map.getSize().x / 256).toFixed(3),
                  popup: !!document.querySelector(".leaflet-popup") };
  chip("Weather").click();
  out.left = { view: view(), home: home, onMap: onMap(), key: document.getElementById("feed-key").hidden };
  chip("Quakes").click();
  out.again = Math.round(256 * Math.pow(2, map.getZoom())) === map.getSize().x;
  chip("Quakes").click();                            // the lit chip of an open panel: put away
  out.away = { view: view(), panel: !document.getElementById("newscol").hidden };
  chip("Quakes").click();
  document.querySelector('#tiers button[data-tier="local"]').click();
  out.tabbed = Math.round(256 * Math.pow(2, map.getZoom())) === map.getSize().x;
  chip("Weather").click();
  out.framed = { zoom: map.getZoom(), tier: tier, center: view().slice(0, 2) };
  localStorage.removeItem("sitrep-feedpanel");
  localStorage.removeItem("sitrep-view");
  return JSON.stringify(out);
})()"""

SEV = {1: "#4c8dff", 2: "#e3b341", 3: "#f0883e", 4: "#ff4d4f"}
if _browser.available():
    raw = _browser.evaluate("http://127.0.0.1:%d/?tier=regional" % port, PAGE, width=1920, height=1080)
    try:
        got = json.loads(raw or "{}")
    except ValueError:
        print("the page answered:", str(raw)[:600])
        got = {}
    b, w = got.get("before", {}), got.get("world", {})
    check("before: the map is the Regional tab's, with the near earthquake and the warning, and no key in the panel",
          (b.get("onMap"), b.get("key")), (["M 3.1", "Winte"], True))
    check("Quakes pressed: the world is exactly as wide as the map, so none of it is drawn twice",
          w.get("width"), w.get("map"))
    check("centered on the Greenwich meridian, a little north", w.get("center"), [20, 0])
    g = got.get("ground", {})
    check("the base map is four tiles across, scaled to the same width, edge to edge of the map",
          (g.get("width"), g.get("left"), g.get("right")), ([g.get("map", 0) // 4], 0, g.get("map")))
    check("every earthquake held is on the map, wherever it is, and nothing else is",
          w.get("onMap"), ["M 3.1", "M 5.4", "M 6.3", "M 7.1"])
    check("the list at the right keeps what its tab shows: the near one, and not the three far away (the warning is pinned)",
          w.get("list"), ["M 3.1"])
    dots = w.get("dots", {})
    check("each dot is in its severity's color", {k: v[0] for k, v in dots.items()},
          {"M 3.1": SEV[1], "M 5.4": SEV[2], "M 6.3": SEV[3], "M 7.1": SEV[4]})
    check("struck 20 and 59 minutes ago: flashing; 3 hours 20: blinking slowly; 15 hours: steady",
          {k: v[1] for k, v in dots.items()}, {"M 3.1": "flash", "M 5.4": "slow", "M 6.3": "steady", "M 7.1": "flash"})
    c = got.get("changes", {})
    check("the flash changes about every 0.4 s, the slow blink every 1.6 s, the steady dot never",
          (6 <= c.get("M 3.1", 0) <= 10, 1 <= c.get("M 5.4", 0) <= 3, c.get("M 6.3", 0)), (True, True, 0))
    check("the panel says what the beats mean",
          w.get("key"), [False, "On the map: flashing, struck in the last hour; blinking, in the last 6 hours; "
                                "steady, older. The color is the severity."])
    check("the world is not kept as the person's view", w.get("saved") == b.get("view", [0, 0, 0])[2] or w.get("saved") is None, True)
    check("an entry pressed in the panel opens there, and the world stays in view",
          got.get("pressed"), {"selected": "M 5.4", "zoom": True, "popup": True})
    left = got.get("left", {})
    check("another chip pressed: the view that was left is back, its events with it, the key gone",
          (left.get("view"), left.get("onMap"), left.get("key")), (left.get("home"), ["M 3.1", "Winte"], True))
    check("Quakes again: the world again", got.get("again"), True)
    check("the panel put away by its chip: the view that was left, again",
          (got.get("away", {}).get("view"), got.get("away", {}).get("panel")), (left.get("home"), False))
    check("a tab chosen while the world is up leaves the world up", got.get("tabbed"), True)
    f = got.get("framed", {})
    check("and is framed when the world is left: Local, closer in than Regional was",
          (f.get("tier"), f.get("zoom", 0) > left.get("home", [0, 0, 99])[2]), ("local", True))
else:
    check("a browser to test with (chromium or google-chrome on PATH)", False, True)

finish()
