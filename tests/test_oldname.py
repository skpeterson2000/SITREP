"""A unit set up when SongBird was called RAVEN keeps working after it updates.

The receiver program was RAVEN until 2026-12-30. Every unit's sitrep.toml
from before then has [sources.raven] and [raven], and the OP25 Pi's has
[listen] service = "raven.service", by which SITREP starts the receiver
when a display plays it. Nobody should have to edit that file. Proves:

- The file's old table headers are renamed where it stands, every comment
  and value kept, and the file as it was is kept beside it; a second load
  changes nothing more. Settings edits the file in place, so the tables
  have to be there under the names it looks for.
- What the file set under the old names is what SITREP uses.
- A file that cannot be written is still read as SongBird's.
- A file that somehow has both names is left alone: two tables of one
  name would not load at all.
- [listen] service = "raven.service" is raven.service while that unit is
  there, and songbird.service once songbird.py --install has taken over
  from it (the old file gone, the new one written).
- A SongBird on another machine that has not updated still greets as
  "raven", and is heard; so is one that greets as "songbird".

In a temporary folder: no real settings and no real service are touched.
"""

from _check import check, finish

import json
import os
import stat
import tempfile
from pathlib import Path

from sitrep import config, songbirds

OLD = '''# The station
[station]
name = "RedwoodFalls"

[sources.raven]
# NOAA Weather Radio alerts heard over the air, through RAVEN.
enabled = true
url = "http://127.0.0.1:7283"   # the station RAVEN
meter = true

[listen]
enabled = true
url = "http://127.0.0.1:7283"
freq_mhz = 100.1
service = "raven.service"

  [raven]   # which one "auto" means
from = "unit"
machine = "Duluth"
'''

folder = Path(tempfile.mkdtemp(prefix="sitrep-oldname-"))
home = folder / "home"
units = home / ".config/systemd/user"
units.mkdir(parents=True)
os.environ["HOME"] = str(home)
os.environ.pop("XDG_CONFIG_HOME", None)
(units / "raven.service").write_text("[Unit]\n")

path = folder / "sitrep.toml"
path.write_text(OLD)
os.chmod(path, 0o600)
cfg = config.load(path)
now = path.read_text()
check("the old tables are renamed in the file",
      ("[sources.songbird]" in now, "  [songbird]   # which one" in now, "[sources.raven]" in now, "[raven]" in now),
      (True, True, False, False))
check("nothing else in it changed: its comments still say what the operator wrote",
      now.replace("[sources.songbird]", "[sources.raven]").replace("[songbird]", "[raven]"), OLD)
check("the file as it was is kept beside it", (folder / "sitrep.toml.bak-raven-names").read_text(), OLD)
if os.name != "nt":
    check("  and is as private as the file, since both hold the station's position",
          stat.S_IMODE((folder / "sitrep.toml.bak-raven-names").stat().st_mode), 0o600)
check("what it set is what SITREP uses",
      (cfg["sources"]["songbird"]["enabled"], cfg["sources"]["songbird"]["meter"], cfg["songbird"]["from"],
       cfg["songbird"]["machine"], "raven" in cfg, "raven" in cfg["sources"]),
      (True, True, "unit", "Duluth", False, False))
(folder / "sitrep.toml.bak-raven-names").unlink()
config.load(path)
check("a second load rewrites nothing", ((folder / "sitrep.toml.bak-raven-names").exists(), path.read_text() == now),
      (False, True))

check("the receiver's unit is raven.service while that is the unit here", cfg["listen"]["service"], "raven.service")
(units / "raven.service").rename(units / "raven.service.bak-20261230-090000")
(units / "songbird.service").write_text("[Unit]\n")
check("and songbird.service once songbird.py --install has taken over from it",
      config.load(path)["listen"]["service"], "songbird.service")
check("a unit of another name is left as written", config.unit_now("radio.service"), "radio.service")
(units / "songbird.service").unlink()
check("neither unit there: as written, so the log names what the file names",
      config.unit_now("raven.service"), "raven.service")

if hasattr(os, "geteuid") and os.geteuid() != 0:
    locked = folder / "locked"
    locked.mkdir()
    (locked / "sitrep.toml").write_text(OLD)
    os.chmod(locked, stat.S_IRUSR | stat.S_IXUSR)
    try:
        cfg = config.load(locked / "sitrep.toml")
    finally:
        os.chmod(locked, stat.S_IRWXU)
    check("a file that cannot be rewritten is read as SongBird's all the same",
          (cfg["sources"]["songbird"]["enabled"], cfg["songbird"]["from"], (locked / "sitrep.toml").read_text() == OLD),
          (True, "unit", True))

both = OLD + "\n[songbird]\nfrom = \"network\"\n"
text, n = config.old_names(both)
check("a file with [raven] and [songbird] both keeps both: only [sources.raven] is renamed",
      (n, "[raven]" in text, "[sources.songbird]" in text), (1, True, True))
check("and read, the new name is the one used", config.parse({"raven": {"from": "unit"}, "songbird": {"from": "network"}})
      ["songbird"]["from"], "network")
check("a header in a comment or a value is not a header",
      config.old_names('# [raven]\nnote = "[sources.raven]"\n'), ('# [raven]\nnote = "[sources.raven]"\n', 0))


def hello(member):
    return json.dumps({"hallpass": 1, "member": member, "name": "x", "machine": "Duluth",
                       "url": "http://192.168.1.31:7283/"}).encode()


check("a unit not yet updated greets as raven, and is heard", (songbirds.greeting(hello("raven")) or {}).get("url"),
      "http://192.168.1.31:7283")
check("an updated one greets as songbird", (songbirds.greeting(hello("songbird")) or {}).get("machine"), "Duluth")
check("another member is not a SongBird", songbirds.greeting(hello("op25")), None)

finish()
