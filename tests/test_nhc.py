"""The National Hurricane Center's storms, each with its forecast track,
its cone and its wind field.

Scott, 2026-12-20, told that SITREP had a tropical storm only as the
Weather Service's alerts once it neared a US coast and as a marker from
GDACS or EONET before that, with nothing of where it was headed: "add an
NHC feed with the forecast track and cone".

Nothing was active that day, so this is proved on what the Hurricane
Center has published of earlier storms:

- its own sample of the list, CurrentStorms.json, four storms of
  2023-08-22 (tests/data), with the track and cone files of the one of
  them, Gert, whose advisory is still on its server;
- Hurricane Milton's advisory 12 of 2024-10-08, the demo's storm
  (sitrep/data/demo): the track and cone as sent, and the list for it set
  out from that advisory's figures, since NHC keeps no old list.

Proves:

- Each storm in the list is one event at its center, named as the
  Hurricane Center names it (a PTC is a post-tropical cyclone), a
  hurricane with its category; severity by its wind; its wind as NHC
  rounds it, in mph and km/h; which way it moves, and not how fast, the
  list's speed having no unit.
- A storm's track is its forecast points in order, each with its hours
  ahead, its wind and its time, the time counted from the advisory's own
  in the list so no time zone has to be known; a point written in another
  zone across a clock change is still right. The cone is NHC's outline,
  thinned to a few hundred corners and closed.
- The two files are fetched once an advisory and not at every poll, and
  again when the list names a newer one. One that cannot be had leaves
  the storm on the map with the last it had, or with none, and is asked
  for at the next poll. Nothing is fetched from an address that is not
  the Hurricane Center's own over https. A storm NHC forecasts no track
  for is shown without one, and says so.
- The wind field is where the wind is at the advisory's hour (Scott,
  2026-12-20: "add the wind field"): an outline each for 34, 50 and 64
  knots, and how far each reaches, which for Milton is the advisory's
  own "30 miles (45 km)" and "80 miles (130 km)". A depression's file,
  361 copies of its center, gives none. A station or a followed place
  inside it has the storm as its own, outside the cone too.
- A track across the date line is one line, and a place is found inside
  a cone that crosses it.
- A storm with no position is passed over and the rest kept; a file that
  is not a KMZ, or holds nothing, costs the track and not the storm.
- A station inside the cone has the storm as Local, pinned, the distance
  still the center's; one outside has it by its distance. A followed
  place inside the cone is named on it. A followed storm keeps its track
  through followed.json.
- The feed is on unless switched off, https, shares the Weather
  Service's chip, and the demo has its storm, current on the demo's day.
- The voice says the storm's name and category.

And in a real page on the demo:

- The cone, the track and the eight forecast points are drawn, each
  point the Hurricane Center's letter for its strength, the two
  post-tropical ones marked; the storm's own marker is its wind on a
  badge, in the display's units.
- A forecast point's popup gives its time and wind and says what the
  cone is; so does the cone's.
- The storm is drawn on a tab that shows it and not on one that does
  not, and choosing it for its card frames the whole forecast.

The page's part fails, rather than skips, when no Chromium or Chrome is
on the machine.
"""

import calendar
import dataclasses
import io
import json
import logging
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

from _check import check, finish

WIND_SAYS = ("The farthest this wind reaches in each quarter of the storm, at the advisory's hour: "
             "not every place inside has it.")

import _browser
from sitrep import catalog, config, demo, follow, geo, voice
from sitrep.events import Store
from sitrep.fetch import FetchError
from sitrep.sources import nhc

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"
API = "https://www.nhc.noaa.gov/storm_graphics/api/"
logging.disable(logging.CRITICAL)       # the warnings are the feed's, and wanted; not on the test's screen


def utc(*when):
    return float(calendar.timegm(when + (0,) * (9 - len(when))))


# --- NHC's sample of the list, by itself ---
sample = (DATA / "nhc_sample_2023-08-22.json").read_bytes()
NOW = utc(2023, 8, 22, 4)
evs = nhc.parse(sample, NOW)
check("the sample's four storms, each named as the Hurricane Center names it",
      [(e.id, e.title) for e in evs],
      [("al062023", "Tropical Depression Gert"), ("al082023", "Tropical Storm Franklin"),
       ("al092023", "Tropical Depression Nine"), ("ep092023", "Post-Tropical Cyclone Hilary")])
