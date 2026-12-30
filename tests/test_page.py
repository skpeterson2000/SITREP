"""The page, in a real browser: what the list, the tabs and the map
show, on the demo's saved feeds and its made-up radio.

Proves, by clicking each tab as a person would (Scott, 2026-12-08):

- A ring's tab takes in the nearer rings: Regional is everything within
  the Regional ring, Local's events included, on the map it frames and in
  the list, and its count is what it shows. Each tab held only its own
  band, and the station's own Special Weather Statement was missing from
  the Regional map that showed its counties.
- The radio's entries stay in the list on every tab, so choosing Global or
  National to look farther out never hides what is on the air round the
  station.
- The Radio tab is the radio and the immediately pertinent warnings - those
  pinned - in the list and on the map, and its count is what it shows.
- Pinned events are at the top of the list, above radio traffic that is
  newer: the demo's two Flood Warnings for counties near Des Moines, severe
  and local, and the road closure entered by hand, moderate, a hazard.
- A pinned alert's row says what it is about, its summary, and other rows
  do not (Scott, 2026-12-09: "Special Weather Statement" alone did not).
- The ticker along the bottom is switched off (Scott, 2026-12-09): the list
  beside the map says more, and its scroll kept a Pi's browser busy. The
  page runs without its footer.
- An alert placed by county (minor and up) is shaded over its counties, from the Census
  outlines shipped with SITREP, and a storm-based warning over its own
  polygon: every one within the Regional ring (the NWS frost advisories
  round Arkansas, Regional, and the Iowa flood warnings' boxes, Local),
  none farther out, until one is selected; and each covers the place the
  alert's marker is, the middle of its counties.
- A shaded alert has no dot over it (Scott, 2026-12-09): the shading is
  its marker, and chosen in the list its popup opens there. An alert with
  a figure shows it on a badge, "33°F", in the display's units, and one
  that would cover another's gives way to a dot beneath it. The demo's
  alerts are trimmed of their words, so the test gives a frost advisory
  its figure on the page. An info alert is not shaded: the demo's SongBird hears
  only its weekly test in the first minutes, and Polk County stays clear.
- Snow and ice (Scott, 2026-12-09) are off until the display turns them
  on, and nothing is asked for them until then. Switched on, the map has
  the Ice Center's day as a faint fill, the snow line and the ice edge, in
  their own pane under the radar, and the panel says whose and which day.
  Switched off, all of it goes.
- The radar over the lower 48 is painted by what is falling (Scott,
  2026-12-09): on known pixels, nowCOAST's 30 dBZ green becomes snow's
  blue under MRMS's snow and rain's green under its rain, a faint grey
  where MRMS gave no type, and 55 dBZ red under rain stays a heavy rain's
  red; the faintest echo and empty pixels are left alone. The painted
  picture shows as a canvas in the radar's pane, and the key under the
  switch shows rain and snow. (The demo has no radar, so the page's
  functions are called on made-up pictures.)
- The display keeps its tab and where its map was left (Scott,
  2026-12-09: "the screen zoom level and position should be persistent
  between reboots"). Regional chosen and the map moved, a reload opens on
  Regional at that center and zoom; ?tier= in the address still opens
  its tab framed as a tab frames it; a damaged saved view is ignored, and
  the page opens on All as before. (A frame of the same page stands in for
  the reload: it shares the stored view.)
- The remote monitor (Scott, 2026-12-09) is off until a display turns it
  on. On, an alert that arrives off the map, severe and up anywhere or
  moderate and up within the Regional ring, is shown: the map flies to it
  whatever the tab, it is chosen, and a tone sounds; then the map goes
  back to where it was left, and that view is still the one saved. The
  alerts there when the page opened, a minor one far off, a moderate one
  beyond the Regional ring and one already in view are not visited.
  Anyone touching the display ends the visit where it is. (The alerts are
  made up and slipped into the page's own polls.)
- The alert's sound is sequenced with the P25 audio (Scott, 2026-12-10:
  "As it is, the system plays both simultaneously"): it waits while a call
  plays, for SEQ.gapMs after one ends, and while a call is due before it
  would be over; the visit's time runs from the sound, so waiting does not
  use it up; a visit that ends while its sound waits makes none; after
  SEQ.maxWaitMs without a gap it sounds, with the call turned down under
  it and back up after.
- The page asks nothing of anywhere but the unit.

It fails, rather than skips, when no Chromium or Chrome is on the machine:
a page check that quietly does not run is a page nobody checked.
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
RADIO = ("op25", "ghost", "songbird")

LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  for (let i = 0; i < 60 && !(picture && document.querySelectorAll("#list li").length && markers.size); i++) await nap();
  const radio = e => %(radio)s.includes(e.source);
  const ev = key => picture.events.find(e => e.key === key);
  const RING = ["local", "regional", "national", "global"];
  const within = (e, t) => RING.indexOf(e.tier) <= RING.indexOf(t);
  const out = {tabs: {}};
  for (const t of ["global", "national", "regional", "local", "radio", "all"]) {
    const b = document.querySelector('#tiers button[data-tier="' + t + '"]');
    b.click(); await nap(400);
    const rows = [...document.querySelectorAll("#list li")].map(li => ev(li.dataset.key)).filter(Boolean);
    out.tabs[t] = {
      hidden: b.hidden, count: +b.querySelector("b").textContent, rows: rows.length,
      radio_rows: rows.filter(radio).length,
      other_tiers: [...new Set(rows.filter(e => !radio(e)).map(e => e.tier))].sort(),
      other_unpinned: rows.filter(e => !radio(e) && !e.pinned).length,
      within: picture.events.filter(e => within(e, t)).length,
      within_radio: picture.events.filter(e => within(e, t) && radio(e)).length,
      // on the map: a marker, or the shading that stands for one
      markers: [...new Set([...markers.keys(), ...areas.keys()].map(ev).filter(Boolean).map(e => radio(e) ? "radio" : e.tier))].sort(),
      first: rows.slice(0, 3).map(e => [e.title, !!e.pinned, radio(e)]),
    };
  }
  out.all_events = picture.events.length;

  // The counties, on the Regional tab.
  document.querySelector('#tiers button[data-tier="regional"]').click();
  for (let i = 0; i < 40 && !areas.size; i++) await nap();
  const byCounty = picture.events.filter(e => e.counties && e.counties.length);
  const withArea = picture.events.filter(e => (e.counties && e.counties.length) || (e.shape && e.shape.length));
  out.areas_want = withArea.filter(e => e.severity >= 1 && (e.tier === "local" || e.tier === "regional")).map(e => e.key).sort();
  out.info_areas = withArea.filter(e => e.severity === 0 && (e.tier === "local" || e.tier === "regional"))
    .map(e => [e.title, areas.has(e.key)]);
  out.areas_drawn = [...areas.keys()].sort();
  out.areas_pane = [...areas.values()].every(p => p.options.pane === "areas" && map.hasLayer(p));
  out.areas_sources = [...new Set([...areas.keys()].map(k => ev(k).source + ":" + ev(k).tier))].sort();
  out.area_holds_dot = [...areas.entries()].filter(([k, p]) => ev(k).lat !== null)
    .map(([k, p]) => p.getBounds().contains(ev(k).mark || [ev(k).lat, ev(k).lon]));
  // A shaded alert has no dot over it: the symbol of its kind of weather on a
  // badge; given a figure, the figure after it, in the display's units.
  out.shaded_dots = [...areas.keys()].filter(k => !ev(k).figure && !ev(k).icon)
    .map(k => [markers.has(k) && markers.get(k).sitrepKind, !!markers.get(k).getElement().querySelector("svg.hazicon")]);
  // The kinds of weather, by an alert's name.
  out.kinds = ["Tornado Warning", "Severe Thunderstorm Watch", "Winter Storm Warning", "Lake Effect Snow Warning",
               "Freezing Rain Advisory", "Flash Flood Warning", "Coastal Flood Advisory", "High Wind Warning",
               "Wind Chill Warning", "Lake Wind Advisory", "Frost Advisory", "Excessive Heat Warning",
               "Red Flag Warning", "Freezing Fog Advisory", "Air Quality Alert", "Small Craft Advisory",
               "Special Marine Warning", "Hurricane Force Wind Warning", "Special Weather Statement"]
    .map(title => hazard({kind: "weather", source: "nws", title}));
  out.kinds_not = [hazard({kind: "weather", source: "wmo", title: "Wind Warning"}),
                   hazard({kind: "news", source: "rss", title: "Flood closes the bridge"})];
  out.levels = ["Tornado Warning", "Flash Flood Emergency", "Flood Watch", "Wind Advisory", "Rip Current Statement"]
    .map(title => hazardLevel({title}));
  const paint = (e) => { const o = areas.get(e.key).options;
    return [o.fillColor === hazardColor(hazard(e)), o.color === sevColor(e.severity), o.weight, o.dashArray || null]; };
  const frost = picture.events.find(e => e.title === "Frost Advisory" && areas.has(e.key));
  const flood = picture.events.find(e => e.title === "Flood Warning" && areas.has(e.key));
  if (frost && flood) {
    out.paint = [paint(frost), paint(flood)];
    const key = () => { const k = document.getElementById("hazkey");
      return k && !k.hidden ? [...k.querySelectorAll(".sk")].map(r => r.textContent) : null; };
    out.key = key();
    out.key_lines = [...document.querySelectorAll("#hazkey .hk-line")].map(r => r.textContent);
    out.key_swatch = document.querySelector("#hazkey .sk i").style.background !== "" &&
                     !!document.querySelector("#hazkey .sk svg.hazicon");
    const li = [...document.querySelectorAll("#list li")].find(l => (ev(l.dataset.key) || {}).title === "Flood Warning");
    out.list_badge = !!li && !!li.querySelector(".badge svg.hazicon");
    // A watch: dashed. An alert of no kind: its severity's color through, and no badge.
    const was = [flood.title, frost.title];
    flood.title = "Flood Watch"; frost.title = "Special Weather Statement"; drawMarkers();
    const o = areas.get(frost.key).options;
    out.watch = paint(flood);
    out.no_kind = [o.fillColor === sevColor(frost.severity), o.weight, markers.has(frost.key)];
    [flood.title, frost.title] = was; drawMarkers();
    frost.figure = {what: "low", value: 33, low: null};
    drawMarkers();
    const b = markers.get(frost.key);
    const span = b && b.getElement() && b.getElement().querySelector("span");
    out.badge = span ? [span.textContent, span.className, areas.get(frost.key).getBounds().contains(b.getLatLng())] : null;
    settings.units = "km"; drawMarkers();
    out.badge_km = (markers.get(frost.key).getElement().querySelector("span") || {}).textContent;
    settings.units = "mi"; frost.figure = null; drawMarkers();
    out.badge_gone = (markers.get(frost.key).getElement().querySelector("span") || {}).textContent;
    // Two badges in one place: one keeps its figure, the other is tucked under it.
    const dots = picture.events.filter(e => e.lat !== null && shown(e) && !e.icon);
    const worst = Math.max(...dots.map(e => e.severity));       // so nothing else's badge outranks them
    const pair = dots.filter(e => e.severity === worst).slice(0, 2);     // equals: the figure decides
    pair[0].figure = {what: "gust", value: 60, low: null}; pair[1].figure = {what: "gust", value: 45, low: null};
    drawMarkers();
    markers.get(pair[1].key).setLatLng(markers.get(pair[0].key).getLatLng()); declutter();
    const tucked = k => markers.get(k).getElement().classList.contains("tucked");
    out.overlap = [tucked(pair[0].key), tucked(pair[1].key),
                   markers.get(pair[1].key).options.zIndexOffset < markers.get(pair[0].key).options.zIndexOffset];
    pair[0].figure = pair[1].figure = null; drawMarkers();
    select(frost.key, true);
    out.area_popup = markers.get(frost.key).isPopupOpen();
    out.area_popup_text = (document.querySelector(".leaflet-popup-content") || {}).innerText || "";
    select(null, false); map.closePopup();
  }
  out.area_rings = [...areas.entries()].filter(([k, p]) => ev(k).counties.length)
    .map(([k, p]) => [ev(k).counties.length, p.getLatLngs().length]);
  out.boxes = [...areas.keys()].map(ev).filter(e => e.shape.length).map(e => e.source + ":" + e.tier + ":" + e.title).sort();
  const farBox = picture.events.find(e => e.shape && e.shape.length && (e.tier === "national" || e.tier === "global"));
  const far = byCounty.find(e => e.tier === "national" || e.tier === "global");
  out.far_title = far ? far.title : null;
  document.querySelector('#tiers button[data-tier="all"]').click(); await nap(400);
  out.far_before = far ? areas.has(far.key) : null;
  if (far) { select(far.key, false); await nap(400); }
  out.far_selected = far ? areas.has(far.key) : null;
  if (far) { select(null, false); await nap(400); }
  out.far_after = far ? areas.has(far.key) : null;
  out.farbox_before = farBox ? areas.has(farBox.key) : null;
  if (farBox) { select(farBox.key, false); await nap(400); }
  out.farbox_selected = farBox ? areas.has(farBox.key) : null;
  if (farBox) { select(null, false); await nap(400); }
  out.county_file = performance.getEntriesByType("resource").filter(e => e.name.endsWith("/maps/county-areas.json")).length;
  out.radio_total = picture.events.filter(radio).length;
  out.pinned_total = picture.events.filter(e => e.pinned && !radio(e)).length;
  out.newest_radio_newer_than_pins = Math.max(...picture.events.filter(radio).map(e => e.time)) >
                                      Math.max(...picture.events.filter(e => e.pinned).map(e => e.time));
  out.ticker = !!document.getElementById("ticker") || !!document.getElementById("crawl");
  out.gists = [...document.querySelectorAll("#list li")].map(li => [!!ev(li.dataset.key) && !!ev(li.dataset.key).pinned,
    (li.querySelector(".gist") || {}).textContent || null, ev(li.dataset.key) ? ev(li.dataset.key).summary : null]);
  // The radar painted by type, on made-up pixels.
  const px = (rgb, a) => [rgb >> 16, (rgb >> 8) & 255, rgb & 255, a];
  const ref = new Uint8ClampedArray([].concat(
    px(0x00C800, 255), px(0x00C800, 255), px(0x00C800, 255), px(0x9C9B7B, 102), px(0, 0),
    px(0xFF0000, 255), px(0x00ECEC, 255)));
  const typ = new Uint8ClampedArray([].concat(
    px(0xC8C8C8, 255), px(0x0450A4, 255), px(0, 0), px(0xC8C8C8, 255), px(0xC8C8C8, 255),
    px(0x6EFFFF, 255), px(0xC8C8C8, 255)));
  const counts = paintTypes(ref, typ);
  const hex = i => "#" + [ref[i * 4], ref[i * 4 + 1], ref[i * 4 + 2]].map(v => v.toString(16).padStart(2, "0")).join("") + "/" + ref[i * 4 + 3];
  out.typed = [counts, [0, 1, 2, 3, 4, 5, 6].map(hex)];
  const cv = document.createElement("canvas"); cv.width = cv.height = 4;
  const ov = new CanvasOverlay(cv, [[30, -100], [40, -90]], { pane: "radar", opacity: 0.75, interactive: false }).addTo(map);
  out.typed_canvas = [map.getPane("radar").contains(cv), cv.classList.contains("leaflet-image-layer"), cv.style.opacity];
  ov.remove();
  radarKey(true);
  const rk = document.getElementById("radar-key");
  out.typed_key = [rk.hidden, [...rk.querySelectorAll("b")].map(b => b.textContent), rk.querySelectorAll("i").length];
  radarKey(false);
  out.typed_key_off = rk.hidden;
  // What the Settings dialog says a feed keeps.
  out.feed_say = [feedFilterSay({}), feedFilterSay({ breaking: true, words: [], max_age_hours: 12 }),
                  feedFilterSay({ breaking: true, words: ["Nisswa", "Hwy 371"], max_age_hours: 0 }),
                  !!document.getElementById("s-feed-breaking")];
  // The news line: the news feeds' headlines on a line of their own, stepped.
  // An event pressed earlier took the line to that event's feed
  // (test_feedfollow.py): back to the news, as its chip does.
  feedSelect(feedGroups(picture.sources).find(feedIsNews).name);
  const nl = () => { const b = document.getElementById("news-now");
    return [".nl-src", ".nl-title", ".nl-n"].map((c) => b.querySelector(c).textContent); };
  out.news_line = [document.getElementById("newsline").hidden, nl()];
  stepNews();
  out.news_step = nl();
  out.news_kept_out = [picture.events.some((e) => e.source === "kx7" || e.source === "wire"),
    [...document.querySelectorAll("#list li")].some((li) => /^(kx7|wire):/.test(li.dataset.key || ""))];
  out.news_animated = getComputedStyle(document.getElementById("news-now")).animationName;
  document.getElementById("news-now").click();
  out.news_dialog = [document.getElementById("news").open,
    [...document.querySelectorAll("#news-list .ntitle")].map((x) => x.textContent),
    document.querySelectorAll("#news-list a[target=_blank]").length];
  document.getElementById("news").close();
  // A new marker blinks by a timer, not a CSS animation.
  const nm = L.circleMarker([41.6, -93.6], { radius: 6, className: "pulse" }).addTo(map);
  const np_ = nm.getElement();
  const sw = () => getComputedStyle(np_).strokeWidth;
  blink();     // one made between ticks starts unlit; from here on it flips with each
  const b2 = [np_.classList.contains("hi"), sw()]; blink();
  const b3 = [np_.classList.contains("hi"), sw()];
  out.blink = [b2[0] !== b3[0], b2[1] !== b3[1] && [b2[1], b3[1]].includes("9px"), BLINK_MS,
               document.getAnimations().filter((a) => a.playState === "running").map((a) => a.animationName || "?")];
  nm.remove();
  // The operator's feeds of one kind share a chip.
  const fs = (name, group, state, events) => ({ name: name, label: name.toUpperCase(), group: group, state: state, events: events });
  const fold = (list) => feedGroups(list).map((c) => [c.label, c.state, c.events]);
  out.feed_chips = [
    fold([fs("nws", "", "live", 4), fs("a", "news", "live", 1), fs("b", "news", "live", 2), fs("c", "news", "live", 0),
          fs("f", "logistics", "live", 3), fs("p25", undefined, "live", 5)]),
    fold([fs("a", "news", "live", 1), fs("b", "news", "down", 0), fs("c", "news", "live", 0)]),
    fold([fs("a", "news", "down", 0), fs("b", "news", "waiting", 0)])];

  // Snow and ice: off, then on, then off again.
  const snowAsked = () => performance.getEntriesByType("resource").filter(e => e.name.includes("/api/snowice")).length;
  const snowPane = () => [map.getPane("snow").querySelectorAll("img").length, map.getPane("snow").querySelectorAll("path").length];
  const snowRadio = v => document.querySelector('input[name="mapctl-snow"][value="' + v + '"]');
  out.snow_off = [snowRadio("off").checked, snowAsked(), snowPane(), document.getElementById("snow-say").textContent];
  snowRadio("on").click();
  for (let i = 0; i < 40 && !snow.layers.length; i++) await nap();
  // How this browser writes the demo's day, November 7, in its own locale:
  // "Nov 7" in the US, "7 Nov" on a Pi set to the UK's.
  out.nov7 = new Date(Date.UTC(2026, 10, 7, 12)).toLocaleDateString(undefined,
    { month: "short", day: "numeric", timeZone: "UTC" });
  out.snow_on = [snowAsked() > 0, snowPane(), document.getElementById("snow-say").textContent,
                 +getComputedStyle(map.getPane("snow")).zIndex < +getComputedStyle(map.getPane("radar")).zIndex,
                 localStorage.getItem("sitrep-snow")];
  snowRadio("off").click(); await nap();
  out.snow_off_again = [snowPane(), document.getElementById("snow-say").textContent, snow.layers.length];
  out.away = performance.getEntriesByType("resource").map(e => e.name).filter(u => !u.startsWith(location.origin));
  resolve(JSON.stringify(out));
})
""" % {"radio": json.dumps(list(RADIO))}

