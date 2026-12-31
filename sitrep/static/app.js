// SITREP display: polls /api/events and draws the map, the tiered list
// and, when index.html has it, the bottom crawl (switched off: see
// drawCrawl). All text from the feeds goes in through
// textContent, never innerHTML: a feed's words are data.
"use strict";

const POLL_MS = 5000;
const SEV = ["info", "minor", "moderate", "severe", "extreme"];
let settings = null;
let picture = null;
let tier = "all";
let selected = null;
let lastOk = 0;
const markers = new Map();      // key -> Leaflet circle marker
const areas = new Map();        // key -> Leaflet polygon of the counties an alert covers
const tracks = new Map();       // key -> Leaflet group of a storm's cone, wind field, warnings, surge, track and points
let countyShapes = null;        // FIPS -> rings of [lat, lon], loaded when first wanted
let countyLoad = null;
let rings = [];
let stationMarker = null;
let stationAt = null;         // where the station was last drawn: it moves in field operations
let crawlKey = "";
let reportStatus = { can_send: false };
let reporting = null;           // the event the dialog is open for

// Opened by launch.sh full screen (kiosk=1 in the address): an Exit
// button, since a touch screen has no keyboard to leave by, and no links
// out - a page opened from one would fill the screen with no way back.
const KIOSK = new URLSearchParams(location.search).get("kiosk") === "1";
// A screen worked by a finger: no hover, so what a mouse reads in a
// tooltip is shown on a tap instead (the source chips).
const TOUCH = matchMedia("(hover: none)").matches;

const map = L.map("map", { worldCopyJump: true, zoomControl: true }).setView([20, 0], 2);

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}

function distance(km) {
  if (km === null || km === undefined) return "";
  if (settings.units === "km") return Math.round(km).toLocaleString() + " km";
  return Math.round(km / 1.609344).toLocaleString() + " mi";
}

function ago(t) {
  const s = Math.max(0, picture.time - t);
  if (s < 90) return "just now";
  if (s < 5400) return Math.round(s / 60) + " min ago";
  if (s < 129600) return Math.round(s / 3600) + " h ago";
  return Math.round(s / 86400) + " d ago";
}

function sevColor(n) {
  return getComputedStyle(document.documentElement).getPropertyValue("--sev" + n).trim();
}

// GDACS's alert level (green, orange, red: its estimate of the harm) is
// the color of the title, where GDACS's own titles had the word. The
// title says the level in words to a pointer and a screen reader, for
// whoever cannot tell the colors apart; the detail card says it too.
const GDACS_LEVELS = { "#3fb950": "Green", "#fb923c": "Orange", "#ef4444": "Red" };
function levelSay(ev) {
  if (!ev || ev.source !== "gdacs" || !GDACS_LEVELS[ev.color]) return "";
  return "GDACS alert level: " + GDACS_LEVELS[ev.color] + ", its estimate of the harm";
}

function badge(ev) {
  const b = el("span", "badge sev" + ev.severity, SEV[ev.severity]);
  const kind = hazard(ev);          // a weather alert's kind: its symbol, as on the map
  if (kind) { b.prepend(hazardIcon(kind)); b.title = HAZARDS[kind][0]; }
  return b;
}

// --- what kind of weather an alert is ---

// Scott, 2026-12-22: "advisory types should be distinguished by color and
// strength", told "from across the room", with "a small key on the map".
// A weather alert of the NWS's (its own, or NOAA Weather Radio's heard by
// SongBird) is one of eight kinds, by the words of its name, the first kind
// below with a word in it: so a Wind Chill Warning is heat and cold, not
// wind, a Coastal Flood Advisory the coast's, a Freezing Fog Advisory fog.
// The kind is the color its counties are filled with and the symbol on
// its badge; how strong it is stays the severity's color, on the outline
// and the badge, as for everything else on the map. Each: its name in the
// key, its words, its symbol (16 by 16, filled, or drawn when "line").
const HAZARDS = {
  marine: ["Coast and water", ["marine", "small craft", "gale", "surf", "rip current", "coastal", "lakeshore",
    "beach", "storm surge", "hurricane", "tropical", "typhoon", "tsunami", "seas", "freezing spray", "low water",
    "seiche"], "line", "M1 6q1.75-2.5 3.5 0t3.5 0 3.5 0 3.5 0M1 11q1.75-2.5 3.5 0t3.5 0 3.5 0 3.5 0"],
  storm: ["Thunderstorm, tornado", ["tornado", "thunderstorm", "severe weather"], "", "M9.5 1 3.5 9h4l-1 6 6-8.5h-4z"],
  flood: ["Flood", ["flood", "hydrologic"], "",
    "M8 1.5C5 6 3.5 8.2 3.5 10.5a4.5 4.5 0 0 0 9 0C12.5 8.2 11 6 8 1.5z"],
  fire: ["Fire weather", ["fire", "red flag"], "",
    "M8 1c1 3 4 4.5 4 8.5a4 4 0 0 1-8 0c0-1.8.8-2.8 1.6-3.6.2 1.2.9 1.8 1.4 1.8C7.6 6 6.8 3.5 8 1z"],
  fog: ["Fog, smoke, dust", ["fog", "smoke", "air quality", "air stagnation", "dust", "ashfall"], "line",
    "M2 4.5h12M1 8h10M4 11.5h11"],
  winter: ["Snow and ice", ["winter", "blizzard", "snow", "ice storm", "freezing rain", "freezing drizzle", "sleet",
    "lake effect", "avalanche"], "line", "M8 1v14M2 4.5l12 7M2 11.5l12-7"],
  temp: ["Heat and cold", ["heat", "cold", "wind chill", "freeze", "frost"], "",
    "M8 1.5a1.7 1.7 0 0 0-1.7 1.7v5.9a3.2 3.2 0 1 0 3.4 0V3.2A1.7 1.7 0 0 0 8 1.5z"],
  wind: ["Wind", ["wind"], "line", "M1 5h8a2 2 0 1 0-2-2M1 8h12a2 2 0 1 1-2 2M1 11h6a2 2 0 1 1-2 2"],
};
// The key's order: as a person thinks of them, not as the words are tried.
const HAZARD_ORDER = ["storm", "winter", "flood", "wind", "temp", "fire", "fog", "marine"];
// Warning, watch or advisory, by the last word of the name: how its
// outline is drawn, [weight, dashes, how deep the fill].
const HAZARD_LEVELS = {
  warning: ["Warning", 2.5, null, 0.42],
  watch: ["Watch", 2, "7 5", 0.3],
  advisory: ["Advisory", 1, null, 0.22],
};

function hazard(ev) {
  if (!ev || ev.kind !== "weather" || (ev.source !== "nws" && ev.source !== "songbird")) return "";
  const name = (ev.title || "").toLowerCase();
  for (const [kind, h] of Object.entries(HAZARDS)) {
    if (h[1].some((w) => name.includes(w))) return kind;
  }
  return "";
}

function hazardLevel(ev) {
  const name = (ev.title || "").toLowerCase();
  return /\b(warning|emergency)$/.test(name) ? "warning" : /\bwatch$/.test(name) ? "watch" : "advisory";
}

function hazardColor(kind) {
  return getComputedStyle(document.documentElement).getPropertyValue("--haz-" + kind).trim();
}

// A kind's symbol, in the color of the words it sits among.
function hazardIcon(kind) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("class", "hazicon");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(NS, "path");
  path.setAttribute("d", HAZARDS[kind][3]);
  if (HAZARDS[kind][2] === "line") {
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "1.8");
    path.setAttribute("stroke-linecap", "round");
  } else {
    path.setAttribute("fill", "currentColor");
  }
  svg.append(path);
  return svg;
}

// The key, at the foot of the map: the kinds shaded on it now and no
// others, so it is as short as the day, and gone on a quiet one; and how
// an outline says warning, watch or advisory.
function hazardKey() {
  const kinds = new Set();
  for (const p of areas.values()) if (p.sitrepHazard && map.hasLayer(p)) kinds.add(p.sitrepHazard);
  let box = document.getElementById("hazkey");
  if (!kinds.size) { if (box) box.hidden = true; return; }
  if (!box) {
    box = L.DomUtil.create("div", "surgekey hazkey", map.getContainer());
    box.id = "hazkey";
  }
  const sig = HAZARD_ORDER.filter((k) => kinds.has(k)).join(",");
  if (box.dataset.sig !== sig) {
    box.dataset.sig = sig;
    box.replaceChildren(el("b", "", "Weather alerts"));
    for (const kind of sig.split(",")) {
      const row = el("div", "sk");
      const sw = el("i");
      sw.style.background = hazardColor(kind);
      row.append(sw, hazardIcon(kind), HAZARDS[kind][0]);
      box.append(row);
    }
    const lines = el("div", "hk-lines");
    for (const [level, [name]] of Object.entries(HAZARD_LEVELS)) {
      const one = el("span", "hk-line");
      one.append(el("i", "hk-" + level), name);
      lines.append(one);
    }
    box.append(lines, el("div", "sk-say", "Outline and badge: how severe"));
  }
  box.hidden = false;
  hazardKeyPlace();
}

// Above the storm surge key, when both are up.
function hazardKeyPlace() {
  const box = document.getElementById("hazkey"), under = document.getElementById("surgekey");
  if (box) box.style.bottom = (under && !under.hidden ? under.offsetHeight + 34 : 26) + "px";
}

function isRadio(ev) {
  return picture && picture.awareness.radio.includes(ev.source);
}

// Kept in sight: within the Regional ring, severe or extreme, or moderate
// and a hazard (the server's events.pinned).
function pinned(ev) {
  return ev.pinned ? 1 : 0;
}

// The rings out from the station, nearest first. A ring's tab takes in
// the nearer rings too: Regional is everything within the Regional ring,
// as its map frames it. Each tab held only its own band, and the
// station's own Special Weather Statement, Local, was missing from the
// Regional map that showed its counties (Scott, 2026-12-08). Global, the
// last ring, so holds what All does; it frames the world.
const RINGS = ["local", "regional", "national", "global"];

function within(ev, t) {
  return RINGS.indexOf(ev.tier) <= RINGS.indexOf(t);
}

// --- a watch or warning near the station takes the distant ones' place ---
// Scott, 2026-12-21, his own area under a winter storm watch and the
// list on the All tab nothing but warnings a thousand miles off: "when
// the regional area or local area are under a watch or warning, that
// should supplant any distant watches or warnings included in the
// program". While the Local or Regional ring holds a weather watch or
// warning, the weather alerts beyond the Regional ring (the Weather
// Service's and the world's) are set aside: off the map, out of the list
// and the tabs' counts, and not announced by the monitor. A line over
// the list says how many and why, with a button to show them, so
// nothing is hidden without saying. What is set aside is weather alerts
// only: a far earthquake, a tsunami bulletin, a hurricane or typhoon
// with its track, an event followed by hand, and anything near a place
// the unit follows, stay. They come back by themselves when the area is
// clear.
const FAR_WX = ["nws", "wmo"];
// A display opened with ?far=on sets nothing aside: one kept for watching
// the whole country.
const aside = { of: null, under: [], n: 0, show: false,
                never: new URLSearchParams(location.search).get("far") === "on" };

function watchOrWarning(ev) {
  return (ev.kind === "weather" || ev.kind === "alert") && (ev.severity >= 3 || /\b(watch|warning)\b/i.test(ev.title || ""));
}

// Whether the station's own area has trouble that is not a watch or a
// warning: roads the state reports covered or a winter alert for them
// (overlays.js roadsSituation), or any weather alert of moderate
// severity or more inside the Regional ring, a Special Weather Statement
// of slick travel among them. While it has, the monitor does not take
// the map to far weather (monitorCounts). Scott, 2026-12-31, with slick
// roads at home and a storm in California: "Roads are declining WHERE I
// AM and I am looking at a spot almost 2000 miles away".
function homeTrouble() {
  if (!picture || aside.never) return false;
  if (typeof roadsSituation === "function" && roadsSituation()) return true;
  return picture.events.some((e) => FAR_WX.includes(e.source) && (e.kind === "weather" || e.kind === "alert") &&
                                    e.severity >= 2 && within(e, "regional"));
}

function farWeather(ev) {
  return FAR_WX.includes(ev.source) && !within(ev, "regional") && !(ev.near && ev.near.length) && !ev.followed;
}

// What the area is under, and how many are set aside for it: worked out
// once for each picture.
function areaUnder() {
  if (aside.of !== picture) {
    aside.of = picture;
    aside.under = picture && !aside.never ? picture.events.filter((e) => within(e, "regional") && watchOrWarning(e)) : [];
    aside.n = aside.under.length && picture ? picture.events.filter(farWeather).length : 0;
    if (!aside.under.length) aside.show = false;      // the area is clear: next time they are set aside afresh
  }
  return aside.under;
}

function setAside(ev) {
  return areaUnder().length > 0 && !aside.show && farWeather(ev);
}

// On the map and in the list, by the tab chosen. The Radio tab is the
// radio and the warnings that are immediately pertinent: those pinned
// (Scott, 2026-12-08).
function shown(ev, list) {
  if (ev.key === monitor.visiting) return true;     // the monitor's visit, whatever the tab
  // The world map of a feed in review (Quakes): the map holds that feed
  // and nothing else, every event of it wherever it is; the list at the
  // right keeps to its tab.
  if (rot.away && rot.away.why === "feed") {
    if (!list) return !!feedp.chip && feedSources(feedp.chip).includes(ev.source);
  } else if (rot.away) {
    if (setAside(ev)) return false;
    return worldCounts(ev);                         // the rotation's world map: only what it is up for
  }
  if (setAside(ev)) return false;                   // far weather, while the area is under a watch or warning
  if (tier === "radio") return isRadio(ev) || ev.pinned;
  if (ev.near && ev.near.length) return true;       // near a place the unit follows, whatever the tab
  return tier === "all" || within(ev, tier);
}

// The list keeps the radio whatever the tab: it is what is happening now
// round the station, and choosing Regional or National to look farther
// out must not take it away (Scott, 2026-12-08). The map still frames the
// tab's own ring.
function listed(ev) {
  return isRadio(ev) || shown(ev, true);
}

// --- the top bar ---

function clocks() {
  const now = picture ? new Date(picture.time * 1000) : new Date();
  document.getElementById("utc").textContent =
    now.toISOString().slice(11, 16) + "Z";
  document.getElementById("localtime").textContent =
    now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) + " local";
}

function morph() {
  // The page follows what this unit can hear: a Radio tab only when there
  // is a radio source, WEB ONLY when none is working, a note when P25
  // hears only encrypted traffic.
  const a = picture.awareness;
  document.getElementById("webonly").hidden = a.mode !== "web-only";
  const radioTab = document.querySelector('#tiers button[data-tier="radio"]');
  radioTab.hidden = a.radio.length === 0;
  if (radioTab.hidden && tier === "radio") tier = "all";
  // Each radio source's receiver line shows on the Radio tab; trouble shows
  // on every tab, so a deaf receiver is never mistaken for a quiet night.
  const lines = [];
  for (const s of picture.sources) {
    if (!a.radio.includes(s.name)) continue;
    const bad = !["live", "encrypted", "waiting"].includes(s.state);
    if (s.receiver) lines.push({ text: s.label + " receiver: " + receiverLine(s.receiver), bad: bad, always: bad });
    if (s.note || s.state !== "live") {
      lines.push({ text: s.label + ": " + (s.note || (s.error || s.state)), bad: bad, always: bad });
    }
  }
  const rn = document.getElementById("radio-note");
  const showing = lines.filter((l) => l.always || tier === "radio");
  rn.hidden = !showing.length;
  rn.replaceChildren(...showing.map((l) => el("div", l.bad ? "bad" : "", l.text)));
  hintTick();
  updateChip();
}

// OP25's own view of its receiver, in one line an operator can act on.
function receiverLine(r) {
  const parts = [];
  if (r.control === "decoding") parts.push("decoding" + (r.rate !== null ? " " + Math.round(r.rate) + " msg/s" : ""));
  else if (r.control === "lost") parts.push("NOT decoding the control channel for " +
    (r.silent_s >= 120 ? Math.round(r.silent_s / 60) + " min" : r.silent_s + " s"));
  else parts.push("running (OP25 does not report its control channel count)");
  if (r.site) parts.push("Site " + r.site);
  if (r.nac) parts.push("NAC " + r.nac);
  if (r.cc_mhz) parts.push("control " + r.cc_mhz.toFixed(4) + " MHz");
  if (r.tuning_hz !== null && r.tuning_hz !== undefined) {
    parts.push("tuning " + (r.tuning_hz / 1000).toFixed(1) + " kHz" + (r.tuning_warn ? " (far off)" : ""));
  }
  parts.push(r.last_call ? "last call " + ago(r.last_call) : "no call heard yet");
  return parts.join(" · ");
}

// The operator's feeds of one kind, two or more of them, share a chip:
// "News 9", or "News 8 of 9" when one is not live (amber; red only when
// none is), with each feed's state in its title. Nine stations' chips took a second row of the bar.
function feedGroups(sources) {
  const by = {};
  for (const s of sources) if (s.group) (by[s.group] = by[s.group] || []).push(s);
  const out = [], done = new Set();
  for (const s of sources) {
    const g = s.group && by[s.group].length > 1 ? by[s.group] : null;
    if (!g) { out.push(s); continue; }
    if (done.has(s.group)) continue;
    done.add(s.group);
    const live = g.filter((x) => x.state === "live").length;
    const name = s.group.charAt(0).toUpperCase() + s.group.slice(1);
    out.push({
      name: "group:" + s.group, group_of: g,
      label: name + " " + (live === g.length ? g.length : live + " of " + g.length),
      state: live === g.length ? "live" : live ? "stale" : "down",
      events: g.reduce((n, x) => n + x.events, 0),
    });
  }
  return out;
}

// A chip is a button: pressed, the feed panel shows its feed (drawNews).
// The one the panel follows is lit in its kind's color.
function feedButton(s, on) {
  const chip = el("span", "src " + s.state + (on && on.name === s.name ? " on" : ""), s.label);
  chip.dataset.feed = s.name;
  chip.setAttribute("role", "button");
  chip.tabIndex = 0;
  chip.setAttribute("aria-pressed", on && on.name === s.name ? "true" : "false");
  chip.style.setProperty("--feed", feedColor(s));
  return chip;
}

function bar() {
  const box = document.getElementById("sources");
  const on = feedChip();
  box.replaceChildren();
  for (const s of feedGroups(picture.sources)) {
    if (s.group_of) {
      const chip = feedButton(s, on);
      chip.title = s.group_of.map((x) => x.label + ": " + x.state + (x.error ? ": " + x.error : "") +
                                   " (" + x.events + " events)").join("\n");
      box.append(chip);
      continue;
    }
    const chip = feedButton(s, on);
    chip.title = s.state + (s.error ? ": " + s.error : "") + (s.note ? ". " + s.note : "") +
      " (" + s.events + " events)" + (s.receiver ? "\n" + receiverLine(s.receiver) : "");
    if (picture.awareness.radio.includes(s.name)) {
      // a radio source's chip opens the Radio tab, where its receiver is shown
      chip.classList.add("radio");
      chip.addEventListener("click", () => {
        tier = "radio";
        drawMarkers(); drawList(); morph(); saveView();
      });
    }
    box.append(chip);
  }
  const kp = picture.events.find((e) => e.source === "swpc_kp");
  const k = document.getElementById("kp");
  if (kp) {
    k.hidden = false;
    k.textContent = kp.title.split(":")[0];
    k.title = kp.title;
    k.style.color = kp.severity ? sevColor(kp.severity) : "";
  } else {
    k.hidden = true;
  }
}

// --- the map ---

// Each tab frames its own scale: Local, Regional and National fit their
// ring around the station, Global shows the whole world, and All goes back
// to the opening view. Radio leaves the map where it is (or opens on the
// opening view, when a page starts on it). With no station
// position there is nothing to center on, so the map stays on the world.
function zoomTo(t, animate) {
  const st = picture && picture.station;
  const km = { local: settings.local_km, regional: settings.regional_km,
               national: settings.national_km }[t];
  const opts = animate ? { duration: 0.8 } : { animate: false };
  if (!st) {
    if (t !== "radio") map.setView([20, 0], 2, { animate: false });
    return;
  }
  if (km) {
    const bounds = L.latLng(st.lat, st.lon).toBounds(km * 2000);
    if (animate) map.flyToBounds(bounds, Object.assign({ padding: [24, 24] }, opts));
    else map.fitBounds(bounds, { padding: [24, 24], animate: false });
  } else if (t === "global") {
    animate ? map.flyTo([20, st.lon], 2, opts) : map.setView([20, st.lon], 2, opts);
  } else if (t === "all" || (t === "radio" && !animate)) {
    animate ? map.flyTo([st.lat, st.lon], 4, opts) : map.setView([st.lat, st.lon], 4, opts);
  }
}

// The display keeps its tab and where its map was left - the center and
// the zoom - across a reload and a reboot: the person in front of it set
// them, and a restart of SITREP should not undo that. Saved as the map
// comes to rest and as a tab is chosen. ?tier= in the address still
// opens that tab, framed as a tab frames it.
const VIEW_KEY = "sitrep-view";
const TIERS = ["all", "local", "regional", "national", "global", "radio"];
let viewRestored = false;

function loadView() {
  try {
    const v = JSON.parse(localStorage.getItem(VIEW_KEY) || "null");
    if (v && TIERS.includes(v.tier) && [v.lat, v.lon, v.zoom].every(Number.isFinite)) return v;
  } catch (e) { /* a damaged entry is the same as none */ }
  return null;
}

function saveView() {
  if (monitor.touring) return;      // the monitor's visit is not where the person left it
  if (rot.away) return;             // nor is the rotation's world map (overlays.js)
  const c = map.getCenter().wrap();
  localStorage.setItem(VIEW_KEY, JSON.stringify({ tier, lat: +c.lat.toFixed(4), lon: +c.lng.toFixed(4),
                                                  zoom: map.getZoom() }));
}

// The places followed besides the station (sitrep/places.py): an event
// near one says so, by the place's name, wherever SITREP shows it.
function nearSay(ev) {
  return (ev.near || []).map((n) => n.place + (n.distance_km === null ? "" : ", " + distance(n.distance_km) + " " + n.compass));
}
function nearBadges(ev, to) {
  for (const text of nearSay(ev)) to.append(el("span", "badge near", text));
}

let placeMarks = [];
let placesDrawn = "";
function drawPlaces() {
  const want = JSON.stringify([picture.places || [], basemap]);
  if (want === placesDrawn) return;
  placesDrawn = want;
  for (const m of placeMarks) m.remove();
  placeMarks = [];
  for (const p of picture.places || []) {
    placeMarks.push(L.circle([p.lat, p.lon], {
      radius: p.radius_km * 1000, color: "#e0b341", weight: 1, opacity: 0.8, dashArray: "2 6",
      fill: false, interactive: false,
    }).addTo(map));
    placeMarks.push(L.circleMarker([p.lat, p.lon], {
      radius: 5, color: "#e0b341", weight: 2, fillColor: "#000", fillOpacity: 1,
    }).addTo(map).bindTooltip(p.name + " · followed, " + distance(p.radius_km) + " round"));
  }
}

// Field operations: while TowerWitch gives the unit a position of its own
// (sitrep/position.py) the picture's station is there, with picture.field
// naming the place and how far it is from the station's own. Local,
// Regional and National are already worked out from it by SITREP; here the
// dot and the rings move with it, and the bar says so where the station's
// name stands.
function fieldText() {
  const f = picture && picture.field;
  if (!f || !f.away) return "";
  return "Field: " + (f.name || "TowerWitch's position") +
    (f.home_km === null || f.home_km === undefined ? "" :
     ", " + distance(f.home_km) + " from " + (settings.station_name || "the station's own position"));
}

function hereName() {
  const el = document.getElementById("station"), f = picture && picture.field;
  const text = f && f.away ? "Field: " + (f.name || "TowerWitch") : settings.station_name;
  if (el.textContent !== text) el.textContent = text;
  const title = f && f.away ? fieldText() + ". Local is measured from here, by TowerWitch's word." : "";
  if (el.title !== title) el.title = title;
  el.classList.toggle("field", !!(f && f.away));
}

function drawStation() {
  for (const r of rings) r.remove();
  rings = [];
  if (stationMarker) stationMarker.remove();
  stationMarker = null;
  const st = picture.station;
  stationAt = st ? { lat: st.lat, lon: st.lon } : null;
  if (!st) return;
  stationMarker = L.circleMarker([st.lat, st.lon], {
    radius: 5, color: "#fff", weight: 2, fillColor: "#000", fillOpacity: 1,
  }).addTo(map).bindTooltip(fieldText() || settings.station_name || "Station");
  for (const [km, label] of [[settings.local_km, "Local"], [settings.regional_km, "Regional"],
                            [settings.national_km, "National"]]) {
    rings.push(L.circle([st.lat, st.lon], {
      radius: km * 1000, color: basemap === "dark" ? "#9fb3c8" : "#64748b", weight: 1,
      opacity: basemap === "dark" ? 0.6 : 1, dashArray: "4 6",
      fill: false, interactive: false,
    }).addTo(map).bindTooltip(label + " " + distance(km), { sticky: true }));
  }
}

// --- the map's ground and the radar ---

// Dark is the station clock's map, drawn here from files shipped with
// SITREP (darkmap.js); Street is the configured tile server's. The radar
// is off until a display turns it on, and each display remembers both.
// ?map=dark|street and ?radar=on|off set them from the address. Snow and
// ice (?snow=on|off) are the same: off until turned on, and remembered.
// Both are drawn on the Dark map only, which shows them best (Scott,
// 2026-12-11); on Street their rows are dimmed and the choice is kept for
// the way back. Street draws the road conditions instead.
let basemap = "dark";
let groundLayer = null;
// on: the panel's switch; shown: what the map shows, the rotation's map
// while it runs (overlays.js).
const radar = { on: false, shown: false, info: null, layer: null, key: "", timer: null };
const RADAR_REFRESH_MS = 5 * 60 * 1000;
const NOAA_SHARE = 0.75;        // of the view, for NOAA's picture to be the one shown
const snow = { on: false, shown: false, info: null, layers: [], date: "", timer: null };
const SNOW_REFRESH_MS = 60 * 60 * 1000;   // the ice center draws one a day
const roads = { info: null, group: null, timer: null, asked: null, credit: null };
const ROADS_REFRESH_MS = 5 * 60 * 1000;   // the unit asks the DOTs every 10 minutes
const ROADS_FULL_ZOOM = 7;                // zoomed out past this, only the roads not Seasonal (roads.py)


// The map's switches folded into one button at the top right of the map.
// On a 7-inch Pi screen (1024 by 600) the open panel took the top right
// of the map and sat across the rotation's caption (SaintPaul,
// 2026-12-12), and it folded only where it would cover more than an
// eighth of the map. On a large screen it stood open, faded, and still
// covered what was under it (Scott, 2026-12-15), so it is folded on every
// screen. The button says what is on; a tap opens them all, and a tap on
// the map, the button again, or 30 seconds untouched folds them again.
function mapctlFold(map) {
  const box = document.querySelector(".mapctl");
  const btn = box.querySelector(".mc-fold");
  let idle = 0;
  const summary = () => {
    const on = [];
    const m = box.querySelector('input[name="mapctl-map"]:checked');
    if (m) on.push(m.value === "street" ? "Street" : "Dark");
    for (const r of box.querySelectorAll('input[value="on"]:checked')) {
      const row = r.closest(".row");
      if (row && !row.classList.contains("dim")) on.push(row.querySelector("span").textContent);
    }
    box.querySelector(".mc-on").textContent = on.join(" \u00b7 ");
  };
  const wake = () => {
    clearTimeout(idle);
    if (box.classList.contains("open")) idle = setTimeout(() => open(false), 30000);
  };
  const open = (yes) => {
    box.classList.toggle("open", yes);
    btn.setAttribute("aria-expanded", String(yes));
    summary();
    wake();
    if (typeof captionDraw === "function") captionDraw();
  };
  btn.addEventListener("click", () => open(!box.classList.contains("open")));
  box.addEventListener("change", () => { summary(); wake(); });
  box.addEventListener("pointerdown", wake);
  map.on("click", () => { if (box.classList.contains("open")) open(false); });
  box.classList.add("folded");
  summary();
  requestAnimationFrame(summary);     // the switches are set after this runs
  return { open, summary };
}

function setupMap() {
  const params = new URLSearchParams(location.search);
  const pick = (param, stored, values, dflt) => {
    const p = params.get(param), s = localStorage.getItem(stored);
    return values.includes(p) ? p : values.includes(s) ? s : dflt;
  };
  basemap = pick("map", "sitrep-map", ["dark", "street"], "dark");
  radar.on = pick("radar", "sitrep-radar", ["on", "off"], "off") === "on";
  snow.on = pick("snow", "sitrep-snow", ["on", "off"], "off") === "on";
  over.clouds.on = pick("clouds", "sitrep-clouds", ["on", "off"], "off") === "on";
  over.temperature.on = pick("temps", "sitrep-temps", ["on", "off"], "off") === "on";
  over.wind.on = pick("wind", "sitrep-wind", ["on", "off"], "off") === "on";
  rot.on = pick("rotate", "sitrep-rotate", ["on", "off"], "off") === "on";
  rot.slides = rotSlides();
  map.createPane("temperature").style.zIndex = 330;   // over the ground, under the snow
  map.getPane("temperature").style.pointerEvents = "none";
  map.createPane("snow").style.zIndex = 340;    // over the ground, under the radar
  map.getPane("snow").style.pointerEvents = "none";
  map.createPane("clouds").style.zIndex = 345;  // over the snow, under the radar
  map.getPane("clouds").style.pointerEvents = "none";
  map.createPane("wind").style.zIndex = 347;    // over the clouds, under the radar
  map.getPane("wind").style.pointerEvents = "none";
  map.createPane("surgemap").style.zIndex = 335;  // a storm's flooding map: on the ground, under the weather
  map.getPane("surgemap").style.pointerEvents = "none";
  map.createPane("radar").style.zIndex = 350;   // over the ground, under the events
  map.getPane("radar").style.pointerEvents = "none";
  map.createPane("areas").style.zIndex = 360;   // over the radar, under the events' dots
  map.createPane("roads").style.zIndex = 370;   // over the alerts' counties, so a road there can be touched

  const Ctl = L.Control.extend({
    options: { position: "topright" },
    onAdd() {
      const box = L.DomUtil.create("div", "leaflet-bar mapctl");
      box.innerHTML =
        '<button type="button" class="mc-fold" aria-expanded="false" title="The map\'s switches">' +
        '<b>Map</b><span class="mc-on"></span></button><div class="mc-body">' +
        '<div class="row"><span>Map</span>' +
        '<label><input type="radio" name="mapctl-map" value="dark"> Dark</label>' +
        '<label><input type="radio" name="mapctl-map" value="street"> Street</label></div>' +
        '<div class="row" id="row-radar"><span>Radar</span>' +
        '<label><input type="radio" name="mapctl-radar" value="off"> Off</label>' +
        '<label><input type="radio" name="mapctl-radar" value="on"> On</label></div>' +
        '<div id="radar-say"></div>' +
        '<div id="radar-key" hidden></div>' +
        '<div class="row" id="row-snow"><span>Snow</span>' +
        '<label><input type="radio" name="mapctl-snow" value="off"> Off</label>' +
        '<label><input type="radio" name="mapctl-snow" value="on"> On</label></div>' +
        '<div id="snow-say"></div>' +
        (settings.overlays
          ? '<div class="row" id="row-clouds" title="Clouds over the lower 48, from GOES infrared"><span>Clouds</span>' +
            '<label><input type="radio" name="mapctl-clouds" value="off"> Off</label>' +
            '<label><input type="radio" name="mapctl-clouds" value="on"> On</label></div>' +
            '<div class="row" id="row-temps" title="The forecast air temperature: the NWS\'s over the US, Environment Canada\'s beyond it"><span>Temps</span>' +
            '<label><input type="radio" name="mapctl-temps" value="off"> Off</label>' +
            '<label><input type="radio" name="mapctl-temps" value="on"> On</label></div>' +
            '<div class="row" id="row-wind" title="Environment Canada\'s forecast wind, 10 m above the ground, as arrows"><span>Wind</span>' +
            '<label><input type="radio" name="mapctl-wind" value="off"> Off</label>' +
            '<label><input type="radio" name="mapctl-wind" value="on"> On</label></div>' +
            '<div id="over-say"></div>'
          : "") +
        '<div class="row" id="row-rotate" title="Show the maps chosen in Settings in turn"><span>Rotate</span>' +
        '<label><input type="radio" name="mapctl-rotate" value="off"> Off</label>' +
        '<label><input type="radio" name="mapctl-rotate" value="on"> On</label></div>' +
        '<div id="rot-say"></div>' +
        (settings.roads ? '<div id="roads-key" hidden></div><div id="roads-say"></div>' : "") +
        (settings.op25_stream
          ? '<div class="row"><span>Audio</span>' +
            '<label><input type="radio" name="mapctl-audio" value="off"> Off</label>' +
            '<label><input type="radio" name="mapctl-audio" value="on"> On</label></div>' +
            '<div id="audio-say"></div>'
          : "") +
        (settings.listen
          ? '<div class="row" title="' + stationName() + ' through SongBird, turned down under P25 calls">' +
            '<span id="station-freq">' + fmtMhz(settings.listen.freq_mhz, settings.listen.mode) + '</span>' +
            '<label><input type="radio" name="mapctl-station" value="off"> Off</label>' +
            '<label><input type="radio" name="mapctl-station" value="on"> On</label></div>' +
            '<div id="station-say"></div>'
          : "") +
        '<div class="row" title="Remote monitor: a new alert off the map is shown for 20 seconds, with a tone; a weather alert with its maps in turn; a tsunami, a tornado warning nearby or a strong earthquake with a siren of its own">' +
        '<span>Monitor</span>' +
        '<label><input type="radio" name="mapctl-monitor" value="off"> Off</label>' +
        '<label><input type="radio" name="mapctl-monitor" value="on"> On</label></div>' +
        '<div class="row reach" title="How far out the Monitor reaches for an alert to show. Your own incidents, ' +
        'S2\'s, and the places you follow are shown at any setting.">' +
        '<span>Reach</span>' +
        '<input type="range" id="monitor-reach" min="0" max="3" step="1" list="reach-stops" ' +
        'aria-label="How far out the Monitor reaches">' +
        '<datalist id="reach-stops"><option value="0"></option><option value="1"></option>' +
        '<option value="2"></option><option value="3"></option></datalist>' +
        '<b id="reach-name"></b></div>' +
        '<div id="reach-say"></div>' +
        '<div id="monitor-say"></div><div id="storm-say"></div></div>';
      L.DomEvent.disableClickPropagation(box);
      L.DomEvent.disableScrollPropagation(box);
      return box;
    },
  });
  new Ctl().addTo(map);
  mapctlFold(map);
  for (const r of document.querySelectorAll('input[name="mapctl-map"]')) {
    r.checked = r.value === basemap;
    r.addEventListener("change", () => {
      basemap = r.value;
      localStorage.setItem("sitrep-map", basemap);
      setGround();
    });
  }
  for (const r of document.querySelectorAll('input[name="mapctl-radar"]')) {
    r.checked = (r.value === "on") === radar.on;
    r.addEventListener("change", () => {
      radar.on = r.value === "on";
      localStorage.setItem("sitrep-radar", r.value);
      applyLayers();
    });
  }
  for (const r of document.querySelectorAll('input[name="mapctl-snow"]')) {
    r.checked = (r.value === "on") === snow.on;
    r.addEventListener("change", () => {
      snow.on = r.value === "on";
      localStorage.setItem("sitrep-snow", r.value);
      applyLayers();
    });
  }
  for (const [name, o] of [["clouds", over.clouds], ["temps", over.temperature], ["wind", over.wind]]) {
    for (const r of document.querySelectorAll('input[name="mapctl-' + name + '"]')) {
      r.checked = (r.value === "on") === o.on;
      r.addEventListener("change", () => {
        o.on = r.value === "on";
        localStorage.setItem("sitrep-" + name, r.value);
        applyLayers();
      });
    }
  }
  for (const r of document.querySelectorAll('input[name="mapctl-rotate"]')) {
    r.checked = (r.value === "on") === rot.on;
    r.addEventListener("change", () => {
      localStorage.setItem("sitrep-rotate", r.value);
      rotSet(r.value === "on");
    });
  }
  map.on("popupclose", () => setTimeout(quakeSync, 60));     // after a redraw's own close and open
  const cap = L.DomUtil.create("div", "rot-cap", map.getContainer());
  cap.id = "rot-cap";
  cap.hidden = true;
  cap.append(el("div", "rc-head"), el("div", "rc-body"));
  L.DomEvent.disableClickPropagation(cap);
  L.DomEvent.disableScrollPropagation(cap);
  const bar = L.DomUtil.create("div", "mon-bar", map.getContainer());
  bar.id = "mon-bar";
  bar.hidden = true;
  L.DomEvent.disableClickPropagation(bar);
  L.DomEvent.disableScrollPropagation(bar);
  monitor.on = pick("monitor", "sitrep-monitor", ["on", "off"], "off") === "on";
  monitor.reach = pick("reach", "sitrep-reach", RINGS, "global");
  const reach = document.getElementById("monitor-reach");
  reach.value = String(RINGS.indexOf(monitor.reach));
  // "input" as it is dragged, so the name follows the thumb from stop to stop.
  reach.addEventListener("input", () => {
    monitor.reach = RINGS[+reach.value] || "global";
    localStorage.setItem("sitrep-reach", monitor.reach);
    reachSay();
  });
  reachSay();
  stormsLoad();
  for (const r of document.querySelectorAll('input[name="mapctl-monitor"]')) {
    r.checked = (r.value === "on") === monitor.on;
    r.addEventListener("change", () => {
      monitor.on = r.value === "on";
      localStorage.setItem("sitrep-monitor", r.value);
      reachSay();
      if (!monitor.on) monitorEnd(true);
    });
  }
  setGround();                  // and with it the radar, the snow and the roads
  map.on("moveend", () => { radarPlace(); roadsAsk(false); floodKey(); });
  if (settings.op25_stream || settings.p25_feed) setupAudio(pick("audio", "sitrep-audio", ["on", "off"], "off") === "on");
  // The play log's page, for looking back: not on the kiosk, which has no way back from it.
  document.getElementById("open-playlog").hidden = !settings.p25_feed || KIOSK;
  if (settings.listen) setupStation(pick("station", "sitrep-station", ["on", "off"], "off") === "on");
}

