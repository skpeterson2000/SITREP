// Clouds, temperature and wind (sitrep/overlays.py), and the rotation: a
// display that shows its maps in turn (Scott, 2026-12-12). The
// temperature is the NWS's over the US and Environment Canada's beyond
// it, painted in the NWS's colors; the wind is Environment Canada's,
// drawn here as arrows (Scott, 2026-12-13).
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
const ROT_NAMES = { world: "World", roads: "Roads", radar: "Radar", clouds: "Clouds", temperature: "Temperature", wind: "Wind" };
const MODEL_BUCKET_MS = 60 * 60 * 1000;     // Environment Canada's grids are by the hour
const GRID_MISSING = -32768;
// The wind's arrows: one every WIND_GAP screen pixels, colored by speed in
// the display's units, the bands' upper edges (the last has none).
const WIND_GAP = 46;
// The wind in motion (Scott, 2026-12-16: "animate it so it shows the
// different wind speeds represented by the speed of the reported wind in
// an area"): streaks that drift the way the wind blows, each as fast on
// the screen as the wind is where it is. pxPerMs: screen pixels a second
// for each m/s of wind, so 10 mph is about 22 pixels a second and 40 mph
// about 88, at any zoom. A few frames a second and no fading trails, to
// spare a Pi: each frame is one wipe and a few hundred short lines.
const WIND_FLOW = { fps: 15, pxPerMs: 4.9, cell: 24, each: 2600, most: 900,
                    life: [2.5, 5], tail: 0.3, tailMin: 5, calm: 0.45 };
const WIND_BANDS = {
  mph: [[5, "#7f8ea8"], [15, "#5fb3ff"], [25, "#3fe08a"], [35, "#ffd23f"], [50, "#ff8c2e"], [Infinity, "#ff4d6d"]],
  "km/h": [[10, "#7f8ea8"], [25, "#5fb3ff"], [40, "#3fe08a"], [55, "#ffd23f"], [80, "#ff8c2e"], [Infinity, "#ff4d6d"]],
};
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
  clouds: { on: false, shown: false, layer: null, key: "", painted: null, relief: null },
  temperature: { on: false, shown: false, layer: null, key: "" },
  wind: { on: false, shown: false, layer: null, key: "" },
  temps: { key: "", job: null, filled: false },   // the temperature picture, painted, and read
};
const rot = { on: false, slides: [], i: 0, timer: null, holdUntil: 0, held: false,
              watch: { bad: [], timer: null },
              away: null };     // the view left for the world map, to go back to: { center, zoom }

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

// The clouds' relief (Scott, 2026-12-16: "I'd like the cloud screen to
// appear more volumetric"). The infrared's grey is how cold a top is,
// which is how high it stands, so it is lit as a hillshade is: the sun
// low in the northwest, a map's convention, the slopes that face it
// brighter, the ones turned away darker, and a taller cloud's shadow
// laid on the lower cloud and the ground to its southeast.
const RELIEF = { blur: 2, slope: 0.055, lit: 0.34, dark: 0.5,
                 reach: 7, drop: 5, cast: 0.03, castMost: 0.55, ground: 0.5 };

// The grey, smoothed over a few pixels each way, so the relief follows
// the clouds and not JPEG's 8-pixel blocks.
function reliefHeights(ir, w, h) {
  const n = w * h, r = RELIEF.blur, a = new Float32Array(n), b = new Float32Array(n);
  for (let p = 0, i = 0; p < n; p++, i += 4) a[p] = ir[i];
  for (const [src, dst, step, across, along] of [[a, b, 1, w, h], [b, a, w, h, w]]) {
    for (let line = 0; line < along; line++) {
      const at = step === 1 ? line * w : line;
      let sum = 0, k = 0;
      for (let x = 0; x < Math.min(r, across); x++) { sum += src[at + x * step]; k++; }
      for (let x = 0; x < across; x++) {
        if (x + r < across) { sum += src[at + (x + r) * step]; k++; }
        if (x - r - 1 >= 0) { sum -= src[at + (x - r - 1) * step]; k--; }
        dst[at + x * step] = sum / k;
      }
    }
  }
  return a;
}

