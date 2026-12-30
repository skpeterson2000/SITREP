"""Distance and bearing on the earth, Maidenhead grid squares, and the
county table that places alerts by their SAME codes (NWS, SongBird) and
talkgroups by county."""

import csv
import math
from pathlib import Path

EARTH_RADIUS_KM = 6371.0088
KM_PER_MI = 1.609344
COUNTIES = Path(__file__).resolve().parent / "data" / "counties.csv"


def distance_km(lat1, lon1, lat2, lon2):
    """Great-circle distance between two points, in kilometers."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1, lon1, lat2, lon2):
    """Initial bearing from the first point to the second, 0-360 degrees true."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
           "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def compass(bearing):
    return COMPASS[int((bearing + 11.25) // 22.5) % 16]


def valid_position(lat, lon):
    """True for a usable latitude and longitude. 0,0 is what a feed sends
    when it has no position, so it is refused."""
    if lat is None or lon is None:
        return False
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    if math.isnan(lat) or math.isnan(lon):
        return False
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return False
    return not (lat == 0.0 and lon == 0.0)


def inside(lat, lon, rings):
    """Whether a position is inside any of rings, each a closed outline of
    (lat, lon). A ring may run past 180 degrees (a hurricane's cone across
    the date line, sources/nhc.py), so the position is tried a turn of the
    world to each side too."""
    for ring in rings or []:
        if len(ring) < 3:
            continue
        for x in (lon, lon - 360.0, lon + 360.0):
            hit = False
            j = len(ring) - 1
            for i in range(len(ring)):
                yi, xi = ring[i][0], ring[i][1]
                yj, xj = ring[j][0], ring[j][1]
                if (yi > lat) != (yj > lat) and x < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                    hit = not hit
                j = i
            if hit:
                return True
    return False


def ring_centroid(ring):
    """The mean of a polygon ring's vertices, as (lat, lon). Good enough to
    put a marker inside a warning box; not a true area centroid."""
    pts = [p for p in ring if len(p) >= 2]
    if pts and pts[0] == pts[-1] and len(pts) > 1:
        pts = pts[:-1]
    if not pts:
        return None
    lon = sum(p[0] for p in pts) / len(pts)
    lat = sum(p[1] for p in pts) / len(pts)
    return (lat, lon)


def geometry_points(geom):
    """The points a GeoJSON geometry gives SITREP: a Point as itself, a
    Polygon or MultiPolygon as the centroid of each outer ring."""
    if not geom:
        return []
    kind = geom.get("type")
    coords = geom.get("coordinates")
    try:
        if kind == "Point":
            return [(float(coords[1]), float(coords[0]))]
        if kind == "Polygon":
            c = ring_centroid(coords[0])
            return [c] if c else []
        if kind == "MultiPolygon":
            return [c for c in (ring_centroid(p[0]) for p in coords) if c]
        if kind == "GeometryCollection":
            out = []
            for g in geom.get("geometries") or []:
                out.extend(geometry_points(g))
            return out
    except (TypeError, IndexError, ValueError):
        return []
    return []


def geometry_rings(geom):
    """A GeoJSON Polygon or MultiPolygon's rings as lists of (lat, lon),
    rounded to about 10 m, each ring with three corners or more and every
    corner a usable position: the outline the page draws for an alert
    that comes with its own polygon, a storm-based warning's box. Holes
    are rings too; the page fills them even-odd."""
    if not geom:
        return []
    kind = geom.get("type")
    coords = geom.get("coordinates")
    try:
        if kind == "Polygon":
            polys = [coords]
        elif kind == "MultiPolygon":
            polys = coords
        elif kind == "GeometryCollection":
            return [r for g in geom.get("geometries") or [] for r in geometry_rings(g)]
        else:
            return []
        out = []
        for poly in polys:
            for ring in poly:
                pts = [(round(float(p[1]), 4), round(float(p[0]), 4)) for p in ring if len(p) >= 2]
                if len(pts) >= 3 and all(valid_position(*p) for p in pts):
                    out.append(pts)
        return out
    except (TypeError, IndexError, ValueError):
        return []


_counties = None


def counties():
    """County internal points keyed by five-digit FIPS code, loaded once."""
    global _counties
    if _counties is None:
        table = {}
        with COUNTIES.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                table[r["fips"]] = (float(r["lat"]), float(r["lon"]), r["name"], r["state"])
        _counties = table
    return _counties


def same_points(same_codes):
    """Points for a list of SAME codes (six digits: a subdivision digit,
    then the county's FIPS). Codes the table does not hold, such as marine
    zones, are skipped."""
    table = counties()
    out = []
    for code in same_codes or []:
        code = str(code)
        if len(code) == 6:
            hit = table.get(code[1:])
            if hit:
                out.append((hit[0], hit[1]))
    return out


def same_fips(same_codes):
    """The counties a list of SAME codes names, as five-digit FIPS codes
    the table holds, each once and in order: the page shades them from
    static/maps/county-areas.json, built from the same Census vintage."""
    table = counties()
    out = []
    for code in same_codes or []:
        code = str(code)
        if len(code) == 6 and code[1:] in table and code[1:] not in out:
            out.append(code[1:])
    return out


_state_of = None
# The places the county table does not hold, by the two digits a SAME code
# gives them: the territories, and the three island nations the Weather
# Service's Guam office also warns for. (Puerto Rico is in the table.)
OUTLYING = {"60": "AS", "64": "FM", "66": "GU", "68": "MH", "69": "MP", "70": "PW", "72": "PR", "78": "VI"}


def same_states(same_codes, zones=None):
    """The states a list of SAME codes is in, as postal abbreviations,
    each once and in the order met: the two digits after a code's first
    are the state's, whether the rest names a county or, as 000, all of
    it. A territory counts as a state here (Guam is GU). A marine zone's
    code is in no state and gives none. The voice says
    them when an alert's own wording does not (sitrep/voice.py).

    zones, the alert's UGC codes, add the states SAME did not give: some
    alerts for land (a Rip Current Statement, a Fire Weather Watch, seen
    2026-12-17) come with zones and no SAME codes at all. A zone or county
    code opens with its state's two letters, "MNZ001", "ARC005"; a marine
    zone's two (PZ, AN, GM, LS and the like) are no state's."""
    global _state_of
    if _state_of is None:
        _state_of = dict(OUTLYING, **{fips[:2]: row[3] for fips, row in counties().items()})
    out = []
    for code in same_codes or []:
        code = str(code)
        st = _state_of.get(code[1:3]) if len(code) == 6 and code.isdigit() else None
        if st and st not in out:
            out.append(st)
    known = set(_state_of.values())
    for code in zones or []:
        code = str(code)
        if len(code) == 6 and code[2] in "CZ" and code[3:].isdigit() and code[:2] in known and code[:2] not in out:
            out.append(code[:2])
    return out


def maidenhead(grid):
    """The center of a Maidenhead locator (2, 4, 6 or 8 characters) as
    (lat, lon), or None when it is not one."""
    g = (grid or "").strip()
    if len(g) not in (2, 4, 6, 8):
        return None
    g = g[:2].upper() + g[2:4] + g[4:6].lower() + g[6:8]
    try:
        if not ("A" <= g[0] <= "R" and "A" <= g[1] <= "R"):
            return None
        lon, lat = (ord(g[0]) - 65) * 20.0 - 180.0, (ord(g[1]) - 65) * 10.0 - 90.0
        w, h = 20.0, 10.0
        if len(g) >= 4:
            if not (g[2].isdigit() and g[3].isdigit()):
                return None
            w, h = 2.0, 1.0
            lon, lat = lon + int(g[2]) * w, lat + int(g[3]) * h
        if len(g) >= 6:
            if not ("a" <= g[4] <= "x" and "a" <= g[5] <= "x"):
                return None
            w, h = w / 24, h / 24
            lon, lat = lon + (ord(g[4]) - 97) * w, lat + (ord(g[5]) - 97) * h
        if len(g) == 8:
            if not (g[6].isdigit() and g[7].isdigit()):
                return None
            w, h = w / 10, h / 10
            lon, lat = lon + int(g[6]) * w, lat + int(g[7]) * h
    except (IndexError, ValueError):
        return None
    return (lat + h / 2, lon + w / 2)