check("  each a weather event from nhc, at its center",
      [(e.source, e.kind, e.points) for e in evs],
      [("nhc", "weather", [(17.1, -58.4)]), ("nhc", "weather", [(14.5, -70.2)]),
       ("nhc", "weather", [(25.7, -93.3)]), ("nhc", "weather", [(44.6, -115.5)])])
check("  a tropical storm severe, a depression and a post-tropical low moderate",
      [e.severity for e in evs], [2, 3, 2, 2])
check("  dated by its advisory, and shown half a day past this fetch",
      [(e.time, e.expires - NOW) for e in evs[::3]],
      [(utc(2023, 8, 22, 3), 43200.0), (utc(2023, 8, 21, 21), 43200.0)])
check("  the wind as NHC rounds it, which way it moves and not how fast, and the pressure",
      evs[1].summary, "Maximum sustained winds 50 mph (85 km/h), moving north-northwest, minimum pressure 1002 mb.")
check("  its badge is its wind", evs[1].figure, {"what": "wind", "value": 50, "kt": 45})
check("  its link is its public advisory", evs[1].url, "https://www.nhc.noaa.gov/text/MIATCPAT3.shtml")
check("  with no files it has no track, and its card says so",
      [(e.track, [d["text"] for d in e.details if d["label"] == "Forecast"]) for e in evs],
      [(None, ["No forecast track with this advisory"])] * 4)
check("  the eastern Pacific's storm says its basin",
      [d["text"] for d in evs[3].details if d["label"] == "Basin"], ["Eastern Pacific"])
check("knots as NHC writes them", [(nhc.mph(k), nhc.kmh(k)) for k in (25, 35, 65, 145)],
      [(30, 45), (40, 65), (75, 120), (165, 270)])
check("the Saffir-Simpson category of a wind",
      [nhc.category(k) for k in (63, 64, 82, 83, 95, 96, 112, 113, 136, 137)], [0, 1, 1, 2, 2, 3, 3, 4, 4, 5])

# --- the list with its files: fetched once an advisory ---
GERT = {API + "AL062023_011adv_TRACK.kmz": (DATA / "nhc_AL062023_011adv_TRACK.kmz").read_bytes(),
        API + "AL062023_011adv_CONE.kmz": (DATA / "nhc_AL062023_011adv_CONE.kmz").read_bytes(),
        API + "AL062023_initialradii_011adv.kmz": (DATA / "nhc_AL062023_initialradii_011adv.kmz").read_bytes()}
asked = []
served = dict(GERT)
listed = {"body": sample}


def getter(url, headers=None, **kw):
    asked.append(url)
    if url == nhc.URL:
        return listed["body"]
    if url in served:
        return served[url]
    raise FetchError("HTTP 404 from %s" % url)


get = nhc.with_graphics(getter)
evs = nhc.parse(get(nhc.URL), NOW)
gert = evs[0]
check("the list, then each storm's track, cone and wind field where it names them: Hilary's names none",
      (asked[0], len(asked), sorted(u.rsplit("/", 1)[1] for u in asked[1:])),
      (nhc.URL, 10, ["AL062023_011adv_CONE.kmz", "AL062023_011adv_TRACK.kmz", "AL062023_initialradii_011adv.kmz",
                     "AL082023_006adv_CONE.kmz", "AL082023_006adv_TRACK.kmz", "AL082023_initialradii_006adv.kmz",
                     "AL092023_003adv_CONE.kmz", "AL092023_003adv_TRACK.kmz", "AL092023_initialradii_003adv.kmz"]))
check("Gert's forecast: one point, 12 hours on, a post-tropical low of 20 knots",
      gert.track["points"], [{"lat": 17.5, "lon": -59.5, "h": 12, "t": utc(2023, 8, 22, 12), "kt": 20, "post": True}])
check("  its time is 8:00 AM AST, 12:00 UTC, counted from the advisory's 03:00 UTC in the list",
      time.strftime("%Y-%m-%d %H:%M", time.gmtime(gert.track["points"][0]["t"])), "2023-08-22 12:00")