// P25 audio: OP25's Icecast stream, played by this display. Off until a
// display turns it on, and each display remembers. The stream gives each
// call whole, a few seconds after it ends, so it runs behind the P25
// activity; OP25's own page is the real-time ear. A stream that errors or
// stops moving for 15 seconds is connected again, a fresh connection each
// time so no stale buffer plays. ?audio=on|off sets it from the address.
const audio = { el: new Audio(), on: false, retry: null, lastPos: -1, stuckSince: 0, startedAt: 0, burstS: null };
audio.el.preload = "none";

// The opening line, said when the audio is switched on, and when a display
// opens with it on: what is actually happening, made by Piper on the unit
// (/api/say?what=p25): "P25 audio on. Listening on 4 channels. The last
// call was Cass County Law Dispatch 1, 2 minutes ago." It gives the speakers
// something to wake on - a TV's HDMI input, an amplifier gone to sleep - so
// the first calls are not missed, as the recorded primer it replaces did
// (Scott, 2026-12-10: "I would rather have Piper do all the voicing, and we
// can adapt the information to what's actually happening, rather than a
// generic 'it's working on something!' file"). Once each time the audio is
// switched on, never on a reconnect. The feed starts at once and its calls
// wait for the line, as they wait for an alert; the stream connects once it
// has been said. A line that cannot be had, by OPENER.waitMs, or a unit
// with no voice, holds nothing back.
const OPENER = { gen: 0, until: 0, src: null, waitMs: 8000 };

function openThenStart() {
  const gen = ++OPENER.gen;
  const feedNow = feedMode();
  OPENER.until = settings.voice ? Date.now() + OPENER.waitMs : 0;
  if (feedNow) audioStart();
  let over = false;
  const done = () => {
    if (over || gen !== OPENER.gen) return;
    over = true;
    OPENER.until = 0;
    OPENER.src = null;
    if (feedNow) feedPump();
    else if (audio.on) audioStart();
  };
  if (!settings.voice) { done(); return; }
  audioSay("Audio: starting");
  const stop = setTimeout(done, OPENER.waitMs);
  (async () => {
    try {
      const ctx = monitorCtx();
      if (!ctx) throw new Error("no Web Audio here");
      const r = await fetch("api/say?what=p25" + (feedNow ? "" : "&via=stream"), { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const buf = await ctx.decodeAudioData(await r.arrayBuffer());
      if (over || gen !== OPENER.gen || !audio.on) return;
      if (ctx.state !== "running") throw new Error("this browser plays only after a press");
      clearTimeout(stop);
      OPENER.src = voiceOut(ctx, buf, ctx.currentTime + 0.05, mix.p25);
      OPENER.until = Date.now() + (buf.duration + 0.05) * 1000;
      OPENER.src.onended = done;
      setTimeout(done, (buf.duration + 2) * 1000);
    } catch (e) {
      clearTimeout(stop);
      done();
    }
  })();
}

function setupAudio(on) {
  for (const r of document.querySelectorAll('input[name="mapctl-audio"]')) {
    r.checked = (r.value === "on") === on;
    r.addEventListener("change", () => {
      localStorage.setItem("sitrep-audio", r.value);
      audioSet(r.value === "on");
    });
  }
  audio.el.addEventListener("error", () => {
    if (!audio.on) return;
    audioSay("Audio: lost the stream, connecting again");
    clearTimeout(audio.retry);
    audio.retry = setTimeout(audioStart, 3000);
  });
  audio.el.addEventListener("ended", () => {
    if (audio.on) { clearTimeout(audio.retry); audio.retry = setTimeout(audioStart, 1000); }
  });
  setInterval(() => {
    if (!audio.on || feedMode()) { audio.stuckSince = 0; audio.lastPos = -1; return; }
    if (audio.el.currentTime !== audio.lastPos) { audio.lastPos = audio.el.currentTime; audio.stuckSince = 0; return; }
    if (!audio.stuckSince) { audio.stuckSince = Date.now(); return; }
    if (Date.now() - audio.stuckSince > 15000) {
      audio.stuckSince = 0; audio.lastPos = -1;
      audioSay("Audio: the stream stalled, connecting again");
      audioStart();
    }
  }, 5000);
  document.querySelector("#p25saved .ps-head").addEventListener("click", () =>
    document.getElementById("p25saved").classList.toggle("open"));
  document.getElementById("nowplaying").addEventListener("click", (e) => {
    const key = e.currentTarget.dataset.key;
    if (key) select(key, true);
  });
  audioSet(on);
}

function audioSet(on) {
  audio.on = on;
  clearTimeout(audio.retry);
  OPENER.gen += 1;
  OPENER.until = 0;
  if (OPENER.src) { try { OPENER.src.stop(); } catch (e) { /* ended */ } OPENER.src = null; }
  if (on) openThenStart();
  else {
    feedStop();
    audio.el.pause();
    audio.el.removeAttribute("src");
    audio.el.load();
    audioSay("");
  }
  nowSet(on);
}

function audioStart() {
  if (feedMode()) return feedStart();
  nowReset();     // a fresh connection starts at a new point behind the live edge
  const sep = settings.op25_stream.includes("?") ? "&" : "?";
  audio.el.src = settings.op25_stream + sep + "t=" + Date.now();
  audio.startedAt = Date.now();
  audio.burstS = null;
  measureBurst(audio.startedAt);
  audio.el.play()
    .then(() => audioSay("Audio: P25, each call just after it ends"))
    .catch(() => {
      // Blocked until somebody presses something on this page: back to
      // Off, so pressing On is that press.
      audioSet(false);
      for (const r of document.querySelectorAll('input[name="mapctl-audio"]')) r.checked = r.value === "off";
      audioSay("Audio: this browser plays only after a press; press On");
    });
}

// --- the station: a radio station to listen to, under the scanner ---
// SITREP records SongBird's audio for one station into a rolling buffer on
// the unit (sitrep/listen.py) and this display plays it from
// api/listen.wav. It is turned down here, on this display, while the P25
// audio is playing a call, its opening line, or the monitor's tone: down to
// DUCK in DUCK_DOWN_S, held DUCK_HOLD_MS past the call so the gaps in a
// conversation do not bring it up, then back in DUCK_UP_S. Keyed on the
// call this display is playing (np.shown), not on OP25's activity, which
// runs ahead of the stream; and from DUCK_LEAD_MS before a call's title
// is due to show, so the agency's spoken name that opens a call is under
// it too. Icecast's title changes 0.1-0.7 s before the call's sound, the
// name first, but this display shows it up to 1.5 s after: it asks for
// the title once a second, and its lag counts the half second Icecast
// takes to answer. Each title comes some 16 s before it is heard, so the
// lead costs nothing (2026-12-09). Off until pressed; ?station=on|off.
//
// The SongBird window above the meters (2026-12-10) plays it or not, sets its
// volume on this display (vol, the Mixer's Station too, kept by each display: the ducking works on
// top of it, so the P25 audio, the tone and the voice keep their levels),
// and, on a display that may change settings, tunes it: a frequency and a
// mode, a step either way, or one of SongBird's memory channels. A tune is
// the unit's: every display hears it, and it is written to [listen].
const station = { el: new Audio(), on: false, level: 1, hold: 0, tick: null, poll: null, retry: null,
                  lastPos: -1, stuckSince: 0, status: null, vol: 1, about: null, aboutAt: 0,
                  tuneTimer: null, editing: false };
// A step of the window's arrows, in MHz: the FM broadcast channels, the
// land-mobile and marine channels, the AM broadcast band and the sidebands.
// The most saved stations given a button of their own in the SongBird window.
const QUICK_MAX = 6;
const STEP_MHZ = { wfm: 0.2, nfm: 0.0125, disc: 0.0125, am: 0.01, usb: 0.001, lsb: 0.001 };
station.el.preload = "none";
const DUCK = 0.12;              // about 18 dB down
const DUCK_DOWN_S = 0.3;
const DUCK_UP_S = 1.5;
const DUCK_HOLD_MS = 2500;
const DUCK_LEAD_MS = 2000;
let duckUntil = 0;              // set by the monitor's tone

// 102.7 on WFM; 162.550 or 462.5625 on the others: as many places as it has.
function fmtMhz(f, mode) {
  const least = mode === "wfm" ? 1 : 3;
  let t = Number(f).toFixed(4);
  while (t.endsWith("0") && t.split(".")[1].length > least) t = t.slice(0, -1);
  return t;
}

function stationTuned() {
  const st = station.status;
  return st && st.freq_mhz ? { freq_mhz: st.freq_mhz, mode: st.mode } : settings.listen;
}

function stationName() {
  const t = stationTuned();
  return fmtMhz(t.freq_mhz, t.mode) + " MHz " + String(t.mode || "").toUpperCase();
}

function stationBusy() {
  const now = Date.now();
  const due = audio.on && np.pending.some((p) => p.at - now <= DUCK_LEAD_MS && parseStreamTitle(p.raw));
  const queued = audio.on && feed.on && feed.queue.length > 0;     // the feed's next call, about to play
  return (audio.on && !!np.shown) || due || queued || now < OPENER.until || now < duckUntil;
}

// Ten times a second: the turn-down under P25, smooth. The window and its
// needle are drawn every other tick, five times a second: at ten, with
// the needle gliding between readings, the OP25 Pi's kiosk browser ran
// at 70% of a core while the station played (2026-12-12).
function stationTick() {
  const now = Date.now();
  if (stationBusy()) station.hold = now + DUCK_HOLD_MS;
  const target = now < station.hold ? DUCK : 1;
  if (station.level > target) station.level = Math.max(target, station.level * Math.pow(DUCK, 0.1 / DUCK_DOWN_S));
  else if (station.level < target) station.level = Math.min(target, station.level / Math.pow(DUCK, 0.1 / DUCK_UP_S));
  stationVolume();
  station.ticks = (station.ticks || 0) + 1;
  if (station.ticks % 2 === 0) stationDraw();
}

// Said ten times a second while the station plays (stationTick), so
// written only when it changes: each write was a layout and a repaint of
// the panel over the map, 17 of the 22 points the station cost the page
// on the dev box, and most of the 70% of a core the OP25 Pi's kiosk ran
// at (2026-12-12).
function stationSay(text) {
  const s = document.getElementById("station-say");
  if (s) setText(s, text);
}

function stationDraw() {
  songbirdDraw();
  if (!station.on) return;
  const st = station.status;
  if (st && !st.ok) stationSay("Receiver: " + st.reason);
  else stationSay(stationName() + (station.level < 0.99 ? ", turned down for P25" : ", turned down under P25 calls"));
}

// --- the station's VU needle ---
// The page listens to what it plays: the station's audio element is routed
// through Web Audio, an analyser beside the speaker, once the element has
// been allowed to play (a context that may not run would silence it, so
// none is made until one can). Chromium applies the element's volume
// before the analyser, so the reading is divided by it: the needle shows
// the station's own level, not this display's volume or its turn-down
// under P25 (Scott, 2026-12-10).
const VU = { ctx: null, an: null, buf: null, p: 0, at: 0, broken: false };

async function vuTap() {
  if (VU.an || VU.broken || !window.AudioContext) return;
  let ctx = null;
  try {
    ctx = new AudioContext();
    if (ctx.state !== "running") {
      await Promise.race([ctx.resume().catch(() => {}), new Promise((r) => setTimeout(r, 500))]);
    }
    if (ctx.state !== "running") { ctx.close(); return; }      // asked again at the next start
    const src = ctx.createMediaElementSource(station.el);
    const an = ctx.createAnalyser();
    an.fftSize = 2048;
    src.connect(an);
    an.connect(ctx.destination);
    VU.ctx = ctx; VU.an = an; VU.buf = new Float32Array(an.fftSize);
  } catch (e) {
    VU.broken = true;               // the station still plays, straight out
    if (ctx) ctx.close().catch(() => {});
  }
}

function vuDraw() {
  const box = songbirdEl("rw-meters");
  if (!box) return;
  let v = null, text;
  const now = Date.now();
  if (!station.on) { text = "off"; VU.p = 0; }
  else if (!VU.an) text = VU.broken ? "no level in this browser" : "no level yet";
  else if (station.el.volume < 0.01) text = "volume at 0";
  else {
    if (VU.ctx.state === "suspended") VU.ctx.resume().catch(() => {});
    VU.an.getFloatTimeDomainData(VU.buf);
    let sum = 0;
    for (const s of VU.buf) sum += s * s;
    const g = station.el.volume;
    const p = sum / VU.buf.length / (g * g);
    const dt = Math.min(1, Math.max(0.02, (now - VU.at) / 1000));
    VU.p += (p - VU.p) * (1 - Math.exp(-dt / VU_TAU_S));
    v = 10 * Math.log10(VU.p + 1e-12) - VU_REF_DBFS;
    // Rounded before the sign is chosen: a level a hair under 0 VU reads
    // "0 VU", not "−0", and a steady one does not flicker between them.
    const r = Math.round(v);
    text = v < SPEC_VU.min ? "below " + "\u2212" + Math.abs(SPEC_VU.min) + " VU"
      : (r > 0 ? "+" : r < 0 ? "\u2212" : "") + Math.abs(r) + " VU";
  }
  VU.at = now;
  const el = rxShow("vu", SPEC_VU, v, "Receiver audio", text,
                    "The level of the receiver's audio as it reaches this display, before this display's " +
                    "volume and its turn-down under P25. 0 VU is " + VU_REF_DBFS + " dBFS. Beside it, the " +
                    "S/N needle is the signal SongBird makes it from.");
  el.classList.add("vu");
  if (box.lastElementChild !== el) box.appendChild(el);
  if (box.hidden) box.hidden = false;
}

// --- the SongBird window ---

function songbirdEl(cls) {
  return document.querySelector("#songbirdwin ." + cls);
}

// Written only when it changes: the window is drawn ten times a second
// while the station plays, and a kiosk Pi pays for every layout.
function setText(el, text) {
  if (el.textContent !== text) el.textContent = text;
}

// A sticky line stays until the next press: a refusal, or a tune not kept.
function songbirdSay(text, sticky) {
  const say = songbirdEl("rw-say");
  say.dataset.sticky = sticky ? "1" : "";
  setText(say, text);
}

// The station's state: off, waking (on demand, SongBird is started when a
// display plays the station: until it plays, that is starting, not a
// fault), bad (not playing), down (turned down for P25), or playing.
function songbirdPhase() {
  const st = station.status;
  if (!station.on) return "off";
  if (st && !st.ok) return st.on_demand && /^(starting|off: )/.test(st.reason || "") ? "waking" : "bad";
  return station.level < 0.99 ? "down" : "playing";
}

// The SongBird window's needles at the bar's brightnesses (style.css), by the
// station's state. Scott, 2026-12-12: off "should go down to the Standby
// level of brightness. It can then progress through the levels of
// brightness while the radio starts", so a listener sees it proceeding.
// Off, standby; on and starting, or a needle with nothing yet to show,
// monitoring; a needle with a reading, active, back to monitoring while
// the station is turned down for P25; not playing, off.
function songbirdLevels() {
  const box = songbirdEl("rw-meters");
  if (!box) return;
  const phase = songbirdPhase();
  for (const m of box.querySelectorAll(".meter")) {
    const s = phase === "off" ? "standby" : phase === "bad" ? "off" :
      phase === "waking" || m.classList.contains("off") || phase === "down" ? "monitoring" : "active";
    if (m.dataset.state !== s) m.dataset.state = s;
  }
}

function songbirdDraw() {
  const w = document.getElementById("songbirdwin");
  if (!w || w.hidden) return;
  vuDraw();
  const st = station.status;
  const phase = songbirdPhase();
  const waking = phase === "waking", bad = phase === "bad";
  const down = station.on && station.level < 0.99;
  w.classList.toggle("on", station.on);
  w.classList.toggle("bad", bad);
  w.classList.toggle("down", (down || waking) && !bad);
  setText(songbirdEl("rw-state"), !station.on ? "Off" : waking ? "Starting" : bad ? "Not playing" :
    down ? "Down for P25" : "Playing");
  const t = stationTuned();
  const rds = station.about && station.about.rds;
  setText(songbirdEl("rw-name"), (rds && (rds.ps || rds.call)) || "Receiver");
  setText(songbirdEl("rw-freq"), stationName());
  const rt = songbirdEl("rw-rt");
  const rtext = rds && rds.rt ? rds.rt : "";
  if (rt.hidden !== !rtext) rt.hidden = !rtext;
  setText(rt, rtext);
  if (rt.title !== rtext) rt.title = rtext;
  const power = songbirdEl("rw-power");
  setText(power, station.on ? "Off" : "On");
  const can = !!(st && st.can_tune);
  for (const row of document.querySelectorAll("#songbirdwin .rw-tune")) if (row.hidden === can) row.hidden = !can;
  const quick = songbirdEl("rw-quick");
  const showQuick = can && quick.children.length > 0;
  if (quick.hidden === showQuick) quick.hidden = !showQuick;
  for (const b of quick.children) {
    const [f, m] = b.dataset.tune.split("|");
    const on = m === t.mode && Math.abs(parseFloat(f) - t.freq_mhz) < 0.00005;
    if (b.classList.contains("on") !== on) b.classList.toggle("on", on);
  }
  const sq = songbirdSquelchSelect();
  if (st && st.squelch !== undefined && document.activeElement !== sq) {
    const want = String(st.squelch);
    if (![...sq.options].some((o) => o.value === want)) {
      const o = document.createElement("option");
      o.value = want;
      o.textContent = want + " dB S/N";
      sq.append(o);
    }
    if (sq.value !== want) sq.value = want;
  }
  const mhz = songbirdEl("rw-mhz");
  if (!station.editing && document.activeElement !== mhz) {
    const want = fmtMhz(t.freq_mhz, t.mode);
    if (mhz.value !== want) mhz.value = want;
    if (songbirdEl("rw-mode").value !== t.mode) songbirdEl("rw-mode").value = t.mode;
  }
  const f = document.getElementById("station-freq");
  if (f) setText(f, fmtMhz(t.freq_mhz, t.mode));
  if (bad) songbirdSay(st.reason);
  else if (songbirdEl("rw-say").dataset.sticky !== "1") songbirdSay("");
  songbirdLevels();
}

async function songbirdAbout() {
  try {
    const r = await fetch("api/listen/about", { cache: "no-store" });
    if (!r.ok) return;
    station.about = await r.json();
    station.aboutAt = Date.now();
  } catch (e) {
    return;
  }
  const sel = songbirdEl("rw-preset");
  const presets = station.about.presets || [];
  const want = presets.map((m) => m.name + "|" + m.mhz + "|" + m.mode + "|" + !!m.saved).join(";");
  if (sel.dataset.have !== want) {
    sel.dataset.have = want;
    sel.length = 1;
    for (const m of presets) {
      const o = document.createElement("option");
      o.value = m.mhz + "|" + m.mode;
      o.textContent = (m.name ? m.name + ": " : "") + fmtMhz(m.mhz, m.mode) + " " + m.mode.toUpperCase();
      sel.append(o);
    }
    // The stations saved in SongBird, a button each, a tap from playing
    // (Scott, 2026-12-13). The rest stay in the list.
    const quick = songbirdEl("rw-quick");
    quick.textContent = "";
    for (const m of presets.filter((p) => p.saved).slice(0, QUICK_MAX)) {
      const b = document.createElement("button");
      b.type = "button";
      b.dataset.tune = m.mhz + "|" + m.mode;
      b.textContent = m.name || fmtMhz(m.mhz, m.mode);
      b.title = "Tune to " + (m.name ? m.name + ", " : "") + fmtMhz(m.mhz, m.mode) + " MHz " + m.mode.toUpperCase();
      b.addEventListener("click", () => songbirdTune(m.mhz, m.mode));
      quick.append(b);
    }
  }
  songbirdModes(station.about.modes);
  songbirdDraw();
}

function songbirdSquelchSelect() {
  return document.querySelector("#songbirdwin .rw-sq select");
}

async function songbirdTune(freq, mode, squelch) {
  clearTimeout(station.tuneTimer);
  station.editing = false;
  songbirdSay("Tuning to " + fmtMhz(freq, mode) + " MHz " + mode.toUpperCase() + "…");
  let ans;
  try {
    const r = await fetch("api/listen", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(squelch === undefined ? { freq_mhz: freq, mode: mode }
                                                 : { freq_mhz: freq, mode: mode, squelch: squelch }),
    });
    ans = await r.json();
    if (!r.ok) throw new Error(ans.error || "HTTP " + r.status);
  } catch (e) {
    songbirdSay("Not tuned: " + e.message, true);
    return;
  }
  station.status = Object.assign({}, station.status, ans);
  station.about = station.about && Object.assign({}, station.about, { rds: null });
  songbirdSay(ans.saved ? "" : "Tuned, but not kept for a restart: " + ans.why, !ans.saved);
  songbirdDraw();
  // SongBird has the new station's name a few seconds after it starts.
  setTimeout(songbirdAbout, 4000);
  setTimeout(songbirdAbout, 12000);
}

// SongBird's demodulators, as the server names them; the step table's until it answers.
function songbirdModes(list) {
  const sel = songbirdEl("rw-mode");
  const want = (list && list.length ? list : Object.keys(STEP_MHZ).sort()).join(",");
  if (sel.dataset.have === want) return;
  sel.dataset.have = want;
  sel.length = 0;
  for (const m of want.split(",")) {
    const o = document.createElement("option");
    o.value = m;
    o.textContent = m.toUpperCase();
    sel.append(o);
  }
}

function songbirdWanted() {
  const f = parseFloat(songbirdEl("rw-mhz").value);
  return { freq: f, mode: songbirdEl("rw-mode").value || stationTuned().mode };
}

// The station as loud as this display has it: its turn-down under a
// call, its own level and the Mixer's level for all sound.
function stationVolume() {
  station.el.volume = Math.min(1, Math.max(0, station.level * station.vol * mix.all));
}

// --- the Mixer ---
// One button in the top bar that drops down a slider for each kind of
// sound this display makes (Scott, 2026-12-20: "a Mixer dropdown, that
// way we can adjust the warning, scanner (OP25), and other components to
// suit one's preferences across the board"): all sound, the alerts' tone
// and voice, the P25 calls, the Receiver. A row is there only for what
// this unit has. The levels are this display's own, kept by it, and go
// on top of the unit's: [voice] alert_level still sets how loud an alert
// is against the rest, for every display. The Receiver's row and the
// slider in its window are one level. "Receiver" is Scott's name
// (2026-12-20) for what the page had called the station: the radio
// SongBird plays, which is not only for broadcast stations but tunes
// whatever the connected device can, 0.5 to 6,000 MHz in SongBird's modes.
// In the code it is still `station`. The button says so while
// the alerts cannot be heard here.
const MIX = [
  { key: "all", label: "All sound", says: "Everything this display plays", store: "sitrep-mix-all" },
  { key: "alerts", label: "Alerts", says: "The alerts' tones and the voice that reads them", store: "sitrep-mix-alerts" },
  { key: "p25", label: "Scanner", says: "The P25 calls, and the names that open them", store: "sitrep-mix-p25",
    has: () => !!(settings.op25_stream || settings.p25_feed) },
  { key: "station", label: "Receiver", says: "Whatever the receiver is tuned to, through SongBird", store: "sitrep-station-volume",
    has: () => !!settings.listen },
];

function mixGet(key) { return key === "station" ? station.vol : mix[key]; }

function mixSet(key, v, quiet) {
  v = Math.min(1, Math.max(0, Number.isFinite(v) ? v : 1));
  if (key === "station") station.vol = v;
  else if (key === "all") mixAll(v);
  else mix[key] = v;
  const m = MIX.find((x) => x.key === key);
  if (!quiet) { try { localStorage.setItem(m.store, String(v)); } catch (e) { /* not kept */ } }
  p25Volume(mix.level);
  stationVolume();
  mixDraw();
}

function mixDraw() {
  for (const m of MIX) {
    const row = document.querySelector('#mixer .mx-row[data-mix="' + m.key + '"]');
    if (!row) continue;
    const pct = Math.round(mixGet(m.key) * 100);
    row.querySelector("input").value = pct;
    row.querySelector("output").textContent = pct ? pct + "%" : "off";
    row.classList.toggle("off", !pct);
  }
  const rw = document.querySelector("#songbirdwin .rw-vol input");
  if (rw) {
    rw.value = Math.round(station.vol * 100);
    songbirdEl("rw-pct").textContent = rw.value + "%";
  }
  const b = document.getElementById("open-mixer");
  const mute = !mix.all ? "all sound off" : !mix.alerts ? "alerts off" : "";
  b.textContent = mute ? "Mixer: " + mute : "Mixer";
  b.classList.toggle("muted", !!mute);
}

function mixerShut() {
  document.getElementById("mixer").hidden = true;
  document.getElementById("open-mixer").setAttribute("aria-expanded", "false");
}

// The rows: what each display kept, then a slider for each kind of
// sound this unit has.
function mixerRows() {
  const box = document.getElementById("mixer");
  box.replaceChildren();
  for (const m of MIX) {
    let v = NaN;
    try { v = parseFloat(localStorage.getItem(m.store)); } catch (e) { /* none kept */ }
    if (Number.isFinite(v)) mixSet(m.key, v, true);
    if (m.has && !m.has()) continue;
    const row = el("label", "mx-row");
    row.dataset.mix = m.key;
    row.title = m.says + ", on this display";
    const range = document.createElement("input");
    range.type = "range"; range.min = "0"; range.max = "100"; range.step = "5";
    range.addEventListener("input", () => mixSet(m.key, range.value / 100));
    row.append(el("span", "mx-name", m.label), range, document.createElement("output"));
    box.append(row);
  }
  box.append(el("p", "mx-say", "This display only. Each display keeps its own."));
  mixDraw();
}

function setupMixer() {
  const box = document.getElementById("mixer"), b = document.getElementById("open-mixer");
  mixerRows();
  b.hidden = false;
  b.addEventListener("click", () => {
    if (!box.hidden) { mixerShut(); return; }
    const r = b.getBoundingClientRect();
    box.style.top = Math.round(r.bottom + 4) + "px";
    box.style.left = Math.round(Math.max(8, Math.min(r.left, innerWidth - 300))) + "px";
    box.hidden = false;
    b.setAttribute("aria-expanded", "true");
  });
  document.addEventListener("pointerdown", (e) => {
    if (!box.hidden && !box.contains(e.target) && e.target !== b) mixerShut();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") mixerShut(); });
  mixDraw();
}

function setupSongBird() {
  document.getElementById("songbirdwin").hidden = false;
  songbirdModes(null);
  // Its level is the Mixer's Station (setupMixer read it): one level, two sliders.
  const vol = document.querySelector("#songbirdwin .rw-vol input");
  const pct = songbirdEl("rw-pct");
  vol.value = Math.round(station.vol * 100);
  pct.textContent = vol.value + "%";
  vol.addEventListener("input", () => {
    mixSet("station", vol.value / 100);
  });
  songbirdEl("rw-power").addEventListener("click", () => {
    const on = !station.on;
    songbirdSay("");
    localStorage.setItem("sitrep-station", on ? "on" : "off");
    for (const r of document.querySelectorAll('input[name="mapctl-station"]')) r.checked = (r.value === "on") === on;
    stationSet(on);
    songbirdDraw();
  });
  const mhz = songbirdEl("rw-mhz");
  mhz.addEventListener("input", () => { station.editing = true; });
  mhz.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); songbirdEl("rw-go").click(); }
    if (e.key === "Escape") { station.editing = false; mhz.blur(); songbirdDraw(); }
  });
  songbirdEl("rw-mode").addEventListener("change", () => { station.editing = true; });
  songbirdEl("rw-go").addEventListener("click", () => {
    const w = songbirdWanted();
    if (!Number.isFinite(w.freq)) { songbirdSay("Give the frequency in MHz", true); return; }
    songbirdTune(w.freq, w.mode);
  });
  // A step changes the frequency at once and tunes once the taps stop, so
  // five taps are one tune.
  const step = (dir) => {
    const w = songbirdWanted();
    const base = Number.isFinite(w.freq) ? w.freq : stationTuned().freq_mhz;
    const next = Math.round((base + dir * (STEP_MHZ[w.mode] || 0.005)) * 1e4) / 1e4;
    station.editing = true;
    mhz.value = fmtMhz(next, w.mode);
    clearTimeout(station.tuneTimer);
    station.tuneTimer = setTimeout(() => songbirdTune(next, w.mode), 900);
  };
  // The squelch is the unit's too, and applies at once to what is tuned.
  const sq = songbirdSquelchSelect();
  sq.addEventListener("change", () => {
    const t = stationTuned();
    songbirdTune(t.freq_mhz, t.mode, sq.value === "off" || sq.value === "auto" ? sq.value : Number(sq.value));
    sq.blur();
  });
  songbirdEl("rw-down").addEventListener("click", () => step(-1));
  songbirdEl("rw-up").addEventListener("click", () => step(1));
  const preset = songbirdEl("rw-preset");
  preset.addEventListener("change", () => {
    if (!preset.value) return;
    const [f, m] = preset.value.split("|");
    preset.value = "";
    songbirdTune(parseFloat(f), m);
  });
  // The window says what is tuned even while this display is not playing
  // it: another display may tune it. The RDS name is asked for while it plays.
  stationPoll();
  setInterval(stationPoll, 5000);
  setInterval(() => {
    if (document.hidden) return;
    if (Date.now() - station.aboutAt > (station.on ? 10000 : 60000)) songbirdAbout();
  }, 5000);
  songbirdAbout();
}

function setupStation(on) {
  setupSongBird();
  for (const r of document.querySelectorAll('input[name="mapctl-station"]')) {
    r.checked = (r.value === "on") === on;
    r.addEventListener("change", () => {
      localStorage.setItem("sitrep-station", r.value);
      stationSet(r.value === "on");
    });
  }
  // Asked again the moment it plays, so the line does not say "starting"
  // for the five seconds until the next ask.
  station.el.addEventListener("playing", () => { if (station.on) stationPoll(); });
  station.el.addEventListener("error", () => {
    if (!station.on) return;
    clearTimeout(station.retry);
    station.retry = setTimeout(stationStart, 3000);
  });
  setInterval(() => {
    if (!station.on) { station.stuckSince = 0; station.lastPos = -1; return; }
    if (station.el.currentTime !== station.lastPos) { station.lastPos = station.el.currentTime; station.stuckSince = 0; return; }
    if (!station.stuckSince) { station.stuckSince = Date.now(); return; }
    if (Date.now() - station.stuckSince > 15000) {
      station.stuckSince = 0; station.lastPos = -1;
      stationStart();
    }
  }, 5000);
  stationSet(on);
}

function stationSet(on) {
  station.on = on;
  clearTimeout(station.retry);
  clearInterval(station.tick);
  clearInterval(station.poll);
  if (!on) {
    station.el.pause();
    station.el.removeAttribute("src");
    station.el.load();
    stationSay("");
    songbirdDraw();
    return;
  }
  station.level = stationBusy() ? DUCK : 1;
  station.tick = setInterval(stationTick, 100);
  stationPoll();
  stationStart();
}

async function stationPoll() {
  try {
    station.status = await (await fetch("api/listen", { cache: "no-store" })).json();
  } catch (e) {
    station.status = { ok: false, reason: "SITREP's server did not answer" };
  }
  stationDraw();
}

function stationStart() {
  station.el.src = "api/listen.wav?t=" + Date.now();
  stationVolume();
  station.el.play()
    .then(() => { vuTap(); stationDraw(); })
    .catch((e) => {
      // Only a browser that wants a press first says NotAllowedError. Any
      // other failure (SongBird not answering, still starting) is not the
      // browser's: the station stays on, says why, and tries again. It said
      // "press On" for a SongBird that was not running (2026-12-11).
      if (!e || e.name !== "NotAllowedError") {
        if (!station.on) return;
        stationPoll();
        clearTimeout(station.retry);
        station.retry = setTimeout(stationStart, 3000);
        return;
      }
      // Blocked until somebody presses something on this page: back to
      // Off, so pressing On is that press.
      stationSet(false);
      for (const r of document.querySelectorAll('input[name="mapctl-station"]')) r.checked = r.value === "off";
      stationSay("Receiver: this browser plays only after a press; press On");
      songbirdSay("This browser plays only after a press; press On", true);
    });
}

function setGround() {
  if (groundLayer) groundLayer.remove();
  groundLayer = basemap === "dark"
    ? new DarkMap({ maxZoom: settings.tile_max_zoom })
    : L.tileLayer(settings.tile_url, { attribution: settings.tile_attribution,
                                        maxZoom: settings.tile_max_zoom });
  groundLayer.addTo(map);
  const dark = basemap === "dark";
  document.getElementById("map").classList.toggle("dark", dark);
  if (picture && picture.station) drawStation();
  // The radar and the snow are the Dark map's: dimmed on Street, their
  // choice kept for the way back.
  for (const id of ["row-radar", "row-snow", "row-clouds", "row-temps", "row-wind", "row-rotate"]) {
    const row = document.getElementById(id);
    if (!row) continue;
    row.classList.toggle("dim", !dark);
    if (row.dataset.title === undefined) row.dataset.title = row.title;
    row.title = dark ? row.dataset.title : "Drawn on the Dark map, which shows it best";
    for (const r of row.querySelectorAll("input")) r.disabled = !dark;
  }
  layersReset();                 // the radar, the snow, the clouds, the temperature, the rotation
  roadsRefresh();
}

