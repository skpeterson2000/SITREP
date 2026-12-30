#!/usr/bin/env python3
"""Figures for USER-GUIDE.md, taken from the running program.

    python3 tools/guideshots.py                 # every demo figure
    python3 tools/guideshots.py popup news      # the ones whose names hold these
    python3 tools/guideshots.py --list          # what there is

A figure taken by hand costs an afternoon and goes quietly out of date as
the program moves under it, so they are taken from the program instead, by
this, and can be taken again after any change (ELMER's way). Each is a
scene: the page at a size, set up as a person would leave it - a tab
chosen, an entry touched, a form half filled - and then the whole screen or
the part being explained.

Most are taken from the radio demo (`sitrep.py --demo`), started here on a
free port: saved feeds and a made-up radio, nothing fetched but the Street
map's tiles, and a station in Iowa that is nobody's. The demo leaves out
two things: the weather radar, because it fetches nothing, and the
Settings dialog, because it writes nothing. Those figures come from a real
run started here the same way, with a throwaway sitrep.toml at the demo's
position and its state in a temporary folder. It fetches the public feeds
and the radar as a unit does, so they show the day they were taken. No
figure is taken from a working unit, whose name is often its town and
whose map says where it is.

Needs a Chromium or Chrome, as the browser tests do.
"""
import argparse
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import _browser  # noqa: E402

OUT = ROOT / "docs" / "guide"

# Helpers every scene can call. A scene waits for what it needs to be
# drawn, rather than sleeping a guess, and gives up after 20 s.
PRELUDE = r"""
const nap = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, ms = 20000) {
  for (let t = 0; t < ms; t += 100) { try { if (f()) return true; } catch (e) { /* not yet */ }
    await nap(100); }
  throw new Error("waited 20 s for " + f);
}
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
async function ready() {
  await until(() => typeof picture !== "undefined" && picture && picture.events.length > 0 && $$("#list li").length > 0);
  await nap(800);
}
function tab(t) { $(`#tiers button[data-tier="${t}"]`).click(); }
function control(name, value) { $(`input[name="mapctl-${name}"][value="${value}"]`).click(); }
function row(text) { return $$("#list li").find((li) => li.querySelector(".title").textContent.includes(text)); }
function box(els) {
  const rs = els.filter(Boolean).map((e) => e.getBoundingClientRect());
  const x = Math.min(...rs.map((r) => r.left)), y = Math.min(...rs.map((r) => r.top));
  return { x: x + scrollX, y: y + scrollY,
           width: Math.max(...rs.map((r) => r.right)) - x, height: Math.max(...rs.map((r) => r.bottom)) - y };
}
// Numbered marks for a figure the guide explains part by part: [selector, n, dx, dy],
// placed at the element's top left plus (dx, dy).
function callouts(marks) {
  for (const [sel, n, dx = 0, dy = 0] of marks) {
    const e = $(sel);
    if (!e) throw new Error("no " + sel + " for callout " + n);
    const r = e.getBoundingClientRect();
    const d = document.createElement("div");
    d.textContent = n;
    Object.assign(d.style, { position: "fixed", left: (r.left + dx) + "px", top: (r.top + dy) + "px",
      width: "26px", height: "26px", borderRadius: "50%", background: "#ffd400", color: "#111",
      font: "700 16px system-ui, sans-serif", display: "flex", alignItems: "center",
      justifyContent: "center", zIndex: 100000, boxShadow: "0 0 0 2px #111, 0 0 0 4px #ffd400",
      pointerEvents: "none" });
    document.body.append(d);
  }
}
"""

WIDE, LAPTOP, TOUCH = (1920, 1080), (1280, 720), (1024, 600)
TALL = (1280, 4400)     # the Settings dialog whole, with no scrolling to move the crop


def scene(body):
    return "(async () => {" + PRELUDE + body + "})()"


