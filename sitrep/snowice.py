"""Snow cover and sea ice for the map, from the US National Ice Center's
daily IMS analysis (Scott, 2026-12-09).

IMS, the Interactive Multisensor Snow and Ice Mapping System, is drawn by
the National Ice Center's analysts once a day for the whole Northern
Hemisphere, from satellites of several kinds and from reports on the
ground, so unlike a satellite's own snow picture it has no holes where
there was cloud. NSIDC keeps it (dataset G02156,
https://nsidc.org/data/g02156) at noaadata.apps.nsidc.org, the 24 km grid
as a gzipped text file of about 28 KB a day, the day's posted at 14:10 UTC.
Each of its 1024 by 1024 cells is open water (1), land without snow (2),
sea or lake ice (3), snow-covered land (4), or outside the hemisphere (0),
on a polar stereographic grid: true at 60 N, 80 W straight down, a sphere
of 6371.2 km, 23,684.997 m a cell (NSIDC's Ims24km.gpd). Worked out here,
a cell's corner falls within 0.16 degrees of where NSIDC's own table of
every cell's latitude and longitude puts it, under a cell.

From it SITREP draws, on the map:
- the snow line: where snow-covered land meets land without snow, over a
  faint white fill of the snow-covered land and the ice (a line alone did not say
  which side the snow was on, and the mountains of the West were a
  scribble of small loops);
- the ice edge: where sea or lake ice meets open water.
The edges are traced along the grid's cells, the steps smoothed (Chaikin,
twice) and thinned to what shows, and patches of fewer than MIN_EDGES
cell edges left to the fill. The fill is a picture in the map's own
projection, Web Mercator, from the equator to 85 degrees north, so it
lies straight on the map.

Asked for only while a display has Snow/ice switched on, as the radar is:
the page asks this unit, and this unit asks NSIDC, at most once an hour,
the year's listing and then the newest day's file if it is not the one
held. The same file goes to everyone and the request names nothing else.
What the map draws is SITREP's drawing, not the Ice Center's product. A
fetch that fails keeps the last day's drawing, with its date, and leaves a
line in the log; the same thing is not asked again for ten minutes. The
day's file is kept in the state folder too, so a unit that starts again
while NSIDC is down still draws it: on 2026-12-11 NSIDC answered HTTP 500
to everything from midday, and each restart of the kiosk that afternoon
left its map with no snow line.
Standard library only.
"""

import gzip
import logging
import math
import re
import struct
import threading
import time
import zlib
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import fetch

log = logging.getLogger("sitrep.snowice")

LISTING = "https://noaadata.apps.nsidc.org/NOAA/G02156/24km/{year}/"
NAME = re.compile(r'href="(ims(\d{4})(\d{3})_00UTC_24km_v[\d.]+\.asc\.gz)"')
FRESH_S = 3600          # the listing is asked again after an hour
RETRY_S = 600           # and after a failure, not before ten minutes

N = 1024
RADIUS = 6371200.0
CELL = 23684.997
LON0 = -80.0
K = RADIUS * (1 + math.sin(math.radians(60)))
WATER, LAND, ICE, SNOW = 1, 2, 3, 4

MIN_EDGES = 8           # a line shorter than this many cell edges (~190 km) is left to the fill
SIMPLIFY = 0.3          # cells: what a line may lose in thinning, about 7 km
FILL_W, FILL_H = 1024, 512      # the fill picture, Web Mercator, 0 to 85.05 N
FILL_NORTH = math.degrees(math.atan(math.sinh(math.pi)))


class Unavailable(Exception):
    """Nothing to show yet: the fetch failed and nothing is held."""


# --- the grid ---

def newest(listing):
    """The newest day's file in a year's listing, (name, "YYYY-MM-DD"), or None."""
    best = None
    for m in NAME.finditer(listing):
        name, year, day = m.group(1), int(m.group(2)), int(m.group(3))
        if best is None or (year, day) > best[0]:
            best = ((year, day), name)
    if best is None:
        return None
    (year, day), name = best
    return name, (datetime(year, 1, 1) + timedelta(days=day - 1)).strftime("%Y-%m-%d")


def parse(body):
    """The grid, from the file as fetched (gzipped or not): N rows of N
    bytes, each 0 to 4, the bottom row - the one nearest 100 E's side of
    the equator - first, as NSIDC's table of the cells has them, and 80 W's
    edge last. The file writes its rows the other way up. Raises ValueError on a file that is
    not one."""
    if body[:2] == b"\x1f\x8b":
        try:
            body = gzip.decompress(body)
        except OSError as e:
            raise ValueError("not a gzip file: %s" % e) from None
    rows = [line.strip() for line in body.split(b"\n")]
    rows = [r for r in rows if len(r) == N and not r.strip(b"01234")]
    if len(rows) != N:
        raise ValueError("%d rows of %d cells, not %d" % (len(rows), N, N))
    table = bytes.maketrans(b"01234", bytes(range(5)))
    return [r.translate(table) for r in reversed(rows)]


