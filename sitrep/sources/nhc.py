"""Tropical cyclones from the National Hurricane Center: each storm's
advisory, its forecast track, its cone, its wind field, its storm surge,
the watches and warnings on the coasts ahead of it, for wind and for
surge, and where it has been.

https://www.nhc.noaa.gov/CurrentStorms.json lists every tropical
depression, tropical storm and hurricane the National Hurricane Center
and the Central Pacific Hurricane Center are writing advisories on, in
the Atlantic and the eastern and central Pacific: where its center is,
its highest sustained wind in knots, its lowest pressure, which way it
moves, and the address of each of its products. The list is short, a
few bytes when the basins are quiet.

Five of those products are drawn, KMZ files (a zipped KML each) at
www.nhc.noaa.gov/storm_graphics/api/:

- the forecast track: the center's forecast position at 12, 24, 36, 48,
  60, 72, 96 and 120 hours, each with its time and its wind;
- the cone: one outline round the track. NHC draws it so that the
  center stays inside about two times in three. It says where the
  center may go, never how wide the storm is: wind, rain and surge
  reach well outside it, and the page says so;
- the wind field ("initial wind extent"): where the wind is at the
  advisory's hour, as up to three outlines round the center, of 34 knots
  (tropical-storm force), 50, and 64 (hurricane force). Each is the
  farthest that wind reaches in each quarter of the storm, so not every
  place inside has it. A depression has none: NHC sends the file all
  the same, its one outline 361 copies of the center, and that is
  dropped.

- the forecast wind radii: the same three winds at each forecast
  position, an outline each. The outlines carry no hour, only "34",
  "50", "64", but they come in the forecast's order, a set for each
  position, and each set is round its position: the innermost outline
  of a set holds one forecast point and that is whose it is
  (forecast_radii). Each outline is four quarter circles, exactly the
  forecast advisory's table, "34 KT... 70NE 70SE 80SW 90NW", so what
  is kept is those four numbers and the page draws the arcs.
- the coastal watches and warnings ("wind watches/warnings"): a line
  along each stretch of coast under a hurricane warning, a hurricane
  watch, a tropical storm warning or a tropical storm watch, from one
  of NHC's breakpoints to the next. They are any country's coast, not
  only the US's: Milton's had Yucatan's. The file names the kind of
  each line and not the places, which only the advisory's text does. A
  stretch is often under two at once, a hurricane watch and a tropical
  storm warning.

A sixth is at www.nhc.noaa.gov/gis/peakSurge/, a bare KML, and only
while a storm threatens a US coast:

- the peak storm surge forecast: each stretch of coast as a line, "Anclote
  River, FL to Englewood, FL...10-15 ft", and each bay as its outline,
  "Tampa Bay...10-15 ft", the same list the public advisory prints. The
  height is above ground, and NHC's words for it are kept: the water
  could reach it somewhere in the area if the peak surge comes at high
  tide. The file is 2 MB, nearly all of it the bays' shorelines at a
  corner every few meters, and NHC's server does not compress it; it is
  cut to a few KB as soon as it is read (parse_surge), and only that is
  kept.

A seventh is the storm surge watches and warnings, a bare KML too, 70 KB:

- the storm surge watch and warning: the land at risk, not a line along
  it, as outlines on the Weather Service's 2.5 km grid, each named
  "Storm Surge Warning" or "Storm Surge Watch". It is a US product,
  like the surge forecast. The list's field for it has been null in
  every list seen; its shape is from NHC's reference for the file
  (NHC_Tropical_Cyclone_Status_JSON_File_Reference.pdf), which gives
  the address under "kmlFile", and the file read is Milton's from NHC's
  archive (/gis/wsurge/forecasts/).

The eighth is not fetched here at all. The potential storm surge
flooding map is 40 to 55 MB an advisory to download; the list says only
that a storm has one, and under which of NHC's bins ("AT4") NOAA's map
service draws it. That goes with the storm as "floodmap", and the page
asks for the picture of the coast it is looking at (surgemap.py).

A ninth is at www.nhc.noaa.gov/gis/best_track/, a KMZ of 70 to 250 KB:

- the best track: where the storm's center has been, every six hours
  since NHC first followed it, as a disturbance or a low before it had
  a name, each position with its hour, its wind and what the storm was
  then ("TD", "TS", "HU", "EX"...). The rest of the file, the wind's
  reach at each of those hours as outlines, is not read. While a storm
  is active these are NHC's working positions, which it revises after
  the season. The list gives the file no advisory number, so it is
  fetched again when the list says the file was written anew.

They are fetched once for each advisory, not at every poll
(with_graphics), and only from nhc.noaa.gov over https, whatever address
the list names. A storm NHC forecasts no track for (a post-tropical one
on its last advisories) is shown where it is, with none of them.

A storm is one event, at its center, under its ATCF number ("al142024"),
which it keeps from its first advisory to its last, so a storm followed
by hand stays the one event as it strengthens. Severity is by its wind:
a hurricane (64 knots and up) extreme, a tropical storm (34) severe,
anything less moderate.

Read on NHC's own sample of the list and on the files of two archived
advisories (tests/data, tests/test_nhc.py): nothing was active on
2026-12-20, when this was written. The best track read is Gert's of
2023 as NHC keeps it now, the whole of its life, so what the file holds
partway through a storm has not been seen.

What the list does not settle is left out: its movementSpeed has no unit
written beside it and the sample's four storms do not agree on one, so
the way a storm moves is given and how fast is not.

The KML is read by its Placemark blocks, not as XML: its descriptions
are HTML, not all of it well formed.
"""

