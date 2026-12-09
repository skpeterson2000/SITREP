"""Check what MRMS's precipitation type colors mean, against airports.

The typed radar (sitrep/radar.py, app.js paintTypes) paints the lower 48
by the NWS's MRMS surface precipitation type, a picture whose colors come
with no key: its legend is blank. This reads them against what airports
say is falling. It takes every current airport report (METAR) in the
lower 48 from aviationweather.gov's cache file, finds the type picture
nearest each one's time, asked for exactly as a unit asks for it, and
counts, for each color, what the airports under it reported and how warm
it was there.

    python3 tools/ptype_check.py              # now
    python3 tools/ptype_check.py --save DIR   # and keep what it read
    python3 tools/ptype_check.py --from DIR   # again, from what was kept
    python3 tools/ptype_check.py --evidence tests/data/ptype_YYYY-MM-DD.json

The evidence file is what tests/test_ptype.py checks the page's color key
(MRMS_TYPE in app.js) against: the airports under a color, or with
something falling, and the color over each.

Run it when the weather is mixed, until each color is settled; DESIGN.md
keeps the results. It asks aviationweather.gov for one file and
opengeo.ncep.noaa.gov for a few pictures, and nothing about anybody.
Standard library only.
"""

import argparse
import csv
import gzip
import io
import json
import math
import struct
import sys
import urllib.request
import zlib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sitrep import radar  # noqa: E402

METARS = "https://aviationweather.gov/data/cache/metars.cache.csv.gz"
AGENT = "SITREP ptype_check (situation display)"
WITHIN_S = 360          # an airport's report this near the picture's time
MOST_PICTURES = 4       # the times with the most reports in them


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read()


# --- the pictures ---

def png_rgba(data):
    """An 8-bit RGB or RGBA PNG as (width, height, rows of RGBA bytes)."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("not a PNG")
    pos, idat, ihdr = 8, [], None
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        pos += 12 + n
    w, h, depth, color, _, _, interlace = ihdr
    if depth != 8 or color not in (2, 6) or interlace:
        raise ValueError("a PNG of a kind this does not read (depth %d, color %d)" % (depth, color))
    bpp = 4 if color == 6 else 3
    raw = zlib.decompress(b"".join(idat))
    stride = w * bpp
    rows, prev = [], bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        if bpp == 3:
            line = bytearray(b for k in range(w) for b in (*line[k * 3:k * 3 + 3], 255))
        rows.append(bytes(line))
    return w, h, rows


def pixel_of(lat, lon, size):
    """Where a place is in the lower 48's picture, (x, y), or None."""
    w, e, s, n = radar.BY_KEY["conus"]["box"]
    x0, y0 = radar.mercator(w, s)
    x1, y1 = radar.mercator(e, n)
    x, y = radar.mercator(lon, lat)
    px = int((x - x0) / (x1 - x0) * size[0])
    py = int((y1 - y) / (y1 - y0) * size[1])
    return (px, py) if 0 <= px < size[0] and 0 <= py < size[1] else None


def color_at(picture, lat, lon):
    """The color most of the 3 by 3 pixels round a place have, as "#rrggbb",
    "clear", or None outside the picture."""
    w, h, rows = picture
    at = pixel_of(lat, lon, (w, h))
    if at is None:
        return None
    seen = Counter()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            x, y = min(w - 1, max(0, at[0] + dx)), min(h - 1, max(0, at[1] + dy))
            p = rows[y][x * 4:x * 4 + 4]
            seen["clear" if p[3] < 128 else "#%02x%02x%02x" % (p[0], p[1], p[2])] += 1
    return seen.most_common(1)[0][0]


# --- the airports ---

def reports(text):
    """The cache file's reports in the lower 48's box: dicts of station,
    lat, lon, time (seconds), wx and temp (C or None)."""
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("raw_text"))
    w, e, s, n = radar.BY_KEY["conus"]["box"]
    out = []
    for r in csv.DictReader(lines[start:]):
        try:
            lat, lon = float(r["latitude"]), float(r["longitude"])
            when = datetime.fromisoformat(r["observation_time"].replace("Z", "+00:00")).timestamp()
        except (ValueError, KeyError):
            continue
        if not (s <= lat <= n and w <= lon <= e):
            continue
        try:
            temp = float(r["temp_c"])
        except (ValueError, KeyError):
            temp = None
        out.append({"station": r["station_id"], "lat": lat, "lon": lon, "time": when,
                    "wx": r.get("wx_string") or "", "temp": temp})
    return out