// Asks this unit for the radar's state now and every five minutes while
// the radar is on; nothing is asked while it is off.
async function radarRefresh() {
  clearTimeout(radar.timer);
  if (!radar.shown || basemap !== "dark") {
    radarShow(null, "");
    radarSay(radar.shown ? "Radar: on the Dark map" : "");
    return;
  }
  try {
    const r = await fetch("api/radar", { cache: "no-store" });
    radar.info = await r.json();
  } catch (e) {
    radarSay("Radar: SITREP did not answer");
  }
  radarPlace();
  radar.timer = setTimeout(radarRefresh, RADAR_REFRESH_MS);
}

// NOAA's picture while three quarters of the view or more lies in one of
// its regions (the whole region, from the unit); RainViewer's tiles
// otherwise. One at a time, so two sources' colors never mix.
function radarPlace() {
  const info = radar.info;
  if (!radar.shown || basemap !== "dark" || !info) return;
  if (!info.available) {
    radarShow(null, "");
    radarSay("Radar: " + (info.why || "not available"));
    return;
  }
  const v = map.getBounds();
  let w = v.getWest(), e = v.getEast();
  const s = v.getSouth(), n = v.getNorth();
  let region = null;
  if (e - w < 360) {
    const shift = Math.round((w + e) / 2 / 360) * 360;    // a copy of the world to one side
    w -= shift; e -= shift;
    const area = (e - w) * (n - s);
    for (const r of info.noaa) {
      const [rw, re, rs, rn] = r.box;
      const ow = Math.max(0, Math.min(e, re) - Math.max(w, rw));
      const oh = Math.max(0, Math.min(n, rn) - Math.max(s, rs));
      if (area > 0 && ow * oh / area >= NOAA_SHARE) { region = r; break; }
    }
  }
  const bucket = Math.floor(Date.now() / RADAR_REFRESH_MS);
  if (region && region.key === "conus") {
    radarShow("noaa:" + region.key + ":" + bucket, () => typedRadar(region, bucket));
    radarSayFor(region.key);
  } else if (region) {
    const [rw, re, rs, rn] = region.box;
    radarShow("noaa:" + region.key + ":" + bucket, () => {
      const img = L.imageOverlay("api/radar/noaa/" + region.key + ".png?t=" + bucket,
                                 [[rs, rw], [rn, re]],
                                 { pane: "radar", opacity: 0.75, interactive: false,
                                   attribution: "Radar: NWS, from NOAA nowCOAST" });
      img.on("load", async () => {
        try {
          radar.info = await (await fetch("api/radar", { cache: "no-store" })).json();
        } catch (e) { /* the next refresh says */ }
        radarSayFor(region.key);
      });
      img.on("error", () => radarSay("Radar: no picture of " + region.name + " yet"));
      return img;
    });
    radarSayFor(region.key);
  } else if (info.world.time) {
    radarShow("world:" + info.world.time, () => L.tileLayer(
      "api/radar/world/{z}/{x}/{y}.png?t=" + info.world.time,
      { pane: "radar", opacity: 0.7, maxNativeZoom: info.world.max_zoom,
        maxZoom: settings.tile_max_zoom,
        attribution: 'Radar: <a href="https://www.rainviewer.com/">RainViewer</a>' }));
    radarSay("Radar: RainViewer, " + minutesOld(info.world.time));
  } else {
    radarShow(null, "");
    radarSay("Radar: cannot reach RainViewer" + (info.world.error ? " (" + info.world.error + ")" : ""));
  }
}

// A picture taken off the map is kept (radar.parked), so the rotation
// coming back to the radar puts the same one back, not a new one to fetch
// and paint: the lower 48's is 4000 pixels wide.
function radarShow(key, make) {
  if (key === radar.key) return;
  if (radar.layer) {
    radar.layer.remove();
    if (!key) radar.parked = { key: radar.key, layer: radar.layer };
  }
  radarKey(false);
  const back = key && radar.parked && radar.parked.key === key ? radar.parked.layer : null;
  radar.layer = key ? (back || make()).addTo(map) : null;
  if (back) radarKey(!!back.typed);
  if (key) radar.parked = null;
  radar.key = key || "";
}

// --- the radar by what is falling (the lower 48) ---

// nowCOAST's reflectivity scale, color to dBZ, from its legend
// (GetLegendGraphic for conus_base_reflectivity_mosaic, read 2026-12-09).
// 1 to 5 dBZ are drawn faint, at 0.4, and are left as they come.
const NOWCOAST_DBZ = [
  [0x599494, 6], [0x3BB1B1, 8], [0x1DCECE, 9], [0x00ECEC, 10], [0x00D9EE, 11], [0x00C6F1, 13],
  [0x00B3F3, 14], [0x01A0F6, 15], [0x0078F6, 16], [0x0050F6, 18], [0x0028F6, 19], [0x0000F6, 20],
  [0x003FB8, 21], [0x007F7B, 23], [0x00BF3D, 24], [0x00FF00, 25], [0x00F100, 26], [0x00E300, 28],
  [0x00D500, 29], [0x00C800, 30], [0x00BA00, 31], [0x00AC00, 33], [0x009E00, 34], [0x009000, 35],
  [0x3FAB00, 36], [0x7FC700, 38], [0xBFE300, 39], [0xFFFF00, 40], [0xF9EF00, 41], [0xF3DF00, 43],
  [0xEDCF00, 44], [0xE7C000, 45], [0xEDB400, 46], [0xF3A800, 48], [0xF99C00, 49], [0xFF9000, 50],
  [0xFF6C00, 51], [0xFF4800, 53], [0xFF2400, 54], [0xFF0000, 55], [0xF60000, 56], [0xED0000, 58],
  [0xE40000, 59], [0xDC0000, 60], [0xD50000, 61], [0xCE0000, 63], [0xC70000, 64], [0xC00000, 65],
  [0xCF003F, 66], [0xDF007F, 68], [0xEF00BF, 69], [0xFF00FF, 70], [0xE515F1, 71], [0xCC2AE4, 73],
  [0xB23FD6, 74], [0x9955C9, 75], [0x747BCE, 76], [0x4FA1D4, 78], [0x2AC7DA, 79], [0x05EDE0, 80],
];
// MRMS's precipitation type picture, color to type, as read against
// airport reports (tools/ptype_check.py): grey snow; dark blue and cyan
// rain; red hail, painted as rain is, by how strong it is.
const MRMS_TYPE = [[0xC8C8C8, "snow"], [0x0450A4, "rain"], [0x6EFFFF, "rain"], [0xFF3232, "rain"]];
// What the page paints, from this many dBZ up: rain as most radars show
// it, snow in blues, and a faint grey where MRMS gave no type. Those are
// nearly all weak, under 20 dBZ (98% on 2026-12-09), echo MRMS judges
// does not reach the ground, so they are drawn faint, as nowCOAST draws
// its weakest.
const TYPE_PAINT = {
  rain: [[6, 0x8fd98a], [15, 0x4cc94a], [25, 0x1f9a1f], [35, 0xe8e000], [40, 0xf2b200],
         [45, 0xff7a00], [50, 0xff2a00], [55, 0xc80000], [60, 0xff00ff]],
  snow: [[6, 0xd2e9ff], [15, 0x9ccbff], [20, 0x5a9cff], [25, 0x2f6ae8], [30, 0x1b3fb4]],
  none: [[6, 0x8c8c8c], [20, 0xb4b4b4], [35, 0xdcdcdc]],
};

function nearestOf(table, rgb) {
  let best = null, far = Infinity;
  for (const row of table) {
    const c = row[0];
    const d = (((c >> 16) & 255) - (rgb >> 16)) ** 2 + (((c >> 8) & 255) - ((rgb >> 8) & 255)) ** 2 +
              ((c & 255) - (rgb & 255)) ** 2;
    if (d < far) { far = d; best = row; }
  }
  return [best, far];
}

// Paints ref (nowCOAST's reflectivity, RGBA) in place by typ (MRMS's type,
// RGBA, the same size). Pixels with no echo, or a faint one, are left.
function paintTypes(ref, typ) {
  const dbzOf = new Map(), typeOf = new Map();
  const counts = { rain: 0, snow: 0, none: 0 };
  for (let i = 0; i < ref.length; i += 4) {
    if (ref[i + 3] < 200) continue;
    const rgb = (ref[i] << 16) | (ref[i + 1] << 8) | ref[i + 2];
    let dbz = dbzOf.get(rgb);
    if (dbz === undefined) { dbz = nearestOf(NOWCOAST_DBZ, rgb)[0][1]; dbzOf.set(rgb, dbz); }
    let kind = "none";
    if (typ[i + 3] >= 200) {
      const t = (typ[i] << 16) | (typ[i + 1] << 8) | typ[i + 2];
      kind = typeOf.get(t);
      if (kind === undefined) {
        const [row, far] = nearestOf(MRMS_TYPE, t);
        kind = far <= 30 * 30 ? row[1] : "none";
        typeOf.set(t, kind);
      }
    }
    counts[kind]++;
    let paint = TYPE_PAINT[kind][0][1];
    for (const [from, c] of TYPE_PAINT[kind]) if (dbz >= from) paint = c;
    ref[i] = paint >> 16; ref[i + 1] = (paint >> 8) & 255; ref[i + 2] = paint & 255;
    ref[i + 3] = kind === "none" ? 110 : 255;
  }
  return counts;
}

// An image overlay that shows a canvas: the painted picture.
const CanvasOverlay = L.ImageOverlay.extend({
  _initImage() {
    const el = this._image = this._url;
    L.DomUtil.addClass(el, "leaflet-image-layer");
    if (this._zoomAnimated) L.DomUtil.addClass(el, "leaflet-zoom-animated");
    if (this.options.className) L.DomUtil.addClass(el, this.options.className);
    el.onselectstart = L.Util.falseFn;
    el.onmousemove = L.Util.falseFn;
  },
});

function pixelsOf(img) {
  const c = document.createElement("canvas");
  c.width = img.naturalWidth; c.height = img.naturalHeight;
  const g = c.getContext("2d", { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  return [c, g, g.getImageData(0, 0, c.width, c.height)];
}

function loadImage(src) {
  return new Promise((ok, fail) => {
    const img = new Image();
    img.onload = () => ok(img);
    img.onerror = fail;
    img.src = src;
  });
}

// The lower 48: nowCOAST's reflectivity painted by MRMS's type, or as it
// comes when there is no type to go with it. Nothing shows until one or
// the other is ready, so the colors never change under the eye.
function typedRadar(region, bucket) {
  const [rw, re, rs, rn] = region.box;
  const bounds = [[rs, rw], [rn, re]];
  const opts = { pane: "radar", opacity: 0.75, interactive: false,
                 attribution: "Radar: NWS, from NOAA nowCOAST; precipitation type: NWS MRMS" };
  const group = L.layerGroup();
  (async () => {
    const src = "api/radar/noaa/" + region.key + ".png?t=" + bucket;
    let ref;
    try { ref = await loadImage(src); } catch (e) {
      radarSay("Radar: no picture of " + region.name + " yet");
      return;
    }
    try { radar.info = await (await fetch("api/radar", { cache: "no-store" })).json(); } catch (e) { /* the next refresh says */ }
    radarSayFor(region.key);
    const held = radar.info && radar.info.noaa.find((x) => x.key === region.key);
    let shown = null, typed = false;
    if (held && held.type_time) {
      try {
        const typ = await loadImage("api/radar/type/" + region.key + ".png?t=" + encodeURIComponent(held.type_time));
        const t0 = performance.now();
        const [canvas, g, refData] = pixelsOf(ref);
        const typData = pixelsOf(typ)[2];
        if (typData.width === refData.width && typData.height === refData.height) {
          radar.painted = paintTypes(refData.data, typData.data);
          g.putImageData(refData, 0, 0);
          radar.paintMs = Math.round(performance.now() - t0);
          shown = new CanvasOverlay(canvas, bounds, Object.assign({ className: "radar-typed" }, opts));
          typed = true;
        }
      } catch (e) { /* shown as it comes */ }
    }
    group.addLayer(shown || L.imageOverlay(src, bounds, opts));
    group.typed = typed;
    if (map.hasLayer(group)) radarKey(typed);
  })();
  return group;
}

// The key under the switch, while the radar is painted by type.
function radarKey(on) {
  const key = document.getElementById("radar-key");
  if (!key) return;
  key.hidden = !on;
  if (!on || key.childElementCount) return;
  const hex = (c) => "#" + c.toString(16).padStart(6, "0");
  for (const [kind, label] of [["rain", "Rain"], ["snow", "Snow"]]) {
    const row = el("span", "rk");
    row.append(el("b", null, label));
    for (const [, c] of TYPE_PAINT[kind]) {
      const sw = el("i");
      sw.style.background = hex(c);
      row.append(sw);
    }
    key.append(row);
  }
  key.title = "Rain or snow from the NWS's MRMS precipitation type; light to heavy, left to right. " +
              "Grey: no type given. MRMS does not show freezing rain or sleet.";
}

function radarSayFor(key) {
  const r = radar.info && radar.info.noaa.find((x) => x.key === key);
  if (!r) return;
  const t = r.time ? Date.parse(r.time) / 1000 : null;
  radarSay("Radar: NWS, " + r.name + (t ? ", " + minutesOld(t) : "") +
           (r.error && t ? " (could not get a newer one)" : ""));
}

function minutesOld(t) {
  const m = Math.max(0, Math.round((Date.now() / 1000 - t) / 60));
  return m < 1 ? "just now" : m + " min old";
}

function radarSay(text) {
  const say = document.getElementById("radar-say");
  if (!say) return;
  say.textContent = text;
  say.title = text ? "Drawn by SITREP from the source named, not an official product." : "";
}

// Snow cover and sea ice: the US National Ice Center's analysis of the
// day (IMS), traced by this unit. Asked for once an hour while it is on,
// and nothing at all while it is off. A faint white where there is snow
// or ice, a blue line at the snow's edge (the blue of Brainerd Baxter
// Police on the Pi's scanner), a dashed pale cyan one at the ice's.
async function snowRefresh() {
  clearTimeout(snow.timer);
  if (!snow.shown || basemap !== "dark") {
    snowDraw(null);
    snowSay(snow.shown ? "Snow and ice: on the Dark map" : "");
    return;
  }
  try {
    const r = await fetch("api/snowice", { cache: "no-store" });
    snow.info = await r.json();
  } catch (e) {
    snowSay("Snow and ice: SITREP did not answer");
  }
  const info = snow.info;
  if (info && info.available) {
    snowDraw(info);
    snowSay("Snow and ice: US National Ice Center, " + dayName(info.date) +
            (info.error ? " (could not get a newer one)" : ""));
  } else if (info) {
    snowDraw(null);
    snowSay("Snow and ice: " + (info.why || "not available"));
  }
  snow.timer = setTimeout(snowRefresh, SNOW_REFRESH_MS);
}

function snowDraw(info) {
  if (info && info.date === snow.date && snow.layers.length) return;
  for (const l of snow.layers) l.remove();
  snow.layers = [];
  snow.date = "";
  if (!info) return;
  const f = info.fill;
  snow.layers.push(
    L.imageOverlay("api/snowice.png?d=" + info.date, [[f.south, f.west], [f.north, f.east]],
                   { pane: "snow", opacity: 0.22, interactive: false, className: "snowfill",
                     attribution: "Snow and ice: US National Ice Center (IMS)" }),
    L.polyline(info.snow, { pane: "snow", color: "#2ab3f7", weight: 1.5, opacity: 0.9,
                            interactive: false, className: "snowline" }),
    L.polyline(info.ice, { pane: "snow", color: "#7fe3ff", weight: 1.5, opacity: 0.9,
                           dashArray: "6 4", interactive: false, className: "iceline" }));
  for (const l of snow.layers) l.addTo(map);
  snow.date = info.date;
}

// "2026-12-08" as "Dec 8", the day the analysis is of.
function dayName(date) {
  const d = new Date(date + "T12:00:00Z");
  return isNaN(d) ? date : d.toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: "UTC" });
}

function snowSay(text) {
  const say = document.getElementById("snow-say");
  if (!say) return;
  say.textContent = text;
  say.title = text ? "Traced by SITREP from the ice center's 24 km grid, not an official product." : "";
}

// --- road conditions, on the Street map ---

// Each state DOT's winter report of its highways, gathered by Iowa DOT,
// fetched by this unit (sitrep/roads.py). The page asks only for its view,
// with a margin, and again when the view leaves that or every five
// minutes. A segment is drawn in the publisher's color for its class, and
// touching it opens what is held for it at once: nothing more is asked.
// Under each line, a wide one that cannot be seen takes the touch, so a
// finger need not land on a line a few pixels wide.
// [the publisher's name, its color, a gloss, the key's short name]
const ROAD_CLASS = {
  1: ["Seasonal", "#33cc00", "Normal for the season", "Normal"],
  2: ["Partially Covered", "#0099ff", "", "Partly"],
  3: ["Completely Covered", "#ff00ff", "", "Covered"],
  4: ["Travel Not Advised", "#660099", "", "Not advised"],
  5: ["Impassable", "#ff0000", "", "Impassable"],
};

function roadsRefresh() {
  clearTimeout(roads.timer);
  roads.asked = null;
  const key = document.getElementById("roads-key");
  if (!roadsShown()) {
    roadsDraw(null);
    roadsSay("");
    if (key) key.hidden = true;
    return;
  }
  if (key) roadsKey(key);
  roadsAsk(true);
}

// The view, its longitudes brought back to -180..180 when the map has
// wrapped round the world.
function roadsView() {
  const b = map.getBounds().pad(0.25);
  let w = b.getWest(), e = b.getEast();
  if (e - w >= 360) { w = -180; e = 180; }
  const shift = Math.round((w + e) / 2 / 360) * 360;
  return { s: b.getSouth(), w: w - shift, n: b.getNorth(), e: e - shift, z: map.getZoom() };
}

async function roadsAsk(force) {
  if (!roadsShown()) return;
  const v = roadsView();
  const inner = map.getBounds();
  const a = roads.asked;
  const wide = v.z < ROADS_FULL_ZOOM;
  // The last answer still covers this view, at the same detail: nothing to ask.
  if (!force && a && a.wide === wide && a.bounds.contains(inner)) return;
  clearTimeout(roads.timer);
  roads.asked = { bounds: map.getBounds().pad(0.25), wide };
  let info = null;
  try {
    const q = new URLSearchParams({ s: v.s.toFixed(3), w: v.w.toFixed(3), n: v.n.toFixed(3),
                                    e: v.e.toFixed(3), z: String(v.z) });
    info = await (await fetch("api/roads?" + q, { cache: "no-store" })).json();
  } catch (e) {
    roadsSay("Roads: SITREP did not answer");
  }
  if (!roadsShown()) return;            // the map changed while asking
  if (info && info.available) {
    roads.info = info;
    roadsDraw(info);
    const age = info.fetched ? Math.max(0, Math.round((info.now - info.fetched) / 60)) : null;
    roadsSay("Roads: state DOTs via Iowa DOT" +
             (age === null ? "" : age < 1 ? ", just now" : ", " + age + " min old") +
             (info.error ? " (could not get newer)" : "") +
             (!info.segments.length
               ? (info.only_bad ? "; none worse than seasonal in view" : "; none reported in this view")
               : info.only_bad ? "; only those not seasonal, zoom in for every road" : ""));
  } else if (info) {
    roadsDraw(null);
    roadsSay("Roads: " + (info.why || "not available"));
  }
  // The first fetch runs on the unit while this waits: ask again soon.
  roads.timer = setTimeout(() => roadsAsk(true), info && info.busy && !info.available ? 4000 : ROADS_REFRESH_MS);
}

function roadsDraw(info) {
  if (roads.group) roads.group.remove();
  roads.group = null;
  if (roads.credit) map.attributionControl.removeAttribution(roads.credit);
  roads.credit = null;
  if (!info) return;
  const g = L.layerGroup();
  // The worst drawn last, on top.
  const segs = info.segments.slice().sort((a, b) => a.c - b.c);
  for (const seg of segs) {
    const [, color] = ROAD_CLASS[seg.c] || ROAD_CLASS[1];
    // A seasonal road is drawn faint, so the ones that are not stand out.
    g.addLayer(L.polyline(seg.line, { pane: "roads", color, weight: seg.c === 1 ? 1.5 : 4.5,
                                       opacity: seg.c === 1 ? 0.55 : 0.95, interactive: false,
                                       className: "road c" + seg.c }));
    const hit = L.polyline(seg.line, { pane: "roads", weight: 16, opacity: 0, className: "road-hit" });
    hit.bindPopup(() => roadPopup(seg, info.now), { maxWidth: 320 });
    g.addLayer(hit);
  }
  roads.group = g.addTo(map);
  roads.credit = info.credit;
  map.attributionControl.addAttribution(roads.credit);
}

// What a touched segment says: its route and stretch, its class, the
// state's own words, when the state said it, and the state's page for it.
function roadPopup(seg, now) {
  const [label, color, gloss] = ROAD_CLASS[seg.c] || ROAD_CLASS[1];
  const box = el("div", "road-pop");
  box.append(el("b", null, seg.route || "Road"));
  if (seg.where) box.append(el("div", "where", seg.where));
  const cls = el("div", "cls");
  const sw = el("i");
  sw.style.background = color;
  cls.append(sw, el("span", null, label + (gloss ? " (" + gloss.toLowerCase() + ")" : "")));
  box.append(cls);
  if (seg.said) box.append(el("div", "said", seg.said));
  if (seg.t) {
    const mins = Math.max(0, Math.round((now - seg.t) / 60));
    const ago = mins < 60 ? mins + " min ago" : mins < 48 * 60 ? Math.round(mins / 60) + " h ago"
      : Math.round(mins / 1440) + " days ago";
    box.append(el("div", "when", "Reported " + new Date(seg.t * 1000).toLocaleString([], {
      month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) + ", " + ago +
      (seg.src ? ", " + seg.src : "")));
  } else if (seg.src) {
    box.append(el("div", "when", seg.src));
  }
  if (seg.stale) box.append(el("div", "stale", "The state's report has not been refreshed lately."));
  // No links out on the kiosk: a window opened there has no way back.
  if (seg.link && !KIOSK) {
    const a = el("a", null, "The state's page for this road");
    a.href = seg.link;
    a.target = "_blank";
    a.rel = "noopener";
    box.append(a);
  }
  return box;
}

function roadsKey(key) {
  key.hidden = false;
  if (key.childElementCount) return;
  for (const c of [1, 2, 3, 4, 5]) {
    const [label, color, , short] = ROAD_CLASS[c];
    const row = el("span", "rk");
    row.title = label;
    const sw = el("i");
    sw.style.background = color;
    row.append(sw, el("b", null, short));
    key.append(row);
  }
  key.title = "Each state DOT's winter report of its highways, gathered by Iowa DOT: Iowa, Minnesota, " +
              "Wisconsin, Illinois, the Dakotas, Nebraska, Kansas and Missouri. Touch a road for its report.";
}

function roadsSay(text) {
  const say = document.getElementById("roads-say");
  if (say) say.textContent = text;
}

function popup(ev) {
  const box = el("div");
  box.append(el("div", "ptitle", ev.title));
  const meta = el("div", "pmeta");
  meta.append(badge(ev), " " + ev.source + " · " + ago(ev.time));
  if (ev.distance_km !== null) meta.append(" · " + distance(ev.distance_km) + " " + ev.compass);
  box.append(meta);
  if (ev.near && ev.near.length) {
    const near = el("div", "pmeta");
    nearBadges(ev, near);
    box.append(near);
  }
  if (ev.place) box.append(el("div", "", ev.place.length > 200 ? ev.place.slice(0, 199) + "…" : ev.place));
  if (ev.summary) box.append(el("div", "", ev.summary));
  if (ev.url && /^https?:\/\//.test(ev.url) && !KIOSK) {
    const a = el("a", "", "Source");
    a.href = ev.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    box.append(a);
  }
  if (ev.source === "manual" && incidentInfo.can_enter) {
    const e = el("button", "rep", "Edit incident…");
    e.type = "button";
    e.addEventListener("click", () => openIncident(ev.key.split(":")[1]));
    box.append(document.createElement("br"), e);
  }
  if (!isRadio(ev) && ev.lat !== null) {
    const d = el("button", "rep", "Details");
    d.type = "button";
    d.title = "Everything its source gave of it, in a card beside the map";
    d.addEventListener("click", () => detailOpen(ev.key));
    box.append(document.createElement("br"), d);
  }
  const f = followButton(ev);
  if (f) box.append(" ", f);
  if (reportStatus.can_send) {
    const b = el("button", "rep", reportStatus.sent_keys.includes(ev.key) ? "Reported · again…" : "Report on GhostNet…");
    b.type = "button";
    b.addEventListener("click", () => openReport(ev));
    box.append(document.createElement("br"), b);
  }
  return box;
}

// What an alert's figure reads on its badge, in the display's units:
// gusts in mph or km/h, snow and hail in inches or cm, temperatures in
// degrees F or C. "" for none.
function figureText(ev) {
  const f = ev.figure;
  if (!f || typeof f.value !== "number") return "";
  const km = settings && settings.units === "km";
  const neg = (n) => (n < 0 ? "−" + Math.abs(n) : String(n));
  switch (f.what) {
    case "gust": return km ? Math.round(f.value * 1.609344) + " km/h" : f.value + " mph";
    // A storm's sustained wind, from its knots, as the Hurricane Center rounds it.
    case "wind": return typeof f.kt === "number" ? windText(f.kt) : f.value + " mph";
    case "snow": {
      const v = (n) => (km ? Math.round(n * 2.54) : n);
      return (f.low !== null && f.low !== undefined ? v(f.low) + "–" : "") + v(f.value) + (km ? " cm" : " in");
    }
    case "hail": return km ? (f.value * 2.54).toFixed(1) + " cm" : f.value.toFixed(2) + " in";
    case "chill": case "low": case "heat":
      return neg(km ? Math.round((f.value - 32) * 5 / 9) : f.value) + (km ? "°C" : "°F");
    default: return "";
  }
}

const FIGURE_SAYS = { gust: "gusts to", wind: "winds", snow: "snow", hail: "hail", chill: "wind chill", low: "low", heat: "heat index" };

// Knots in the display's units, to the nearest five, as the Hurricane
// Center writes a storm's wind: 145 knots is 165 mph, or 270 km/h.
function windText(kt) {
  const km = settings && settings.units === "km";
  return Math.round(kt * (km ? 1.852 : 1.15078) / 5) * 5 + (km ? " km/h" : " mph");
}

function drawMarkers() {
  // The areas first: an alert whose counties are shaded needs no dot over
  // them (Scott, 2026-12-09); the shading is what is clicked.
  drawAreas();
  drawTracks();
  const keep = new Set();
  // Low severity first, so the worst sits on top.
  const evs = picture.events.filter((e) => e.lat !== null && shown(e))
    .sort((a, b) => a.severity - b.severity);
  for (const ev of evs) {
    const at = ev.mark || [ev.lat, ev.lon];
    const icon = /^\/api\/icons\/[0-9a-f]{16}\.png$/.test(ev.icon || "") ? ev.icon : "";
    const fig = icon ? "" : figureText(ev);
    // A weather alert's kind: its symbol on the badge, alone where the
    // alert is shaded and has no figure. One neither shaded nor given a
    // figure stays a dot.
    const haz = icon || !(fig || areas.has(ev.key)) ? "" : hazard(ev);
    if (!icon && !fig && !haz && areas.has(ev.key)) continue;     // its shading is its marker
    keep.add(ev.key);
    const kind = icon ? "icon:" + icon : fig || haz ? "figure" : "dot";
    let m = markers.get(ev.key);
    if (m && m.sitrepKind !== kind) {     // a dot became a symbol or a badge, or the other way
      m.remove();
      markers.delete(ev.key);
      m = null;
    }
    if (icon || fig || haz) {
      // The source's own symbol (S2's ArcGIS icons), haloed in the severity's
      // color; or the alert's figure on a badge of that color, after the
      // symbol of its kind of weather.
      const look = () => {
        if (icon) {
          return L.icon({
            iconUrl: icon, iconSize: [32, 32], iconAnchor: [16, 16], popupAnchor: [0, -12],
            className: "evicon evsev" + ev.severity + (ev.new ? " pulse" : ""),
          });
        }
        const b = el("span", "sev" + ev.severity, fig);
        if (haz) b.prepend(hazardIcon(haz));
        b.title = fig ? ev.title + ": " + FIGURE_SAYS[ev.figure.what] + " " + fig : ev.title;
        return L.divIcon({ html: b, className: "evfig" + (ev.new ? " pulse" : ""), iconSize: null, popupAnchor: [0, -10] });
      };
      const lookKey = ev.severity + ":" + ev.new + ":" + fig + ":" + haz + ":" + ev.title;
      if (!m) {
        m = L.marker(at, { icon: look(), title: icon ? ev.title : "", keyboard: false }).addTo(map);
        m.sitrepKind = kind;
        m.on("click", () => select(ev.key, false));
        markers.set(ev.key, m);
      } else {
        m.setLatLng(at);
        if (m.sitrepLook !== lookKey) m.setIcon(look());
      }
      m.sitrepLook = lookKey;
      m.setZIndexOffset(ev.severity * 100);
      m.bindPopup(() => popup(ev), { maxWidth: 320 });
      continue;
    }
    const beat = markBeat(ev);
    const style = {
      radius: 4 + ev.severity * 2.5, color: sevColor(ev.severity), weight: 2,
      fillColor: sevColor(ev.severity), fillOpacity: 0.45,
      className: beat,
    };
    if (!m) {
      m = L.circleMarker(at, style).addTo(map);
      m.sitrepKind = kind;
      m.on("click", () => select(ev.key, false));
      markers.set(ev.key, m);
    } else {
      m.setLatLng(at);
      m.setStyle(style);
      const path = m.getElement && m.getElement();
      if (path) for (const c of BEATS) path.classList.toggle(c, c === beat);
    }
    m.bringToFront();
    m.bindPopup(() => popup(ev), { maxWidth: 320 });
  }
  for (const [key, m] of markers) {
    if (!keep.has(key)) {
      m.remove();
      markers.delete(key);
    }
  }
  declutter();
}

// What is new blinks: the markers of arrivals, for display.new_minutes,
// and the On air lamp. One timer flips .hi on all of them at once, every
// BLINK_MS, so the map is redrawn about once a second. A CSS animation
// redrew it every frame: on the Pi, one new Wind Advisory held the browser
// at 46% of a core for its ten minutes, and six new alerts at 110%
// (2026-12-09). Blinking measured 1.6 to 4.2% against 21% on the dev box.
//
// On the world map of the Quakes feed the beat is the earthquake's age
// instead, "a progression from flash to blink to steady" (Scott,
// 2026-12-30): one that struck in the last hour flashes, twice as fast
// as an arrival blinks; one of the last six hours blinks, half as fast;
// an older one is steady. The same timer, ticking at the flash's rate
// only while something flashes, so a quiet hour costs what it did.
const BLINK_MS = 800;
const FLASH_MS = BLINK_MS / 2;
const QUAKE_FLASH_S = 3600, QUAKE_BLINK_S = 6 * 3600;
const BEATS = ["flash", "pulse", "slow"];
let blinkHi = false;
let blinkTick = 0;

// How a dot beats: "flash", "pulse" (an arrival's blink), "slow", or "".
function markBeat(ev) {
  if (rot.away && rot.away.why === "feed" && picture) {
    const age = picture.time - ev.time;
    return age < QUAKE_FLASH_S ? "flash" : age < QUAKE_BLINK_S ? "slow" : "";
  }
  return ev.new ? "pulse" : "";
}

function blink() {
  blinkHi = !blinkHi;
  for (const x of document.querySelectorAll(".pulse, #nowplaying.on .np-lamp")) x.classList.toggle("hi", blinkHi);
}

// The timer's tick, every FLASH_MS: the flash at each, the blink at every
// second, the slow blink at every fourth.
function beat() {
  blinkTick += 1;
  for (const x of document.querySelectorAll(".flash")) x.classList.toggle("hi", blinkTick % 2 === 1);
  if (blinkTick % 2 === 0) blink();
  if (blinkTick % 4 === 0) {
    const hi = blinkTick % 8 === 0;
    for (const x of document.querySelectorAll(".slow")) x.classList.toggle("hi", hi);
  }
}

// Badges that would cover each other: the worst keeps its figure (the
// larger, between equals) and the rest are tucked to a dot of their color,
// still clicked for their popup, the figure in its tooltip. Zoomed out on
// the country, a dozen high wind warnings in Wyoming were one pile of
// labels. Done again at each zoom, when the distances change.
function declutter() {
  const figs = [...markers.entries()].filter(([, m]) => m.sitrepKind === "figure" && m.getElement())
    .map(([key, m]) => ({ key, m, ev: picture.events.find((e) => e.key === key) }))
    .filter((f) => f.ev)
    .sort((a, b) => b.ev.severity - a.ev.severity || figureSize(b.ev) - figureSize(a.ev) ||
      (a.key < b.key ? -1 : 1));
  const placed = [];
  for (const f of figs) {
    const outer = f.m.getElement();
    outer.classList.remove("tucked");     // measured at full size
    const span = outer.querySelector("span");
    const p = map.latLngToLayerPoint(f.m.getLatLng());
    const w = span.offsetWidth / 2 + 2, h = span.offsetHeight / 2 + 2;
    const box = [p.x - w, p.y - h, p.x + w, p.y + h];
    const tuck = placed.some((o) => box[0] < o[2] && o[0] < box[2] && box[1] < o[3] && o[1] < box[3]);
    outer.classList.toggle("tucked", tuck);
    f.m.setZIndexOffset(f.ev.severity * 100 - (tuck ? 1000 : 0));     // under the badge it gave way to
    if (!tuck) placed.push(box);
  }
}
// A badge with only its symbol gives way to one with a figure.
function figureSize(ev) {
  return ev.figure && typeof ev.figure.value === "number" ? Math.abs(ev.figure.value) : -1;
}
map.on("zoomend", () => { if (picture) declutter(); });

// --- the counties an alert covers ---

// An alert placed by county (most NWS alerts, and NOAA Weather Radio's
// heard by SongBird) is shaded over every county it names, in its severity's
// color, so a statement for twenty counties shows as the twenty counties
// (Scott, 2026-12-08); a storm-based warning, which comes with its own
// polygon, is drawn as that polygon. A shaded alert has no dot over it:
// the shading is its marker, clicked for its popup, with its figure on a
// badge in the middle of it when the NWS gave one ("60 mph"; Scott,
// 2026-12-09). Not for an info alert -
// NOAA Weather Radio's weekly test would paint the station's own county on
// every display - and only for the alerts within the
// Regional ring and the one selected: the NWS has hundreds out across the
// country, and shading them all would bury the map and load a Pi. The
// outlines are the Census's, shipped in maps/county-areas.json
// (tools/build_county_areas.py), and fetched from the unit the first time
// one is wanted.
function hasArea(ev) {
  return (ev.counties && ev.counties.length > 0) || (ev.shape && ev.shape.length > 0);
}

function wantsArea(ev) {
  return hasArea(ev) && ev.severity >= 1 && shown(ev) &&
    (ev.tier === "local" || ev.tier === "regional" || ev.key === selected);
}

function loadCounties() {
  if (countyLoad) return;
  countyLoad = fetch("maps/county-areas.json")
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((j) => {
      const q = j.q;
      const shapes = new Map();
      for (const [fips, rings] of Object.entries(j.counties)) {
        // Each ring: the first point, then each point's change from the last.
        shapes.set(fips, rings.map((r) => {
          const pts = [];
          let lat = 0, lon = 0;
          for (let i = 0; i < r.length; i += 2) {
            lat += r[i];
            lon += r[i + 1];
            pts.push([lat / q, lon / q]);
          }
          return pts;
        }));
      }
      countyShapes = shapes;
      if (picture) drawMarkers();     // the areas, and the dots they make unneeded
    })
    .catch(() => { countyLoad = null; });     // the next poll tries again
}

function drawAreas() {
  const want = picture.events.filter(wantsArea).sort((a, b) => a.severity - b.severity);
  if (want.some((e) => e.counties && e.counties.length) && !countyShapes) loadCounties();
  const keep = new Set();
  for (const ev of want) {
    const byCounty = ev.counties && ev.counties.length > 0;
    if (byCounty && !countyShapes) continue;      // drawn when the outlines arrive
    const haz = hazard(ev), level = HAZARD_LEVELS[hazardLevel(ev)];
    const look = ev.severity + ":" + haz + ":" + level[0] + ":" +
                 (byCounty ? ev.counties.join(",") : JSON.stringify(ev.shape));
    let p = areas.get(ev.key);
    if (!p || p.sitrepLook !== look) {
      if (p) p.remove();
      // A county alert: each county's rings. A storm-based warning: its own.
      const shapes = byCounty ? ev.counties.map((f) => countyShapes.get(f)).filter(Boolean) : [ev.shape];
      if (!shapes.length) continue;
      // Filled in the color of its kind of weather, outlined in its
      // severity's: heavy for a warning, dashed for a watch, thin for an
      // advisory. An alert of no kind (a Special Weather Statement) is
      // its severity's color through, faint, as all were.
      const color = sevColor(ev.severity);
      p = L.polygon(shapes, haz ? {
        pane: "areas", color: color, weight: level[1], dashArray: level[2], opacity: 0.9,
        fillColor: hazardColor(haz), fillOpacity: level[3],
      } : {
        pane: "areas", color: color, weight: 1, opacity: 0.75,
        fillColor: color, fillOpacity: 0.14,
      }).addTo(map);
      p.sitrepLook = look;
      p.sitrepHazard = haz;
      p.on("click", () => select(ev.key, false, true));
      areas.set(ev.key, p);
    }
    p.sitrepMark = ev.mark || [ev.lat, ev.lon];
    p.bindPopup(() => popup(ev), { maxWidth: 320 });
    keep.add(ev.key);
    p.bringToFront();           // the worst on top
  }
  for (const [key, p] of areas) {
    if (!keep.has(key)) {
      p.remove();
      areas.delete(key);
    }
  }
  hazardKey();
}

// --- a storm's forecast track and cone ---

// A tropical cyclone from the National Hurricane Center (sources/nhc.py)
// comes with its forecast: where its center is expected in 12 hours, 24,
// and on to five days, and the cone round those points. Both are drawn
// for every storm the tab shows, near or far, since there are seldom
// more than a few: the cone shaded and dashed in the storm's color, the
// track a line from the storm's own marker, and each forecast point a
// letter for what the storm is forecast to be there, the Hurricane
// Center's own: D a depression, S a tropical storm, H a hurricane, M a
// major hurricane (category 3 and up), in the color of that strength. A
// point is touched for its time and its wind, the cone for the storm.
// The cone is where the center may go and not how wide the storm is; the
// popups say so. How wide it is now is its wind field, drawn round the
// center: where the wind is tropical-storm force (34 knots), 50 knots
// and hurricane force (64), each shaded over the last, in the colors of
// a depression's, a storm's and a hurricane's points. It is the farthest
// each wind reaches in each quarter of the storm, and its popup says so.
//
// A typhoon or cyclone from the Joint Typhoon Warning Center
// (sources/jtwc.py) is drawn the same way, with two differences. Its
// points come with JTWC's own name and letter for each: T a typhoon, C
// a tropical cyclone. And JTWC has no cone: in its place is the danger
// swath, where winds of tropical-storm force could be found as the
// storm passes, which does speak of the wind.
//
// Where a storm has been is drawn too, from either center: a thinner,
// fainter line back from its marker through its center's position every
// six hours since the center first followed it, each a small dot in the
// color of the storm's strength then, hollow where it was not yet, or no
// longer, a tropical cyclone. A dot is touched for its hour and its
// wind. The detail card's view of a storm is still its forecast, not
// the ocean it has crossed.
//
// A typhoon or cyclone may also have a satellite fix (ev.track.fix):
// where one satellite's picture put its center, up to nine hours newer
// than the warning's position. It is a ring ahead of the storm's marker
// on a dashed line from it, touched for its hour. The marker stays at
// the warning's position, which the wind field and forecast are of.
const FIX_SAYS = "Where one satellite's picture put the center, newer than the warning's position. " +
  "It is a raw fix, not the position JTWC warns on: the storm's marker, wind field and forecast are the warning's.";
const PAST_SAYS = "Where the center was. These are the forecasters' working positions, revised after the season.";
const CONE_SAYS = "The cone is where the center may track, about two times in three. " +
  "It is not the storm's size: wind, rain and surge reach well outside it.";
const SWATH_SAYS = "JTWC's danger swath: where winds of tropical-storm force could be found as the storm passes, " +
  "from its forecast track, its forecast size and JTWC's past track errors.";

function trackStrength(p) {
  if (typeof p.kt !== "number") return null;
  const cat = [64, 83, 96, 113, 137].filter((f) => p.kt >= f).length;
  const sev = p.kt >= 64 ? 4 : p.kt >= 34 ? 3 : 2;
  if (p.letter && p.says) return { letter: String(p.letter).slice(0, 1), sev: sev, says: String(p.says) };
  return {
    letter: p.kt >= 96 ? "M" : p.kt >= 64 ? "H" : p.kt >= 34 ? "S" : "D",
    sev: sev,
    says: p.post ? "post-tropical" : cat ? "category " + cat + " hurricane" : p.kt >= 34 ? "tropical storm" : "tropical depression",
  };
}

const RADII_SAYS = "Drawn round the point while this is open: the farthest each wind is forecast to reach " +
  "in each quarter of the storm, if the center is there.";

function trackPopup(ev, p) {
  const box = el("div");
  box.append(el("div", "ptitle", ev.title.split(",")[0]));
  const st = trackStrength(p);
  box.append(el("div", "pmeta", "Forecast, " + p.h + " hours ahead" + (p.t ? ": " + whenText(p.t) : "")));
  if (st) box.append(el("div", "", windText(p.kt) + ", " + st.says));
  const reach = (p.radii || []).slice().reverse().map((r) =>
    fieldWind(r.kt) + " or more out to " + fieldReach(Math.max(...r.nm)));
  if (reach.length) {
    box.append(el("div", "", "Winds of " + reach.join(", ")));
    box.append(el("div", "pmeta", RADII_SAYS));
  }
  const swath = (ev.track.swath || []).length > 0;
  box.append(el("div", "pmeta", "The center's forecast position." + (swath ? "" : " " + CONE_SAYS)));
  return box;
}

function pastPopup(ev, p) {
  const box = el("div");
  box.append(el("div", "ptitle", ev.title.split(",")[0]));
  box.append(el("div", "pmeta", "Was here " + whenText(p.t)));
  if (typeof p.kt === "number") box.append(el("div", "", windText(p.kt) + (p.says ? ", " + p.says : "")));
  else if (p.says) box.append(el("div", "", p.says));
  box.append(el("div", "pmeta", PAST_SAYS));
  return box;
}

function fixPopup(ev, f) {
  const box = el("div");
  box.append(el("div", "ptitle", ev.title.split(",")[0]));
  box.append(el("div", "pmeta", "Satellite fix, " + whenText(f.t)));
  box.append(el("div", "", Math.abs(f.lat).toFixed(1) + (f.lat < 0 ? " S, " : " N, ") +
    Math.abs(((f.lon + 540) % 360) - 180).toFixed(1) + ((((f.lon + 540) % 360) - 180) < 0 ? " W" : " E") +
    (f.by ? ", from " + f.by : "")));
  box.append(el("div", "pmeta", FIX_SAYS));
  return box;
}

function conePopup(ev) {
  const box = popup(ev);
  box.append(el("div", "pmeta", CONE_SAYS));
  return box;
}

function swathPopup(ev) {
  const box = popup(ev);
  box.append(el("div", "pmeta", SWATH_SAYS));
  return box;
}

// The peak storm surge the Hurricane Center forecasts, where a storm
// threatens a US coast: each stretch of coast a thick line and each bay
// its outline, in the color of its height as NHC's own map has them
// (to 3 feet blue, over 3 yellow, over 6 orange, over 9 red, over 12
// purple). The line is NHC's, drawn just off the shore it speaks for,
// and a bay's outline is rough: enough to tell which water is meant.
// It is touched for coastPopup, below, with the warnings of that coast.
const SURGE_SAYS = "Above ground. The water could reach this height somewhere in this area " +
  "if the peak surge comes at high tide.";

function surgeColor(ft) {
  return ft[1] > 12 ? "#b44cff" : sevColor(ft[1] > 9 ? 4 : ft[1] > 6 ? 3 : ft[1] > 3 ? 2 : 1);
}

function surgeText(ft) {
  if (settings && settings.units === "km") return (ft[0] * 0.3048).toFixed(1) + " to " + (ft[1] * 0.3048).toFixed(1) + " m";
  return ft[0] + " to " + ft[1] + " ft";
}

// The watches and warnings on the coast ahead of a storm, the Hurricane
// Center's lines from breakpoint to breakpoint, in its own colors and
// drawn as it draws them: a hurricane warning (red) or watch (pink) a
// wide band, a tropical storm warning (blue) or watch (yellow) a
// narrower one over it, since a coast is often under one of each. The
// surge runs along the same line, so it is the thin core down the
// middle of the band, edged in black. Whatever is touched, the popup is
// for the spot: every warning there and every surge height (coastAt).
// The strongest first: the surge's warnings, then the wind's.
const WARN_LOOK = {
  "Hurricane Warning": { color: "#ff2020", weight: 16, opacity: 0.6, order: 1,
    says: "Hurricane conditions are expected somewhere in this area." },
  "Hurricane Watch": { color: "#ffaaff", weight: 16, opacity: 0.6, order: 0,
    says: "Hurricane conditions are possible in this area." },
  "Tropical Storm Warning": { color: "#5a3cff", weight: 9, opacity: 0.95, order: 3,
    says: "Tropical storm conditions are expected somewhere in this area within 36 hours." },
  "Tropical Storm Watch": { color: "#f7e222", weight: 9, opacity: 0.95, order: 2,
    says: "Tropical storm conditions are possible in this area, generally within 48 hours." },
};
// The storm surge warning and watch are the land at risk, shaded in the
// Hurricane Center's magenta and lilac under everything else on the
// coast, and answered for in the same popup.
const FLOOD_LOOK = {
  "Storm Surge Warning": { color: "#dd1c77",
    says: "There is a danger of life-threatening inundation from rising water moving inland, during the next 36 hours." },
  "Storm Surge Watch": { color: "#c994c7",
    says: "There is a possibility of life-threatening inundation from rising water moving inland, during the next 48 hours." },
};
const COAST_REACH_PX = 12;

function ringHolds(ring, lat, lon) {
  let hit = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const a = ring[i], b = ring[j];
    if ((a[0] > lat) !== (b[0] > lat) && lon < (b[1] - a[1]) * (lat - a[0]) / (b[0] - a[0]) + a[1]) hit = !hit;
  }
  return hit;
}

