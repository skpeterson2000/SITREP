"""USER-GUIDE.md and its figures stay in step.

The guide shows the screen as it is, from pictures that tools/guideshots.py
takes from the demo, so they can be taken again after any change (Scott
asked for a guide with screenshots, 2026-12-12). A guide that names a
picture nobody can take again, or a picture left over from a figure that
was dropped, goes quietly wrong, and so does a link inside the guide to a
heading that was renamed. Proves:

- every picture the guide shows is in docs/guide/, and every picture
  there is shown;
- every picture the guide shows is one guideshots.py takes, and every
  figure guideshots.py takes is shown;
- every link inside the guide (#...) lands on one of its headings, by
  GitHub's rule for a heading's anchor;
- the ReadMe links the guide.

Reads files only: no browser, no network.
"""
import re
import sys
from pathlib import Path

from _check import check, finish

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import guideshots  # noqa: E402

guide = (ROOT / "USER-GUIDE.md").read_text(encoding="utf-8")
shown = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", guide)
names = {Path(s).stem for s in shown}

check("the guide shows pictures", len(shown) > 10, True)
check("each picture is under docs/guide/",
      [s for s in shown if not s.startswith("docs/guide/") or not s.endswith(".png")], [])
check("each picture the guide shows is there",
      [s for s in shown if not (ROOT / s).is_file()], [])
there = {p.stem for p in (ROOT / "docs" / "guide").glob("*.png")}
check("each picture in docs/guide/ is shown", sorted(there - names), [])
check("each picture is shown once", len(shown), len(names))
check("each picture shown is one guideshots.py takes", sorted(names - set(guideshots.FIGURES)), [])
check("each figure guideshots.py takes is shown", sorted(set(guideshots.FIGURES) - names), [])


def anchor(heading):
    """GitHub's anchor for a heading: lower case, punctuation but - and _
    dropped, spaces as -."""
    a = heading.strip().lower()
    a = re.sub(r"[^\w\- ]", "", a)
    return a.replace(" ", "-")


headings = {anchor(h) for h in re.findall(r"^#{1,6} (.+)$", guide, flags=re.M)}
links = re.findall(r"\]\(#([^)]+)\)", guide)
check("the guide links within itself", len(links) > 5, True)
check("each link inside the guide lands on a heading", sorted(set(links) - headings), [])

readme = (ROOT / "ReadMe.md").read_text(encoding="utf-8")
check("the ReadMe links the guide", "USER-GUIDE.md" in readme, True)

finish()