// How strongly the clouds are lit and shaded: the unit's setting
// ([display] cloud_relief; Scott, 2026-12-16: "a slider in settings to
// adjust it to the user's taste"), or what the Settings dialog's slider
// is being tried at. 0 is flat, 1 as first drawn.
function reliefNow() {
  const v = over.clouds.relief === null ? settings.cloud_relief : over.clouds.relief;
  return typeof v === "number" && v >= 0 ? v : 1;
}

// Paints the infrared (RGBA, grey) in place: clear ground left out, cloud
// by how high its top is. temps: deg F a pixel, or null. With the
// picture's width and height the clouds are lit and cast their shadows,
// `much` times as strongly as RELIEF says; without, or at 0, they are flat.
function paintClouds(ir, temps, w, h, much) {
  const counts = { low: 0, middle: 0, high: 0 };
  if (much === undefined) much = 1;
  const relief = w > 2 && h > 2 && much > 0 ? reliefHeights(ir, w, h) : null;
  const R = { reach: RELIEF.reach, drop: RELIEF.drop, slope: RELIEF.slope, ground: RELIEF.ground,
              lit: RELIEF.lit * much, dark: Math.min(0.9, RELIEF.dark * much),
              cast: RELIEF.cast * much, castMost: Math.min(0.85, RELIEF.castMost * Math.max(1, much)) };
  for (let i = 0, p = 0; i < ir.length; i += 4, p++) {
    const g = ir[i];
    const f = temps ? temps[p] : NaN;
    const clear = f === f ? irClear(f) : IR_CLEAR_UNKNOWN;
    const past = g - clear - (f === f ? irMargin(f) : 18);
    // What stands toward the sun, higher than this pixel by more than
    // the sun's slope, shades it. Clear ground counts as its own grey.
    let shadow = 0;
    if (relief) {
      const x = p % w, y = (p / w) | 0, here = past > 0 ? relief[p] : clear;
      for (let s = 1; s <= R.reach && x - s >= 0 && y - s >= 0; s++) {
        const over = relief[p - s * (w + 1)] - here - s * R.drop;
        if (over > shadow) shadow = over;
      }
      shadow = Math.min(R.castMost, shadow * R.cast);
    }
    if (past <= 0) {
      // The shadow on the ground: black, as dark as the cloud is tall.
      ir[i] = ir[i + 1] = ir[i + 2] = 0;
      ir[i + 3] = Math.round(255 * shadow * R.ground);
      continue;
    }
    counts[g >= IR_HIGH ? "high" : g >= IR_MIDDLE ? "middle" : "low"]++;
    const c = CLOUD_RAMP[g];
    let k = 1;
    if (relief) {
      const x = p % w, y = (p / w) | 0;
      const dx = relief[x < w - 1 ? p + 1 : p] - relief[x > 0 ? p - 1 : p];
      const dy = relief[y < h - 1 ? p + w : p] - relief[y > 0 ? p - w : p];
      const tilt = Math.max(-1, Math.min(1, (dx + dy) * R.slope));   // rising to the southeast faces the sun
      k = (tilt > 0 ? 1 + tilt * R.lit : 1 + tilt * R.dark) * (1 - shadow);
    }
    ir[i] = Math.min(255, c[0] * k); ir[i + 1] = Math.min(255, c[1] * k); ir[i + 2] = Math.min(255, c[2] * k);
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
  if (monitor.wx) {       // a weather alert's visit: its maps in turn (app.js)
    const s = monitor.wx.maps[monitor.wx.i];
    return { radar: s === "radar", snow: s === "radar" && (snow.on || monitor.wx.family === "winter"),
             clouds: s === "clouds", temperature: s === "temperature", wind: s === "wind", roads: false };
  }
  if (rotRunning()) {
    const s = rot.slides[rot.i];
    return { radar: s === "radar", snow: s === "radar" && snow.on,
             clouds: s === "clouds", temperature: s === "temperature", wind: s === "wind", roads: s === "roads" };
  }
  return { radar: radar.on, snow: snow.on, clouds: over.clouds.on, temperature: over.temperature.on,
           wind: over.wind.on, roads: false };
}

// Sets what is shown and asks only for what changed.
function applyLayers() {
  const want = layersNow();
  const r = radar.shown !== want.radar, s = snow.shown !== want.snow, rd = rot.roadsShown !== want.roads;
  radar.shown = want.radar;
  snow.shown = want.snow;
  over.clouds.shown = want.clouds;
  over.temperature.shown = want.temperature;
  over.wind.shown = want.wind;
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
  const any = (over.clouds.shown || over.temperature.shown || over.wind.shown) && dark && settings.overlays;
  if (!any) {
    overShow("clouds", null, null);
    overShow("temperature", null, null);
    overShow("wind", null, null);
    overSay(settings.overlays && (over.clouds.on || over.temperature.on || over.wind.on) && !dark
            ? "Clouds, temperature and wind: on the Dark map" : "");
    captionDraw();
    return;
  }
  try {
    over.info = await (await fetch("api/overlays", { cache: "no-store" })).json();
  } catch (e) {
    overSay("Clouds, temperature and wind: SITREP did not answer");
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
    overShow("wind", null, null);
    overSay("Clouds, temperature and wind: " + (info.why || "not available"));
    return;
  }
  const now = Date.now();
  const cb = Math.floor(now / OVER_REFRESH_MS), tb = Math.floor(now / TEMP_BUCKET_MS);
  const mb = Math.floor(now / MODEL_BUCKET_MS);
  overShow("temperature", over.temperature.shown ? "t:" + tb + ":" + mb : null, () => temperatureLayer(info, tb, mb));
  overShow("clouds", over.clouds.shown ? "c:" + cb + ":" + tb + ":" + mb + ":" + reliefNow() : null, () => cloudsLayer(info, cb, tb, mb));
  overShow("wind", over.wind.shown ? "w:" + mb : null, () => windLayer(info, mb));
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

// A grid from the unit (sitrep/overlays.py): its shape, and each named
// field as an Int16Array of tenths.
async function gridGet(kind, mb, fields) {
  const g = await (await fetch("api/overlays/" + kind + ".json?t=" + mb)).json();
  if (!g || !g.cols || g.error) throw new Error((g && g.error) || "no grid");
  for (const k of fields) {
    const bytes = Uint8Array.from(atob(g[k]), (c) => c.charCodeAt(0));
    g[k] = new Int16Array(bytes.buffer);
  }
  return g;
}

// A field of a grid at a place, blended between the four grid points
// round it, in its own units; NaN outside the grid or where it has none.
function gridAt(g, field, lat, lon) {
  const gx = (lon - g.west) / g.dx - 0.5, gy = (g.north - lat) / g.dy - 0.5;
  if (gx < 0 || gy < 0 || gx > g.cols - 1 || gy > g.rows - 1) return NaN;
  const x0 = Math.floor(gx), y0 = Math.floor(gy);
  const x1 = Math.min(x0 + 1, g.cols - 1), y1 = Math.min(y0 + 1, g.rows - 1);
  const a = g[field], tx = gx - x0, ty = gy - y0;
  const q = [a[y0 * g.cols + x0], a[y0 * g.cols + x1], a[y1 * g.cols + x0], a[y1 * g.cols + x1]];
  if (q.includes(GRID_MISSING)) {
    const v = q[(ty < 0.5 ? 0 : 2) + (tx < 0.5 ? 0 : 1)];
    return v === GRID_MISSING ? NaN : v / 10;
  }
  return ((q[0] * (1 - tx) + q[1] * tx) * (1 - ty) + (q[2] * (1 - tx) + q[3] * tx) * ty) / 10;
}

// Fills, in place, every pixel of the NWS's picture it left empty (Canada,
// Mexico, the sea) from Environment Canada's temperature, in the NWS's
// colors. Returns how many it filled.
function fillTemps(data, w, h, box, g) {
  const R = 6378137, rad = Math.PI / 180;
  const [west, east, south, north] = box;
  const y0 = R * Math.log(Math.tan(Math.PI / 4 + south * rad / 2));
  const y1 = R * Math.log(Math.tan(Math.PI / 4 + north * rad / 2));
  const lons = new Float64Array(w);
  for (let x = 0; x < w; x++) lons[x] = west + (east - west) * (x + 0.5) / w;
  let filled = 0;
  for (let y = 0; y < h; y++) {
    const lat = Math.atan(Math.sinh((y1 - (y + 0.5) / h * (y1 - y0)) / R)) / rad;
    for (let x = 0, i = y * w * 4; x < w; x++, i += 4) {
      if (data[i + 3] >= 200) continue;
      const c = gridAt(g, "t", lat, lons[x]);
      if (c !== c) continue;
      const k = Math.max(0, Math.min(NWS_TEMP.length - 1, Math.round(c * 9 / 5 + 32) - NWS_TEMP_F0));
      const rgb = NWS_TEMP[k];
      data[i] = rgb >> 16; data[i + 1] = (rgb >> 8) & 255; data[i + 2] = rgb & 255; data[i + 3] = 255;
      filled++;
    }
  }
  return filled;
}

// The temperature picture: the NWS's over the US, Environment Canada's
// beyond it, painted once and kept, with the temperature read out of it
// for the clouds. Either source alone still makes a picture.
function tempPicture(info, tb, mb) {
  const key = "t:" + tb + ":" + mb;
  if (over.temps.key === key && over.temps.job) return over.temps.job;
  const job = (async () => {
    const [w, h] = info.size;
    const [img, g] = await Promise.all([
      loadImage("api/overlays/temperature.png?t=" + tb).catch(() => null),
      gridGet("canada", tb + "-" + mb, ["t"]).catch(() => null)]);
    if (!img && !g) return null;
    const canvas = document.createElement("canvas");
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (img && img.naturalWidth === w && img.naturalHeight === h) ctx.drawImage(img, 0, 0);
    const data = ctx.getImageData(0, 0, w, h);
    const filled = g ? fillTemps(data.data, w, h, info.box, g) : 0;
    ctx.putImageData(data, 0, 0);
    over.temps.filled = filled > 0;
    return { canvas, f: readTemps(data.data, w, h) };
  })();
  over.temps = { key, job, filled: false };
  return job;
}

function temperatureLayer(info, tb, mb) {
  const group = L.layerGroup();
  (async () => {
    const pic = await tempPicture(info, tb, mb);
    if (!pic) { overSay("Temperature: no picture yet"); return; }
    group.addLayer(new CanvasOverlay(pic.canvas, overBounds(info),
                                     { pane: "temperature", opacity: 0.55, interactive: false,
                                       attribution: info.temperature.credit +
                                         (over.temps.filled ? "; " + info.canada.credit : "") }));
    await overStatus();
  })();
  return group;
}

// The temperature read out of its picture, kept while the picture is.
async function tempsFor(info, tb, mb, w, h) {
  const pic = await tempPicture(info, tb, mb);
  return pic && pic.canvas.width === w && pic.canvas.height === h ? pic.f : null;
}

// The wind's speed in the display's units, from m/s.
function windUnits() {
  return settings.units === "km" ? "km/h" : "mph";
}
function windSpeed(ms) {
  return ms * (settings.units === "km" ? 3.6 : 2.23694);
}
function windColor(v) {
  for (const [top, color] of WIND_BANDS[windUnits()]) if (v < top) return color;
  return WIND_BANDS[windUnits()].at(-1)[1];
}

// Arrows the way the wind blows, one every WIND_GAP pixels of the screen,
// drawn again after every move, so they stay sharp and evenly spaced at
// any zoom. Hidden while the map zooms.
const WindLayer = L.Layer.extend({
  initialize(grid, opts) { this._g = grid; L.setOptions(this, opts); },
  onAdd(m) {
    this._c = L.DomUtil.create("canvas", "wind-arrows");
    this._c.style.pointerEvents = "none";
    this.getPane().appendChild(this._c);
    this._f = L.DomUtil.create("canvas", "wind-flow");
    this._f.style.pointerEvents = "none";
    this.getPane().appendChild(this._f);
    this._parts = [];
    if (settings.wind_motion !== false) {
      this._last = performance.now();
      this._timer = setInterval(() => {
        const now = performance.now(), dt = Math.min(0.2, (now - this._last) / 1000);
        this._last = now;
        if (!document.hidden && this._f.style.visibility !== "hidden") { this._step(dt); this._paint(); }
      }, 1000 / WIND_FLOW.fps);
    }
    m.on("moveend zoomend resize viewreset", this._draw, this);
    m.on("zoomstart", this._hide, this);
    this._draw();
  },
  onRemove(m) {
    m.off("moveend zoomend resize viewreset", this._draw, this);
    m.off("zoomstart", this._hide, this);
    clearInterval(this._timer);
    this._c.remove();
    this._f.remove();
  },
  getAttribution() { return this.options.attribution; },
  _hide() { this._c.style.visibility = this._f.style.visibility = "hidden"; },
  // The wind across the screen, sampled once for each view on a grid of
  // WIND_FLOW.cell pixels, in screen pixels a second: east is +x, north -y.
  _field(size) {
    const F = WIND_FLOW, m = this._map, g = this._g;
    const cols = Math.ceil(size.x / F.cell), rows = Math.ceil(size.y / F.cell);
    const vx = new Float32Array(cols * rows).fill(NaN), vy = new Float32Array(cols * rows);
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const ll = m.containerPointToLatLng([(c + 0.5) * F.cell, (r + 0.5) * F.cell]);
        const u = gridAt(g, "u", ll.lat, ll.lng), v = gridAt(g, "v", ll.lat, ll.lng);
        if (u !== u || v !== v) continue;
        vx[r * cols + c] = u * F.pxPerMs; vy[r * cols + c] = -v * F.pxPerMs;
      }
    }
    this._fl = { cols: cols, rows: rows, vx: vx, vy: vy, w: size.x, h: size.y };
    const want = settings.wind_motion === false ? 0 : Math.min(F.most, Math.round(size.x * size.y / F.each));
    this._parts = [];
    for (let k = 0; k < want; k++) this._parts.push(this._born({}, true));
  },
  // The wind at a point of the screen, [x, y] in pixels a second, or null
  // where there is none known, the map's panel or caption is, or it is calm.
  _windAt(x, y) {
    const fl = this._fl;
    if (!fl || x < 0 || y < 0 || x >= fl.w || y >= fl.h) return null;
    if (this._keepOut.some(([l, t, r, b]) => x > l && x < r && y > t && y < b)) return null;
    const i = ((y / WIND_FLOW.cell) | 0) * fl.cols + ((x / WIND_FLOW.cell) | 0);
    const vx = fl.vx[i], vy = fl.vy[i];
    if (vx !== vx || Math.hypot(vx, vy) < WIND_FLOW.calm * WIND_FLOW.pxPerMs) return null;
    return [vx, vy];
  },
  _born(p, anyAge) {
    const [a, b] = WIND_FLOW.life;
    p.x = Math.random() * this._fl.w; p.y = Math.random() * this._fl.h;
    p.life = a + Math.random() * (b - a);
    p.age = anyAge ? Math.random() * p.life : 0;
    p.vx = p.vy = 0;
    return p;
  },
  // Each streak a step on, dt seconds of the wind where it is; one that
  // has had its time, left the screen or reached no wind starts again
  // somewhere else.
  _step(dt) {
    for (const p of this._parts) {
      p.age += dt;
      const w = p.age < p.life ? this._windAt(p.x, p.y) : null;
      if (!w) { this._born(p, false); continue; }
      p.vx = w[0]; p.vy = w[1];
      p.x += w[0] * dt; p.y += w[1] * dt;
    }
  },
  // The streaks: a short white line behind each, longer the faster it
  // goes, faint when new and when nearly done.
  _paint() {
    const fl = this._fl, c = this._f;
    if (!fl) return;
    const ctx = c.getContext("2d"), dpr = window.devicePixelRatio || 1, F = WIND_FLOW;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, fl.w, fl.h);
    ctx.lineCap = "round"; ctx.lineWidth = 1.6; ctx.strokeStyle = "#fff";
    const paths = [new Path2D(), new Path2D(), new Path2D()];
    for (const p of this._parts) {
      const sp = Math.hypot(p.vx, p.vy);
      if (!sp) continue;
      const tail = Math.max(F.tailMin, sp * F.tail) / sp;
      const fade = Math.sin(Math.PI * p.age / p.life);
      const path = paths[fade < 0.35 ? 0 : fade < 0.75 ? 1 : 2];
      path.moveTo(p.x - p.vx * tail, p.y - p.vy * tail); path.lineTo(p.x, p.y);
    }
    [0.25, 0.55, 0.9].forEach((a, k) => { ctx.globalAlpha = a; ctx.stroke(paths[k]); });
    ctx.globalAlpha = 1;
  },
  _draw() {
    const m = this._map, c = this._c, g = this._g;
    if (!m) return;
    const size = m.getSize(), dpr = window.devicePixelRatio || 1;
    c.width = Math.round(size.x * dpr); c.height = Math.round(size.y * dpr);
    c.style.width = size.x + "px"; c.style.height = size.y + "px";
    L.DomUtil.setPosition(c, m.containerPointToLayerPoint([0, 0]));
    const f = this._f;
    f.width = c.width; f.height = c.height;
    f.style.width = c.style.width; f.style.height = c.style.height;
    L.DomUtil.setPosition(f, m.containerPointToLayerPoint([0, 0]));
    const ctx = c.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    // Not under the map's panel or its caption, whose words the lines
    // would cross: their boxes, in the map's own pixels, with room for an arrow.
    const at = m.getContainer().getBoundingClientRect();
    const keepOut = [...document.querySelectorAll(".mapctl, #rot-cap")]
      .filter((e) => !e.hidden && e.offsetParent)
      .map((e) => e.getBoundingClientRect())
      .map((r) => [r.left - at.left - 18, r.top - at.top - 18, r.right - at.left + 18, r.bottom - at.top + 18]);
    this._keepOut = keepOut;
    this._field(size);
    let n = 0;
    for (let y = WIND_GAP / 2; y < size.y; y += WIND_GAP) {
      for (let x = WIND_GAP / 2; x < size.x; x += WIND_GAP) {
        if (keepOut.some(([l, t, r, b]) => x > l && x < r && y > t && y < b)) continue;
        const ll = m.containerPointToLatLng([x, y]);
        const u = gridAt(g, "u", ll.lat, ll.lng), v = gridAt(g, "v", ll.lat, ll.lng);
        if (u !== u || v !== v) continue;
        const speed = windSpeed(Math.hypot(u, v));
        ctx.strokeStyle = ctx.fillStyle = windColor(speed);
        n++;
        if (speed < 1) {                       // calm: a ring, no way to point
          ctx.lineWidth = 1.5;
          ctx.beginPath(); ctx.arc(x, y, 3, 0, 2 * Math.PI); ctx.stroke();
          continue;
        }
        // Web Mercator keeps angles: east is +x, north is -y.
        const a = Math.atan2(-v, u), len = Math.min(34, 16 + speed * 0.5);
        const dx = Math.cos(a) * len / 2, dy = Math.sin(a) * len / 2;
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x - dx, y - dy); ctx.lineTo(x + dx, y + dy); ctx.stroke();
        const hx = x + dx, hy = y + dy, s = 6;
        ctx.beginPath();
        ctx.moveTo(hx, hy);
        ctx.lineTo(hx - s * Math.cos(a - 0.45), hy - s * Math.sin(a - 0.45));
        ctx.lineTo(hx - s * Math.cos(a + 0.45), hy - s * Math.sin(a + 0.45));
        ctx.closePath(); ctx.fill();
      }
    }
    this.drawn = n;
    c.style.visibility = f.style.visibility = "";
  },
});

