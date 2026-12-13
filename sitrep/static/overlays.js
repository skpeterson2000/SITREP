// Clouds and temperature over the lower 48 (sitrep/overlays.py), and the
// rotation: a display that shows its maps in turn (Scott, 2026-12-12).
// Loaded before app.js; everything here runs after app.js has started.

// The NWS's own colors for its forecast temperature, a degree Fahrenheit
// a step from -30 (and colder) to 109 (and warmer): its legend for
// NDFD_temp, read 2026-12-12. Used to read the temperature back out of the
// picture, for the clouds, and for the key.
const NWS_TEMP_F0 = -30;
const NWS_TEMP = [
  0xFFE6FF, 0xFFDEFF, 0xFFDEFF, 0xFFDEFF, 0xFFD4FF, 0xFFC9FF, 0xFFBFFF, 0xFFB5FF, 0xFFABFF, 0xFF9EFF,
  0xFF94FF, 0xFF8AFF, 0xFF80FF, 0xFF75FF, 0xFF69FF, 0xFF5CFF, 0xFF4FFF, 0xFF42FF, 0xFF33FF, 0xFF21FF,
  0xFF00FF, 0xF700FF, 0xEA00FF, 0xE100FF, 0xD400FF, 0xCC00FF, 0xC400FF, 0xB700FF, 0xAE00FF, 0xA100FF,
  0x9900FF, 0x8C00FF, 0x8400FF, 0x7700FF, 0x6A00FF, 0x5E00FF, 0x5100FF, 0x4400FF, 0x3300FF, 0x1E00FF,
  0x0808FF, 0x171FFF, 0x212CFF, 0x2638FF, 0x2B41FF, 0x304FFF, 0x3358FF, 0x3665FF, 0x3870FF, 0x3B7CFF,
  0x3B86FF, 0x3B93FF, 0x3B9DFF, 0x38A9FF, 0x36B5FF, 0x33C2FF, 0x2ECEFF, 0x29DBFF, 0x21E9FF, 0x14F7FF,
  0x08FFFB, 0x17FFF0, 0x1FFFE5, 0x24FFDA, 0x29FFCD, 0x2BFFC3, 0x2EFFB6, 0x2EFFAB, 0x30FF9F, 0x30FF94,
  0x30FF87, 0x2EFF7B, 0x2EFF70, 0x2BFF67, 0x29FF5B, 0x26FF4E, 0x21FF42, 0x1CFF37, 0x14FF24, 0x0AFF12,
  0x1AFF00, 0x2FFF00, 0x40FF00, 0x51FF00, 0x5EFF00, 0x6AFF00, 0x77FF00, 0x80FF00, 0x8CFF00, 0x95FF00,
  0xA1FF00, 0xAAFF00, 0xB7FF00, 0xBFFF00, 0xC8FF00, 0xD4FF00, 0xDDFF00, 0xE6FF00, 0xF2FF00, 0xFBFF00,
  0xFFFB00, 0xFFF700, 0xFFEE00, 0xFFEA00, 0xFFE100, 0xFFD900, 0xFFD400, 0xFFCC00, 0xFFC800, 0xFFBF00,
  0xFFBB00, 0xFFB300, 0xFFAE00, 0xFFA600, 0xFFA100, 0xFF9900, 0xFF9500, 0xFF8C00, 0xFF8800, 0xFF8000,
  0xFA7D00, 0xF57600, 0xED6F00, 0xE66700, 0xDE6000, 0xD95E00, 0xD15700, 0xCC5200, 0xC44B00, 0xBD4500,
  0xB84000, 0xB03800, 0xAB3300, 0xA32E00, 0x9E2800, 0x992400, 0x911D00, 0x8C1700, 0x871000, 0x800000,
];
// The grey of clear ground in nowCOAST's infrared at an air temperature
// (deg F): the darkest tenth of its pixels at each temperature, read
// against the NWS's forecast on 2026-12-12 over the lower 48 (DESIGN.md).
// nowCOAST draws cold white and warm black, so the higher the grey, the
// colder what the satellite sees.
const IR_CLEAR = [[-20, 155], [0, 146], [20, 118], [40, 85], [60, 71], [80, 62], [100, 55]];
// Cloud tops: below this grey, warmer than about -20 C, low cloud; from
// it to the next, middle; colder than about -40 C, high cloud: cirrus,
// and the tops of storms.
const IR_MIDDLE = 148, IR_HIGH = 203;
// The no-temperature stand-in: clear ground at about 25 F.
const IR_CLEAR_UNKNOWN = 125;
const CLOUD_PAINT = { low: [[160, 172, 186], 0.55], middle: [[226, 230, 236], 0.72],
                      high: [[160, 205, 255], 0.85] };