# The saved view, in a context of its own so nothing is stored at the start.
PERSIST = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const ready = w => { try { return w.eval("!!(picture && stationMarker)"); } catch (e) { return false; } };
  for (let i = 0; i < 60 && !ready(window); i++) await nap();
  await nap(300);
  const st = picture.station, v0 = JSON.parse(localStorage.getItem("sitrep-view"));
  const out = {first: [v0.tier, v0.zoom, Math.abs(v0.lat - st.lat) < 0.01 && Math.abs(v0.lon - st.lon) < 0.01]};
  document.querySelector('#tiers button[data-tier="regional"]').click();
  await nap(1500);
  map.setView([46.4, -94.2], 9, { animate: false });
  await nap(300);
  out.saved = JSON.parse(localStorage.getItem("sitrep-view"));
  const open = async query => {
    const f = document.createElement("iframe");
    f.style.width = "1280px"; f.style.height = "800px";
    f.src = location.pathname + query;
    document.body.append(f);
    for (let i = 0; i < 60 && !ready(f.contentWindow); i++) await nap();
    await nap(500);
    const w = f.contentWindow, c = w.eval("map.getCenter()");
    const got = [w.eval("tier"), +c.lat.toFixed(2), +c.lng.toFixed(2), w.eval("map.getZoom()"),
                 w.document.querySelector("#tiers button.on").dataset.tier];
    f.remove();
    return got;
  };
  out.reload = await open("");
  out.address = await open("?tier=local");
  localStorage.setItem("sitrep-view", "{damaged");
  out.damaged = await open("");
  resolve(JSON.stringify(out));
})
"""

# The remote monitor, in a context of its own. A made-up alert is slipped
# into the page's polls; the visit is shortened to 3 s.
MONITOR = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const extra = [];
  const realFetch = window.fetch;
  window.fetch = async (u, o) => {
    const r = await realFetch(u, o);
    if (!String(u).includes("api/events") || !extra.length) return r;
    const j = await r.json();
    j.events = extra.concat(j.events);
    return new Response(JSON.stringify(j), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  for (let i = 0; i < 60 && !(picture && stationMarker && monitor.seen); i++) await nap();
  const out = {};
  const base = picture.events.find(e => e.source === "nws" && e.lat !== null);
  const make = (key, severity, tier, lat, lon) => Object.assign({}, base, {
    key, severity, tier, lat, lon, mark: null, counties: [], shape: [], figure: null, icon: "",
    new: true, pinned: false, time: picture.time, first_seen: picture.time, title: "Made-up " + key });
  const arrive = async (...evs) => { extra.push(...evs); for (let i = 0; i < 30 && monitor.seen && !evs.every(e => monitor.seen.has(e.key)); i++) await nap(); await nap(300); };
  const radio = v => document.querySelector('input[name="mapctl-monitor"][value="' + v + '"]');
  const here = () => { const c = map.getCenter(); return [+c.lat.toFixed(1), +c.lng.toFixed(1), map.getZoom()]; };

  out.off = [radio("off").checked, monitor.visits, monitor.chimes];
  await arrive(make("t:off", 3, "national", 47.6, -122.3));
  out.off_after = [monitor.visits, monitor.chimes, monitor.visiting];

  document.querySelector('#tiers button[data-tier="regional"]').click();
  await nap(1500);
  radio("on").click();
  monitor.visitMs = 3000;
  const home = here();
  const saved = localStorage.getItem("sitrep-view");
  out.on = [localStorage.getItem("sitrep-monitor"), monitor.visits];

  // Not worth a visit (the demo's Regional view runs from Arizona to Ohio): minor far off, moderate beyond the Regional ring, severe already in view.
  const c = map.getCenter();
  await arrive(make("t:minor", 1, "national", 47.6, -122.3), make("t:moderate", 2, "national", 47.6, -122.3),
               make("t:inview", 3, "local", c.lat, c.lng));
  out.skipped = [monitor.visits, monitor.chimes, monitor.visiting];

  // A severe alert near Seattle, off the Regional map: visited.
  await arrive(make("t:severe", 3, "national", 47.6, -122.3));
  await nap(1200);
  const at = map.getCenter();
  out.visit = [monitor.visiting, selected, monitor.chimes, Math.abs(at.lat - 47.6) < 1 && Math.abs(at.lng + 122.3) < 1,
               markers.has("t:severe") || areas.has("t:severe"),
               !!document.querySelector('#list li.sel[data-key="t:severe"]'), tier,
               document.getElementById("monitor-say").textContent];
  for (let i = 0; i < 40 && monitor.touring; i++) await nap();
  await nap(300);
  out.back = [here(), home, monitor.visiting, selected, localStorage.getItem("sitrep-view") === saved,
              markers.has("t:severe") || areas.has("t:severe"), document.getElementById("monitor-say").textContent];

  // Touched mid-visit: the visit ends where it is.
  await arrive(make("t:touch", 4, "national", 25.8, -80.2));
  await nap(1200);
  document.getElementById("map").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  await nap(1500);
  const t = map.getCenter();
  out.touched = [monitor.visiting, monitor.touring, Math.abs(t.lat - 25.8) < 1 && Math.abs(t.lng + 80.2) < 1];

  // The tone waits while a P25 call is being played, and sounds when it ends.
  const was = [audio.on, np.shown], n = monitor.chimes;
  audio.on = true; np.shown = { tgid: "1", tag: "Made-up call" };
  chimeWhenClear(); await nap(1200);
  const during = monitor.chimes - n;
  np.shown = null; await nap(800);
  out.tone_waits = [during, monitor.chimes - n];

  // Sequenced: a call due to play holds it; so does the call, and the gap after it.
  let m = monitor.chimes;
  np.shown = null; np.ended = 0;
  np.pending = [{ at: Date.now() + 1500, raw: "[38601] Law Main 1" }];
  chimeWhenClear(); await nap(500);
  const due = monitor.chimes - m;
  np.pending = []; np.shown = { tgid: "38601", tag: "Law Main 1" }; await nap(500);
  const playing = monitor.chimes - m;
  np.shown = null; np.ended = Date.now(); await nap(500);
  const gap = monitor.chimes - m;
  await nap(1000);
  out.seq_waits = [due, playing, gap, monitor.chimes - m];

  // An idle title due is no call: it does not hold the tone.
  m = monitor.chimes; np.ended = 0;
  np.pending = [{ at: Date.now() + 1000, raw: "[idle]" }];
  chimeWhenClear(); await nap(500);
  out.seq_idle = monitor.chimes - m;
  np.pending = [];

  // A visit whose sound waits: its time runs from the sound, and the line says why it waits.
  m = monitor.chimes;
  np.shown = { tgid: "38601", tag: "Law Main 1" };
  await arrive(make("t:seq", 4, "national", 47.6, -122.3));     // the map was left at Miami
  await nap(3500);      // longer than the visit's 3 s
  out.seq_visit = [monitor.visiting, monitor.chimes - m, document.getElementById("monitor-say").textContent];
  np.shown = null; np.ended = Date.now() - 5000;
  await nap(600);
  const sounded = monitor.chimes - m;
  await nap(1500);
  out.seq_visit_after = [sounded, monitor.visiting];
  document.getElementById("map").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  await nap(300);

  // A visit ended while its sound waited makes none.
  m = monitor.chimes;
  np.shown = { tgid: "38601", tag: "Law Main 1" };
  await arrive(make("t:seq2", 4, "national", 25.8, -80.2));    // and is now at Seattle
  await nap(600);
  const began = monitor.visiting;
  document.getElementById("map").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  np.shown = null; np.ended = 0;
  await nap(800);
  out.seq_gone = [began, monitor.visiting, monitor.chimes - m];

  // Traffic without a gap: after SEQ.maxWaitMs it sounds, the call turned down under it, then back.
  const maxWas = SEQ.maxWaitMs;
  SEQ.maxWaitMs = 600;
  m = monitor.chimes;
  np.shown = { tgid: "38601", tag: "Law Main 1" };
  chimeWhenClear(); await nap(1000);
  const under = [monitor.chimes - m, audio.el.volume];
  await nap(1500);
  out.seq_forced = under.concat([audio.el.volume]);
  SEQ.maxWaitMs = maxWas;
  np.shown = null;
  [audio.on, np.shown] = was;
  resolve(JSON.stringify(out));
})
"""