def latlon(r, c):
    """Where the grid's point (r, c) is, in its rows and columns counted
    from the bottom left corner: (r, c) whole is the cell's corner."""
    x = (c - 511.5) * CELL
    y = -(r - 511.5) * CELL
    lat = 90.0 - 2.0 * math.degrees(math.atan(math.hypot(x, y) / K))
    lon = LON0 + math.degrees(math.atan2(x, -y))
    return lat, (lon + 180.0) % 360.0 - 180.0


def cell(lat, lon):
    """The cell a place is in, (row, column), or None outside the grid."""
    rho = K * math.tan(math.pi / 4 - math.radians(lat) / 2)
    t = math.radians(lon - LON0)
    r = math.floor(rho * math.cos(t) / CELL + 511.5)
    c = math.floor(rho * math.sin(t) / CELL + 511.5)
    return (r, c) if 0 <= r < N and 0 <= c < N else None


# --- the lines ---

def _edges(grid, a, b):
    """The cell edges between a cell of a and one of b, as pairs of corners."""
    segs = []
    for r in range(N):
        row = grid[r]
        # Most rows hold one of the two or neither: skip them whole.
        if a in row and b in row:
            for c in range(N - 1):
                x, y = row[c], row[c + 1]
                if (x == a and y == b) or (x == b and y == a):
                    segs.append(((r, c + 1), (r + 1, c + 1)))
        if r + 1 < N:
            up = grid[r + 1]
            if (a in row and b in up) or (b in row and a in up):
                for c in range(N):
                    x, y = row[c], up[c]
                    if (x == a and y == b) or (x == b and y == a):
                        segs.append(((r + 1, c), (r + 1, c + 1)))
    return segs


def _chain(segs):
    """Edges joined end to end into lines of corners."""
    at = defaultdict(list)
    for i, (p, q) in enumerate(segs):
        at[p].append(i)
        at[q].append(i)
    used = [False] * len(segs)
    out = []
    for i in range(len(segs)):
        if used[i]:
            continue
        used[i] = True
        line = [segs[i][0], segs[i][1]]
        for forward in (True, False):
            while True:
                tip = line[-1] if forward else line[0]
                j = next((j for j in at[tip] if not used[j]), None)
                if j is None:
                    break
                used[j] = True
                p, q = segs[j]
                other = q if p == tip else p
                if forward:
                    line.append(other)
                else:
                    line.insert(0, other)
        out.append(line)
    return out


def _smooth(pts, times=2):
    """Chaikin's corner cutting: the grid's steps rounded off."""
    for _ in range(times):
        if len(pts) < 3:
            break
        out = [pts[0]]
        for (r0, c0), (r1, c1) in zip(pts, pts[1:]):
            out.append((0.75 * r0 + 0.25 * r1, 0.75 * c0 + 0.25 * c1))
            out.append((0.25 * r0 + 0.75 * r1, 0.25 * c0 + 0.75 * c1))
        out.append(pts[-1])
        pts = out
    return pts


def _thin(pts, tol=SIMPLIFY):
    """Douglas-Peucker: the points that make the shape, to within tol."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (r0, c0), (r1, c1) = pts[i], pts[j]
        dr, dc = r1 - r0, c1 - c0
        norm = math.hypot(dr, dc) or 1.0
        far, at = 0.0, None
        for k in range(i + 1, j):
            d = abs(dr * (pts[k][1] - c0) - dc * (pts[k][0] - r0)) / norm
            if d > far:
                far, at = d, k
        if at is not None and far > tol:
            keep[at] = True
            stack += [(i, at), (at, j)]
    return [p for p, k in zip(pts, keep) if k]


def lines(grid, a, b, min_edges=MIN_EDGES):
    """The borders between cells of a and cells of b, as lines of [lat, lon],
    broken where one would cross the 180th meridian."""
    out = []
    for line in _chain(_edges(grid, a, b)):
        if len(line) - 1 < min_edges:
            continue
        part = []
        for r, c in _thin(_smooth(line)):
            lat, lon = latlon(r, c)
            if part and abs(lon - part[-1][1]) > 180:
                if len(part) > 1:
                    out.append(part)
                part = []
            part.append([round(lat, 3), round(lon, 3)])
        if len(part) > 1:
            out.append(part)
    return out


# --- the fill ---

def fill_png(grid, values=(SNOW, ICE)):
    """The cells of `values` as a picture in Web Mercator, FILL_W by FILL_H,
    from 180 W to 180 E and the equator to FILL_NORTH: white where they
    are, clear elsewhere, a PNG of two colors. The map sets how faint."""
    rowbytes = (FILL_W + 7) // 8
    sins, coss = [], []
    for i in range(FILL_W):
        t = math.radians(-180.0 + (i + 0.5) * 360.0 / FILL_W - LON0)
        sins.append(math.sin(t) / CELL)
        coss.append(math.cos(t) / CELL)
    raw = bytearray()
    for j in range(FILL_H):
        lat = math.atan(math.sinh(math.pi * (1 - (j + 0.5) / FILL_H)))
        rho = K * math.tan(math.pi / 4 - lat / 2)
        bits = bytearray(rowbytes)
        for i in range(FILL_W):
            r = int(rho * coss[i] + 511.5)
            c = int(rho * sins[i] + 511.5)
            if 0 <= r < N and 0 <= c < N and grid[r][c] in values:
                bits[i >> 3] |= 0x80 >> (i & 7)
        raw += b"\x00" + bits
    return _png(FILL_W, FILL_H, bytes(raw))


def _png(w, h, raw):
    """A 1-bit PNG: color 0 clear, color 1 white."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 1, 3, 0, 0, 0))
            + chunk(b"PLTE", b"\x00\x00\x00\xff\xff\xff") + chunk(b"tRNS", b"\x00\xff")
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def draw(grid):
    """Everything the map draws from a day's grid: the lines, and the fill."""
    return {"snow": lines(grid, SNOW, LAND), "ice": lines(grid, ICE, WATER)}, fill_png(grid)