// What a storm has on the coast at a spot: the warnings whose lines pass
// within a finger's width of it, the strongest first, and the surge of
// each stretch that does, or of the bay it is in.
function coastAt(ev, latlng) {
  const at = map.latLngToLayerPoint(latlng);
  const close = (line) => {
    for (let i = 1; i < line.length; i++) {
      if (L.LineUtil.pointToSegmentDistance(at, map.latLngToLayerPoint(line[i - 1]),
        map.latLngToLayerPoint(line[i])) <= COAST_REACH_PX) return true;
    }
    return false;
  };
  const warn = [];
  for (const f of ev.track.flood || []) {
    if (FLOOD_LOOK[f.what] && f.rings.some((r) => ringHolds(r, latlng.lat, latlng.lng) || close(r))) warn.push(f.what);
  }
  for (const w of ev.track.warn || []) {
    if (WARN_LOOK[w.what] && !warn.includes(w.what) && close(w.line)) warn.push(w.what);
  }
  const surge = (ev.track.surge || []).filter((a) => (a.line && close(a.line)) ||
    (a.rings || []).some((r) => ringHolds(r, latlng.lat, latlng.lng) || close(r)));
  return { warn: warn, surge: surge };
}

function coastPopup(ev, latlng) {
  const here = coastAt(ev, latlng);
  const box = el("div");
  box.append(el("div", "ptitle", ev.title.split(",")[0]));
  for (const what of here.warn) {
    const row = el("div", "coastrow");
    const key = el("span", "coastkey");
    const look = WARN_LOOK[what] || FLOOD_LOOK[what];
    key.style.background = look.color;
    row.append(key, what);
    box.append(row, el("div", "pmeta", look.says));
  }
  for (const a of here.surge) {
    const row = el("div", "coastrow");
    const key = el("span", "coastkey");
    key.style.background = surgeColor(a.ft);
    row.append(key, "Storm surge forecast, " + surgeText(a.ft));
    box.append(row, el("div", "", a.name));
  }
  if (here.surge.length) box.append(el("div", "pmeta", SURGE_SAYS));
  return box;
}

function coastOpen(ev, latlng) {
  L.popup({ maxWidth: 320 }).setLatLng(latlng).setContent(coastPopup(ev, latlng)).openOn(map);
}

const WIND_SAYS = "The farthest this wind reaches in each quarter of the storm, at the advisory's hour: " +
  "not every place inside has it.";

// A wind field's own wind, exact and not to the nearest five: 34 knots
// is 39 mph, the least a tropical storm has.
function fieldWind(kt) {
  const km = settings && settings.units === "km";
  return Math.round(kt * (km ? 1.852 : 1.15078)) + (km ? " km/h" : " mph");
}

// How far it reaches, as the advisory writes it: 70 nautical miles is
// "80 miles", to the nearest five.
function fieldReach(nm) {
  const km = settings && settings.units === "km";
  return Math.round(nm * (km ? 1.852 : 1.15078) / 5) * 5 + (km ? " km" : " miles");
}

function windPopup(ev, w) {
  const box = el("div");
  box.append(el("div", "ptitle", ev.title.split(",")[0]));
  box.append(el("div", "", "Winds of " + fieldWind(w.kt) + " or more" +
    (w.kt >= 64 ? " (hurricane force)" : w.kt < 50 ? " (tropical-storm force)" : "") +
    ", out to " + fieldReach(w.nm) + " from the center"));
  box.append(el("div", "pmeta", WIND_SAYS));
  return box;
}

// The Hurricane Center's potential storm surge flooding map, for a storm
// that has one (ev.track.floodmap): where the surge could put water on
// dry ground, block by block. It is tiles this unit asks of NOAA's map
// service (sitrep/surgemap.py), asked for only at the zooms where it can
// be read, 8 and in, and only inside the box of the storm's own coast,
// so nothing is asked for until a display zooms in on that coast. While
// it is in sight its key is on the map, and the rough shapes that stand
// for the surge from far off, the bays and the warning's shading, are
// outlines only, so they do not cover the thing they were standing for.
const floodMaps = new Map();    // key -> its tile layer
let surgeInfo = null;           // /api/surgemap: the zooms, the key, what it means
let surgeAsked = 0;

function floodBounds(tr) {
  const pts = [];
  for (const a of tr.surge || []) pts.push(...(a.line || []), ...[].concat(...(a.rings || [])));
  for (const f of tr.flood || []) pts.push(...[].concat(...f.rings));
  return pts.length ? L.latLngBounds(pts).pad(0.15) : null;
}

function drawFloodMaps() {
  const keep = new Set();
  // Asked for when the first storm with a map is seen, and again a
  // minute after an ask that failed.
  if (!surgeInfo && Date.now() - surgeAsked > 60000 && picture.events.some((e) => e.track && e.track.floodmap)) {
    surgeAsk();
    return;
  }
  for (const ev of picture.events) {
    const fm = ev.track && ev.track.floodmap;
    if (!fm || !surgeInfo || !surgeInfo.available || !shown(ev)) continue;
    const look = fm.bin + ":" + fm.adv + ":" + fm.issued;
    let layer = floodMaps.get(ev.key);
    if (!layer || layer.sitrepLook !== look) {
      if (layer) layer.remove();
      const box = floodBounds(ev.track);
      layer = L.tileLayer("api/surgemap/" + fm.bin + "/{z}/{x}/{y}.png?a=" + encodeURIComponent(look), {
        pane: "surgemap", opacity: 0.75, minZoom: surgeInfo.min_zoom, maxNativeZoom: surgeInfo.max_zoom,
        maxZoom: 19, bounds: box || undefined, interactive: false,
        attribution: "Surge flooding: NOAA/NWS National Hurricane Center",
      });
      layer.sitrepLook = look;
      layer.sitrepBox = box;
      layer.addTo(map);
      floodMaps.set(ev.key, layer);
    }
    keep.add(ev.key);
  }
  for (const [key, layer] of floodMaps) {
    if (!keep.has(key)) {
      layer.remove();
      floodMaps.delete(key);
    }
  }
  floodKey();
}

// Whether a flooding map is in sight: drawn, at a zoom it is asked for, on this part of the map.
function floodSeen() {
  if (!surgeInfo || map.getZoom() < surgeInfo.min_zoom) return false;
  for (const layer of floodMaps.values()) {
    if (!layer.sitrepBox || layer.sitrepBox.intersects(map.getBounds())) return true;
  }
  return false;
}

function floodKey() {
  let box = document.getElementById("surgekey");
  const seen = floodSeen();
  if (seen && !box) {
    box = L.DomUtil.create("div", "surgekey", map.getContainer());
    box.id = "surgekey";
    box.append(el("b", "", "Potential storm surge flooding"));
    for (const k of surgeInfo.key) {
      const row = el("div", "sk");
      const sw = el("i");
      sw.style.background = k.color;
      row.append(sw, k.label);
      box.append(row);
    }
    box.append(el("div", "sk-say", surgeInfo.says));
  }
  if (box) box.hidden = !seen;
  hazardKeyPlace();
  // The far-off stand-ins give way to the map itself.
  for (const g of tracks.values()) {
    g.eachLayer((l) => {
      if (l.options.sitrepBay) l.setStyle({ fillOpacity: seen ? 0 : l.options.sitrepFill });
      // The warning's shading goes altogether, and is still there to touch.
      if (l.options.sitrepFlood) l.setStyle({ fillOpacity: seen ? 0 : l.options.sitrepFill, opacity: seen ? 0 : 0.9 });
    });
  }
}

async function surgeAsk() {
  surgeAsked = Date.now();
  try {
    surgeInfo = await (await fetch("api/surgemap", { cache: "no-store" })).json();
  } catch (e) { surgeInfo = null; }
  if (picture) drawFloodMaps();
}

// A forecast point's wind field, from the Hurricane Center's radii for
// it: how far each wind reaches to the northeast, southeast, southwest
// and northwest, a quarter circle each, as the forecast advisory's table
// has them. It is drawn only while the point's popup is open: eight of
// them at once, each hundreds of miles across, would bury the map, and
// each is true only if the center is where its point is.
function radiiRing(p, nm) {
  const R = 3440.065, rad = Math.PI / 180;
  const la = p.lat * rad, out = [];
  for (let q = 0; q < 4; q++) {
    if (!nm[q]) { out.push([p.lat, p.lon]); continue; }
    const d = nm[q] / R;
    for (let b = q * 90; b <= q * 90 + 90; b += 6) {
      const lat = Math.asin(Math.sin(la) * Math.cos(d) + Math.cos(la) * Math.sin(d) * Math.cos(b * rad));
      const lon = p.lon * rad + Math.atan2(Math.sin(b * rad) * Math.sin(d) * Math.cos(la),
        Math.cos(d) - Math.sin(la) * Math.sin(lat));
      out.push([lat / rad, lon / rad]);
    }
  }
  return out;
}

function radiiField(p) {
  const g = L.featureGroup();
  for (const r of p.radii || []) {        // widest first
    const c = sevColor(r.kt >= 64 ? 4 : r.kt >= 50 ? 3 : 2);
    L.polygon(radiiRing(p, r.nm), {
      pane: "areas", color: c, weight: 1.5, opacity: 0.9, dashArray: "4 4", fillColor: c, fillOpacity: 0.18,
      interactive: false, sitrepRadii: r.kt,
    }).addTo(g);
  }
  return g;
}

function drawTracks() {
  const keep = new Set();
  for (const ev of picture.events) {
    if (!ev.track || ev.lat === null || !shown(ev)) continue;
    const at = ev.mark || [ev.lat, ev.lon];
    const look = ev.severity + ":" + (settings && settings.units) + ":" + at + ":" + JSON.stringify(ev.track);
    let g = tracks.get(ev.key);
    if (!g || g.sitrepLook !== look) {
      if (g) g.remove();
      g = L.featureGroup();
      const color = sevColor(ev.severity);
      for (const ring of ev.track.cone || []) {
        L.polygon(ring, {
          pane: "areas", color: color, weight: 1.5, opacity: 0.8, dashArray: "6 5",
          fillColor: color, fillOpacity: 0.1,
        }).bindPopup(() => conePopup(ev), { maxWidth: 320 }).addTo(g);
      }
      for (const ring of ev.track.swath || []) {
        L.polygon(ring, {
          pane: "areas", color: color, weight: 1.5, opacity: 0.8, dashArray: "2 5",
          fillColor: color, fillOpacity: 0.1, sitrepSwath: true,
        }).bindPopup(() => swathPopup(ev), { maxWidth: 320 }).addTo(g);
      }
      for (const w of ev.track.wind || []) {      // widest first, each stronger one over it
        const c = sevColor(w.kt >= 64 ? 4 : w.kt >= 50 ? 3 : 2);
        L.polygon(w.ring, {
          pane: "areas", color: c, weight: 1, opacity: 0.9, fillColor: c, fillOpacity: 0.3,
        }).bindPopup(() => windPopup(ev, w), { maxWidth: 300 }).addTo(g);
      }
      const touch = (layer) => layer.on("click", (e) => { L.DomEvent.stop(e); coastOpen(ev, e.latlng); }).addTo(g);
      // The surge's watch, then its warning: the land at risk, under the rest.
      for (const f of (ev.track.flood || []).slice().reverse()) {
        if (!FLOOD_LOOK[f.what]) continue;
        const c = FLOOD_LOOK[f.what].color;
        touch(L.polygon(f.rings.map((r) => [r]), {      // each an outline of its own, not a hole in the first
          pane: "areas", color: c, weight: 1, opacity: 0.9, fillColor: c, fillOpacity: 0.5, sitrepFlood: f.what,
          sitrepFill: 0.5,
        }));
      }
      // The watches and warnings: the wide bands, then the narrow over them.
      const warn = (ev.track.warn || []).filter((w) => WARN_LOOK[w.what]);
      warn.sort((a, b) => WARN_LOOK[a.what].order - WARN_LOOK[b.what].order);
      for (const w of warn) {
        const look = WARN_LOOK[w.what];
        touch(L.polyline(w.line, {
          pane: "areas", color: look.color, weight: look.weight, opacity: look.opacity, lineCap: "butt", sitrepWarn: w.what,
        }));
      }
      // The surge over them, the lowest first, so the highest water is on
      // top where two meet.
      for (const a of (ev.track.surge || []).slice().reverse()) {
        const c = surgeColor(a.ft);
        for (const ring of a.rings || []) {
          touch(L.polygon(ring, {
            pane: "areas", color: c, weight: 2, opacity: 0.95, fillColor: c, fillOpacity: 0.45,
            sitrepBay: true, sitrepFill: 0.45,
          }));
        }
        if (a.line) {
          L.polyline(a.line, { pane: "areas", color: "#000", weight: 6, opacity: 0.9, lineCap: "butt", interactive: false }).addTo(g);
          touch(L.polyline(a.line, { pane: "areas", color: c, weight: 4, opacity: 1, lineCap: "butt", sitrepSurge: true }));
        }
      }
      const fix = ev.track.fix;
      if (fix && typeof fix.lat === "number") {
        L.polyline([at, [fix.lat, fix.lon]], {
          pane: "areas", color: "#fff", weight: 1.5, opacity: 0.9, dashArray: "3 4", interactive: false,
        }).addTo(g);
        L.circleMarker([fix.lat, fix.lon], {
          pane: "areas", radius: 6, color: "#fff", weight: 2.5, opacity: 1, fillColor: color, fillOpacity: 0.9,
          sitrepFix: true,
        }).bindPopup(() => fixPopup(ev, fix), { maxWidth: 300 }).addTo(g);
      }
      // What a detail card flies to: the forecast, without the past track.
      const ahead = g.getBounds();
      const past = ev.track.past || [];
      if (past.length) {
        L.polyline(past.map((p) => [p.lat, p.lon]).concat([at]), {
          pane: "areas", color: color, weight: 1.5, opacity: 0.6, interactive: false, sitrepPast: "line",
        }).addTo(g);
        for (const p of past) {
          const c = sevColor(typeof p.kt !== "number" ? 2 : p.kt >= 64 ? 4 : p.kt >= 34 ? 3 : 2);
          L.circleMarker([p.lat, p.lon], {
            pane: "areas", radius: 3.5, color: c, weight: 1.5, opacity: 0.95, fillColor: c,
            fillOpacity: p.post ? 0 : 0.95, sitrepPast: "dot",
          }).bindPopup(() => pastPopup(ev, p), { maxWidth: 300 }).addTo(g);
        }
      }
      const pts = ev.track.points || [];
      if (pts.length) {
        L.polyline([at].concat(pts.map((p) => [p.lat, p.lon])), {
          pane: "areas", color: color, weight: 2.5, opacity: 0.9, interactive: false,
        }).addTo(g);
      }
      for (const p of pts) {
        const st = trackStrength(p);
        const b = el("span", "sev" + (st ? st.sev : ev.severity) + (p.post ? " post" : ""), st ? st.letter : "");
        b.title = "In " + p.h + " hours" + (st ? ": " + windText(p.kt) + ", " + st.says : "");
        const m = L.marker([p.lat, p.lon], {
          icon: L.divIcon({ html: b, className: "trkpt", iconSize: null, popupAnchor: [0, -8] }),
          keyboard: false, zIndexOffset: -500,     // under every event's own marker
        }).bindPopup(() => trackPopup(ev, p), { maxWidth: 300 }).addTo(g);
        const clear = () => { if (m.sitrepField) { m.sitrepField.remove(); m.sitrepField = null; } };
        m.on("popupopen", (e) => {
          clear();
          if (!p.radii || !p.radii.length) return;
          m.sitrepField = radiiField(p).addTo(map);
          // The popup is lifted to the field's northern edge, as far as
          // 150 pixels, so that it does not cover what it speaks of.
          const top = Math.max(p.radii[0].nm[0], p.radii[0].nm[3]) / 60;
          const up = map.latLngToLayerPoint([p.lat, p.lon]).y - map.latLngToLayerPoint([p.lat + top, p.lon]).y;
          e.popup.options.offset = [0, 7 - Math.min(150, Math.round(up))];
          e.popup.update();
        });
        m.on("popupclose remove", clear);
      }
      if (past.length) {
        const fore = pts.length ? ahead.extend(L.latLngBounds([at].concat(pts.map((p) => [p.lat, p.lon])))) : ahead;
        if (fore.isValid()) g.getBounds = () => L.latLngBounds(fore.getSouthWest(), fore.getNorthEast());
      }
      g.sitrepLook = look;
      g.addTo(map);
      tracks.set(ev.key, g);
    }
    keep.add(ev.key);
  }
  for (const [key, g] of tracks) {
    if (!keep.has(key)) {
      g.remove();
      tracks.delete(key);
    }
  }
  drawFloodMaps();
}

// --- the list ---

function drawList() {
  const counts = { all: 0, local: 0, regional: 0, national: 0, global: 0, radio: 0 };
  for (const ev of picture.events) {
    if (setAside(ev)) continue;
    counts.all += 1;
    for (const t of RINGS) if (within(ev, t)) counts[t] += 1;     // what each ring's tab shows
    if (isRadio(ev) || ev.pinned) counts.radio += 1;     // what the Radio tab shows
  }
  for (const b of document.querySelectorAll("#tiers button")) {
    b.querySelector("b").textContent = counts[b.dataset.tier];
    b.classList.toggle("on", b.dataset.tier === tier);
  }
  const list = document.getElementById("list");
  const items = [];
  // Local events severe and up, or moderate hazards, are pinned at the top, newest first.
  // Below them, newest first, as a log reads: a P25 talkgroup's entry goes
  // back to the top with each call, and an alert in between takes its place.
  // On a wide screen the pinned have a row of their own under the map
  // (drawPins), and the list is the timeline alone.
  const evs = picture.events.filter((e) => listed(e) && !(RAIL.matches && e.pinned)).sort((a, b) =>
    pinned(b) - pinned(a) || b.time - a.time || b.severity - a.severity);
  for (const ev of evs) {
    const li = el("li");
    li.dataset.key = ev.key;
    if (ev.key === selected) li.classList.add("sel");
    li.append(el("span", "stripe sev" + ev.severity));
    const title = el("div", "title", ev.title);
    if (ev.color) title.style.color = ev.color;     // OP25's Smart Color for the talkgroup; GDACS's alert level
    if (levelSay(ev)) title.title = levelSay(ev);
    li.append(title);
    const meta = el("div", "meta");
    meta.append(badge(ev));
    if (ev.new) meta.append(el("span", "badge new", "new"));
    if (pinned(ev)) meta.append(el("span", "badge pin", ev.followed ? "followed" : "pinned"));
    nearBadges(ev, meta);
    meta.append(el("span", "", ev.tier));
    if (ev.distance_km !== null) meta.append(el("span", "", distance(ev.distance_km) + " " + ev.compass));
    meta.append(el("span", "", ago(ev.time)));
    meta.append(el("span", "", ev.source));
    if (ev.lat === null) meta.append(el("span", "", "not on map"));
    if (ev.relayed_by && ev.relayed_by.length) {
      meta.append(el("span", "", "relayed by " + ev.relayed_by.join(", ")));
    }
    li.append(meta);
    // A pinned alert says what it is about, in the NWS's words, and not only
    // its name and counties: "Special Weather Statement" alone said nothing
    // of the statement's significance (Scott, 2026-12-09).
    if (pinned(ev) && ev.summary) li.append(el("div", "gist", ev.summary));
    if (ev.place) li.append(el("div", "place", ev.place));
    li.addEventListener("click", () => select(ev.key, true));
    items.push(li);
  }
  list.replaceChildren(...items);
  // On a wide screen a ring's warnings are on the bar and not in the
  // list: an empty list says so, and does not say there is nothing.
  const onBar = RAIL.matches ? picture.events.filter((e) => e.pinned && listed(e)).length : 0;
  const empty = document.getElementById("empty");
  empty.textContent = onBar ? (onBar === 1 ? "The one alert here is" : "The " + onBar + " alerts here are") +
    " on the bar under the map." : "Nothing in this tier right now.";
  empty.hidden = items.length > 0;
  asideDraw();
  drawPins();
}

// The line over the list while far weather is set aside, or shown again.
function asideDraw() {
  const box = document.getElementById("aside");
  const under = areaUnder();
  box.hidden = !under.length || !aside.n;
  if (box.hidden) return;
  // The one named: the worst, a warning before a watch, then the nearest.
  const warn = (e) => (/\bwarning\b/i.test(e.title || "") ? 1 : 0);
  const worst = under.slice().sort((a, b) => b.severity - a.severity || warn(b) - warn(a) ||
    (a.distance_km || 0) - (b.distance_km || 0))[0];
  const n = aside.n === 1 ? "1 weather alert" : aside.n + " weather alerts";
  box.querySelector("span").textContent = "Your area is under a " + worst.title.split(",")[0] +
    (under.length > 1 ? " and " + (under.length - 1) + " more" : "") + ". " +
    (aside.show ? n + " farther off " + (aside.n === 1 ? "is" : "are") + " shown."
      : n + " farther off " + (aside.n === 1 ? "is" : "are") + " set aside.");
  box.querySelector("button").textContent = aside.show ? "Set aside" : "Show";
}

function asideToggle() {
  aside.show = !aside.show;
  drawMarkers();
  drawList();
}

// --- the pinned warnings, in the bar under the map on a wide screen ---
// Scott, 2026-12-12: "it might be useful to move the pinned warnings down
// there to help the feed stay clean and clear of clutter." The pinned last
// for hours and the list is what just happened: on the demo three of them
// held the top half of the panel above the first radio call. On a screen
// the bar under the map is given to (RAIL) they leave the list for the
// bar, on every tab, worst first. Narrower, with no bar, they stay at the
// top of the list.
//
// Then: "splitting that row with the meters on it into 3 fields, with the
// meters in the center one and the standing alerts flanking it on both
// sides." So the bar is three fields: the meters in the middle, as wide as
// they need, and the warnings either side, two short cards stacked in
// each, so the bar keeps its height. The worst two are the top of either
// side. On the OP25 Pi's kiosk the meters take 1,036 of its 1,920 px,
// leaving about 410 a side. Where the meters leave less than PIN.side a
// side (a calibration card beside them, the SongBird needles too), the
// warnings stand above the meters instead, in two halves of a row.
//
// A card touched is an entry touched. More than the fields hold: the last
// is "+N more", which shows them all, the bar growing to hold them, until
// "Fewer".
const PIN = { all: false, sig: "", count: 0, side: 260, min: 280, gap: 8, stacked: 2 };

// --- following an event ---
// Scott, 2026-12-18, of a magnitude 7 east of Hokkaido that was in the list
// and nowhere else: "significant enough to follow, to me. I see no
// mechanism to add those or remove those." The unit keeps in sight, with
// what is near (ev.pin "near"): the world's worst by themselves ("world":
// an extreme earthquake, volcano or disaster, a tsunami Warning, Advisory
// or Threat), and anything somebody followed ("followed"), which stays a
// week even after its feed drops it (ev.held). Follow is in an event's
// popup; the x on a card stops following, or takes one of the world's
// worst off. A warning for the station's own rings has neither: it leaves
// when it ends. What is followed is the unit's, the same on every display
// (sitrep/follow.py).
function followSet(key, on) {
  return fetch("api/follow", { method: "POST", headers: { "Content-Type": "application/json" },
                               body: JSON.stringify({ key, on }) })
    .then(() => poll()).catch(() => {});
}

// The popup's button for it, or null: the radio is not a thing to follow,
// and what is near is kept already.
function followButton(ev) {
  if (isRadio(ev) || ev.lat === null) return null;
  let text, on, title;
  if (ev.followed) {
    [text, on, title] = ["Stop following", false, "Take it off the bar under the map"];
  } else if (ev.pin === "world") {
    [text, on, title] = ["Take off the bar", false, "One of the world's worst, kept in sight by itself. Follow puts it back."];
  } else if (!ev.pinned) {
    [text, on, title] = ["Follow", true, "Keep it in sight on the bar under the map for a week, on every display, " +
                                         "even after its feed drops it"];
  } else return null;
  const b = el("button", "rep follow", text);
  b.type = "button";
  b.title = title;
  b.addEventListener("click", () => {
    map.closePopup();
    const open = DETAIL.key === ev.key;
    followSet(ev.key, on).then(() => { if (open && DETAIL.key === ev.key) detailOpen(ev.key); });
  });
  return b;
}