# SITREP just started (Scott, 2026-12-10: "only new ones received after it
# is done cataloging them"): the page's polls say it is still cataloging
# until told otherwise, with alerts arriving meanwhile.
CATALOG = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const extra = [];
  let catalog = true;
  const realFetch = window.fetch;
  window.fetch = async (u, o) => {
    const r = await realFetch(u, o);
    if (!String(u).includes("api/events")) return r;
    const j = await r.json();
    j.events = extra.concat(j.events);
    j.cataloging = catalog;
    j.started_at = j.time - 30;
    return new Response(JSON.stringify(j), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  for (let i = 0; i < 60 && !(picture && stationMarker && monitor.seen); i++) await nap();
  monitor.visitMs = 1500;
  document.querySelector('#tiers button[data-tier="regional"]').click();     // Seattle off the map
  await nap(1500);
  const out = {};
  const base = picture.events.find(e => e.source === "nws" && e.lat !== null);
  const make = (key, age) => Object.assign({}, base, {
    key, severity: 4, tier: "national", lat: 47.6, lon: -122.3, mark: null, counties: [], shape: [], figure: null,
    icon: "", new: true, pinned: false, time: picture.time - age, first_seen: picture.time, title: "Made-up " + key });
  const arrive = async (...evs) => { extra.push(...evs); for (let i = 0; i < 30 && !evs.every(e => monitor.seen.has(e.key)); i++) await nap(); await nap(400); };
  await arrive(make("c:old1", 3600), make("c:old2", 600));
  out.during = [monitor.visits, monitor.chimes, document.getElementById("monitor-say").textContent];
  await arrive(make("c:since", 5));
  out.scanback = [monitor.visits, monitor.visiting];
  for (let i = 0; i < 40 && monitor.visiting; i++) await nap();
  catalog = false;
  await nap(1500);
  await arrive(make("c:new", 7200));
  out.after = [monitor.visits, monitor.visiting];
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    port = _browser._free_port()
    empty = Path(tempfile.mkdtemp()) / "sitrep.toml"
    empty.write_text("")
    server = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo", "--demo-town", "Des Moines, IA", "--port", str(port),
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
        got = json.loads(_browser.evaluate(base + "?far=on", LOOK) or "{}")
        tabs = got.get("tabs") or {}
        g, n, r, a = (tabs.get(t) or {} for t in ("global", "national", "radio", "all"))
        check("the demo has radio, and the Radio tab shows", (got.get("radio_total", 0) > 0, r.get("hidden")), (True, False))

        g, n, rg, lo = (tabs.get(t) or {} for t in ("global", "national", "regional", "local"))
        check("Global: every event, the nearer rings' included", (g.get("rows"), g.get("count")),
              (got.get("all_events"), got.get("all_events")))
        check("National: everything within its ring, Local and Regional too",
              (n.get("other_tiers"), n.get("rows"), n.get("count")),
              (["local", "national", "regional"], n.get("within", 0) + got.get("radio_total", 0) - n.get("within_radio", 0),
               n.get("within")))
        check("Regional: Local's events and its own, in the list and on the map it frames",
              (rg.get("other_tiers"), [t for t in rg.get("markers") or [] if t != "radio"], rg.get("count")),
              (["local", "regional"], ["local", "regional"], rg.get("within")))
        check("  and every radio entry in its list", rg.get("radio_rows"), got.get("radio_total"))
        check("Local: its own ring alone, and every radio entry",
              (lo.get("other_tiers"), lo.get("radio_rows")), (["local"], got.get("radio_total")))
        check("  the count runs outward: Local, Regional, National, Global",
              lo.get("count", 0) <= rg.get("count", 0) <= n.get("count", 0) <= g.get("count", 0) and lo.get("count", 0) > 0,
              True)

        check("Radio: the radio and the pinned warnings, nothing else",
              (r.get("radio_rows"), r.get("other_unpinned"), r.get("rows")),
              (got.get("radio_total"), 0, got.get("radio_total", 0) + got.get("pinned_total", 0)))
        check("  the pinned warnings are the Iowa flood warnings and the road closed",
              sorted(t for t, pin, radio in r.get("first") or [] if pin),
              ["Flood Warning", "Flood Warning", "Road closed: Tree down across both lanes"])
        check("  on its map too: the radio placed and the warnings", set(r.get("markers") or []) <= {"radio", "local"}, True)
        check("  its count is what it shows", r.get("count"), r.get("rows"))

        check("All: pinned first, above radio traffic newer than them",
              (got.get("newest_radio_newer_than_pins"), [pin for _, pin, _ in a.get("first") or []]), (True, [True, True, True]))

        gists = got.get("gists") or []
        check("a pinned alert's row gives its summary",
              [g for pin, g, summary in gists if pin and summary] == [s for pin, g, s in gists if pin and s] != [], True)
        check("  and no other row does", [g for pin, g, _ in gists if not pin and g is not None], [])
        check("the ticker switched off: no footer, and the page runs without it", got.get("ticker"), False)
        check("counties or polygon shaded for every alert with an area within the Regional ring",
              (got.get("areas_drawn"), bool(got.get("areas_want"))), (got.get("areas_want"), True))
        check("  the NWS frost advisories (Regional) and flood warnings (Local), and nothing else",
              got.get("areas_sources"), ["nws:local", "nws:regional"])
        check("  but not an info alert: NOAA Weather Radio's weekly test leaves Polk County clear",
              got.get("info_areas"), [["Required Weekly Test", False]])
        check("  the Iowa flood warnings drawn as their own boxes",
              got.get("boxes"), ["nws:local:Flood Warning", "nws:local:Flood Warning"])
        check("  under the markers, in their own pane", got.get("areas_pane"), True)
        check("  each covers the place its marker is, the middle of its counties",
              bool(got.get("area_holds_dot")) and all(got.get("area_holds_dot")), True)
        check("  and has no dot over it: a badge with the symbol of its kind of weather",
              (bool(got.get("shaded_dots")), [d for d in got.get("shaded_dots") or [] if d != ["figure", True]]), (True, []))
        check("the kind of weather, by an alert's name: the first kind with a word in it",
              got.get("kinds"),
              ["storm", "storm", "winter", "winter", "winter", "flood", "marine", "wind", "temp", "wind", "temp", "temp",
               "fire", "fog", "fog", "marine", "marine", "marine", ""])
        check("  only the NWS's alerts, its own or heard by SongBird", got.get("kinds_not"), ["", ""])
        check("  warning, watch or advisory, by its last word", got.get("levels"),
              ["warning", "warning", "watch", "advisory", "advisory"])
        check("  filled in its kind's color, outlined in its severity's: thin for an advisory, heavy for a warning",
              got.get("paint"), [[True, True, 1, None], [True, True, 2.5, None]])
        check("  dashed for a watch", got.get("watch"), [True, True, 2, "7 5"])
        check("  an alert of no kind: its severity's color through, and no badge", got.get("no_kind"), [True, 1, False])
        check("  the key on the map: the kinds shaded now and no others", got.get("key"), ["Flood", "Heat and cold"])
        check("    each with its color and symbol, and how an outline is read",
              (got.get("key_swatch"), got.get("key_lines")), (True, ["Warning", "Watch", "Advisory"]))
        check("  the symbol on the list's badge too", got.get("list_badge"), True)
        check("  an alert's figure on a badge of its severity's color, inside its counties",
              got.get("badge"), ["33\u00b0F", "sev1", True])
        check("  in the display's units", got.get("badge_km"), "1\u00b0C")
        check("  the figure gone, the symbol stays", got.get("badge_gone"), "")
        check("  two in one place: the larger keeps its figure, the other is tucked to a dot under it",
              got.get("overlap"), [False, True, True])
        check("  chosen in the list, a shaded alert's popup opens on its badge",
              (got.get("area_popup"), "Frost Advisory" in (got.get("area_popup_text") or "")), (True, True))
        check("  a county's outline for each county named",
              all(names == rings for names, rings in got.get("area_rings") or [[1, 0]]), True)
        check("  the outlines fetched once, from the unit", got.get("county_file"), 1)
        check("an alert by county farther out: not shaded, shaded while selected, then not",
              (bool(got.get("far_title")), got.get("far_before"), got.get("far_selected"), got.get("far_after")),
              (True, False, True, False))
        check("a storm-based warning farther out: drawn only while selected",
              (got.get("farbox_before"), got.get("farbox_selected")), (False, True))
        typed = got.get("typed") or [{}, []]
        check("the radar painted by type: 30 dBZ snow, rain, no type; faint and empty left; 55 dBZ rain; 10 dBZ snow",
              typed[1], ["#1b3fb4/255", "#1f9a1f/255", "#b4b4b4/110", "#9c9b7b/102", "#000000/0",
                         "#c80000/255", "#d2e9ff/255"])
        check("  counted as it painted", typed[0], {"rain": 2, "snow": 2, "none": 1})
        check("Settings: a feed's list line says what it keeps, and the add form has the box",
              got.get("feed_say"), ["", " · only breaking news · up to 12 h old",
                                    " · only breaking news or Nisswa, Hwy 371", True])
        # The story both stations carry is first, as its newest report,
        # and one headline: the other station's is not a fifth, but under
        # it in the dialog (stories.py).
        check("the news line: shown, the story two stations carry first, with its station and how many more",
              got.get("news_line"), [False, ["KX 7 News +1", "Missing Altoona teenager found safe",
                                            "1 of 4"]])
        check("  it steps to the next, the newest of the rest", got.get("news_step"),
              ["KX 7 News", "Hwy 65 closed at Mitchellville after a semi rollover", "2 of 4"])
        check("  the news is not in the picture the list and map draw, nor in the list",
              got.get("news_kept_out"), [False, False])
        check("  and nothing on it animates", got.get("news_animated"), "none")
        check("  pressed, every story held, the one two stations carry and then the rest newest first, each with its story",
              got.get("news_dialog"), [True, ["Missing Altoona teenager found safe",
                                              "Hwy 65 closed at Mitchellville after a semi rollover",
                                              "Crews restore power to most of Ankeny after an outage",
                                              "Two injured in a crash on I-35 near Ames"], 5])
        check("a new marker blinks by the timer every 0.8 s, and nothing on the page animates",
              got.get("blink"), [True, True, 800, []])
        check("the bar: news feeds share one chip, a lone feed keeps its own, the rest as they were",
              got.get("feed_chips"),
              [[["NWS", "live", 4], ["News 3", "live", 3], ["F", "live", 3], ["P25", "live", 5]],
               [["News 2 of 3", "stale", 1]],
               [["News 0 of 2", "down", 0]]])
        check("  the painted picture a canvas in the radar's pane", got.get("typed_canvas"), [True, True, "0.75"])
        check("  the key under the switch: rain and snow, light to heavy",
              got.get("typed_key"), [False, ["Rain", "Snow"], 14])
        check("  and hidden when the radar is not painted", got.get("typed_key_off"), True)
        check("snow and ice: off at first, and nothing asked for them",
              got.get("snow_off"), [True, 0, [0, 0], ""])
        check("  switched on: the day's fill, the snow line and the ice edge, the source and the day named"
              " (Nov 7, in the browser's own way of writing it)",
              (got.get("snow_on"), "7" in (got.get("nov7") or "")),
              ([True, [1, 2], "Snow and ice: US National Ice Center, %s" % got.get("nov7"), True, "on"], True))
        check("  switched off: all of it gone", got.get("snow_off_again"), [[0, 0], "", 0])
        check("nothing asked of anywhere but the unit, by the page", got.get("away"), [])

        mon = json.loads(_browser.evaluate(base + "?far=on", MONITOR) or "{}")
        check("the monitor: off at first, and a severe alert off the map is not visited",
              (mon.get("off"), mon.get("off_after")), ([True, 0, 0], [0, 0, None]))
        check("  switched on, and remembered", mon.get("on"), ["on", 0])
        check("  not visited: minor far off, moderate beyond Regional, severe already in view",
              mon.get("skipped"), [0, 0, None])
        check("  a severe alert off the map: flown to whatever the tab, chosen, a tone, said",
              mon.get("visit"), ["t:severe", "t:severe", 1, True, True, True, "regional",
                                 "Monitor: showing a new alert for 3 s"])
        back = mon.get("back") or [None, None]
        check("  then back where the map was left, the saved view untouched, the alert off the tab again",
              [back[0] == back[1]] + back[2:], [True, None, None, True, False, ""])
        check("  touched mid-visit: the visit ends, and the map stays where it is",
              mon.get("touched"), [None, False, True])

        check("  the tone waits for a P25 call being played to end", mon.get("tone_waits"), [0, 1])
        check("  sequenced: held by a call due, by the call, by the gap after, then sounds",
              mon.get("seq_waits"), [0, 0, 0, 1])
        check("  an idle title due does not hold it", mon.get("seq_idle"), 1)
        check("  a visit whose sound waits stays, and says why",
              mon.get("seq_visit"), ["t:seq", 0, "Monitor: the alert's tone waits its turn: a call is playing"])
        check("  its time runs from the sound", mon.get("seq_visit_after"), [1, "t:seq"])
        check("  a visit ended while its sound waited makes none", mon.get("seq_gone"), ["t:seq2", None, 0])
        check("  no gap in SEQ.maxWaitMs: it sounds, the call turned down under it, then back up",
              mon.get("seq_forced"), [1, 0.3, 1])
        opened = json.loads(_browser.evaluate(base + "?far=on&monitor=on", """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  for (let i = 0; i < 60 && !(picture && monitor.seen); i++) await nap();
  await nap(6000);
  resolve(JSON.stringify([monitor.on, monitor.seen.size > 0, monitor.visits, monitor.chimes]));
})""") or "[]")
        check("  opened with ?monitor=on: what was already there is not visited", opened, [True, True, 0, 0])
        cat = json.loads(_browser.evaluate(base + "?far=on&monitor=on", CATALOG) or "{}")
        check("SITREP just started, cataloging its sources: what comes in is not visited, and the line says why",
              cat.get("during"), [0, 0, "Monitor: SITREP is taking in what its sources hold after starting; "
                                     "new alerts are shown once it has"])
        check("  the scan-back: one taken in then whose own time is after SITREP started is visited",
              cat.get("scanback"), [1, "c:since"])
        check("  and once it has cataloged them, a new one arriving is visited", cat.get("after"), [2, "c:new"])

        kept = json.loads(_browser.evaluate(base + "?far=on", PERSIST) or "{}")
        check("the view: a first visit opens on All, framed on the station, and saves that",
              kept.get("first"), ["all", 4, True])
        check("  a tab chosen and the map moved are saved as they happen",
              kept.get("saved"), {"tier": "regional", "lat": 46.4, "lon": -94.2, "zoom": 9})
        check("  a reload opens on that tab, at that center and zoom",
              kept.get("reload"), ["regional", 46.4, -94.2, 9, "regional"])
        address = kept.get("address") or []
        check("  ?tier= in the address opens its tab, framed as a tab frames it",
              (address[:1], address[4:], address[3:4] != [9]), (["local"], ["local"], True))
        check("  a damaged saved view is ignored: All, as on a first visit",
              (kept.get("damaged") or [None])[0::4], ["all", "all"])
    finally:
        server.terminate()
        server.wait(timeout=10)

finish()
