"""The places a unit follows besides its own, and the world's weather
warnings that reach them.

Scott, 2026-12-17: "It would be nice if users could set some individual
places of interest to follow. A lake home or winter retreat - something
like this might actually help those with students abroad, or even just
family afar", and then "let's add global weather and alerts at this
point". Proves, with saved data and no network:

- A place is a name, a position and a reach; one that cannot work is
  refused with a reason. A position is typed as the station's is, or as a
  US county; a country by its name or its three letters.
- An event with a position is near a place within its reach, by its
  nearest point, and says how far and which way; the nearest place first.
- Near a followed place is pinned as the station's own country is.
- The world's warnings (tests/data/wmo_all_2026-12-17.json, eighteen
  items of the WMO's list as fetched that day): the United States' are
  left to the Weather Service source, the severe are kept everywhere, a
  followed country is kept whole, a warning written in two languages is
  one, and each is placed at its country's middle.
- A world warning is near a place by country and by a whole word of its
  area, never by distance.
- The voice names the place first, and says a world warning's severity
  and country, not its foreign words.
- Settings adds and removes places in sitrep.toml, keeping its comments,
  and refuses what cannot work.
"""

import calendar
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from _check import check, finish  # noqa: E402
from sitrep import catalog, config, places, settings, voice  # noqa: E402
from sitrep.events import Event, Store  # noqa: E402
from sitrep.sources import wmo  # noqa: E402


def why(f, *a):
    try:
        f(*a)
    except ValueError as e:
        return str(e)
    return None


good = places.parse([{"name": "Lake cabin", "lat": 46.95, "lon": -94.33},
                     {"name": "Anna in Lyon", "lat": 45.76, "lon": 4.84, "radius_km": 50, "country": "france",
                      "areas": ["Rhône", " Isère "]},
                     {"name": "Casa", "lat": 42.43, "lon": -8.64, "country": "ESP"}])
check("a place: its name, position, a reach of 50 miles when none is given, its country by name or letters",
      [(p["name"], p["radius_km"], p["country"], p["areas"]) for p in good],
      [("Lake cabin", 80.0, "", []), ("Anna in Lyon", 50.0, "FRA", ["Rhône", "Isère"]), ("Casa", 80.0, "ESP", [])])
check("  refused with a reason: no name, no position, off the earth, a reach of nothing, two of one name, a country "
      "there is none of, areas that are not words, too many",
      [why(places.parse, rows) is not None for rows in (
          [{"lat": 1, "lon": 2}], [{"name": "X"}], [{"name": "X", "lat": 91, "lon": 0}],
          [{"name": "X", "lat": 1, "lon": 2, "radius_km": 0}],
          [{"name": "X", "lat": 1, "lon": 2}, {"name": "x", "lat": 3, "lon": 4}],
          [{"name": "X", "lat": 1, "lon": 2, "country": "Atlantis"}],
          [{"name": "X", "lat": 1, "lon": 2, "areas": "Lyon"}],
          [{"name": "P%d" % i, "lat": 1, "lon": 2} for i in range(13)], "places")],
      [True] * 9)
check("where a place is: latitude and longitude, a grid square, a US county with or without the word",
      [places.position("45.76, 4.84"), places.position("EN34"), places.position("Cass County, MN"),
       places.position("cass, mn")],
      [(45.76, 4.84), (44.5, -93.0), (46.9517, -94.3337), (46.9517, -94.3337)])
# Scott, 2026-12-21: "A town or city name would be commonly used by
# humans. Perhaps, a city and State, a zip code, or a park name."
check("  a town and its state, by letters or by name, in any case; Saint is St.",
      [places.position("Austin, MN"), places.position("austin, minnesota"), places.position("Saint Cloud, MN")],
      [(43.6721, -92.9779), (43.6721, -92.9779), (45.5267, -94.171)])
check("  a ZIP code, its +4 ignored", [places.position("56472"), places.position("56472-1234")],
      [(46.5823, -94.3408)] * 2)
check("  a park, alone when the country has one of it, by the start of its name, or with its state",
      [places.position("Itasca State Park"), places.position("Voyageurs"),
       places.position("Yellowstone National Park"), places.position("Chippewa National Forest, MN")],
      [(47.1867, -95.2208), (48.4836, -92.8382), (44.5965, -110.5471), (47.4247, -94.1101)])
check("  a town with a county's name is the town; with the word, the county",
      [places.position("Houston, MN"), places.position("Houston County, MN")],
      [(43.7566, -91.5727), (43.667, -91.5016)])
