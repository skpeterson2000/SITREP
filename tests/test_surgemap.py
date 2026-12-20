"""The Hurricane Center's potential storm surge flooding map, for the coast
a display is looking at.

Scott, 2026-12-20: "add the potential storm surge flooding map". NHC's
map is 40 to 55 MB an advisory to download, so it is asked for a tile at
a time from NOAA's map service, the tiles a display's map shows and no
others (sitrep/surgemap.py). Nothing was active that day, so what is
proved here is proved on the service's own list of layers, read that
day (tests/data, cut to each layer's name and number), and on tiles cut
from NHC's archived map of Milton's advisory 12 (the demo's,
tools/surgemapdemo.py). No test here touches the network.

- The list of storms says a storm has a map and which of NHC's bins it
  is filed under; that goes with the storm, and no file is fetched for
  it.
- A tile is asked of NOAA by its box in Web Mercator and the layer the
  service lists for that bin's picture, which is looked up, not assumed:
  once a day, and after a failure not again for two minutes.
- A tile is asked for once an advisory. A bin with no storm, or no map,
  is refused before anything is asked of NOAA; so is a zoom too far out
  to read, and an address that is not a tile.
- No more than a set number of tiles a minute are asked for.
- An answer that is not a picture is not served as one.
- On the page the map is drawn only when zoomed in to the storm's coast,
  with its key and what it means; the rough bays and the warning's
  shading give way to it, and come back when the map is zoomed out.

The page's part fails, rather than skips, when no Chromium or Chrome is
on the machine.
"""

import json
import logging
import math
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import catalog, config, demo, surgemap
from sitrep.events import Store
from sitrep.fetch import FetchError
from sitrep.sources import nhc

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"
logging.disable(logging.CRITICAL)

# --- the storm says it has one ---
clock = demo.Clock()
st = Store(station=demo.STATION)
src = [s for s in catalog.build(config.load(None), st, getter=demo.getter, clock=clock) if s.name == "nhc"][0]
src.poll()
row = [e for e in st.snapshot(clock()) if e["source"] == "nhc"][0]
check("the demo's Milton has a flooding map: its bin and its advisory go with the storm",
      (row["track"]["floodmap"]["bin"], row["track"]["floodmap"]["adv"],
       time.strftime("%Y-%m-%d %H:%M", time.gmtime(row["track"]["floodmap"]["issued"]))),
      ("AT4", "012", "2026-11-08 03:00"))
check("  the store names the bins that have one, and whose advisory's", st.flood_maps(),
      {"AT4": "012-%d" % row["track"]["floodmap"]["issued"]})
check("  and the card says where to look",
      [d["text"] for d in st.detail("nhc:al142024") if d["label"] == "Flooding map"],
      ["NHC's potential storm surge flooding map is drawn on this coast when the map is zoomed in to it."])
sample = json.loads((DATA / "nhc_sample_2023-08-22.json").read_text())
evs = nhc.parse(json.dumps(sample), 0)
check("NHC's sample list has no storm with a map, and none says it has",
      [bool((e.track or {}).get("floodmap")) for e in evs], [False] * 4)
sample["activeStorms"][3]["potentialStormSurgeFloodingGIS"] = {"advNum": "041", "issuance": "2023-08-21T09:00:00.000Z",
                                                                "zipFile": "https://www.nhc.noaa.gov/x.zip"}
sample["activeStorms"][0]["potentialStormSurgeFloodingGIS"] = {"advNum": "011"}
sample["activeStorms"][0]["binNumber"] = "AT1/../x"
evs = nhc.parse(json.dumps(sample), 0)
check("a storm with nothing else drawn still carries its map; a bin that is not one of NHC's carries none",
      ((evs[3].track or {}).get("floodmap", {}).get("bin"), evs[3].track["points"], (evs[0].track or {}).get("floodmap")),
      ("EP4", [], None))

# --- the layer is looked up ---
LIST = (DATA / "surgemap_service_layers.json").read_bytes()
ids = surgemap.layer_ids(LIST)
check("NOAA's map service lists a flooding picture for each of NHC's fifteen bins; AT4's is layer 107",
      (len(ids), ids["AT4"], ids["AT1"], ids["EP1"], ids["CP5"]), (15, 107, 29, 159, 393))