ring = gert.track["cone"][0]
check("  its cone: one outline, closed, round the center and the point",
      (len(gert.track["cone"]), ring[0] == ring[-1], geo.inside(17.1, -58.4, gert.track["cone"]),
       geo.inside(17.5, -59.5, gert.track["cone"]), geo.inside(25.0, -59.5, gert.track["cone"])),
      (1, True, True, True, False))
check("  the card lists the point and says what the cone is",
      [(d["label"], d["text"]) for d in gert.details if d["label"] in ("In 12 hours", "The cone")],
      [("In 12 hours", "17.5 N, 59.5 W: post-tropical, 25 mph (35 km/h, 20 knots)"), ("The cone", nhc.CAVEAT)])
gert_wind = nhc.parse_wind(nhc.kml_of(GERT[API + "AL062023_initialradii_011adv.kmz"]))
check("a depression has no wind field: NHC's file for Gert is one outline, 361 copies of its center, and is dropped",
      ([(kt, len(ring), len(set(ring))) for kt, ring in gert_wind], gert.track["wind"],
       [d for d in gert.details if d["label"] == "Wind field"]),
      ([(34, 361, 2)], [], []))
check("the storms whose files could not be had are still on the map, without a track",
      [(e.title, e.track) for e in evs[1:3]], [("Tropical Storm Franklin", None), ("Tropical Depression Nine", None)])
asked.clear()
evs = nhc.parse(get(nhc.URL), NOW)
check("the next poll does not fetch Gert's files again, and asks once more for the six it could not get",
      (len(asked), any("AL062023" in u for u in asked), evs[0].track == gert.track), (7, False, True))

# A newer advisory for Gert: its files are fetched; when they cannot be, the last stand.
newer = json.loads(sample)
g = newer["activeStorms"][0]
for part in ("forecastTrack", "trackCone", "initialWindExtent"):
    g[part]["advNum"] = "012"
    g[part]["issuance"] = "2023-08-22T09:00:00.000Z"
    g[part]["kmzFile"] = g[part]["kmzFile"].replace("_011adv", "_012adv")
listed["body"] = json.dumps(newer).encode()
asked.clear()
evs = nhc.parse(get(nhc.URL), NOW)
check("a newer advisory's files are asked for; not to be had, the storm keeps the last advisory's forecast",
      (sorted(u.rsplit("/", 1)[1] for u in asked if "AL062023" in u), evs[0].track["points"][0]["h"],
       [d["text"] for d in evs[0].details if d["label"] == "Forecast"]),
      (["AL062023_012adv_CONE.kmz", "AL062023_012adv_TRACK.kmz", "AL062023_initialradii_012adv.kmz"], 12, []))
served[API + "AL062023_initialradii_012adv.kmz"] = GERT[API + "AL062023_initialradii_011adv.kmz"]
served[API + "AL062023_012adv_TRACK.kmz"] = GERT[API + "AL062023_011adv_TRACK.kmz"]
served[API + "AL062023_012adv_CONE.kmz"] = GERT[API + "AL062023_011adv_CONE.kmz"]
asked.clear()
get(nhc.URL)
first = [u for u in asked if "AL062023" in u]
asked.clear()
evs = nhc.parse(get(nhc.URL), NOW)
check("  and they are asked for again at the next poll, read, and then left alone",
      (len(first), [u for u in asked if "AL062023" in u]), (3, []))
check("  a point's time moves with its advisory's: six hours later",
      evs[0].track["points"][0]["t"], utc(2023, 8, 22, 18))

# Addresses that are not the Hurricane Center's own are never fetched.
bad = json.loads(sample)
bad["activeStorms"] = bad["activeStorms"][:1]
bad["activeStorms"][0]["forecastTrack"]["kmzFile"] = "https://example.org/AL062023_011adv_TRACK.kmz"
bad["activeStorms"][0]["trackCone"]["kmzFile"] = "http://www.nhc.noaa.gov/storm_graphics/api/AL062023_011adv_CONE.kmz"
bad["activeStorms"][0]["initialWindExtent"]["kmzFile"] = "https://www.nhc.noaa.gov.example.org/AL062023_initialradii_011adv.kmz"
listed["body"] = json.dumps(bad).encode()
asked.clear()
evs = nhc.parse(nhc.with_graphics(getter)(nhc.URL), NOW)
check("a file at another site, or not over https, is not fetched, and the storm is shown without it",
      (asked, [(e.title, e.track) for e in evs]), ([nhc.URL], [("Tropical Depression Gert", None)]))