function windLayer(info, mb) {
  const group = L.layerGroup();
  (async () => {
    let g;
    try { g = await gridGet("wind", mb, ["u", "v"]); } catch (e) {
      overSay("Wind: no forecast yet");
      return;
    }
    const arrows = new WindLayer(g, { pane: "wind", attribution: info.wind.credit });
    group.addLayer(arrows);
    await overStatus();
    arrows._draw();             // again, clear of the caption now drawn
  })();
  return group;
}

// Nothing shows until the clouds are painted, so they never change color
// under the eye.
function cloudsLayer(info, cb, tb, mb) {
  const group = L.layerGroup();
  (async () => {
    let img;
    try { img = await loadImage("api/overlays/clouds.jpg?t=" + cb); } catch (e) {
      overSay("Clouds: no picture yet");
      return;
    }
    const [canvas, g, data] = pixelsOf(img);
    const temps = await tempsFor(info, tb, mb, canvas.width, canvas.height);
    const t0 = performance.now();
    over.clouds.painted = Object.assign(paintClouds(data.data, temps, canvas.width, canvas.height, reliefNow()), { temps: !!temps });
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
  if (kind === "wind") {
    return "Wind: Environment Canada forecast for " + hourName(o.time) + ", 10 m up" +
           (o.error ? " (could not get a newer one)" : "");
  }
  const ca = info.canada && info.canada.time && over.temps.filled
    ? "; beyond the US, Environment Canada's" : "";
  return "Temperature: NWS forecast for " + hourName(o.time) + ca + (o.error ? " (could not get a newer one)" : "");
}

function overSayNow() {
  const lines = [];
  for (const k of ["clouds", "temperature", "wind"]) {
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
  over.wind.shown = want.wind;
  rot.roadsShown = want.roads;
  radarRefresh();
  snowRefresh();
  overRefresh();
  rotSay();
  clearTimeout(rot.timer);
  worldApply();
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

// --- the world map, in the turn while something great is happening ---
// Scott, 2026-12-17, asked what would bring a global or earthquake map
// into the turn; nothing did. This is the one map of the rotation that
// moves the view: the whole world, with only what it is up for on it, an
// earthquake of magnitude 6 or more (or the USGS's orange or red) or a
// disaster GDACS rates orange or red, that began in the last two days.
// Only what is new: on the day this was written GDACS held two orange
// droughts, months old, that would have kept the map in the turn for
// good, and the world's weather services ten "extreme" warnings, fog
// among them, as on any day. It joins the turn while there is one and
// leaves when there is none, as the roads map does, so a quiet world
// costs nothing:
// the view is left and come back to without a flight, since a flight at
// world zoom is what costs a Pi its frames, and the view the person
// chose is the one saved for next time, never this one.
const WORLD_NEW_MS = 48 * 3600 * 1000;
function worldCounts(ev) {
  if (ev.lat === null || !picture) return false;
  if (ev.source !== "usgs" && ev.source !== "gdacs") return false;
  return ev.severity >= 3 && (picture.time - ev.time) * 1000 <= WORLD_NEW_MS;
}

function worldSituation() {
  const r = settings.rotation || {};
  if (!r.world || !picture) return [];
  return picture.events.filter(worldCounts).sort((a, b) => b.severity - a.severity || b.time - a.time);
}

function worldWhy(evs) {
  if (!evs.length) return "";
  const first = evs[0];
  return "In the turn for: " + first.title + (first.country && first.place ? ", " + first.place.split(", ").pop() : "") +
         (evs.length > 1 ? ", and " + (evs.length - 1) + " more" : "");
}

// The view for the map now up: the world while its map is, the person's
// own again after. Called whenever the turn moves or stops.
function worldApply() {
  // A feed in review on the world (Quakes, app.js feedWorld) comes before
  // the turn's world map: somebody chose it.
  const why = feedWorld() ? "feed" : rotRunning() && rot.slides[rot.i] === "world" ? "turn" : "";
  const frame = () => {
    if (why === "feed") worldFit();
    else map.fitBounds([[-55, -168], [72, 178]], { animate: false });
  };
  if (why && !rot.away) {
    // The view to come back to is the person's own. While the monitor is
    // on a visit, flying back from one, or left where a visit was
    // touched, the map is not on it: a chip pressed then took the visited
    // place for the person's view, and the map went back to California
    // when the Quakes panel put itself away (2026-12-31).
    const own = monitor.home || monitor.back || (monitor.stray && monitor.stray.view) || null;
    if (own) strayDrop();
    rot.away = { center: own ? own.center : map.getCenter(), zoom: own ? own.zoom : map.getZoom(), tier: tier, why: why };
    map.closePopup();
    frame();
  } else if (why && rot.away.why !== why) {
    rot.away.why = why;
    frame();
  } else if (!why && rot.away) {
    const back = rot.away;
    // A tab chosen while the world was up is framed now; else the view left.
    if (back.tier !== tier) zoomTo(tier, false);
    else map.setView(back.center, back.zoom, { animate: false });
    rot.away = null;        // after the move, so the move itself is not saved as the person's view
  } else {
    return;
  }
  if (picture) { drawMarkers(); drawList(); }
}

// --- the rotation ---

// The turn: the roads map first while something calls for it, then the
// standard maps chosen in Settings.
function rotSlides() {
  const r = settings.rotation || {};
  const standard = ["radar", "clouds", "temperature", "wind"].filter((k) => r[k] && (k === "radar" || settings.overlays));
  return (worldSituation().length ? ["world"] : []).concat(roadsSituation() ? ["roads"] : [], standard);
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
  worldApply();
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
  rot.i = !rot.slides.length || at < 0 || (joined && rot.slides.includes("roads")) ? Math.max(0, rot.slides.indexOf("roads"))
    : (at + 1) % rot.slides.length;
  rotSay();
  applyLayers();
  worldApply();
  captionDraw();
  rot.timer = setTimeout(rotStep, rotRunning() ? rotMs() : 15000);
}

// A map chosen by hand, one back or one on in the turn as it stands: it
// stays until Go on, as with Hold. Scott, 2026-12-22: "if a user fails to
// reach the machine in time to hold a particular screen, how do they
// navigate back to it?"
function rotGo(d) {
  if (!rotRunning()) return;
  const n = rot.slides.length;
  rot.i = (rot.i + d + n) % n;
  rot.held = true;
  rotSay();
  applyLayers();
  worldApply();
  captionDraw();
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
// rotating, where it is in the turn, a button back and one on, and Hold.
function captionDraw() {
  const cap = document.getElementById("rot-cap");
  if (!cap) return;
  const wx = monitor.wx;          // a weather alert's visit shows its own maps, not the turn's
  const running = !wx && rotRunning();
  const now = layersNow();
  const kinds = ["clouds", "temperature", "wind"].filter((k) => now[k] && basemap === "dark" && settings.overlays);
  if (!running && !kinds.length && !wx) { cap.hidden = true; return; }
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
  if (wx) {
    head.append(el("b", null, ROT_NAMES[wx.maps[wx.i]]));
    head.append(el("span", "rc-n", (wx.i + 1) + " of " + wx.maps.length));
    const ev = picture && picture.events.find((e) => e.key === monitor.visiting);
    if (ev) head.append(el("span", "rc-held", "for the " + ev.title));
  }
  if (running) {
    const slide = rot.slides[rot.i];
    head.append(el("b", null, ROT_NAMES[slide]));
    // Back and on through the turn by hand; the map chosen stays until Go on.
    const turn = (label, title, d) => {
      const t = el("button", "rc-turn", label);
      t.type = "button";
      t.title = title;
      t.setAttribute("aria-label", title);
      t.addEventListener("click", () => rotGo(d));
      return t;
    };
    const many = rot.slides.length > 1;
    if (many) head.append(turn("\u2039", "The map before this one, and stay on it", -1));
    head.append(el("span", "rc-n", (rot.i + 1) + " of " + rot.slides.length));
    if (many) head.append(turn("\u203a", "The next map, and stay on it", 1));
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
  const onWorld = running && rot.slides[rot.i] === "world";
  const why = onRoads ? roadsWhy(roadsSituation()) : onWorld ? worldWhy(worldSituation()) : "";
  const sig = kinds.join(",") + "|" + (running ? rot.slides[rot.i] : wx ? "wx " + wx.maps[wx.i] : "") + "|" +
              kinds.map((k) => overText(k) || "").join("|") + "|" + settings.units + "|" + why;
  if (body.dataset.sig === sig) { captionPlace(cap); return; }
  body.dataset.sig = sig;
  body.replaceChildren();
  if ((running && rot.slides[rot.i] === "radar") || (wx && wx.maps[wx.i] === "radar")) {
    const r = document.getElementById("radar-say");
    body.append(el("div", "rc-say", r ? r.textContent : ""));
  }
  if (onWorld) body.append(el("div", "rc-say rc-why", why));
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
    body.append(k === "clouds" ? cloudKey() : k === "wind" ? windKey() : tempKey());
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
  key.title = "The NWS's forecast air temperature, its own colors; beyond the US, Environment Canada's in them";
  return key;
}

// The arrows' colors, each band's speeds in the display's units.
function windKey() {
  const key = el("div", "rc-key");
  let lo = 0;
  for (const [top, color] of WIND_BANDS[windUnits()]) {
    const sw = el("i");
    sw.style.background = color;
    const row = el("span", "rk");
    row.append(sw, el("span", null, top === Infinity ? lo + "+" : lo + "\u2013" + top));
    key.append(row);
    lo = top;
  }
  key.append(el("span", "rk", windUnits()));
  key.title = "Environment Canada's forecast wind 10 m above the ground: each arrow points the way " +
              "the wind blows, colored by its speed; a ring is calm. The streaks drift with it, as fast as it blows";
  return key;
}
