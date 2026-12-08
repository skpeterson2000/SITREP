"""The talkgroup directory reads OP25's tags files and TowerWitch's import,
so SITREP names a talkgroup as they do.

OP25's side is a temporary apps folder laid out like OP25's: a config
JSON naming its tgid_tags_file, and a trunk.tsv naming another. TowerWitch's
side is a data/talkgroups.json in the shape talkgroup_store.py writes,
including a talkgroup RadioReference lists twice. Proves that OP25's tags
are the names (OP25's logs and SITREP agree), that TowerWitch fills
description, agency, category and the encrypted flag, that a county named
in TowerWitch's agency places a talkgroup in the station's state and says
the place is inferred, that the operator's [[talkgroups]] beat both, that a
changed file is read again without a restart and an unreadable one keeps
the last directory, and that the P25 monitor shows all of it.
"""

import json
import logging
import os
import tempfile
import time
from pathlib import Path

from _check import check, finish

from sitrep import geo, op25, talkgroups
from sitrep.events import Store

logging.disable(logging.CRITICAL)

root = Path(tempfile.mkdtemp())
apps = root / "op25" / "apps"
apps.mkdir(parents=True)
(apps / "armer.json").write_text(json.dumps({"channels": [{"name": "voice"}], "trunking": {
    "chans": [{"sysname": "ARMER", "tgid_tags_file": "armer-tags.tsv", "rid_tags_file": ""}]}}))
(apps / "trunk.tsv").write_text("Sysname\tControl Channel List\tOffset\tNAC\tModulation\tTGID Tags File\n"
                                "Baxter ARMER\t852.9500\t0\t0x402\tcqpsk\tother-tags.tsv\n")
(apps / "armer-tags.tsv").write_text("2\tSW IA MA 1\n9\tNWS CHANHSN\n4401\tCW CO FIRE\t3\n4401\tDUPLICATE\n"
                                     "not a row\n")
(apps / "other-tags.tsv").write_text("5000\tOTHER SYS\n")
tw = root / "TowerWitch" / "data" / "talkgroups.json"
tw.parent.mkdir(parents=True)
tw.write_text(json.dumps({"systems": {"3508": {"system": "3508", "talkgroups": [
    {"decimal": 4401, "hex": "1131", "alpha_tag": "CW Co Fire", "description": "Fire Dispatch",
     "tag": "Fire Dispatch", "agency": "Crow Wing County", "mode": "D", "encrypted": False},
    {"decimal": 4402, "hex": "1132", "alpha_tag": "CW SO Main", "description": "Sheriff Main",
     "tag": "Law Dispatch", "agency": "Crow Wing County Sheriff", "mode": "DE", "encrypted": True},
    {"decimal": 2305, "hex": "901", "alpha_tag": "W EMRCC", "description": "West EMRCC",
     "tag": "EMS-Tac", "agency": "Statewide", "mode": "D", "encrypted": False},
    {"decimal": 2305, "hex": "901", "alpha_tag": "MHF North", "description": "M Health Fairview North",
     "tag": "Hospital", "agency": "Statewide", "mode": "D", "encrypted": False},
]}}, "meta": {"version": 1}}))

check("OP25's configs name both tags files",
      sorted(p.name for p in talkgroups.op25_tags_files(apps)), ["armer-tags.tsv", "other-tags.tsv"])
tags = talkgroups.read_tags_tsv(apps / "armer-tags.tsv")
check("tags read; the first of a repeated tgid kept, as OP25 does",
      (tags[4401], len(tags)), ({"tag": "CW CO FIRE", "priority": 3}, 3))

BRAINERD = (46.36, -94.20)
d = talkgroups.Directory(op25_apps=str(apps), towerwitch=str(tw), station=BRAINERD,
                         manual=[{"tgid": 9, "label": "NWS Chanhassen", "lat": 44.86, "lon": -93.56}])
check("the station's state", d.state, "MN")
check("OP25's tag is the name", d.label(4401), "CW CO FIRE")
check("OP25's live tag first, as its logs show", d.label(4401, "CW CO FIRE A"), "CW CO FIRE A")
check("TowerWitch's alpha tag where OP25 has none", d.label(4402), "CW SO Main")
check("unknown: its number", d.label(31337), "Talkgroup 31337")
check("TowerWitch fills the details", d.details(4401), "Fire Dispatch; Crow Wing County")
check("and the encrypted flag", (d.get(4402)["encrypted"], d.get(4401)["encrypted"]), (True, False))
check("RadioReference's repeat is kept aside, the first leads",
      (d.get(2305)["description"], d.get(2305)["also"]), ("West EMRCC", ["M Health Fairview North"]))
cw = [c for c in geo.counties().values() if c[2] == "Crow Wing County" and c[3] == "MN"][0]
check("a named county places it, in the station's state", (d.get(4401)["lat"], d.get(4401)["lon"]),
      (cw[0], cw[1]))