check("  the Hurricane Center's own addresses are taken, a look-alike is not",
      [nhc.graphic({"f": {"kmzFile": u}}, "f") is not None for u in
       (API + "x.kmz", "https://nhc.noaa.gov/x.kmz", "https://www.nhc.noaa.gov.example.org/x.kmz",
        "https://evilnhc.noaa.gov/x.kmz", "")],
      [True, True, False, False, False])
listed["body"] = b"<html>Service unavailable</html>"
check("a list that is not JSON is handed on as it came, for parse to refuse",
      nhc.with_graphics(getter)(nhc.URL), listed["body"])

# --- Milton, the demo's storm ---
clock = demo.Clock()
milton_list = demo.getter(nhc.URL)
track_kml = nhc.kml_of(demo.getter(API + "AL142024_012adv_TRACK.kmz"))
cone_kml = nhc.kml_of(demo.getter(API + "AL142024_012adv_CONE.kmz"))
pts, adv = nhc.parse_track(track_kml, utc(2024, 10, 8, 3))
check("Milton's track as NHC sent it: where it is, then eight points to five days, of advisory 12",
      ([p["h"] for p in pts], adv), ([0, 12, 24, 36, 48, 60, 72, 96, 120], "12"))
check("  each with its wind, the last two post-tropical",
      [(p["kt"], p["post"]) for p in pts],
      [(145, False), (145, False), (140, False), (125, False), (110, False), (70, False), (75, False),
       (50, True), (35, True)])
check("  and its time: 10 PM CDT is the advisory's 03:00 UTC, 7 AM CDT 12:00, then every 12 and 24 hours",
      [time.strftime("%d %H:%M", time.gmtime(p["t"])) for p in pts],
      ["08 03:00", "08 12:00", "09 00:00", "09 12:00", "10 00:00", "10 12:00", "11 00:00", "12 00:00", "13 00:00"])
check("  with no advisory time from the list, the points are placed and not timed",
      [p["t"] for p in nhc.parse_track(track_kml)[0]], [None] * 9)
full = nhc.parse_cone(cone_kml)
thinned = nhc.thin(full[0])
check("its cone as sent is one outline of 2,388 corners; thinned, a few hundred, closed, and no smaller",
      (len(full), len(full[0]), 200 < len(thinned) <= nhc.CONE_MAX, thinned[0] == thinned[-1]),
      (1, 2388, True, True))
where = {"Orlando": (28.54, -81.38), "Tampa": (27.95, -82.46), "Miami": (25.76, -80.19),
         "Des Moines": (41.59, -93.62), "its center": (21.8, -89.9)}
check("  thinned it takes in the same places: Orlando, Tampa and the center, not Miami or Des Moines",
      [(n, geo.inside(*p, [thinned]), geo.inside(*p, full)) for n, p in where.items()],
      [("Orlando", True, True), ("Tampa", True, True), ("Miami", False, False), ("Des Moines", False, False),
       ("its center", True, True)])
check("  a ring thinned to a limit doubles its step until it fits",
      len(nhc.thin(full[0], most=60)) <= 61, True)

# A point written in another zone than its advisory, across the clock change.
CHANGE = """<Placemark><ExtendedData><Data name="advisoryNum"><value>30</value></Data>
<Data name="pubAdvTime"><value>1100 PM EDT Sat Oct 31 2026</value></Data></ExtendedData>
<LineString><coordinates>-70,30,0 -69,31,0</coordinates></LineString></Placemark>
<Placemark><description>12 hr Forecast Valid at:  7:00 AM EST November 01, 2026 Maximum Wind: 60 knots (70 mph)</description>
<styleUrl>#s_point</styleUrl><Point><coordinates> -69.0,31.0,0 </coordinates></Point></Placemark>
<Placemark><description>24 hr Forecast Valid at:  8:00 PM EDT November 01, 2026 Maximum Wind: 65 knots (75 mph)</description>
<styleUrl>#h_point</styleUrl><Point><coordinates> -68.0,32.0,0 </coordinates></Point></Placemark>"""
pts, adv = nhc.parse_track(CHANGE, utc(2026, 11, 1, 3))
check("a point written in standard time after an advisory in daylight time is at its own hour",
      [(p["h"], time.strftime("%d %H:%M", time.gmtime(p["t"]))) for p in pts], [(12, "01 12:00"), (24, "02 00:00")])

