"""GhostNet traffic from GHOST's /api/js8/heard becomes SITREP events.

The payload is what GHOST's js8call.heard() builds from the answers in
GHOST's own fake JS8Call (tests/_fakejs8.py in GHOST), plus a FLASH line
and a line from a station with no grid. Proves that only the plan's
groups are taken, that @GSTFLASH is extreme and a check-in is info, that a
sender's grid square places the message, that GHOST saying JS8Call is not
running shows as that reason on the source and keeps the last picture, and
that the source is off until the operator turns it on.
"""

import json
import logging

from _check import check, finish

from sitrep import catalog, config, geo
from sitrep.events import Store
from sitrep.sources import Source, ghost

logging.disable(logging.CRITICAL)

BAND = {
    "1500": {"FREQ": 7108500, "OFFSET": 1500, "SNR": -8,
             "TEXT": "W1AW: @GHOSTNET CHECKING IN FROM FN31", "UTC": 1789900000000},
    "2200": {"FREQ": 7109200, "OFFSET": 2200, "SNR": -14,
             "TEXT": "K0ABC: @ALLCALL HB AUTO", "UTC": 1789900030000},
    "1800": {"FREQ": 7108800, "OFFSET": 1800, "SNR": -3,
             "TEXT": "VE3XYZ: @GSTFLASH BRIDGE OUT ON HWY 7", "UTC": 1789900090000},
    "1900": {"FREQ": 7108900, "OFFSET": 1900, "SNR": -11,
             "TEXT": "N0GRID: @GNUSAIA ROADS CLEAR", "UTC": 1789900120000},
}
HEARD = {
    "calls": {"W1AW": {"SNR": -8, "GRID": "FN31", "UTC": 1789900000000},
              "VE3XYZ": {"SNR": 2, "GRID": "FN03", "UTC": 1789900060000}},
    "band": BAND,
    # GHOST's own filter, as heard() applies it.
    "ghostnet": [r for r in BAND.values() if any(g in r["TEXT"].upper()
                                                 for g in ("@GHOSTNET", "@GSTFLASH", "@GN"))],
}

evs = {e.place: e for e in ghost.parse(json.dumps(HEARD).encode())}
check("only the plan's groups", sorted(evs), ["N0GRID", "VE3XYZ", "W1AW"])
check("FLASH is extreme", evs["VE3XYZ"].severity, 4)
check("a check-in is info", evs["W1AW"].severity, 0)
check("other net traffic is minor", evs["N0GRID"].severity, 1)
check("title is sender and text", evs["VE3XYZ"].title, "VE3XYZ @GSTFLASH BRIDGE OUT ON HWY 7")
check("placed at the sender's grid", evs["W1AW"].points, [geo.maidenhead("FN31")])
check("no grid heard: not placed, regional", (evs["N0GRID"].points, evs["N0GRID"].tier_hint),
      ([], "regional"))
check("time from JS8Call's milliseconds", evs["W1AW"].time, 1789900000.0)
check("summary says where it was heard", evs["VE3XYZ"].summary,
      "Heard on JS8Call, to @GSTFLASH. 7.1088 MHz, SNR -3 dB, grid FN03")
check("regional group named in full", ghost.group_of("N0GRID: @GNUSAIA ROADS CLEAR"), "@GNUSAIA")

check("grid FN31 center", tuple(round(x, 2) for x in geo.maidenhead("FN31")), (41.5, -73.0))
check("grid EN26uo center", tuple(round(x, 3) for x in geo.maidenhead("EN26UO")), (46.604, -94.292))
check("not a grid", [geo.maidenhead(g) for g in ("", "ZZ00", "FN3", "FNAA")], [None] * 4)

# --- GHOST up, JS8Call not ---
DOWN = {"error": "JS8Call is not running, or its API is off - Settings, Reporting, "
                 "Enable TCP Server API on port 2442", "events": []}
answers = [json.dumps(HEARD).encode(), json.dumps(DOWN).encode()]
store = Store()
src = Source("ghost", "GhostNet", ghost.url("http://127.0.0.1:5200"), ghost.parse, 60, store,
             getter=lambda u, headers=None: answers.pop(0), clock=lambda: 1789900200.0)
check("asks GHOST's heard endpoint", src.url, "http://127.0.0.1:5200/api/js8/heard")
src.poll()
check("events stored", store.count("ghost", 1789900200.0), 3)
src.poll()
check("GHOST's reason shown on the source", (src.status()["state"], src.status()["error"]),
      ("stale", DOWN["error"]))
check("last picture kept", store.count("ghost", 1789900200.0), 3)

# --- off until switched on ---
cfg = config.load(None)
check("off by default", "ghost" in [s.name for s in catalog.build(cfg, Store())], False)
cfg["sources"]["ghost"]["enabled"] = True
check("on when set", "ghost" in [s.name for s in catalog.build(cfg, Store())], True)

# --- one message heard from several stations is one event ---
T = 1789900000000


def row(call, text, minutes):
    return {"FREQ": 7108900, "SNR": -5, "TEXT": "%s: %s \u2662" % (call, text),
            "UTC": T + int(minutes * 60000)}


def fold(rows, calls=None):
    return ghost.parse(json.dumps({"calls": calls or {}, "band": {}, "ghostnet": rows}).encode())


FL = "@GSTFLASH LEVEE BREACH NORTH OF TOWN"
alone = fold([row("DEMO3", FL, 0)], {"DEMO3": {"GRID": "EN40"}})
both = fold([row("DEMO4", FL, 2), row("DEMO3", FL, 0), row("DEMO6", FL.lower() + "  ", 5),
             row("DEMO3", FL, 7)], {"DEMO3": {"GRID": "EN40"}, "DEMO4": {"GRID": "EN42"}})
check("a FLASH and its relays are one event", len(both), 1)
check("the first heard is the origin", (both[0].place, both[0].title),
      ("DEMO3", "DEMO3 @GSTFLASH LEVEE BREACH NORTH OF TOWN"))
check("relayed by, in order; the origin repeating itself is not a relay",
      both[0].relayed_by, ["DEMO4", "DEMO6"])
check("placed at the origin, not a relay", both[0].points, alone[0].points)
check("same id as before any relay, so it is not new again", both[0].id, alone[0].id)
check("the summary says who relayed it and when", both[0].summary.endswith(
      "Relayed by DEMO4 (2 min later), DEMO6 (5 min later)"), True)
check("the same words to another group are another message",
      len(fold([row("DEMO3", FL, 0), row("DEMO4", "@GHOSTNET LEVEE BREACH NORTH OF TOWN", 1)])), 2)
check("the same words seven hours later are news again",
      len(fold([row("DEMO3", FL, 0), row("DEMO4", FL, 7 * 60)])), 2)
store = Store(station=(41.6, -93.6))
store.replace("ghost", both, 1789900600.0)
check("the page is told who relayed it", store.snapshot(1789900600.0)[0]["relayed_by"], ["DEMO4", "DEMO6"])

finish()