def falling(wx):
    """What a METAR's present weather says is falling, in a word."""
    toks = [t.lstrip("+-").replace("VC", "") for t in wx.split()]
    has = lambda *codes: any(c in t for t in toks for c in codes)  # noqa: E731
    if has("FZRA", "FZDZ"):
        return "freezing rain"
    if has("PL"):
        return "sleet"
    if has("GR", "GS"):
        return "hail"
    if has("UP"):
        return "unknown"
    snow = any(t.replace("SH", "").replace("TS", "").startswith(("SN", "SG"))
               or "RASN" in t or "SNRA" in t for t in toks)
    rain = any(t.replace("SH", "").replace("TS", "").startswith(("RA", "DZ"))
               or "RASN" in t or "SNRA" in t for t in toks)
    if snow and rain:
        return "rain and snow"
    return "snow" if snow else "rain" if rain else "nothing"


def sample(rows, pictures):
    """Each report near a picture's time, with the color over its airport
    and what it said was falling. pictures maps a time (seconds) to a
    decoded picture."""
    out = []
    for r in rows:
        t = min(pictures, key=lambda t: abs(t - r["time"]))
        if abs(t - r["time"]) > WITHIN_S:
            continue
        c = color_at(pictures[t], r["lat"], r["lon"])
        if c is not None:
            out.append(dict(r, color=c, falling=falling(r["wx"])))
    return out


def tally(samples):
    """For each color, what the airports under it said and how warm it
    was where something fell: {color: {"said": Counter, "temps": [..]}}."""
    table = defaultdict(lambda: {"said": Counter(), "temps": []})
    for r in samples:
        table[r["color"]]["said"][r["falling"]] += 1
        if r["falling"] != "nothing" and r["temp"] is not None:
            table[r["color"]]["temps"].append(r["temp"])
    return table


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--save", help="keep the reports and pictures read, in this directory")
    ap.add_argument("--from", dest="source", help="read them from a directory --save wrote")
    ap.add_argument("--evidence", help="write the airports under a color or with something"
                                       " falling, with their colors, to this JSON file")
    a = ap.parse_args()
    conus = radar.BY_KEY["conus"]
    pictures = {}
    if a.source:
        src = Path(a.source)
        rows = json.loads((src / "reports.json").read_text())
        for f in sorted(src.glob("type-*.png")):
            pictures[float(f.stem.split("-", 1)[1])] = png_rgba(f.read_bytes())
    else:
        rows = reports(gzip.decompress(get(METARS)).decode("utf-8", "replace"))
        caps = get(radar.TYPE_CAPS.format(layer=conus["types"])).decode("utf-8", "replace")
        times = {}
        for r in rows:
            if falling(r["wx"]) == "nothing":
                continue
            t = radar.nearest_time(caps, datetime.fromtimestamp(r["time"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                   within=WITHIN_S)
            if t:
                times[t] = times.get(t, 0) + 1
        chosen = sorted(times, key=times.get, reverse=True)[:MOST_PICTURES]
        save = Path(a.save) if a.save else None
        if save:
            save.mkdir(parents=True, exist_ok=True)
            (save / "reports.json").write_text(json.dumps(rows))
        for t in chosen:
            body = get(radar.region_request(conus, t, types=True)[0])
            when = radar._when(t)
            pictures[when] = png_rgba(body)
            if save:
                (save / ("type-%d.png" % when)).write_bytes(body)
            print("picture of %s: %d reports of something falling near it" % (t, times[t]))
    if not pictures:
        print("nothing falling at any airport near a picture: try again when it is")
        return
    samples = sample(rows, pictures)
    if a.evidence:
        kept = [{k: r[k] for k in ("station", "time", "wx", "temp", "color", "falling")}
                for r in samples if r["color"] != "clear" or r["falling"] != "nothing"]
        Path(a.evidence).write_text(json.dumps(kept, indent=0) + "\n")
        print("%d reports kept in %s" % (len(kept), a.evidence))
    table = tally(samples)
    print("\n%-9s %5s  what the airports under it said; temperature where something fell" % ("color", "n"))
    for color, row in sorted(table.items(), key=lambda kv: -sum(kv[1]["said"].values())):
        temps = sorted(row["temps"])
        span = ("%.0f to %.0f C, middle %.0f" % (temps[0], temps[-1], temps[len(temps) // 2])) if temps else ""
        said = ", ".join("%s %d" % kv for kv in row["said"].most_common())
        print("%-9s %5d  %s%s" % (color, sum(row["said"].values()), said, ("; " + span) if span else ""))


if __name__ == "__main__":
    main()