# --- the date line ---
check("a track across the date line is one line, not a stroke round the world",
      nhc._unwrap([(15.0, -178.0), (16.0, 179.5), (17.0, 177.0)], -176.0), [(15.0, -178.0), (16.0, -180.5), (17.0, -183.0)])
across = [(10.0, -175.0), (10.0, -185.0), (20.0, -185.0), (20.0, -175.0), (10.0, -175.0)]
check("  and a place either side of it is found inside a cone that crosses it",
      [geo.inside(15.0, lon, [across]) for lon in (-178.0, 178.0, 170.0, -170.0)], [True, True, False, False])
check("no cone holds nothing", (geo.inside(15.0, 178.0, []), geo.inside(15.0, 178.0, None)), (False, False))

# --- bad records ---
odd = json.loads(sample)
odd["activeStorms"][0]["latitudeNumeric"] = None
odd["activeStorms"][0]["latitude"] = ""
odd["activeStorms"][1]["latitudeNumeric"] = None        # read from "14.5N", "70.2W"
odd["activeStorms"][1]["longitudeNumeric"] = None
odd["activeStorms"][2]["sitrep_track"] = "<kml>not what was expected</kml>"
odd["activeStorms"][2]["sitrep_cone"] = "<Placemark><Polygon><outerBoundaryIs><coordinates>nonsense here</coordinates>"
odd["activeStorms"][3]["intensity"] = ""
odd["activeStorms"].append("not a storm")
evs = nhc.parse(json.dumps(odd).encode(), NOW)
check("a storm with no position is passed over; one with its position in words only is read",
      [(e.title, e.points) for e in evs[:1]], [("Tropical Storm Franklin", [(14.5, -70.2)])])
check("  files that hold nothing cost the track and not the storm; no wind, no badge, moderate",
      [(e.title, e.track, e.figure, e.severity) for e in evs[1:]],
      [("Tropical Depression Nine", None, {"what": "wind", "value": 35, "kt": 30}, 2),
       ("Post-Tropical Cyclone Hilary", None, None, 2)])
check("no storms is no events", nhc.parse(b'{\n  "activeStorms": []\n}', NOW), [])


def refused(body):
    try:
        nhc.kml_of(body)
    except ValueError as e:
        return str(e)[:8]
    return None


empty = io.BytesIO()
with zipfile.ZipFile(empty, "w") as z:
    z.writestr("icon.png", b"x")
check("a file that is not a KMZ, or has no KML in it, is refused with a reason",
      (refused(b"<html>404</html>"), refused(empty.getvalue())), ("not a KM", "no KML i"))

# --- the wind field ---
wind_kml = nhc.kml_of(demo.getter(API + "AL142024_initialradii_012adv.kmz"))
check("Milton's wind field as NHC sent it: an outline each for 34, 50 and 64 knots, 361 corners apiece",
      [(kt, len(ring)) for kt, ring in nhc.parse_wind(wind_kml)], [(34, 361), (50, 361), (64, 361)])
field = nhc.wind_field(wind_kml, 21.8, -89.9)
check("  round its center, widest first, each as far as the forecast advisory's radii: 70, 40 and 25 nautical miles",
      [(w["kt"], w["nm"]) for w in field], [(34, 70), (50, 40), (64, 25)])
check("  each thinned to a few dozen corners, closed, the center inside",
      [(12 < len(w["ring"]) <= 61, w["ring"][0] == w["ring"][-1], geo.inside(21.8, -89.9, [w["ring"]])) for w in field],
      [(True, True, True)] * 3)
check("  Progreso, 63 km off, is in the 50 knot wind and not the 64; Merida, 97 km, in the 34 only",
      [[geo.inside(a, b, [w["ring"]]) for w in field] for a, b in ((21.28, -89.66), (20.97, -89.62))],
      [[True, True, False], [True, False, False]])