// The paint by grey, blended from one kind to the next across the
// boundary, so a deck of cloud lying right at it is one even color and
// not a patchwork of JPEG's 8-pixel blocks.
const CLOUD_RAMP = (() => {
  const stops = [[IR_MIDDLE - 15, CLOUD_PAINT.low], [IR_MIDDLE + 15, CLOUD_PAINT.middle],
                 [IR_HIGH - 10, CLOUD_PAINT.middle], [IR_HIGH + 10, CLOUD_PAINT.high]];
  const lut = [];
  for (let g = 0; g < 256; g++) {
    let k = 0;
    while (k < stops.length - 1 && g > stops[k + 1][0]) k++;
    const [ga, [ca, aa]] = stops[k], [gb, [cb, ab]] = stops[Math.min(k + 1, stops.length - 1)];
    const t = gb === ga ? 0 : Math.max(0, Math.min(1, (g - ga) / (gb - ga)));
    lut.push([0, 1, 2].map((j) => Math.round(ca[j] + (cb[j] - ca[j]) * t)).concat(aa + (ab - aa) * t));
  }
  return lut;
})();
const OVER_REFRESH_MS = 5 * 60 * 1000;
const TEMP_BUCKET_MS = 30 * 60 * 1000;      // the unit asks the NWS every 30 minutes
const ROT_HOLD_MS = 60 * 1000;              // a touch, a key or an alert holds the rotation this long
const ROT_NAMES = { roads: "Roads", radar: "Radar", clouds: "Clouds", temperature: "Temperature" };
// The roads map joins the turn while the roads round the station are bad
// or about to be (Scott, 2026-12-12: "when there is a pertinent road
// condition alert, warning, watch, or the like within the region of the
// station, it should be included in the cycle"): one of these NWS alerts
// inside the Regional ring, or a highway in the ring reported Completely
// Covered or worse. Winter, ice, fog that hides the road, and water over it.
const ROAD_ALERTS = ["Blizzard Warning", "Winter Storm Warning", "Winter Storm Watch", "Ice Storm Warning",
                     "Winter Weather Advisory", "Snow Squall Warning", "Lake Effect Snow Warning",
                     "Freezing Rain Advisory", "Freezing Drizzle Advisory", "Freezing Fog Advisory",
                     "Dense Fog Advisory", "Flash Flood Warning"];
const ROAD_BAD = 3;                          // Completely Covered, Travel Not Advised, Impassable
const ROADS_WATCH_MS = 5 * 60 * 1000;        // the unit asks the DOTs every 10 minutes
const ROADS_DWELL = 2;                       // the roads map stays up this many times as long

const over = {
  info: null, timer: null,
  clouds: { on: false, shown: false, layer: null, key: "", painted: null },
  temperature: { on: false, shown: false, layer: null, key: "" },
  temps: { key: "", f: null },              // the temperature read out of its picture
};
const rot = { on: false, slides: [], i: 0, timer: null, holdUntil: 0, held: false,
              watch: { bad: [], timer: null } };

function irClear(f) {
  if (f <= IR_CLEAR[0][0]) return IR_CLEAR[0][1];
  for (let k = 1; k < IR_CLEAR.length; k++) {
    const [a, ga] = IR_CLEAR[k - 1], [b, gb] = IR_CLEAR[k];
    if (f <= b) return ga + (gb - ga) * (f - a) / (b - a);
  }
  return IR_CLEAR[IR_CLEAR.length - 1][1];
}

