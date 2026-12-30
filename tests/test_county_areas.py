"""The county outlines the page shades an alert's counties with
(sitrep/static/maps/county-areas.json, built by tools/build_county_areas.py
from the Census's 2024 cartographic boundaries at 1:20m).

Proves that every county the NWS and SongBird sources can place an alert by
(sitrep/data/counties.csv, the 2024 Gazetteer) has an outline and none is
extra, so no named county is left unshaded; that the outlines decode to
where the counties are, each county's internal point inside its own
outline but for a few on coasts and islands, where 1:20m smooths the
shore past it; and that the file stays small enough for a Pi to send.
"""

import csv
import json
from pathlib import Path

from _check import check, finish

ROOT = Path(__file__).resolve().parent.parent
AREAS = ROOT / "sitrep" / "static" / "maps" / "county-areas.json"
TABLE = ROOT / "sitrep" / "data" / "counties.csv"

data = json.loads(AREAS.read_text(encoding="utf-8"))
q = data["q"]
shapes = data["counties"]
with TABLE.open(encoding="utf-8", newline="") as f:
    table = {r["fips"]: (float(r["lat"]), float(r["lon"])) for r in csv.DictReader(f)}


def rings(fips):
    """Decoded as the page does: the first point, then each change."""
    for r in shapes[fips]:
        lat = lon = 0
        pts = []
        for i in range(0, len(r), 2):
            lat += r[i]
            lon += r[i + 1]
            pts.append((lat / q, lon / q))
        yield pts


def inside(fips, point):
    """Even-odd, as the page fills them."""
    y, x = point
    n = 0
    for pts in rings(fips):
        for (y1, x1), (y2, x2) in zip(pts, pts[1:] + pts[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                n ^= 1
    return n == 1


check("an outline for every county in the table", sorted(set(table) - set(shapes)), [])
check("and none the table does not hold", sorted(set(shapes) - set(table)), [])
check("every ring has three points or more", all(len(r) >= 6 and len(r) % 2 == 0
                                                 for v in shapes.values() for r in v), True)
outside = sorted(f for f in table if not inside(f, table[f]))
check("each county's internal point inside its outline, but for a few on the shore (%d)" % len(outside),
      len(outside) <= 10, True)
check("Hubbard County, MN, round its own point", inside("27057", table["27057"]), True)
check("and not round Wadena's", inside("27057", table["27159"]), False)
check("Connecticut by planning region, as the 2024 table has it", ("09110" in shapes, "09001" in shapes),
      (True, False))
check("small enough for a Pi to send (%d KB)" % (AREAS.stat().st_size // 1024),
      AREAS.stat().st_size < 600_000, True)

finish()
