"""The demo stands at a town picked at random at each start.

Scott, 2026-12-12: "I'd like to make a random list of towns to use as
dummy placements." Proves, with no network:

- The towns are Scott's thirteen, each in the US where it should be, and
  a name is found in any case. Des Moines, the saved day's own place, can
  be named but is never picked at random; a town not known is refused,
  with the list.
- sitrep.py --demo stands at one of the towns, and says which as the
  station's name; --demo-town names it. The station in the settings is
  never used by the demo, so no real position is on a demo's screen.
- --demo-town without --demo, or with a town not known, stops with a
  reason, before anything is served.
"""

import json
import random
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import demo

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())

SCOTT = ["Pine City, MN", "Sierra Vista, AZ", "Montezuma, IA", "St. Cloud, MN", "Austin, MN", "Owatonna, MN",
         "Lake Panasoffkee, FL", "Virginia Beach, VA", "Corpus Christi, TX", "Orlando, FL", "North Chicago, IL",
         "Philadelphia, PA", "New York, NY"]
check("the towns are Scott's thirteen", sorted(demo.TOWNS), sorted(SCOTT))
check("  each in the lower 48", all(24 < lat < 50 and -125 < lon < -66 for lat, lon in demo.TOWNS.values()), True)
check("  each at a place of its own", len(set(demo.TOWNS.values())), 13)
check("  in their states: Sierra Vista the farthest west, New York the farthest east",
      (min(demo.TOWNS, key=lambda k: demo.TOWNS[k][1]), max(demo.TOWNS, key=lambda k: demo.TOWNS[k][1])),
      ("Sierra Vista, AZ", "New York, NY"))
check("a name in any case", demo.town("  austin, mn "), ("Austin, MN", demo.TOWNS["Austin, MN"]))
check("Des Moines can be named", demo.town("Des Moines, IA"), ("Des Moines, IA", demo.STATION))
picks = {demo.town(rng=random.Random(seed))[0] for seed in range(400)}
check("at random: every town comes up, and never Des Moines", (picks == set(SCOTT), demo.HOME in picks),
      (True, False))
try:
    demo.town("Gotham, NJ")
    said = ""
except ValueError as e:
    said = str(e)
check("a town not known is refused, with the list", (said.startswith("no demo town 'Gotham, NJ'"), "Austin, MN" in said),
      (True, True))


def serve(*args, toml_text=""):
    port = _browser._free_port()
    toml = TMP / ("t%d.toml" % port)
    toml.write_text(toml_text)
    proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", *args, "--port", str(port),
                             "--config", str(toml)], cwd=str(ROOT), stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:%d/" % port
    try:
        for _ in range(150):
            try:
                s = json.load(urllib.request.urlopen(base + "api/settings", timeout=1))
                ev = json.load(urllib.request.urlopen(base + "api/events", timeout=5))
                return s["station_name"], tuple(ev["station"][k] for k in ("lat", "lon"))
            except OSError:
                time.sleep(0.2)
        return None, None
    finally:
        proc.terminate()
        proc.wait(timeout=20)


# A station that is somebody's: the demo must not stand there.
mine = '[station]\nname = "Home"\nlat = 46.0\nlon = -94.0\n'
name, where = serve("--demo-town", "orlando, fl", toml_text=mine)
check("--demo-town: the demo stands there, named for it, not at the settings' station",
      (name, where), ("Orlando, FL", demo.TOWNS["Orlando, FL"]))
name, where = serve(toml_text=mine)
check("no town named: one of the towns, at random, named for it",
      (name in demo.TOWNS, where == demo.TOWNS.get(name)), (True, True))

for args, why in [(["--demo-town", "Austin, MN"], "--demo-town is for the demo"),
                  (["--demo", "--demo-town", "Gotham, NJ"], "no demo town 'Gotham, NJ'")]:
    p = subprocess.run([sys.executable, str(ROOT / "sitrep.py"), *args, "--port", str(_browser._free_port()),
                        "--config", str(TMP / "none.toml")], cwd=str(ROOT), capture_output=True, text=True,
                       timeout=60)
    check("refused before serving: %s" % " ".join(args), (p.returncode, why in p.stderr), (2, True))

finish()