# --- held, and asked for ---

class SnowIce:
    def __init__(self, getter=None, clock=None, keep=None):
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        self.keep = Path(keep) if keep else None    # a folder for the day's file, or None
        self._looked = False
        self._lock = threading.Lock()
        self._held = {"name": None, "date": None, "lines": None, "png": None,
                      "checked": 0.0, "tried": 0.0, "error": None}

    def _kept(self):
        """The day's file kept from before this start, drawn once, at the
        first ask. Called with the lock held."""
        if self._looked or not self.keep:
            return
        self._looked = True
        files = sorted(self.keep.glob("ims*.asc.gz"))
        found = newest('href="%s"' % files[-1].name) if files else None
        if not found:
            return
        try:
            drawn, png = draw(parse(files[-1].read_bytes()))
        except (OSError, ValueError) as e:
            log.warning("snow and ice: cannot use the kept %s (%s); asking NSIDC", files[-1].name, e)
            return
        self._held.update(name=found[0], date=found[1], lines=drawn, png=png)
        log.info("snow and ice: drawing the IMS of %s kept from before this start", found[1])

    def _store(self, name, body):
        """Keep the day's file, and only it."""
        if not self.keep:
            return
        try:
            self.keep.mkdir(parents=True, exist_ok=True)
            tmp = self.keep / (name + ".tmp")
            tmp.write_bytes(body)
            tmp.replace(self.keep / name)
            for old in self.keep.glob("ims*.asc.gz"):
                if old.name != name:
                    old.unlink()
        except OSError as e:
            log.warning("snow and ice: cannot keep %s in %s: %s", name, self.keep, e)

    def _refresh(self):
        """Ask NSIDC for the newest day, if the listing is an hour old and
        nothing failed in the last ten minutes. Called with the lock held."""
        h = self._held
        now = self.clock()
        if now - h["checked"] < FRESH_S or now - h["tried"] < RETRY_S:
            return
        h["tried"] = now
        try:
            year = datetime.fromtimestamp(now, timezone.utc).year
            found = None
            # In the first days of January the newest is last year's.
            for y in (year, year - 1):
                found = newest(self.getter(LISTING.format(year=y)).decode("utf-8", "replace"))
                if found:
                    break
            if not found:
                raise fetch.FetchError("no IMS file in NSIDC's listing for %d or %d" % (year, year - 1))
            name, date = found
            if name != h["name"]:
                t0 = time.monotonic()
                body = self.getter(LISTING.format(year=date[:4]) + name)
                try:
                    grid = parse(body)
                except ValueError as e:
                    raise fetch.FetchError("%s is not an IMS grid: %s" % (name, e)) from None
                drawn, png = draw(grid)
                h.update(name=name, date=date, lines=drawn, png=png)
                self._store(name, body)
                log.info("snow and ice: IMS of %s, %d snow lines and %d ice lines, drawn in %.1f s",
                         date, len(drawn["snow"]), len(drawn["ice"]), time.monotonic() - t0)
            h.update(checked=now, error=None)
        except fetch.FetchError as e:
            h["error"] = str(e)
            log.warning("snow and ice: %s; %s", e, "keeping the IMS of %s" % h["date"]
                        if h["date"] else "nothing to show yet")

    def picture(self):
        """For the page: the day's date and lines, and any error."""
        with self._lock:
            self._kept()
            self._refresh()
            h = self._held
            if h["lines"] is None:
                return {"available": False, "why": h["error"] or "nothing yet"}
            return {"available": True, "date": h["date"], "error": h["error"],
                    "fill": {"south": 0.0, "north": round(FILL_NORTH, 4), "west": -180.0, "east": 180.0},
                    "snow": h["lines"]["snow"], "ice": h["lines"]["ice"]}

    def fill(self):
        """The fill picture of the day held, PNG bytes."""
        with self._lock:
            self._kept()
            if self._held["png"] is None:
                raise Unavailable(self._held["error"] or "nothing yet")
            return self._held["png"]
