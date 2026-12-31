"""The monitor keeps the map at home when home has trouble, and a visit
never strands the map far away.

Scott, 2026-12-31, with slick roads at home and a storm in California:
"why does it seem like my map spends an inordinate amount of time in
California? Roads are declining WHERE I AM and I am looking at a spot
almost 2000 miles away with no way to see what's important to me? That's
regression." Two causes. The monitor held far weather back only while
the area was under a watch or a warning, and slick roads come as a
Special Weather Statement, which is neither. And any touch during a
visit, a chip or the panel as much as the map, left the map on the
visited place for good: every later visit went back to it. Proves, in a
real browser:

- With nothing wrong at home, a warning far away is visited.
- A touch on a chip during the visit ends it, the panel stays on what
  was pressed, and the map goes home. When the chip is Quakes, whose
  panel puts the world on the map, the view kept to come back to is the
  person's own and not the place being visited: that was how a display
  came to rest on Nevada.
- A touch on the map during a visit leaves the map there; untouched for
  three minutes it goes back to the person's view. A touch meanwhile
  starts the three minutes again.
- A visit that begins while the map is still out there goes back to the
  person's view, not to the place the last visit left it.
- With a Special Weather Statement of moderate severity inside the
  Regional ring, a warning far away is not visited, and the monitor says
  why; one near the station still is.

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
SOURCES = [("usgs", "Quakes", ""), ("nws", "NWS", "weather"), ("nhc", "Hurricanes", "weather")]


def source(name, label, group):
    return types.SimpleNamespace(name=name, label=label, group=group,
                                 status=lambda now: {"name": name, "label": label, "group": group or None,
                                                     "state": "live", "events": 0, "error": None})


store = Store(station=demo.STATION, max_age_hours=48)
for name, _, _ in SOURCES:
    store.replace(name, [], NOW - 7200)
store.replace("nws", [Event(id="1", source="nws", kind="weather", title="Air Quality Alert", time=NOW - 5400, severity=1,
                            points=[(41.60, -93.60)], place="")], NOW - 3600)
store.replace("usgs", [Event(id="1", source="usgs", kind="quake", title="M 3.1 - 5 km N of Ames, Iowa", time=NOW - 9000,
                             severity=1, points=[(42.08, -93.62)], place="")], NOW - 3600)

port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [source(*s) for s in SOURCES], config.load(None),
                            clock=lambda: NOW, demo=True)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

PAGE = """new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 8000); while (!f() && Date.now() < t) await nap(50); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 50000);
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
  await until(() => typeof picture !== "undefined" && picture && stationMarker && monitor.seen);
  const chip = (name) => [...document.querySelectorAll("#sources .src")].find(c => c.textContent.startsWith(name));
  const v = () => [+map.getCenter().lat.toFixed(1), +map.getCenter().lng.toFixed(1), map.getZoom()];
  const tag = () => document.querySelector("#newscol .nl-tag").textContent;
  const touch = (el) => el.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  document.querySelector('#tiers button[data-tier="regional"]').click();
  await nap(1500);
  out.home = v();
  monitor.visitMs = 60000;
  const base = picture.events.find(e => e.source === "nws");
  let n = 0;
  const make = (title, lat, lon, tier, severity) => Object.assign({}, base, {
    key: "nws:test-" + (++n), title: title, severity: severity, tier: tier, lat: lat, lon: lon, mark: null, new: true,
    pinned: false, distance_km: tier === "national" ? 2400 : 40, time: picture.time, first_seen: picture.time });
  const arrive = async (ev, visited) => {
    extra.push(ev); poll();
    await until(() => monitor.seen.has(ev.key));
    if (visited) await until(() => monitor.visiting === ev.key, 4000);
    await nap(1300);                                // the flight there
    return ev;
  };
  const far1 = await arrive(make("Flood Warning", 38.5, -119.5, "national", 3), true);
  out.visit = [monitor.visiting === far1.key, v()];
  touch(chip("Quakes")); chip("Quakes").click();
  await nap(1500);
  // Quakes puts the world up; the view it keeps to come back to is the person's.
  out.chipTouch = [monitor.visiting, rot.away ? [+rot.away.center.lat.toFixed(1), +rot.away.center.lng.toFixed(1), rot.away.zoom] : v(),
                   tag(), !!monitor.stray];
  chip("Weather").click(); await nap(1500);
  out.homeAgain = v();
  const far2 = await arrive(make("Winter Storm Warning", 39.5, -120.0, "national", 3), true);
  touch(document.querySelector("#map .leaflet-pane"));
  await nap(400);
  out.mapTouch = [monitor.visiting, v(), !!monitor.stray, STRAY_MS];
  const t1 = monitor.stray.timer;
  touch(document.querySelector("#map .leaflet-pane"));
  out.waitAgain = monitor.stray.timer !== t1;
  const far3 = await arrive(make("Blizzard Warning", 39.0, -120.2, "national", 4), true);
  out.visitFromThere = [monitor.visiting === far3.key, !!monitor.stray,
                        [+monitor.home.center.lat.toFixed(1), +monitor.home.center.lng.toFixed(1), monitor.home.zoom]];
  touch(document.querySelector("#map .leaflet-pane"));
  await nap(300);
  strayHome();                                      // the three minutes, over
  await nap(1500);
  out.strayHome = [v(), monitor.stray];
  // Trouble at home: slick roads, as the NWS says it.
  extra.push(make("Special Weather Statement", 41.9, -93.4, "regional", 2));
  poll();
  await until(() => !!monitor.visiting, 4000);      // the statement is news at home: shown, then over
  monitorEnd(true); await nap(1500);
  out.trouble = homeTrouble();
  const far4 = await arrive(make("Flood Warning", 38.0, -121.0, "national", 3), false);
  out.held = [monitor.visiting, v(), document.getElementById("monitor-say").textContent];
  const near = await arrive(make("Winter Storm Warning", 41.7, -93.7, "local", 3), true);
  out.near = monitor.visiting === near.key || monitor.seen.has(near.key) && monitorCounts(near);
  out.farCounts = [monitorCounts(far4), monitorCounts(near)];
  localStorage.removeItem("sitrep-feedpanel");
  localStorage.removeItem("sitrep-view");
  resolve(JSON.stringify(out));
})"""

if _browser.available():
    raw = _browser.evaluate("http://127.0.0.1:%d/?monitor=on&tier=regional" % port, PAGE, width=1920, height=1080)
    try:
        got = json.loads(raw or "{}")
    except ValueError:
        print("the page answered:", str(raw)[:600])
        got = {}
    check("the test ran to its end", got.get("unfinished"), None)
    home = got.get("home")
    check("nothing wrong at home: a flood warning far away is visited, and the map goes there",
          (got.get("visit") or [None, None])[0], True)
    check("  2,000 km from home", abs(((got.get("visit") or [0, [0, 0, 0]])[1][1]) - (home or [0, 0])[1]) > 15, True)
    c = got.get("chipTouch") or [1, None, None, None]
    check("a chip pressed during the visit: the visit ends, the panel is on the chip pressed, and the view kept is home",
          (c[0], c[1], c[2], c[3]), (None, home, "QUAKES", False))
    check("  leaving Quakes, the map is home, not where the visit was", got.get("homeAgain"), home)
    m = got.get("mapTouch") or [1, None, None, None]
    check("the map touched during a visit: the visit ends and the map stays there, to go home in three minutes untouched",
          (m[0], m[1] != home, m[2], m[3]), (None, True, True, 180000))
    check("  touched again, the three minutes start again", got.get("waitAgain"), True)
    f = got.get("visitFromThere") or [None, None, None]
    check("a visit that begins while the map is out there goes back to the person's view, not to that place",
          (f[0], f[1], f[2]), (True, False, home))
    check("three minutes untouched: the map is back on the person's view", got.get("strayHome"), [home, None])
    check("a Special Weather Statement of moderate severity in the Regional ring is trouble at home", got.get("trouble"), True)
    h = got.get("held") or [1, None, ""]
    check("then a flood warning far away is not visited: the map stays home, and the monitor says why",
          (h[0], h[1], h[2]), (None, home, "Monitor: far weather waits while the roads or the weather near you need the map"))
    check("the far one does not count and one near the station still does", got.get("farCounts"), [False, True])
else:
    check("a browser to try the page in (chromium or chrome on PATH)", False, True)
httpd.shutdown()
finish()
