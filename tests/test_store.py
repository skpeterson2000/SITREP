"""The store: tiers by distance, expiry, "new", and what a failed fetch does.

Proves that an event is ranked by the nearest of its points (a warning
covering many counties is local if one is), that an event with no points
takes its source's tier, that expired and aged-out events leave, that a
source's first set is not shown as new while later arrivals are, and that
a fetch that fails keeps the last good picture and says so.

And what stays in sight (Scott, 2026-12-08): from Pequot Lakes on the
night of 2026-12-08, the whole country's alerts (tests/data, real), Grand
Forks's Special Weather Statement is local and moderate, and pinned; a P25
talkgroup, local and newer, is not, nor is moderate local news, while a
P25 emergency, severe, is. The crawl puts the local statement first, where
by time alone it was behind the country's small craft advisories. Its
marker sits among its counties, on the one nearest their middle, while the
county nearest the station still sets its distance and tier (2026-12-09).
The Regional ring's moderate hazards and anything severe in it are pinned
too, since 2026-12-12; nothing farther out is.
"""

import json
import logging

from _check import check, finish

from pathlib import Path

from sitrep import fetch, geo
from sitrep.events import Event, Store, crawl, pinned
from sitrep.sources import nws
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
check("backs off after repeated failures", src.wait_seconds(), 120)
check("recovers", (src.poll(), src.status()["state"], src.wait_seconds()), (True, "live", 60))

# One failure is usually a dropped connection: the next try comes after
# RETRY_S, not twice the interval, so the chip is not red for half an hour.
slow = Source("slow", "Slow", "https://example.invalid/", parse, 900, st,
              getter=lambda u, headers=None: (_ for _ in ()).throw(fetch.FetchError("reset")),
              clock=lambda: NOW)
waits = []
for _ in range(4):
    slow.poll()
    waits.append(slow.wait_seconds())
check("one failure retries soon, then backs off to four times the interval",
      waits, [60.0, 1800, 3600, 3600])

# A source that waits before its first fetch, and stops cleanly while waiting.
import threading
import time
asked = threading.Event()
late = Source("late", "Late", "https://example.invalid/", parse, 900, st,
              getter=lambda u, headers=None: asked.set() or b"[]", clock=lambda: NOW)
late.first_wait = 0.3
late.start()
check("waits before the first fetch", asked.wait(0.1), False)
check("then fetches", asked.wait(2.0), True)
late.stop()
idle = Source("idle", "Idle", "https://example.invalid/", parse, 900, st,
              getter=lambda u, headers=None: asked.set() or b"[]", clock=lambda: NOW)
idle.first_wait = 30
asked.clear()
idle.start()
idle.stop()
idle._thread.join(2.0)
check("stopped while waiting: never fetched", (idle._thread.is_alive(), asked.is_set()), (False, False))

# The internet coming back (RedwoodFalls, 2026-12-15): a source asleep for
# four times its interval is woken by the first one to get through, where
# before the news feeds stayed stale for 27 minutes after the alerts were
# back. A source on this unit answering again wakes nobody.
from sitrep import sources
sources.REVIVE_GAP_S = 0.05
net = {"up": False}
tries = {"feed": 0}
woke = threading.Event()


def feed_get(u, headers=None):
    tries["feed"] += 1
    if not net["up"]:
        raise fetch.FetchError("no route")
    woke.set()
    return b"[1]"


def first_get(u, headers=None):
    if not net["up"]:
        raise fetch.FetchError("no route")
    return b"[1]"


feed = Source("feed", "Feed", "https://feed.example.invalid/", parse, 900, st, getter=feed_get, clock=lambda: NOW)
tries["dead"] = 0


def dead_get(u, headers=None):
    tries["dead"] += 1
    raise fetch.FetchError("gone for good")


dead = Source("dead", "Dead", "https://dead.example.invalid/", parse, 900, st, getter=dead_get, clock=lambda: NOW)
feed.start()
dead.start()
for _ in range(100):
    if feed.failures and dead.failures:
        break
    time.sleep(0.02)
check("a feed that failed is asleep, a minute or more from its next try",
      (feed.failures, feed.wait_seconds() >= 60, tries["feed"]), (1, True, 1))
unit = Source("unit", "Unit", "http://127.0.0.1:7283/api/x", parse, 60, st, getter=first_get, clock=lambda: NOW)
alerts = Source("alerts", "Alerts", "https://alerts.example.invalid/", parse, 60, st, getter=first_get,
                clock=lambda: NOW)
unit.poll()
alerts.poll()
net["up"] = True
unit.poll()
check("a source on this unit answering again wakes nobody", (woke.wait(0.4), tries["feed"]), (False, 1))
alerts.poll()
check("the first internet source through wakes the sleeping feed, which fetches at once",
      (woke.wait(3.0), tries["feed"], feed.failures), (True, 2, 0))
time.sleep(0.5)
check("  a dead service is asked once more, not again when the woken feed gets through, and waits longer",
      (tries["dead"], dead.failures, dead.wait_seconds()), (2, 2, 1800))
dead.stop()
feed.stop()
feed._thread.join(2.0)
check("  stopped while waiting: the thread ends", feed._thread.is_alive(), False)
check("far and near: a name out on the internet, this unit, this network, an address found as it runs",
      [sources._far(u) for u in ("https://api.weather.gov/alerts", "http://127.0.0.1:7283", "http://192.168.1.139:8080",
                                 "http://pi.local:7283", lambda: "x")],
      [True, False, False, False, False])

