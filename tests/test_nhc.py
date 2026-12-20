"""The National Hurricane Center's storms, each with its forecast track,
its cone, its wind field, its storm surge and the watches and warnings
on the coast.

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
- The storm surge is NHC's peak surge forecast (Scott, 2026-12-20: "add
  the storm surge"): each stretch of coast and each bay with its height
  above ground, the list the public advisory prints. Milton's file is
  2.3 MB as sent, 20,194 corners to one river; what is kept of it is
  under 12 KB, and its nine highest areas are the advisory's own. It is
  a bare KML at another address than the other three, fetched and kept
  the same way.
- The coastal watches and warnings are NHC's lines from breakpoint to
  breakpoint (Scott, 2026-12-20: "add the coastal watches and
  warnings"), each a hurricane or tropical storm watch or warning, on
  any country's coast. Milton's 19 lines are the four kinds its advisory
  lists, Yucatan's among them. On the page a coast touched answers for
  the spot: every warning there and every surge height.
- The storm surge watch and warning are the land at risk (Scott,
  2026-12-20: "add the storm surge watches and warnings"), NHC's
  outlines on a 2.5 km grid. Milton's, from NHC's archive, have Fort
  Myers Beach and St. Petersburg under the warning and Jacksonville
  Beach under the watch, as its advisory says, and Orlando under
  neither. The list's field for them has been null in every list seen:
  its shape is NHC's reference's.
- The forecast wind radii (Scott, 2026-12-20: "add the forecast wind
  radii") are NHC's outlines for each forecast position, which carry no
  hour. Each set is matched to the forecast point its innermost outline
  holds, and measured: Milton's come out as its forecast advisory's own
  table, all eight positions, every quarter. A point touched on the page
  has that wind field drawn round it while its popup is open.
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
BEST = "https://www.nhc.noaa.gov/gis/best_track/"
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
        API + "AL062023_initialradii_011adv.kmz": (DATA / "nhc_AL062023_initialradii_011adv.kmz").read_bytes(),
        API + "AL062023_forecastradii_011adv.kmz": (DATA / "nhc_AL062023_forecastradii_011adv.kmz").read_bytes(),
        BEST + "al062023_best_track.kmz": (DATA / "nhc_al062023_best_track.kmz").read_bytes()}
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
check("the list, then each storm's track, cone, wind field, warnings and surge where it names them, and its"
      " past track: Hilary's only that",
      (asked[0], len(asked), sorted(u.rsplit("/", 1)[1] for u in asked[1:])),
      (nhc.URL, 20, ["AL062023_011adv_CONE.kmz", "AL062023_011adv_TRACK.kmz", "AL062023_forecastradii_011adv.kmz",
                     "AL062023_initialradii_011adv.kmz",
                     "AL082023_006adv_CONE.kmz", "AL082023_006adv_TRACK.kmz", "AL082023_006adv_WW.kmz",
                     "AL082023_forecastradii_006adv.kmz", "AL082023_initialradii_006adv.kmz",
                     "AL092023_003adv_CONE.kmz", "AL092023_003adv_TRACK.kmz",
                     "AL092023_003adv_WW.kmz", "AL092023_PeakStormSurge_003adv.kml", "AL092023_forecastradii_003adv.kmz",
                     "AL092023_initialradii_003adv.kmz", "al062023_best_track.kmz", "al082023_best_track.kmz",
                     "al092023_best_track.kmz", "ep092023_best_track.kmz"]))
check("  the surge from its own address, the others from theirs",
      sorted({u.rsplit("/", 1)[0] for u in asked[1:]}),
      ["https://www.nhc.noaa.gov/gis/best_track", "https://www.nhc.noaa.gov/gis/peakSurge",
       "https://www.nhc.noaa.gov/storm_graphics/api"])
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
check("the next poll does not fetch Gert's files again, and asks once more for the fourteen it could not get",
      (len(asked), any("AL062023" in u.upper() for u in asked), evs[0].track == gert.track), (15, False, True))

# --- where a storm has been: NHC's best track, Gert's as NHC keeps it now ---
rows = nhc.parse_past(nhc.kml_of(GERT[BEST + "al062023_best_track.kmz"]))
check("the best track's positions, the oldest first: Gert's 67, from a low east of the islands on August 19 to"
      " a low again on September 4; the wind's outlines in the file are passed over",
      (len(rows), rows[0], rows[-1]),
      (67, [utc(2023, 8, 19, 0), 14.7, -46.6, 30, "LO"], [utc(2023, 9, 4, 12), 39.4, -50.8, 40, "LO"]))
past = gert.track["past"]
check("a storm's past track is the positions before its advisory's hour: Gert's thirteen, to 00:00 UTC that day",
      (len(past), past[0], past[-1]),
      (13, {"lat": 14.7, "lon": -46.6, "t": utc(2023, 8, 19, 0), "kt": 30, "says": "low", "post": True},
       {"lat": 17.0, "lon": -57.9, "t": utc(2023, 8, 22, 0), "kt": 25, "says": "tropical depression", "post": False}))
check("  the card says since when, and that the positions are working ones",
      [(d["label"], d.get("time") or d.get("text")) for d in gert.details if d["label"] in ("Followed since", "Past track")],
      [("Followed since", utc(2023, 8, 19, 0)), ("Past track", nhc.PAST_CAVEAT)])
check("what a position was, in words: a hurricane by its category, the rest by the best track's code",
      [nhc._was(k, c) for k, c in ((145, "HU"), (70, "HU"), (45, "TS"), (60, "EX"), (30, "DB"), (30, "??"), (None, "HU"))],
      ["category 5 hurricane", "category 1 hurricane", "tropical storm", "extratropical", "disturbance", "", "hurricane"])
across = nhc.past_track([[1.0, 15.0, -179.0, 50, "TS"], [2.0, 15.0, 179.5, 50, "TS"], [3.0, 15.0, 178.0, 50, "TS"]],
                        15.0, 177.0, 9.0, nhc._was)
check("a track across the date line runs on to the center without a jump", [q["lon"] for q in across], [181.0, 179.5, 178.0])
check("a file with no positions in it, or of something else, is no past track",
      (nhc.parse_past(""), nhc.parse_past(nhc.kml_of(GERT[API + "AL062023_011adv_CONE.kmz"])),
       nhc.past_track([["x"], None, [1.0, 2.0]], 0.0, 0.0, 9.0, nhc._was)), ([], [], []))
# The list numbers the best track by no advisory: it is fetched again when its file is written anew.
later = json.loads(sample)
later["activeStorms"][0]["bestTrackGIS"]["fileUpdateTime"] = "2023-08-22T08:55:52.439Z"
listed["body"] = json.dumps(later).encode()
asked.clear()
get(nhc.URL)
first = [u for u in asked if "al062023" in u]
asked.clear()
get(nhc.URL)
check("the best track is fetched again when the list says its file was written anew, and then left alone",
      (first, [u for u in asked if "al062023" in u]), ([BEST + "al062023_best_track.kmz"], []))
listed["body"] = sample
get(nhc.URL)

# Franklin's watches and warnings arrive, NHC's file of that advisory: Hispaniola's coast.
FRANKLIN_WW = API + "AL082023_006adv_WW.kmz"
served[FRANKLIN_WW] = (DATA / "nhc_AL082023_006adv_WW.kmz").read_bytes()
franklin = nhc.parse(get(nhc.URL), NOW)[1]
check("a storm's watches and warnings: Franklin's four lines on Hispaniola and the Turks and Caicos, the warning"
      " first",
      [(w["what"], len(w["line"]), w["line"][0]) for w in franklin.track["warn"]],
      [("Tropical Storm Warning", 13, [18.15, -68.68]), ("Tropical Storm Watch", 11, [19.7, -71.74]),
       ("Tropical Storm Watch", 4, [21.31, -71.65]), ("Tropical Storm Watch", 2, [21.31, -71.2])])
check("  its line in the list names them, and the card gives NHC's meaning for each",
      (franklin.summary.split(". ")[-1],
       [(d["label"], d["text"]) for d in franklin.details if d["label"] in nhc.WARNINGS]),
      ("In effect on the coast: Tropical Storm Warning, Tropical Storm Watch.",
       [("Tropical Storm Warning", "In effect where the map shows it. Tropical storm conditions are expected"
         " somewhere within the warning area within 36 hours."),
        ("Tropical Storm Watch", "In effect where the map shows it. Tropical storm conditions are possible"
         " within the watch area, generally within 48 hours.")]))
del served[FRANKLIN_WW]

# Nine's surge forecast arrives, a bare KML: read once, and all that storm has.
NINE_SURGE = "https://www.nhc.noaa.gov/gis/peakSurge/AL092023_PeakStormSurge_003adv.kml"
SURGE_KML = """<?xml version='1.0' encoding='utf-8'?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>
<Placemark><name>Baffin Bay...1-3 ft</name><description>1-3 ft</description><Polygon><outerBoundaryIs><LinearRing>
<coordinates>-97.6,27.2,0 -97.4,27.2,0 -97.4,27.4,0 -97.6,27.4,0 -97.6,27.2,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
<Placemark><name>Sabine Lake...6-10 ft</name><Polygon><outerBoundaryIs><LinearRing>
<coordinates>-93.9,29.8,0 -93.8,29.8,0 -93.8,29.9,0 -93.9,29.8,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
<Placemark><name>Sabine Lake...6-10 ft</name><Polygon><outerBoundaryIs><LinearRing>
<coordinates>-93.9,30.0,0 -93.8,30.0,0 -93.8,30.1,0 -93.9,30.0,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
<Placemark><name>Mouth of the Rio Grande, TX to Sargent, TX...2-4 ft</name><LineString>
<coordinates>-97.15,25.96,0 -97.2,27.0,0 -95.6,28.77,0</coordinates></LineString></Placemark>
<Placemark><name>Nowhere...0-0 ft</name><LineString><coordinates>-97,25,0 -97,26,0</coordinates></LineString></Placemark>
<Placemark><name>A point is not a stretch...2-4 ft</name><LineString><coordinates>-97,25,0</coordinates></LineString></Placemark>
<Placemark><name>Sargent</name><Point><coordinates>-95.6,28.77,0</coordinates></Point></Placemark>
<Placemark><name>2-4 ft</name><description>a label</description><Point><coordinates>-97,27,0</coordinates></Point></Placemark>
</Document></kml>"""
served[NINE_SURGE] = SURGE_KML.encode()
evs = nhc.parse(get(nhc.URL), NOW)
nine = evs[2]
check("a storm's surge forecast, a bare KML: its stretches of coast and bays, the highest first; a bay sent in two"
      " pieces is one; a height of nothing, a single point and the file's labels are not areas",
      [(a["name"], a["ft"], len(a.get("line") or []), len(a.get("rings") or [])) for a in nine.track["surge"]],
      [("Sabine Lake", [6, 10], 0, 2), ("Mouth of the Rio Grande, TX to Sargent, TX", [2, 4], 3, 0),
       ("Baffin Bay", [1, 3], 0, 1)])
check("  it is all Nine has, with no track; the card says both, the areas of a height together, and what the height is",
      ((nine.track["points"], nine.track["cone"], nine.track["wind"]),
       [(d["label"], d["text"]) for d in nine.details if d["label"] in ("Forecast", "Storm surge") or "Surge" in d["label"]]),
      (([], [], []),
       [("Forecast", "No forecast track with this advisory"), ("Surge 6-10 ft", "Sabine Lake (1.8-3.0 m)"),
        ("Surge 2-4 ft", "Mouth of the Rio Grande, TX to Sargent, TX (0.6-1.2 m)"),
        ("Surge 1-3 ft", "Baffin Bay (0.3-0.9 m)"), ("Storm surge", nhc.SURGE_CAVEAT)]))
check("  and its line in the list says how high", nine.summary,
      "Maximum sustained winds 35 mph (55 km/h), moving west-northwest, minimum pressure 1008 mb."
      " Storm surge forecast up to 10 ft (3.0 m).")
asked.clear()
again = nhc.parse(get(nhc.URL), NOW)
check("  it is not fetched again while the advisory stands", (NINE_SURGE in asked, again[2].track == nine.track),
      (False, True))
del served[NINE_SURGE]

# A newer advisory for Gert: its files are fetched; when they cannot be, the last stand.
newer = json.loads(sample)
g = newer["activeStorms"][0]
for part in ("forecastTrack", "trackCone", "initialWindExtent", "forecastWindRadiiGIS"):
    g[part]["advNum"] = "012"
    g[part]["issuance"] = "2023-08-22T09:00:00.000Z"
    g[part]["kmzFile"] = g[part]["kmzFile"].replace("_011adv", "_012adv")
listed["body"] = json.dumps(newer).encode()
asked.clear()
evs = nhc.parse(get(nhc.URL), NOW)
check("a newer advisory's files are asked for; not to be had, the storm keeps the last advisory's forecast",
      (sorted(u.rsplit("/", 1)[1] for u in asked if "AL062023" in u), evs[0].track["points"][0]["h"],
       [d["text"] for d in evs[0].details if d["label"] == "Forecast"]),
      (["AL062023_012adv_CONE.kmz", "AL062023_012adv_TRACK.kmz", "AL062023_forecastradii_012adv.kmz",
        "AL062023_initialradii_012adv.kmz"], 12, []))
served[API + "AL062023_forecastradii_012adv.kmz"] = GERT[API + "AL062023_forecastradii_011adv.kmz"]
served[API + "AL062023_initialradii_012adv.kmz"] = GERT[API + "AL062023_initialradii_011adv.kmz"]
served[API + "AL062023_012adv_TRACK.kmz"] = GERT[API + "AL062023_011adv_TRACK.kmz"]
served[API + "AL062023_012adv_CONE.kmz"] = GERT[API + "AL062023_011adv_CONE.kmz"]
asked.clear()
get(nhc.URL)
first = [u for u in asked if "AL062023" in u]
asked.clear()
evs = nhc.parse(get(nhc.URL), NOW)
check("  and they are asked for again at the next poll, read, and then left alone",
      (len(first), [u for u in asked if "AL062023" in u]), (4, []))
check("  a point's time moves with its advisory's: six hours later",
      evs[0].track["points"][0]["t"], utc(2023, 8, 22, 18))

# Addresses that are not the Hurricane Center's own are never fetched.
bad = json.loads(sample)
bad["activeStorms"] = bad["activeStorms"][:1]
bad["activeStorms"][0]["forecastTrack"]["kmzFile"] = "https://example.org/AL062023_011adv_TRACK.kmz"
bad["activeStorms"][0]["trackCone"]["kmzFile"] = "http://www.nhc.noaa.gov/storm_graphics/api/AL062023_011adv_CONE.kmz"
bad["activeStorms"][0]["forecastWindRadiiGIS"]["kmzFile"] = "ftp://www.nhc.noaa.gov/AL062023_forecastradii_011adv.kmz"
bad["activeStorms"][0]["bestTrackGIS"]["kmzFile"] = "https://example.org/gis/best_track/al062023_best_track.kmz"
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
# --- the coastal watches and warnings ---
warn_kml = nhc.kml_of(demo.getter(API + "AL142024_012adv_WW.kmz"))
warns = nhc.parse_warnings(warn_kml)
check("Milton's watches and warnings as NHC sent them: 19 lines, the strongest first, the four kinds its advisory"
      " lists",
      [(k, sum(1 for w in warns if w["what"] == k)) for k in dict.fromkeys(w["what"] for w in warns)],
      [("Hurricane Warning", 2), ("Hurricane Watch", 6), ("Tropical Storm Warning", 9), ("Tropical Storm Watch", 2)])
check("  the hurricane warning is Florida's west coast, Suwannee River to Bonita Beach, and Yucatan's, Celestun"
      " to Rio Lagartos",
      [(w["line"][0], w["line"][-1]) for w in warns[:2]],
      [([29.3, -83.17], [26.32, -81.84]), ([20.86, -90.4], [21.61, -88.18])])
check("a line named for anything else, a point, or a file of something else is no warning",
      (nhc.parse_warnings(warn_kml.replace("<name>Hurricane Warning</name>", "<name>Storm Surge Warning</name>"))[0]["what"],
       nhc.parse_warnings("<Placemark><name>Hurricane Warning</name><LineString><coordinates>-80,25,0</coordinates>"
                          "</LineString></Placemark>"),
       nhc.parse_warnings(wind_kml), nhc.parse_warnings("")),
      ("Hurricane Watch", [], [], []))

# --- the forecast wind radii ---
radii_kml = nhc.kml_of(demo.getter(API + "AL142024_forecastradii_012adv.kmz"))
sets = nhc.wind_sets(radii_kml)
check("Milton's forecast wind radii as NHC sent them: 22 outlines with no hour on them, in nine sets, the weakest"
      " wind first in each",
      (len(nhc.parse_wind(radii_kml)), [[kt for kt, _ in g] for g in sets]),
      (22, [[34, 50, 64]] * 5 + [[34, 50]] * 3 + [[34]]))
here = [{"h": 0, "lat": 21.8, "lon": -89.9}] + nhc.parse_track(track_kml)[0][1:]
radii = nhc.forecast_radii(json.loads(json.dumps(sets)), here)
# The forecast advisory of that hour, al142024.fstadv.012: NE, SE, SW, NW.
TABLE = {
    12: {64: [20, 25, 25, 20], 50: [30, 35, 35, 40], 34: [70, 70, 80, 90]},
    24: {64: [20, 30, 30, 20], 50: [40, 45, 45, 40], 34: [100, 90, 90, 110]},
    36: {64: [30, 30, 30, 30], 50: [70, 50, 50, 60], 34: [130, 130, 100, 130]},
    48: {64: [30, 40, 40, 40], 50: [70, 70, 70, 80], 34: [180, 150, 120, 150]},
    60: {50: [70, 60, 50, 80], 34: [220, 160, 120, 160]},
    72: {50: [90, 30, 60, 90], 34: [250, 170, 150, 180]},
    96: {50: [40, 40, 60, 40], 34: [250, 170, 200, 160]},
    120: {34: [120, 80, 120, 100]},
}
check("  each set is the forecast point's that its innermost outline holds, and measures as the forecast advisory's"
      " table: all eight positions, every wind, every quarter",
      {h: {r["kt"]: r["nm"] for r in radii[h]} for h in radii if h}, TABLE)
check("  the first set is the storm's now, and agrees with its wind field",
      [(r["kt"], max(r["nm"])) for r in radii[0]], [(w["kt"], w["nm"]) for w in field])
check("  a set round no point is nobody's; nor are a depression's outlines, which NHC sends as one spot, for Gert"
      " on the wrong side of the world",
      (nhc.forecast_radii(sets, [{"h": 12, "lat": 40.0, "lon": -50.0}]),
       nhc.forecast_radii(nhc.wind_sets(nhc.kml_of(GERT[API + "AL062023_forecastradii_011adv.kmz"])),
                          [{"h": 0, "lat": 17.1, "lon": -58.4}, {"h": 12, "lat": 17.5, "lon": -59.5}]),
       nhc.forecast_radii(None, here), nhc.forecast_radii([["junk"], 7], here)),
      ({}, {}, {}, {}))

# --- the storm surge watch and warning ---
SS = API + "AL142024_WatchWarningSS_012adv.kml"
flood_kml = nhc.kml_of(demo.getter(SS))
flood = nhc.parse_surge_warnings(flood_kml)
check("Milton's storm surge watch and warning as NHC sent them, 71 KB bare, seven outlines: the warning first,"
      " one of its five too small to keep",
      (len(flood_kml), flood_kml.count("<outerBoundaryIs>"), [(f["what"], len(f["rings"])) for f in flood]),
      (71011, 7, [("Storm Surge Warning", 4), ("Storm Surge Watch", 2)]))
check("  thinned from 755 corners to under 200 an outline, under 7 KB in all",
      (max(len(r) for f in flood for r in f["rings"]) <= 201, len(json.dumps(flood)) < 7000), (True, True))


def under(lat, lon):
    return [f["what"] for f in flood if geo.inside(lat, lon, f["rings"])]


check("  the advisory's: the warning on Florida's west coast (Fort Myers Beach, St. Petersburg), the watch from"
      " Sebastian Inlet to Edisto Beach (Jacksonville Beach); Orlando and Pensacola under neither",
      [under(*q) for q in ((26.45, -81.95), (27.77, -82.64), (30.29, -81.39), (28.54, -81.38), (30.33, -87.14))],
      [["Storm Surge Warning"], ["Storm Surge Warning"], ["Storm Surge Watch"], [], []])
check("an outline named for anything else, or a file of something else, is no surge warning",
      (nhc.parse_surge_warnings(flood_kml.replace("<name>Storm Surge Warning</name>", "<name>Proposed</name>"))[0]["what"],
       nhc.parse_surge_warnings(warn_kml), nhc.parse_surge_warnings("")), ("Storm Surge Watch", [], []))
check("the list's field for it gives the address as kmlFile, NHC's reference says; only NHC's own is taken",
      [nhc.graphic({"stormSurgeWatchWarningGIS": {"advNum": "012", "kmlFile": u}}, "stormSurgeWatchWarningGIS",
                   "kmlFile") is not None for u in (SS, "https://www.nhc.noaa.gov.example.org/x.kml", "")],
      [True, False, False])
asked.clear()
listed["body"] = demo.getter(nhc.URL)
served.update({u: demo.getter(u) for u in (
    SS, API + "AL142024_012adv_TRACK.kmz", API + "AL142024_012adv_CONE.kmz", API + "AL142024_012adv_WW.kmz",
    API + "AL142024_initialradii_012adv.kmz", API + "AL142024_forecastradii_012adv.kmz",
    "https://www.nhc.noaa.gov/gis/peakSurge/AL142024_PeakStormSurge_012adv.kml", BEST + "al142024_best_track.kmz")})
milton = nhc.parse(get(nhc.URL), NOW)[0]
check("the demo's Milton has where it had been, its hours moved to the demo's day: fifteen positions, the last"
      " three hours before the advisory",
      (len(milton.track["past"]), milton.track["past"][-1]["t"], milton.track["past"][-1]["says"]),
      (15, milton.time - 3 * 3600, "category 5 hurricane"))
check("fetched with the storm's other seven files, and on its card with NHC's meaning",
      (len(asked) - 1, SS in asked, [f["what"] for f in milton.track["flood"]],
       [d["text"] for d in milton.details if d["label"] == "Storm Surge Warning"]),
      (8, True, ["Storm Surge Warning", "Storm Surge Watch"],
       ["In effect where the map shows it. " + nhc.SURGE_WARNINGS["Storm Surge Warning"]]))

# --- the storm surge ---
surge_file = demo.getter("https://www.nhc.noaa.gov/gis/peakSurge/AL142024_PeakStormSurge_012adv.kml")
surge_kml = nhc.kml_of(surge_file)
check("Milton's peak surge file as NHC sent it, 2.3 MB, read bare as it comes and zipped as the demo keeps it",
      (len(surge_kml), nhc.kml_of(surge_kml.encode("utf-8")) == surge_kml, surge_kml.count("<coordinates>")),
      (2330534, True, 58))
surge = nhc.parse_surge(surge_kml)
# The public advisory of that hour, al142024.public.012: its nine highest areas.
ADVISORY = """Anclote River, FL to Englewood, FL...10-15 ft
Tampa Bay...10-15 ft
Englewood, FL to Bonita Beach, FL...6-10 ft
Charlotte Harbor...6-10 ft
Yankeetown, FL to Anclote River, FL...5-10 ft
Bonita Beach, FL to Chokoloskee, FL...4-7 ft
Suwannee River, FL to Yankeetown, FL...3-5 ft
Chokoloskee, FL to Flamingo, FL...3-5 ft
Flagler/Volusia County Line, FL to Altamaha Sound, GA...3-5 ft"""
check("  23 stretches of coast and bays, the highest first: the nine over 4 feet are the advisory's own list",
      (len(surge), sorted("%s...%d-%d ft" % (a["name"], a["ft"][0], a["ft"][1]) for a in surge[:9]),
       [a["ft"][1] for a in surge] == sorted((a["ft"][1] for a in surge), reverse=True)),
      (23, sorted(ADVISORY.split("\n")), True))
check("  twelve are lines along the coast, eleven are bays, a bay's shoreline cut to forty corners or fewer",
      (sum(1 for a in surge if a.get("line")), sum(1 for a in surge if a.get("rings")),
       max(len(r) for a in surge for r in a.get("rings") or []) <= 41,
       [len(r) for a in surge if a["name"] == "St. Johns River" for r in a["rings"]][0] >= 12),
      (12, 11, True, True))
check("  and what is kept of the 2.3 MB is under 12 KB", len(json.dumps(surge)) < 12000, True)
tampa = [a for a in surge if a["name"] == "Tampa Bay"][0]
check("  the outline that is left of Tampa Bay still holds the middle of the bay, and not Orlando",
      (geo.inside(27.75, -82.55, tampa["rings"]), geo.inside(28.54, -81.38, tampa["rings"])), (True, False))
check("a file with no surge in it gives none", (nhc.parse_surge("<kml>nothing</kml>"), nhc.parse_surge(wind_kml)), ([], []))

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
check("  each point with its forecast wind radii, and the card says how far they reach in two days",
      ([len(p.get("radii") or []) for p in row["track"]["points"]],
       [d["text"].split("; ")[1] for d in st.detail("nhc:al142024") if d["label"] == "In 48 hours"]),
      ([3, 3, 3, 3, 2, 2, 2, 1],
       ["hurricane-force winds out to 45 miles (75 km), tropical-storm-force winds out to 205 miles (335 km)"]))
check("  and its wind field, and the card says how far it reaches",
      ([w["kt"] for w in row["track"]["wind"]],
       [d["text"].split(",")[0] for d in st.detail("nhc:al142024") if d["label"] == "Wind field"]),
      ([34, 50, 64], ["Hurricane-force winds out to 30 miles (45 km) from the center"]))
check("  and its surge, with how high in its line in the list",
      (len(row["track"]["surge"]), row["track"]["surge"][1]["name"], row["track"]["surge"][1]["ft"],
       row["summary"].split(". ")[-1]),
      (23, "Anclote River, FL to Englewood, FL", [10, 15], "Storm surge forecast up to 15 ft (4.6 m)."))
check("  and the watches and warnings on the coast, named in its line in the list",
      (len(row["track"]["warn"]), row["summary"].split(". ")[1]),
      (19, "In effect on the coast: Storm Surge Warning, Hurricane Warning, Storm Surge Watch, Hurricane Watch,"
           " Tropical Storm Warning, Tropical Storm Watch"))
check("  and the surge's own warning and watch, in the order the advisory lists them all",
      [f["what"] for f in row["track"]["flood"]], ["Storm Surge Warning", "Storm Surge Watch"])
check("  under 34 KB of the picture", len(json.dumps(row)) < 34000, True)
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
check("a followed storm keeps its track, cone, wind field, surge and warnings through followed.json",
      (len(kept.track["points"]), geo.inside(27.95, -82.46, kept.track["cone"]), kept.figure["kt"],
       [w["nm"] for w in kept.track["wind"]], len(kept.track["surge"]), len(kept.track["warn"]),
       len(kept.track["flood"])), (8, True, 145, [70, 40, 25], 23, 19, 2))

# --- the switch ---
srcs = catalog.build(cfg, Store(), getter=demo.getter, clock=clock)
check("on unless turned off, https, every ten minutes, sharing the Weather Service's chip",
      [(s.name, s.label, s.url, s.interval, s.group) for s in srcs if s.group == "weather" and s.name != "jtwc"],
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
  // This storm's own points: the typhoons' (test_jtwc.py) are on the map too.
  const dots = () => { const t = tracks.get(ev.key); return t ? t.getLayers().filter(l => l instanceof L.Marker).map(l => l.getElement().querySelector("span")) : []; };
  tab("all");
  const g = tracks.get(ev.key);
  const layers = g ? g.getLayers() : [];
  out.drawn = [[...tracks.keys()].filter(k => k === ev.key).length, layers.filter(l => l instanceof L.Polygon).length,
               layers.filter(l => l instanceof L.Polyline && !(l instanceof L.Polygon)).length,
               layers.filter(l => l instanceof L.Marker).length];
  out.letters = dots().map(x => x.textContent + (x.classList.contains("post") ? "*" : "")).join(" ");
  out.colors = dots().map(x => x.className.replace(" post", ""));
  out.line = layers.filter(l => l instanceof L.Polyline && !(l instanceof L.Polygon) && l.options.weight === 2.5)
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
  const pd = layers.filter(l => l.options.sitrepPast === "dot");
  const pl = layers.filter(l => l.options.sitrepPast === "line");
  out.past = [pl.length, pd.length, pd.filter(l => l.options.fillOpacity === 0).length, g.getBounds().contains(pd[0].getLatLng())];
  out.pastline = pl.length ? [pl[0].getLatLngs()[0], pl[0].getLatLngs().slice(-1)[0]].map(p => [p.lat, p.lng]) : null;
  out.pastcolors = pd.length ? [pd[0].options.color, pd[pd.length - 1].options.color] : null;
  out.was = pastPopup(ev, ev.track.past[ev.track.past.length - 2]).textContent;
  settings.units = "km";
  out.windkm = windPopup(ev, ev.track.wind[2]).textContent;
  settings.units = was;
  const surge = ev.track.surge;
  const coast = layers.filter(l => l.options.sitrepSurge);
  const bays = layers.filter(l => l instanceof L.Polygon && l.options.fillOpacity === 0.45);
  out.surge = [coast.length, bays.length];
  out.heights = [[1, 3], [2, 4], [4, 7], [6, 10], [10, 15]].map(surgeColor);
  out.palette = [1, 2, 3, 4].map(sevColor);
  out.top = [coast[coast.length - 1].options.color, bays[bays.length - 1].options.color, surgeColor([10, 15])];
  // The coast, looked at close: Clearwater's, Naples's, Merida's, and open water.
  map.setView([27.5, -82.5], 7, { animate: false });
  await nap(600);
  const g2 = tracks.get(ev.key).getLayers();
  const bands = g2.filter(l => l.options.sitrepWarn);
  out.bands = [...new Set(bands.map(l => [l.options.sitrepWarn, l.options.weight, l.options.color].join(" ")))];
  out.order = [...new Set(bands.map(l => l.options.sitrepWarn))];
  out.over = g2.findIndex(l => l.options.sitrepSurge) > g2.findIndex(l => l === bands[bands.length - 1]);
  const at = (lat, lon) => { const h = coastAt(ev, L.latLng(lat, lon)); return [h.warn, h.surge.map(a => a.name + " " + a.ft.join("-"))]; };
  out.clearwater = at(27.97, -82.86);
  out.naples = at(26.1, -81.72);
  out.tampabay = at(27.75, -82.55);
  out.sea = at(27.0, -84.5);
  out.jax = at(30.29, -81.39);
  const land = g2.filter(l => l.options.sitrepFlood);
  out.land = land.map(l => [l.options.sitrepFlood, l.options.color, l.getLatLngs().length]);
  out.under = g2.indexOf(land[land.length - 1]) < g2.indexOf(bands[0]);
  map.setView([21.2, -89.5], 7, { animate: false });
  await nap(600);
  out.merida = at(21.29, -89.66);
  map.setView([27.5, -82.5], 7, { animate: false });
  await nap(600);
  const here = L.latLng(27.97, -82.86);
  out.water = coastPopup(ev, here).innerText.replace(/\\s+/g, " ");
  out.says = coastPopup(ev, here).textContent.includes(SURGE_SAYS);
  settings.units = "km";
  out.waterm = coastPopup(ev, here).textContent;
  settings.units = was;
  coast[coast.length - 1].fire("click", { latlng: here });
  await nap(300);
  out.opened = (document.querySelector(".leaflet-popup-content") || {}).textContent || "";
  map.closePopup();
  tab("all");
  // A forecast point touched: its wind field round it while the popup is open.
  const drawnRadii = () => { const f = []; map.eachLayer(l => { if (l.options && l.options.sitrepRadii) f.push(l); }); return f; };
  const p48 = ev.track.points[3];
  const dot48 = tracks.get(ev.key).getLayers().find(l => l instanceof L.Marker && l.getLatLng().lat === p48.lat);
  out.radii0 = drawnRadii().length;
  dot48.openPopup();
  await nap(400);
  const fr = drawnRadii();
  out.radii = fr.map(l => [l.options.sitrepRadii, l.options.dashArray, l.options.interactive]);
  // 180 nautical miles to the northeast is 3 degrees of latitude; 120 to the southwest, 2.
  const b34 = fr.length ? fr[0].getBounds() : null;
  out.reach = b34 ? [Math.round((b34.getNorth() - p48.lat) * 60), Math.round((p48.lat - b34.getSouth()) * 60)] : null;
  out.radiiSays = (document.querySelector(".leaflet-popup-content") || {}).textContent || "";
  out.lifted = dot48.getPopup().options.offset[1] < -20;
  map.closePopup();
  await nap(300);
  out.radii1 = drawnRadii().length;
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
check("the storm's forecast is drawn: 17 outlines (a cone, three winds, eleven bays, two surge areas), 45 lines (a track,"
      " a past track, 19 warnings, twelve coasts and their edging), eight points", got.get("drawn"), [1, 17, 45, 8])
check("where the storm has been is drawn: one line and a dot each six hours, fifteen for Milton, the three before"
      " it was a depression hollow", (got.get("past") or [])[:3], [1, 15, 3])
check("  the line runs from the oldest position to the storm's own marker",
      got.get("pastline"), [[21.0, -94.6], [21.8, -89.9]])
check("  a dot in the color of the storm's strength then: a low's a depression's, the hurricane's a hurricane's",
      got.get("pastcolors"), [(got.get("sevs") or [0, 0, 0])[0], (got.get("sevs") or [0, 0, 0])[2]])
was = got.get("was") or ""
check("  touched, it says when the center was there, its wind then and what it was, and whose positions they are",
      [x in was for x in ("Milton", "Was here ", "180 mph, category 5 hurricane", "working positions")], [True] * 4)
check("  the detail card's view of the storm is still its forecast: the oldest position is outside it",
      (got.get("past") or [None] * 4)[3], False)
check("the surge is drawn: twelve stretches of coast as thick lines, eleven bays as outlines",
      got.get("surge"), [12, 11])
check("  in NHC's colors by height: to 3 feet blue, over 3 yellow, over 6 orange, over 9 red, over 12 purple",
      got.get("heights"), (got.get("palette") or []) + ["#b44cff"])
check("  the highest water drawn last, on top", len(set(got.get("top") or [1, 2])), 1)
check("the watches and warnings are bands along the coast in NHC's colors, a hurricane's wide, a tropical"
      " storm's narrower",
      got.get("bands"), ["Hurricane Watch 16 #ffaaff", "Hurricane Warning 16 #ff2020",
                         "Tropical Storm Watch 9 #f7e222", "Tropical Storm Warning 9 #5a3cff"])
check("  the wide under the narrow, and the surge over them all", got.get("over"), True)
check("the storm surge watch and warning are the land at risk, shaded in NHC's lilac and magenta, the watch"
      " first, each outline its own and none a hole in another",
      got.get("land"), [["Storm Surge Watch", "#c994c7", 2], ["Storm Surge Warning", "#dd1c77", 4]])
check("  under the bands", got.get("under"), True)
check("a coast touched answers for the spot. Clearwater: a storm surge warning, a hurricane warning, and 10 to"
      " 15 feet",
      got.get("clearwater"), [["Storm Surge Warning", "Hurricane Warning"], ["Anclote River, FL to Englewood, FL 10-15"]])
check("  Naples, under three at once: a storm surge warning, a hurricane watch and a tropical storm warning,"
      " and 4 to 7 feet",
      got.get("naples"), [["Storm Surge Warning", "Hurricane Watch", "Tropical Storm Warning"],
                          ["Bonita Beach, FL to Chokoloskee, FL 4-7"]])
check("  Tampa Bay: the surge warning round it and the bay's own surge",
      got.get("tampabay"), [["Storm Surge Warning"], ["Tampa Bay 10-15"]])
check("  Jacksonville Beach, a little inland of the lines: the storm surge watch",
      (got.get("jax") or [[]])[0][:1], ["Storm Surge Watch"])
check("  Merida's coast, Mexico's: the hurricane warning, and no surge forecast, which is for US coasts",
      got.get("merida"), [["Hurricane Warning"], []])
check("  open water: nothing", got.get("sea"), [[], []])
check("  its popup: the storm, the warning and its meaning, how high, where, and that it is above ground at"
      " high tide",
      (got.get("water", "").startswith("Hurricane Milton"),
       "Hurricane Warning" in got.get("water", "")
       and "Hurricane conditions are expected somewhere in this area." in got.get("water", ""),
       "Storm surge forecast, 10 to 15 ft" in got.get("water", ""),
       "Anclote River, FL to Englewood, FL" in got.get("water", ""), got.get("says")), (True, True, True, True, True))
check("  and the line touched opens it", "Hurricane Warning" in got.get("opened", "")
      and "10 to 15 ft" in got.get("opened", ""), True)
check("  in meters where the display is", "Storm surge forecast, 3.0 to 4.6 m" in (got.get("waterm") or ""), True)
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
check("a forecast point touched has its forecast wind field drawn round it, dashed, the widest first, and not"
      " before", (got.get("radii0"), got.get("radii")), (0, [[34, "4 4", False], [50, "4 4", False], [64, "4 4", False]]))
check("  as far as the advisory's table: in two days 180 nautical miles to the north side, 150 to the south",
      got.get("reach"), [180, 150])
check("  its popup says how far each wind reaches, and what the drawing is",
      ("Winds of 74 mph or more out to 45 miles, 58 mph or more out to 90 miles, 39 mph or more out to 205 miles"
       in got.get("radiiSays", ""), "if the center is there" in got.get("radiiSays", ""), got.get("lifted")),
      (True, True, True))
check("  and it is gone when the popup closes", got.get("radii1"), 0)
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
check("it shares the Weather Service's chip on the bar", got.get("chips"), ["Weather 3"])
check("  which names its feeds, the typhoons' with them", [line.split(":")[0] for line in (got.get("chip") or "").split("\n")],
      ["NWS", "Hurricanes", "Typhoons"])
finish()
