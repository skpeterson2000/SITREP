"""The store: tiers by distance, expiry, "new", and what a failed fetch does.

Proves that an event is ranked by the nearest of its points (a warning
covering many counties is local if one is), that an event with no points
takes its source's tier, that expired and aged-out events leave, that a
source's first set is not shown as new while later arrivals are, and that
a fetch that fails keeps the last good picture and says so.
"""

import json
import logging

from _check import check, finish

from sitrep import fetch
from sitrep.events import Event, Store
from sitrep.sources import Source

logging.disable(logging.CRITICAL)   # the failures below are on purpose

NOW = 1_800_000_000.0
DSM = (41.5868, -93.6250)


def ev(eid, points, t=NOW - 60, **kw):
    return Event(id=eid, source="t", kind="test", title=eid, time=t, points=points, **kw)


s = Store(station=DSM, local_km=150, regional_km=1000, national_km=2500,
          max_age_hours=24, new_seconds=600)
s.replace("t", [
    ev("ames", [(42.03, -93.62)]),                       # 49 km
    ev("chicago", [(41.88, -87.63)]),                    # about 500 km
    ev("denver", [(39.74, -104.99)]),                    # about 980 km
    ev("boston", [(42.36, -71.06)]),                     # about 1,870 km
    ev("tokyo", [(35.68, 139.69)]),
    ev("spread", [(35.68, 139.69), (41.6, -93.5)]),      # one point near
    ev("unplaced", [], tier_hint="regional"),
    ev("bad", [(0.0, 0.0)]),
    ev("expired", [(42.0, -93.6)], expires=NOW - 1),
    ev("old", [(42.0, -93.6)], t=NOW - 25 * 3600),
    ev("long", [(42.0, -93.6)], t=NOW - 48 * 3600, expires=NOW + 3600),
], NOW)
snap = {e["key"]: e for e in s.snapshot(NOW)}
check("tiers by distance",
      [snap["t:" + k]["tier"] for k in ("ames", "chicago", "denver", "boston", "tokyo")],
      ["local", "regional", "regional", "national", "global"])
check("the nearest point decides", snap["t:spread"]["tier"], "local")
check("and is where the marker goes", (snap["t:spread"]["lat"], snap["t:spread"]["lon"]), (41.6, -93.5))
check("no points: the source's tier, no marker",
      (snap["t:unplaced"]["tier"], snap["t:unplaced"]["lat"]), ("regional", None))
check("0,0 is dropped, leaving no points", snap["t:bad"]["lat"], None)
check("expired and aged-out events leave", ("t:expired" in snap, "t:old" in snap), (False, False))
check("an end time outlasts the age limit", "t:long" in snap, True)
check("distance and compass", (round(snap["t:ames"]["distance_km"]), snap["t:ames"]["compass"]),
      (49, "N"))
check("first set is not new", any(e["new"] for e in snap.values()), False)
check("newest first", s.snapshot(NOW)[0]["time"] >= s.snapshot(NOW)[-1]["time"], True)

s.replace("t", [ev("ames", [(42.03, -93.62)]), ev("later", [(42.0, -93.0)])], NOW + 60)
snap = {e["key"]: e for e in s.snapshot(NOW + 60)}
check("a later arrival is new", snap["t:later"]["new"], True)
check("one seen before is not", snap["t:ames"]["new"], False)
check("gone from the feed, gone from the store", "t:chicago" in snap, False)
check("new wears off", {e["key"]: e for e in s.snapshot(NOW + 700)}["t:later"]["new"], False)

nowhere = Store(station=None)
nowhere.replace("t", [ev("ames", [(42.03, -93.62)])], NOW)
check("no station: Global, still on the map",
      [(e["tier"], e["lat"]) for e in nowhere.snapshot(NOW)], [("global", 42.03)])

# --- a source that fails ---
calls = {"n": 0}


def flaky(url, headers=None):
    calls["n"] += 1
    if calls["n"] == 2:
        raise fetch.FetchError("cannot reach %s: test" % url)
    if calls["n"] == 3:
        return b"not json"
    return b"[1]"


def parse(body, now):
    json.loads(body)        # raises on the bad body, as a real parser would
    return [ev("x", [])]


st = Store(station=DSM)
src = Source("flaky", "Flaky", "https://example.invalid/", parse, 60, st,
             getter=flaky, clock=lambda: NOW)
check("good fetch", src.poll(), True)
check("live", src.status()["state"], "live")
check("failed fetch reported", src.poll(), False)
check("last good picture kept", st.count("flaky"), 1)
check("marked stale with the reason",
      (src.status()["state"], src.status()["error"]), ("stale", "cannot reach https://example.invalid/: test"))
check("a parser error does not raise", src.poll(), False)
check("backs off after failures", src.wait_seconds(), 240)
check("recovers", (src.poll(), src.status()["state"], src.wait_seconds()), (True, "live", 60))
never = Source("never", "Never", "x", lambda b, n: [], 60, st,
               getter=lambda u, headers=None: (_ for _ in ()).throw(fetch.FetchError("down")))
never.poll()
check("never fetched: down", never.status(NOW)["state"], "down")

finish()
