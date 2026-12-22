"""The map's clouds, temperature and wind, and a display that shows its maps in turn.

Scott, 2026-12-12: "something that is flexible and adapts to situations
in addition to a few 'standard' maps that provide awareness. Something
like a temperature map ... a cloud cover map that shows the clouds and
types as an overlay." Proves, in a real browser on the demo (its clouds
and temperature are saved pictures of 2026-12-12):

- The clouds are painted from the infrared and the temperature
  together: clear warm ground left out; a cloud's top as cold as about
  -20 C or warmer is low, colder middle, colder than about -40 C high;
  and clear snow on a winter night, as cold as a low cloud, is not drawn
  as one, because the air above it is nearly as cold. Without a
  temperature, a rough stand-in is used, and the map says so.
- With Clouds or Temps on in the panel, the map says which and how old
  by SITREP's clock (the demo's runs on a saved day), with a key: the
  three kinds of cloud, and the NWS's colors from -20 to 100 F, in
  Celsius on a unit set to kilometers.
- Beyond the US the temperature is filled from Environment Canada's
  grid in the NWS's colors, and only where the NWS's picture is empty;
  a grid's value between its points is blended from the four round it
  (Scott, 2026-12-13). The map says so and credits it.
- With Wind on, Environment Canada's wind is drawn as arrows across the
  map, the way it blows, colored by speed with a key in mph, or km/h on
  a unit set to kilometers, said and credited; it joins the turn when
  chosen.
- With Rotate on, the map shows the maps chosen in Settings in turn on
  the Dark map, each for its seconds: the radar, then the clouds alone,
  then the temperature alone, then the radar again; and says which and
  where it is in the turn.
- A touch holds the rotation for a minute, and so do an alert being
  shown, a dialog open or an event's popup; Hold holds it until Go on.
- A map gone by can be had again: the caption's button back shows the map
  before, the one on the next, and either stays on it until Go on.
- Off, the map is the panel's choices again. On Street it does not run,
  and the panel says why; with no maps chosen, it says that.
- The roads map joins the turn, comes up next and stays twice as long,
  while a winter, ice, fog or flash flood alert is inside the Regional
  ring, or a highway in it is Completely Covered or worse; it says why,
  and leaves when that clears. An alert farther out, one not about the
  roads, or Roads off in Settings does not bring it in. (The demo's
  saved day has neither, so one is made up here.)

It fails, rather than skips, when no Chromium or Chrome is on the machine.
# runtests: alone - it times the rotation's seconds.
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

PRELUDE = """
const $ = (s) => document.querySelector(s);
const nap = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (f, ms) => { const t = Date.now() + (ms || 30000);
  while (!f()) { if (Date.now() > t) throw new Error("timed out: " + f); await nap(100); } };
