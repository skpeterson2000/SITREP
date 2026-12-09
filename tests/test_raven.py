"""NOAA Weather Radio alerts from RAVEN's /api/alerts become SITREP events.

The payload is the shape RAVEN 0.9 serves (raven/alerts.py, checked against
its own output): a tornado warning for St. Louis County and the northeast
part of Carlton County, the weekly test for all of Minnesota, a flood
watch already expired, and an event code not in the rule. Proves that
expired alerts are left out; that a tornado warning is extreme, a watch
moderate and the weekly test info; that an alert is placed at each
county's internal point, named by the county table with the part of the
county, and expires at its own valid time; that a whole-state code has no
point and is regional; that RAVEN with its watch off, or with no radio,
shows as that reason on the source and keeps the last picture, while a
watch standing aside for somebody using the radio does not; that the
source is off until switched on, and is a radio source to the display;
and that the demo's made-up RAVEN parses.
"""

import json
import logging

from _check import check, finish

from sitrep import awareness, catalog, config, demo, geo
from sitrep.events import Store
from sitrep.fetch import FetchError
from sitrep.sources import Source, raven

logging.disable(logging.CRITICAL)

ISSUED = 1796663520.0      # 2026-12-07 17:12 UTC


def alert(raw, event, name, category, codes, minutes=45, active=True, **extra):
    a = {"raw": raw, "originator": "WXR", "originator_name": "National Weather Service",
         "event": event, "event_name": name, "category": category,
         "locations": [{"code": c, "part": {"0": "", "3": "northeast"}[c[0]], "state_fips": c[1:3],
                        "county_fips": c[3:], "fips": c[1:], "whole_state": c[3:] == "000"}
                       for c in codes],
         "purge_minutes": minutes, "issued": ISSUED, "expires": ISSUED + minutes * 60,
         "station": "KDLH/NWS", "at": ISSUED + 30, "id": 1, "freq_hz": 162550000,
         "times_heard": 1, "last_heard_at": ISSUED + 30, "active": active}
    a.update(extra)
    return a


WATCHING = {"on": True, "what": "noaa", "state": "listening", "freq_mhz": 162.55}
TOR = alert("ZCZC-WXR-TOR-027137-327017+0045-3411712-KDLH/NWS-", "TOR", "Tornado Warning", "warning",
            ["027137", "327017"], times_heard=2)
RWT = alert("ZCZC-WXR-RWT-027000+0015-3411712-KDLH/NWS-", "RWT", "Required Weekly Test", "test",
            ["027000"], 15)
FLA = alert("ZCZC-WXR-FLA-027137+0100-3401200-KDLH/NWS-", "FLA", "Flood Watch", "watch", ["027137"],
            60, active=False)
ODD = alert("ZCZC-WXR-XYZ-027137+0030-3411712-KDLH/NWS-", "XYZ",
            "event code XYZ (not in 47 CFR 11.31)", "unlisted", ["027137"], 30)


def body(alerts, watch=WATCHING):
    return json.dumps({"ok": True, "alerts": alerts, "watch": watch, "heard": len(alerts)}).encode()


evs = {e.title: e for e in raven.parse(body([TOR, RWT, FLA, ODD]))}
check("expired alerts are left out", sorted(evs),
      ["Required Weekly Test", "Tornado Warning", "event code XYZ (not in 47 CFR 11.31)"])
tor = evs["Tornado Warning"]
check("a tornado warning is extreme", tor.severity, 4)
check("the weekly test is info", evs["Required Weekly Test"].severity, 0)
check("a code not in the rule is minor", evs["event code XYZ (not in 47 CFR 11.31)"].severity, 1)
check("a watch would be moderate, another warning severe",
      (raven.severity({"event": "SVA", "category": "watch"}), raven.severity({"event": "SVR", "category": "warning"})),
      (2, 3))