from sitrep import catalog, config
cfg = config.load(None)
cfg["sources"]["s2_wire"]["enabled"] = True
real = catalog.build(cfg, Store())
check("on the network, sources start STAGGER_S apart",
      [s.first_wait for s in real], [i * catalog.STAGGER_S for i in range(len(real))])
check("with a getter of its own (a demo), all start at once",
      {s.first_wait for s in catalog.build(cfg, Store(), getter=lambda u, headers=None: b"")}, {0.0})
never = Source("never", "Never", "x", lambda b, n: [], 60, st,
               getter=lambda u, headers=None: (_ for _ in ()).throw(fetch.FetchError("down")))
never.poll()
check("never fetched: down", never.status(NOW)["state"], "down")

# --- what stays in sight ---
TEXT = (Path(__file__).resolve().parent / "data" / "nws_alerts_text_2026-12-08.json").read_bytes()
alerts = nws.parse(TEXT, min_severity=1)
issued = max(e.time for e in alerts)
pequot = Store(station=(46.60417, -94.29167), local_km=63, regional_km=250)
pequot.replace("nws", alerts, now=issued)
radio = [Event(id="tg", source="op25", kind="radio", title="Sheriff", time=issued + 600, points=[(46.6, -94.3)]),
         Event(id="em", source="op25", kind="radio", title="Emergency", time=issued + 300, severity=3,
               points=[(46.6, -94.3)]),
         Event(id="nw", source="rss", kind="news", title="Local news", time=issued + 900, severity=2,
               points=[(46.6, -94.3)])]
pequot.replace("op25", radio[:2], now=issued)
pequot.replace("rss", radio[2:], now=issued)
snap = pequot.snapshot(issued + 1000)
by = {e["title"]: e for e in snap}
gf = next(e for e in snap if "Light wintry mix" in e["summary"])
check("Grand Forks's statement from Pequot Lakes: local, moderate, pinned",
      (gf["tier"], gf["severity"], gf["pinned"]), ("local", 2, True))
check("a P25 talkgroup, local and newer: not pinned; its emergency, severe: pinned",
      (by["Sheriff"]["pinned"], by["Emergency"]["pinned"]), (False, True))
check("moderate local news: not pinned", by["Local news"]["pinned"], False)
check("the statement is the only alert pinned", [e["title"] for e in snap if e["pinned"] and e["source"] == "nws"],
      ["Special Weather Statement"])
# The Regional ring's advisories and statements too (Scott, 2026-12-12:
# "move the Regional advisories to the flanks too"), and nothing farther.
ring = lambda tier, sev, kind: pinned({"tier": tier, "severity": sev, "kind": kind})
check("Regional: a moderate advisory pinned, a severe anything pinned",
      (ring("regional", 2, "weather"), ring("regional", 3, "radio")), (True, True))
check("  a minor advisory not, nor moderate news or a moderate call",
      (ring("regional", 1, "weather"), ring("regional", 2, "news"), ring("regional", 2, "radio")), (False, False, False))
check("National and Global: not, even severe",
      (ring("national", 2, "weather"), ring("national", 4, "weather"), ring("global", 4, "quake")), (False, False, False))
order = crawl(snap, min_severity=1)
keys = [e["key"] for e in order]
first_far = next(n for n, e in enumerate(order) if e["tier"] != "local")
check("the crawl: the local ring first, newest first - the news, the emergency, the statement - then farther out",
      ([e["title"] for e in order[:3]], keys.index(gf["key"]) < first_far, all(e["tier"] != "local" for e in order[first_far:])),
      (["Local news", "Emergency", "Special Weather Statement"], True, True))
check("  severity 0 left out, and no more than 25", (any(e["severity"] < 1 for e in order), len(order) <= 25),
      (False, True))
by_time = sorted([e for e in snap if e["severity"] >= 1], key=lambda e: -e["time"])
check("  by time alone, the country's alerts filled the crawl before it",
      gf["key"] in [e["key"] for e in by_time if e["source"] == "nws"][:3], False)

# Its marker (Scott, 2026-12-09): among its counties, not on the one nearest the station.
ev_gf = next(e for e in alerts if "Light wintry mix" in e.summary)
pts = [[round(v, 4) for v in p] for p in ev_gf.points]
mid = (sum(p[0] for p in ev_gf.points) / len(pts), sum(p[1] for p in ev_gf.points) / len(pts))
check("the statement's marker is one of its counties' points", gf["mark"] in pts, True)
check("  the one nearest their middle",
      [round(v, 4) for v in min(ev_gf.points, key=lambda p: geo.distance_km(*mid, *p))], gf["mark"])
check("  not the county nearest Pequot Lakes, which still sets its distance and tier",
      (gf["mark"] != [gf["lat"], gf["lon"]], gf["tier"]), (True, "local"))
one = Store(station=DSM)
one.replace("t", [ev("p", [(42.0, -93.0)]), ev("q", [])], now=NOW)
marks = {e["key"]: e["mark"] for e in one.snapshot(NOW)}
check("an event of one point is marked there; one with none, nowhere", (marks["t:p"], marks["t:q"]), ([42.0, -93.0], None))

finish()
