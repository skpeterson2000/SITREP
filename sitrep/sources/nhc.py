"""Tropical cyclones from the National Hurricane Center: each storm's
advisory, its forecast track, its cone and its wind field.

https://www.nhc.noaa.gov/CurrentStorms.json lists every tropical
depression, tropical storm and hurricane the National Hurricane Center
and the Central Pacific Hurricane Center are writing advisories on, in
the Atlantic and the eastern and central Pacific: where its center is,
its highest sustained wind in knots, its lowest pressure, which way it
moves, and the address of each of its products. The list is short, a
few bytes when the basins are quiet.

Three of those products are drawn, KMZ files (a zipped KML each) at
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
2026-12-20, when this was written.

What the list does not settle is left out: its movementSpeed has no unit
written beside it and the sample's four storms do not agree on one, so
the way a storm moves is given and how fast is not.

The KML is read by its Placemark blocks, not as XML: its descriptions
are HTML, not all of it well formed.
"""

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
PARTS = (("track", "forecastTrack"), ("cone", "trackCone"), ("wind", "initialWindExtent"))
MAX_KML = 4 * 1024 * 1024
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


def reach_text(nm):
    """Nautical miles as NHC writes a wind's reach: "80 miles (130 km)"."""
    return "%d miles (%d km)" % (mph(nm), kmh(nm))


def kml_of(body):
    """The KML inside a KMZ, as text. Raises ValueError for anything else."""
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


def graphic(storm, field):
    """(address, which advisory's) of one of a storm's KMZ files, or None
    when the list names none, or one that is not NHC's over https."""
    product = storm.get(field)
    if not isinstance(product, dict):
        return None
    link = str(product.get("kmzFile") or "")
    u = urlsplit(link)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not (host == HOST or host.endswith("." + HOST)):
        if link:
            log.warning("nhc: not fetching %r: not an https address at %s", link[:200], HOST)
        return None
    return link, "%s|%s|%s" % (link, product.get("advNum"), product.get("issuance"))


def with_graphics(getter):
    """A getter that, for each storm in the list, fetches the KMZ of its
    track, of its cone and of its wind field as well, and hands their KML
    to parse inside the list. Each is kept until the list names a newer one, so a file is
    fetched once an advisory and not every ten minutes. One that cannot
    be had leaves the storm with its last, and a line in the log, and is
    asked for again at the next fetch."""
    kept = {}       # storm id -> {part: (which advisory's, its KML)}

    def get(url, headers=None, **kw):
        body = getter(url, headers=headers, **kw)
        try:
            data = json.loads(body)
            storms = [s for s in data.get("activeStorms") or [] if isinstance(s, dict)]
        except (ValueError, AttributeError):
            return body         # parse will say what is wrong with it
        for s in storms:
            have = kept.setdefault(str(s.get("id") or ""), {})
            for part, field in PARTS:
                want = graphic(s, field)
                if want is None:
                    have.pop(part, None)        # NHC forecasts none now
                    continue
                link, which = want
                if have.get(part, ("",))[0] != which:
                    try:
                        have[part] = (which, kml_of(getter(link, headers=headers)))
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
            cone = [[(round(a, 3), round(b, 3)) for a, b in thin(_unwrap(ring, lon))]
                    for ring in parse_cone(s.get("sitrep_cone") or "")]
            wind = wind_field(s.get("sitrep_wind") or "", lat, lon)
            track = {"points": ahead, "cone": cone, "wind": wind} if ahead or cone or wind else None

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
                det.append({"label": "In %d hours" % p["h"],
                            "text": "%s%s" % (_where(p["lat"], ((p["lon"] + 180.0) % 360.0) - 180.0),
                                               ": " + _strength(p["kt"], p["post"]) if p["kt"] is not None else "")})
            if ahead and forecast_adv and forecast_adv.lstrip("0") != number:
                det.append({"label": "Forecast", "text": "from advisory %s" % forecast_adv.lstrip("0")})
            if not ahead and not cone:
                det.append({"label": "Forecast", "text": "No forecast track with this advisory"})
            elif cone:
                det.append({"label": "The cone", "text": CAVEAT})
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