check("placed at each county's internal point", tor.points, geo.same_points(["027137", "327017"]))
check("and names those counties for the map to shade", tor.counties, ["27137", "27017"])
check("named from the county table, with the part of the county", tor.place,
      "St. Louis County MN, northeast Carlton County MN")
check("issued and expiring at the header's times", (tor.time, tor.expires), (ISSUED, ISSUED + 2700))
check("the summary says how it was heard", tor.summary,
      "Heard on NOAA Weather Radio, 162.550 MHz, from KDLH/NWS, heard 2 times.")
check("weather, from this source, regional when unplaced", (tor.kind, tor.source, tor.tier_hint),
      ("weather", "raven", "regional"))
rwt = evs["Required Weekly Test"]
check("a whole-state code has no point", (rwt.points, rwt.place, rwt.counties), ([], "all of state 27", []))
check("the id follows the header, so a repeat is not new", raven.parse(body([TOR]))[0].id, tor.id)
check("a broken alert is skipped, not fatal", len(raven.parse(body([{"raw": "x"}, TOR]))), 1)

# --- RAVEN up, its watch not ---
for label, watch, why in (
        ("watch off", {"on": False}, "RAVEN is not keeping a NOAA watch (start it with --watch noaa)"),
        ("no radio", {"on": True, "state": "no radio", "reason": "no RTL-SDR with serial 00000110"},
         "RAVEN's NOAA watch has no radio: no RTL-SDR with serial 00000110")):
    try:
        raven.parse(body([], watch))
        got = None
    except FetchError as e:
        got = str(e)
    check("%s: RAVEN's reason" % label, got, why)
check("standing aside for a listener is not down",
      len(raven.parse(body([TOR], dict(WATCHING, state="yielded")))), 1)

answers = [body([TOR]), body([], {"on": True, "state": "no radio", "reason": "unplugged"})]
store = Store()
src = Source("raven", "NOAA radio", raven.url("http://127.0.0.1:7283/"), raven.parse, 60, store,
             getter=lambda u, headers=None: answers.pop(0), clock=lambda: ISSUED + 60)
check("asks RAVEN for the active alerts", src.url, "http://127.0.0.1:7283/api/alerts?active=1")
src.poll()
check("stored", store.count("raven", ISSUED + 60), 1)
src.poll()
check("the reason shown on the source", (src.status()["state"], src.status()["error"]),
      ("stale", "RAVEN's NOAA watch has no radio: unplugged"))
check("last picture kept", store.count("raven", ISSUED + 60), 1)
check("and gone when its valid time is", store.count("raven", ISSUED + 2760), 0)

# --- off until switched on, and a radio source ---
cfg = config.load(None)
check("off by default", "raven" in [s.name for s in catalog.build(cfg, Store())], False)
cfg["sources"]["raven"]["enabled"] = True
check("on when set", "raven" in [s.name for s in catalog.build(cfg, Store())], True)
cfg["sources"]["raven"]["url"] = "ftp://x"
try:
    catalog.build(cfg, Store())
    refused = False
except ValueError:
    refused = True
check("a url that is not http is refused", refused, True)
status = {"name": "raven", "label": "NOAA radio", "state": "live"}
check("a working RAVEN makes the unit a radio unit", awareness.picture(config.load(None), [status], None)["mode"],
      "radio")
hints = awareness.hints(config.load(None), [dict(status, state="down", error="no answer")], (46.8, -92.1))
check("a RAVEN that is down is said so", [h["id"] for h in hints if h["id"].startswith("raven")], ["raven-down"])

# --- the demo ---
evs = raven.parse(demo.raven_alerts(demo.SAVED_AT + 600), demo.SAVED_AT + 600)
check("the demo's RAVEN: the weekly test, then a warning by Des Moines",
      sorted((e.title, e.place) for e in evs),
      [("Required Weekly Test", "Polk County IA"),
       ("Severe Thunderstorm Warning", "Polk County IA, Dallas County IA")])
check("the warning is not there before it is sent", len(raven.parse(demo.raven_alerts(demo.SAVED_AT))), 1)

finish()