// How much colder than clear ground a pixel must look to be cloud: more
// in the cold, where clear snow on a still night runs colder than the
// air above it.
function irMargin(f) {
  return 18 + Math.max(0, 40 - f) * 0.25;
}

// The temperature (deg F) at each pixel of the NWS's picture, or NaN
// where it has none; then the gaps (the sea, Canada, Mexico) filled from
// the nearest known, on a coarse grid, so the clouds there are judged
// against the air nearby, not against nothing.
function readTemps(data, w, h) {
  const f = new Float32Array(w * h).fill(NaN);
  const seen = new Map();
  for (let i = 0, p = 0; p < w * h; p++, i += 4) {
    if (data[i + 3] < 200) continue;
    const rgb = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2];
    let v = seen.get(rgb);
    if (v === undefined) {
      let best = NaN, far = 40 * 40;
      for (let k = 0; k < NWS_TEMP.length; k++) {
        const c = NWS_TEMP[k];
        const d = (((c >> 16) & 255) - data[i]) ** 2 + (((c >> 8) & 255) - data[i + 1]) ** 2 +
                  ((c & 255) - data[i + 2]) ** 2;
        if (d < far) { far = d; best = NWS_TEMP_F0 + k; }
      }
      v = best;
      seen.set(rgb, v);
    }
    f[p] = v;
  }
  const S = 8, cw = Math.ceil(w / S), ch = Math.ceil(h / S);
  let grid = new Float32Array(cw * ch).fill(NaN);
  const sum = new Float32Array(cw * ch), n = new Uint32Array(cw * ch);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const v = f[y * w + x];
      if (v === v) { const c = ((y / S) | 0) * cw + ((x / S) | 0); sum[c] += v; n[c]++; }
    }
  }
  let empty = 0;
  for (let c = 0; c < grid.length; c++) { if (n[c]) grid[c] = sum[c] / n[c]; else empty++; }
  for (let pass = 0; empty && pass < 400; pass++) {
    const next = grid.slice();
    for (let y = 0; y < ch; y++) {
      for (let x = 0; x < cw; x++) {
        const c = y * cw + x;
        if (grid[c] === grid[c]) continue;
        let s = 0, k = 0;
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
          const xx = x + dx, yy = y + dy;
          if (xx < 0 || yy < 0 || xx >= cw || yy >= ch) continue;
          const v = grid[yy * cw + xx];
          if (v === v) { s += v; k++; }
        }
        if (k) { next[c] = s / k; empty--; }
      }
    }
    grid = next;
  }
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const p = y * w + x;
      if (f[p] !== f[p]) f[p] = grid[((y / S) | 0) * cw + ((x / S) | 0)];
    }
  }
  return f;
}

// Paints the infrared (RGBA, grey) in place: clear ground left out, cloud
// by how high its top is. temps: deg F a pixel, or null.
function paintClouds(ir, temps) {
  const counts = { low: 0, middle: 0, high: 0 };
  for (let i = 0, p = 0; i < ir.length; i += 4, p++) {
    const g = ir[i];
    const f = temps ? temps[p] : NaN;
    const clear = f === f ? irClear(f) : IR_CLEAR_UNKNOWN;
    const past = g - clear - (f === f ? irMargin(f) : 18);
    if (past <= 0) { ir[i + 3] = 0; continue; }
    counts[g >= IR_HIGH ? "high" : g >= IR_MIDDLE ? "middle" : "low"]++;
    const c = CLOUD_RAMP[g];
    ir[i] = c[0]; ir[i + 1] = c[1]; ir[i + 2] = c[2];
    ir[i + 3] = Math.round(255 * c[3] * Math.min(1, past / 25));
  }
  return counts;
}

function overBounds(info) {
  const [w, e, s, n] = info.box;
  return [[s, w], [n, e]];
}