check("  a town the name only begins", places.position("Nashville, TN"), (36.1718, -86.785))
check("  a town without its state is refused, and the refusal names the state to add",
      [why(places.position, t) for t in ("Pequot Lakes", "Lyon")],
      ['a town needs its state: "Pequot Lakes, MN"', 'a town needs its state: "Lyon, MS"'])
check("  one in many states lists them", "there is one in AR, CO, FL" in (why(places.position, "Springfield") or ""), True)
check("  a ZIP code with no area, a town its state has none of",
      [why(places.position, t) is not None for t in ("00000", "Zzyzx, CA")], [True, True])
check("  and what is none of those says so",
      [why(places.position, t) is not None for t in ("Lyon", "Nowhere County, MN", "", "95, 200")], [True] * 4)
check("a country: its letters, its name, the start of its name when that is one country; not two, not none",
      [places.country("fra"), places.country("Spain"), places.country("Austral"), places.country(""),
       why(places.country, "United") is not None, why(places.country, "Narnia") is not None],
      ["FRA", "ESP", "AUS", "", True, True])

NOW = 1797500000.0
cabin = [{"name": "Lake cabin", "lat": 46.95, "lon": -94.33, "radius_km": 80.0, "country": "", "areas": []},
         {"name": "Brainerd", "lat": 46.36, "lon": -94.20, "radius_km": 80.0, "country": "", "areas": []}]
store = Store(station=(41.59, -93.62), places=cabin)
store.replace("nws", [
    Event(id="a", source="nws", kind="weather", title="Winter Storm Warning", time=NOW, severity=3,
          points=[(44.0, -93.0), (46.7, -94.1)], place="Rice; Cass"),
    Event(id="b", source="nws", kind="weather", title="Wind Advisory", time=NOW, severity=1, points=[(46.9, -94.4)]),
    Event(id="c", source="nws", kind="weather", title="Flood Warning", time=NOW, severity=3, points=[(30.0, -90.0)]),
    Event(id="d", source="nws", kind="weather", title="Statement", time=NOW, severity=3, points=[]),
], NOW)
snap = {e["key"]: e for e in store.snapshot(NOW)}
check("an event is near a place within its reach, by its nearest point: how far, which way, the nearest place first",
      snap["nws:a"]["near"], [{"place": "Lake cabin", "distance_km": 32.8, "compass": "SSE"},
                              {"place": "Brainerd", "distance_km": 38.6, "compass": "NNE"}])
check("  one far from every place, and one with no position, are near none",
      (snap["nws:c"]["near"], snap["nws:d"]["near"]), ([], []))
check("  near a followed place is pinned as the station's own country is: the severe, not the minor; nothing far",
      [(snap[k]["tier"], snap[k]["pinned"]) for k in ("nws:a", "nws:b", "nws:c")],
      [("regional", True), ("regional", False), ("national", False)])
check("  a unit that follows no place says so of every event",
      [e["near"] for e in Store(station=(41.59, -93.62)).snapshot(NOW)], [])

body = (HERE / "data" / "wmo_all_2026-12-17.json").read_text(encoding="utf-8")
T = calendar.timegm((2026, 12, 17, 8, 30, 0))
world = wmo.parse(body, now=T)
check("the world's warnings: the severe kept, the United States' left to the Weather Service source",
      sorted((e.title, e.country, e.severity) for e in world),
      [("TORMENTAS FUERTES", "ARG", 3), ("TORMENTAS FUERTES", "ARG", 3)])
check("  placed at the middle of its country, and says so, with the service's own area in words",
      (world[0].points, world[0].place.endswith(", Argentina"), "middle of the country" in world[0].summary,
       world[0].kind, world[0].source), ([(-38.416, -63.617)], True, True, "weather", "wmo"))
kept = wmo.parse(body, now=T, countries=("FRA", "ESP"))
check("  a followed country is kept whole, the minor too; a warning in two languages is one, the first",
      sorted((e.country, e.title) for e in kept if e.country != "ARG"),
      [("ESP", "Moderate thunderstorm warning"), ("ESP", "Moderate thunderstorm warning"),
       ("FRA", "Moderate avalanches warning"), ("FRA", "Moderate snow-ice warning"),
       ("FRA", "Moderate thunderstorm warning"), ("FRA", "Moderate wind warning")])