function pinCard(ev) {
  const b = el("button", "pin" + (ev.key === selected ? " sel" : ""));
  b.type = "button";
  b.dataset.key = ev.key;
  const meta = el("span", "meta");
  meta.append(badge(ev));
  if (ev.new) meta.append(el("span", "badge new", "new"));
  nearBadges(ev, meta);
  if (ev.distance_km !== null) meta.append(el("span", "", distance(ev.distance_km) + " " + ev.compass));
  meta.append(el("span", "", ago(ev.time)));
  if (ev.followed) meta.append(el("span", "badge fol", ev.held ? "followed · no longer in its feed" : "followed"));
  const gist = ev.summary || ev.place;
  if (gist) meta.append(el("span", "gist", gist));
  if (ev.followed || ev.pin === "world") {
    // Not a button inside a button: a span that takes the touch.
    const x = el("span", "unpin", "\u2715");
    x.setAttribute("role", "button");
    x.setAttribute("aria-label", ev.followed ? "Stop following" : "Take off the bar");
    x.title = ev.followed ? "Stop following" : "Take it off the bar. Follow, in its popup, puts it back.";
    x.addEventListener("click", (e) => { e.stopPropagation(); followSet(ev.key, false); });
    meta.append(x);
  }
  b.append(el("span", "stripe sev" + ev.severity), el("span", "title", ev.title), meta);
  b.title = [ev.title, ev.summary, ev.place, ev.source].filter(Boolean).join("\n");
  b.addEventListener("click", () => detailOpen(ev.key));
  return b;
}

// --- an alert's detail card ---
// Scott, 2026-12-18: "when one clicks on an active alert's flag, that
// should open the map to that region with the alert shown and a detailed
// card informing users of the event's details (depth, duration, wind
// speeds, or other pertinent information by alert type)." A card on the
// bar touched: the map flies to the alert, to the whole of its area when
// it has one, and a card opens on the map's left with what its source
// gave of it, by its kind (the server's Event.details, asked for then:
// /api/detail): an earthquake's magnitude, depth, shaking and PAGER; a
// weather alert's start and end, its what, where, when and impacts, its
// gusts and hail, and what to do; a tsunami bulletin's level, evaluation
// and forecast; a disaster's size and how long it has run. Under them the
// event's own buttons, as its popup has. Details, in any event's popup,
// opens the same card. It closes by its x, by Escape, by another being
// opened, and when the Monitor shows an alert of its own.
const DETAIL = { key: null, width: 380, seq: 0 };

function whenText(t) {
  return new Date(t * 1000).toLocaleString([], { weekday: "short", month: "short", day: "numeric",
                                                hour: "numeric", minute: "2-digit", timeZoneName: "short" });
}

function detailBox() {
  let box = document.getElementById("detail");
  if (!box) {
    box = L.DomUtil.create("div", "detail", map.getContainer());
    box.id = "detail";
    box.hidden = true;
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "The alert's details");
    L.DomEvent.disableClickPropagation(box);
    L.DomEvent.disableScrollPropagation(box);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && DETAIL.key) detailClose(); });
  }
  return box;
}

function detailClose() {
  DETAIL.key = null;
  const box = document.getElementById("detail");
  if (box) box.hidden = true;
  quakeSync();
}

function detailRow(label, text) {
  const row = el("div", "d-row");
  row.append(el("span", "d-label", label), el("span", "d-text", text));
  return row;
}

function detailDraw(ev, rows, note) {
  const box = detailBox();
  box.replaceChildren();
  const head = el("div", "d-head");
  const x = el("button", "d-close", "\u2715");
  x.type = "button";
  x.title = "Close";
  x.setAttribute("aria-label", "Close the details");
  x.addEventListener("click", detailClose);
  head.append(el("span", "stripe sev" + ev.severity), el("span", "d-title", ev.title), x);
  const meta = el("div", "d-meta");
  meta.append(badge(ev), " " + ev.source + " \u00b7 " + ago(ev.time));
  if (ev.distance_km !== null) meta.append(" \u00b7 " + distance(ev.distance_km) + " " + ev.compass);
  if (ev.followed) meta.append(" ", el("span", "badge fol", ev.held ? "followed \u00b7 no longer in its feed" : "followed"));
  const body = el("div", "d-body");
  if (ev.place) body.append(detailRow("Place", ev.place.length > 400 ? ev.place.slice(0, 399) + "\u2026" : ev.place));
  for (const r of rows || []) {
    const row = detailRow(r.label, typeof r.time === "number" ? whenText(r.time) : String(r.text || ""));
    // A row may link to its source's own page for it: an https address only.
    if (typeof r.url === "string" && /^https:\/\//.test(r.url)) {
      const a = el("a", "", row.lastChild.textContent);
      a.href = r.url;
      a.target = "_blank";
      a.rel = "noopener";
      row.lastChild.replaceChildren(a);
    }
    body.append(row);
  }
  const fig = figureText(ev);
  const figLabel = { gust: "Gusts up to", snow: "Snow", hail: "Hail up to", chill: "Wind chill", low: "Low", heat: "Heat index" };
  if (fig && !(rows || []).some((r) => /gust|hail/i.test(r.label))) body.append(detailRow(figLabel[ev.figure.what] || "Forecast", fig));
  if (!(rows || []).length && ev.summary) body.append(detailRow("Summary", ev.summary));
  if (ev.expires && !(rows || []).some((r) => /^(Ends|Expires)$/.test(r.label)) && ev.source !== "usgs") {
    body.append(detailRow("Shown until", whenText(ev.expires)));
  }
  if (note) body.append(el("div", "d-note", note));
  const acts = el("div", "d-acts");
  const f = followButton(ev);
  if (f) acts.append(f);
  if (ev.url && /^https?:\/\//.test(ev.url) && !KIOSK) {
    const a = el("a", "", "Source");
    a.href = ev.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    acts.append(a);
  }
  if (ev.source === "manual" && incidentInfo.can_enter) {
    const e = el("button", "rep", "Edit incident\u2026");
    e.type = "button";
    e.addEventListener("click", () => openIncident(ev.key.split(":")[1]));
    acts.append(e);
  }
  if (reportStatus.can_send) {
    const b = el("button", "rep", reportStatus.sent_keys.includes(ev.key) ? "Reported \u00b7 again\u2026" : "Report on GhostNet\u2026");
    b.type = "button";
    b.addEventListener("click", () => openReport(ev));
    acts.append(b);
  }
  box.append(head, meta, body, acts);
  box.hidden = false;
}

async function detailOpen(key) {
  const ev = picture && picture.events.find((e) => e.key === key);
  if (!ev) return;
  DETAIL.key = key;
  const seq = ++DETAIL.seq;
  select(key, true, false, true);
  detailDraw(ev, null, "Asking the unit for the details\u2026");
  let rows = [], note = "";
  try {
    const r = await fetch("api/detail?key=" + encodeURIComponent(key), { cache: "no-store" });
    const j = await r.json();
    if (j.ok) rows = j.details || [];
    else note = j.reason || "";
  } catch (e) {
    note = "The unit did not answer with the details.";
  }
  if (seq !== DETAIL.seq || DETAIL.key !== key) return;     // closed, or another opened, meanwhile
  detailDraw(picture.events.find((e) => e.key === key) || ev, rows, note);
  quakeSync();
}

function drawPins() {
  const rail = document.getElementById("rail");
  const left = document.getElementById("pins-l"), right = document.getElementById("pins-r");
  const evs = RAIL.matches
    // What is near the station first, then the world's and the followed;
    // within each the worst first, then the newest.
    ? picture.events.filter((e) => e.pinned).sort((a, b) => (b.pin === "near") - (a.pin === "near") ||
                                                          b.severity - a.severity || b.time - a.time)
    : [];
  if (!evs.length) PIN.all = false;
  if (PIN.count !== evs.length) {
    const was = PIN.count;
    PIN.count = evs.length;
    if (!was !== !evs.length) railFit();
  }
  left.hidden = right.hidden = !evs.length;
  if (!evs.length) {
    PIN.sig = "";
    left.replaceChildren();
    right.replaceChildren();
    return;
  }
  // Flanking or above, by the room the meters leave: measured with the
  // meters in the middle, where their field is as wide as they need.
  const box = document.getElementById("rxmeter");
  const meters = box.parentElement === rail && !box.hidden && !box.classList.contains("empty");
  const room = [rail.clientWidth, meters, box.querySelectorAll(".meter").length,
                box.querySelector(".rx-cal").hidden, box.querySelector(".rx-js8").hidden].join(",");
  let above = rail.classList.contains("above");
  if (room !== PIN.room) {
    PIN.room = room;
    rail.classList.remove("above");
    const middle = meters ? box.getBoundingClientRect().width : 0;
    above = (rail.clientWidth - middle) / 2 < PIN.side;
    rail.classList.toggle("above", above);
    map.invalidateSize();       // the bar's height may have changed under the map
  }
  // How many the fields hold: two stacked a side, or above the meters as
  // many across each half as fit at PIN.min.
  const half = above ? Math.max(1, Math.floor((left.clientWidth - 28 + PIN.gap) / (PIN.min + PIN.gap))) : PIN.stacked;
  const fit = 2 * half;
  const many = evs.length > fit;
  const showing = PIN.all || !many ? evs : evs.slice(0, fit - 1);
  const sig = [room, above, fit, PIN.all, selected, evs.length,
               ...showing.map((e) => e.key + "|" + ago(e.time) + "|" + e.new + "|" + e.pin + e.followed + e.held)].join("~");
  if (sig === PIN.sig) return;
  PIN.sig = sig;
  const cards = showing.map(pinCard);
  if (many) {
    const more = el("button", "more", PIN.all ? "Fewer" : "+" + (evs.length - showing.length) + " more");
    more.type = "button";
    more.title = PIN.all ? "Back to the fields' size" : "Show every pinned warning";
    more.addEventListener("click", () => {
      PIN.all = !PIN.all;
      drawPins();
      map.invalidateSize();     // the bar's height changed under the map
    });
    cards.push(more);
  }
  // Beside the meters the worst two head either side, the next two under
  // them: left, right, left, right. Above them a row reads left to right.
  let l, r;
  if (above) {
    const n = Math.ceil(cards.length / 2);
    l = cards.slice(0, n);
    r = cards.slice(n);
  } else {
    l = cards.filter((_, i) => i % 2 === 0);
    r = cards.filter((_, i) => i % 2 === 1);
  }
  left.replaceChildren(...l);
  right.replaceChildren(...r);
}

// `clicked`: from a click on its shading, where the popup opens by itself.
function select(key, fly, clicked, quiet) {
  selected = key;
  // The feed panel goes to the feed of what is shown (feedFollow). On a
  // feed's world map the whole world stays in view.
  const shownEv = key && picture ? picture.events.find((e) => e.key === key) : null;
  if (shownEv) {
    feedFollow(shownEv);
    if (feedWorld()) fly = false;
  }
  drawMarkers();
  for (const li of document.querySelectorAll("#list li")) {
    li.classList.toggle("sel", li.dataset.key === key);
    if (li.dataset.key === key && !fly) li.scrollIntoView({ block: "nearest" });
  }
  for (const b of document.querySelectorAll("#rail .pin")) b.classList.toggle("sel", b.dataset.key === key);
  const m = markers.get(key);
  const p = areas.get(key) || tracks.get(key);    // a storm: the whole of its forecast
  if (quiet) {
    // For the detail card: the whole of the alert's area on the map, room
    // left for the card, and no popup, which the card stands in for.
    map.closePopup();
    if (p) map.flyToBounds(p.getBounds(), { maxZoom: 8, duration: 0.8, paddingTopLeft: [DETAIL.width + 40, 40], paddingBottomRight: [40, 40] });
    else if (m) map.flyTo(m.getLatLng(), Math.max(map.getZoom(), 6), { duration: 0.8 });
  } else if (m) {
    if (fly) map.flyTo(m.getLatLng(), Math.max(map.getZoom(), 6), { duration: 0.8 });
    m.openPopup();
  } else if (p && !clicked) {
    // An alert shown by its shading alone: its popup at the middle of its counties.
    if (fly) map.flyToBounds(p.getBounds(), { maxZoom: Math.max(map.getZoom(), 6), duration: 0.8 });
    p.openPopup(p.sitrepMark);
  }
  quakeSync();
}

// --- touch screens and the kiosk ---

function wireTouch() {
  if (KIOSK) {
    const exit = document.getElementById("exit");
    exit.hidden = false;
    exit.addEventListener("click", async () => {
      // At the unit's own screen Exit shuts SITREP down, and SongBird with
      // it when SITREP runs it here (Scott, 2026-12-19). On any other
      // screen it closes this window and the unit carries on.
      if (settings && settings.at_unit) {
        if (!confirm("Shut SITREP down? Its monitoring and its radio stop on this unit until SITREP is opened again.")) return;
        try {
          await fetch("api/exit", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        } catch (e) { /* already gone, or going: the window closes all the same */ }
      }
      window.close();
      // Still here: a window the launcher did not open cannot close itself.
      setTimeout(() => showTip("This window was not opened by launch.sh, so it cannot close itself."), 400);
    });
    // A long press on a touch screen opens the browser's menu, which has
    // nothing in it for a display.
    document.addEventListener("contextmenu", (e) => e.preventDefault());
  }
  if (TOUCH) {
    // A tap on a source chip says what a mouse would read in its tooltip:
    // live or not, the error, its events. A radio chip still opens the
    // Radio tab, where its receiver is shown.
    document.getElementById("sources").addEventListener("click", (e) => {
      const chip = e.target.closest(".src");
      // On a wide screen the feed panel the chip opens says it instead.
      if (chip && !RAIL.matches && !chip.classList.contains("radio") && chip.title) showTip(chip.textContent + ": " + chip.title);
    });
  }
  document.getElementById("tip").addEventListener("click", () => { document.getElementById("tip").hidden = true; });
}

let tipTimer = null;
function showTip(text) {
  const tip = document.getElementById("tip");
  tip.textContent = text;
  tip.hidden = false;
  clearTimeout(tipTimer);
  tipTimer = setTimeout(() => { tip.hidden = true; }, 8000);
}

// --- the remote monitor ---

// For a display nobody is watching closely (Scott, 2026-12-09): with the
// Monitor switch on, an alert that arrives off the map is shown - the map
// flies to it, its popup opens and its row is chosen - for 20 seconds,
// with a soft two-note tone, and then the map goes back to where it was
// left. Several are shown one after another. What counts: severe and
// extreme anywhere, moderate within the Regional ring, incidents entered
// by hand and S2's incidents always; minor and info never, and never the
// radio, whose entries are not places and whose audio says so itself.
// Only what arrives after the page opened: a reload never sets off a round
// of visits for what was already there. Nor does SITREP starting again, or
// the unit rebooting: while SITREP is still cataloging what its sources
// hold (picture.cataloging), what comes in is taken in without a visit,
// and only what arrives after that is news (Scott, 2026-12-10). The
// scan-back: one taken in then whose own time is after SITREP started
// arrived since, and is shown. Anyone touching the display ends
// the visit and leaves the map where it is; the visit is never saved as
// the display's view. The tone and the voice wait their turn behind the
// P25 traffic (chimeWhenClear). Off until a display turns it on;
// ?monitor=on sets it from the address.
const monitor = {
  on: false, seen: null, queue: [], visiting: null, touring: false, home: null,
  timer: null, chimes: 0, sirens: 0, sounded: null, closes: 0, sounds: [], visits: 0, visitMs: 20000, ctx: null, voice: null, spoken: 0,
  wxMs: 10000,          // how long each weather map of a visit is shown, at least
  wx: null,             // the weather maps of the visit under way: { maps, i, timer, family }
  ask: null,            // the question after Ignore: { ev }
  askTimer: null,
  storms: [],           // the storms whose updates are not shown
  back: null,           // the view the map is flying back to after a visit
};
const MONITOR_ALWAYS = ["manual", "s2_cip"];      // incidents entered by hand, S2's incidents

// How far out the Monitor reaches (Scott, 2026-12-17: "a switch, or slider
// with detents for each monitoring level; from global to local", and,
// asked which it sets: "how far out the Monitor reaches"). Four stops, the
// rings the tabs have: at Local it shows only what arrives inside the
// Local ring, at Global anything in the world, which is what it did before
// there was a slider and is where a display starts. Each display keeps its
// own, as it keeps the Monitor's switch. It narrows where an alert may
// be, never how bad it must be. Whatever the stop: an incident entered by
// hand, S2's, and an alert at a place the unit follows, since following a
// place is asking to be told.
const REACH_NAMES = { local: "Local", regional: "Regional", national: "National", global: "Global" };

function reachSay() {
  const name = document.getElementById("reach-name"), say = document.getElementById("reach-say");
  if (!name) return;
  const r = monitor.reach;
  name.textContent = REACH_NAMES[r];
  document.getElementById("monitor-reach").closest(".row").classList.toggle("idle", !monitor.on);
  const km = settings && settings[r + "_km"];      // the Global ring has no edge
  say.textContent = !monitor.on ? "" : km ? "Shows new alerts within " + distance(km) : "Shows new alerts anywhere";
}

function monitorCounts(ev) {
  if (isRadio(ev) || ev.lat === null) return false;
  if (MONITOR_ALWAYS.includes(ev.source)) return true;
  // Far weather waits while the area is under a watch or warning of its
  // own, shown or not: the monitor is for what the map is not on.
  if ((areaUnder().length > 0 || homeTrouble()) && farWeather(ev)) return false;
  if (!within(ev, monitor.reach || "global") && !(ev.near && ev.near.length)) return false;
  // The world's weather warnings (sources/wmo.py) are some two hundred
  // severe ones at any hour, each at the middle of its country: visiting
  // every arrival would leave the map no rest. Only the extreme, and
  // those of a place the unit follows (found 2026-12-17, switching them
  // on at RedwoodFalls).
  if (ev.source === "wmo" && !(ev.near && ev.near.length)) return ev.severity >= 4;
  // Near a followed place counts as the station's own country does.
  return ev.severity >= 3 || (ev.severity === 2 && (within(ev, "regional") || (ev.near && ev.near.length > 0)));
}

function inView(bounds, ev) {
  const [lat, lon] = ev.mark || [ev.lat, ev.lon];
  return [0, -360, 360].some((k) => bounds.contains([lat, lon + k]));     // the world's copies to each side
}

// --- a weather alert's maps ---
// Scott, 2026-12-16: "When weather related alerts arrive, (eg 'Tornado',
// 'Severe Thunderstorm', 'Blizzard', etc. ) I'd like the map screen to
// cycle through the pertinent maps before returning to the home page."
// The alert's kind of weather, by the words of its title, names the maps:
// the first rule that fits. The visit shows each in turn over the alert's
// place, monitor.wxMs each or longer, then the map goes back where it was.
// Clouds, temperature and wind are the Dark map's, on a unit that has
// them; the radar is anybody's. A weather alert gets its visit even when
// its place is already on the map, since the maps are what it is for.
const WX_RULES = [
  ["winter", /blizzard|winter storm|winter weather|ice storm|snow|lake effect|freezing|sleet/i,
   ["radar", "wind", "temperature"]],
  ["cold", /wind chill|cold|freeze|frost|heat/i, ["temperature", "wind"]],
  ["tropical", /hurricane|tropical|typhoon|storm surge/i, ["radar", "clouds", "wind"]],
  ["storm", /tornado|thunderstorm|flood|squall|waterspout|special marine/i, ["radar", "clouds"]],
  ["wind", /wind|gale|storm warning|storm watch|hazardous seas|small craft|red flag|fire weather/i,
   ["wind", "radar"]],
];

function wxRule(ev) {
  if (!ev || ev.kind !== "weather") return null;
  return WX_RULES.find((r) => r[1].test(ev.title || "")) || null;
}

function wxMaps(ev) {
  const r = wxRule(ev);
  if (!r) return [];
  return r[2].filter((k) => k === "radar" || (settings.overlays && basemap === "dark"));
}

function wxStop() {
  const wx = monitor.wx;
  if (!wx) return;
  clearInterval(wx.timer);
  monitor.wx = null;
  applyLayers();
  captionDraw();
}

// The maps in turn, `each` ms apiece, from when the alert sounds.
function wxRun(each) {
  const wx = monitor.wx;
  if (!wx) return;
  clearInterval(wx.timer);
  wx.timer = setInterval(() => {
    if (monitor.wx !== wx || wx.i >= wx.maps.length - 1) { clearInterval(wx.timer); return; }
    wx.i += 1;
    applyLayers();
    captionDraw();
  }, each);
}

// --- an earthquake's map ---
// Scott, 2026-12-17, asked which maps an earthquake should have, as a
// weather alert has its radar and wind. While an earthquake is the one
// being shown, by the Monitor's visit or by a touch: the lines of equal
// shaking from the USGS's ShakeMap, colored as the USGS colors them, and a
// caption saying how strong it was at its worst, how many other quakes
// are round it, and whether a tsunami is flagged. The unit asks the USGS
// only then (sitrep/quakes.py, /api/quake).
const quake = { key: null, group: null, info: null };

function quakeWanted() {
  const open = !!(map._popup && map.hasLayer(map._popup));
  const key = monitor.visiting || DETAIL.key || (open ? selected : null);
  const ev = key && picture && picture.events.find((e) => e.key === key);
  return ev && ev.source === "usgs" ? ev : null;
}

function quakeCap() {
  let cap = document.getElementById("quake-cap");
  if (!cap) {
    cap = L.DomUtil.create("div", "quake-cap", map.getContainer());
    cap.id = "quake-cap";
  }
  const info = quake.info;
  cap.hidden = !quake.key || !info;
  if (cap.hidden) return;
  cap.replaceChildren();
  const sh = info.shaking || {};
  const head = el("div", "qc-head");
  head.append(el("b", null, "Shaking"));
  head.append(el("span", null, sh.available
    ? "strongest " + sh.max + (sh.felt ? ", " + sh.felt : "") + " (Mercalli intensity, USGS ShakeMap)"
    : sh.why || "no shaking map"));
  cap.append(head);
  if (sh.available) {
    const key = el("div", "qc-key");
    for (const c of sh.contours) {
      const sw = el("i");
      sw.style.background = c.color;
      const row = el("span", "qk");
      row.append(sw, el("span", null, String(c.mmi)));
      key.append(row);
    }
    cap.append(key);
  }
  const more = [];
  more.push(info.nearby ? info.nearby + (info.nearby === 1 ? " other quake" : " other quakes") + " within " +
            distance(info.nearby_km) + " on the map" : "No other quake within " + distance(info.nearby_km));
  if (info.tsunami) more.push("TSUNAMI FLAG SET: check the tsunami warning centers");
  cap.append(el("div", info.tsunami ? "qc-say qc-tsunami" : "qc-say", more.join(" \u00b7 ")));
}

function quakeStop() {
  if (quake.group) quake.group.remove();
  quake.group = null;
  quake.key = null;
  quake.info = null;
  quakeCap();
}

// Called whenever what is being shown may have changed.
async function quakeSync() {
  const ev = quakeWanted();
  if (!ev) { if (quake.key) quakeStop(); return; }
  if (quake.key === ev.key) return;
  quakeStop();
  quake.key = ev.key;
  let info = null;
  try {
    info = await (await fetch("api/quake?key=" + encodeURIComponent(ev.key), { cache: "no-store" })).json();
  } catch (e) { /* no caption; the popup still says what SITREP knows */ }
  if (quake.key !== ev.key || !info || !info.ok) return;       // another event since, or none
  quake.info = info;
  const sh = info.shaking || {};
  if (sh.available) {
    const g = L.layerGroup();
    for (const c of sh.contours) {
      for (const line of c.lines) {
        // The world's copies to each side, as the markers have them.
        for (const k of [0, -360, 360]) {
          L.polyline(line.map(([lat, lon]) => [lat, lon + k]),
                     { color: c.color, weight: 2, opacity: 0.9, interactive: false }).addTo(g);
        }
      }
    }
    quake.group = g.addTo(map);
  }
  quakeCap();
}

// --- the visit's buttons ---
// Scott, 2026-12-16: "we should add buttons to turn it off (might already
// have that?), and one to ignore a current warning (returns to home screen
// and may be asked to ignore updates for this storm front."
// A bar at the foot of the map while an alert is shown: what it is,
// Ignore, and Monitor off (the Map button's Monitor switch, one touch
// away). Ignore ends the visit; of a weather alert it then asks, for
// MON_ASK_MS, whether this storm's later alerts are to be left out too.
const MON_ASK_MS = 30000;

function monBarDraw() {
  const bar = document.getElementById("mon-bar");
  if (!bar) return;
  bar.replaceChildren();
  const button = (text, title, act) => {
    const b = el("button", null, text);
    b.type = "button";
    b.title = title;
    b.addEventListener("click", act);
    return b;
  };
  const ev = monitor.visiting && picture ? picture.events.find((e) => e.key === monitor.visiting) : null;
  if (ev) {
    const row = el("div", "mb-row mb-visit");
    row.append(el("span", "mb-what", ev.title + (ev.place ? " · " + ev.place : "")),
               button("Ignore", "Stop showing this alert", () => monitorIgnore(ev)),
               button("Monitor off", "Show no alerts this way until Monitor is turned on again, under Map",
                      monitorOff));
    bar.append(row);
  }
  if (monitor.ask) {
    const asked = monitor.ask.ev;
    const row = el("div", "mb-row mb-ask");
    row.append(el("span", "mb-what", "Ignore updates for this storm too? " + asked.title +
                  (asked.place ? ", " + asked.place : "")),
               button("Yes", "Later alerts of this storm are not shown or read aloud for " + STORM_HOURS +
                      " hours; they stay in the list", () => { stormIgnore(asked); monitorAsk(null); }),
               button("No", "Its later alerts are shown as they come", () => monitorAsk(null)));
    bar.append(row);
  }
  bar.hidden = !bar.childNodes.length;
}

function monitorAsk(ev) {
  clearTimeout(monitor.askTimer);
  monitor.ask = ev ? { ev } : null;
  if (ev) monitor.askTimer = setTimeout(() => monitorAsk(null), MON_ASK_MS);
  monBarDraw();
}

// The next alert waiting, or back to where the map was.
function monitorIgnore(ev) {
  if (wxRule(ev)) monitorAsk(ev);
  monitorNext();
}

function monitorOff() {
  monitorAsk(null);
  for (const r of document.querySelectorAll('input[name="mapctl-monitor"]')) {
    r.checked = r.value === "off";
    if (r.checked) r.dispatchEvent(new Event("change", { bubbles: true }));
  }
}

// --- a storm whose updates are not shown ---
// The NWS sends a storm's news as new alerts: the next county, the watch
// become a warning. An ignored storm is a kind of weather (the rule its
// title fits) and where it has been: an alert of that kind that shares a
// county with it, or lies within STORM_KM of an alert of it, is the same
// storm, and adds its own counties and place, so the storm is followed as
// it moves. Such an alert gets no visit, tone or voice; it stays in the
// list and on the map. It ends STORM_HOURS after its last alert, or by
// Stop under Map, where each ignored storm is said. Kept by this display.
const STORM_KEY = "sitrep-storms", STORM_KM = 250, STORM_HOURS = 12;

function kmBetween(a, b, c, d) {
  const rad = Math.PI / 180, x = (d - b) * rad * Math.cos((a + c) / 2 * rad), y = (c - a) * rad;
  return Math.sqrt(x * x + y * y) * 6371;
}

function stormsLoad() {
  try {
    const got = JSON.parse(localStorage.getItem(STORM_KEY) || "[]");
    monitor.storms = Array.isArray(got) ? got.filter((s) => s && s.family && Array.isArray(s.counties) &&
                                                     Array.isArray(s.points) && Number.isFinite(s.until)) : [];
  } catch (e) { monitor.storms = []; }
  stormsDraw();
}

function stormsSave() {
  localStorage.setItem(STORM_KEY, JSON.stringify(monitor.storms));
  stormsDraw();
}

function stormOf(ev) {
  const r = wxRule(ev);
  if (!r) return null;
  const now = Date.now() / 1000;
  return monitor.storms.find((s) => s.until > now && s.family === r[0] &&
    ((ev.counties || []).some((c) => s.counties.includes(c)) ||
     s.points.some((p) => kmBetween(p[0], p[1], ev.lat, ev.lon) <= STORM_KM))) || null;
}

function stormFollow(s, ev) {
  for (const c of ev.counties || []) if (!s.counties.includes(c)) s.counties.push(c);
  if (ev.lat !== null && !s.points.some((p) => p[0] === ev.lat && p[1] === ev.lon)) s.points.push([ev.lat, ev.lon]);
  s.counties = s.counties.slice(-600);
  s.points = s.points.slice(-60);
  s.until = Math.max(s.until, Date.now() / 1000 + STORM_HOURS * 3600);
}

function stormIgnore(ev) {
  const r = wxRule(ev);
  if (!r) return;
  let s = stormOf(ev);
  if (!s) {
    s = { family: r[0], title: ev.title, place: ev.place || "", counties: [], points: [], until: 0 };
    monitor.storms.push(s);
  }
  stormFollow(s, ev);
  monitor.queue = monitor.queue.filter((k) => {
    const e = picture.events.find((x) => x.key === k);
    return !(e && stormOf(e) === s);
  });
  stormsSave();
}

function stormsDraw() {
  const say = document.getElementById("storm-say");
  if (!say) return;
  const now = Date.now() / 1000;
  const live = monitor.storms.filter((s) => s.until > now);
  if (live.length !== monitor.storms.length) {
    monitor.storms = live;
    localStorage.setItem(STORM_KEY, JSON.stringify(live));
  }
  say.replaceChildren();
  for (const s of live) {
    const row = el("div", "storm");
    const until = new Date(s.until * 1000);
    row.append(el("span", null, "Monitor: ignoring updates for the " + s.title + (s.place ? ", " + s.place : "") +
                  ", until " + String(until.getHours()).padStart(2, "0") + ":" +
                  String(until.getMinutes()).padStart(2, "0")));
    const b = el("button", null, "Stop");
    b.type = "button";
    b.title = "Show this storm's alerts again as they come";
    b.addEventListener("click", () => {
      monitor.storms = monitor.storms.filter((x) => x !== s);
      stormsSave();
    });
    row.append(b);
    say.append(row);
  }
}

// Each poll: what is new since the page opened, and worth a visit.
function monitorCheck() {
  const keys = picture.events.map((e) => e.key);
  const cataloging = !!picture.cataloging;
  if (monitor.seen === null && !cataloging) {     // the first picture is what was already there
    monitor.seen = new Set(keys);
    return;
  }
  monitor.seen = monitor.seen || new Set();
  const bounds = monitor.home ? monitor.home.bounds : monitor.back ? monitor.back.bounds : map.getBounds();
  let arrived = picture.events.filter((e) => !monitor.seen.has(e.key));
  if (cataloging) arrived = arrived.filter((e) => e.time >= picture.started_at);
  for (const k of keys) monitor.seen.add(k);
  stormsDraw();
  // An alert the monitor would count, arriving while the feed panel has
  // put itself away: the panel comes back on that alert's feed, its row
  // marked, whether or not the monitor goes on to show it on the map (it
  // is off, or the alert is in view already). A panel somebody is reading
  // is left on what they chose; a visit moves it and puts it back.
  const worth = arrived.filter(monitorCounts).sort((a, b) => b.severity - a.severity);
  const reopen = () => { if (worth.length && feedp.away && !feedp.shut && !monitor.visiting) feedFollow(worth[0]); };
  if (!monitor.on) { reopen(); return; }
  const go = arrived.filter((e) => {
    if (!monitorCounts(e)) return false;
    const s = stormOf(e);
    if (s) { stormFollow(s, e); stormsSave(); return false; }     // an ignored storm's news
    return !inView(bounds, e) || wxMaps(e).length > 0;
  }).sort((a, b) => b.severity - a.severity);
  for (const e of go) if (!monitor.queue.includes(e.key)) monitor.queue.push(e.key);
  if (!monitor.visiting) monitorNext();
  reopen();
  if (!monitor.visiting) {
    monitorSay(cataloging ? "Monitor: SITREP is taking in what its sources hold after starting; " +
                            "new alerts are shown once it has"
      : homeTrouble() && !areaUnder().length ? "Monitor: far weather waits while the roads or the weather near you need the map"
      : "");
  }
}

function monitorNext() {
  clearTimeout(monitor.timer);
  let ev = null;
  while (monitor.queue.length && !ev) {
    const key = monitor.queue.shift();
    ev = picture.events.find((e) => e.key === key) || null;     // gone since it came: skipped
  }
  if (!ev) {
    monitorEnd(true);
    return;
  }
  // The panel goes to the arrival's feed before the view is noted, so a
  // feed's world map is left first and the view gone back to is the
  // person's own. What the panel was on is kept for the way back.
  if (!monitor.home && !monitor.feedWas) monitor.feedWas = { sel: feedp.sel, shut: feedp.shut, away: !!feedp.away };
  feedFollow(ev);
  if (!monitor.home) {
    // A map still on an earlier visit's place, by a touch, is not the
    // person's view: this visit goes back to the one they had.
    monitor.home = monitor.back || (monitor.stray && monitor.stray.view) ||
                   { center: map.getCenter(), zoom: map.getZoom(), bounds: map.getBounds(), selected };
    strayDrop();
    monitor.touring = true;
  }
  monitor.visiting = ev.key;
  monitor.visits += 1;
  if (DETAIL.key) detailClose();
  voiceStop();
  wxStop();
  const maps = wxMaps(ev);
  if (maps.length) {
    monitor.wx = { maps, i: 0, timer: null, family: wxRule(ev)[0] };
    applyLayers();
    captionDraw();
  }
  monBarDraw();
  quakeSync();
  if (settings && settings.voice) {
    monitor.voice = { key: ev.key, buf: null, after: null, src: null, failed: null };
    voiceFetch(monitor.voice);
  }
  select(ev.key, true);
  drawList();
  for (const li of document.querySelectorAll("#list li.sel")) li.scrollIntoView({ block: "nearest" });
  monitorSay("Monitor: showing a new alert for " + Math.round(monitor.visitMs / 1000) + " s" +
             (monitor.queue.length ? ", " + monitor.queue.length + " more after it" : ""));
  // The visit's time runs from its sound, which may wait its turn behind
  // the P25 traffic (chimeWhenClear sets the timer).
  chimeWhenClear(ev.key);
}

// `home`: back to where the map was left; otherwise it stays where it is,
// for the person who touched it.
function monitorEnd(home, keepFeed) {
  clearTimeout(monitor.timer);
  voiceStop();
  wxStop();
  const was = monitor.home;
  const feedWas = keepFeed ? null : monitor.feedWas;      // a person's press chose the panel: it stays
  monitor.feedWas = null;
  monitor.queue = [];
  monitor.visiting = null;
  monitor.home = null;
  monitorSay("");
  monBarDraw();
  quakeSync();
  if (!was) {
    monitor.touring = false;
    return;
  }
  map.closePopup();
  selected = was.selected;
  if (picture) { drawMarkers(); drawList(); }
  if (!home) {
    monitor.touring = false;
    return;
  }
  let done = false;
  // While the map flies back it passes over places that are not its view:
  // an alert arriving then is judged against where it is going, and its
  // visit goes back there too, not to wherever the flight had got to.
  monitor.back = was;
  const back = () => {
    if (done) return;
    done = true;
    monitor.touring = false;
    monitor.back = null;
    // The visit over and the map home: the panel as it was before it,
    // on its own feed, or put away if it had been.
    if (feedWas && picture) {
      feedp.sel = feedWas.sel;
      feedp.shut = feedWas.shut;
      feedp.key = "";
      if (feedWas.away && feedp.auto) feedp.touched = Date.now() - FEED_QUIET_MS;
      feedSave();
      bar();
      drawNews();
    }
  };
  map.once("moveend", back);
  setTimeout(back, 3000);       // a flight that ends where it began may not say so
  map.flyTo(was.center, was.zoom, { duration: 0.8 });
}

// A touch during a visit ends it. On the map itself, the map stays where
// it is, for the person who touched it, and goes back to their own view
// when it has not been touched for STRAY_MS. Anywhere else (a chip, the
// panel, the list, a button) the map goes home at once: that press was
// not about the place being visited. It had stayed there for any touch,
// and every later visit came back to it, so one press on a chip during a
// visit to a storm in California left a Minnesota display on Nevada for
// the night (Scott, 2026-12-31: "That's regression").
const STRAY_MS = 3 * 60 * 1000;

function monitorTouched(e) {
  const at = e && e.target && e.target.closest ? e.target : null;
  // The visit's own buttons are not a touch that ends it where it is.
  if (at && at.closest("#mon-bar")) return;
  if (monitor.stray) strayWait();                 // still being looked at: the wait starts again
  if (!monitor.touring) return;
  const onMap = !!(at && at.closest("#map"));
  const home = monitor.home;
  monitorEnd(!onMap, true);
  if (onMap && home) { monitor.stray = { view: home, timer: null }; strayWait(); }
}

function strayWait() {
  clearTimeout(monitor.stray.timer);
  monitor.stray.timer = setTimeout(strayHome, STRAY_MS);
}

// The map left on a visit's place and not touched since: back to the view
// the person had. Not while another visit or a world map has the map;
// each of those goes back by itself.
function strayHome() {
  const s = monitor.stray;
  if (!s) return;
  if (monitor.touring || rot.away) { strayWait(); return; }
  monitor.stray = null;
  map.closePopup();
  map.flyTo(s.view.center, s.view.zoom, { duration: 0.8 });
}

function strayDrop() {
  if (!monitor.stray) return;
  clearTimeout(monitor.stray.timer);
  monitor.stray = null;
}
for (const type of ["pointerdown", "wheel", "keydown"]) document.addEventListener(type, monitorTouched, true);

function monitorSay(text) {
  const say = document.getElementById("monitor-say");
  if (say) say.textContent = text;
}

// The alert's sound - the tone and the voice - is sequenced with the P25
// audio, not played over it (Scott, 2026-12-10: "we need to sequence
// alerts that arrive when a transmission is happening from OP25. As it
// is, the system plays both simultaneously"). It had waited only for the
// call on the line, up to 30 s, so a call that began in the gap, or a
// reply, ran under the voice. A display hears the stream some 16 s
// behind its live edge, and each call's title reaches it that far ahead
// (np.pending), so the sound waits until no call is playing, none ended
// in the last SEQ.gapMs, and none is due before the sound would be over:
// its length is known once the voice is made, which it waits for, up to
// VOICE.waitMs (Piper takes 2 to 4 s on the Pi). After SEQ.maxWaitMs of
// traffic without a gap it plays anyway, with the P25 audio turned down
// under it; so is a call nobody could see coming (a display hearing the
// stream with almost no lag) that starts while it plays. The visit's
// time runs from the sound, so waiting does not use it up.
const SEQ = { gapMs: 1000, marginMs: 1500, maxWaitMs: 120000, under: 0.3, tickMs: 250 };
let seqUntil = 0;               // the alert's sound is playing until then
let seqTimer = null;

function alertLengthMs(v) {
  // After the voice a siren sounds once more (the sirens, below).
  const kind = soundFor(monitor.visiting);
  const again = kind && v && v.buf ? SIREN.againS + SOUND_S[kind] - VOICE.roomS : 0;
  return (leadS(monitor.visiting) + (v && v.buf ? v.buf.duration + VOICE.roomS : 0) + Math.max(0, again)) * 1000 + 100;
}

// Why the P25 audio has the floor now, or "" when the alert may sound.
function p25Holds(needMs) {
  if (!audio.on) return "";
  const now = Date.now();
  if (feed.on) {
    // The feed waits for the alert: only the call already playing holds it.
    if (feed.playing) return "a call is playing";
    return feed.lastEnd && now - feed.lastEnd < SEQ.gapMs ? "a call just ended" : "";
  }
  if (np.shown) return "a call is playing";
  if (np.ended && now - np.ended < SEQ.gapMs) return "a call just ended";
  const due = np.pending.some((p) => !p.secure && parseStreamTitle(p.raw) && p.at - now < needMs + SEQ.marginMs);
  return due ? "a call is about to play" : "";
}

function chimeWhenClear(key, waited) {
  if (key === undefined) key = monitor.visiting;
  if (key !== monitor.visiting) {               // the visit ended while its sound waited
    if (seqWant === key) seqWant = null;
    return;
  }
  waited = waited || 0;
  const v = monitor.voice;
  const voicing = v && !v.buf && !v.failed && waited < VOICE.waitMs;
  const need = alertLengthMs(voicing ? null : v);
  const holds = voicing ? "" : p25Holds(need);
  if (voicing || (holds && waited < SEQ.maxWaitMs)) {
    if (holds) monitorSay("Monitor: the alert's tone waits its turn: " + holds);
    if (holds && feed.on) seqWant = key;          // the calls after this one wait for it
    setTimeout(() => chimeWhenClear(key, waited + SEQ.tickMs), SEQ.tickMs);
    return;
  }
  if (holds) monitorSay("Monitor: the P25 traffic has not paused in " + Math.round(SEQ.maxWaitMs / 60000) +
                        " min; the alert sounds over it, the calls turned down");
  else if (waited) monitorSay("Monitor: showing a new alert for " + Math.round(monitor.visitMs / 1000) + " s");
  seqWant = null;
  seqUntil = Date.now() + need;
  seqUnder();
  chime(key);
  if (monitor.visiting === key && key !== null) {
    // A weather alert's visit is as long as its maps take, each monitor.wxMs or more.
    const wx = monitor.wx;
    const stay = Math.max(monitor.visitMs, need + 2000, wx ? wx.maps.length * monitor.wxMs : 0);
    clearTimeout(monitor.timer);
    monitor.timer = setTimeout(monitorNext, stay);
    if (wx) wxRun(stay / wx.maps.length);
  }
}

// While the alert sounds, a call playing on this display is turned down
// under it, and back up once it is over.
function seqUnder() {
  clearInterval(seqTimer);
  const step = () => {
    const sounding = Date.now() < seqUntil;
    p25Volume(sounding && audio.on && np.shown ? SEQ.under : 1);
    if (!sounding) clearInterval(seqTimer);
  };
  seqTimer = setInterval(step, 100);
  step();
}

function monitorCtx() {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  monitor.ctx = monitor.ctx || new Ctx();
  if (monitor.ctx.state === "suspended") monitor.ctx.resume().catch(() => {});
  return monitor.ctx;
}

// --- the sirens ---
// Scott, 2026-12-18: "add a tsunami siren as part of the alert", and then
// "we should add the siren for tornado and earthquakes too". Three alerts
// open their visit with a sound of their own in place of the two notes,
// each different so the ear knows which before the voice says, and the
// voice follows it as it follows the tone:
//
// - tsunami, a wail: a bulletin from the warning centers
//   (sources/tsunami.py) above an Information Statement - a Warning, an
//   Advisory, a Watch, the Pacific center's Threat - and the Weather
//   Service's or NOAA Weather Radio's Tsunami Warning, Advisory or Watch
//   for a coast. Wherever it is: the bulletin is placed at its earthquake,
//   not on the coasts it warns.
// - tornado, a steady note: the Weather Service's or NOAA Weather Radio's
//   Tornado Warning or Tornado Emergency, in the Local or Regional ring or
//   at a place the unit follows. Not a watch, and not a warning three
//   states off, which keeps the two notes: on a spring evening the country
//   has dozens, and a siren that sounds for all of them says nothing when
//   it sounds for this one.
// - earthquake, a low rumble under three falling notes: the USGS's, at
//   magnitude 5 and up in the Local or Regional ring or at a followed
//   place, and at magnitude 7 and up (or PAGER red) anywhere. The world
//   has a magnitude 6 every two or three days; those keep the two notes.
//
// Siren, voice, siren (Scott, 2026-12-18: "Perhaps we should run that as
// an alert siren, then Ryan, then the siren once again?"): on a unit with
// a voice the same sound closes the alert, SIREN.againS after the last
// word. A unit with no voice sounds it once. A touch of the display,
// Ignore or Monitor off ends the visit and stops the sound with it.
//
// Each is on unless switched off in Settings (Scott, 2026-12-18: "use the
// buttons (in settings) to turn the sirens off, rather than on"): [sirens]
// in sitrep.toml, the unit's, so every display's. One switched off gets
// the two notes.
//
// They are the Monitor's sounds, so silent until a display turns the
// Monitor on, they wait their turn behind the P25 traffic as the tone
// does, and their level is the alerts' own, [voice] alert_level. All are
// made here, none a recording: the two sirens are two sawtooth notes a
// minor third apart (5:6, as a two-rotor siren's are) through a low-pass
// filter, the tsunami's wound up and let fall twice, the tornado's wound
// up and held.
const SIREN = { low: 330, high: 700, upS: 1.7, downS: 0.9, gain: 0.11, gapS: 0.35, againS: 0.6 };
const SOUND_S = { tsunami: 5.2, tornado: 5.0, quake: 3.4, civil: 4.0 };
// The civil orders that mean act now, as the Weather Service relays them
// and NOAA Weather Radio sends them: leave, stay in, or keep clear. Not a
// missing child, a 911 outage or a test, which ask nothing so urgent.
const CIVIL = new RegExp("\\b(evacuation immediate|shelter in place warning|civil danger warning|" +
  "civil emergency message|law enforcement warning|hazardous materials warning|nuclear power plant warning|" +
  "radiological hazard warning|fire warning|emergency action notification)\\b", "i");

function tsunamiAlert(ev) {
  if (!ev) return false;
  if (ev.kind === "tsunami") return ev.severity >= 2;
  return (ev.source === "nws" || ev.source === "songbird") &&
    /\btsunami (warning|advisory|watch)\b/i.test(ev.title || "");
}

// Which sound opens an alert's visit: "tsunami", "tornado", "quake",
// "civil", or null for the two notes.
function alertSound(ev) {
  const kind = alertSoundOf(ev);
  // Each can be switched off in Settings ([sirens]); on unless it is.
  return kind && settings && settings.sirens && settings.sirens[kind] === false ? null : kind;
}

function alertSoundOf(ev) {
  if (!ev) return null;
  if (tsunamiAlert(ev)) return "tsunami";
  const close = within(ev, "regional") || (ev.near && ev.near.length > 0);
  if ((ev.source === "nws" || ev.source === "songbird") && close &&
      /\btornado (warning|emergency)\b/i.test(ev.title || "")) return "tornado";
  if ((ev.source === "nws" || ev.source === "songbird") && close && CIVIL.test(ev.title || "")) return "civil";
  if (ev.source === "usgs" && ev.kind === "quake" &&
      (ev.severity >= 4 || (ev.severity >= 2 && close))) return "quake";
  return null;
}

function soundFor(key) {
  return key && picture ? alertSound(picture.events.find((e) => e.key === key)) : null;
}

// How long the alert's opening sound is, before the voice: the tone's
// 0.95 s, or the siren and a breath.
function leadS(key) {
  const kind = soundFor(key);
  return kind ? SOUND_S[kind] + SIREN.gapS : VOICE.afterTone;
}

function alertLevel() {
  return (settings && Number.isFinite(settings.alert_level) ? settings.alert_level : 1) * mix.alerts;
}

// One of SOUNDS from t0 on the context's clock, through a gain of its own
// so the visit's end can stop it (soundStop).
function soundPlay(kind, ctx, t0) {
  const dest = ctx.createGain();
  dest.connect(mixOut(ctx));
  monitor.sounds.push(dest);
  SOUNDS[kind](ctx, t0, dest);
}

function soundStop() {
  for (const g of monitor.sounds) {
    try { g.disconnect(); } catch (e) { /* already gone */ }
  }
  monitor.sounds = [];
}

// Try, beside each siren's switch in Settings: the sound itself, once, on
// this display, whether or not the Monitor is on or the siren switched on,
// so an operator knows each by ear before the day it means something
// (Scott, 2026-12-18). The button reads Stop while it sounds; another
// Try, or Settings closing, stops the one before.
const SIREN_TRY = { kind: null, out: null, timer: null };

function sirenTryStop() {
  if (SIREN_TRY.out) { try { SIREN_TRY.out.disconnect(); } catch (e) { /* already gone */ } }
  clearTimeout(SIREN_TRY.timer);
  SIREN_TRY.kind = SIREN_TRY.out = SIREN_TRY.timer = null;
  for (const b of document.querySelectorAll(".siren-try")) { b.textContent = "Try"; b.classList.remove("on"); }
}

function sirenTry(kind) {
  const was = SIREN_TRY.kind;
  sirenTryStop();
  if (was === kind || !SOUNDS[kind]) return;
  const ctx = monitorCtx();
  if (!ctx) return;
  const out = ctx.createGain();
  out.connect(mixOut(ctx));
  SOUNDS[kind](ctx, ctx.currentTime + 0.05, out);
  SIREN_TRY.kind = kind;
  SIREN_TRY.out = out;
  SIREN_TRY.timer = setTimeout(sirenTryStop, (SOUND_S[kind] + 0.3) * 1000);
  const b = document.querySelector('.siren-try[data-kind="' + kind + '"]');
  if (b) { b.textContent = "Stop"; b.classList.add("on"); }
}

// A two-rotor siren from t0 for `s` seconds; `pitch(o, ratio)` winds it.
function sirenOut(ctx, t0, s, pitch, dest) {
  const top = Math.min(0.3, SIREN.gain * alertLevel());
  const out = ctx.createGain(), soft = ctx.createBiquadFilter();
  soft.type = "lowpass";
  soft.frequency.value = 1500;
  out.gain.setValueAtTime(0, t0);
  out.gain.linearRampToValueAtTime(top, t0 + 0.25);
  out.gain.setValueAtTime(top, t0 + s - 0.5);
  out.gain.linearRampToValueAtTime(0, t0 + s);
  soft.connect(out).connect(dest);
  for (const ratio of [1, 1.2]) {
    const o = ctx.createOscillator();
    o.type = "sawtooth";
    o.frequency.setValueAtTime(SIREN.low * ratio, t0);
    pitch(o, ratio);
    o.connect(soft);
    o.start(t0);
    o.stop(t0 + s + 0.05);
  }
}

const SOUNDS = {
  // Wound up and let fall, twice.
  tsunami(ctx, t0, dest) {
    sirenOut(ctx, t0, SOUND_S.tsunami, (o, ratio) => {
      for (let at = t0; at < t0 + SOUND_S.tsunami - 0.01; at += SIREN.upS + SIREN.downS) {
        o.frequency.exponentialRampToValueAtTime(SIREN.high * ratio, at + SIREN.upS);
        o.frequency.exponentialRampToValueAtTime(SIREN.low * ratio, at + SIREN.upS + SIREN.downS);
      }
    }, dest);
  },
  // Wound up and held, then let run down a little at the end.
  tornado(ctx, t0, dest) {
    const s = SOUND_S.tornado;
    sirenOut(ctx, t0, s, (o, ratio) => {
      o.frequency.exponentialRampToValueAtTime(600 * ratio, t0 + 1.3);
      o.frequency.setValueAtTime(600 * ratio, t0 + s - 0.8);
      o.frequency.exponentialRampToValueAtTime(480 * ratio, t0 + s);
    }, dest);
  },
  // High, low, high, low: two steady notes in turn, four times. Not a
  // siren's wail and not the Emergency Alert System's own attention
  // signal (853 and 960 Hz together), which is nobody's to imitate.
  civil(ctx, t0, dest) {
    const s = SOUND_S.civil, top = Math.min(0.3, SIREN.gain * alertLevel());
    const out = ctx.createGain(), soft = ctx.createBiquadFilter(), o = ctx.createOscillator();
    soft.type = "lowpass";
    soft.frequency.value = 1800;
    out.gain.setValueAtTime(0, t0);
    out.gain.linearRampToValueAtTime(top, t0 + 0.05);
    out.gain.setValueAtTime(top, t0 + s - 0.15);
    out.gain.linearRampToValueAtTime(0, t0 + s);
    o.type = "square";
    for (let n = 0; n < 8; n++) o.frequency.setValueAtTime(n % 2 ? 554 : 740, t0 + n * s / 8);
    o.connect(soft).connect(out).connect(dest);
    o.start(t0);
    o.stop(t0 + s + 0.05);
  },
  // A rumble that swells and dies, and over it three notes, each falling.
  quake(ctx, t0, dest) {
    const s = SOUND_S.quake, level = alertLevel();
    const low = ctx.createGain(), shake = ctx.createOscillator(), depth = ctx.createGain();
    low.gain.setValueAtTime(0, t0);
    low.gain.linearRampToValueAtTime(Math.min(0.5, 0.3 * level), t0 + 0.8);
    low.gain.setValueAtTime(Math.min(0.5, 0.3 * level), t0 + s - 1.2);
    low.gain.linearRampToValueAtTime(0, t0 + s);
    shake.frequency.value = 9;                  // the tremble
    depth.gain.value = Math.min(0.2, 0.12 * level);
    shake.connect(depth).connect(low.gain);
    shake.start(t0);
    shake.stop(t0 + s);
    low.connect(dest);
    for (const hz of [55, 82.5]) {
      const o = ctx.createOscillator();
      o.type = "triangle";
      o.frequency.value = hz;
      o.connect(low);
      o.start(t0);
      o.stop(t0 + s);
    }
    for (const at of [t0 + 0.3, t0 + 1.2, t0 + 2.1]) {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.type = "sine";
      o.frequency.setValueAtTime(587, at);
      o.frequency.exponentialRampToValueAtTime(392, at + 0.45);
      g.gain.setValueAtTime(0, at);
      g.gain.linearRampToValueAtTime(Math.min(0.4, 0.2 * level), at + 0.02);
      g.gain.exponentialRampToValueAtTime(0.001, at + 0.7);
      o.connect(g).connect(dest);
      o.start(at);
      o.stop(at + 0.75);
    }
  },
};

// Two soft notes, a fourth apart: a tone, not a buzzer. The visit's voice,
// when this unit has one, follows it. `key` is the visit the sound opens:
// a tsunami's, a near tornado's or a strong earthquake's gets its own sound
// in place of the notes (the sirens, above).
function chime(key) {
  const kind = soundFor(key);
  const lead = leadS(key);
  if (kind) { monitor.sirens += 1; monitor.sounded = kind; }
  else monitor.chimes += 1;
  duckUntil = Date.now() + (kind ? lead * 1000 : 1500);
  try {
    const ctx = monitorCtx();
    if (!ctx) return;
    const t0 = ctx.currentTime + 0.05;
    const v = monitor.voice;
    if (v) v.sound = kind;
    if (v && v.after === null) { v.after = t0 + lead; voicePlay(v); }
    if (kind) { soundPlay(kind, ctx, t0); return; }
    for (const [i, hz] of [[0, 660], [1, 880]]) {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.type = "sine";
      o.frequency.value = hz;
      const at = t0 + i * 0.28;
      g.gain.setValueAtTime(0, at);
      g.gain.linearRampToValueAtTime(Math.max(0.0011, 0.22 * mix.alerts), at + 0.02);
      g.gain.exponentialRampToValueAtTime(0.001, at + 0.6);
      o.connect(g).connect(mixOut(ctx));
      o.start(at);
      o.stop(at + 0.65);
    }
  } catch (e) { /* no sound on this display: the visit still shows it */ }
}

// --- the monitor's voice ---
// Scott, 2026-12-10: "have the alert type and location name read by the
// system voice. Is it possible to add a bit of reverb to her voice?" This
// unit makes the speech (Piper; an alert in [voice] alert_model when one
// is named, the P25 line in lessac: sitrep/voice.py) at
// /api/say, asked for as each visit starts so it is ready by the end of
// the tone; it plays after the tone through a short room of its own: the
// voice dry, and beside it the same through a convolver whose impulse is
// 1.4 s of noise dying away, at an eighth of the level (a quarter was
// "just a bit rich", Scott, 2026-12-11). The station is
// turned down for it as for the tone. A display that cannot decode it, or
// a unit without a voice, shows the visit silently but for the tone.
const VOICE = { afterTone: 0.95, gain: 0.85, wet: 0.125, roomS: 1.4, waitMs: 5000, ir: null };

function voiceRoom(ctx) {
  if (VOICE.ir && VOICE.ir.ctx === ctx) return VOICE.ir.buf;
  const n = Math.round(ctx.sampleRate * VOICE.roomS);
  const buf = ctx.createBuffer(2, n, ctx.sampleRate);
  for (let c = 0; c < 2; c++) {
    const d = buf.getChannelData(c);
    for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 3);
  }
  VOICE.ir = { ctx, buf };
  return buf;
}