check("  in the advisory's words, which were \"up to 30 miles (45 km)\" and \"up to 80 miles (130 km)\"",
      nhc._reach(field), "Hurricane-force winds out to 30 miles (45 km) from the center, tropical-storm-force "
      "winds out to 80 miles (130 km) from the center. " + nhc.WIND_CAVEAT)
check("  a tropical storm's, with no 64 knot outline, names the one wind",
      nhc._reach(field[:2]).split(". ")[0], "Tropical-storm-force winds out to 80 miles (130 km) from the center")
check("an outline that is not round the storm's center is not its wind field",
      nhc.wind_field(wind_kml, 27.0, -84.0), [])
check("  nor is one named for no wind NHC draws, or a file with nothing in it",
      (nhc.wind_field(wind_kml.replace("<name>34</name>", "<name>35</name>"), 21.8, -89.9)[0]["kt"],
       nhc.wind_field("<kml>nothing</kml>", 21.8, -89.9), nhc.wind_field("", 21.8, -89.9)), (50, [], []))

# --- the store: the cone decides whose storm it is ---
cfg = config.load(None)


def placed(station, places=()):
    st = Store(station=station, places=places)
    src = [s for s in catalog.build(cfg, st, getter=demo.getter, clock=clock) if s.name == "nhc"][0]
    ok = src.poll()
    rows = [e for e in st.snapshot(clock()) if e["source"] == "nhc"]
    return ok, src, st, rows


ok, src, st, rows = placed(demo.town("Orlando, FL")[1])
row = rows[0]
check("the demo has its storm, read and current on the demo's day",
      (ok, src.status(clock())["state"], [r["title"] for r in rows],
       time.strftime("%Y-%m-%d %H:%M", time.gmtime(row["time"]))),
      (True, "live", ["Hurricane Milton, category 5"], "2026-11-08 03:00"))
check("  a hurricane is extreme, its badge its wind",
      (row["severity"], row["figure"]), (4, {"what": "wind", "value": 165, "kt": 145}))
check("  inside its cone, Orlando has it as Local and pinned, the distance still the center's, 1,138 km southwest",
      (row["tier"], row["pinned"], row["pin"], round(row["distance_km"]), row["compass"], row["mark"]),
      ("local", True, "near", 1138, "SW", [21.8, -89.9]))
check("  the picture carries its eight forecast points and its cone, the times on the demo's day",
      ([p["h"] for p in row["track"]["points"]], len(row["track"]["cone"]),
       [round(p["t"] - row["time"]) for p in row["track"]["points"][:2]]),
      ([12, 24, 36, 48, 60, 72, 96, 120], 1, [9 * 3600, 21 * 3600]))
check("  and its wind field, and the card says how far it reaches",
      ([w["kt"] for w in row["track"]["wind"]],
       [d["text"].split(",")[0] for d in st.detail("nhc:al142024") if d["label"] == "Wind field"]),
      ([34, 50, 64], ["Hurricane-force winds out to 30 miles (45 km) from the center"]))
check("  under 12 KB of the picture", len(json.dumps(row)) < 12000, True)
ok, src, st, rows = placed(demo.STATION)
check("outside it, Des Moines has it by its distance: National, not pinned",
      (rows[0]["tier"], rows[0]["pinned"], round(rows[0]["distance_km"])), ("national", False, 2228))
home = [{"name": "Mom's", "lat": 27.95, "lon": -82.46, "radius_km": 80.0, "country": "", "areas": []},
        {"name": "Miami flat", "lat": 25.76, "lon": -80.19, "radius_km": 80.0, "country": "", "areas": []}]
ok, src, st, rows = placed(demo.STATION, home)
check("a followed place inside the cone is named on it, by the center's distance (NHC's own: 1015 km SW of Tampa);"
      " one outside is not",
      (rows[0]["near"], rows[0]["pinned"]),
      ([{"place": "Mom's", "distance_km": 1014.9, "compass": "SW"}], True))
check("  and the voice says whose it is, the storm and its category",
      voice.spoken(rows[0]), "For Mom's. Hurricane Milton, category 5")
