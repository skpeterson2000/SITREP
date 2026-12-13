"""Draws SITREP's icon: the launcher's, the menu's and the page's own.

A radar scope in the display's colors: the night-blue ground, the rings
round the station (Local, Regional, National), a sweep in the sky blue of
the snow line, the station at the middle, and two arrivals - an amber one
(moderate) and a red-orange one (severe). Drawn once at 1024 px and
scaled down, so the small sizes stay clean, into sitrep/static/icons/:
the PNGs for the Linux menu and the page, and sitrep.ico for Windows
(SITREP.exe, the Start Menu and the desktop shortcut), which holds every
size Explorer asks for, 16 px to 256.

    python3 tools/make_icon.py

Needs Pillow, on the machine that draws it only: SITREP itself serves the
PNGs and never needs Pillow to run.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sitrep" / "static" / "icons"
SIZES = (48, 64, 128, 192, 256, 512)
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
N = 1024

GROUND = (11, 18, 32)           # --bg
RING = (59, 92, 140)
SWEEP = (42, 179, 247)          # the snow line's blue
STATION = (229, 233, 240)       # --fg
MODERATE = (210, 153, 34)       # --warn
SEVERE = (255, 106, 45)


def draw():
    img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    mask = Image.new("L", (N, N), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, N - 1, N - 1], radius=200, fill=255)
    base = Image.new("RGBA", (N, N), GROUND + (255,))
    img.paste(base, (0, 0), mask)

    c = N // 2
    scope = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(scope)
    # The sweep: a wedge fading behind its leading edge.
    lead = -50.0
    for i in range(60):
        a0 = lead - 70 + i * (70 / 60)
        alpha = int(150 * (i / 60) ** 2)
        d.pieslice([c - 400, c - 400, c + 400, c + 400], a0, a0 + 70 / 60 + 0.3, fill=SWEEP + (alpha,))
    # The rings round the station, and the cross.
    for r, w in ((400, 14), (270, 12), (140, 12)):
        d.ellipse([c - r, c - r, c + r, c + r], outline=RING + (255,), width=w)
    d.line([c - 400, c, c + 400, c], fill=RING + (150,), width=6)
    d.line([c, c - 400, c, c + 400], fill=RING + (150,), width=6)
    # The leading edge.
    x = c + 400 * math.cos(math.radians(lead))
    y = c + 400 * math.sin(math.radians(lead))
    d.line([c, c, x, y], fill=SWEEP + (255,), width=16)

    # Arrivals, each with a soft halo.
    halo = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    h = ImageDraw.Draw(halo)
    blips = (((c + 205, c - 120), 46, SEVERE), ((c - 230, c + 175), 38, MODERATE))
    for (bx, by), r, col in blips:
        h.ellipse([bx - r * 2, by - r * 2, bx + r * 2, by + r * 2], fill=col + (110,))
    halo = halo.filter(ImageFilter.GaussianBlur(28))
    scope = Image.alpha_composite(scope, halo)
    d = ImageDraw.Draw(scope)
    for (bx, by), r, col in blips:
        d.ellipse([bx - r, by - r, bx + r, by + r], fill=col + (255,))
    # The station.
    d.ellipse([c - 34, c - 34, c + 34, c + 34], fill=STATION + (255,), outline=GROUND + (255,), width=10)

    clip = Image.new("L", (N, N), 0)
    ImageDraw.Draw(clip).rounded_rectangle([0, 0, N - 1, N - 1], radius=200, fill=255)
    scope.putalpha(Image.composite(scope.getchannel("A"), Image.new("L", (N, N), 0), clip))
    return Image.alpha_composite(img, scope)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    big = draw()
    for size in SIZES:
        big.resize((size, size), Image.LANCZOS).save(OUT / f"sitrep-{size}.png", optimize=True)
    big.resize((256, 256), Image.LANCZOS).save(OUT / "sitrep.ico", sizes=[(s, s) for s in ICO_SIZES])
    print("drew", ", ".join(f"sitrep-{s}.png" for s in SIZES), "and sitrep.ico in", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
