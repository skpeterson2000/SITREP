"""The typed radar's color key, against airports, with no network.

MRMS's precipitation type picture comes with no legend, so what each of
its colors means was read against what airports reported falling under it
(tools/ptype_check.py, Scott, 2026-12-09). This proves the page's key,
MRMS_TYPE in app.js, agrees with the airports kept in tests/data: under
each color it calls snow, snow was reported, and under each it calls rain,
rain; and that no color the airports saw something fall under is missing
from it. It proves the tool's own parts too: what a METAR says is falling,
the PNG reader on each of PNG's row filters, where a place is in the lower
48's picture, and reading the cache file.
"""

import json
import re
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path

from _check import check, finish

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import ptype_check as p  # noqa: E402

from sitrep import radar  # noqa: E402

# --- what is falling ---

for wx, want in (("-RA", "rain"), ("+TSRA", "rain"), ("-DZ BR", "rain"), ("-SN", "snow"), ("-SHSN", "snow"),
                 ("SG", "snow"), ("-RASN", "rain and snow"), ("-SN -RA", "rain and snow"),
                 ("-FZRA", "freezing rain"), ("-FZDZ", "freezing rain"), ("PL", "sleet"), ("-SNPL", "sleet"),
                 ("GS", "hail"), ("UP", "unknown"), ("BR", "nothing"), ("FZFG", "nothing"),
                 ("BLSN", "nothing"), ("DRSN", "nothing"), ("VCSH", "nothing"), ("", "nothing")):
    check("a METAR's %r is %s" % (wx, want), p.falling(wx), want)

# --- the PNG reader ---


def encode(rows, bpp):
    """A PNG of these rows (bytes), each row with the next of PNG's five
    filters in turn, so the reader meets all of them."""
    w = len(rows[0]) // bpp
    raw, prev = bytearray(), bytearray(len(rows[0]))
    for y, row in enumerate(rows):
        f = y % 5
        out = bytearray()
        for i, x in enumerate(row):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            pa, pb, pc = abs(a + b - c - a), abs(a + b - c - b), abs(a + b - c - c)
            pred = (0, a, b, (a + b) // 2, a if pa <= pb and pa <= pc else b if pb <= pc else c)[f]
            out.append((x - pred) & 255)
        raw += bytes([f]) + out
        prev = bytearray(row)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    color = 6 if bpp == 4 else 2
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, len(rows), 8, color, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


rgba = [bytes((x * 37 + y * 11) & 255 for x in range(4 * 6)) for y in range(10)]
check("RGBA rows read back through every filter", p.png_rgba(encode(rgba, 4)), (6, 10, rgba))
rgb = [bytes((x * 13 + y * 29) & 255 for x in range(3 * 5)) for y in range(5)]
want = [bytes(b for k in range(5) for b in (*row[k * 3:k * 3 + 3], 255)) for row in rgb]
check("RGB rows read back as opaque RGBA", p.png_rgba(encode(rgb, 3)), (5, 5, want))
try:
    p.png_rgba(b"GIF89a")
    got = "read"
except ValueError:
    got = "refused"
check("something other than a PNG is refused", got, "refused")

# --- where a place is ---

size = radar.region_request(radar.BY_KEY["conus"], "t")[1]
check("the box's northwest corner is the picture's top left", p.pixel_of(54.9999, -129.9999, size), (0, 0))
check("its southeast corner the bottom right", p.pixel_of(20.0001, -60.0001, size), (size[0] - 1, size[1] - 1))
check("a place outside the box is not in it", p.pixel_of(61.2, -149.9, size), None)
pic = (3, 3, [bytes([10, 20, 30, 255] * 3)] * 3)
check("the color over a place", p.color_at(pic, 54.9999, -129.9999), "#0a141e")

# --- the cache file ---

CACHE = """No errors
No warnings
5 ms
data source=metars
3 results
raw_text,station_id,observation_time,latitude,longitude,temp_c,dewpoint_c,wx_string
KBRD 091253Z ...,KBRD,2026-12-09T12:53:00Z,46.4,-94.13,-3.0,-5.0,-SN
PANC 091253Z ...,PANC,2026-12-09T12:53:00Z,61.17,-150.03,-10.0,-12.0,
KXXX 091253Z ...,KXXX,2026-12-09T12:53:00Z,,,,,
"""
got = p.reports(CACHE)
check("the lower 48's reports read, and only them", [(r["station"], r["wx"], r["temp"]) for r in got],
      [("KBRD", "-SN", -3.0)])

# --- the key, against the airports ---

evidence = json.loads((ROOT / "tests" / "data" / "ptype_2026-12-09.json").read_text())
src = (ROOT / "sitrep" / "static" / "app.js").read_text()
body = re.search(r"const MRMS_TYPE = \[(.*?)\];", src, re.S).group(1)
key = {"#%06x" % int(c, 16): kind for c, kind in re.findall(r'\[0x([0-9A-Fa-f]{6}), "(\w+)"\]', body)}
check("the page's key has snow and rain", sorted(set(key.values())), ["rain", "snow"])
under = {}
for r in evidence:
    if r["falling"] != "nothing" and r["color"] != "clear":
        under.setdefault(r["color"], Counter())[r["falling"]] += 1
for color, kind in sorted(key.items()):
    said = under.get(color, Counter())
    if not said:
        print("     (%s, %s in the key: no airport reported anything under it that day)" % (color, kind))
        continue
    check("under %s, %s in the key, the airports said %s" % (color, kind, kind), said.most_common(1)[0][0], kind)
check("every color something was reported falling under is in the key", sorted(set(under) - set(key)), [])
check("the evidence is enough to say: rain and snow each seen 4 times or more",
      [sum(c[k] for c in under.values()) >= 4 for k in ("rain", "snow")], [True, True])

finish()