check("a list with none in it gives none", surgemap.layer_ids(b'{"layers": [{"id": 3, "name": "AT4 Inundation"}]}'), {})

# --- a tile ---
W, S, E, N = surgemap.tile_box(10, 277, 429)
R = 6378137.0


def lonlat(mx, my):
    return round(math.degrees(mx / R), 3), round(math.degrees(2 * math.atan(math.exp(my / R)) - math.pi / 2), 3)


check("a tile's box in Web Mercator: 10/277/429 is Tampa Bay, 0.35 degrees wide",
      (lonlat(W, N), lonlat(E, S)), ((-82.617, 27.994), (-82.266, 27.684)))

now = [1000.0]
have = {"AT4": "012-1"}
answers = {"list": LIST, "fail": None}
calls = []
PNG = demo.getter(surgemap.EXPORT.format(w=W, s=S, e=E, n=N, layer=107))


def getter(url, headers=None, **kw):
    calls.append(url)
    if answers["fail"]:
        raise FetchError(answers["fail"])
    if "/export?" not in url:
        return answers["list"]
    return demo.getter(url)


sm = surgemap.SurgeMap(lambda: have, getter=getter, clock=lambda: now[0])
png = sm.tile("AT4", 10, 277, 429)
check("the tile asked of NOAA: the list of layers once, then the picture of the tile's box from AT4's layer",
      (len(calls), calls[0] == surgemap.LAYERS, "layers=show:107" in calls[1], "bboxSR=3857&imageSR=3857" in calls[1],
       "size=256,256" in calls[1], "bbox=%.2f,%.2f,%.2f,%.2f&" % (W, S, E, N) in calls[1]),
      (2, True, True, True, True, True))
check("  a picture, Milton's Tampa Bay, cut from NHC's archived map", (png[:8], png == PNG, len(png) > 2000),
      (b"\x89PNG\r\n\x1a\n", True, True))
check("  the request names the box and the layer and nothing of the unit",
      sorted(k.split("=")[0] for k in calls[1].split("?")[1].split("&")),
      ["bbox", "bboxSR", "f", "format", "imageSR", "layers", "size", "transparent"])
calls.clear()
sm.tile("AT4", 10, 277, 429)
sm.tile("at4", 10, 277, 429)
check("asked for again, it is not asked of NOAA again", calls, [])
sm.tile("AT4", 10, 276, 429)
check("  another tile is, and the list of layers is not", [("/export?" in u) for u in calls], [True])
have["AT4"] = "013-2"
calls.clear()
sm.tile("AT4", 10, 277, 429)
check("a new advisory's map is asked for afresh", len(calls), 1)


def refused(*a, of=None):
    calls.clear()
    try:
        (of or sm).tile(*a)
        return "served"
    except surgemap.Refused:
        return "refused" if not calls else "refused after asking"
    except surgemap.Unavailable:
        return "unavailable"


check("refused, and nothing asked of NOAA: a bin with no storm, a bin that is not one, a zoom too far out to read,"
      " one too far in, and a tile off the world",
      [refused("AT2", 10, 277, 429), refused("XX1", 10, 277, 429), refused("AT4", 7, 34, 53),
       refused("AT4", 14, 4432, 6864), refused("AT4", 10, 1024, 429)], ["refused"] * 5)
have.clear()
check("  and every tile, once the storm has no map", refused("AT4", 10, 277, 429), "refused")
have["AT4"] = "013-2"
few = surgemap.SurgeMap(lambda: have, getter=getter, clock=lambda: now[0], max_zoom=11)
check("the demo's tiles stop at zoom 11, and it says so for the page to stretch them",
      (few.status()["max_zoom"], few.status()["min_zoom"], few.status()["bins"], [k["color"] for k in few.status()["key"]],
       "1 in 10" in few.status()["says"]),
      (11, 8, {"AT4": "013-2"}, ["#ff0000", "#ffaa00", "#ffff00", "#0070ff", "#9c9c9c"], True))