// What the map shows now: the rotation's map while it runs, the panel's
// switches otherwise.
function layersNow() {
  if (rotRunning()) {
    const s = rot.slides[rot.i];
    return { radar: s === "radar", snow: s === "radar" && snow.on,
             clouds: s === "clouds", temperature: s === "temperature", roads: s === "roads" };
  }
  return { radar: radar.on, snow: snow.on, clouds: over.clouds.on, temperature: over.temperature.on,
           roads: false };
}

// Sets what is shown and asks only for what changed.
function applyLayers() {
  const want = layersNow();
  const r = radar.shown !== want.radar, s = snow.shown !== want.snow, rd = rot.roadsShown !== want.roads;
  radar.shown = want.radar;
  snow.shown = want.snow;
  over.clouds.shown = want.clouds;
  over.temperature.shown = want.temperature;
  rot.roadsShown = want.roads;
  if (r) radarRefresh();
  if (s) snowRefresh();
  if (rd) roadsRefresh();
  overRefresh();
}

// Asks this unit for the pictures' state now and every five minutes while
// one is shown; nothing is asked while neither is.
async function overRefresh() {
  clearTimeout(over.timer);
  const dark = basemap === "dark";
  const any = (over.clouds.shown || over.temperature.shown) && dark && settings.overlays;
  if (!any) {
    overShow("clouds", null, null);
    overShow("temperature", null, null);
    overSay(settings.overlays && (over.clouds.on || over.temperature.on) && !dark
            ? "Clouds and temperature: on the Dark map" : "");
    captionDraw();
    return;
  }
  try {
    over.info = await (await fetch("api/overlays", { cache: "no-store" })).json();
  } catch (e) {
    overSay("Clouds and temperature: SITREP did not answer");
  }
  overPlace();
  over.timer = setTimeout(overRefresh, OVER_REFRESH_MS);
}

function overPlace() {
  const info = over.info;
  if (!info) return;
  if (!info.available) {
    overShow("clouds", null, null);
    overShow("temperature", null, null);
    overSay("Clouds and temperature: " + (info.why || "not available"));
    return;
  }
  const now = Date.now();
  const cb = Math.floor(now / OVER_REFRESH_MS), tb = Math.floor(now / TEMP_BUCKET_MS);
  overShow("temperature", over.temperature.shown ? "t:" + tb : null, () => temperatureLayer(info, tb));
  overShow("clouds", over.clouds.shown ? "c:" + cb + ":" + tb : null, () => cloudsLayer(info, cb, tb));
  overSayNow();
  captionDraw();
}

// As radarShow: a picture taken off the map is kept, and put back when
// the same one is wanted, painted once.
function overShow(kind, key, make) {
  const o = over[kind];
  if (key === o.key) return;
  if (o.layer) {
    o.layer.remove();
    if (!key) o.parked = { key: o.key, layer: o.layer };
  }
  const back = key && o.parked && o.parked.key === key ? o.parked.layer : null;
  o.layer = key ? (back || make()).addTo(map) : null;
  if (key) o.parked = null;
  o.key = key || "";
}

function temperatureLayer(info, tb) {
  const img = L.imageOverlay("api/overlays/temperature.png?t=" + tb, overBounds(info),
                             { pane: "temperature", opacity: 0.55, interactive: false,
                               attribution: info.temperature.credit });
  img.on("load", overStatus);
  img.on("error", () => overSay("Temperature: no picture yet"));
  return img;
}

// The temperature read out of its picture, kept while the picture is.
async function tempsFor(tb, w, h) {
  if (over.temps.key === "t:" + tb) return over.temps.f;
  try {
    const img = await loadImage("api/overlays/temperature.png?t=" + tb);
    if (img.naturalWidth !== w || img.naturalHeight !== h) return null;
    over.temps = { key: "t:" + tb, f: readTemps(pixelsOf(img)[2].data, w, h) };
    return over.temps.f;
  } catch (e) {
    return null;
  }
}

