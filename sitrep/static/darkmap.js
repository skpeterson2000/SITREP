// The dark map: the look of ELMER's station clock, drawn here in the
// browser from public domain map data shipped in static/maps - Natural
// Earth's shaded relief, land, lakes, rivers, coasts and borders, and the
// US Census's counties. No tile server: it works with the internet down.
//
// The relief is taken down to half, so what lies on it is what the eye goes
// to: the water a dark blue that is not the radar's, the counties faint,
// the states plain and the national borders heavier, so Canada and Mexico
// read as other countries rather than another state. The coarse set comes
// with the page; the finer one is fetched the first time the map is
// zoomed past the whole-world scales.
"use strict";

const DarkMap = L.GridLayer.extend({
  options: {
    attribution: "Map: Natural Earth, US Census",
    updateWhenZooming: false,
  },

  initialize(options) {
    L.GridLayer.prototype.initialize.call(this, options);
    this._got = {};
    this._asked = {};
    this._redrawTimer = null;
  },

  // A map file, fetched once; undefined until it arrives. Each arrival
  // redraws the tiles, a few at a time rather than once a file.
  _want(name) {
    if (this._got[name] !== undefined || this._asked[name]) return this._got[name];
    this._asked[name] = true;
    const done = (v) => {
      this._got[name] = v;
      clearTimeout(this._redrawTimer);
      this._redrawTimer = setTimeout(() => this.redraw(), 150);
    };
    const url = "maps/" + name;
    if (name.endsWith(".jpg")) {
      const img = new Image();
      img.onload = () => done(img);
      img.onerror = () => console.warn("SITREP dark map: could not load " + url);
      img.src = url;
    } else {
      fetch(url).then((r) => r.json()).then((j) => done(boxedSets(j)))
        .catch((e) => console.warn("SITREP dark map: could not load " + url + ": " + e));
    }
    return undefined;
  },

  // Tiles are drawn at whole zooms and scaled between them. Leaflet's
  // redraw() takes the map's zoom as it is, and at the zoom of the Quakes
  // feed's world map (2.13, app.js worldFit) that laid out tiles of a
  // zoom that does not exist: on the Pi the world's east edge, New
  // Zealand and all, was left bare (2026-12-30).
  _clampZoom(zoom) {
    return L.GridLayer.prototype._clampZoom.call(this, Math.round(zoom));
  },

  createTile(coords) {
    const size = this.getTileSize();
    const ratio = window.devicePixelRatio || 1;
    const tile = document.createElement("canvas");
    tile.width = size.x * ratio;
    tile.height = size.y * ratio;
    const g = tile.getContext("2d");
    g.scale(ratio, ratio);
    this._draw(g, coords, size.x);
    return tile;
  },

  _draw(g, c, s) {
    const z = c.z, n = 2 ** z, world = s * n;
    const fine = z >= 4;
    // Web Mercator, in this tile's pixels.
    const X = (lon) => (lon + 180) / 360 * world - c.x * s;
    const Y = (lat) => {
      const f = Math.max(-85.0511, Math.min(85.0511, lat)) * Math.PI / 180;
      return (0.5 - Math.log(Math.tan(Math.PI / 4 + f / 2)) / (2 * Math.PI)) * world - c.y * s;
    };
    const latAt = (py) => Math.atan(Math.sinh(Math.PI * (1 - 2 * (c.y * s + py) / world))) * 180 / Math.PI;
    const west = c.x / n * 360 - 180, east = (c.x + 1) / n * 360 - 180;
    const north = latAt(0), south = latAt(s);
    // A little beyond the tile, so a line's width at the edge is drawn.
    const padX = (east - west) * 0.02, padY = (north - south) * 0.02;
    const inView = (b) => !(b[1] < west - padX || b[0] > east + padX ||
                            b[3] < south - padY || b[2] > north + padY);
    const trace = (line) => line.forEach(([x, y], i) => i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y)));
    const lines = (set, color, width) => {
      if (!set) return;
      g.strokeStyle = color;
      g.lineWidth = width;
      g.lineJoin = "round";
      g.beginPath();
      for (const [line, b] of set) if (inView(b)) trace(line);
      g.stroke();
    };

    g.fillStyle = "#0b1622";
    g.fillRect(0, 0, s, s);

    // The relief, from a picture in latitude and longitude, drawn a strip
    // at a time so its rows land on Mercator's.
    const relief = this._want(fine ? "relief-4k.jpg" : "relief.jpg") || this._got["relief.jpg"];
    if (relief) {
      const rw = relief.width, rh = relief.height;
      const sx = (west + 180) / 360 * rw, sw = (east - west) / 360 * rw;
      const STRIPS = 16, step = s / STRIPS;
      for (let i = 0; i < STRIPS; i++) {
        const top = latAt(i * step), bottom = latAt((i + 1) * step);
        const sy = (90 - top) / 180 * rh, sh = (top - bottom) / 180 * rh;
        g.drawImage(relief, sx, sy, sw, sh, 0, i * step, s, step + 0.5);
      }
      g.fillStyle = "rgba(5,9,14,.5)";
      g.fillRect(0, 0, s, s);
    }

    // The water: the sea round the land, then the lakes with their islands
    // left land (the even-odd rule), and the rivers, the great ones heavier.
    const WATER = "rgba(30,62,98,.6)", SHORE = "rgba(125,170,215,.5)";
    const land = this._want(fine ? "land-50m.json" : "land.json") || this._got["land.json"];
    if (land) {
      g.beginPath();
      g.rect(0, 0, s, s);
      for (const [ring, b] of land.land) if (inView(b)) trace(ring);
      g.fillStyle = WATER;
      g.fill("evenodd");
    }
    const water = fine ? this._want("water-10m.json") : null;
    const lakes = (water && water.lakes) || (land && land.lakes);
    if (lakes) {
      g.beginPath();
      for (const [ring, b] of lakes) if (inView(b)) trace(ring);
      g.fillStyle = WATER;
      g.fill("evenodd");
      lines(lakes, SHORE, 0.9);
    }
    if (water && z >= 5) {
      lines(water.rivers, SHORE, 0.9);
      lines(water.major, "rgba(125,170,215,.65)", 1.7);
    }

    if (z >= 6) lines(this._want("borders-counties.json"), "rgba(220,230,240,.13)", 0.6);
    lines(this._want(fine ? "coast-50m.json" : "coast.json") || this._got["coast.json"],
          "rgba(235,240,245,.5)", 1);
    if (z >= 3) lines(this._want("borders-states.json"), "rgba(230,236,242,.4)", 1.1);
    lines(this._want(fine ? "borders-countries-50m.json" : "borders-countries.json")
          || this._got["borders-countries.json"], "rgba(240,244,248,.8)", fine ? 2.4 : 1.4);
  },
});

// Every line or ring in a map file with its box (west, east, south,
// north), so a tile draws only those that reach it. A file is a list of
// lines, or an object of lists (land and lakes; lakes, rivers and major).
function boxedSets(j) {
  const box = (line) => line.reduce((b, [x, y]) =>
    [Math.min(b[0], x), Math.max(b[1], x), Math.min(b[2], y), Math.max(b[3], y)], [180, -180, 90, -90]);
  const boxed = (set) => (set || []).map((l) => [l, box(l)]);
  if (Array.isArray(j)) return boxed(j);
  const out = {};
  for (const k of Object.keys(j)) out[k] = boxed(j[k]);
  return out;
}
