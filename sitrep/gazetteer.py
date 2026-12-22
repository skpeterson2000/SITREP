"""Where a town, a ZIP code or a park is, from lists that ship with SITREP.

Scott, 2026-12-21, of the places a unit follows: "we should add more ways
to identify a place of interest. A town or city name would be commonly
used by humans. Perhaps, a city and State, a zip code, or a park name
would be useful additions?" Until then a place was typed as latitude and
longitude, a grid square or a US county.

The lists are the government's own, boiled down by tools/gazetteer.py
(which says where each is from) to a name, a state and a point:

- towns.csv.gz: the Census Bureau's places, cities, towns, villages and
  the settled places it draws that have no government of their own;
- zips.csv.gz: its ZIP Code Tabulation Areas, each at its middle;
- parks.csv.gz: the national parks, monuments and the rest of the Park
  Service's units, the national forests, grasslands and wildlife
  refuges, and the state parks and state recreation areas.

A name is looked up here, on the unit. Nothing typed is sent anywhere,
which is why the lists ship and no service on the network is asked.
Each list is read the first time something is looked up in it, a
fraction of a second on a Pi, and only when somebody adds a place.
"""
import csv
import gzip
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"

STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
    "connecticut": "CT", "delaware": "DE", "district of columbia": "DC", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI",
    "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY", "north carolina": "NC",
    "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
    "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
    "wisconsin": "WI", "wyoming": "WY", "puerto rico": "PR", "virgin islands": "VI", "guam": "GU",
    "american samoa": "AS", "northern mariana islands": "MP",
}
CODES = set(STATES.values())
_lists = {}


def state(text):
    """The two letters of a state given by them or by its name; None."""
    text = " ".join(str(text or "").replace(".", "").split())
    if text.upper() in CODES:
        return text.upper()
    return STATES.get(text.lower())


def plain(name):
    """A name as it is compared: case, periods and apostrophes gone, and
    Saint, Mount and Fort as their short forms, so "Saint Cloud" finds
    St. Cloud and "Mt. Rainier" finds Mount Rainier."""
    s = re.sub(r"[.'’`]", "", str(name or "").lower()).replace("&", " and ")
    s = re.sub(r"[^\w]+", " ", s)
    s = re.sub(r"\bsaint\b", "st", s)
    s = re.sub(r"\bsainte\b", "ste", s)
    s = re.sub(r"\bmount\b", "mt", s)
    s = re.sub(r"\bfort\b", "ft", s)
    return " ".join(s.split())


def _named(which):
    """towns or parks: {plain name: [(state, name, lat, lon)]}."""
    if which not in _lists:
        table = {}
        with gzip.open(DATA / (which + ".csv.gz"), "rt", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                table.setdefault(plain(r["name"]), []).append((r["state"], r["name"], float(r["lat"]), float(r["lon"])))
        _lists[which] = table
    return _lists[which]


def zip_code(text):
    """(lat, lon) of a five-digit ZIP code (the +4 is ignored); None for
    one the Census Bureau draws no area for."""
    m = re.match(r"^(\d{5})(?:-\d{4})?$", str(text or "").strip())
    if not m:
        return None
    if "zips" not in _lists:
        with gzip.open(DATA / "zips.csv.gz", "rt", encoding="utf-8", newline="") as f:
            _lists["zips"] = {r["zip"]: (float(r["lat"]), float(r["lon"])) for r in csv.DictReader(f)}
    return _lists["zips"].get(m.group(1))


def find(which, name, st=None, begins=False):
    """The towns or parks of that name, [(state, name, lat, lon)], in one
    state or in all. With begins, the ones the name begins instead:
    "Itasca" is Itasca State Park, "Nashville" Nashville-Davidson."""
    table, want = _named(which), plain(name)
    if not want:
        return []
    if begins:
        return sorted(h for key, rows in table.items() if key.startswith(want + " ")
                      for h in rows if st is None or h[0] == st)
    return sorted(h for h in table.get(want, []) if st is None or h[0] == st)