// Nothing shows until the clouds are painted, so they never change color
// under the eye.
function cloudsLayer(info, cb, tb) {
  const group = L.layerGroup();
  (async () => {
    let img;
    try { img = await loadImage("api/overlays/clouds.jpg?t=" + cb); } catch (e) {
      overSay("Clouds: no picture yet");
      return;
    }
    const [canvas, g, data] = pixelsOf(img);
    const temps = await tempsFor(tb, canvas.width, canvas.height);
    const t0 = performance.now();
    over.clouds.painted = Object.assign(paintClouds(data.data, temps), { temps: !!temps });
    g.putImageData(data, 0, 0);
    over.clouds.paintMs = Math.round(performance.now() - t0);
    group.addLayer(new CanvasOverlay(canvas, overBounds(info),
                                     { pane: "clouds", interactive: false, className: "clouds",
                                       attribution: info.clouds.credit }));
    await overStatus();
  })();
  return group;
}

async function overStatus() {
  try { over.info = await (await fetch("api/overlays", { cache: "no-store" })).json(); } catch (e) { /* the next refresh says */ }
  overSayNow();
  captionDraw();
}

// How old, by SITREP's clock (the demo's runs on a saved day).
function overOld(t) {
  const now = picture && picture.time ? picture.time : Date.now() / 1000;
  const m = Math.max(0, Math.round((now - t) / 60));
  return m < 1 ? "just now" : m + " min old";
}

// The forecast hour as the clock on the wall says it.
function hourName(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "numeric", minute: d.getMinutes() ? "2-digit" : undefined });
}

function overText(kind) {
  const info = over.info;
  const o = info && info[kind];
  if (!o || !o.time) return null;
  if (kind === "clouds") {
    return "Clouds: GOES infrared, " + overOld(Date.parse(o.time) / 1000) +
           (o.error ? " (could not get a newer one)" : "") +
           (over.clouds.painted && !over.clouds.painted.temps ? "; without the temperature, so a rough guess" : "");
  }
  return "Temperature: NWS forecast for " + hourName(o.time) + (o.error ? " (could not get a newer one)" : "");
}

function overSayNow() {
  const lines = [];
  for (const k of ["clouds", "temperature"]) {
    if (!over[k].shown || rotRunning()) continue;
    lines.push(overText(k) || ROT_NAMES[k] + ": asking for the picture");
  }
  overSay(lines.join(" · "));
}

function overSay(text) {
  const say = document.getElementById("over-say");
  if (!say) return;
  say.textContent = text;
  say.title = text ? "Drawn by SITREP from the source named, not an official product." : "";
}

// After the ground changed, or at the start: everything shown asked
// for again, and the rotation's turn started over if it can run now.
function layersReset() {
  const want = layersNow();
  radar.shown = want.radar;
  snow.shown = want.snow;
  over.clouds.shown = want.clouds;
  over.temperature.shown = want.temperature;
  rot.roadsShown = want.roads;
  radarRefresh();
  snowRefresh();
  overRefresh();
  rotSay();
  clearTimeout(rot.timer);
  if (rot.on) rot.timer = setTimeout(rotStep, rotMs());
  captionDraw();
}

// The road conditions are drawn on Street always, and on the Dark map
// while the turn is on the roads map.
function roadsShown() {
  return !!settings.roads && (basemap === "street" || (rotRunning() && rot.slides[rot.i] === "roads"));
}

// Why the roads map is in the turn now, or null when it is not: the NWS's
// road alerts inside the Regional ring, nearest first, and the bad roads
// in it (roadsWatch).
function roadsSituation() {
  const r = settings.rotation || {};
  if (!r.roads || !settings.roads || !picture || !picture.station) return null;
  const alerts = picture.events
    .filter((e) => e.source === "nws" && (e.tier === "local" || e.tier === "regional") &&
                   ROAD_ALERTS.some((name) => (e.title || "").startsWith(name)))
    .sort((a, b) => (a.distance_km ?? 1e9) - (b.distance_km ?? 1e9));
  const bad = rot.watch.bad;
  return alerts.length || bad.length ? { alerts, bad } : null;
}