# name: (where, size, address after the unit's base, scene, clip, pad)
#   where: "demo", or "web": a real run at the demo's position (radar, Settings).
FIGURES = {
    "screen-wide": ("demo", WIDE, "/", """
        await ready();
        const w = (sel) => $(sel).getBoundingClientRect().width;
        callouts([["#sources", 1, -34, 6], ["#utc", 2, w("#utc") / 2 - 12, 28], ["#add-incident", 3, w("#add-incident") / 2 - 12, 28],
                  ["#newscol", 4, 330, 8], [".mapctl", 5, -40, 0], ["#tiers", 6, 46, 10],
                  ["#list li", 7, w("#list li") - 50, 44], ["#pins-l", 8, 2, -8], ["#rxmeter", 9, 2, -4]]);
        await nap(300);""", None, 0),
    # A 7-inch kiosk on a wall unit's view: the map's switches folded to
    # their button, the rotation's caption beside it.
    "screen-touch": ("demo", TOUCH, "/?tier=regional&snow=on&rotate=on", """
        await ready(); await until(() => !$("#rot-cap").hidden); await nap(1500);""", None, 0),
    "list-entries": ("demo", WIDE, "/", """
        await ready();
        return box($$("#list li").slice(0, 4));""", "@rect", 4),
    # The bar of a unit whose meters are its P25 site's alone, as the OP25
    # Pi's kiosk: the demo's SongBird needles and calibration card taken away,
    # and the warnings flank the meters. With them, as in screen-wide, the
    # meters leave too little room and the warnings stand above.
    "pinned-row": ("demo", WIDE, "/", """
        await ready(); await until(() => $$("#rail .pin").length > 0);
        clearInterval(RX.timer); RX.timer = null;
        $("#rxmeter .meters-x").replaceChildren(); $(".rx-cal").hidden = true; $(".rx-js8").hidden = true;
        // One event followed, as an operator would from its popup, for the
        // FOLLOWED card and its x. It is let go again at once, and the page
        // asks for nothing more, so the picture keeps it and the run does not.
        const far = picture.events.find((e) => /Mid-Atlantic Ridge/.test(e.title));
        await followSet(far.key, true); await until(() => $$("#rail .badge.fol").length > 0);
        await fetch("api/follow", { method: "POST", headers: { "Content-Type": "application/json" },
                                    body: JSON.stringify({ key: far.key, on: false }) });
        window.fetch = () => new Promise(() => {});
        PIN.room = ""; PIN.sig = ""; drawPins(); await nap(800);""", "#rail", 0),
    "tier-local": ("demo", WIDE, "/", """
        await ready(); tab("local"); await nap(2500);""", None, 0),
    "alert-popup": ("demo", LAPTOP, "/", """
        await ready(); tab("regional"); await nap(1500);
        row("Flood Warning").click(); await nap(2500);
        return box([$("#map")]);""", "@rect", 0),
    # The demo's hurricane (sitrep/demo.py): the whole of its forecast on
    # the map, and the point four days ahead touched for its time and wind.
    "storm-track": ("demo", LAPTOP, "/", """
        await ready(); tab("national"); await until(() => tracks.size > 0);
        const storm = picture.events.find((e) => e.track && e.source === "nhc");
        const g = tracks.get(storm.key);
        const all = g.getBounds();          // the forecast, and for this picture where it has been
        for (const p of storm.track.past) all.extend([p.lat, p.lon]);
        map.fitBounds(all.pad(0.12), { animate: false }); await nap(1500);
        const dot = g.getLayers().find((l) => l instanceof L.Marker &&
          l.getLatLng().lat === storm.track.points[6].lat);
        dot.openPopup(); await nap(1200);
        return box([$("#map")]);""", "@rect", 0),
    # The demo's typhoon (sources/jtwc.py): its danger swath, its wind
    # field and its track, the point two days ahead touched.
    # The typhoon close up: its satellite fix off its marker, touched.
    "storm-fix": ("demo", LAPTOP, "/", """
        await ready(); tab("all"); await until(() => picture.events.some((e) => e.source === "jtwc" && e.track.fix && e.track.points.length > 5 && tracks.has(e.key)));
        const storm = picture.events.find((e) => e.source === "jtwc" && e.track.fix && e.track.points.length > 5);
        map.setView([storm.lat - 0.5, (storm.lon + storm.track.fix.lon) / 2], 8, { animate: false }); await nap(1500);
        const ring = tracks.get(storm.key).getLayers().find((l) => l.options.sitrepFix);
        ring.openPopup(); await nap(1500);
        return box([$("#map")]);""", "@rect", 0),
    "storm-typhoon": ("demo", LAPTOP, "/", """
        await ready(); tab("all"); await until(() => picture.events.some((e) => e.source === "jtwc" && e.track.points.length > 5 && tracks.has(e.key)));
        const storm = picture.events.find((e) => e.source === "jtwc" && e.track.points.length > 5);
        const g = tracks.get(storm.key);
        const all = g.getBounds();
        for (const p of storm.track.past) all.extend([p.lat, p.lon]);
        map.fitBounds(all.pad(0.1), { animate: false }); await nap(1500);
        const dot = g.getLayers().find((l) => l instanceof L.Marker &&
          l.getLatLng().lat === storm.track.points[4].lat);
        dot.openPopup(); await nap(1500);
        return box([$("#map")]);""", "@rect", 0),
    # The flooding map, in sight once the map is zoomed in on Tampa Bay.
    "storm-flooding": ("demo", LAPTOP, "/", """
        await ready(); tab("national"); await until(() => tracks.size > 0 && floodMaps.size > 0);
        map.setView([27.82, -82.55], 10, { animate: false });
        await until(() => document.querySelectorAll(".leaflet-surgemap-pane img.leaflet-tile-loaded").length >= 6);
        await nap(2000);
        return box([$("#map")]);""", "@rect", 0),
    # A forecast point touched: the wind field forecast there, drawn round it.
    "storm-forecast-wind": ("demo", LAPTOP, "/", """
        await ready(); tab("national"); await until(() => tracks.size > 0);
        const storm = picture.events.find((e) => e.track && e.source === "nhc");
        const g = tracks.get(storm.key);
        map.fitBounds([[20.5, -91], [32, -77]], { animate: false }); await nap(1500);
        const dot = g.getLayers().find((l) => l instanceof L.Marker &&
          l.getLatLng().lat === storm.track.points[2].lat);
        dot.openPopup(); await nap(1500);
        return box([$("#map")]);""", "@rect", 0),
    # The same storm close up, for its wind field: the three shapes round
    # the center, and the innermost touched.
    "storm-wind": ("demo", LAPTOP, "/", """
        await ready(); tab("national"); await until(() => tracks.size > 0);
        const storm = picture.events.find((e) => e.track && e.source === "nhc");
        const g = tracks.get(storm.key);
        const field = g.getLayers().filter((l) => l instanceof L.Polygon && l.options.fillOpacity === 0.3);
        map.fitBounds(field[0].getBounds().pad(0.6), { animate: false }); await nap(1500);
        field[2].openPopup([22.05, -89.9]); await nap(1200);
        return box([$("#map")]);""", "@rect", 0),
    # And what it has on the coast: the watches and warnings as bands, the
    # storm surge down the middle of them, and Jacksonville's coast touched,
    # where the popup leaves the rest of Florida in sight.
    "storm-surge": ("demo", LAPTOP, "/", """
        await ready(); tab("national"); await until(() => tracks.size > 0);
        const storm = picture.events.find((e) => e.track && e.source === "nhc");
        const g = tracks.get(storm.key);
        map.fitBounds([[23.0, -85.6], [33.6, -78.8]], { animate: false }); await nap(1500);
        coastOpen(storm, L.latLng(30.2, -81.33)); await nap(1200);
        return box([$("#map")]);""", "@rect", 0),
    "radio-tab": ("demo", WIDE, "/", """
        await ready(); tab("radio"); await nap(2500);""", None, 0),
    "snow-ice": ("demo", LAPTOP, "/", """
        await ready(); control("snow", "on");
        map.setView([47, -96], 4, { animate: false });
        await until(() => !$(".mapctl").textContent.includes("asking"));
        await nap(3000);
        return box([$("#map")]);""", "@rect", 0),
    # The rotation stopped on its clouds, so the figure shows the map's
    # caption with its place in the turn and the key.
    "clouds": ("demo", LAPTOP, "/?rotate=on", """
        await ready(); tab("regional"); await nap(1500);
        clearTimeout(rot.timer); rot.i = rot.slides.indexOf("clouds"); applyLayers();
        await until(() => over.clouds.painted && /old|just now/.test($("#rot-cap").textContent), 30000);
        captionDraw(); await nap(2500);
        return box([$("#map")]);""", "@rect", 0),
    # Out far enough to show the NWS's forecast meeting Environment
    # Canada's at the border, one key for both.
    "temperature": ("demo", LAPTOP, "/?temps=on", """
        await ready(); tab("regional");
        map.setView([46.5, -95], 5, { animate: false });
        await until(() => over.temperature.layer && over.temps.filled && /beyond the US/.test($("#rot-cap").textContent), 30000);
        await nap(3000);
        return box([$("#map")]);""", "@rect", 0),
    "wind": ("demo", LAPTOP, "/?wind=on", """
        await ready(); tab("regional");
        await until(() => over.wind.layer && Object.values(over.wind.layer._layers || {}).some((l) => l.drawn > 0) &&
                          /10 m up/.test($("#rot-cap").textContent), 30000);
        await nap(2500);
        return box([$("#map")]);""", "@rect", 0),
    # The roads map in the turn. The demo's saved day had no winter alert
    # and every road near Des Moines seasonal, so the figure makes up a
    # Winter Storm Warning in the ring and covers the interstates.
    "roads-turn": ("demo", LAPTOP, "/?rotate=on", """
        await ready(); tab("regional"); await nap(1500);
        map.setView([41.8, -93.4], 8, { animate: false });
        picture.events.push({ id: "figure-wsw", source: "nws", tier: "regional", severity: 3,
                              title: "Winter Storm Warning", distance_km: 64 });
        clearTimeout(rot.timer); rotStep(); clearTimeout(rot.timer);
        await until(() => roads.info && roads.group, 30000);
        const info = JSON.parse(JSON.stringify(roads.info));
        for (const s of info.segments) {
          if (/^I-80/.test(s.route)) s.c = 3;
          else if (/^I-35/.test(s.route)) s.c = s.line[0][0][0] > 42 ? 4 : 3;
          else if (/^US ?(30|65|69)\b/.test(s.route)) s.c = 2;
        }
        rot.watch.bad = info.segments.filter((s) => s.c >= 3);
        roadsDraw(info); captionDraw(); await nap(2000);
        return box([$("#map")]);""", "@rect", 0),
    # The kinds of weather alert, each its own color, and the key. The
    # demo's day had only frost and flooding near Des Moines, so the figure
    # makes up a winter day's worth over the counties round it.
    "alert-kinds": ("demo", LAPTOP, "/", """
        await ready(); tab("regional"); await nap(1500);
        const like = picture.events.find((e) => e.source === "nws" && e.counties.length);
        const made = [
          ["Winter Storm Warning", 3, ["19015", "19169", "19127", "19079", "19083", "19187"], 42.3, -93.5,
           { what: "snow", value: 8, low: 5 }],
          ["Winter Weather Advisory", 2, ["19073", "19027", "19025", "19077", "19009"], 42.0, -94.6, null],
          ["High Wind Warning", 3, ["19171", "19075", "19157", "19099"], 41.95, -92.75, { what: "gust", value: 60, low: null }],
          ["Extreme Cold Warning", 3, ["19153", "19049"], 41.68, -93.8, { what: "chill", value: -35, low: null }],
          ["Flood Watch", 2, ["19125", "19123", "19117", "19181"], 41.25, -93.1, null],
          ["Dense Fog Advisory", 1, ["19121", "19001", "19175", "19039"], 41.2, -94.2, null],
        ].map(([title, severity, counties, lat, lon, figure], i) => Object.assign({}, like, {
          key: "nws:figure-" + i, id: "figure-" + i, title, severity, counties, lat, lon, mark: null, figure,
          tier: "regional", shape: [], new: false }));
        picture.events = picture.events.filter((e) => !(e.source === "nws" && (e.tier === "local" || e.tier === "regional")))
          .concat(made);
        map.setView([41.75, -93.7], 8, { animate: false });
        drawMarkers();
        await until(() => areas.size >= made.length && !$("#hazkey").hidden);
        await nap(1500);
        return box([$("#map")]);""", "@rect", 0),
    "street-roads": ("demo", LAPTOP, "/", """
        await ready(); control("map", "street");
        map.setView([41.62, -93.6], 10, { animate: false });
        await nap(6000);
        return box([$("#map")]);""", "@rect", 0),
    "news-dialog": ("demo", LAPTOP, "/", """
        await ready(); openNews(); await nap(800);
        return box([$("#news")]);""", "@rect", 6),
    "incident-form": ("demo", LAPTOP, "/", """
        await ready(); $("#add-incident").click(); await nap(600);
        $("#i-what").value = "Tree down across both lanes, wires tangled in it";
        $("#i-where").value = "41.62, -93.55";
        $("#i-where").dispatchEvent(new Event("input"));
        await nap(600);
        return box([$("#incident")]);""", "@rect", 6),
    "report-dialog": ("demo", LAPTOP, "/", """
        await ready();
        const ev = picture.events.find((e) => e.source === "ghost");
        await openReport(ev); await nap(800);
        return box([$("#report")]);""", "@rect", 6),
    # The Mixer dropped down, as a unit with P25 audio and a station has
    # it (the demo has neither, so the two rows are switched on here).
    "mixer": ("demo", LAPTOP, "/", """
        await ready(); await until(() => !$("#open-mixer").hidden);
        settings.p25_feed = true; settings.listen = { freq_mhz: 162.55, mode: "nfm" };
        mixerRows();
        mixSet("all", 0.8, true); mixSet("alerts", 1, true); mixSet("p25", 0.6, true); mixSet("station", 0.35, true);
        $("#open-mixer").click(); await nap(600);
        return box([$("#open-mixer"), $("#mixer")]);""", "@rect", 14),
    "meters": ("demo", WIDE, "/", """
        await ready(); await until(() => !$("#rxmeter").hidden); await nap(1500);""", "#rxmeter", 0),
    "map-panel": ("demo", LAPTOP, "/", """
        await ready(); control("monitor", "on"); $(".mapctl .mc-fold").click(); await nap(800);""", ".mapctl", 4),
    "calibrate-unit": ("demo", WIDE, "/", """
        await ready(); await until(() => !$(".rx-cal").hidden); await nap(500);""", ".rx-cal", 4),
    "calibrate-remote": ("demo", WIDE, "/?view=remote", """
        await ready(); await until(() => !$(".rx-cal").hidden); await nap(500);""", ".rx-cal", 4),
    "radar": ("web", LAPTOP, "/", """
        await ready(); tab("regional"); await nap(2500);
        control("radar", "on");
        await until(() => radar.key && /old|just now/.test($("#radar-say").textContent), 30000);
        await nap(5000);
        return box([$("#map")]);""", "@rect", 0),
    "settings-open": ("web", LAPTOP, "/", """
        await ready(); await until(() => !$("#open-setup").hidden);
        const r = $("#open-setup").getBoundingClientRect();
        callouts([["#open-setup", 1, r.width + 8, -2]]); await nap(300);
        return { x: r.left - 420, y: 0, width: r.width + 470, height: r.bottom + 12 };""", "@rect", 0),
    "settings-station": ("web", TALL, "/", """
        await ready(); await until(() => !$("#open-setup").hidden);
        $("#open-setup").click(); await until(() => $("#setup").open); await nap(800);
        return box([$("#s-station"), $("#s-display"), $("#s-rotation"), $("#s-sirens")]);""", "@rect", 6),
    "settings-public": ("web", TALL, "/", """
        await ready(); await until(() => !$("#open-setup").hidden);
        $("#open-setup").click(); await until(() => $("#setup").open); await nap(800);
        return box([$("#s-public")]);""", "@rect", 6),
    "settings-radio": ("web", TALL, "/", """
        await ready(); await until(() => !$("#open-setup").hidden);
        $("#open-setup").click(); await until(() => $("#setup").open); await nap(800);
        // Two SongBirds heard on the network, made up, whatever this one hears.
        setup.songbirds = {using: "http://192.0.2.31:7283", error: null, heard: [
          {machine: "Brainerd", url: "http://192.0.2.31:7283", state: "watching NOAA 162.550 MHz for alerts", busy: false},
          {machine: "Bemidji", url: "http://192.0.2.47:7283", state: "97.1000 MHz WFM · squelch open", busy: true}]};
        drawSongBirdChoice(); songbirdChoiceShown(); await nap(200);
        return box([$("#s-ghost"), $("#s-songbird"), $("#s-op25")]);""", "@rect", 6),
    "settings-feeds": ("web", TALL, "/", """
        await ready(); await until(() => !$("#open-setup").hidden);
        $("#open-setup").click(); await until(() => $("#setup").open); await nap(800);
        $("#s-feed-label").value = "County EM";
        $("#s-feed-url").value = "https://example.org/county-em/notices.rss";
        return box([$("#s-feeds")]);""", "@rect", 6),
}

