"""The places a unit follows besides its own.

Scott, 2026-12-17: "It would be nice if users could set some individual
places of interest to follow. A lake home or winter retreat - something
like this might actually help those with students abroad, or even just
family afar." SITREP already takes in the whole country's weather alerts
and the world's earthquakes and disasters and sorts them by how far they
are from the station. A followed place is a second point to measure from:
what happens near it is brought forward under its name, however far it is
from the unit.

A place is a name, a position and a reach (`[[places]]` in sitrep.toml).
Like the station's position it is never sent anywhere: the feeds arrive
whole and the measuring is done here.

Two ways an event is near a place:

- By distance. An event with a position (a weather alert's counties, an
  earthquake, a fire) is near when any of its points is within the
  place's reach.
- By a storm's cone or its wind. A tropical cyclone (sources/nhc.py) is
  near a place inside its forecast cone, days before its center is
  within reach, and near one inside its wind field, which reaches
  outside the cone (storm_rings).
- By country and words. The world's weather warnings (sources/wmo.py)
  come with their area in words only, "Rhône", and are put on the map at
  their country's middle, so distance says nothing. A place that names
  its country gets that country's warnings, all of them, or with `areas`
  only those whose area has one of the words. That is the limit that
  keeps the world's warnings to what someone asked to hear of.
"""
import csv
import re
from pathlib import Path

from . import geo

MEMBERS = Path(__file__).parent / "data" / "wmo-members.csv"
REACH_KM = 80.0         # 50 miles, when a place gives none
MAX_PLACES = 12
NAME_OK = re.compile(r"^[^\W_][\w .,'’()&/-]{0,39}$")
_countries = None


class Invalid(ValueError):
    pass


def countries():
    """The weather services' countries, {code: (name, lat, lon)}, by the
    three letters the World Meteorological Organization lists them under."""
    global _countries
    if _countries is None:
        table = {}
        with MEMBERS.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r["code"]:
                    table[r["code"]] = (r["name"], float(r["lat"]), float(r["lon"]))
        _countries = table
    return _countries


def country(text):
    """The code of a country given by its code or its name, in any case;
    "" for none given. Raises Invalid for one not in the list."""
    text = " ".join(str(text or "").split())
    if not text:
        return ""
    table = countries()
    if text.upper() in table:
        return text.upper()
    low = text.lower()
    hits = [c for c, (name, _, _) in table.items() if name.lower() == low]
    hits = hits or [c for c, (name, _, _) in table.items() if name.lower().startswith(low)]
    if len(hits) == 1:
        return hits[0]
    raise Invalid("%r is %s; give its name as the World Meteorological Organization lists it, or its three letters"
                  % (text, "more than one country" if hits else "not a country SITREP has warnings for"))


COUNTY_WORD = r"\s+(county|parish|borough|census area|municipality|municipio)$"


def _county(name, st):
    want = re.sub(COUNTY_WORD, "", name, flags=re.I).lower()
    for lat, lon, cname, state in geo.counties().values():
        if state == st and re.sub(COUNTY_WORD, "", cname, flags=re.I).lower() == want:
            return (lat, lon)
    return None


def _one(hits, typed):
    """The one place a name found, or Invalid naming the choices. A park
    listed under each state it lies in, at one point, is one place."""
    if len({(h[0], h[1]) for h in hits}) == 1 or len({(h[1], h[2], h[3]) for h in hits}) == 1:
        return hits[0][2], hits[0][3]
    states = sorted({h[0] for h in hits})
    if len(states) > 1:
        shown = ", ".join(states[:12]) + (" and %d more" % (len(states) - 12) if len(states) > 12 else "")
        raise Invalid("there is more than one %r, in %s; add the state, as in \"%s, %s\""
                      % (typed, shown, typed, states[0]))
    names = sorted({h[1] for h in hits})
    raise Invalid("%r could be %s; give the whole name" % (typed, "; ".join(names[:8]) + ("; ..." if len(names) > 8 else "")))