import calendar
import html
import io
import json
import logging
import re
import zipfile
from datetime import datetime
from urllib.parse import urlsplit

from .. import geo, timeparse
from ..events import Event
from ..fetch import FetchError

log = logging.getLogger("sitrep.sources.nhc")

URL = "https://www.nhc.noaa.gov/CurrentStorms.json"
HOST = "nhc.noaa.gov"
# The list's field for each KMZ, and the key its KML is handed to parse under.
# With the name the product gives its address under, and what is kept of
# the file: its KML whole, or for the surge what parse_surge makes of it.
PARTS = (("track", "forecastTrack", "kmzFile", None), ("cone", "trackCone", "kmzFile", None),
         ("wind", "initialWindExtent", "kmzFile", None), ("warn", "windWatchesWarnings", "kmzFile", None),
         ("radii", "forecastWindRadiiGIS", "kmzFile", lambda kml: wind_sets(kml)),
         ("surge", "peakSurgeKML", "peakSurgeKMLFile", lambda kml: parse_surge(kml)),
         ("flood", "stormSurgeWatchWarningGIS", "kmlFile", lambda kml: parse_surge_warnings(kml)),
         ("past", "bestTrackGIS", "kmzFile", lambda kml: parse_past(kml)))
MAX_KML = 8 * 1024 * 1024
# The list's classification, as NHC's notes on the file give them. PTC is
# post-tropical, and PC the potential one: the sample's PTC is Hilary over
# Idaho, "Post-Tropical Cyclone Hilary" in that hour's advisory.
CLASSES = {
    "TD": "Tropical Depression", "STD": "Subtropical Depression",
    "TS": "Tropical Storm", "STS": "Subtropical Storm",
    "HU": "Hurricane", "TY": "Typhoon",
    "PTC": "Post-Tropical Cyclone", "PC": "Potential Tropical Cyclone",
}
BASINS = {"al": "Atlantic", "ep": "Eastern Pacific", "cp": "Central Pacific"}
CENTERS = {"al": "National Hurricane Center", "ep": "National Hurricane Center",
           "cp": "Central Pacific Hurricane Center"}
COMPASS = ("north", "north-northeast", "northeast", "east-northeast", "east", "east-southeast",
           "southeast", "south-southeast", "south", "south-southwest", "southwest", "west-southwest",
           "west", "west-northwest", "northwest", "north-northwest")
# Shown this long past the last good fetch: an advisory stands six hours,
# so half a day covers a missed fetch or two and no more.
KEEP_S = 12 * 3600
# The cone as sent has a vertex every 3 km, 2,400 of them for a five-day
# forecast. A vertex nearer than this to the last one kept is dropped:
# about 5 km, less than a pixel until the map is zoomed to a county.
CONE_STEP_DEG = 0.05
CONE_MAX = 500
CAVEAT = ("NHC draws the cone so the center stays inside it about two times in three. "
          "It is not the storm's size: wind, rain and surge reach well outside it.")

# The wind field's outlines, by their knots, and the two the advisory's
# own words name. An outline as sent has a vertex each degree round the
# center, 361; one in six is plenty for a shape that smooth.
WIND_FIELDS = (34, 50, 64)
WIND_NAMES = {64: "hurricane-force", 34: "tropical-storm-force"}
WIND_STEP_DEG = 0.02
WIND_MAX = 60
WIND_CAVEAT = ("Each is the farthest that wind reaches in each quarter of the storm at the advisory's hour: "
               "not every place inside has it.")

# The watches and warnings, the strongest first, each with NHC's own
# sentence for it from the public advisory.
WARNINGS = {
    "Hurricane Warning": "Hurricane conditions are expected somewhere within the warning area. A warning is "
                         "typically issued 36 hours before the anticipated first occurrence of "
                         "tropical-storm-force winds.",
    "Hurricane Watch": "Hurricane conditions are possible within the watch area. A watch is typically issued "
                       "48 hours before the anticipated first occurrence of tropical-storm-force winds.",
    "Tropical Storm Warning": "Tropical storm conditions are expected somewhere within the warning area "
                              "within 36 hours.",
    "Tropical Storm Watch": "Tropical storm conditions are possible within the watch area, generally within "
                            "48 hours.",
}
# The surge's own, areas and not lines, with NHC's sentence for each.
SURGE_WARNINGS = {
    "Storm Surge Warning": "There is a danger of life-threatening inundation, from rising water moving inland "
                           "from the coastline, during the next 36 hours.",
    "Storm Surge Watch": "There is a possibility of life-threatening inundation, from rising water moving "
                         "inland from the coastline, during the next 48 hours.",
}
# As the advisory lists what is in effect.
IN_EFFECT = ("Storm Surge Warning", "Hurricane Warning", "Storm Surge Watch", "Hurricane Watch",
             "Tropical Storm Warning", "Tropical Storm Watch")
SURGE_WARNING = re.compile(r"<name>\s*(%s)\s*</name>" % "|".join(SURGE_WARNINGS), re.I)
# The areas are on a 2.5 km grid, a corner each cell along the shore:
# 755 for Florida's west coast. One nearer than this to the last kept is
# dropped, which keeps the strip of coast and loses its stair-steps.
FLOOD_STEP_DEG = 0.04
FLOOD_MAX = 200
FLOOD_RINGS = 40
WARNING = re.compile(r"<name>\s*(%s)\s*</name>" % "|".join(WARNINGS), re.I)
WARN_LINES = 80         # kept of one advisory; Milton's has 19