async function voiceFetch(v) {
  try {
    const r = await fetch("api/say?key=" + encodeURIComponent(v.key), { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = await r.arrayBuffer();
    const ctx = monitorCtx();
    if (!ctx) return;
    v.buf = await ctx.decodeAudioData(data);
    voicePlay(v);
  } catch (e) {
    v.failed = String(e.message || e);
  }
}

// Plays the visit's voice once both it and the tone are there.
function voicePlay(v) {
  if (v !== monitor.voice || !v.buf || v.after === null || v.src) return;
  const ctx = monitorCtx();
  if (!ctx) return;
  const at = Math.max(ctx.currentTime + 0.05, v.after);
  v.src = voiceOut(ctx, v.buf, at, alertLevel());
  v.startsIn = at - ctx.currentTime;
  monitor.spoken += 1;
  let ends = v.startsIn + v.buf.duration + VOICE.roomS;
  if (v.sound) {                // siren, voice, siren
    soundPlay(v.sound, ctx, at + v.buf.duration + SIREN.againS);
    monitor.closes += 1;
    ends = Math.max(ends, v.startsIn + v.buf.duration + SIREN.againS + SOUND_S[v.sound]);
  }
  duckUntil = Math.max(duckUntil, Date.now() + ends * 1000);
  seqUntil = Math.max(seqUntil, Date.now() + ends * 1000);
}

// The voice, dry and through its room, from `at` on the context's clock.
// `level` is the alerts' own, [voice] alert_level: 1 when not given.
function voiceOut(ctx, buf, at, level) {
  const src = ctx.createBufferSource();
  src.buffer = buf;
  const dry = ctx.createGain(), wet = ctx.createGain(), room = ctx.createConvolver();
  const gain = VOICE.gain * (Number.isFinite(level) ? level : 1);
  dry.gain.value = gain;
  wet.gain.value = gain * VOICE.wet;
  room.buffer = voiceRoom(ctx);
  src.connect(dry).connect(mixOut(ctx));
  src.connect(room).connect(wet).connect(mixOut(ctx));
  src.start(at);
  return src;
}

function voiceStop() {
  const v = monitor.voice;
  monitor.voice = null;
  seqUntil = 0;
  seqWant = null;
  soundStop();
  if (v && v.src) {
    try { v.src.stop(); } catch (e) { /* already ended */ }
  }
}

// --- the crawl ---

// Switched off (Scott, 2026-12-09), kept for a use that may come: the
// list beside the map says more, and the scroll kept a Pi's browser busy
// (DESIGN.md). It runs again when the footer in index.html, and the
// Settings dialog's "Ticker from" with its line in SETUP_INPUTS, are put
// back.
function drawCrawl() {
  const crawl = document.getElementById("crawl");
  if (!crawl) return;
  // In the server's order, nearest ring first (events.crawl).
  const byKey = new Map(picture.events.map((e) => [e.key, e]));
  const evs = (picture.crawl || []).map((k) => byKey.get(k)).filter(Boolean);
  const key = evs.map((e) => e.key + e.severity).join("|");
  if (key === crawlKey) return;     // unchanged: do not restart the scroll
  crawlKey = key;
  const parts = evs.map((ev) => {
    const s = el("span", "item");
    s.append(badge(ev));
    let text = (ev.near && ev.near.length ? ev.near[0].place + ": " : "") + ev.title;
    if (ev.place && !ev.title.includes(ev.place) && ev.place.length < 60) text += " · " + ev.place;
    if (ev.distance_km !== null && ev.tier !== "global") text += " · " + distance(ev.distance_km) + " " + ev.compass;
    s.append(text);
    return s;
  });
  if (!parts.length) parts.push(el("span", "item", "No events at or above " + SEV[settings.ticker_min_severity] + "."));
  crawl.replaceChildren(...parts);
  // A steady reading speed, however long the line.
  const px = crawl.scrollWidth;
  crawl.style.animationDuration = Math.max(20, px / 80) + "s";
}

// --- the news line ---

// The headlines from the operator's news feeds ([[feeds]] of kind "news",
// a group on the bar) go on a line of their own along the bottom, not in
// the list or on the map with the alerts and the radio (Scott,
// 2026-12-09). The line shows one at a time, newest first, and steps to
// the next every NEWS_STEP_MS: a scroll redraws its strip every frame,
// and the ticker that scrolled took 65 to 79% of a core.
const NEWS_STEP_MS = 9000;
const news = { items: [], at: 0, key: "", timer: null };

// SITREP sends one headline a story (sitrep/stories.py): ev.also names the
// other stations that carry it, and a story two or more carry goes above
// those only one does, newest first within each (Scott, 2026-12-30:
// "rank, don't hide"). One station's alone is dimmed, on a unit with more
// than one news feed; with one feed every story is alone and none is.
function takeNews() {
  const feeds = new Set(picture.sources.filter((s) => s.group === "news").map((s) => s.name));
  const several = (e) => (e.also && e.also.length ? 1 : 0);
  news.items = picture.events.filter((e) => feeds.has(e.source))
    .sort((a, b) => several(b) - several(a) || b.time - a.time);
  news.feeds = feeds.size;
  picture.events = picture.events.filter((e) => !feeds.has(e.source));
}

function newsLabel(ev) {
  const s = picture.sources.find((x) => x.name === ev.source);
  return s ? s.label : ev.source;
}

function newsAlso(ev) {
  return ev.also && ev.also.length ? "also " + ev.also.join(", ") : "";
}

// A story is known by its own id, which stays as updates come in; its
// row's key is its newest report's, which changes with each.
function newsKey(ev) {
  return ev.story || ev.key;
}

// When a report was written, by this display's clock: "06:27", with the
// day when it was not today, "Tue 18:05".
function newsClock(t) {
  const d = new Date(t * 1000), now = picture ? new Date(picture.time * 1000) : new Date();
  const hm = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === now.toDateString() ? hm : d.toLocaleDateString([], { weekday: "short" }) + " " + hm;
}

// What a story's row says under its newest headline: how much is filed
// under it. "3 reports · 3 outlets · since 06:27"; one report alone says
// only who else carries it, which is nobody.
function newsUnder(ev) {
  if (!(ev.count > 1)) return newsAlso(ev);
  return ev.count + " reports · " + ev.outlets + (ev.outlets === 1 ? " outlet" : " outlets") + " · since " + newsClock(ev.since);
}

// One station's alone, where there are others it could have been in.
function newsAlone(ev) {
  return news.feeds > 1 && !(ev.also && ev.also.length);
}

// --- the feed panel ---

// The column left of the map was the news' alone. It is the feed panel
// now (Scott, 2026-12-30): each chip on the bar is a button, and the panel
// shows the feed whose chip was pressed - the quakes, the weather, a
// radio, the news - and follows it. Which feed it is can be read three
// ways: the chip is lit in its kind's color, the panel's tag names it in
// the same color, and the panel's top edge carries the color. News is
// what it shows until another is chosen, so a display nobody has touched
// is as it was.
//
// A control at the panel's upper right chooses between staying open and
// hiding when the feed is quiet: FEED_QUIET_MS with nothing new in it and
// no touch. Hidden, the map has the room; the chip stays lit, ringed, and
// pressing it, or something new arriving in the feed, brings the panel
// back. Pressing the lit chip of an open panel puts it away by hand.
//
// On a screen too narrow for the panel the line along the bottom follows
// the chosen feed in its place, one entry at a time.
const FEED_KEY = "sitrep-feedpanel";
const FEED_QUIET_MS = 10 * 60 * 1000;
const FEED_ROWS = 40;           // a kiosk Pi pays for every row
// A color a kind of feed, none of them the green, amber and red a chip's
// dot uses for the feed's own health.
const FEED_KINDS = {
  weather: ["#38bdf8", ["nws", "nhc", "jtwc", "wmo"]],
  earth: ["#fb923c", ["usgs", "ntwc", "ptwc", "eonet", "gdacs", "landslides", "usgs_volcano", "gvp"]],
  space: ["#c084fc", ["swpc", "swpc_kp"]],
  radio: ["#2dd4bf", ["ghost", "songbird", "op25"]],
  intel: ["#f472b6", ["s2_wire", "s2_cip", "s2_maps"]],
  news: ["#e2e8f0", []],
};
const feedp = { sel: null, auto: false, shut: false, touched: Date.now(), seen: 0, sig: "", rows: [], chip: null };

function feedLoad() {
  try {
    const v = JSON.parse(localStorage.getItem(FEED_KEY) || "null");
    if (v && typeof v === "object") {
      if (typeof v.sel === "string") feedp.sel = v.sel;
      feedp.auto = v.auto === true;
      feedp.shut = v.shut === true;
    }
  } catch (e) { /* a display with no storage starts as new */ }
  // ?feed=quakes and ?feedhide=auto|stay set a display from its address.
  const q = new URLSearchParams(location.search);
  if (q.get("feed")) feedp.want = q.get("feed").toLowerCase();
  if (["auto", "stay"].includes(q.get("feedhide"))) feedp.auto = q.get("feedhide") === "auto";
}

function feedSave() {
  try {
    localStorage.setItem(FEED_KEY, JSON.stringify({ sel: feedp.sel, auto: feedp.auto, shut: feedp.shut }));
  } catch (e) { /* not kept, then */ }
}

// The sources a chip stands for, and the chip's short name.
function feedSources(chip) {
  return chip.group_of ? chip.group_of.map((x) => x.name) : [chip.name];
}

function feedName(chip) {
  if (chip.group_of) return chip.name.slice(6).charAt(0).toUpperCase() + chip.name.slice(7);
  return chip.label;
}

function feedIsNews(chip) {
  return (chip.group_of ? chip.group_of[0].group : chip.group) === "news";
}

function feedColor(chip) {
  if (feedIsNews(chip)) return FEED_KINDS.news[0];
  const names = feedSources(chip);
  for (const [color, members] of Object.values(FEED_KINDS)) if (names.some((n) => members.includes(n))) return color;
  return "#94a3b8";
}

// The chip the panel follows: the one chosen, while the unit still has it;
// else the news; else none, and no panel.
function feedChip() {
  const chips = feedGroups(picture.sources);
  if (feedp.want) {
    const w = chips.find((c) => feedName(c).toLowerCase() === feedp.want || c.name === feedp.want);
    if (w) feedp.sel = w.name;
    feedp.want = null;
  }
  return chips.find((c) => c.name === feedp.sel) || chips.find(feedIsNews) || null;
}

// The panel goes to the feed an event is from, open, with that event's
// row marked: when the monitor shows an arrival, and when somebody
// presses an event in the list, in the pinned row or on the map. Scott,
// 2026-12-30: a flood warning that came after the panel had put itself
// away was to be found only in the list, among the radio's calls; "it
// should re-open the alerts tab to the correct tab to show the reason for
// the alert, while showing it on the map. This is the same behavior that
// should happen when a user clicks on a specific alert". True when the
// panel moved or opened. The news is not in the picture's events and is
// opened by its own rows.
function feedFollow(ev) {
  if (!picture || !ev) return false;
  const chip = feedGroups(picture.sources).find((c) => feedSources(c).includes(ev.source));
  if (!chip) return false;
  const here = feedp.chip && feedp.chip.name === chip.name && !feedp.away;
  feedp.key = ev.key;
  if (here) { feedMark(); return false; }
  feedp.sel = chip.name;
  feedp.shut = false;
  feedp.touched = Date.now();
  feedp.want = null;
  feedSave();
  bar();
  drawNews();
  feedMark();
  return true;
}

// The panel's row for the event being shown, marked and in view.
function feedMark() {
  for (const li of document.querySelectorAll("#news-col li")) {
    const on = !!feedp.key && li.dataset.key === feedp.key;
    li.classList.toggle("sel", on);
    if (on) li.scrollIntoView({ block: "nearest" });
  }
}

// What the panel lists for a chip, best first: the news as its stories,
// any other feed's events newest first. arrived is when SITREP first had
// it, for "quiet": null for what was there when SITREP started.
function feedRows(chip) {
  if (feedIsNews(chip)) {
    return news.items.map((ev) => ({
      key: newsKey(ev), who: newsLabel(ev), age: ago(ev.time), title: ev.title, isNew: !!ev.new, under: newsUnder(ev),
      dim: newsAlone(ev), more: ev.also && ev.also.length ? " +" + ev.also.length : "", arrived: ev.first_seen,
      sev: 0, news: true,
    }));
  }
  const names = new Set(feedSources(chip));
  // Weather is listed nearest first: what matters is what is close, and a
  // country's worth of alerts newest first put the Aleutians above slick
  // roads 33 miles away (Scott, 2026-12-31). One near a place the unit
  // follows counts by its distance from that place. Every other feed is
  // newest first.
  const near = feedSources(chip).some((n) => FEED_KINDS.weather[1].includes(n));
  const far = (e) => Math.min(e.distance_km === null || e.distance_km === undefined ? Infinity : e.distance_km,
                              ...(e.near || []).map((n) => (n.distance_km === null || n.distance_km === undefined ? Infinity : n.distance_km)));
  const order = near ? (a, b) => (far(a) - far(b)) || (b.time - a.time) : (a, b) => b.time - a.time;
  return picture.events.filter((e) => names.has(e.source)).sort(order).map((ev) => ({
    key: ev.key,
    who: ev.distance_km !== null && ev.distance_km !== undefined ? distance(ev.distance_km) + " " + ev.compass : ev.tier,
    age: ago(ev.time), title: ev.title, isNew: !!ev.new, under: ev.place && !ev.title.includes(ev.place) ? ev.place : "",
    dim: false, more: "", arrived: ev.first_seen, sev: ev.severity, news: false, ev: ev,
  }));
}

// Whether the panel is put away now: by hand, or by itself when the feed
// has been quiet and untouched for FEED_QUIET_MS.
function feedHidden(rows) {
  const latest = rows.reduce((t, r) => Math.max(t, r.arrived || 0), 0);
  if (latest > feedp.seen) {
    // Something new in the feed: back in sight, if it hides by itself.
    if (feedp.seen && feedp.auto && feedp.shut) { feedp.shut = false; feedSave(); }
    feedp.seen = latest;
  }
  if (feedp.shut) return true;
  if (!feedp.auto) return false;
  const quiet = latest ? (picture.time - latest) * 1000 : Infinity;
  return Math.min(quiet, Date.now() - feedp.touched) >= FEED_QUIET_MS;
}

function feedSelect(name) {
  const chip = feedChip();
  const open = chip && chip.name === name && !document.getElementById("newscol").hidden;
  feedp.touched = Date.now();
  if (open) feedp.shut = true;                  // the lit chip of an open panel: put away
  else { feedp.sel = name; feedp.shut = false; }
  feedp.key = "";
  feedSave();
  bar();
  drawNews();
}

function feedAutoToggle() {
  feedp.auto = !feedp.auto;
  feedp.touched = Date.now();
  feedSave();
  drawNews();
}

function drawNews() {
  const line = document.getElementById("newsline");
  if (!line) return;
  const col = document.getElementById("newscol");
  const chip = feedp.chip = picture ? feedChip() : null;
  const rows = feedp.rows = chip ? feedRows(chip) : [];
  const away = chip ? feedHidden(rows) : true;
  feedp.away = away;
  // A wide screen gives the feed its panel left of the map.
  const wide = RAIL.matches && !!chip && !away;
  if (col.hidden === wide) {
    col.hidden = !wide;
    map.invalidateSize();       // the map's width changed under it
  }
  for (const c of document.querySelectorAll("#sources .src")) {
    c.classList.toggle("quiet", !!chip && c.dataset.feed === chip.name && away && RAIL.matches);
  }
  if (wide) feedColumn(chip, rows);
  else feedp.sig = "";
  worldApply();                 // the world for the Quakes feed; the person's own view after
  document.getElementById("feed-key").hidden = !feedWorld();
  line.hidden = RAIL.matches || !chip || !rows.length || feedp.shut;
  if (line.hidden) {
    clearInterval(news.timer);
    news.timer = null;
    news.key = "";
    return;
  }
  // Stay on the entry showing, if it is still held.
  const i = rows.findIndex((r) => r.key === news.key);
  news.at = i >= 0 ? i : 0;
  showNews();
  if (!news.timer) news.timer = setInterval(stepNews, NEWS_STEP_MS);
}

// The panel: rebuilt only when what it would show has changed (an entry in
// or out, an age that reads differently), not on every poll.
function feedColumn(chip, rows) {
  const isNews = feedIsNews(chip), name = feedName(chip), color = feedColor(chip);
  const shown = rows.slice(0, FEED_ROWS);
  const state = chip.state === "live" ? "" : " · " + chip.state;
  const count = isNews ? rows.length + (rows.length === 1 ? " headline" : " headlines")
    : rows.length + (rows.length === 1 ? " event" : " events");
  const sig = JSON.stringify([chip.name, color, count, state, feedp.auto, shown.map((r) =>
    [r.key, r.who, r.age, r.title, r.isNew, r.under, r.dim, r.sev, r.ev ? r.ev.color : ""])]);
  if (sig === feedp.sig) return;
  feedp.sig = sig;
  const col = document.getElementById("newscol");
  col.style.setProperty("--feed", color);
  col.dataset.feed = chip.name;
  col.querySelector(".nl-tag").textContent = name.toUpperCase();
  col.querySelector(".nc-n").textContent = count + state;
  col.querySelector(".nc-head").title = isNews ? "Every headline held, with its story"
    : name + ": " + chip.state + (chip.error ? ": " + chip.error : "");
  const auto = document.getElementById("feed-auto");
  auto.textContent = feedp.auto ? "Hides when quiet" : "Stays open";
  auto.setAttribute("aria-pressed", feedp.auto ? "true" : "false");
  auto.title = feedp.auto
    ? "This panel hides after " + Math.round(FEED_QUIET_MS / 60000) + " minutes with nothing new in the feed and no" +
      " touch, and the map takes the room. Something new, or the feed's chip on the bar, brings it back. Press to keep it open."
    : "This panel stays open. Press to have it hide when the feed has been quiet for " +
      Math.round(FEED_QUIET_MS / 60000) + " minutes.";
  const say = document.getElementById("feed-say");
  say.hidden = rows.length > 0;
  say.textContent = rows.length ? "" : "All quiet: nothing from " + name + " right now." +
    (chip.state === "live" ? "" : " The feed is " + chip.state + (chip.error ? " (" + chip.error + ")" : "") + ".");
  const items = shown.map((r) => {
    const li = el("li", r.dim ? "alone" : "");
    li.dataset.key = r.key;
    if (r.sev > 0) li.style.boxShadow = "inset 3px 0 0 " + sevColor(r.sev);
    const who = el("span", "nc-src", r.who);
    who.append(el("span", "nc-age", r.age));
    const what = el("span", "nc-title");
    if (r.isNew) what.append(el("span", "badge new", "NEW"));
    const level = levelSay(r.ev);
    if (level) {                                    // GDACS's alert level is the title's color
      const t = el("span", "nc-level", r.title);
      t.style.color = r.ev.color;
      t.title = level;
      what.append(t);
    } else what.append(r.title);
    if (r.under) what.append(el("span", "nc-also", r.under));
    li.append(who, what);
    return li;
  });
  if (rows.length > shown.length) {
    items.push(el("li", "nc-more", "and " + (rows.length - shown.length) + " more, in the list at the right"));
  }
  document.getElementById("news-col").replaceChildren(...items);
  feedMark();
}

function stepNews() {
  if (!feedp.rows.length) return;
  news.at = (news.at + 1) % feedp.rows.length;
  showNews();
}

function showNews() {
  const r = feedp.rows[news.at], chip = feedp.chip;
  if (!r || !chip) return;
  news.key = r.key;
  const b = document.getElementById("news-now");
  b.style.setProperty("--feed", feedColor(chip));
  b.querySelector(".nl-tag").textContent = feedName(chip).toUpperCase();
  b.querySelector(".nl-src").textContent = r.who + r.more;
  b.title = r.news ? r.under : "";
  b.classList.toggle("alone", r.dim);
  b.querySelector(".nl-age").textContent = r.age;
  b.querySelector(".nl-title").textContent = r.title;
  b.querySelector(".nl-n").textContent = feedp.rows.length > 1 ? (news.at + 1) + " of " + feedp.rows.length : "";
}

// An entry of the panel or the line, pressed: a headline opens the news,
// anything else is shown on the map and in the list as its own entry is.
function feedOpen(key) {
  feedp.touched = Date.now();
  const chip = feedp.chip;
  if (!chip) return;
  if (feedIsNews(chip)) { openNews(key); return; }
  // On the feed's world map an entry pressed opens where it is, and the
  // whole world stays in view.
  if (key) select(key, !feedWorld());
}

// --- a feed's world map ---
// Scott, 2026-12-30: "when a user selects Quakes, the map should switch
// to the global view (zoomed to include as little overlap as possible
// ...). The quakes should be represented on the map with their
// corresponding alert color, and current activity can flash or blink
// (maybe a progression from flash to blink to steady?) to indicate
// timeliness of the area in review." While the Quakes panel is open the
// map is the whole world once, exactly as wide as the map (a zoom between
// Leaflet's whole steps, so no part of the world is drawn twice), with
// every earthquake the feed holds and nothing else. Each is in its
// severity's color, which is the USGS's PAGER level where that is the
// higher, and beats by its age (markBeat). The view the person chose is
// kept and come back to when another chip is pressed or the panel is put
// away, by hand or by itself; overlays.js worldApply() does both, as it
// does for the rotation's world map.
const WORLD_LAT = 20;

function feedWorld() {
  const chip = feedp.chip;
  return !!(chip && picture && RAIL.matches && !feedp.away && feedSources(chip).includes("usgs"));
}

function worldFit() {
  const z = Math.log2(Math.max(map.getSize().x, 256) / 256);
  const snap = map.options.zoomSnap;
  map.options.zoomSnap = 0;         // or Leaflet rounds the zoom to a whole step
  map.setView([WORLD_LAT, 0], z, { animate: false });
  map.options.zoomSnap = snap;
}


function openNews(key) {
  document.getElementById("news-hint").textContent =
    "Your news feeds, one entry a story: every station's report of it and each update since are filed under it, oldest" +
    " first, so the whole of it is read in one place. A story stays open for updates for three days after its last" +
    " report. Stories two or more stations carry come first, then the rest, newest first in each. SITREP files by the" +
    " words, addresses and names the reports share and can be wrong: Not this story takes a report out, for good." +
    (RAIL.matches ? "" : " The line along the bottom shows one story at a time.");
  document.getElementById("news-list").replaceChildren(...news.items.map((ev) => {
    const li = el("li", newsAlone(ev) ? "alone" : "");
    li.dataset.key = newsKey(ev);
    const link = (url) => {
      if (!url || !/^https?:\/\//.test(url) || KIOSK) return null;
      const a = el("a", "", "The story");
      a.href = url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      return a;
    };
    if (!(ev.count > 1)) {
      li.append(el("div", "nmeta", newsLabel(ev) + " · " + ago(ev.time) +
                                   (newsAlso(ev) ? " · " + newsAlso(ev).replace("also ", "also reported by ") : "")),
                el("div", "ntitle", ev.title));
      if (ev.summary) li.append(el("div", "nsum", ev.summary));
      if (link(ev.url)) li.append(link(ev.url));
      return li;
    }
    // A story with several reports: the newest headline over the tree of
    // them all, oldest first, each with its station, its time and its own
    // words, and the way to take it out.
    li.classList.add("tree");
    li.append(el("div", "nmeta", "Newest: " + newsLabel(ev) + " · " + ago(ev.time) + " · " + newsUnder(ev)),
              el("div", "ntitle", ev.title));
    const tree = el("ol", "ntree");
    for (const r of ev.reports) {
      const item = el("li");
      item.dataset.report = r.key;
      item.append(el("div", "nmeta", newsClock(r.time) + " · " + r.outlet), el("div", "nrep", r.title));
      if (r.summary) item.append(el("div", "nsum", r.summary));
      const acts = el("div", "nacts");
      if (link(r.url)) acts.append(link(r.url));
      const out = el("button", "nout", "Not this story");
      out.type = "button";
      out.title = "Take this report out of this story. It becomes a story of its own and is not filed here again.";
      out.addEventListener("click", () => newsTakeOut(r.key, out));
      acts.append(out);
      item.append(acts);
      tree.append(item);
    }
    li.append(tree);
    return li;
  }));
  const dlg = document.getElementById("news");
  if (!dlg.open) dlg.showModal();
  // Opened from a headline in the column: that story, in view.
  const at = key && [...document.querySelectorAll("#news-list > li")].find((li) => li.dataset.key === key);
  if (at) at.scrollIntoView({ block: "center" });
  // Opened on no story: from the top. The Close button's focus had left a
  // long list scrolled past its own heading.
  else for (const x of [dlg, dlg.querySelector("form")]) x.scrollTop = 0;
}

// Not this story: the unit takes the report out and remembers it, and the
// list is drawn again from what it then says.
async function newsTakeOut(key, button) {
  button.disabled = true;
  const story = button.closest("#news-list > li").dataset.key;
  try {
    const r = await fetch("api/stories", { method: "POST", headers: { "Content-Type": "application/json" },
                                           body: JSON.stringify({ apart: key }) });
    if (!r.ok) throw new Error((await r.json()).error || "SITREP said no");
    await poll();
    openNews(story);
  } catch (e) {
    button.disabled = false;
    button.textContent = "Not taken out: " + e.message;
  }
}

// --- reporting: a person reads the line and presses Send ---

const NOT_JS8 = /[^A-Z0-9 .,/?+\-!():]/g;
function js8(text) {
  return text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toUpperCase()
    .replace(NOT_JS8, " ").replace(/\s+/g, " ").trim();
}

async function reportApi(path, body) {
  const r = await fetch(path, {
    method: body ? "POST" : "GET", cache: "no-store",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  return r.json();
}

async function refreshReport(key) {
  try {
    reportStatus = await reportApi("api/report" + (key ? "?key=" + encodeURIComponent(key) : ""));
  } catch (e) {
    reportStatus = { can_send: false };
  }
  return reportStatus;
}

function preview() {
  const group = document.getElementById("r-group").value;
  const line = group + " " + js8(document.getElementById("r-text").value);
  const p = document.getElementById("r-preview");
  p.textContent = line;
  const over = line.length > reportStatus.max_chars;
  const lim = document.getElementById("r-limits");
  lim.textContent = line.length + " of " + reportStatus.max_chars + " characters, about " +
    Math.ceil(line.length / 13) + " JS8 frames. " +
    (reportStatus.emergency
      ? "Emergency operation: no hourly limit."
      : reportStatus.sent_this_hour + " of " + reportStatus.max_per_hour + " reports this hour.");
  const flash = group === "@GSTFLASH";
  document.querySelector("#report .flash").hidden = !flash;
  p.style.borderLeftColor = flash ? sevColor(4) : "";
  document.getElementById("r-send").disabled =
    over || !js8(document.getElementById("r-text").value) ||
    (flash && !document.getElementById("r-flash").checked);
}

function fillRecent() {
  const hhmm = (t) => new Date(t * 1000).toISOString().slice(11, 16) + "Z  ";
  const ol = document.getElementById("r-recent");
  ol.replaceChildren(...(reportStatus.recent || []).map((r) => el("li", "", hhmm(r.time) + r.text)));
  const dry = (reportStatus.relay && reportStatus.relay.would_relay) || [];
  const d = document.getElementById("r-dry");
  d.replaceChildren(...(dry.length ? dry.map((r) =>
    el("li", "", hhmm(r.time) + r.text + "  (heard from " + r.heard_from + ")"))
    : [el("li", "", "Nothing yet.")]));
}

async function openReport(ev) {
  reporting = ev;
  map.closePopup();
  await refreshReport(ev.key);
  if (!reportStatus.can_send) return;
  const sel = document.getElementById("r-group");
  sel.replaceChildren(...reportStatus.groups.map((g) => {
    const o = el("option", "", g);
    o.value = g;
    return o;
  }));
  document.getElementById("r-text").value = reportStatus.suggest || js8(ev.title);
  document.getElementById("r-flash").checked = false;
  document.getElementById("r-emergency").checked = reportStatus.emergency;
  document.getElementById("r-error").hidden = true;
  fillRecent();
  preview();
  document.getElementById("report").showModal();
}

function reportError(msg) {
  const e = document.getElementById("r-error");
  e.textContent = msg;
  e.hidden = false;
}

async function sendReport() {
  const btn = document.getElementById("r-send");
  btn.disabled = true;
  try {
    const ans = await reportApi("api/report", {
      key: reporting ? reporting.key : "",
      group: document.getElementById("r-group").value,
      text: document.getElementById("r-text").value,
      flash: document.getElementById("r-flash").checked,
    });
    if (ans.error) return reportError(ans.error);
    document.getElementById("report").close();
    await refreshReport();
  } catch (e) {
    reportError("Could not reach SITREP: " + e.message);
  } finally {
    preview();
  }
}

async function toggleEmergency(box) {
  if (box.checked && !confirm(
    "Emergency operation lifts SITREP's limits (one report per event, the severity floor, " +
    "and the hourly cap) for a set time, on every display. Reports are still sent by hand. " +
    "Use it when the immediate safety of life or property is at stake. Turn it on?")) {
    box.checked = false;
    return;
  }
  const ans = await reportApi("api/emergency", { on: box.checked });
  if (ans.error) {
    box.checked = !box.checked;
    return reportError(ans.error);
  }
  reportStatus = Object.assign(reportStatus, ans);
  preview();
}

function wireReport() {
  document.getElementById("r-group").addEventListener("change", preview);
  document.getElementById("r-text").addEventListener("input", preview);
  document.getElementById("r-flash").addEventListener("change", preview);
  document.getElementById("r-send").addEventListener("click", sendReport);
  document.getElementById("r-cancel").addEventListener("click",
    () => document.getElementById("report").close());
  document.getElementById("r-emergency").addEventListener("change",
    (e) => toggleEmergency(e.target));
}

// --- suggestions: one at a time, now and then, each dismissable ---

const HINT_EVERY_MS = 20 * 60 * 1000;
const HINT_SHOW_MS = 2 * 60 * 1000;
let hintAt = Date.now() + 60 * 1000;     // the first one a minute after the page opens
let hintShown = null;

function hintGone(id) {
  try {
    const until = Number(localStorage.getItem("sitrep-hint-" + id) || 0);
    return until > Date.now();
  } catch (e) {
    return false;
  }
}

function hintDismiss(days) {
  if (!hintShown) return;
  try {
    localStorage.setItem("sitrep-hint-" + hintShown.id, String(Date.now() + days * 86400000));
  } catch (e) { /* private window: it comes back next time */ }
  document.getElementById("hint").hidden = true;
  hintShown = null;
}

function hintTick() {
  const card = document.getElementById("hint");
  const now = Date.now();
  if (hintShown && now > hintShown.until) {
    card.hidden = true;
    hintShown = null;
  }
  if (hintShown || now < hintAt) return;
  const list = (picture.awareness.hints || []).filter((h) => !hintGone(h.id));
  hintAt = now + HINT_EVERY_MS;
  if (!list.length) return;
  const h = list[Math.floor(now / HINT_EVERY_MS) % list.length];
  hintShown = { id: h.id, until: now + HINT_SHOW_MS, field: h.field };
  document.getElementById("hint-text").textContent = h.text;
  document.getElementById("hint-why").textContent = h.why;
  document.getElementById("hint-set").hidden = !(h.field && setup.can_edit);
  card.hidden = false;
}

// --- incidents entered by hand ---

let incidentInfo = { can_enter: false, types: [], items: [] };
let editing = null;             // the incident id being edited, or null for a new one
let pickMarker = null;

async function refreshIncidents() {
  try {
    incidentInfo = await (await fetch("api/incidents", { cache: "no-store" })).json();
  } catch (e) {
    incidentInfo = { can_enter: false, types: [], items: [] };
  }
  document.getElementById("add-incident").hidden = !incidentInfo.can_enter;
}

function localInput(t) {
  const d = new Date(t * 1000);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function setPick(lat, lon) {
  if (pickMarker) pickMarker.remove();
  pickMarker = L.circleMarker([lat, lon], { radius: 9, color: "#fff", weight: 3, fillOpacity: 0 })
    .addTo(map);
}

async function openIncident(id) {
  await refreshIncidents();
  if (!incidentInfo.can_enter) return;
  if (document.getElementById("setup").open) closeSetup();
  map.closePopup();
  editing = id || null;
  const it = incidentInfo.items.find((i) => i.id === id) || {};
  const sel = document.getElementById("i-type");
  sel.replaceChildren(...incidentInfo.types.map((t) => { const o = el("option", "", t); o.value = t; return o; }));
  sel.value = it.type || incidentInfo.types[0];
  document.getElementById("i-head").textContent = id ? "Edit incident" : "New incident";
  document.getElementById("i-what").value = it.what || "";
  const how = it.how || "witnessed";
  for (const r of document.querySelectorAll('input[name="i-how"]')) r.checked = r.value === how;
  document.getElementById("i-from").value = it.from || "";
  document.getElementById("i-from").disabled = how !== "received";
  document.getElementById("i-where").value = it.lat != null ? it.lat + ", " + it.lon : "";
  document.getElementById("i-place").value = it.place || "";
  document.getElementById("i-sev").value = String(it.severity != null ? it.severity : 2);
  document.getElementById("i-seen").value = localInput(it.seen || picture.time);
  document.getElementById("i-close").hidden = !id;
  document.getElementById("i-error").hidden = true;
  if (it.lat != null) setPick(it.lat, it.lon);
  document.body.classList.add("picking");
  document.getElementById("incident").show();     // not modal: the map stays clickable
}

function closeIncident() {
  document.getElementById("incident").close();
  document.body.classList.remove("picking");
  if (pickMarker) pickMarker.remove();
  pickMarker = null;
}

async function incidentPost(body) {
  const r = await fetch("api/incidents" + (editing ? "/" + editing : ""), {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const ans = await r.json();
  if (ans.error) {
    const e = document.getElementById("i-error");
    e.textContent = ans.error;
    e.hidden = false;
    return false;
  }
  closeIncident();
  await refreshIncidents();
  await poll();
  return true;
}

function saveIncident() {
  const how = document.querySelector('input[name="i-how"]:checked').value;
  const seen = document.getElementById("i-seen").value;
  incidentPost({
    type: document.getElementById("i-type").value,
    what: document.getElementById("i-what").value,
    how: how,
    from: document.getElementById("i-from").value,
    where: document.getElementById("i-where").value,
    place: document.getElementById("i-place").value,
    severity: Number(document.getElementById("i-sev").value),
    seen: seen ? new Date(seen).getTime() / 1000 : null,
  });
}

function wireIncidents() {
  document.getElementById("add-incident").addEventListener("click", () => openIncident(null));
  document.getElementById("i-save").addEventListener("click", saveIncident);
  document.getElementById("i-cancel").addEventListener("click", closeIncident);
  document.getElementById("i-close").addEventListener("click", () => {
    if (confirm("Close this incident? It leaves the map, and stays in the unit's record.")) {
      incidentPost({ status: "closed" });
    }
  });
  for (const r of document.querySelectorAll('input[name="i-how"]')) {
    r.addEventListener("change", () => {
      document.getElementById("i-from").disabled = r.value !== "received" || !r.checked;
    });
  }
  map.on("click", (e) => {
    // The incident form or the settings dialog, whichever is open, takes
    // the place clicked.
    const inc = document.getElementById("incident").open;
    if (!inc && !document.getElementById("setup").open) return;
    // Opened by a suggestion for something else, the dialog moves nothing:
    // a tap on the map meant for the map set a station's position once.
    if (!inc && setupFocus && setupFocus !== "station") return;
    const lat = e.latlng.lat.toFixed(5);
    const lon = L.Util.wrapNum(e.latlng.lng, [-180, 180], true).toFixed(5);
    document.getElementById(inc ? "i-where" : "s-where").value = lat + ", " + lon;
    setPick(lat, lon);
  });
  document.getElementById("hint-later").addEventListener("click", () => hintDismiss(1));
  document.getElementById("hint-done").addEventListener("click", () => hintDismiss(3650));
  document.getElementById("hint-set").addEventListener("click", () => {
    // Put away until the next one; once it is set, it is not suggested again.
    const field = hintShown && hintShown.field;
    document.getElementById("hint").hidden = true;
    hintShown = null;
    openSetup(field);
  });
}

// --- settings: the dialog that writes sitrep.toml ---
// Only displays in settings.allow_from see it. It sends only what was
// changed; the server writes those lines of sitrep.toml and starts again.

let setup = { can_edit: false };
let setupFeeds = [];
let setupPlaces = [];
// Opened from a suggestion's "Set it here", the dialog is for that one
// part: the others are locked and a click on the map moves nothing, until
// "Show all settings" (Scott, 2026-12-09, after setting up SongBird this way
// moved the station 400 km with a stray tap). Opened from the bar, all of
// it is open.
let setupFocus = null;

function setupLock(field) {
  const part = field && document.getElementById("s-" + field);
  setupFocus = part && part.tagName === "FIELDSET" ? field : null;
  for (const fs of document.querySelectorAll("#setup-form fieldset")) {
    fs.disabled = !!setupFocus && fs !== part;
  }
  const note = document.getElementById("s-focus");
  note.hidden = !setupFocus;
  if (setupFocus) {
    note.querySelector("#s-focus-text").textContent = "Opened for " + part.querySelector("legend").textContent +
      ": the other settings are locked" + (setupFocus === "station" ? "." : ", and a click on the map moves nothing.");
  }
  document.body.classList.toggle("picking", !setupFocus || setupFocus === "station");
}

async function refreshSetup() {
  try {
    setup = await (await fetch("api/config", { cache: "no-store" })).json();
  } catch (e) {
    setup = { can_edit: false };
  }
  document.getElementById("open-setup").hidden = !setup.can_edit;
}

const SETUP_INPUTS = {
  "station.where": ["s-where", "text"],
  "station.name": ["s-name", "text"],
  "display.units": ["s-units", "text"],
  // "display.ticker_min_severity": ["s-ticker", "int"],    // the ticker is switched off (drawCrawl)
  // The rings are kept in kilometers in sitrep.toml and shown, and typed,
  // in the unit chosen beside them ("dist"). They were kilometers whatever
  // was chosen (Scott, 2026-12-30: "when the user selects miles, the
  // program still only recognizes km inputs for zone settings").
  "display.local_km": ["s-local", "dist"],
  "display.regional_km": ["s-regional", "dist"],
  "display.national_km": ["s-national", "dist"],
  "display.hints": ["s-hints", "bool"],
  "updates.check": ["s-updates", "bool"],
  "display.cloud_relief": ["s-relief", "int"],
  "display.wind_motion": ["s-wind-motion", "bool"],
  "rotation.radar": ["s-rot-radar", "bool"],
  "rotation.clouds": ["s-rot-clouds", "bool"],
  "rotation.temperature": ["s-rot-temperature", "bool"],
  "rotation.wind": ["s-rot-wind", "bool"],
  "rotation.roads": ["s-rot-roads", "bool"],
  "rotation.world": ["s-rot-world", "bool"],
  "rotation.seconds": ["s-rot-seconds", "int"],
  "sirens.tsunami": ["s-siren-tsunami", "bool"],
  "sirens.tornado": ["s-siren-tornado", "bool"],
  "sirens.quake": ["s-siren-quake", "bool"],
  "sirens.civil": ["s-siren-civil", "bool"],
  "sources.ghost.enabled": ["s-ghost-on", "bool"],
  "sources.ghost.url": ["s-ghost-url", "text"],
  "sources.op25.enabled": ["s-op25-on", "bool"],
  "sources.op25.url": ["s-op25-url", "text"],
  "sources.op25.stream_url": ["s-op25-stream", "text"],
  "sources.op25.switchboard": ["s-op25-switchboard", "text"],
  "sources.op25.meter": ["s-op25-meter", "bool"],
  "sources.songbird.enabled": ["s-songbird-on", "bool"],
  "sources.songbird.url": ["s-songbird-url", "auto"],
  "songbird.from": ["s-songbird-from", "text"],
  "songbird.machine": ["s-songbird-machine", "text"],
  "sources.songbird.meter": ["s-songbird-meter", "bool"],
};

function setupInputs() {
  const out = Object.assign({}, SETUP_INPUTS);
  for (const p of setup.public || []) out["sources." + p.key + ".enabled"] = ["s-pub-" + p.key, "bool"];
  return out;
}

const KM_PER_MILE = 1.609344;

// The unit the dialog's distances are in: the one chosen in it now, saved
// or not, so the fields follow the choice as it is made.
function setupMiles() {
  return document.getElementById("s-units").value !== "km";
}

// A ring in the dialog's unit. A field left as it was shown gives back the
// kilometers it was filled from, exactly: 1,000 km is shown as 621 miles,
// and 621 miles turned back would be 999 km and a change nobody made.
function readDistance(e) {
  if (e.value === "") return null;
  if (e.value === e.dataset.shown && e.dataset.km !== undefined) return Number(e.dataset.km);
  const n = Number(e.value);
  return setupMiles() ? Math.round(n * KM_PER_MILE) : n;
}

function writeDistance(e, km) {
  if (km === null || km === undefined || km === "") {
    e.value = "";
    delete e.dataset.km;
    delete e.dataset.shown;
    return;
  }
  e.value = String(setupMiles() ? Math.round(Number(km) / KM_PER_MILE) : Number(km));
  e.dataset.km = String(km);
  e.dataset.shown = e.value;
}

// The unit chosen changed: the rings are the same rings, said in the other
// unit, and their labels say which.
function setupUnitsChanged() {
  for (const [id, kind] of Object.values(SETUP_INPUTS)) {
    if (kind !== "dist") continue;
    const e = document.getElementById(id);
    writeDistance(e, readDistanceAs(e));
  }
  setupUnitLabels();
}

// What a ring field holds in kilometers, read in the unit it was typed in:
// the one before the choice changed.
function readDistanceAs(e) {
  if (e.value === "") return null;
  if (e.value === e.dataset.shown && e.dataset.km !== undefined) return Number(e.dataset.km);
  const n = Number(e.value);
  return e.dataset.unit === "mi" ? Math.round(n * KM_PER_MILE) : n;
}

function setupUnitLabels() {
  const unit = setupMiles() ? "mi" : "km";
  for (const s of document.querySelectorAll(".s-dist-unit")) s.textContent = unit === "mi" ? "miles" : "km";
  for (const [id, kind] of Object.values(SETUP_INPUTS)) {
    if (kind === "dist") document.getElementById(id).dataset.unit = unit;
  }
}

function readInput(id, kind) {
  const e = document.getElementById(id);
  if (kind === "bool") return e.checked;
  if (kind === "dist") return readDistance(e);
  if (kind === "int") return e.value === "" ? null : Number(e.value);
  if (kind === "auto") return e.value.trim() || "auto";   // empty: the SongBird [songbird] chooses
  return e.value.trim();
}

function writeInput(id, kind, v) {
  const e = document.getElementById(id);
  if (kind === "bool") e.checked = Boolean(v);
  else if (kind === "dist") writeDistance(e, v);
  else if (kind === "auto") e.value = !v || v === "auto" ? "" : String(v);
  else e.value = v === null || v === undefined ? "" : String(v);
}

function setupMessage(id, text) {
  for (const k of ["s-error", "s-status"]) document.getElementById(k).hidden = true;
  if (!text) return;
  const e = document.getElementById(id);
  e.textContent = text;
  e.hidden = false;
}

// The places followed: a list as the feeds are, removed or added, saved
// with the rest. A place is written into sitrep.toml and nowhere else.
function drawSetupPlaces() {
  const ol = document.getElementById("s-place-list");
  ol.replaceChildren(...setupPlaces.map((p) => {
    const li = el("li", p.gone ? "gone" : p.isNew ? "added" : "");
    const what = el("div", "what");
    const reach = distance(p.radius_km) + " round";
    what.append(el("div", "", p.name + " · " + reach),
                el("div", "url", (p.isNew ? p.where : p.lat + ", " + p.lon)
                   + (p.country ? " · " + p.country + (p.areas && p.areas.length ? ": " + p.areas.join(", ") : "") : "")));
    const b = el("button", "", p.gone ? "Keep" : "Remove");
    b.type = "button";
    b.addEventListener("click", () => {
      if (p.isNew) setupPlaces.splice(setupPlaces.indexOf(p), 1);
      else p.gone = !p.gone;
      drawSetupPlaces();
    });
    li.append(what, b);
    return li;
  }));
  if (!setupPlaces.length) ol.append(el("li", "hint", "None yet."));
}

function addSetupPlace() {
  const val = (id) => document.getElementById(id).value.trim();
  // With no name given it is called what was typed for where it is:
  // "Walker, MN" is name enough (2026-12-21).
  const where = val("s-place-where"), name = val("s-place-name") || where.slice(0, 40);
  if (!where) {
    setupMessage("s-error", "A place needs where it is: a town and state, a ZIP code, a park, or its position.");
    return;
  }
  const reach = Number(val("s-place-reach") || 50);
  if (!(reach > 0)) {
    setupMessage("s-error", "How far round the place to follow is a number.");
    return;
  }
  setupPlaces.push({ name: name, where: where, isNew: true, country: val("s-place-country"),
                     radius_km: settings.units === "km" ? reach : reach * 1.609344,
                     areas: val("s-place-areas").split(",").map((w) => w.trim()).filter(Boolean) });
  for (const id of ["s-place-name", "s-place-where", "s-place-country", "s-place-areas"]) document.getElementById(id).value = "";
  setupMessage();
  drawSetupPlaces();
}

function drawSetupFeeds() {
  const ol = document.getElementById("s-feed-list");
  ol.replaceChildren(...setupFeeds.map((f) => {
    const li = el("li", f.gone ? "gone" : f.isNew ? "added" : "");
    const on = el("input");
    on.type = "checkbox";
    on.checked = f.enabled;
    on.disabled = Boolean(f.gone || f.isNew);
    on.title = "On: fetched. Off: kept in the file, not fetched.";
    on.addEventListener("change", () => { f.enabled = on.checked; });
    const what = el("div", "what");
    what.append(el("div", "", (f.label || f.name) + " · " + f.tier + feedFilterSay(f)),
                el("div", "url", f.url));
    const b = el("button", "", f.gone ? "Keep" : "Remove");
    b.type = "button";
    b.addEventListener("click", () => {
      if (f.isNew) setupFeeds.splice(setupFeeds.indexOf(f), 1);
      else f.gone = !f.gone;
      drawSetupFeeds();
    });
    li.append(on, what, b);
    return li;
  }));
  if (!setupFeeds.length) ol.append(el("li", "hint", "None yet."));
}

// What a feed keeps, when it does not keep everything.
function feedFilterSay(f) {
  const kept = [];
  if (f.breaking) kept.push("breaking news");
  if (f.words && f.words.length) kept.push(f.words.join(", "));
  let say = kept.length ? " · only " + kept.join(" or ") : "";
  if (f.max_age_hours) say += " · up to " + f.max_age_hours + " h old";
  return say;
}

function addSetupFeed() {
  const label = document.getElementById("s-feed-label").value.trim();
  const url = document.getElementById("s-feed-url").value.trim();
  if (!label || !url) {
    setupMessage("s-error", "A feed needs a label and an address.");
    return;
  }
  const breaking = document.getElementById("s-feed-breaking").checked;
  setupFeeds.push({ label: label, url: url, tier: document.getElementById("s-feed-tier").value,
                    breaking: breaking, max_age_hours: breaking ? 12 : 0,
                    enabled: true, isNew: true });
  document.getElementById("s-feed-label").value = "";
  document.getElementById("s-feed-url").value = "";
  document.getElementById("s-feed-breaking").checked = false;
  setupMessage();
  drawSetupFeeds();
}

// The SongBird choice: one already running on the network (the default), or
// this unit's own. The SongBirds heard greeting are offered by machine name,
// and a machine chosen before but not heard now stays in the list.
function drawSongBirdChoice() {
  const r = setup.songbirds || { heard: [] };
  const want = (setup.values || {})["songbird.machine"] || "";
  const sel = document.getElementById("s-songbird-machine");
  const opts = [["", "Whichever SongBird is heard"]];
  for (const h of r.heard) {
    opts.push([h.machine, h.machine + (h.busy ? " (in use)" : "") + (h.url === r.using ? " · in use here" : "")]);
  }
  if (want && !r.heard.some((h) => h.machine.toLowerCase() === want.toLowerCase())) {
    opts.push([want, want + " (not heard now)"]);
  }
  sel.replaceChildren(...opts.map(([v, label]) => {
    const o = el("option", "", label);
    o.value = v;
    return o;
  }));
  const n = r.heard.length;
  document.getElementById("s-songbird-heard").textContent = r.error ? "Cannot listen for SongBirds: " + r.error
    : n ? n + " SongBird" + (n === 1 ? "" : "s") + " heard on the network: "
          + r.heard.map((h) => h.machine + (h.state ? " (" + h.state + ")" : "")).join("; ")
    : "No SongBird heard on the network right now.";
}

function songbirdChoiceShown() {
  const net = document.getElementById("s-songbird-from").value === "network";
  document.getElementById("s-songbird-machine-row").hidden = !net;
  document.getElementById("s-songbird-heard").hidden = !net;
}

async function openSetup(field) {
  await refreshSetup();
  if (!setup.can_edit) return;
  if (document.getElementById("incident").open) closeIncident();
  map.closePopup();
  document.getElementById("s-file").textContent = setup.file;
  const box = document.getElementById("s-public-list");
  box.className = "pub";
  box.replaceChildren(...setup.public.map((p) => {
    const l = el("label", "check");
    const c = el("input");
    c.type = "checkbox";
    c.id = "s-pub-" + p.key;
    l.append(c, " " + p.label);
    return l;
  }));
  drawSongBirdChoice();
  for (const [f, [id, kind]] of Object.entries(setupInputs())) writeInput(id, kind, setup.values[f]);
  setupUnitLabels();
  songbirdChoiceShown();
  reliefSay();
  setupFeeds = setup.feeds.map((f, i) => Object.assign({}, f, { index: i, was: f.enabled }));
  drawSetupFeeds();
  setupPlaces = (setup.places || []).map((p, i) => Object.assign({}, p, { index: i }));
  drawSetupPlaces();
  document.getElementById("s-place-reach-unit").textContent = settings.units === "km" ? "km" : "miles";
  document.getElementById("s-place-reach").value = settings.units === "km" ? 80 : 50;
  document.getElementById("s-place-countries").replaceChildren(...(setup.countries || []).map((c) => {
    const o = el("option");
    o.value = c;
    return o;
  }));
  document.getElementById("s-feed-label").value = "";
  document.getElementById("s-feed-url").value = "";
  document.getElementById("s-feed-breaking").checked = false;
  setupVersion();
  setupMessage();
  const save = document.getElementById("s-save");
  save.disabled = false;
  save.textContent = setup.restart ? "Save and restart" : "Save";
  if (picture && picture.station) setPick(picture.station.lat, picture.station.lon);
  setupLock(field);
  document.getElementById("setup").show();     // not modal: the map stays clickable
  const part = field && document.getElementById("s-" + field);
  if (part) {
    part.scrollIntoView({ block: "start" });
    const first = part.querySelector("input");
    if (first) first.focus();
  }
}

// The cloud relief's slider: what it is set to, in words, and the clouds
// drawn again at it when it is let go, so it is set by eye. Nothing is
// kept until Save; Cancel puts the clouds back.
function reliefSay() {
  const v = Number(document.getElementById("s-relief").value);
  document.getElementById("s-relief-say").textContent = v === 0 ? "flat" : v + "%";
}

function reliefTry(v) {
  if (over.clouds.relief === v) return;
  over.clouds.relief = v;
  overRefresh();
}

function closeSetup() {
  document.getElementById("setup").close();
  reliefTry(null);
  sirenTryStop();
  document.body.classList.remove("picking");
  setupLock(null);
  if (pickMarker) pickMarker.remove();
  pickMarker = null;
}

async function saveSetup() {
  const set = {};
  for (const [f, [id, kind]] of Object.entries(setupInputs())) {
    const v = readInput(id, kind);
    const was = setup.values[f];
    if (kind === "text" || kind === "auto" ? v !== String(was === null || was === undefined ? "" : was) : v !== was) {
      set[f] = v;
    }
  }
  const feeds = [];
  for (const f of setupFeeds) {
    if (f.isNew) feeds.push({ op: "add", label: f.label, url: f.url, tier: f.tier, breaking: f.breaking });
    else if (f.gone) feeds.push({ op: "remove", index: f.index, name: f.name });
    else if (f.enabled !== f.was) feeds.push({ op: "enabled", index: f.index, name: f.name, value: f.enabled });
  }
  const places = [];
  for (const p of setupPlaces) {
    if (p.isNew) places.push({ op: "add", name: p.name, where: p.where, radius_km: p.radius_km, country: p.country, areas: p.areas });
    else if (p.gone) places.push({ op: "remove", index: p.index, name: p.name });
  }
  if (!Object.keys(set).length && !feeds.length && !places.length) {
    closeSetup();
    return;
  }
  const save = document.getElementById("s-save");
  save.disabled = true;
  let ans;
  try {
    const r = await fetch("api/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ set: set, feeds: feeds, places: places }),
    });
    ans = await r.json();
  } catch (e) {
    ans = { error: "No answer from SITREP; nothing is known to be saved." };
  }
  if (ans.error) {
    setupMessage("s-error", ans.error);
    save.disabled = false;
    return;
  }
  if (!ans.changed.length) {
    closeSetup();
    return;
  }
  if (!ans.restarting) {
    setupMessage("s-status", "Saved. It takes effect when SITREP next starts.");
    return;
  }
  setupMessage("s-status", "Saved. SITREP is starting again with the new settings; this page will reload.");
  // poll() reloads the page once it hears from the new server.
}

function wireSetup() {
  document.getElementById("open-setup").addEventListener("click", () => openSetup(null));
  document.getElementById("s-cancel").addEventListener("click", closeSetup);
  document.getElementById("s-save").addEventListener("click", saveSetup);
  document.getElementById("s-units").addEventListener("change", setupUnitsChanged);
  document.getElementById("s-feed-add").addEventListener("click", addSetupFeed);
  document.getElementById("s-place-add").addEventListener("click", addSetupPlace);
  document.getElementById("s-songbird-from").addEventListener("change", songbirdChoiceShown);
  document.getElementById("s-unlock").addEventListener("click", () => setupLock(null));
  for (const b of document.querySelectorAll(".siren-try")) b.addEventListener("click", () => sirenTry(b.dataset.kind));
  document.getElementById("s-update").addEventListener("click", openUpdate);
  document.getElementById("open-update").addEventListener("click", openUpdate);
  document.getElementById("u-check").addEventListener("click", () => updateAsk("check"));
  document.getElementById("u-apply").addEventListener("click", () => updateAsk("apply"));
  document.getElementById("u-back").addEventListener("click", () => updateAsk("back"));
  const relief = document.getElementById("s-relief");
  relief.addEventListener("input", reliefSay);
  relief.addEventListener("change", () => reliefTry(Number(relief.value) / 100));
}

// --- updates: a newer SITREP on main, and taking it ---
// SITREP asks GitHub a few times a day (sitrep/update.py). When main has
// changes this unit does not, every display shows a button on the bar
// that says how many; its window lists them, by the first line each was
// committed with. Update now, Check again and Go back are there only for
// a display that may change settings. Nothing links out: the kiosk has no
// way back from a page it opens.

function updateChip() {
  const u = picture && picture.update;
  const b = document.getElementById("open-update");
  b.hidden = !u;
  if (u) b.textContent = "Update: " + u.available + (u.available === 1 ? " change" : " changes");
}

function updateRuns(u) {
  if (!u.commit) return u.why || "This unit cannot tell which SITREP it runs.";
  return "This unit runs " + u.commit + (u.date ? " of " + u.date : "") + (u.subject ? ": " + u.subject : ".");
}

function updateDraw(u) {
  const show = (id, text) => {
    const e = document.getElementById(id);
    e.hidden = !text;
    e.textContent = text || "";
  };
  document.getElementById("u-runs").textContent = updateRuns(u);
  const asked = u.checked ? " Asked " + ago(u.checked - (u.now - picture.time)) + "." : "";
  let say;
  if (!u.enabled) say = u.why || "This unit does not ask GitHub about updates: the switch is in Settings.";
  else if (!u.commit) say = "";
  else if (u.available) {
    say = u.branch + " has " + (u.more ? "more than " : "") + u.available + " newer change" + (u.available === 1 ? "" : "s") +
      (u.more || u.changes.length < u.available ? ", the newest shown here." : ".") + asked;
  } else if (u.checked) say = "This unit is up to date with " + u.branch + "." + asked;
  else say = u.error ? "" : "GitHub has not been asked yet; it is asked a minute after SITREP starts.";
  show("u-say", say);
  document.getElementById("u-list").replaceChildren(...(u.changes || []).map((c) => {
    const li = el("li");
    li.append(el("span", "u-day", c.date || c.sha), el("span", "u-what", c.subject || c.sha));
    return li;
  }));
  show("u-why", u.available && !u.can_update ? u.why :
    u.available && !u.may ? "Update it at a display that may change this unit's settings: its own screen." : "");
  show("u-error", u.refused || (u.error ? "GitHub could not be asked: " + u.error : ""));
  show("u-status", u.done ? (u.done.charAt(0).toUpperCase() + u.done.slice(1)) + ". " + (u.restarting ?
    "SITREP is starting again with it; this page will reload." : "It takes effect when SITREP next starts.") : "");
  const busy = !!(u.done && u.restarting);
  const apply = document.getElementById("u-apply"), check = document.getElementById("u-check");
  const back = document.getElementById("u-back");
  apply.hidden = !(u.may && u.available && u.can_update) || busy;
  check.hidden = !(u.may && u.enabled) || busy;
  back.hidden = !(u.may && u.previous) || busy;
  back.textContent = "Go back to " + (u.previous || "");
  apply.disabled = check.disabled = back.disabled = false;
}

async function openUpdate() {
  let u;
  try {
    u = await (await fetch("api/update", { cache: "no-store" })).json();
  } catch (e) {
    return;
  }
  updateDraw(u);
  const d = document.getElementById("update");
  if (!d.open) d.showModal();
}

async function updateAsk(action) {
  for (const id of ["u-apply", "u-check", "u-back"]) document.getElementById(id).disabled = true;
  const status = document.getElementById("u-status");
  status.hidden = false;
  status.textContent = action === "check" ? "Asking GitHub..." :
    action === "apply" ? "Fetching the new SITREP and trying it. This can take a minute." : "Going back...";
  document.getElementById("u-error").hidden = true;
  let u;
  try {
    const r = await fetch("api/update", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: action }),
    });
    u = await r.json();
    if (!r.ok) { u.refused = u.error || "SITREP refused."; u.error = null; }
  } catch (e) {
    u = null;
  }
  if (!u || u.commit === undefined) {
    status.hidden = true;
    const err = document.getElementById("u-error");
    err.hidden = false;
    err.textContent = (u && u.refused) || "No answer from SITREP; nothing is known to have changed.";
    for (const id of ["u-apply", "u-check", "u-back"]) document.getElementById(id).disabled = false;
    return;
  }
  updateDraw(u);
  // After an update poll() reloads the page once it hears from the new SITREP.
}

async function setupVersion() {
  const say = document.getElementById("s-version");
  say.textContent = "";
  // The Names page, where the voice's names are heard and corrected: a
  // unit with a voice, and never a link on a kiosk, which has no way back.
  document.getElementById("s-names").hidden = !settings.voice || KIOSK;
  try {
    const u = await (await fetch("api/update", { cache: "no-store" })).json();
    say.textContent = "SITREP " + settings.version + ". " + (u.enabled === false && !u.commit ? (u.why || "") : updateRuns(u));
  } catch (e) { /* the row keeps its button */ }
}

// --- polling ---

let firstPoll = true;

async function poll() {
  try {
    const r = await fetch("api/events", { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    picture = await r.json();
    takeNews();
    if (settings && picture.started !== settings.started) {
      location.reload();        // SITREP started again, perhaps with new settings
      return;
    }
    lastOk = Date.now();
    if (firstPoll) { firstPoll = false; overSayNow(); captionDraw(); roadsWatch(); }    // ages by SITREP's clock; the station known
    document.getElementById("stale").hidden = true;
    document.getElementById("emergency").hidden = !picture.emergency;
    const first = !stationMarker && picture.station;
    const was = stationAt, st = picture.station;
    const moved = !first && st && was && (st.lat !== was.lat || st.lon !== was.lon);
    if (first || moved || (!picture.station && stationMarker)) {
      drawStation();
      if (first && !viewRestored) zoomTo(tier, false);
      // A place set by hand is a jump, and the map goes with it; a
      // receiver's creep along a road is not, and the map is left alone.
      else if (moved && kmBetween(was.lat, was.lon, st.lat, st.lon) >= 5) zoomTo(tier, true);
    }
    hereName();
    drawPlaces();
    bar();
    morph();
    quakeSync();
    clocks();
    drawMarkers();
    drawList();
    drawCrawl();
    drawNews();
    monitorCheck();
  } catch (e) {
    const s = document.getElementById("stale");
    const mins = lastOk ? Math.round((Date.now() - lastOk) / 60000) : null;
    s.textContent = "Lost the SITREP server" +
      (mins !== null ? ": this picture is " + (mins < 1 ? "under a minute" : mins + " min") + " old." : ".");
    s.hidden = false;
  }
}

// The receiver meters: small needles above the list, three to a row.
// Each SongBird's is how far the channel it is listening to stands above the
// noise (S/N, from sitrep/receiver.py): the station's, and the NOAA
// watch's on a dongle of its own. OP25's, one a channel, the MER of the
// symbols it decodes (from KC9SP's multi_rx.py, through sitrep/op25.py),
// a dongle's channels side by side. Under them, with GhostNet on, what
// JS8Call has decoded lately: a JS8 signal decodes far below the noise
// the S/N needle shows.
const RX = { timer: null, cards: new Map(), peaks: new Map() };
const RX_POLL_MS = 2000;
const RX_SWING = 45;                    // degrees either side of upright
const RX_PEAK_MS = 60000;               // the peak mark holds the last minute's highest
// Each scale: its ends, a tick every minor, a number every label, its
// bands. S/N: 0 dB is the noise itself; amber "there", green easy copy on
// SSB. MER: noise alone reads about 11.8 dB; OP25 lost half the control
// channel's messages at 17.8 and none above about 21 (the Pi, 2026-12-09).
const SPEC_SNR = { min: 0, max: 40, minor: 5, label: 20, unit: "S/N dB",
                   bands: [[0, 3, "rx-band-noise"], [3, 10, "rx-band-fair"], [10, 40, "rx-band-good"]] };
// MER, the modulation error ratio: how cleanly OP25 decodes the site's
// symbols. Called "quality" on the face, since "MER" beside "ARMER" reads
// as the system's name cut short (Scott, 2026-12-10).
const SPEC_MER = { min: 10, max: 35, minor: 5, label: 10, unit: "QUALITY dB",
                   bands: [[10, 15, "rx-band-noise"], [15, 21, "rx-band-fair"], [21, 35, "rx-band-good"]] };
// VU: the level of the station's audio, beside the S/N of the signal it is
// made from, under the SongBird window's controls (Scott, 2026-12-10: "so one
// can see the signal and the product"). 0 VU is a sine at -18 dBFS RMS,
// the usual broadcast reference; red above it.
const SPEC_VU = { min: -20, max: 3, minor: 5, label: 10, unit: "VU",
                  bands: [[-20, -10, "rx-band-noise"], [-10, 0, "rx-band-good"], [0, 3, "rx-band-over"]] };
const VU_REF_DBFS = -18;
const VU_TAU_S = 0.3;                   // a VU meter's integration time

function rxAngle(spec, v) {
  // Below the scale the needle rests on its peg, a little left of the end.
  const span = spec.max - spec.min;
  const x = Math.max(spec.min - span * 0.04, Math.min(spec.max + span * 0.025, v));
  return -RX_SWING + (x - spec.min) / span * 2 * RX_SWING;
}

function rxPoint(deg, r) {
  const a = deg * Math.PI / 180;
  return [(100 + r * Math.sin(a)).toFixed(1), (112 - r * Math.cos(a)).toFixed(1)];
}

function rxCard(key, spec) {
  let card = RX.cards.get(key);
  if (card && card.spec === spec) return card;
  if (card) card.el.remove();
  const el = document.getElementById("meter-card").content.firstElementChild.cloneNode(true);
  el.dataset.key = key;
  el.querySelector(".rx-unit").textContent = spec.unit;
  const ns = "http://www.w3.org/2000/svg";
  const g = el.querySelector(".rx-scale");
  const add = (tag, attrs, text) => {
    const n = document.createElementNS(ns, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (text !== undefined) n.textContent = text;
    g.appendChild(n);
  };
  for (const [from, to, cls] of spec.bands) {
    const [x1, y1] = rxPoint(rxAngle(spec, from), 86), [x2, y2] = rxPoint(rxAngle(spec, to), 86);
    add("path", { d: "M" + x1 + " " + y1 + " A86 86 0 0 1 " + x2 + " " + y2, class: cls });
  }
  for (let v = spec.min; v <= spec.max; v += spec.minor) {
    const major = (v - spec.min) % spec.label === 0;
    const [x1, y1] = rxPoint(rxAngle(spec, v), major ? 74 : 79), [x2, y2] = rxPoint(rxAngle(spec, v), 84);
    add("line", { x1, y1, x2, y2, class: major ? "rx-tick major" : "rx-tick" });
    if (major) {
      const [tx, ty] = rxPoint(rxAngle(spec, v), 97);
      add("text", { x: tx, y: (+ty + 5).toFixed(1), class: "rx-num" }, String(v));
    }
  }
  card = { el, spec };
  RX.cards.set(key, card);
  return card;
}

// The state of one of the site's frequencies, each drawn at a brightness of
// its own (Scott, 2026-12-12: "4 levels of brightness, all visible to
// users", and a fifth, INOP). Brightest first:
//   active      a call on it, or the control channel decoding: lit, its
//               needle live
//   monitoring  a running dongle's window takes it in: a call would be heard
//   standby     an alternate control channel, not in use while the site
//               keeps its control channel
//   off         no running dongle's window reaches it
//   inop        the dongle that should reach it is not running, or OP25
//               has stopped answering: a shade under off, flagged INOP
// "idle" where the windows are not known (boatbod's OP25), drawn as off.
function rxState(f) {
  if (f.mer_db !== null && f.mer_db !== undefined) return "active";
  if (f.inop) return "inop";
  if (f.ready === false) return "off";
  if (f.role === "alternate") return "standby";
  return f.ready === true ? "monitoring" : "idle";
}

function rxAge(s) {
  return s >= 2 * 86400 ? Math.floor(s / 86400) + " days" : s >= 2 * 3600 ? Math.floor(s / 3600) + " hours" :
    s >= 120 ? Math.floor(s / 60) + " minutes" : "under 2 minutes";
}

// One meter: v the reading, or null for none (idle, or a reason in value).
// Each part of a meter is written only when it changes: the station's
// needle is drawn five times a second, and on a Pi every write is a
// layout or a repaint (2026-12-12).
function rxShow(key, spec, v, name, value, title) {
  const card = rxCard(key, spec);
  const el = card.el;
  const was = el._rx || (el._rx = {});
  const put = (k, x, write) => { if (was[k] !== x) { was[k] = x; write(x); } };
  const needle = el.querySelector(".rx-needle");
  const peak = el.querySelector(".rx-peak");
  const now = Date.now();
  put("off", v === null, (x) => el.classList.toggle("off", x));
  put("name", name, (x) => { el.querySelector(".m-name").textContent = x; });
  put("value", value, (x) => { el.querySelector(".m-value").textContent = x; });
  put("title", title || "", (x) => { el.title = x; });
  if (v === null) {
    put("needle", "rotate(" + rxAngle(spec, spec.min - 100) + "deg)", (x) => { needle.style.transform = x; });
    put("peakShown", "hidden", (x) => { peak.style.visibility = x; });
    RX.peaks.delete(key);
    return el;
  }
  put("needle", "rotate(" + rxAngle(spec, v).toFixed(1) + "deg)", (x) => { needle.style.transform = x; });
  const seen = (RX.peaks.get(key) || []).filter((p) => now - p[0] <= RX_PEAK_MS);
  seen.push([now, v]);
  RX.peaks.set(key, seen);
  const high = Math.max(...seen.map((p) => p[1]));
  put("peak", "rotate(" + rxAngle(spec, high).toFixed(1) + "deg)", (x) => { peak.style.transform = x; });
  put("peakShown", high > v + 1 ? "visible" : "hidden", (x) => { peak.style.visibility = x; });
  return el;
}

// Wide enough for the news column left of the map as well as the panel on
// its right, and the meters in a bar under it: the kiosk's 1920 px is; a
// laptop's 1366 is not.
const RAIL = matchMedia("(min-width: 1400px)");

function rxPlace() {
  const box = document.getElementById("rxmeter");
  const rail = document.getElementById("rail");
  const show = RAIL.matches && !box.hidden && !box.classList.contains("empty");
  if (show && box.parentElement !== rail) rail.appendChild(box);
  if (!show && box.parentElement === rail) {
    document.getElementById("panel").insertBefore(box, document.getElementById("nowplaying"));
  }
  railFit();
}

// The bar under the map is shown while it holds something: the meters, or
// the pinned warnings (drawPins).
function railFit() {
  const rail = document.getElementById("rail");
  const box = document.getElementById("rxmeter");
  const show = RAIL.matches && (PIN.count > 0 ||
    (box.parentElement === rail && !box.hidden && !box.classList.contains("empty")));
  if (rail.hidden === show) {
    rail.hidden = !show;
    map.invalidateSize();       // the map's height changed under it
  }
}
RAIL.addEventListener("change", () => { rxPlace(); drawNews(); if (picture) drawList(); });

function rxSet(on) {
  clearInterval(RX.timer);
  RX.timer = null;
  document.getElementById("rxmeter").hidden = !on;
  rxPlace();
  if (!on) return;
  rxPoll();
  RX.timer = setInterval(() => { if (!document.hidden) rxPoll(); }, RX_POLL_MS);
}

// --- calibration suggestions (sitrep/dongles.py) ---
// Switchboard's dongle scheduler suggests calibrating a dongle that hears
// the control channel off frequency, and never does it by itself: a live
// retune costs OP25 about 10 s of rough decoding (Scott, 2026-12-12). The
// unit's own screen answers it: now, at the dongle's next start (no
// interruption), or no. A remote screen sees it and can only tell the
// unit, whose screen then lights the card, chimes and says so ("A remote
// user can alert an inattentive agent, however"). The server decides
// which screen this is; ?view=remote shows the unit's screen what a
// remote one sees.
const CAL = { seen: null, busy: false, msg: null,
              remote: new URLSearchParams(location.search).get("view") === "remote" };

function calSigned(v, unit) {
  return (v >= 0 ? "+" : "−") + Math.abs(Math.round(v)).toLocaleString("en-US") + (unit || "");
}

// How far off a dongle hears the channel: "1,512 Hz low", "205 Hz high".
function calOff(hz) {
  return Math.abs(Math.round(hz)).toLocaleString("en-US") + " Hz " + (hz < 0 ? "low" : "high");
}

function calTime(t) {
  return new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function calButton(label, how, serial, tip) {
  const b = el("button", "cal-" + how, label);
  b.type = "button";
  b.title = tip;
  b.addEventListener("click", () => calSend(serial, how));
  return b;
}

async function calSend(serial, how) {
  if (CAL.busy) return;
  CAL.busy = true;
  for (const b of document.querySelectorAll("#rxmeter .rx-cal button")) b.disabled = true;
  CAL.msg = null;
  try {
    const r = await fetch("api/dongles" + (CAL.remote ? "?view=remote" : ""), {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ serial, answer: how }) });
    const out = await r.json();
    if (!r.ok || !out.ok) CAL.msg = { serial, text: out.error || "HTTP " + r.status };
  } catch (e) {
    CAL.msg = { serial, text: "SITREP's server did not answer" };
  }
  CAL.busy = false;
  delete document.querySelector("#rxmeter .rx-cal").dataset.sig;
  rxPoll();
}

// The unit's screen, told by a display: the monitor's tone, then the voice.
async function calSay() {
  chime();
  if (!settings || !settings.voice) return;
  try {
    const ctx = monitorCtx();
    if (!ctx) return;
    const r = await fetch("api/say?what=calibrate", { cache: "no-store" });
    if (!r.ok) return;
    const buf = await ctx.decodeAudioData(await r.arrayBuffer());
    voiceOut(ctx, buf, ctx.currentTime + VOICE.afterTone, alertLevel());
  } catch (e) { /* the card is lit either way */ }
}

function calDraw(c) {
  const box = document.querySelector("#rxmeter .rx-cal");
  const list = c && c.suggestions ? c.suggestions : [];
  box.hidden = !list.length;
  // Told since this screen last looked: chime and say so, once.
  const told = c && c.at_unit ? list.filter((s) => s.alerted).map((s) => s.serial + "@" + s.alerted) : [];
  if (CAL.seen !== null && told.some((k) => !CAL.seen.includes(k))) calSay();
  CAL.seen = told;
  const sig = JSON.stringify([c && c.at_unit, list, CAL.msg]);
  if (box.dataset.sig === sig) return;
  box.dataset.sig = sig;
  box.replaceChildren();
  for (const s of list) {
    const card = el("div", "cal" + (c.at_unit && s.alerted ? " told" : ""));
    card.dataset.serial = s.serial;
    const who = "dongle " + s.serial + (s.job ? " (" + s.job + ")" : "");
    card.append(el("b", "", c.at_unit ? "Calibrate " + who + "?" : "A calibration is suggested for " + who));
    card.append(el("p", "", "It hears the control channel " + calOff(s.offset_hz) + ". Setting ppm " +
                   calSigned(s.ppm) + " in place of " + calSigned(s.from_ppm) + " should bring it to about " +
                   calOff(s.expected_hz) + "."));
    const row = el("div", "cal-do");
    if (c.at_unit) {
      if (s.alerted) {
        card.append(el("p", "cal-told", "A display" + (s.alerted_from ? " at " + s.alerted_from : "") +
                       " asked for this at " + calTime(s.alerted) + "."));
      }
      row.append(calButton("Now", "now", s.serial, "Set it now: about 10 s of rough decoding while OP25 settles"),
                 calButton("At its next start", "later", s.serial,
                           "Set it for the dongle's next start: no interruption"),
                 calButton("No", "dismiss", s.serial, "Leave it as it is, and do not suggest this again"));
      row.append(el("span", "cal-note", "Now: about 10 s of rough decoding"));
      card.append(row);
    } else {
      if (s.alerted) row.append(el("span", "cal-told", "The unit was told at " + calTime(s.alerted) + "."));
      else row.append(calButton("Tell the unit", "alert", s.serial,
                                "Light this on the unit's screen, with a chime there, and put it in the log"));
      row.append(el("span", "cal-note", "A calibration is made at the unit."));
      card.append(row);
    }
    if (CAL.msg && CAL.msg.serial === s.serial) card.append(el("p", "cal-err", CAL.msg.text));
    box.append(card);
  }
}

async function rxPoll() {
  let r;
  try {
    r = await (await fetch("api/receiver" + (CAL.remote ? "?view=remote" : ""), { cache: "no-store" })).json();
  } catch (e) {
    r = { on: true, error: "SITREP's server did not answer" };
  }
  rxDraw(r);
}

function rxDb(v, places) {
  return (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(places) + " dB";
}

function rxDraw(r) {
  const box = document.getElementById("rxmeter");
  const row = box.querySelector(".meters");
  const shown = [];
  // The station's own S/N needle stands under the SongBird window's controls,
  // beside its VU needle, when the window is there; the NOAA watch's stays
  // with the other meters.
  const win = document.getElementById("songbirdwin");
  const here = win && !win.hidden ? songbirdEl("rw-meters") : null;
  const mine = [];
  if (r.error) shown.push(rxShow("server", SPEC_SNR, null, "Meters", r.error));
  const songbirds = r.songbird || [];
  songbirds.forEach((x, i) => {
    const key = i ? "songbird:" + i : "songbird";
    const into = here && !x.watch ? mine : shown;
    if (!x.ok) {
      // Short under a card; the whole reason is in its tooltip.
      const resting = into === mine && station.status && station.status.resting;
      const why = resting ? "off" : /^cannot reach|refused|timed out/i.test(x.reason || "") ?
        "SongBird not answering" : (x.reason || "no reading");
      into.push(rxShow(key, SPEC_SNR, null, into === mine ? "Receiver" : "SongBird", why, x.reason || ""));
      return;
    }
    const mhz = x.freq_mhz.toFixed(3) + " MHz";
    const gains = x.lna_db === null || x.lna_db === undefined ? "" : ", LNA " + x.lna_db + " dB, VGA " + x.vga_db + " dB";
    into.push(rxShow(key, SPEC_SNR, x.snr_db,
                      x.watch ? "NOAA " + mhz : mhz + " " + String(x.mode || "").toUpperCase(),
                      "S/N " + rxDb(x.snr_db, 1),
                      (x.watch ? "SongBird's NOAA weather watch" : "SongBird") + ": S/N in " +
                      (x.width_hz / 1000).toFixed(1) + " kHz. Noise floor " + x.floor_db + " dBFS a bin, channel " +
                      x.signal_db + " dBFS" + gains + ", converter peak " + x.peak + " of full scale"));
  });
  const p = r.op25;
  // An OP25 that has stopped answering, on a site the export names, sends
  // the site's frequencies, each INOP: the bar shows them out, not one card.
  const pf = p && p.frequencies ? p.frequencies : [];
  if (p && !p.ok && !pf.length) shown.push(rxShow("op25", SPEC_MER, null, "P25", p.reason));
  // A needle for each of the site's frequencies, named for the site: the
  // tower's name from TowerWitch's site export, or the system and the
  // site's numbers.
  const site = p && p.site ? (p.site.name || [p.site.system, p.site.id].filter(Boolean).join(" ")) : "";
  // In the bar under the map the needles are put in order (below), and the
  // site is named in the now-playing line (p25.js), not on each needle.
  const bar = RAIL.matches;
  const freqs = new Map();      // a site frequency's card -> [MHz, control channel?]
  const about = p && p.site ? (p.site.system || "P25") + " site " + p.site.id +
    (p.site.name ? ", " + p.site.name + (p.site.county ? " (" + p.site.county + " County)" : "") : "") : "";
  for (const f of pf) {
    const role = f.role === "control" ? "CC " : f.role === "alternate" ? "alt CC " : "";
    const state = rxState(f);
    const fc = rxShow("op25:" + f.mhz.toFixed(4), SPEC_MER, f.mer_db,
                      (site && !bar ? site + " · " : "") + role + f.mhz.toFixed(4),
                      state === "active" ? "Quality " + f.mer_db.toFixed(1) + " dB" : state === "inop" ? "INOP" : state,
                      about + ": " + f.mhz.toFixed(4) + " MHz, " +
                      (f.role === "control" ? "the control channel" : f.role === "alternate" ?
                        "an alternate control channel" : "a voice channel") + ". " +
                      (state === "active" ?
                        "Decode quality: the MER (modulation error ratio) of the symbols OP25 decodes there, " +
                        "by channel " + f.channel + (f.device ? " on dongle " + f.device : "") +
                        "; above about 20 dB is clean." :
                       state === "inop" ? "INOP: " + f.inop + ", so a call there is not heard." :
                       state === "off" ? "No running dongle's window reaches it, so a call there is not heard." :
                        (f.role === "alternate" ? "Not in use while the site keeps its control channel."
                          : "No call on it now.") +
                        (f.ready === true ? " A running dongle's window takes it in: ready for a call." : "") +
                        (state === "standby" && f.idle_s !== undefined && f.idle_s !== null ?
                          " In standby " + rxAge(f.idle_s) + " that this unit has seen." : "")));
    fc.classList.toggle("cc", f.role === "control");
    if (fc.dataset.state !== state) fc.dataset.state = state;
    if (!fc.querySelector(".m-flag")) fc.append(el("span", "m-flag", "INOP"));
    freqs.set(fc, [f.mhz, f.role === "control"]);
    shown.push(fc);
  }
  // Keep the row in this order, and drop the meters no longer answered for.
  // The VU needle is the page's own, drawn by vuDraw.
  const keep = new Set(shown.concat(mine));
  for (const [key, card] of RX.cards) {
    if (key !== "vu" && !keep.has(card.el)) { card.el.remove(); RX.cards.delete(key); RX.peaks.delete(key); }
  }
  // In the bar: the control channel in the middle, the site's other
  // frequencies either side, low on the left and high on the right, the odd
  // one over on the right; anything else (a SongBird, the NOAA watch, a reason)
  // at the bar's right end.
  const extra = box.querySelector(".meters-x");
  let inRow = shown, inExtra = [];
  if (bar && freqs.size) {
    const cc = [...freqs.keys()].filter((c) => freqs.get(c)[1]).slice(0, 1);
    const rest = [...freqs.keys()].filter((c) => !cc.includes(c)).sort((a, b) => freqs.get(a)[0] - freqs.get(b)[0]);
    const half = Math.floor(rest.length / 2);
    // An empty slot on the short side keeps the control channel centered.
    const pad = rest.length % 2 && cc.length ? [RX.spacer || (RX.spacer = el("div", "meter spacer"))] : [];
    inRow = rest.slice(0, half).concat(pad, cc, rest.slice(half));
    inExtra = shown.filter((c) => !freqs.has(c));
  }
  if (RX.spacer && !inRow.includes(RX.spacer)) RX.spacer.remove();
  for (const el of inRow) row.appendChild(el);
  for (const el of inExtra) extra.appendChild(el);
  for (const el of mine.slice().reverse()) if (here.firstElementChild !== el) here.prepend(el);
  if (here) songbirdLevels();
  const js8 = box.querySelector(".rx-js8");
  const j = (songbirds.find((x) => x.js8) || {}).js8;
  js8.hidden = !j;
  if (j) {
    const db = (v) => (v >= 0 ? "+" : "−") + Math.abs(v) + " dB";
    if (!j.ok) js8.textContent = "JS8Call: " + j.reason;
    else if (!j.signals) js8.textContent = "JS8Call: nothing decoded in the last hour";
    else js8.textContent = "JS8Call: " + j.signals + (j.signals === 1 ? " signal" : " signals") +
      " in the last hour, latest " + db(j.latest_snr) + " " + rxAgo(j.latest_age_s) +
      (j.signals > 1 ? ", best " + db(j.best_snr) : "");
  }
  calDraw(r.calibrate);
  // Every needle moved into the SongBird window: no empty column left beside the map.
  const empty = !row.children.length && !extra.children.length && js8.hidden &&
    box.querySelector(".rx-cal").hidden;
  if (box.classList.contains("empty") !== empty) {
    box.classList.toggle("empty", empty);
    rxPlace();
  }
}

function rxAgo(s) {
  if (s < 90) return "just now";
  if (s < 5400) return Math.round(s / 60) + " min ago";
  return Math.round(s / 3600) + " h ago";
}

async function start() {
  const r = await fetch("api/settings", { cache: "no-store" });
  settings = await r.json();
  FEED.tiers = settings.p25_tiers || [];
  feedLoad();
  setupMap();
  if (settings.demo) document.getElementById("brand").textContent = "SITREP · DEMO";
  document.getElementById("station").textContent = settings.station_name;
  document.getElementById("rxonly").hidden = !settings.receive_only;
  rxSet(!!(settings.receiver_meter || settings.op25_meter));
  setupMixer();
  document.querySelector("#aside button").addEventListener("click", asideToggle);
  const params = new URLSearchParams(location.search);
  const saved = loadView();
  if (TIERS.includes(params.get("tier"))) {
    tier = params.get("tier");
  } else if (saved) {
    tier = saved.tier;
    map.setView([saved.lat, saved.lon], saved.zoom, { animate: false });
    viewRestored = true;
  }
  map.on("moveend", saveView);
  if (params.get("theme") === "light") document.documentElement.dataset.theme = "light";
  for (const b of document.querySelectorAll("#tiers button")) {
    b.addEventListener("click", () => {
      tier = b.dataset.tier;
      drawMarkers();
      drawList();
      // A world map up (a feed's, or the rotation's) is left where it is:
      // the tab is framed when that map is left.
      strayDrop();              // the tab's own view is chosen: nothing to go back to
      if (!rot.away) zoomTo(tier, true);
      saveView();
    });
  }
  document.getElementById("news-now").addEventListener("click", () => feedOpen(news.key));
  document.querySelector("#newscol .nc-head").addEventListener("click", () => feedOpen(""));
  document.getElementById("news-col").addEventListener("click", (e) => {
    const li = e.target.closest("li");
    if (li && li.dataset.key) feedOpen(li.dataset.key);
  });
  document.getElementById("feed-auto").addEventListener("click", feedAutoToggle);
  const chips = document.getElementById("sources");
  chips.addEventListener("click", (e) => {
    const chip = e.target.closest(".src");
    if (chip && chip.dataset.feed) feedSelect(chip.dataset.feed);
  });
  chips.addEventListener("keydown", (e) => {
    const chip = e.target.closest(".src");
    if (chip && chip.dataset.feed && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); feedSelect(chip.dataset.feed); }
  });
  wireTouch();
  wireReport();
  wireIncidents();
  wireSetup();
  await refreshReport();
  await refreshIncidents();
  await refreshSetup();
  await poll();
  setInterval(poll, POLL_MS);
  setInterval(() => { if (!document.getElementById("report").open) refreshReport(); }, 30000);
  setInterval(clocks, 15000);
  setInterval(beat, FLASH_MS);
}

start().catch((e) => {
  const s = document.getElementById("stale");
  s.textContent = "Cannot reach the SITREP server.";
  s.hidden = false;
  setTimeout(() => location.reload(), 15000);
});