check("  a floor of Minor keeps all but the two of unknown severity, an ended warning is gone, and what is not the list is said to be",
      (len(wmo.parse(body, now=T, min_severity=1)), len(wmo.parse(body, now=T + 30 * 86400, min_severity=1)),
       why(wmo.parse, "[]") is not None, wmo.parse('{"items": [{"mid": "062"}, 7, {"mid": "062", "sent": "x"}]}')),
      (12, 0, True, []))

abroad = places.parse([{"name": "Anna in Lyon", "lat": 45.76, "lon": 4.84, "country": "FRA",
                        "areas": ["Var", "Rhône"]},
                       {"name": "Casa", "lat": 42.43, "lon": -8.64, "country": "ESP"},
                       {"name": "Paris flat", "lat": 46.2, "lon": 2.2, "radius_km": 500}])
store = Store(station=(41.59, -93.62), places=abroad)
store.replace("wmo", kept, T)
near = {}
for e in store.snapshot(T):
    for n in e["near"]:
        near.setdefault(n["place"], []).append(e["title"])
check("a world warning is near a place by its country and a whole word of its area: Var, not Bouches-du-Rhône's "
      "Rhône; every warning of a country given no words; and never by distance, though it sits at the country's middle",
      {k: sorted(v) for k, v in near.items()},
      {"Anna in Lyon": ["Moderate thunderstorm warning"],
       "Casa": ["Moderate thunderstorm warning", "Moderate thunderstorm warning"]})
check("  found so, it has no distance to give",
      [n for e in store.snapshot(T) for n in e["near"] if n["place"] == "Anna in Lyon"],
      [{"place": "Anna in Lyon", "distance_km": None, "compass": None}])

say = voice.spoken
check("the voice names the followed place first",
      say({"title": "Winter Storm Warning", "place": "Cass; Crow Wing", "states": ["MN"], "source": "nws",
           "near": [{"place": "Lake cabin"}, {"place": "Brainerd"}]}),
      "For Lake cabin. Winter Storm Warning. Cass; Crow Wing, in Minnesota")
check("  and of a world warning says its severity and country, not words in a language it cannot read",
      [say({"title": "Aviso de tormentas de nivel amarillo", "place": "Miño de Pontevedra, Spain", "country": "ESP",
            "severity": 2, "source": "wmo", "near": [{"place": "Casa"}]}),
       say({"title": "暴雨红色预警", "place": "x, China", "country": "CHN", "severity": 4, "source": "wmo"}),
       say({"title": "Gale", "place": "Wales, United Kingdom", "country": "GBR", "severity": 3, "source": "wmo"})],
      ["For Casa. Moderate weather warning. In Spain", "Extreme weather warning. In China",
       "Severe weather warning. In the United Kingdom"])

cfg = config.parse({"sources": {"wmo": {"enabled": True}},
                    "places": [{"name": "Anna", "lat": 45.76, "lon": 4.84, "country": "FRA"}]})
srcs = {s.name: s for s in catalog.build(cfg, Store())}
check("switched on, the world's warnings are one source, asking for one file, its followed countries kept whole",
      (srcs["wmo"].url, srcs["wmo"].label, sorted(e.country for e in srcs["wmo"].parse(body, now=T))),
      (wmo.URL, "World wx", ["ARG", "ARG", "FRA", "FRA", "FRA", "FRA"]))
check("  off until switched on, and a floor that is no severity is refused",
      ("wmo" in {s.name for s in catalog.build(config.parse({}), Store())},
       why(config.parse, {"sources": {"wmo": {"min_severity": "Loud"}}}) is not None), (False, True))

tmp = Path(tempfile.mkdtemp(prefix="sitrep-places-"))
toml = tmp / "sitrep.toml"
toml.write_text('[station]\nlat = 41.59\nlon = -93.62\n\n# the cabin, since 2019\n[[places]]\nname = "Lake cabin"\n'
                'lat = 46.95\nlon = -94.33\n\n[[places]]\nname = "Old"\nlat = 1.0\nlon = 2.0\n', encoding="utf-8")
ed = settings.Editor(toml)
view = ed.view()
check("Settings shows the places followed, and the countries to choose from",
      ([p["name"] for p in view["places"]], "France" in view["countries"], len(view["countries"]) > 150),
      (["Lake cabin", "Old"], True, True))