// Of a roads answer, the stretches inside the Regional ring that are
// Completely Covered or worse, on a report the state has kept fresh.
function roadsBad(info, st, km) {
  if (!info || !info.available) return [];
  const home = L.latLng(st.lat, st.lon);
  return info.segments.filter((s) => s.c >= ROAD_BAD && !s.stale &&
    s.line.some((part) => part.some((p) => home.distanceTo(p) <= km * 1000)));
}

// While this display rotates with the roads map chosen: the Regional
// ring's roads worse than seasonal, every 5 minutes, asked of the unit
// zoomed out, so it answers with those alone. The unit asks the DOTs for
// the whole region, as it does for Street, never the ring.
async function roadsWatch() {
  clearTimeout(rot.watch.timer);
  const r = settings.rotation || {};
  if (!rot.on || !r.roads || !settings.roads || !picture || !picture.station) {
    rot.watch.bad = [];
    return;
  }
  const st = picture.station, km = settings.regional_km;
  const dLat = km / 111.2, dLon = km / (111.2 * Math.max(0.05, Math.cos(st.lat * Math.PI / 180)));
  const q = new URLSearchParams({ s: (st.lat - dLat).toFixed(3), n: (st.lat + dLat).toFixed(3),
                                  w: (st.lon - dLon).toFixed(3), e: (st.lon + dLon).toFixed(3), z: "5" });
  let busy = false;
  try {
    const info = await (await fetch("api/roads?" + q, { cache: "no-store" })).json();
    if (info.available) rot.watch.bad = roadsBad(info, st, km);
    else busy = !!info.busy;
  } catch (e) { /* the last answer kept; asked again */ }
  rot.watch.timer = setTimeout(roadsWatch, busy ? 5000 : ROADS_WATCH_MS);
}

// What the caption says the roads map joined for.
function roadsWhy(sit) {
  if (!sit) return "";
  const parts = [];
  if (sit.alerts.length) {
    const a = sit.alerts[0];
    parts.push(a.title + (a.distance_km !== null && a.distance_km !== undefined ? ", " + distance(a.distance_km) : "") +
               (sit.alerts.length > 1 ? ", and " + (sit.alerts.length - 1) + " more" : ""));
  }
  if (sit.bad.length) {
    const worst = Math.max(...sit.bad.map((s) => s.c));
    parts.push(sit.bad.length + (sit.bad.length === 1 ? " stretch " : " stretches ") +
               (worst > ROAD_BAD ? "covered or worse, the worst " + ROAD_CLASS[worst][0] : "Completely Covered"));
  }
  return "In the turn for: " + parts.join("; ");
}

// --- the rotation ---

// The turn: the roads map first while something calls for it, then the
// standard maps chosen in Settings.
function rotSlides() {
  const r = settings.rotation || {};
  const standard = ["radar", "clouds", "temperature"].filter((k) => r[k] && (k === "radar" || settings.overlays));
  return (roadsSituation() ? ["roads"] : []).concat(standard);
}

function rotRunning() {
  return rot.on && rot.slides.length > 0 && basemap === "dark";
}

function rotSet(on) {
  rot.on = on;
  rot.slides = rotSlides();
  rot.i = 0;
  rot.holdUntil = 0;
  rot.held = false;
  clearTimeout(rot.timer);
  rotSay();
  applyLayers();
  roadsWatch();
  if (rot.on) rot.timer = setTimeout(rotStep, rotMs());
  captionDraw();
}

// How long the map up now stays: the roads map twice the rest.
function rotMs() {
  const each = Math.max(5, (settings.rotation && settings.rotation.seconds) || 20) * 1000;
  return rotRunning() && rot.slides[rot.i] === "roads" ? each * ROADS_DWELL : each;
}

// Held: by the Hold button, a touch or a key in the last minute, an alert
// being shown, a dialog or an event's popup open.
function rotHeld() {
  return rot.held || Date.now() < rot.holdUntil || !!monitor.visiting ||
         !!document.querySelector("dialog[open]") || !!(map._popup && map.hasLayer(map._popup));
}