# The throwaway sitrep.toml of the "web" run: the demo's position, two
# feeds of the operator's own to show in Settings (at .invalid addresses,
# which never resolve, so nothing is asked of anybody), no scanner page.
WEB_TOML = """
[station]
lat = 41.5868
lon = -93.6250
name = "Demo"

[server]
host = "127.0.0.1"
port = %(port)d
state_dir = "%(state)s"

[scanner]
port = 0

[[feeds]]
name = "kx7"
label = "KX 7 News"
url = "https://news.invalid/kx7/local.rss"
tier = "local"
breaking = true
words = ["Hwy 65", "Altoona"]
max_age_hours = 12

[[feeds]]
name = "wire"
label = "World wire"
url = "https://wire.invalid/world.rss"
tier = "global"
"""


def start(where):
    """sitrep.py on a free port: the demo with no settings of the operator's,
    or the "web" run with WEB_TOML."""
    port = _browser._free_port()
    tmp = Path(tempfile.mkdtemp(prefix="sitrep-guide-"))
    toml = tmp / "sitrep.toml"
    if where == "demo":
        toml.write_text("")
        demo = ["--demo", "--demo-town", "Des Moines, IA"]   # the saved day's own place, never a real one
    else:
        toml.write_text(WEB_TOML % {"port": port, "state": (tmp / "state").as_posix()})
        demo = []
    log = open(tmp / "sitrep.log", "w")
    proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), *demo, "--port", str(port),
                             "--config", str(toml)], stdout=log, stderr=subprocess.STDOUT, cwd=str(ROOT))
    base = "http://127.0.0.1:%d" % port
    for _ in range(150):
        try:
            urllib.request.urlopen(base + "/api/events", timeout=1).read()
            return proc, base
        except OSError:
            if proc.poll() is not None:
                raise SystemExit("SITREP stopped as it started; its log is %s" % log.name)
            time.sleep(0.2)
    proc.kill()
    raise SystemExit("SITREP never answered")


