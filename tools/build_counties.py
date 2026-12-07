#!/usr/bin/env python3
"""Build sitrep/data/counties.csv from the Census Bureau's county Gazetteer.

Most NWS alerts carry no polygon, only the counties they cover, as SAME
codes. This table puts each county at its internal point so those alerts
land on the map and can be ranked Local, Regional or Global. It is built
once, here, and shipped: a running unit never fetches it.

    ./tools/build_counties.py 2024_Gaz_counties_national.txt

The Gazetteer is public domain. Download it from
https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip
"""

import csv
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "sitrep" / "data" / "counties.csv"


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    rows = []
    with open(argv[1], encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for r in reader:
            r = {k.strip(): v.strip() for k, v in r.items()}
            rows.append((r["GEOID"], r["USPS"], r["NAME"],
                         "%.4f" % float(r["INTPTLAT"]), "%.4f" % float(r["INTPTLONG"])))
    rows.sort()
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["fips", "state", "name", "lat", "lon"])
        w.writerows(rows)
    print("%d counties written to %s" % (len(rows), OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