// The next map in the turn, the turn worked out again each time: the
// roads map comes up next when it joins, and leaves once nothing calls
// for it. With no map to show, it looks again every 15 s.
function rotStep() {
  clearTimeout(rot.timer);
  if (!rot.on) return;
  if (rotRunning() && (rotHeld() || document.hidden)) {
    captionDraw();
    rot.timer = setTimeout(rotStep, 1000);
    return;
  }
  const was = rot.slides[rot.i], joined = !rot.slides.includes("roads");
  rot.slides = rotSlides();
  const at = rot.slides.indexOf(was);
  rot.i = !rot.slides.length || at < 0 || (joined && rot.slides[0] === "roads") ? 0 : (at + 1) % rot.slides.length;
  rotSay();
  applyLayers();
  captionDraw();
  rot.timer = setTimeout(rotStep, rotRunning() ? rotMs() : 15000);
}

function rotTouched(e) {
  if (!rotRunning()) return;
  if (e && e.target && e.target.closest && e.target.closest("#rot-cap")) return;
  rot.holdUntil = Date.now() + ROT_HOLD_MS;
  captionDraw();
}
for (const type of ["pointerdown", "wheel", "keydown"]) document.addEventListener(type, rotTouched, true);
// The ages said on the map and in the panel, kept current.
setInterval(() => { if (settings) { overSayNow(); captionDraw(); } }, 30000);

function rotSay() {
  const say = document.getElementById("rot-say");
  if (!say) return;
  if (!rot.on) { say.textContent = ""; return; }
  if (basemap !== "dark") say.textContent = "Rotate: on the Dark map";
  else if (!rot.slides.length) say.textContent = "Rotate: no maps chosen in Settings";
  else say.textContent = "";
}

// The caption on the map: which map this is, how old, and its key; while
// rotating, where it is in the turn and a Hold button.
function captionDraw() {
  const cap = document.getElementById("rot-cap");
  if (!cap) return;
  const running = rotRunning();
  const now = layersNow();
  const kinds = ["clouds", "temperature"].filter((k) => now[k] && basemap === "dark" && settings.overlays);
  if (!running && !kinds.length) { cap.hidden = true; return; }
  cap.hidden = false;
  // Centred, and never under the map's panel: as wide as the room left of it.
  const panel = document.querySelector(".mapctl");
  if (panel) {
    const m = map.getContainer().getBoundingClientRect(), p = panel.getBoundingClientRect();
    const room = Math.floor(2 * (p.left - (m.left + m.width / 2)) - 16);
    cap.style.maxWidth = room > 0 ? Math.max(240, Math.min(560, room)) + "px" : "";
  }
  const head = cap.querySelector(".rc-head");
  const body = cap.querySelector(".rc-body");
  head.replaceChildren();
  if (running) {
    const slide = rot.slides[rot.i];
    head.append(el("b", null, ROT_NAMES[slide]));
    head.append(el("span", "rc-n", (rot.i + 1) + " of " + rot.slides.length));
    const held = rotHeld();
    const why = rot.held ? "Held" : held ? "Holding" : "";
    if (why) head.append(el("span", "rc-held", why));
    const b = el("button", "rc-hold", rot.held ? "Go on" : "Hold");
    b.type = "button";
    b.title = rot.held ? "Go on showing the maps in turn" : "Stay on this map until Go on";
    b.addEventListener("click", () => {
      rot.held = !rot.held;
      if (!rot.held) rot.holdUntil = 0;
      captionDraw();
    });
    head.append(b);
  }
  const onRoads = running && rot.slides[rot.i] === "roads";
  const why = onRoads ? roadsWhy(roadsSituation()) : "";
  const sig = kinds.join(",") + "|" + (running ? rot.slides[rot.i] : "") + "|" +
              kinds.map((k) => overText(k) || "").join("|") + "|" + settings.units + "|" + why;
  if (body.dataset.sig === sig) { captionPlace(cap); return; }
  body.dataset.sig = sig;
  body.replaceChildren();
  if (running && rot.slides[rot.i] === "radar") {
    const r = document.getElementById("radar-say");
    body.append(el("div", "rc-say", r ? r.textContent : ""));
  }
  if (onRoads) {
    body.append(el("div", "rc-say rc-why", why));
    const key = el("div", "rc-key");
    for (const c of [1, 2, 3, 4, 5]) {
      const [label, color, , short] = ROAD_CLASS[c];
      const sw = el("i");
      sw.style.background = color;
      const row = el("span", "rk");
      row.title = label;
      row.append(sw, el("span", null, short));
      key.append(row);
    }
    key.title = "Each state DOT's winter report of its highways, gathered by Iowa DOT. Zoomed out, only " +
                "the roads worse than seasonal are drawn.";
    body.append(key);
  }
  for (const k of kinds) {
    body.append(el("div", "rc-say", overText(k) || ROT_NAMES[k] + ": asking for the picture"));
    body.append(k === "clouds" ? cloudKey() : tempKey());
  }
  captionPlace(cap);
}