def take(name, base, out):
    where, (w, h), path, body, clip, pad = FIGURES[name]
    target = out / (name + ".png")
    got = _browser.screenshot(base + path, target, js=scene(body), width=w, height=h,
                              settle=1.0, clip=clip, pad=pad, gesture=True)
    if isinstance(got, str) and got.startswith("EXCEPTION"):
        raise SystemExit("%s: the scene failed: %s" % (name, got))
    smaller(target)
    print("%-18s %s" % (name, target.relative_to(ROOT) if target.is_relative_to(ROOT) else target))


def smaller(png):
    """The figure in 256 colors, with Pillow where it is installed (as
    tools/make_icon.py uses it; SITREP itself does not). The whole screen
    went from 1.1 MB to 470 kB and the figures from 5.5 MB to 2.4,
    each taken again adding that much to the repository, and side by side
    the two could not be told apart, the radar's colors and the map's
    shading included. Without Pillow a figure is kept in full color.

    The colors of solid patches are kept exactly: median cut alone merged
    a color only a key's swatch had into its neighbor, and the roads key
    came out with Partly grey and Impassable purple (2026-12-12)."""
    try:
        from PIL import Image
    except ImportError:
        return
    with Image.open(png) as im:
        rgb = im.convert("RGB")
    if len(rgb.getcolors(rgb.width * rgb.height) or range(257)) <= 256:
        rgb.quantize(colors=256).save(png, optimize=True)
        return
    rest = rgb.quantize(colors=256 - KEEP, method=Image.Quantize.MEDIANCUT).getpalette()[:3 * (256 - KEEP)]
    near = [tuple(rest[i:i + 3]) for i in range(0, len(rest), 3)]

    def off(c):
        return min((c[0] - p[0]) ** 2 + (c[1] - p[1]) ** 2 + (c[2] - p[2]) ** 2 for p in near)
    solid = [c for n, c in rgb.getcolors(rgb.width * rgb.height) if n >= SOLID_PX]
    worst = sorted(((off(c), c) for c in solid), reverse=True)[:KEEP]
    keep = [c for d, c in worst if d > 24 ** 2]
    palette = [v for c in keep for v in c] + rest
    pal = Image.new("P", (1, 1))
    pal.putpalette(palette + palette[-3:] * ((768 - len(palette)) // 3))
    rgb.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG).save(png, optimize=True)


SOLID_PX, KEEP = 50, 32     # a 12 by 10 swatch less its border is 80 pixels


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("names", nargs="*", help="take only the figures whose names hold one of these")
    ap.add_argument("--list", action="store_true", help="list the figures and stop")
    ap.add_argument("--out", default=None, help="where the figures go (default docs/guide/)")
    args = ap.parse_args()
    if args.list:
        for name, f in FIGURES.items():
            print("%-18s %-5s %dx%d" % (name, f[0], f[1][0], f[1][1]))
        return
    if not _browser.available():
        raise SystemExit("no Chromium or Chrome on this machine")
    wanted = [n for n in FIGURES if not args.names or any(k in n for k in args.names)]
    out = Path(args.out) if args.out else OUT
    out.mkdir(parents=True, exist_ok=True)
    for where in ("demo", "web"):
        mine = [n for n in wanted if FIGURES[n][0] == where]
        if not mine:
            continue
        proc, base = start(where)
        try:
            for name in mine:
                take(name, base, out)
        finally:
            proc.terminate()
            proc.wait(timeout=20)


if __name__ == "__main__":
    main()
