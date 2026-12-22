#!/usr/bin/env python3
"""Make the lists a followed place is found in by name: towns, ZIP codes, parks.

    python3 tools/gazetteer.py PLACES.zip ZCTA.zip NPS.json PADUS.json

Run by hand, on a desk with the four files already downloaded; a unit
never runs it and fetches none of them. What it writes ships with SITREP
(sitrep/data/towns.csv.gz, zips.csv.gz, parks.csv.gz), so a name typed
into Settings is looked up on the unit and sent nowhere.

The files, all the United States government's and in the public domain:

- PLACES.zip, ZCTA.zip: the Census Bureau's Gazetteer Files, "Places"
  and "ZIP Code Tabulation Areas", national
  (census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html).
  A town is put at its internal point. A ZIP code is put at the middle of
  its tabulation area, the Bureau's own drawing of where a ZIP code's
  addresses are: a post office box ZIP code has none and is not there.
- NPS.json: the National Park Service's units with their middles, from
  its Land Resources Division's boundary service, as ArcGIS JSON
  (outFields UNIT_NAME, STATE; returnCentroid).
- PADUS.json: a list of rows {Unit_Nm, State_Nm, Des_Tp, GIS_Acres,
  c: {x, y}} from the Geological Survey's Protected Areas Database of
  the United States (PAD-US 4.1, doi.org/10.5066/P96WBCHS): the state
  parks and state recreation areas, the national forests and grasslands
  and the national wildlife refuges. A park in several pieces is put at
  the middle of its largest.

City and county parks are left out: there are a hundred thousand, and a
town's name finds the same ground.
"""
import csv
import gzip
import io
import json
import re
import sys
import zipfile
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "sitrep" / "data"
KINDS = {"SP", "SREC", "NF", "NG", "NWR"}
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
             "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR VI GU AS MP".split())


def rows_of(path):
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".txt"))
        text = io.TextIOWrapper(z.open(name), encoding="utf-8-sig")
        for r in csv.DictReader(text, delimiter="|"):
            yield {k.strip(): (v or "").strip() for k, v in r.items()}


def town_name(name):
    """"Abbeville city" is Abbeville; "Indianapolis city (balance)" is
    Indianapolis: the Bureau's kind of place, in lower case at the end,
    comes off."""
    name = re.sub(r"\s+CDP$", "", name)
    return re.sub(r"(\s+[a-z()]+)+$", "", name).strip()


def write(name, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    # mtime 0: the same lists make the same bytes.
    with open(DATA / name, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as g:
        g.write(buf.getvalue().encode("utf-8"))
    print("%s: %d rows" % (name, len(rows)))


def main(places, zcta, nps, padus):
    towns = {}
    for r in rows_of(places):
        key = (r["USPS"], town_name(r["NAME"]))
        if key[1] and (key not in towns or float(r["ALAND"]) > towns[key][0]):
            towns[key] = (float(r["ALAND"]), r["INTPTLAT"], r["INTPTLONG"])
    write("towns.csv.gz", ["state", "name", "lat", "lon"],
          [[st, n, "%.4f" % float(la), "%.4f" % float(lo)] for (st, n), (_, la, lo) in sorted(towns.items())])

    write("zips.csv.gz", ["zip", "lat", "lon"],
          sorted([r["GEOID"], "%.4f" % float(r["INTPTLAT"]), "%.4f" % float(r["INTPTLONG"])] for r in rows_of(zcta)))

    parks = {}
    for f in json.loads(Path(nps).read_text(encoding="utf-8"))["features"]:
        a, c = f["attributes"], f.get("centroid")
        name = " ".join((a.get("UNIT_NAME") or "").split())
        if name and c:
            for st in re.findall(r"[A-Z]{2}", a.get("STATE") or ""):
                if st in STATES:
                    parks[(st, name)] = (float("inf"), c["y"], c["x"])
    for r in json.loads(Path(padus).read_text(encoding="utf-8")):
        name, st, c = " ".join((r.get("Unit_Nm") or "").split()), r.get("State_Nm"), r.get("c")
        if r.get("Des_Tp") not in KINDS or not name or st not in STATES or not c:
            continue
        acres = float(r.get("GIS_Acres") or 0)
        if (st, name) not in parks or acres > parks[(st, name)][0]:
            parks[(st, name)] = (acres, c["y"], c["x"])
    write("parks.csv.gz", ["state", "name", "lat", "lon"],
          [[st, n, "%.4f" % la, "%.4f" % lo] for (st, n), (_, la, lo) in sorted(parks.items())])


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