# Merida is in the 34 knot wind, 97 km from the center, and outside the cone.
MERIDA = (20.97, -89.62)
st = Store(station=MERIDA, local_km=50.0)
src = [x for x in catalog.build(cfg, st, getter=demo.getter, clock=clock) if x.name == "nhc"][0]
src.poll()
row = [e for e in st.snapshot(clock()) if e["source"] == "nhc"][0]
check("a station in the storm's wind and outside its cone has it as Local, though past its Local distance",
      (geo.inside(*MERIDA, row["track"]["cone"]), row["tier"], round(row["distance_km"])), (False, "local", 97))
ok, src, st, rows = placed(demo.STATION, [{"name": "Merida", "lat": MERIDA[0], "lon": MERIDA[1], "radius_km": 50.0,
                                           "country": "", "areas": []}])
check("  and a followed place there is named on it, past the place's own reach",
      rows[0]["near"], [{"place": "Merida", "distance_km": 96.7, "compass": "NNW"}])
ok, src, st, rows = placed(demo.STATION, home)
st.follow("nhc:al142024", clock())
kept = follow._event(json.loads(json.dumps(dataclasses.asdict(st.follows()[0]["nhc:al142024"]["event"]))))
check("a followed storm keeps its track, cone and wind field through followed.json",
      (len(kept.track["points"]), geo.inside(27.95, -82.46, kept.track["cone"]), kept.figure["kt"],
       [w["nm"] for w in kept.track["wind"]]), (8, True, 145, [70, 40, 25]))

# --- the switch ---
srcs = catalog.build(cfg, Store(), getter=demo.getter, clock=clock)
check("on unless turned off, https, every ten minutes, sharing the Weather Service's chip",
      [(s.name, s.label, s.url, s.interval, s.group) for s in srcs if s.group == "weather"],
      [("nws", "NWS", "https://api.weather.gov/alerts/active?status=actual", 180.0, "weather"),
       ("nhc", "Hurricanes", "https://www.nhc.noaa.gov/CurrentStorms.json", 600.0, "weather")])
cfg["sources"]["nhc"]["enabled"] = False
check("  off builds none", [s.name for s in catalog.build(cfg, Store(), getter=demo.getter, clock=clock)
                             if s.name == "nhc"], [])
check("a feed of the operator's own cannot take its name", "nhc" in catalog.BUILTIN, True)

# --- in a real page ---
TMP = Path(tempfile.mkdtemp(prefix="sitrep-nhc-test-"))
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