BIN = re.compile(r"^(AT|EP|CP)[1-5]$")       # NHC's bins, as the map service names its layers

# "Tampa Bay...10-15 ft": the peak surge file's name for each of its
# lines and outlines.
SURGE = re.compile(r"<name>\s*(.*?)\s*\.\.\.\s*(\d+)\s*-\s*(\d+)\s*ft\s*</name>", re.S)
# A bay's shoreline as sent has thousands of corners (the St. Johns
# River, 20,194). One nearer than this to the last kept is dropped, and
# no more than SURGE_MAX kept of any outline: a bay is told from its
# neighbor, and that is all the map needs of it.
SURGE_STEP_DEG = 0.02
SURGE_MAX = 40
SURGE_AREAS = 60        # stretches and bays kept of one forecast; Milton's has 23
SURGE_CAVEAT = ("Above ground. NHC: the water could reach these heights somewhere in the indicated areas "
                "if the peak surge occurs at the time of high tide.")

# The best track's word for what the storm was at each position, as the
# ATCF's best-track files code it. A hurricane's is given by its category.
PAST_KINDS = {"TD": "tropical depression", "TS": "tropical storm", "HU": "hurricane", "TY": "typhoon",
              "ST": "super typhoon", "TC": "tropical cyclone", "SD": "subtropical depression",
              "SS": "subtropical storm", "EX": "extratropical", "PT": "post-tropical", "LO": "low",
              "DB": "disturbance", "WV": "tropical wave", "MD": "monsoon depression", "IN": "inland"}
PAST_TROPICAL = ("TD", "TS", "HU", "TY", "ST", "TC", "SD", "SS")
PAST_MAX = 124          # positions kept, the newest: a month of them, six hours apart
PAST_CAVEAT = "NHC's working best track: its positions and winds are revised after the season."
TAG = re.compile(r"<(atcfdtg|intensity|stormType)>\s*([^<]*?)\s*</\1>")

MONTHS = {m: i + 1 for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}
# Hours from UTC, for the one case the zones matter: a forecast point
# written in another zone than its advisory, across a clock change.
ZONES = {"AST": -4, "EDT": -4, "EST": -5, "CDT": -5, "CST": -6, "MDT": -6, "MST": -7,
         "PDT": -7, "PST": -8, "HST": -10, "CVT": -1, "GMT": 0, "UTC": 0}

PLACEMARK = re.compile(r"<Placemark\b.*?</Placemark>", re.S)
NAME = re.compile(r"<name>\s*(\d+)\s*</name>")
COORDS = re.compile(r"<coordinates>(.*?)</coordinates>", re.S)
OUTER = re.compile(r"<outerBoundaryIs>.*?<coordinates>(.*?)</coordinates>", re.S)
DATA = re.compile(r'<Data name="([^"]+)">\s*<value>(.*?)</value>', re.S)
STYLE = re.compile(r"<styleUrl>\s*#?(\w+)")
HOURS = re.compile(r"(\d+)\s*hr Forecast")
WIND = re.compile(r"Maximum Wind:\s*(\d+)\s*knots")
GUST = re.compile(r"Wind Gusts:\s*(\d+)\s*knots")
# "Valid at:  7:00 AM CDT October 08, 2024"
VALID = re.compile(r"Valid at:\s*(\d{1,2}):(\d{2})\s*([AP]M)\s+(\w+)\s+([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})")
# "1000 PM CDT Mon Oct 07 2024"
ISSUED = re.compile(r"(\d{1,2})(\d{2})\s*([AP]M)\s+(\w+)\s+[A-Za-z]+\s+([A-Za-z]+)\s+(\d{1,2})\s+(\d{4})")


def mph(kt):
    """Knots as NHC writes them in miles an hour: to the nearest five."""
    return int(round(kt * 1.15078 / 5.0)) * 5


def kmh(kt):
    return int(round(kt * 1.852 / 5.0)) * 5


def category(kt):
    """The Saffir-Simpson category of a hurricane's wind; 0 below one."""
    return sum(1 for floor in (64, 83, 96, 113, 137) if kt >= floor)


def _wall(hour, minute, half, month, day, year):
    """A time as its advisory wrote it, on that zone's own clock, with no
    zone: only the difference between two of them is used."""
    mon = MONTHS.get(month[:3].lower())
    if mon is None:
        raise ValueError("no month %r" % month)
    h = int(hour) % 12 + (12 if half == "PM" else 0)
    return datetime(int(year), mon, int(day), h, int(minute))


def _lonlat(text):
    """A KML coordinate list as [(lat, lon), ...]."""
    out = []
    for part in text.split():
        bits = part.split(",")
        if len(bits) >= 2:
            lat, lon = float(bits[1]), float(bits[0])
            if -90.0 <= lat <= 90.0 and -540.0 <= lon <= 540.0:
                out.append((lat, lon))
    return out


def _unwrap(points, start=None):
    """The same points with each longitude within 180 degrees of the one
    before it (the first, of start), so a track across the date line is
    one line and not a stroke round the world."""
    out, last = [], start
    for lat, lon in points:
        if last is not None:
            while lon - last > 180.0:
                lon -= 360.0
            while lon - last < -180.0:
                lon += 360.0
        out.append((lat, lon))
        last = lon
    return out


