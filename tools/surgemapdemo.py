#!/usr/bin/env python3
"""Cut the demo's storm surge flooding tiles from NHC's archived map.

    python3 tools/surgemapdemo.py /path/to/MILTON_2024_adv12_e10_ResultMaskRaster.tif

The demo's hurricane is Milton at advisory 12 (sitrep/demo.py). NOAA's
map service draws the potential storm surge flooding map only for a
storm that is out there now, so the demo's tiles are made from the map
NHC archived for that advisory:

    https://www.nhc.noaa.gov/gis/inundation/forecasts/AL1424_12_tidalmask.zip

a 53 MB zip whose GeoTIFF is the coast at 30 m a cell, each cell a
class: 1 the intertidal zone and estuarine wetlands, 2 more than 1 foot
above ground, 3 more than 3, 4 more than 6, 5 more than 9, 7 a leveed
area, 15 nothing. This cuts it into the 256-pixel map tiles of Tampa Bay
to Fort Myers at zooms 8 to 10, and of Tampa Bay at 11, in the colors of
the map service's legend, and writes those that have anything in them to
sitrep/data/demo/surgemap/ as z_x_y.png. A pixel that covers several
cells takes the deepest water among them, so a narrow flooded shore is
not lost at the low zooms.

This is run once, by whoever changes the demo, on a machine with Pillow
and numpy and 3 GB of memory to spare. A unit needs neither: it serves
the tiles as files.
"""

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "sitrep" / "data" / "demo" / "surgemap"
R = 6378137.0
# Zooms, and the box of each: west, south, east, north.
WHOLE = (-83.0, 26.3, -81.6, 28.3)
BAY = (-82.95, 27.45, -82.3, 28.1)
ZOOMS = {8: WHOLE, 9: WHOLE, 10: WHOLE, 11: BAY}
COLORS = {1: (156, 156, 156), 2: (0, 112, 255), 3: (255, 255, 0), 4: (255, 170, 0), 5: (255, 0, 0),
          7: (156, 156, 156)}
# Deepest water first, then the gray of the tidal zone and the levees.
RANK = {5: 6, 4: 5, 3: 4, 2: 3, 7: 2, 1: 1}
SUB = 4         # samples a pixel each way


def tile_of(lon, lat, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return int(x), int(y)


def main(path):
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(path)
    sx, sy, _ = im.tag_v2[33550]
    _, _, _, west, north, _ = im.tag_v2[33922]
    grid = np.asarray(im)
    rank = np.zeros(256, dtype=np.uint8)
    back = np.zeros(8, dtype=np.uint8)
    for value, r in RANK.items():
        rank[value] = r
        back[r] = value
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    made = 0
    for z, (w, s, e, n) in sorted(ZOOMS.items()):
        x0, y0 = tile_of(w, n, z)
        x1, y1 = tile_of(e, s, z)
        span = 2 * math.pi * R / 2 ** z
        for tx in range(x0, x1 + 1):
            for ty in range(y0, y1 + 1):
                # The middle of each sample, in Web Mercator, then as a cell of the grid.
                k = (np.arange(256 * SUB) + 0.5) / (256 * SUB)
                mx = -math.pi * R + (tx + k) * span
                my = math.pi * R - (ty + k) * span
                lon = np.degrees(mx / R)
                lat = np.degrees(2 * np.arctan(np.exp(my / R)) - math.pi / 2)
                col = np.floor((lon - west) / sx).astype(np.int64)
                row = np.floor((north - lat) / sy).astype(np.int64)
                ok_c = (col >= 0) & (col < grid.shape[1])
                ok_r = (row >= 0) & (row < grid.shape[0])
                cells = grid[np.clip(row, 0, grid.shape[0] - 1)][:, np.clip(col, 0, grid.shape[1] - 1)]
                ranks = rank[cells]
                ranks[~ok_r, :] = 0
                ranks[:, ~ok_c] = 0
                best = ranks.reshape(256, SUB, 256, SUB).max(axis=(1, 3))
                if not best.any():
                    continue
                value = back[best]
                rgba = np.zeros((256, 256, 4), dtype=np.uint8)
                for v, color in COLORS.items():
                    rgba[value == v] = color + (255,)
                Image.fromarray(rgba, "RGBA").quantize(colors=8, method=Image.Quantize.FASTOCTREE).save(
                    OUT / ("%d_%d_%d.png" % (z, tx, ty)), optimize=True)
                made += 1
    size = sum(f.stat().st_size for f in OUT.glob("*.png"))
    print("%d tiles, %d KB, in %s" % (made, size // 1024, OUT))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