// Where the caption would reach under the map's panel (a narrow map, the
// panel folded to its button on a 7-inch screen), it moves left into the
// room between the zoom buttons and the panel, as wide as that room.
function captionPlace(cap) {
  const panel = document.querySelector(".mapctl");
  cap.style.left = "";
  cap.style.transform = "";
  if (!panel) return;
  const m = map.getContainer().getBoundingClientRect(), p = panel.getBoundingClientRect();
  if (cap.getBoundingClientRect().right <= p.left - 8) return;
  const zoom = map.getContainer().querySelector(".leaflet-control-zoom");
  const lo = (zoom ? zoom.getBoundingClientRect().right : m.left) + 8 - m.left;
  const hi = p.left - 8 - m.left;
  cap.style.maxWidth = Math.max(160, hi - lo) + "px";
  cap.style.transform = "none";
  cap.style.left = Math.max(lo, hi - cap.getBoundingClientRect().width) + "px";
}

function cloudKey() {
  const key = el("div", "rc-key");
  for (const kind of ["low", "middle", "high"]) {
    const [c, a] = CLOUD_PAINT[kind];
    const sw = el("i");
    sw.style.background = "rgba(" + c.join(",") + "," + a + ")";
    const row = el("span", "rk");
    row.append(sw, el("span", null, kind[0].toUpperCase() + kind.slice(1)));
    key.append(row);
  }
  key.title = "From the infrared: the colder a cloud's top, the higher the cloud. Low: warmer than " +
              "about -20 C; high: colder than about -40 C, cirrus and the tops of storms. Clear ground " +
              "is left out where it is about as warm as the air; fog and low cloud as warm as the ground " +
              "cannot be told from it.";
  return key;
}

// A bar of the NWS's colors from -20 to 100 F, marked in the display's
// units: Fahrenheit with miles, Celsius with kilometers.
function tempKey() {
  const key = el("div", "rc-key rc-temp");
  const lo = -20, hi = 100;
  const stops = [];
  for (let f = lo; f <= hi; f += 10) {
    const c = NWS_TEMP[f - NWS_TEMP_F0];
    stops.push("#" + c.toString(16).padStart(6, "0") + " " + Math.round((f - lo) / (hi - lo) * 100) + "%");
  }
  const bar = el("div", "rc-bar");
  bar.style.background = "linear-gradient(to right, " + stops.join(", ") + ")";
  const marks = el("div", "rc-marks");
  const metric = settings.units === "km";
  const at = metric ? [-25, -10, 0, 10, 20, 30] : [-20, 0, 32, 60, 80, 100];
  for (const v of at) {
    const f = metric ? v * 9 / 5 + 32 : v;
    const m = el("span", null, v + "°" + (v === at[at.length - 1] ? (metric ? "C" : "F") : ""));
    m.style.left = ((f - lo) / (hi - lo) * 100) + "%";
    marks.append(m);
  }
  key.append(bar, marks);
  key.title = "The NWS's forecast air temperature, its own colors";
  return key;
}
