#!/usr/bin/env python3
"""Build sitrep/static/maps/county-areas.json, the outline of every US
county, from the Census Bureau's 2024 cartographic boundary file at 1:20m.

Most NWS alerts name the counties they cover and carry no polygon. The
page shades those counties for the alerts round the station, so a
statement for twenty counties shows as the twenty counties and not one
dot. The outlines are the same vintage as counties.csv (the 2024
Gazetteer), so every county an alert is placed by has its shape. It is
built once, here, and shipped: a running unit never fetches it.

    ./tools/build_county_areas.py cb_2024_us_county_20m.zip

The file is public domain. Download it from
https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_20m.zip

The output is {"q": 1000, "counties": {fips: [ring, ...]}}. Each ring is a
flat list of whole numbers: the first point as latitude and longitude
times q, then each later point as its change from the one before. Points
are snapped to a thousandth of a degree (about 100 m, finer than the 1:20m
outlines are drawn to) and a point that repeats the last is dropped. The
rings are drawn with the even-odd rule, so a hole needs no marking.
"""

import io
import json
import struct
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "sitrep" / "static" / "maps" / "county-areas.json"
Q = 1000


def dbf_rows(data):
    """The records of a dBase III table, as dicts of stripped strings."""
    count, header_len, record_len = struct.unpack("<xxxxIHH", data[:12])
    fields = []
    pos = 32
    while data[pos] != 0x0D:
        name = data[pos:pos + 11].split(b"\0", 1)[0].decode("ascii")
        fields.append((name, data[pos + 16]))
        pos += 32
    rows = []
    for n in range(count):
        rec = data[header_len + n * record_len:header_len + (n + 1) * record_len]
        if rec[:1] == b"*":                  # deleted
            rows.append(None)
            continue
        row, at = {}, 1
        for name, width in fields:
            row[name] = rec[at:at + width].decode("utf-8", "replace").strip()
            at += width
        rows.append(row)
    return rows


def shp_rings(data):
    """Each record's rings of (lon, lat), in record order. Polygons only."""
    out = []
    pos = 100
    while pos < len(data):
        _, length = struct.unpack(">II", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length * 2]
        pos += 8 + length * 2
        kind = struct.unpack("<i", body[:4])[0]
        if kind == 0:
            out.append([])
            continue
        if kind != 5:
            raise ValueError("shape type %d is not a polygon" % kind)
        nparts, npoints = struct.unpack("<ii", body[36:44])
        parts = list(struct.unpack("<%di" % nparts, body[44:44 + 4 * nparts])) + [npoints]
        base = 44 + 4 * nparts
        pts = struct.unpack("<%dd" % (2 * npoints), body[base:base + 16 * npoints])
        out.append([[(pts[2 * i], pts[2 * i + 1]) for i in range(parts[k], parts[k + 1])]
                    for k in range(nparts)])
    return out


def encode(ring):
    flat, last = [], None
    for lon, lat in ring:
        p = (round(lat * Q), round(lon * Q))
        if p == last:
            continue
        if last is None:
            flat += [p[0], p[1]]
        else:
            flat += [p[0] - last[0], p[1] - last[1]]
        last = p
    return flat if len(flat) >= 6 else None


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    with zipfile.ZipFile(argv[1]) as z:
        names = z.namelist()
        shp = z.read(next(n for n in names if n.endswith(".shp")))
        dbf = z.read(next(n for n in names if n.endswith(".dbf")))
    rows, shapes = dbf_rows(dbf), shp_rings(shp)
    if len(rows) != len(shapes):
        raise SystemExit("the table has %d rows and the shapes %d" % (len(rows), len(shapes)))
    counties = {}
    for row, rings in zip(rows, shapes):
        if row is None:
            continue
        coded = [r for r in (encode(ring) for ring in rings) if r]
        if coded:
            counties[row["GEOID"]] = coded
    body = json.dumps({"q": Q, "counties": dict(sorted(counties.items()))}, separators=(",", ":"))
    OUT.write_text(body + "\n", encoding="utf-8")
    print("%d counties, %d bytes, written to %s" % (len(counties), len(body), OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