changed = ed.save({"places": [{"op": "remove", "index": 1, "name": "Old"},
                              {"op": "add", "name": "Anna in Lyon", "where": "45.76, 4.84", "radius_km": 48.3,
                               "country": "France", "areas": ["Rhône", " "]},
                              {"op": "add", "name": "Mom", "where": "Pima County, AZ"}]})
after = config.load(toml)["places"]
check("  a place removed and two added are written, the county found, the country by its letters, the comment kept",
      (changed, [(p["name"], p["lat"], p["lon"], p["radius_km"], p["country"], p["areas"]) for p in after],
       "# the cabin, since 2019" in toml.read_text(encoding="utf-8")),
      (["places"], [("Lake cabin", 46.95, -94.33, 80.0, "", []),
                    ("Anna in Lyon", 45.76, 4.84, 48.3, "FRA", ["Rhône"]),
                    ("Mom", 32.128, -111.7837, 80.0, "", [])], True))
before = toml.read_text(encoding="utf-8")
check("  refused, and nothing written: a list that changed since the dialog opened, a place with nowhere, a name "
      "twice, a country there is none of, a change that is neither",
      [why(ed.save, {"places": [op]}) is not None for op in (
          {"op": "remove", "index": 0, "name": "Anna in Lyon"}, {"op": "add", "name": "X", "where": "Lyon"},
          {"op": "add", "name": "mom", "where": "1, 2"}, {"op": "add", "name": "X", "where": "1, 2", "country": "Oz"},
          {"op": "move", "index": 0})] + [toml.read_text(encoding="utf-8") == before],
      [True] * 6)


# --- the page: what the Monitor visits ---

import json  # noqa: E402
import socket  # noqa: E402
import threading  # noqa: E402

import _browser  # noqa: E402
from sitrep import server  # noqa: E402

if not _browser.available():
    print("skipped: no Chromium here, so the Monitor's rule for world warnings is not looked at")
else:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(41.59, -93.62)), [], config.load(None))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    LOOK = """
new Promise(async resolve => {
  for (let i = 0; i < 60 && !(typeof picture !== "undefined" && picture); i++) await new Promise(r => setTimeout(r, 150));
  const ev = (o) => Object.assign({ source: "wmo", kind: "weather", lat: 1, lon: 2, tier: "global", near: [] }, o);
  const here = [{ place: "Casa", distance_km: null, compass: null }];
  resolve(JSON.stringify([
    monitorCounts(ev({ severity: 3 })), monitorCounts(ev({ severity: 4 })),
    monitorCounts(ev({ severity: 2, near: here })), monitorCounts(ev({ severity: 1, near: here })),
    monitorCounts(ev({ source: "nws", severity: 3 })), monitorCounts(ev({ source: "nws", severity: 2 })),
    monitorCounts(ev({ source: "nws", severity: 2, near: [{ place: "Lake cabin", distance_km: 30, compass: "N" }] })),
  ]));
})
"""
    seen = json.loads(_browser.evaluate("http://127.0.0.1:%d/" % port, LOOK, 1000, 700) or "[]")
    check("the Monitor visits a world warning only when extreme or at a followed place (not the two hundred severe "
          "of any hour); a followed place's moderate alert as the region's own; the rest as before",
          seen, [False, True, True, False, True, False, True])
    # A place given no name is called what was typed for where it is.
    ADD = """
new Promise(async resolve => {
  for (let i = 0; i < 60 && !(typeof picture !== "undefined" && picture); i++) await new Promise(r => setTimeout(r, 150));
  const set = (id, v) => { document.getElementById(id).value = v; };
  settings.units = "mi"; setupPlaces.length = 0;
  set("s-place-reach", "50");
  set("s-place-name", ""); set("s-place-where", "Walker, MN"); addSetupPlace();
  set("s-place-name", "Mom"); set("s-place-where", "56484"); addSetupPlace();
  set("s-place-name", ""); set("s-place-where", ""); addSetupPlace();
  resolve(JSON.stringify([setupPlaces.map(p => [p.name, p.where]), document.getElementById("s-error").textContent,
                          document.getElementById("s-place-list").textContent.includes("Walker, MN")]));
})
"""
    got = json.loads(_browser.evaluate("http://127.0.0.1:%d/" % port, ADD, 1000, 700) or "[]")
    check("in Settings a place with no name is called what was typed; one with nowhere is refused, saying the ways",
          got, [[["Walker, MN", "Walker, MN"], ["Mom", "56484"]],
                "A place needs where it is: a town and state, a ZIP code, a park, or its position.", True])
    httpd.shutdown()

finish()