# --- when NOAA does not answer ---
answers["fail"] = "HTTP 503 from the map service"
check("a tile that cannot be had is unavailable, not served", refused("AT4", 10, 278, 430), "unavailable")
answers["fail"] = None
check("  and is asked for again when the page next asks", refused("AT4", 10, 278, 430), "served")
answers["fail"] = "timed out"
cold = surgemap.SurgeMap(lambda: have, getter=getter, clock=lambda: now[0])
calls.clear()
first = refused("AT4", 10, 277, 429, of=cold)
tried = list(calls)
again = refused("AT4", 10, 277, 429, of=cold)
check("a unit that cannot get the list of layers asks for no tile, and does not ask for the list again at once",
      (first, tried, again, calls), ("unavailable", [surgemap.LAYERS], "unavailable", []))
check("  it says why", cold.status()["error"], "timed out")
answers["fail"] = None
now[0] += 121
check("  two minutes on it asks again, and serves", (refused("AT4", 10, 277, 429, of=cold), len(calls)), ("served", 2))
now[0] += 25 * 3600
calls.clear()
cold.tile("AT4", 10, 276, 428)
check("the list of layers is read again a day later", calls[0], surgemap.LAYERS)
answers["list"] = b"<html>Service unavailable</html>"
now[0] += 25 * 3600
check("  and when it cannot be read then, yesterday's serves", refused("AT4", 10, 276, 430, of=cold), "served")
answers["list"] = LIST


def html(url, headers=None, **kw):
    return LIST if "/export?" not in url else b"<html>Error</html>"


odd = surgemap.SurgeMap(lambda: have, getter=html, clock=lambda: now[0])
check("an answer that is not a picture is not served as one", refused("AT4", 10, 277, 429, of=odd), "unavailable")

# --- no more than so many a minute ---
busy = surgemap.SurgeMap(lambda: have, getter=getter, clock=lambda: now[0])
served = 0
for i in range(surgemap.PER_MIN + 5):
    try:
        busy.tile("AT4", 13, 2200 + i, 3400)
        served += 1
    except surgemap.Unavailable:
        pass
check("no more than %d tiles are asked of NOAA in a minute" % surgemap.PER_MIN, served, surgemap.PER_MIN)
now[0] += 61
check("  and more the minute after", refused("AT4", 13, 2200 + surgemap.PER_MIN + 1, 3400, of=busy), "served")

# --- the demo's own answers ---
clear = demo.getter(surgemap.EXPORT.format(layer=107, **dict(zip("wsen", surgemap.tile_box(10, 270, 420)))))
check("the demo answers a tile it has none of with a clear picture, 256 pixels square",
      (clear[:8], clear[16:24], len(clear) < 400), (b"\x89PNG\r\n\x1a\n", b"\x00\x00\x01\x00\x00\x00\x01\x00", True))
tiles = sorted(p.name for p in demo.SURGEMAP.glob("*.png"))
check("its tiles are zooms 8 to 11, none deeper than it says",
      (sorted({int(t.split("_")[0]) for t in tiles}), demo.SURGEMAP_ZOOM, len(tiles) > 30), ([8, 9, 10, 11], 11, True))

# --- the page ---
if not _browser.available():
    check("a Chromium or Chrome to run the page in", None, "one on the machine")
    finish()

TMP = Path(tempfile.mkdtemp(prefix="sitrep-surgemap-test-"))
conf = TMP / "sitrep.toml"
conf.write_text("")
port = _browser._free_port()
proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", "--demo-town", "Des Moines, IA",
                         "--port", str(port), "--config", str(conf)], cwd=str(ROOT),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d/" % port
for _ in range(100):
    try:
        urllib.request.urlopen(base + "api/events", timeout=1).read()
        break
    except OSError:
        time.sleep(0.2)


def http(path):
    try:
        with urllib.request.urlopen(base + path, timeout=10) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), b""