def parse_track(kml, issued=None):
    """The forecast points of a track's KML, in order: [{"lat", "lon",
    "h": hours ahead, "t": epoch seconds or None, "kt": the wind or None,
    "post": no longer tropical}], and the advisory's number ("" for none).

    A point's time is written on the advisory's own clock ("7:00 AM CDT").
    It is placed by how long after the advisory it is, from issued, the
    advisory's time in UTC from the list, so no zone has to be known."""
    kml = kml.decode("utf-8", "replace") if isinstance(kml, bytes) else kml
    advisory, wrote, zone = "", None, ""
    for block in PLACEMARK.findall(kml):
        data = dict(DATA.findall(block))
        advisory = advisory or data.get("advisoryNum", "").strip()
        m = ISSUED.search(data.get("pubAdvTime", ""))
        if m and wrote is None:
            try:
                wrote, zone = _wall(m[1], m[2], m[3], m[5], m[6], m[7]), m[4]
            except ValueError:
                pass
    out = []
    for block in PLACEMARK.findall(kml):
        if "<Point>" not in block:
            continue
        try:
            c = COORDS.search(block)
            at = _lonlat(c.group(1)) if c else []
            if not at:
                continue
            style = (STYLE.search(block) or [None, ""])[1]
            hours = HOURS.search(block)
            if hours is None and not style.startswith("initial"):
                continue
            wind = WIND.search(block)
            t = None
            v = VALID.search(block)
            if v and wrote is not None and issued is not None:
                ahead = (_wall(v[1], v[2], v[3], v[5], v[6], v[7]) - wrote).total_seconds()
                if v[4] != zone and v[4] in ZONES and zone in ZONES:
                    ahead -= (ZONES[v[4]] - ZONES[zone]) * 3600.0
                t = issued + ahead
            out.append({"lat": at[0][0], "lon": at[0][1], "h": int(hours.group(1)) if hours else 0,
                        "t": t, "kt": int(wind.group(1)) if wind else None,
                        "post": style.startswith(("x", "l"))})
        except (ValueError, OverflowError):
            continue
    out.sort(key=lambda p: p["h"])
    return out, advisory


def thin(ring, step=CONE_STEP_DEG, most=CONE_MAX):
    """A ring with the vertices nearer than step to the last one kept left
    out, and the step doubled until no more than `most` are left."""
    while True:
        out = []
        for p in ring:
            if not out or abs(p[0] - out[-1][0]) >= step or abs(p[1] - out[-1][1]) >= step:
                out.append(p)
        if len(out) <= most or len(out) < 4:
            break
        step *= 2
    if out and out[0] != out[-1]:
        out.append(out[0])
    return out


def parse_cone(kml):
    """The cone's outlines from its KML: rings of (lat, lon), usually one."""
    kml = kml.decode("utf-8", "replace") if isinstance(kml, bytes) else kml
    rings = []
    for block in PLACEMARK.findall(kml):
        for text in OUTER.findall(block):
            try:
                ring = _lonlat(text)
            except ValueError:
                continue
            if len(ring) >= 4:
                rings.append(ring)
    return rings


def parse_wind(kml):
    """The wind field's outlines from its KML: [(knots, ring of (lat,
    lon))], as sent. An outline named for no wind of WIND_FIELDS is left
    out."""
    kml = kml.decode("utf-8", "replace") if isinstance(kml, bytes) else kml
    out = []
    for block in PLACEMARK.findall(kml):
        name = NAME.search(block)
        if name is None or int(name.group(1)) not in WIND_FIELDS:
            continue
        for text in OUTER.findall(block):
            try:
                ring = _lonlat(text)
            except ValueError:
                continue
            if len(ring) >= 4:
                out.append((int(name.group(1)), ring))
    return out


def wind_field(kml, lat, lon):
    """A storm's wind field round its center at (lat, lon), widest first:
    [{"kt", "ring": the outline thinned, "nm": how far from the center it
    reaches, to the five nautical miles NHC gives its radii in}]. One
    outline for each wind; one that encloses nothing, or does not hold
    the center it is said to be round, is not the storm's and is left
    out."""
    out = {}
    for kt, ring in parse_wind(kml):
        ring = [(round(a, 3), round(b, 3)) for a, b in thin(_unwrap(ring, lon), WIND_STEP_DEG, WIND_MAX)]
        if kt in out or len(set(ring)) < 4 or not geo.inside(lat, lon, [ring]):
            continue
        far = max(geo.distance_km(lat, lon, a, ((b + 180.0) % 360.0) - 180.0) for a, b in ring)
        nm = int(round(far / 1.852 / 5.0)) * 5
        if nm > 0:
            out[kt] = {"kt": kt, "ring": ring, "nm": nm}
    return [out[kt] for kt in sorted(out)]