check("and says the place is inferred", d.get(4401)["area"], "Crow Wing County, MN (inferred from TowerWitch)")
check("no county named: not placed", "lat" in d.get(2305), False)
check("the operator's label beats OP25's tag, even live", d.label(9, "NWS CHANHSN"), "NWS Chanhassen")
check("and their position stands", (d.get(9)["lat"], d.get(9)["lon"]), (44.86, -93.56))
check("unchanged files are not read again", d.refresh(), False)

time.sleep(0.02)
(apps / "armer-tags.tsv").write_text("2\tSW IA MA 1\n9\tNWS CHANHSN\n4401\tCW FIRE DISP\n")
check("a changed tags file is read again", (d.refresh(), d.label(4401)), (True, "CW FIRE DISP"))
time.sleep(0.02)
tw.write_text("{half written")
check("an unreadable TowerWitch file keeps the last directory",
      (d.refresh(), d.details(4401)), (False, "Fire Dispatch; Crow Wing County"))

nothing = talkgroups.Directory(op25_apps=str(root / "nope"), towerwitch=str(root / "nope.json"))
check("neither there: an empty directory, no error", (nothing.entries, nothing.label(5)), ({}, "Talkgroup 5"))

# --- the P25 monitor names and places from the directory ---
tw.write_text(json.dumps({"systems": {"3508": {"talkgroups": [
    {"decimal": 4401, "description": "Fire Dispatch", "agency": "Crow Wing County", "tag": "Fire Dispatch",
     "encrypted": False},
    {"decimal": 4402, "description": "Sheriff Main", "agency": "Crow Wing County Sheriff",
     "tag": "Law Dispatch", "encrypted": True}]}}}))
time.sleep(0.02)
d.refresh()
T = 1_800_000_000.0
store = Store(station=BRAINERD)
upd = {"json_type": "channel_update", "channels": ["0", "1"],
       "0": {"tgid": 4401, "tag": "CW FIRE DISP", "system": "ARMER", "srcaddr": 1, "encrypted": 0, "emergency": 0},
       "1": {"tgid": 4402, "tag": "CW SO MAIN", "system": "ARMER", "srcaddr": 2, "encrypted": 1, "emergency": 0}}
mon = op25.Monitor("http://x", store, clock=lambda: T, getter=lambda url: [upd], directory=d)
mon.poll()
ev = {e["key"]: e for e in store.snapshot(T)}
fire = ev["op25:tg-4401"]
check("named as OP25 names it", fire["title"], "CW FIRE DISP: 1 call in 30 min")
check("with TowerWitch's details", "Talkgroup 4401 on ARMER (Fire Dispatch; Crow Wing County)." in fire["summary"], True)
check("placed in Crow Wing County, local to Brainerd", (fire["lat"], fire["tier"]), (round(cw[0], 4), "local"))
check("the inferred place shown", fire["place"], "Crow Wing County, MN (inferred from TowerWitch)")

# --- OP25's Smart Colors ---

check("no Smart Colors in a config without them", talkgroups.read_smart_colors(apps / "armer.json"), None)
check("so the P25 entry has no color", fire["color"], "")
groups = [{"keywords": ["fire", "fd"], "color": "#ff4800"},
          {"keywords": ["CW CO"], "color": "#8a7b1c"},
          {"keywords": ["bad"], "color": "red;background:url(x)"},
          {"keywords": [], "color": "#123456"}]
(apps / "cfg.json").write_text(json.dumps({"terminal": {"smart_colors": [{"keywords": ["fire"], "color": "#000"}]}}))
os.utime(apps / "cfg.json", (1, 1))     # the older config
(apps / "armer.json").write_text(json.dumps({"channels": [{"name": "voice"}], "trunking": {
    "chans": [{"sysname": "ARMER", "tgid_tags_file": "armer-tags.tsv", "rid_tags_file": ""}]},
    "terminal": {"smart_colors": groups}}))
got = talkgroups.read_smart_colors(apps / "armer.json")
check("Smart Colors read; a color that is not a color and a group with no keywords dropped",
      got, [(["fire", "fd"], "#ff4800"), (["cw co"], "#8a7b1c")])
check("OP25's rule: the first group with a keyword in the name, case ignored",
      (talkgroups.smart_color(got, "CW CO FIRE"), talkgroups.smart_color(got, "cw co law"),
       talkgroups.smart_color(got, "Law Main 1")), ("#ff4800", "#8a7b1c", ""))
d._colors_checked = 0
check("the config most recently changed is the one used",
      (d.color("CW CO FIRE"), d.colors_from.name), ("#ff4800", "armer.json"))
d._colors_checked = 0
mon.poll()
ev = {e["key"]: e for e in store.snapshot(T)}
check("the P25 entry carries its talkgroup's color", ev["op25:tg-4401"]["color"], "#ff4800")

finish()