PAGE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 50000);
  await until(() => picture && settings && picture.events.some(e => e.source === "nhc"), 30000);
  tier = "all"; drawMarkers();
  await until(() => floodMaps.size > 0, 15000);
  const ev = picture.events.find(e => e.source === "nhc");
  const layer = floodMaps.get(ev.key);
  const tiles = () => [...document.querySelectorAll(".leaflet-surgemap-pane img")].map(i => i.getAttribute("src"));
  const key = () => { const k = document.getElementById("surgekey"); return !!k && !k.hidden; };
  const fills = () => { const f = []; tracks.get(ev.key).eachLayer(l => { if (l.options.sitrepBay || l.options.sitrepFlood) f.push(l.options.fillOpacity); }); return [...new Set(f)].sort(); };
  out.layer = layer ? [layer.options.minZoom, layer.options.maxNativeZoom, layer.options.pane, !!layer.options.bounds] : null;
  out.box = layer && layer.sitrepBox ? [layer.sitrepBox.contains([27.8, -82.6]), layer.sitrepBox.contains([41.6, -93.6])] : null;
  map.setView([30, -85], 5, { animate: false });
  await nap(800);
  out.far = [tiles().length, key(), fills()];
  map.setView([27.82, -82.55], 10, { animate: false });
  await until(() => document.querySelectorAll(".leaflet-surgemap-pane img.leaflet-tile-loaded").length >= 4, 15000);
  await nap(500);
  const t = tiles();
  out.near = [t.length > 0, t.every(s => /^api\\/surgemap\\/AT4\\/10\\/\\d+\\/\\d+\\.png\\?a=AT4%3A012%3A\\d+$/.test(s)), key(), fills()];
  out.keySays = document.getElementById("surgekey").textContent;
  out.loaded = document.querySelectorAll(".leaflet-surgemap-pane img.leaflet-tile-loaded").length >= 4;
  map.setView([27.82, -82.55], 13, { animate: false });
  await nap(1200);
  out.deep = [...new Set(tiles().map(s => s.split("/")[3]))];
  map.setView([41.6, -93.6], 10, { animate: false });
  await nap(1000);
  out.elsewhere = [tiles().length, key()];
  map.setView([30, -85], 5, { animate: false });
  await nap(800);
  out.back = [key(), fills()];
  tier = "local"; drawMarkers();
  await nap(300);
  out.hidden = floodMaps.size;
  resolve(JSON.stringify(out));
})
"""

try:
    status = http("api/surgemap")
    tile = http("api/surgemap/AT4/10/277/429.png?a=x")
    bad = [http(p)[0] for p in ("api/surgemap/AT2/10/277/429.png", "api/surgemap/AT4/7/34/53.png",
                                "api/surgemap/AT4/10/277/429.jpg", "api/surgemap/AT4/10/../../../x.png")]
    got = json.loads(_browser.evaluate(base, PAGE) or "{}")
finally:
    proc.terminate()
    proc.wait(timeout=10)

info = json.loads(status[2] or b"{}")
check("this unit says what it has for the page: the bin with a map, the zooms, the key",
      (status[0], info.get("available"), list(info.get("bins") or {}), info.get("min_zoom"), info.get("max_zoom"),
       len(info.get("key") or [])), (200, True, ["AT4"], 8, 11, 5))
check("a tile from this unit is a picture, the one NOAA's map service gave", (tile[0], tile[1], tile[2] == PNG),
      (200, "image/png", True))
check("  what is not a tile it serves is not found", bad, [404, 404, 404, 404])
check("the page ran to its end", got.get("unfinished"), None)
check("the flooding map is a layer on the ground under the weather, asked for from zoom 8 in, stretched past the"
      " demo's 11, inside the box of the storm's own coast", got.get("layer"), [8, 11, "surgemap", True])
check("  which holds Tampa Bay and not Des Moines", got.get("box"), [True, False])
check("from far off nothing is asked for and there is no key; the bays and the warning are shaded",
      got.get("far"), [0, False, [0.45, 0.5]])
check("zoomed in on Tampa Bay its tiles are asked of this unit, by bin and advisory, and the key is up; the rough"
      " shapes are outlines", got.get("near"), [True, True, True, [0]])
check("  the tiles load", got.get("loaded"), True)
check("  the key says what the colors are and what the map is",
      [s in (got.get("keySays") or "") for s in ("Potential storm surge flooding", "more than 9 ft above ground",
                                                  "more than 1 ft", "tidal wetland", "1 in 10", "evacuation orders")],
      [True] * 6)
check("deeper than the tiles go, the deepest are stretched and none deeper asked for", got.get("deep"), ["11"])
check("zoomed in somewhere else, nothing is asked for and there is no key", got.get("elsewhere"), [0, False])
check("zoomed out again, the key goes and the shading comes back", got.get("back"), [False, [0.45, 0.5]])
check("on a tab the storm is not on, its flooding map is not drawn", got.get("hidden"), 0)
finish()