def wind_sets(kml):
    """The forecast wind radii's outlines in the sets they come in, one
    set a forecast position: [[(knots, ring)], ...]. A set runs from its
    weakest wind up, so an outline no stronger than the one before it
    begins the next. Each ring is cut to a corner every nine degrees
    round: enough to measure its four quarters by."""
    sets = []
    for kt, ring in parse_wind(kml):
        if not sets or kt <= sets[-1][-1][0]:
            sets.append([])
        step = max(1, len(ring) // 40)
        sets[-1].append((kt, [[round(a, 4), round(b, 4)] for a, b in ring[::step]]))
    return sets[:40]


def _quarters(ring, lat, lon):
    """How far a wind's outline reaches from (lat, lon) to the northeast,
    southeast, southwest and northwest, in nautical miles to the five:
    the outline is a quarter circle in each, and none where the wind
    does not reach that way."""
    out = []
    for q in range(4):
        far = [geo.distance_km(lat, lon, a, ((b + 180.0) % 360.0) - 180.0) for a, b in ring
               if 10.0 <= (geo.bearing_deg(lat, lon, a, b) % 360.0) - q * 90.0 <= 80.0]
        far = sorted(d for d in far if d > 1.852)
        out.append(int(round(far[len(far) // 2] / 1.852 / 5.0)) * 5 if far else 0)
    return out


def forecast_radii(sets, points):
    """Each forecast point's wind radii from the sets of outlines, which
    carry no hour: a set is the point's whose innermost outline holds
    it, the nearest to that outline's middle if it holds two. Returns
    {hours ahead: [{"kt", "nm": [NE, SE, SW, NW]}]}, the widest first;
    a set that holds no point, or a second for a point, is left out."""
    out = {}
    for group in sets if isinstance(sets, list) else []:
        try:
            rings = [(int(kt), _unwrap([(float(a), float(b)) for a, b in ring], points[0]["lon"] if points else None))
                     for kt, ring in group]
            inner = rings[-1][1]
            mid = (sum(a for a, _ in inner) / len(inner), sum(b for _, b in inner) / len(inner))
            held = [p for p in points if p["h"] not in out and geo.inside(p["lat"], p["lon"], [inner])]
            if not held:
                continue
            p = min(held, key=lambda q: (q["lat"] - mid[0]) ** 2 + (q["lon"] - mid[1]) ** 2)
            radii = [{"kt": kt, "nm": _quarters(ring, p["lat"], p["lon"])} for kt, ring in rings if kt in WIND_FIELDS]
            out[p["h"]] = [r for r in radii if any(r["nm"])]
        except (TypeError, ValueError, IndexError, ZeroDivisionError):
            continue
    return out


def reach_text(nm):
    """Nautical miles as NHC writes a wind's reach: "80 miles (130 km)"."""
    return "%d miles (%d km)" % (mph(nm), kmh(nm))


def parse_warnings(kml):
    """The coastal watches and warnings from their KML, the strongest
    first: [{"what": "Hurricane Warning", "line": its (lat, lon)
    points}]. A line named for anything else is left out."""
    kml = kml.decode("utf-8", "replace") if isinstance(kml, bytes) else kml
    order = {w.lower(): (i, w) for i, w in enumerate(WARNINGS)}
    out = []
    for block in PLACEMARK.findall(kml):
        m = WARNING.search(block)
        c = COORDS.search(block) if m and "<LineString" in block else None
        if c is None:
            continue
        try:
            line = [[round(a, 3), round(b, 3)] for a, b in _lonlat(c.group(1))][:200]
        except ValueError:
            continue
        if len(line) >= 2:
            rank, what = order[" ".join(m.group(1).lower().split())]
            out.append((rank, {"what": what, "line": line}))
    out.sort(key=lambda x: x[0])
    return [w for _, w in out[:WARN_LINES]]


def parse_past(kml):
    """The best track's positions from its KML, the oldest first:
    [[epoch seconds, lat, lon, knots or None, NHC's code for what the
    storm was]], no more than PAST_MAX, the newest. The outlines in the
    file, the wind's reach at each position, are passed over."""
    kml = kml.decode("utf-8", "replace") if isinstance(kml, bytes) else kml
    out = {}
    for block in PLACEMARK.findall(kml):
        if "<Point>" not in block:
            continue
        try:
            tags = dict(TAG.findall(block))
            c = COORDS.search(block)
            at = _lonlat(c.group(1)) if c else []
            m = re.match(r"^(\d{4})(\d\d)(\d\d)(\d\d)$", tags.get("atcfdtg", ""))
            if not at or not m:
                continue
            t = float(calendar.timegm((int(m[1]), int(m[2]), int(m[3]), int(m[4]), 0, 0)))
            if not geo.valid_position(at[0][0], ((at[0][1] + 180.0) % 360.0) - 180.0):
                continue
            kt = int(tags["intensity"]) if tags.get("intensity", "").isdigit() else None
            out[t] = [t, round(at[0][0], 2), round(at[0][1], 2), kt, tags.get("stormType", "").upper()[:4]]
        except (ValueError, OverflowError):
            continue
    return [out[t] for t in sorted(out)][-PAST_MAX:]


def past_track(rows, lat, lon, before, says):
    """A storm's past track for the page from its positions as parse_past
    gives them: [{"lat", "lon", "t", "kt", "says": what it was there,
    "post": not tropical then}], the oldest first, each before the hour
    `before`, and the longitudes running on to the center's at (lat,
    lon) without a jump at the date line. says(kt, code) words a
    position."""
    rows = [r for r in rows if isinstance(r, (list, tuple)) and len(r) >= 5 and r[0] < before]
    back = _unwrap([(float(r[1]), float(r[2])) for r in reversed(rows)], lon)
    out = []
    for r, (plat, plon) in zip(reversed(rows), back):
        kt = int(r[3]) if r[3] is not None else None
        code = str(r[4])
        out.append({"lat": round(plat, 2), "lon": round(plon, 2), "t": float(r[0]), "kt": kt,
                    "says": says(kt, code), "post": code not in PAST_TROPICAL})
    return out[::-1]


def _was(kt, code):
    """What a best-track position's code and wind made the storm."""
    if code in ("HU", "TY") and kt is not None and category(kt):
        return "category %d hurricane" % category(kt)
    return PAST_KINDS.get(code, "")


def parse_surge_warnings(kml):
    """The storm surge watch and warning areas from their KML, the
    warning first: [{"what": "Storm Surge Warning", "rings": its
    outlines of (lat, lon), thinned}], one for each kind."""
    kml = kml.decode("utf-8", "replace") if isinstance(kml, bytes) else kml
    names = {w.lower(): w for w in SURGE_WARNINGS}
    by = {}
    for block in PLACEMARK.findall(kml):
        m = SURGE_WARNING.search(block)
        if m is None:
            continue
        what = names[" ".join(m.group(1).lower().split())]
        for text in OUTER.findall(block):
            try:
                ring = [[round(a, 3), round(b, 3)] for a, b in thin(_lonlat(text), FLOOD_STEP_DEG, FLOOD_MAX)]
            except ValueError:
                continue
            if len({tuple(q) for q in ring}) >= 3 and len(by.get(what, [])) < FLOOD_RINGS:
                by.setdefault(what, []).append(ring)
    return [{"what": w, "rings": by[w]} for w in SURGE_WARNINGS if w in by]


def _flood(v):
    """A storm's surge watches and warnings as with_graphics hands them
    over, or their KML."""
    if isinstance(v, str):
        return parse_surge_warnings(v)
    return [a for a in v if isinstance(a, dict) and a.get("what") in SURGE_WARNINGS
            and a.get("rings")] if isinstance(v, list) else []


def parse_surge(kml):
    """The peak storm surge forecast from its KML, highest first:
    [{"name": the stretch of coast or the bay, "ft": [low, high], and
    "line": its (lat, lon) points, or "rings": a bay's outlines,
    thinned}]. A name sent twice (a bay in two pieces) is one area."""
    kml = kml.decode("utf-8", "replace") if isinstance(kml, bytes) else kml
    out, by = [], {}
    for block in PLACEMARK.findall(kml):
        m = SURGE.search(block)
        if m is None:
            continue
        name, ft = " ".join(html.unescape(m.group(1)).split())[:120], [int(m.group(2)), int(m.group(3))]
        if not name or not 0 < ft[1] <= 60 or ft[0] > ft[1]:
            continue
        try:
            if "<LineString" in block:
                c = COORDS.search(block)
                line = [[round(a, 3), round(b, 3)] for a, b in (_lonlat(c.group(1)) if c else [])]
                if len(line) >= 2:
                    out.append({"name": name, "ft": ft, "line": line[:200]})
                continue
            for text in OUTER.findall(block):
                ring = [[round(a, 3), round(b, 3)] for a, b in thin(_lonlat(text), SURGE_STEP_DEG, SURGE_MAX)]
                if len({tuple(q) for q in ring}) < 3:
                    continue
                area = by.get((name, ft[0], ft[1]))
                if area is None:
                    area = by[(name, ft[0], ft[1])] = {"name": name, "ft": ft, "rings": []}
                    out.append(area)
                area["rings"].append(ring)
        except ValueError:
            continue
    out.sort(key=lambda a: (-a["ft"][1], -a["ft"][0]))      # stable: NHC's order within a height
    return out[:SURGE_AREAS]


def _surge(v):
    """A storm's surge as with_graphics hands it over, or its KML."""
    if isinstance(v, str):
        return parse_surge(v)
    return [a for a in v if isinstance(a, dict) and a.get("name") and a.get("ft")
            and (a.get("line") or a.get("rings"))] if isinstance(v, list) else []


def kml_of(body):
    """The KML a file holds, as text: a KMZ's, or the file itself where
    it is a bare KML. Raises ValueError for anything else."""
    if not body.startswith(b"PK") and b"<kml" in body[:2048]:
        if len(body) > MAX_KML:
            raise ValueError("its KML is %d bytes" % len(body))
        return body.decode("utf-8", "replace")
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            for info in z.infolist():
                if info.filename.lower().endswith(".kml"):
                    if info.file_size > MAX_KML:
                        raise ValueError("its KML is %d bytes" % info.file_size)
                    return z.read(info).decode("utf-8", "replace")
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as e:
        raise ValueError("not a KMZ: %s" % e) from None
    raise ValueError("no KML in it")


def graphic(storm, field, key="kmzFile"):
    """(address, which advisory's) of one of a storm's files, or None
    when the list names none, or one that is not NHC's over https."""
    product = storm.get(field)
    if not isinstance(product, dict):
        return None
    link = str(product.get(key) or product.get("kmzFile") or "")
    # Which one it is: its advisory's, or where the list numbers none
    # (the best track) the hour the file was written.
    number = product.get("advNum") or product.get("fileUpdateTime")
    u = urlsplit(link)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not (host == HOST or host.endswith("." + HOST)):
        if link:
            log.warning("nhc: not fetching %r: not an https address at %s", link[:200], HOST)
        return None
    return link, "%s|%s|%s" % (link, number, product.get("issuance"))


def with_graphics(getter):
    """A getter that, for each storm in the list, fetches the file of its
    track, of its cone, of its wind field now and forecast, of its coastal
    watches and warnings, of its storm surge, of the surge's watches and
    warnings and of its past track as well, and hands what they hold to
    parse inside the list. Each is kept until the list names a newer
    one, so a file is fetched once an advisory and not every ten minutes. One that cannot
    be had leaves the storm with its last, and a line in the log, and is
    asked for again at the next fetch."""
    kept = {}       # storm id -> {part: (which advisory's, its KML or what was made of it)}

    def get(url, headers=None, **kw):
        body = getter(url, headers=headers, **kw)
        try:
            data = json.loads(body)
            storms = [s for s in data.get("activeStorms") or [] if isinstance(s, dict)]
        except (ValueError, AttributeError):
            return body         # parse will say what is wrong with it
        for s in storms:
            have = kept.setdefault(str(s.get("id") or ""), {})
            for part, field, key, digest in PARTS:
                want = graphic(s, field, key)
                if want is None:
                    have.pop(part, None)        # NHC forecasts none now
                    continue
                link, which = want
                if have.get(part, ("",))[0] != which:
                    try:
                        kml = kml_of(getter(link, headers=headers))
                        have[part] = (which, digest(kml) if digest else kml)
                        log.info("nhc: read %s", link)
                    except (FetchError, ValueError) as e:
                        log.warning("nhc: %s's %s could not be read: %s (keeping %s)", s.get("name") or s.get("id"),
                                    part, e, "the last advisory's" if part in have else "none")
                if part in have:
                    s["sitrep_" + part] = have[part][1]
        live = {str(s.get("id") or "") for s in storms}
        for sid in [k for k in kept if k not in live]:
            del kept[sid]
        return json.dumps(data).encode("utf-8")
    return get


def _number(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _position(storm):
    lat, lon = _number(storm.get("latitudeNumeric")), _number(storm.get("longitudeNumeric"))
    if lat is None or lon is None:
        m = re.match(r"^\s*([\d.]+)\s*([NS])\s*$", str(storm.get("latitude") or ""), re.I)
        n = re.match(r"^\s*([\d.]+)\s*([EW])\s*$", str(storm.get("longitude") or ""), re.I)
        if not (m and n):
            raise ValueError("no position")
        lat = float(m[1]) * (-1 if m[2].upper() == "S" else 1)
        lon = float(n[1]) * (-1 if n[2].upper() == "W" else 1)
    if not geo.valid_position(lat, lon):
        raise ValueError("not a position")
    return lat, lon


def _where(lat, lon):
    return "%.1f %s, %.1f %s" % (abs(lat), "N" if lat >= 0 else "S", abs(lon), "W" if lon < 0 else "E")


def _winds(kt):
    return "%d mph (%d km/h, %d knots)" % (mph(kt), kmh(kt), kt)


def _strength(kt, post=False):
    """What a forecast point's wind makes the storm, in NHC's words."""
    if kt is None:
        return ""
    cat = category(kt)
    what = ("a category %d hurricane" % cat if cat else "a tropical storm" if kt >= 34
            else "a tropical depression")
    return "post-tropical, " + _winds(kt) if post else "%s, %s" % (what, _winds(kt))


def _reach(wind):
    """The wind field in the advisory's own words, the strongest first."""
    says = ["%s winds out to %s from the center" % (WIND_NAMES[w["kt"]], reach_text(w["nm"]))
            for w in reversed(wind) if w["kt"] in WIND_NAMES]
    if not says:
        return ""
    text = ", ".join(says)
    return text[0].upper() + text[1:] + ". " + WIND_CAVEAT


def parse(body, now=None):
    data = json.loads(body)
    out = []
    for s in data.get("activeStorms") or []:
        try:
            sid = str(s["id"]).strip().lower()
            lat, lon = _position(s)
            t = timeparse.iso(s.get("lastUpdate"))
            if not sid or t is None:
                continue
            name = " ".join(str(s.get("name") or "").split()) or sid.upper()
            code = str(s.get("classification") or "").strip().upper()
            kt = _number(s.get("intensity"))
            kt = None if kt is None else int(kt)
            mb = _number(s.get("pressure"))
            cat = category(kt) if kt is not None and code in ("HU", "TY") else 0
            title = "%s %s" % (CLASSES.get(code, "Tropical Cyclone"), name)
            if cat:
                title += ", category %d" % cat
            heading = _number(s.get("movementDir"))
            toward = COMPASS[int((heading % 360.0) / 22.5 + 0.5) % 16] if heading is not None else ""

            issued = timeparse.iso((s.get("forecastTrack") or {}).get("issuance")
                                   if isinstance(s.get("forecastTrack"), dict) else None)
            pts, forecast_adv = parse_track(s.get("sitrep_track") or "", issued)
            # The track starts at the advisory's position, drawn on from
            # the storm's own marker; the points ahead are the forecast.
            ahead = [p for p in pts if p["h"] > 0]
            line = _unwrap([(lat, lon)] + [(p["lat"], p["lon"]) for p in ahead])
            for p, (plat, plon) in zip(ahead, line[1:]):
                p["lat"], p["lon"] = round(plat, 3), round(plon, 3)
            # Each point's forecast wind radii, matched to it by where they are.
            sets = s.get("sitrep_radii")
            sets = wind_sets(sets) if isinstance(sets, str) else sets
            mine = forecast_radii(sets, [{"h": 0, "lat": lat, "lon": line[0][1]}] + ahead)
            for p in ahead:
                if mine.get(p["h"]):
                    p["radii"] = mine[p["h"]]
            cone = [[(round(a, 3), round(b, 3)) for a, b in thin(_unwrap(ring, lon))]
                    for ring in parse_cone(s.get("sitrep_cone") or "")]
            wind = wind_field(s.get("sitrep_wind") or "", lat, lon)
            surge = _surge(s.get("sitrep_surge"))
            warn = parse_warnings(s.get("sitrep_warn") or "")
            flood = _flood(s.get("sitrep_flood"))
            past = s.get("sitrep_past")
            past = past_track(parse_past(past) if isinstance(past, str) else past if isinstance(past, list) else [],
                              lat, lon, t, _was)
            track = ({"points": ahead, "cone": cone, "wind": wind, "surge": surge, "warn": warn, "flood": flood,
                      "past": past}
                     if ahead or cone or wind or surge or warn or flood or past else None)
            # The flooding map, where the list says the storm has one:
            # the bin NOAA's map service draws it under, and whose it is.
            pssf = s.get("potentialStormSurgeFloodingGIS")
            bin_ = str(s.get("binNumber") or "").strip().upper()
            if isinstance(pssf, dict) and BIN.match(bin_):
                track = track or {"points": [], "cone": [], "wind": [], "surge": [], "warn": [], "flood": [],
                                  "past": []}
                track["floodmap"] = {"bin": bin_, "adv": re.sub(r"[^0-9A-Za-z]", "", str(pssf.get("advNum") or ""))[:8],
                                     "issued": timeparse.iso(pssf.get("issuance"))}

            adv = s.get("publicAdvisory") if isinstance(s.get("publicAdvisory"), dict) else {}
            number = str(adv.get("advNum") or forecast_adv or "").lstrip("0")
            bits = []
            if kt is not None:
                bits.append("Maximum sustained winds %d mph (%d km/h)" % (mph(kt), kmh(kt)))
            if toward:
                bits.append("moving %s" % toward)
            if mb:
                bits.append("minimum pressure %d mb" % mb)
            summary = ", ".join(bits)
            if summary:
                summary = summary[0].upper() + summary[1:] + "."
            kinds = [w for w in IN_EFFECT if any(x["what"] == w for x in warn + flood)]
            if kinds:
                summary = (summary + " In effect on the coast: %s." % ", ".join(kinds)).strip()
            if surge:
                top = surge[0]["ft"][1]
                summary = (summary + " Storm surge forecast up to %d ft (%.1f m)." % (top, top * 0.3048)).strip()
            center = CENTERS.get(sid[:2], "National Hurricane Center")
            det = [d for d in (
                {"label": "Kind", "text": CLASSES.get(code, "Tropical cyclone")
                 + (", category %d" % cat if cat else "")},
                {"label": "Winds", "text": "Highest sustained, " + _winds(kt)} if kt is not None else None,
                {"label": "Wind field", "text": _reach(wind)} if _reach(wind) else None,
                {"label": "Pressure", "text": "%d mb at the center" % mb} if mb else None,
                {"label": "Moving", "text": "Toward the %s, %d degrees" % (toward, heading % 360)} if toward else None,
                {"label": "Center", "text": _where(lat, lon)},
                {"label": "Basin", "text": BASINS.get(sid[:2], "")} if sid[:2] in BASINS else None,
                {"label": "Advisory", "text": number} if number else None,
                {"label": "Issued", "time": t},
            ) if d]
            for p in ahead:
                far = {r["kt"]: max(r["nm"]) for r in p.get("radii") or []}
                says = ["%s winds out to %s" % (WIND_NAMES[kt], reach_text(far[kt])) for kt in (64, 34) if far.get(kt)]
                det.append({"label": "In %d hours" % p["h"],
                            "text": "%s%s%s" % (_where(p["lat"], ((p["lon"] + 180.0) % 360.0) - 180.0),
                                                 ": " + _strength(p["kt"], p["post"]) if p["kt"] is not None else "",
                                                 "; " + ", ".join(says) if says else "")})
            if ahead and forecast_adv and forecast_adv.lstrip("0") != number:
                det.append({"label": "Forecast", "text": "from advisory %s" % forecast_adv.lstrip("0")})
            if not ahead and not cone:
                det.append({"label": "Forecast", "text": "No forecast track with this advisory"})
            elif cone:
                det.append({"label": "The cone", "text": CAVEAT})
            if track and track.get("floodmap"):
                det.append({"label": "Flooding map", "text": "NHC's potential storm surge flooding map is drawn "
                            "on this coast when the map is zoomed in to it."})
            for w in kinds:
                det.append({"label": w, "text": "In effect where the map shows it. "
                            + (WARNINGS.get(w) or SURGE_WARNINGS[w])})
            # The surge as the advisory lists it, the areas of one height together.
            heights = {}
            for a in surge:
                heights.setdefault(tuple(a["ft"]), []).append(a["name"])
            for ft, names in heights.items():
                det.append({"label": "Surge %d-%d ft" % ft,
                            "text": "%s (%.1f-%.1f m)" % ("; ".join(names), ft[0] * 0.3048, ft[1] * 0.3048)})
            if surge:
                det.append({"label": "Storm surge", "text": SURGE_CAVEAT})
            if past:
                det.append({"label": "Followed since", "time": past[0]["t"]})
                det.append({"label": "Past track", "text": PAST_CAVEAT})
            det.append({"label": "From", "text": center})
            out.append(Event(
                details=det,
                id=sid,
                source="nhc",
                kind="weather",
                title=title,
                time=t,
                severity=2 if kt is None else 4 if kt >= 64 else 3 if kt >= 34 else 2,
                points=[(lat, lon)],
                summary=summary,
                url=str(adv.get("url") or ""),
                figure={"what": "wind", "value": mph(kt), "kt": kt} if kt else None,
                track=track,
                expires=(now or t) + KEEP_S,
            ))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out