await until(() => settings && picture && map);
"""

PAINT = """(async () => {""" + PRELUDE + """
  // One pixel each: [grey, deg F of the air].
  const cases = { warmClear: [62, 80], lowCloud: [135, 60], middle: [180, 20], high: [230, 20],
                  snowNight: [150, 0], coldDeck: [185, 0] };
  const out = {};
  for (const [k, [g, f]] of Object.entries(cases)) {
    const px = new Uint8ClampedArray([g, g, g, 255]);
    const counts = paintClouds(px, new Float32Array([f]));
    const kind = Object.keys(counts).find((x) => counts[x]) || "clear";
    out[k] = [kind, px[3] > 0 ? "drawn" : "left out", Array.from(px.slice(0, 3)).join(",")];
  }
  const px = new Uint8ClampedArray([140, 140, 140, 255, 160, 160, 160, 255]);
  const counts = paintClouds(px, null);
  out.noTemps = [px[3] > 0, px[7] > 0];
  // The relief: a tall block of cloud in the middle of a low deck, 21
  // pixels square, and the same block over clear ground.
  const W = 21, block = (base) => { const a = new Uint8ClampedArray(W * W * 4);
    for (let y = 0; y < W; y++) for (let x = 0; x < W; x++) {
      const g = x >= 8 && x <= 12 && y >= 8 && y <= 12 ? 235 : base;
      a.set([g, g, g, 255], (y * W + x) * 4); }
    return a; };
  const air = new Float32Array(W * W).fill(60);
  const at = (a, x, y) => Array.from(a.slice((y * W + x) * 4, (y * W + x) * 4 + 4));
  const deck = block(135), plain = block(135);
  paintClouds(deck, air, W, W); paintClouds(plain, air);
  out.relief = { sunward: deck[(7 * W + 7) * 4] > plain[(7 * W + 7) * 4],
                 lee: deck[(13 * W + 13) * 4] < plain[(13 * W + 13) * 4],
                 farSame: at(deck, 1, 19).join(",") === at(plain, 1, 19).join(","),
                 alphaSame: deck[(7 * W + 7) * 4 + 3] === plain[(7 * W + 7) * 4 + 3] };
  const none = block(135), more = block(135);
  paintClouds(none, air, W, W, 0); paintClouds(more, air, W, W, 2);
  out.much = { flatAtZero: Array.from(none).join(",") === Array.from(plain).join(","),
               brighterAtTwo: more[(7 * W + 7) * 4] > deck[(7 * W + 7) * 4],
               darkerAtTwo: more[(13 * W + 13) * 4] < deck[(13 * W + 13) * 4] };
  const bare = block(62);
  paintClouds(bare, new Float32Array(W * W).fill(80), W, W);
  out.cast = { southeast: at(bare, 15, 15)[3] > 0, black: at(bare, 15, 15).slice(0, 3).join(","),
               northwest: at(bare, 5, 5)[3], away: at(bare, 2, 18)[3] };
  // The NWS's colors read back: a pixel of its 32 F and its 75 F, and one
  // not of its colors at all, with a gap filled from the nearest known.
  const c32 = NWS_TEMP[32 - NWS_TEMP_F0], c75 = NWS_TEMP[75 - NWS_TEMP_F0];
  const rgba = (c) => [c >> 16, (c >> 8) & 255, c & 255, 255];
  const t = readTemps(new Uint8ClampedArray([...rgba(c32), ...rgba(c75), 0, 0, 0, 0]), 3, 1);
  out.read = Array.from(t).slice(0, 2);
  const row = [];
  for (let x = 0; x < 24; x++) row.push(...(x < 8 ? rgba(c32) : [0, 0, 0, 0]));
  out.gap = Array.from(readTemps(new Uint8ClampedArray(row), 24, 1)).slice(20);
  // A 2 by 2 grid of tenths, centred on its points: blended between them,
  // the corner point's own value at the corner, none outside, and the
  // nearest where a neighbour is missing.
  const g = { cols: 2, rows: 2, west: 0, north: 2, dx: 1, dy: 1, t: new Int16Array([0, 100, 200, 300]) };
  out.grid = [gridAt(g, "t", 1.5, 0.5), gridAt(g, "t", 1, 1), gridAt(g, "t", 3, 0.5)];
  const gm = Object.assign({}, g, { t: new Int16Array([0, GRID_MISSING, 200, 300]) });
  out.gridMissing = [gridAt(gm, "t", 1.4, 0.6), gridAt(gm, "t", 0.6, 1.4)];
  // Filling: a pixel the NWS left empty takes Environment Canada's 0 C as
  // the NWS's 32 F color; a pixel of the NWS's own is left as it is.
  const flat = { cols: 2, rows: 2, west: -130, north: 60, dx: 35, dy: 20, t: new Int16Array([0, 0, 0, 0]) };
  const px2 = new Uint8ClampedArray([...rgba(c75), 0, 0, 0, 0]);
  const n = fillTemps(px2, 2, 1, [-130, -60, 20, 60], flat);
  out.fill = [n, Array.from(px2.slice(0, 4)).join(","), Array.from(px2.slice(4, 8)).join(",")];
  out.fillWant = [rgba(c75).join(","), rgba(c32).join(",")];
  return JSON.stringify(out);
})()"""

PANEL = """(async () => {""" + PRELUDE + """
  await until(() => over.clouds.painted && over.info && over.info.temperature.time);
  await nap(300);
  const cap = $("#rot-cap");
  const slider = await (async () => { if (!over.clouds.shown) return null;
  // The Settings dialog's slider, tried and put back: the clouds are
  // drawn again at each, and nothing is kept.
  const keys = [over.clouds.key];
  reliefTry(0); await until(() => over.clouds.key !== keys[0]); keys.push(over.clouds.key);
  reliefTry(null); await until(() => over.clouds.key === keys[0]); keys.push(over.clouds.key);
  $("#s-relief").value = 0; reliefSay(); const flatSay = $("#s-relief-say").textContent;
  $("#s-relief").value = 150; reliefSay();
    return [keys[0].endsWith(":1"), keys[1].endsWith(":0"), keys[2] === keys[0], flatSay, $("#s-relief-say").textContent]; })();
  return JSON.stringify({
    slider: slider,
    rows: ["row-clouds", "row-temps", "row-rotate"].map((id) => !!document.getElementById(id)),
    shown: [over.clouds.shown, over.temperature.shown, radar.shown, !!over.clouds.layer, !!over.temperature.layer],
    painted: over.clouds.painted,
    capHidden: cap.hidden,
    says: Array.from(cap.querySelectorAll(".rc-say")).map((e) => e.textContent),
    cloudKey: Array.from(cap.querySelectorAll(".rc-key .rk")).map((e) => e.textContent),
    tempMarks: Array.from(cap.querySelectorAll(".rc-marks span")).map((e) => e.textContent),
    head: cap.querySelector(".rc-head").textContent,
    panel: $("#over-say").textContent,
    credit: document.querySelector(".leaflet-control-attribution").textContent,
  });
})()"""

WIND = """(async () => {""" + PRELUDE + """
  await until(() => over.info && over.info.wind && over.info.wind.time && over.wind.layer &&
                    Object.values(over.wind.layer._layers || {}).some((l) => l.drawn > 0) &&
                    over.temps.filled && over.info.canada && over.info.canada.time);
  await nap(500);
  const cap = $("#rot-cap");
  const arrows = Object.values(over.wind.layer._layers)[0];
  const out = {
    row: !!document.getElementById("row-wind"),
    drawn: arrows.drawn,
    says: Array.from(cap.querySelectorAll(".rc-say")).map((e) => e.textContent),
    keys: Array.from(cap.querySelectorAll(".rc-key")).map((k) => Array.from(k.querySelectorAll(".rk")).map((e) => e.textContent)),
    credit: document.querySelector(".leaflet-control-attribution").textContent,
  };
  // The wind in motion: streaks on the map, each a step on by the wind
  // where it stood, so twice the wind is twice the step; and the canvas
  // has something drawn on it.
  clearInterval(arrows._timer);
  const before = arrows._parts.map((p) => ({ p: p, x: p.x, y: p.y, w: arrows._windAt(p.x, p.y), young: p.age + 0.1 < p.life }));
  arrows._step(0.1); arrows._paint();
  const moved = before.filter((b) => b.w && b.young);
  const speeds = moved.map((b) => Math.hypot(b.w[0], b.w[1]));
  const px = arrows._f.getContext("2d").getImageData(0, 0, arrows._f.width, arrows._f.height).data;
  let lit = 0; for (let i = 3; i < px.length; i += 4) if (px[i]) lit++;
  out.flow = {
    streaks: arrows._parts.length > 100, moved: moved.length > 50,
    bySpeed: moved.every((b, k) => Math.abs(Math.hypot(b.p.x - b.x, b.p.y - b.y) - speeds[k] * 0.1) < 0.01),
    differ: Math.max(...speeds) > 1.5 * Math.min(...speeds),
    scale: Math.abs(WIND_FLOW.pxPerMs * 4.4704 - 21.9) < 0.1,     // 10 mph, in pixels a second
    drawn: lit > 200,
  };
  settings.wind_motion = false;
  arrows._draw(); arrows._paint();
  out.still = arrows._parts.length;
  settings.wind_motion = true;
  map.setView([46, -95], 8, { animate: false });
  await nap(800);
  out.zoomed = arrows.drawn;
  settings.units = "km";
  captionDraw();
  out.metric = Array.from(cap.querySelectorAll(".rc-key")).map((k) => Array.from(k.querySelectorAll(".rk")).map((e) => e.textContent)).at(-1);
  settings.rotation.wind = true;
  out.slides = rotSlides();
  return JSON.stringify(out);
})()"""

ROTATE = """(async () => {""" + PRELUDE + """
  const cap = $("#rot-cap");
  const now = () => ({ slide: rot.slides[rot.i], radar: radar.shown, clouds: over.clouds.shown,
                       temps: over.temperature.shown, head: cap.querySelector(".rc-head").textContent });
  const out = { slides: rot.slides.slice(), seconds: settings.rotation.seconds, steps: [now()] };
  // Its own time: one turn, unhurried, from the start of a turn.
  rotSet(true);
  const t0 = Date.now();
  await until(() => rot.i === 1, 9000);
  out.firstTurnS = Math.round((Date.now() - t0) / 100) / 10;
  out.steps.push(now());
  await until(() => over.clouds.painted);
  const clouds = { layer: over.clouds.layer, key: over.clouds.key };
  rotStep(); out.steps.push(now());
  out.tempKey = !!cap.querySelector(".rc-temp");
  rotStep(); out.steps.push(now());
  // A touch on the map holds it.
  $("#map").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  const i = rot.i;
  rotStep(); rotStep();
  out.touched = { stayed: rot.i === i, held: rotHeld(), head: cap.querySelector(".rc-head").textContent,
                  forS: Math.round((rot.holdUntil - Date.now()) / 1000) };
  rot.holdUntil = 0;
  // An alert being shown holds it, and a dialog open.
  monitor.visiting = "x"; out.alertHolds = rotHeld(); monitor.visiting = null;
  $("#news").showModal(); out.dialogHolds = rotHeld(); $("#news").close();
  // Hold, until Go on.
  cap.querySelector(".rc-hold").click();
  rotStep();
  out.hold = { stayed: rot.i === i, head: cap.querySelector(".rc-head").textContent };
  cap.querySelector(".rc-hold").click();
  rotStep();
  out.goOn = { moved: rot.i !== i, head: cap.querySelector(".rc-head").textContent };
  // Past the map wanted: the button back shows it again and stays on it,
  // and the one on wraps round the turn, until Go on.
  const [prev, next] = [0, 1].map((k) => () => cap.querySelectorAll(".rc-turn")[k].click());
  const here = () => ({ slide: rot.slides[rot.i], clouds: over.clouds.shown, radar: radar.shown,
                        held: rot.held, head: cap.querySelector(".rc-head").textContent });
  prev(); rotStep(); rotStep();
  out.backTo = here();
  next(); next(); next(); rotStep();
  out.round = here();
  prev();
  cap.querySelector(".rc-hold").click();
  rotStep();
  out.onAgain = here();
  // One map in the turn: nowhere to go, so no buttons.
  const saved = rot.slides;
  rot.slides = ["radar"]; rot.i = 0; captionDraw();
  out.oneMap = cap.querySelectorAll(".rc-turn").length;
  rot.slides = saved; rot.i = rot.slides.indexOf("clouds"); applyLayers(); captionDraw();
  // Back on the clouds: the same picture, not fetched and painted again
  // (unless five minutes made a new one). The demo has no radar to try.
  out.kept = over.clouds.layer === clouds.layer || over.clouds.key !== clouds.key;
  // Off: the panel's choices again (Clouds on, the rest off).
  over.clouds.on = true;
  document.querySelector('input[name="mapctl-rotate"][value="off"]').click();
  out.off = { radar: radar.shown, clouds: over.clouds.shown, temps: over.temperature.shown,
              head: cap.querySelector(".rc-head").textContent, timer: rot.on };
  // On Street it does not run, and says why.
  document.querySelector('input[name="mapctl-rotate"][value="on"]').click();
  document.querySelector('input[name="mapctl-map"][value="street"]').click();
  out.street = { running: rotRunning(), say: $("#rot-say").textContent, clouds: !!over.clouds.layer };
  document.querySelector('input[name="mapctl-map"][value="dark"]').click();
  out.dark = { running: rotRunning(), say: $("#rot-say").textContent };
  settings.rotation = { seconds: 20, radar: false, clouds: false, temperature: false };
  rotSet(true);
  out.none = { running: rotRunning(), say: $("#rot-say").textContent };
  return JSON.stringify(out);
})()"""


ROADS = """(async () => {""" + PRELUDE + """
  const cap = $("#rot-cap");
  const st = picture.station, home = L.latLng(st.lat, st.lon);
  // A point this many km north of the station.
  const north = (km) => [st.lat + km / 111.2, st.lon];
  const storm = { id: "test-wsw", source: "nws", tier: "regional", title: "Winter Storm Warning",
                  distance_km: 120, severity: 3 };
  // The page asks for new events every few seconds: put it back each time.
  const inject = () => { if (!picture.events.some((e) => e.id === storm.id)) picture.events.push(storm); };
  const clear = () => { picture.events = picture.events.filter((e) => e.id !== storm.id); };
  const out = {};
  rotSet(true);
  await until(() => rot.watch.timer !== null, 15000);
  out.calm = { slides: rot.slides.slice(), bad: rot.watch.bad.length };
  rotStep();                               // now on the clouds
  out.from = rot.slides[rot.i];
  inject(); rotStep();
  out.joined = { slides: rot.slides.slice(), slide: rot.slides[rot.i], radar: radar.shown,
                 clouds: over.clouds.shown, temps: over.temperature.shown, shown: roadsShown(),
                 ms: rotMs(), head: cap.querySelector(".rc-head").textContent };
  await until(() => roads.group && map.hasLayer(roads.group), 15000);
  out.drawn = true;
  const why = cap.querySelector(".rc-why");
  out.why = why ? why.textContent : null;
  out.key = Array.from(cap.querySelectorAll(".rc-key .rk")).map((e) => e.textContent);
  inject(); rotStep();
  out.next = { slide: rot.slides[rot.i], shown: roadsShown(), group: !!roads.group, ms: rotMs() };
  // Only an alert inside the Regional ring counts, and only the road ones.
  storm.tier = "national"; inject();
  out.national = roadsSituation();
  storm.tier = "regional"; storm.title = "Frost Advisory";
  out.frost = roadsSituation();
  storm.title = "Winter Storm Warning";
  settings.rotation.roads = false;
  out.switchedOff = roadsSituation();
  settings.rotation.roads = true;
  // It clears: out of the turn.
  clear(); rotStep();
  out.cleared = { slides: rot.slides.slice(), shown: roadsShown(), group: !!roads.group };
  // Bad roads alone bring it in.
  rot.watch.bad = [{ c: 4, line: [[north(30)]] }];
  rotStep();
  out.bad = { slide: rot.slides[rot.i], why: (cap.querySelector(".rc-why") || {}).textContent };
  rot.watch.bad = [];
  // Which stretches count: Completely Covered or worse, fresh, in the ring.
  const seg = (c, km, stale) => ({ c, stale: !!stale, line: [[north(km + 5), north(km)]] });
  const info = { available: true, segments: [seg(3, 40), seg(3, settings.regional_km + 60), seg(2, 10),
                                             seg(4, 20, true), seg(5, 100)] };
  out.filter = roadsBad(info, st, settings.regional_km).map((x) => x.c);
  out.notAnswered = roadsBad({ available: false }, st, 100).length;
  return JSON.stringify(out);
})()"""


def start(toml_text):
    port = _browser._free_port()
    toml = Path(tempfile.mkdtemp()) / "sitrep.toml"
    toml.write_text(toml_text)
    proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo", "--demo-town", "Des Moines, IA", "--port", str(port),
                             "--config", str(toml)],
                            cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:%d/" % port
    for _ in range(100):
        try:
            urllib.request.urlopen(base + "api/events", timeout=1).read()
            break
        except OSError:
            time.sleep(0.2)
    return proc, base


check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    proc, base = start("[rotation]\nseconds = 5\nwind = false\n")
    try:
        p = json.loads(_browser.evaluate(base, PAINT, width=1280, height=800) or "{}")
        check("clear ground, warm: left out", p["warmClear"][:2], ["clear", "left out"])
        check("a cloud colder than the air, its top above -20 C: low", p["lowCloud"][:2], ["low", "drawn"])
        check("colder: middle", p["middle"][:2], ["middle", "drawn"])
        check("colder than about -40 C: high, in its own blue", (p["high"][:2], p["high"][2]),
              (["high", "drawn"], "160,205,255"))
        check("clear snow on a 0 F night, as cold as a low cloud: left out", p["snowNight"][:2], ["clear", "left out"])
        check("a deck well colder than that night's air: drawn", p["coldDeck"][1], "drawn")
        check("no temperature: a rough stand-in, a cold grey drawn and a warmer not", p["noTemps"], [False, True])
        check("the relief: a tall cloud's sunward side brighter, its lee darker, the deck far from it and the opacity unchanged",
              p["relief"], {"sunward": True, "lee": True, "farSame": True, "alphaSame": True})
        check("  the relief's strength: none at 0, more at 2",
              p["much"], {"flatAtZero": True, "brighterAtTwo": True, "darkerAtTwo": True})
        check("  its shadow on clear ground: black, to the southeast only",
              p["cast"], {"southeast": True, "black": "0,0,0", "northwest": 0, "away": 0})
        check("the NWS's colors read back", p["read"], [32, 75])
        check("a gap filled from the nearest known", p["gap"], [32, 32, 32, 32])
        check("a grid blended between its points; its own value at a point; none outside",
              [p["grid"][0], p["grid"][1], p["grid"][2]], [0, 15, None])
        check("  a missing neighbour: the nearest point's value", p["gridMissing"], [0, 30])
        check("the NWS's empty pixel filled from Environment Canada's 0 C, in the NWS's 32 F color; its own kept",
              p["fill"], [1] + [p["fillWant"][0], p["fillWant"][1]])

        wd = json.loads(_browser.evaluate(base + "?wind=on&temps=on", WIND, width=1280, height=800) or "{}")
        check("the panel has Wind", wd["row"], True)
        check("the wind drawn as arrows across the map", wd["drawn"] > 50, True)
        check("  drawn again, as many, zoomed in close", wd["zoomed"] > 50, True)
        check("the map says the temperature beyond the US and the wind, and their hours",
              [any(x.startswith("Temperature: NWS forecast for ") and x.endswith("beyond the US, Environment Canada's")
                   for x in wd["says"]),
               any(x.startswith("Wind: Environment Canada forecast for ") and x.endswith(", 10 m up") for x in wd["says"])],
              [True, True])
        check("the wind in motion: streaks, each moved by the wind where it stood, faster where it blows harder",
              wd["flow"], {"streaks": True, "moved": True, "bySpeed": True, "differ": True, "scale": True, "drawn": True})
        check("  switched off in Settings: no streaks, the arrows alone", wd["still"], 0)
        check("the wind's key, in mph with miles", wd["keys"][-1], ["0\u20135", "5\u201315", "15\u201325", "25\u201335",
                                                                     "35\u201350", "50+", "mph"])
        check("  in km/h with kilometers", wd["metric"], ["0\u201310", "10\u201325", "25\u201340", "40\u201355",
                                                          "55\u201380", "80+", "km/h"])
        check("Environment Canada credited, with its licence",
              ("Environment and Climate Change Canada" in wd["credit"], "Open Government Licence" in wd["credit"]),
              (True, True))
        check("chosen in Settings, the wind joins the turn", wd["slides"], ["radar", "clouds", "temperature", "wind"])

        w = json.loads(_browser.evaluate(base + "?clouds=on&temps=on", PANEL, width=1280, height=800) or "{}")
        check("the panel has Clouds, Temps and Rotate", w["rows"], [True, True, True])
        check("both shown, the radar not, both drawn", w["shown"], [True, True, False, True, True])
        pa = w["painted"]
        check("the cloud relief's slider: the clouds drawn again flat, put back, and what it says", w["slider"], [True, True, True, "flat", "150%"])
        check("the saved clouds painted from the temperature", pa["temps"], True)
        check("  every kind of cloud on it, and clear ground left out",
              (pa["low"] > 0, pa["middle"] > 0, pa["high"] > 0, pa["low"] + pa["middle"] + pa["high"] < 2000 * 1572),
              (True, True, True, True))
        check("the map says which, how old by SITREP's clock, and the hour forecast",
              (w["capHidden"], w["says"][0].startswith("Clouds: GOES infrared, "), w["says"][0].endswith(" min old"),
               w["says"][1].startswith("Temperature: NWS forecast for ")), (False, True, True, True))
        old = int(w["says"][0].split(", ")[1].split()[0]) if w["says"][0].split(", ")[1][0].isdigit() else 0
        check("  minutes, not the weeks since the demo's day", old < 10, True)
        check("the cloud key", w["cloudKey"], ["Low", "Middle", "High"])
        check("the temperature key, in F with miles", w["tempMarks"], ["-20°", "0°", "32°", "60°", "80°", "100°F"])
        check("no rotation: no place in the turn", w["head"], "")
        check("the panel says them too", w["panel"].startswith("Clouds: GOES infrared"), True)
        check("both credited", ("GOES-East and West infrared" in w["credit"],
                                "National Digital Forecast Database" in w["credit"]), (True, True))

        r = json.loads(_browser.evaluate(base + "?rotate=on", ROTATE, width=1280, height=800) or "{}")
        check("the maps chosen, and their seconds", (r["slides"], r["seconds"]), (["radar", "clouds", "temperature"], 5))
        steps = [(s["slide"], s["radar"], s["clouds"], s["temps"]) for s in r["steps"]]
        check("the radar, then the clouds alone, the temperature alone, the radar again", steps,
              [("radar", True, False, False), ("clouds", False, True, False),
               ("temperature", False, False, True), ("radar", True, False, False)])
        check("the first turn after its seconds", 4.5 <= r["firstTurnS"] <= 7, True)
        check("the map says which and where in the turn", [s["head"] for s in r["steps"]],
              ["Radar‹1 of 3›Hold", "Clouds‹2 of 3›Hold", "Temperature‹3 of 3›Hold", "Radar‹1 of 3›Hold"])
        check("  the temperature's key with it", r["tempKey"], True)
        t = r["touched"]
        check("a touch holds it, for a minute, and says so", (t["stayed"], t["held"], t["forS"], t["head"]),
              (True, True, 60, "Radar‹1 of 3›HoldingHold"))
        check("an alert being shown holds it", r["alertHolds"], True)
        check("a dialog open holds it", r["dialogHolds"], True)
        check("Hold holds it until Go on", (r["hold"]["stayed"], r["hold"]["head"]), (True, "Radar‹1 of 3›HeldGo on"))
        check("Go on goes on", (r["goOn"]["moved"], r["goOn"]["head"]), (True, "Clouds‹2 of 3›Hold"))
        b = r["backTo"]
        check("gone past the radar: the button back shows it again, and it stays until Go on",
              (b["slide"], b["radar"], b["clouds"], b["held"], b["head"]),
              ("radar", True, False, True, "Radar‹1 of 3›HeldGo on"))
        b = r["round"]
        check("  the button on, three times: round the turn to the radar, still held",
              (b["slide"], b["held"], b["head"]), ("radar", True, "Radar‹1 of 3›HeldGo on"))
        b = r["onAgain"]
        check("  back once more, then Go on: the turn goes on from the map chosen",
              (b["slide"], b["held"], b["head"]), ("radar", False, "Radar‹1 of 3›Hold"))
        check("  one map in the turn: no buttons back or on", r["oneMap"], 0)
        check("back on the clouds, the same picture: not fetched and painted again", r["kept"], True)
        check("off: the panel's choices again, no place in the turn", r["off"],
              {"radar": False, "clouds": True, "temps": False, "head": "", "timer": False})
        check("on Street it does not run, and says why", (r["street"]["running"], r["street"]["say"]),
              (False, "Rotate: on the Dark map"))
        check("  nor draws the clouds there", r["street"]["clouds"], False)
        check("back on Dark it runs", (r["dark"]["running"], r["dark"]["say"]), (True, ""))
        check("no maps chosen: it says so", (r["none"]["running"], r["none"]["say"]),
              (False, "Rotate: no maps chosen in Settings"))
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    proc, base = start("[rotation]\nseconds = 5\nwind = false\n")
    try:
        r = json.loads(_browser.evaluate(base + "?rotate=on", ROADS, width=1280, height=800) or "{}")
        check("roads: nothing calling for them, not in the turn, the ring asked after",
              (r["calm"]["slides"], r["calm"]["bad"]), (["radar", "clouds", "temperature"], 0))
        j = r["joined"]
        check("a Winter Storm Warning in the Regional ring: the roads map comes up next, first in the turn",
              (r["from"], j["slides"], j["slide"]), ("clouds", ["roads", "radar", "clouds", "temperature"], "roads"))
        check("  alone, on the Dark map, the roads drawn", (j["radar"], j["clouds"], j["temps"], j["shown"], r["drawn"]),
              (False, False, False, True, True))
        check("  for twice the seconds", j["ms"], 10000)
        check("  the map says which and where", j["head"], "Roads‹1 of 4›Hold")
        check("  and why, nearest first", (r["why"] or "").startswith("In the turn for: Winter Storm Warning, "), True)
        check("  with the road key", r["key"], ["Normal", "Partly", "Covered", "Not advised", "Impassable"])
        check("then the standard maps, the roads taken off the map",
              r["next"], {"slide": "radar", "shown": False, "group": False, "ms": 5000})
        check("an alert outside the Regional ring does not call for them", r["national"], None)
        check("nor an alert that is not about the roads", r["frost"], None)
        check("nor anything, with Roads off in Settings", r["switchedOff"], None)
        check("cleared: out of the turn", r["cleared"],
              {"slides": ["radar", "clouds", "temperature"], "shown": False, "group": False})
        check("bad roads alone call for them, and the map says so",
              (r["bad"]["slide"], r["bad"]["why"]),
              ("roads", "In the turn for: 1 stretch covered or worse, the worst Travel Not Advised"))
        check("the stretches that count: Completely Covered or worse, fresh, in the ring", r["filter"], [3, 5])
        check("  none when the unit has no answer", r["notAnswered"], 0)
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    proc, base = start('[display]\nunits = "km"\n')
    try:
        k = json.loads(_browser.evaluate(base + "?temps=on", PANEL.replace(
            "await until(() => over.clouds.painted && over.info && over.info.temperature.time);",
            "await until(() => over.info && over.info.temperature.time);"), width=1280, height=800) or "{}")
        check("a unit in kilometers: the temperature key in Celsius", k["tempMarks"],
              ["-25°", "-10°", "0°", "10°", "20°", "30°C"])
    finally:
        proc.terminate()
        proc.wait(timeout=10)

finish()