PAGE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 50000);
  await until(() => picture && stationMarker && settings && picture.events.some(e => e.source === "nhc"), 30000);
  const ev = picture.events.find(e => e.source === "nhc");
  const tab = (t) => { tier = t; drawMarkers(); };
  const dots = () => [...document.querySelectorAll(".trkpt span")];
  tab("all");
  const g = tracks.get(ev.key);
  const layers = g ? g.getLayers() : [];
  out.drawn = [tracks.size, layers.filter(l => l instanceof L.Polygon).length,
               layers.filter(l => l instanceof L.Polyline && !(l instanceof L.Polygon)).length,
               layers.filter(l => l instanceof L.Marker).length];
  out.letters = dots().map(x => x.textContent + (x.classList.contains("post") ? "*" : "")).join(" ");
  out.colors = dots().map(x => x.className.replace(" post", ""));
  out.line = layers.filter(l => l instanceof L.Polyline && !(l instanceof L.Polygon))
    .map(l => l.getLatLngs().map(p => [p.lat, p.lng]))[0];
  const badge = () => { const m = markers.get(ev.key); return m && m.getElement() ? m.getElement().textContent : null; };
  out.badge = [badge(), figureText(ev)];
  const was = settings.units;
  settings.units = "km"; drawMarkers();
  out.km = [badge(), dots()[0].title];
  settings.units = was; drawMarkers();
  out.title = dots()[4].title;
  out.point = trackPopup(ev, ev.track.points[0]).innerText.replace(/\\s+/g, " ");
  out.timed = /Forecast, 12 hours ahead: \\w{3}, \\w{3} \\d+, \\d+:\\d\\d/.test(trackPopup(ev, ev.track.points[0]).textContent);
  const fields = layers.filter(l => l instanceof L.Polygon && l.options.fillOpacity === 0.3);
  out.fields = fields.map(l => [l.options.color, l.getBounds().contains([21.8, -89.9])]);
  out.sevs = [2, 3, 4].map(sevColor);
  out.wind = ev.track.wind.map(w => windPopup(ev, w).textContent);
  settings.units = "km";
  out.windkm = windPopup(ev, ev.track.wind[2]).textContent;
  settings.units = was;
  out.cone = conePopup(ev).textContent.includes(CONE_SAYS) && conePopup(ev).textContent.includes("Hurricane Milton");
  tab("local");
  out.local = [ev.tier, tracks.size, dots().length, markers.has(ev.key)];
  tab("national");
  out.national = [tracks.size, dots().length, markers.has(ev.key)];
  tab("all");
  select(ev.key, false, false, true);
  await nap(1600);
  const b = map.getBounds();
  out.framed = [b.contains([21.8, -89.9]), b.contains([31.0, -63.0]), b.contains(tracks.get(ev.key).getBounds())];
  out.chips = [...document.querySelectorAll("#sources .src")].map(x => x.textContent).filter(t => /Weather|NWS|Hurricanes/.test(t));
  out.chip = [...document.querySelectorAll("#sources .src")].filter(x => /Weather/.test(x.textContent)).map(x => x.title)[0];
  resolve(JSON.stringify(out));
})
"""

try:
    got = json.loads(_browser.evaluate(base, PAGE) or "{}")
finally:
    proc.terminate()
    proc.wait(timeout=10)

check("the page ran to its end", got.get("unfinished"), None)
check("the storm's forecast is drawn: one cone and three wind outlines, one track, eight points",
      got.get("drawn"), [1, 4, 1, 8])
check("  each point the Hurricane Center's letter for its strength, the post-tropical ones marked",
      got.get("letters"), "M M M M H H S* S*")
check("  in that strength's color: a hurricane extreme, a storm severe",
      got.get("colors"), ["sev4"] * 6 + ["sev3"] * 2)
check("  the track runs from the storm's own marker through the points",
      (got.get("line") or [None])[0::8], [[21.8, -89.9], [31.0, -63.0]])
check("the storm's marker is its wind on a badge", got.get("badge"), ["165 mph", "165 mph"])
check("  in the display's units, as NHC rounds them", got.get("km"), ["270 km/h", "In 12 hours: 270 km/h, category 5 hurricane"])
check("  a point says what the storm is forecast to be there", got.get("title"), "In 60 hours: 80 mph, category 1 hurricane")
check("a point's popup: the storm, how far ahead and when, its wind, and what the cone is",
      (got.get("point", "").startswith("Hurricane Milton") and "Forecast, 12 hours ahead: " in got.get("point", ""),
       "165 mph, category 5 hurricane" in got.get("point", ""),
       "It is not the storm's size" in got.get("point", ""), got.get("timed")),
      (True, True, True, True))
check("  the cone's popup is the storm's, and says what the cone is", got.get("cone"), True)
check("the wind field is drawn round the center, widest first, in a depression's, a storm's and a hurricane's color",
      got.get("fields"), [[c, True] for c in got.get("sevs") or []])
check("  each touched for its wind, exact, and how far it reaches as the advisory writes it",
      [w.replace("Hurricane Milton", "").split(WIND_SAYS)[0] for w in got.get("wind") or []],
      ["Winds of 39 mph or more (tropical-storm force), out to 80 miles from the center",
       "Winds of 58 mph or more, out to 45 miles from the center",
       "Winds of 74 mph or more (hurricane force), out to 30 miles from the center"])
check("  and says it is the farthest reach, not every place inside",
      [WIND_SAYS in w for w in got.get("wind") or []], [True] * 3)
check("  in kilometers where the display is",
      (got.get("windkm") or "").split(WIND_SAYS)[0],
      "Hurricane MiltonWinds of 119 km/h or more (hurricane force), out to 45 km from the center")
check("from Des Moines it is National: not drawn on the Local tab", got.get("local"), ["national", 0, 0, False])
check("  drawn on the National tab", got.get("national"), [1, 8, True])
check("chosen for its card, the map frames the whole forecast, from its center to the last point",
      got.get("framed"), [True, True, True])
check("it shares the Weather Service's chip on the bar", got.get("chips"), ["Weather 2"])
check("  which names both feeds", [line.split(":")[0] for line in (got.get("chip") or "").split("\n")],
      ["NWS", "Hurricanes"])
finish()
