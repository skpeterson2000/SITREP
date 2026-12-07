"""The FLASH relay is a stub that watches and cannot send.

Proves that it cannot be armed; that the module has no way to transmit
(it never imports the reporter or the fetch code, and has no poster); and
that its dry run applies the rules a built relay would: a FLASH line heard
for the first time would be relayed, the same line heard again (repeated,
or relayed by another station) would not, a line this station sent itself
would not, and traffic that is not FLASH is ignored. It also proves the
GhostNet source hands each fetch to the watcher, so the dry run reflects
what the station really hears.
"""

import ast
import json
import logging
from pathlib import Path

from _check import check, finish

from sitrep import catalog, config, relay
from sitrep.events import Event, Store

logging.disable(logging.CRITICAL)
NOW = 1_800_000_000.0


def heard(sender, text, t):
    return Event(id=sender + str(t), source="ghost", kind="ghostnet", title="%s %s" % (sender, text),
                 time=t, severity=4 if "@GSTFLASH" in text else 1, place=sender)


r = relay.Relay(own_call="KC9SP")
try:
    r.arm()
    check("cannot be armed", "armed", "refused")
except relay.NotBuilt:
    check("cannot be armed", True, True)
check("never armed", (r.armed(), r.status()["armed"], r.status()["built"]), (False, False, False))

src = (Path(relay.__file__)).read_text()
imports = {n.module if isinstance(n, ast.ImportFrom) else a.name
           for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom))
           for a in (n.names if isinstance(n, ast.Import) else [None])}
check("imports nothing that can send", imports & {"report", ".report", "fetch", ".fetch", "urllib.request",
                                                   "socket", "http.client"}, set())

r.observe([
    heard("VE3XYZ", "@GSTFLASH BRIDGE OUT ON HWY 7 ♢", NOW),
    heard("W1AW", "@GHOSTNET CHECKING IN", NOW),
], NOW)
check("first FLASH would be relayed", [x["text"] for x in r.dry_run], ["@GSTFLASH BRIDGE OUT ON HWY 7"])
check("and says who it was heard from", r.dry_run[0]["heard_from"], "VE3XYZ")

r.observe([heard("VE3XYZ", "@GSTFLASH BRIDGE OUT ON HWY 7", NOW),
           heard("K0ABC", "@GSTFLASH  bridge out on hwy 7", NOW + 120)], NOW + 120)
check("heard again, or relayed by another: not again", len(r.dry_run), 1)
r.observe([heard("KC9SP", "@GSTFLASH LEVEE BREACH", NOW + 200)], NOW + 200)
check("our own FLASH: never", len(r.dry_run), 1)
r.observe([heard("N0XYZ", "@GSTFLASH ROAD CLEAR AT MILE 4", NOW + 300)], NOW + 300,
          own_sent=["@GSTFLASH ROAD CLEAR AT MILE 4"])
check("a line this station sent: never", len(r.dry_run), 1)
r.observe([heard("N0XYZ", "@GSTFLASH SHELTER OPEN AT SCHOOL", NOW + 400)], NOW + 400)
check("a new one would be", r.status()["would_relay"][0]["text"], "@GSTFLASH SHELTER OPEN AT SCHOOL")
r.observe([heard("VE3XYZ", "@GSTFLASH BRIDGE OUT ON HWY 7", NOW + 7 * 3600)], NOW + 7 * 3600)
check("the same words hours later are news again", len(r.dry_run), 3)

# --- the GhostNet source feeds the watcher ---
got = []
cfg = config.load(None)
cfg["sources"]["ghost"]["enabled"] = True
body = json.dumps({"calls": {}, "band": {}, "ghostnet": [
    {"FREQ": 7108800, "SNR": -3, "TEXT": "VE3XYZ: @GSTFLASH BRIDGE OUT", "UTC": NOW * 1000}]}).encode()
srcs = catalog.build(cfg, Store(), getter=lambda u, headers=None: body, clock=lambda: NOW,
                     watchers={"ghost": lambda evs, now: got.extend(evs)})
ghost = next(s for s in srcs if s.name == "ghost")
ghost.poll()
check("the GhostNet source hands its events to the watcher", [e.title for e in got],
      ["VE3XYZ @GSTFLASH BRIDGE OUT"])
check("other sources have no watcher", [s.on_events is None for s in srcs if s.name != "ghost"],
      [True] * (len(srcs) - 1))


def broken(evs, now):
    raise RuntimeError("watcher bug")


srcs = catalog.build(cfg, Store(), getter=lambda u, headers=None: body, clock=lambda: NOW,
                     watchers={"ghost": broken})
ghost = next(s for s in srcs if s.name == "ghost")
check("a watcher's bug does not fail the feed", (ghost.poll(), ghost.store.count("ghost")), (True, 1))

finish()