def position(text):
    """Where a place is, as somebody would say it (Scott, 2026-12-21: "a
    town or city name would be commonly used by humans"): a town and its
    state, "Austin, MN" or "Austin, Minnesota"; a ZIP code; a park,
    "Itasca State Park"; a US county, "Cass County, MN"; or typed as the
    station's is, a grid square or 'lat, lon'. Looked up in the lists
    SITREP ships (gazetteer.py), never on the network. Raises Invalid.

    With a state, in this order: the county when the word is there, a
    town of that name, a park of that name, the county without the word
    ("Cass, MN", as before the lists), then a town or park the name only
    begins ("Nashville, TN" is Nashville-Davidson). Without a state only
    a park is taken, and only when the country has one of that name."""
    from . import gazetteer, incidents     # here, not above: incidents reads events, which reads this
    text = " ".join(str(text or "").split())
    hit = gazetteer.zip_code(text)
    if hit:
        return (round(hit[0], 4), round(hit[1], 4))
    if re.match(r"^\d{5}(-\d{4})?$", text):
        raise Invalid("no ZIP code %s in the Census Bureau's list (a post office box ZIP code has no area); "
                      "give a town and state" % text[:5])
    m = re.match(r"^(.+?),\s*([A-Za-z][A-Za-z. ]+)$", text)
    st = gazetteer.state(m.group(2)) if m else None
    if st and not re.match(r"^[-+\d. ]+$", m.group(1)):
        name = m.group(1).strip()
        hit = _county(name, st) if re.search(COUNTY_WORD, name, flags=re.I) else None
        if hit is None:
            hits = gazetteer.find("towns", name, st) or gazetteer.find("parks", name, st)
            hit = _one(hits, name) if hits else _county(name, st)
        if hit is None:
            hits = gazetteer.find("towns", name, st, begins=True) + gazetteer.find("parks", name, st, begins=True)
            hit = _one(hits, name) if hits else None
        if hit is None:
            raise Invalid("no town, park or county %r in %s; give latitude, longitude" % (name, st))
        return (round(hit[0], 4), round(hit[1], 4))
    try:
        pos, why = incidents.where(text), ""
    except incidents.Invalid as e:
        pos, why = None, str(e)
    if pos is not None:
        return (round(pos[0], 4), round(pos[1], 4))
    if re.search(r"[A-Za-z]{3}", text) and not re.search(r"\d", text):
        # A park's name is its own. A town's is not: Lyon is in France
        # and in Mississippi, so a town is taken only with its state.
        towns = gazetteer.find("towns", text)
        hits = gazetteer.find("parks", text) or ([] if towns else gazetteer.find("parks", text, begins=True))
        if hits:
            hit = _one(hits, text)
            return (round(hit[0], 4), round(hit[1], 4))
        if towns:
            states = sorted({h[0] for h in towns})
            raise Invalid("a town needs its state: \"%s, %s\"%s" % (
                text, states[0], "" if len(states) == 1 else " (there is one in %s)" % ", ".join(
                    states[:12] + (["and %d more" % (len(states) - 12)] if len(states) > 12 else []))))
        raise Invalid("no park %r in SITREP's lists; give a town and state, a ZIP code, or latitude, longitude" % text)
    raise Invalid(why or "give a town and state, a ZIP code, a park, a county and state, a grid square, or latitude, longitude")


def parse(rows):
    """The [[places]] of sitrep.toml, checked; raises ValueError."""
    out, seen = [], set()
    if not isinstance(rows, list):
        raise ValueError("places must be [[places]] tables")
    if len(rows) > MAX_PLACES:
        raise ValueError("%d places is more than the %d SITREP follows" % (len(rows), MAX_PLACES))
    for i, p in enumerate(rows):
        if not isinstance(p, dict):
            raise ValueError("place %d is not a table" % (i + 1))
        name = " ".join(str(p.get("name") or "").split())
        if not NAME_OK.match(name):
            raise ValueError("place %d needs a name: letters, digits and spaces, 40 at most" % (i + 1))
        if name.lower() in seen:
            raise ValueError("two places are called %r" % name)
        seen.add(name.lower())
        lat, lon = p.get("lat"), p.get("lon")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (lat, lon)) \
                or not geo.valid_position(lat, lon):
            raise ValueError("place %r needs lat and lon, a position on the earth" % name)
        reach = p.get("radius_km", REACH_KM)
        if isinstance(reach, bool) or not isinstance(reach, (int, float)) or not 1 <= reach <= 1000:
            raise ValueError("place %r: radius_km is how far round it to follow, 1 to 1000" % name)
        try:
            code = country(p.get("country"))
        except Invalid as e:
            raise ValueError("place %r: %s" % (name, e)) from None
        areas = p.get("areas", [])
        if not isinstance(areas, list) or not all(isinstance(w, str) and w.strip() for w in areas):
            raise ValueError("place %r: areas must be words, e.g. [\"Rhône\", \"Lyon\"]" % name)
        out.append({"name": name, "lat": float(lat), "lon": float(lon), "radius_km": float(reach),
                    "country": code, "areas": [" ".join(w.split()) for w in areas]})
    return out


def storm_rings(track):
    """The outlines that make a tropical cyclone a place's own
    (Event.track, sources/nhc.py): its cone, and its wind field out to
    tropical-storm force. A typhoon or cyclone (sources/jtwc.py) has no
    cone; its danger swath stands for one."""
    if not track:
        return []
    return (list(track.get("cone") or []) + list(track.get("swath") or [])
            + [w["ring"] for w in track.get("wind") or [] if w.get("ring")])


def near(ev, places):
    """The followed places an event is near, nearest first: [{place,
    distance_km, compass}], the last two None for one found by its country
    and words. compass is where the event lies from the place."""
    out = []
    for p in places:
        if ev.country:
            if p["country"] != ev.country:
                continue
            # A word by itself: "Rhône" is not "Bouches-du-Rhône".
            if p["areas"] and not any(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(w.casefold()),
                                                ev.place.casefold()) for w in p["areas"]):
                continue
            out.append({"place": p["name"], "distance_km": None, "compass": None})
        elif ev.points:
            best = min(ev.points, key=lambda q: geo.distance_km(p["lat"], p["lon"], *q))
            d = geo.distance_km(p["lat"], p["lon"], *best)
            # Or inside a storm's cone (sources/nhc.py): its center may pass
            # over the place, and the distance given is the center's now.
            # Or inside its wind field: the storm is there already.
            if d <= p["radius_km"] or geo.inside(p["lat"], p["lon"], storm_rings(ev.track)):
                out.append({"place": p["name"], "distance_km": round(d, 1),
                            "compass": geo.compass(geo.bearing_deg(p["lat"], p["lon"], *best))})
    out.sort(key=lambda n: (n["distance_km"] is None, n["distance_km"] or 0))
    return out
