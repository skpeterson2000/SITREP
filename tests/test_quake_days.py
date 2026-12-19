"""A strong earthquake outlasts the day (sitrep/sources/usgs.py).

Scott, 2026-12-19, of the magnitude 7.1 east of Hokkaido the day before:
"Nothing on the program about it." It had been on the bar as one of the
world's worst, and 24 hours after it struck the USGS's day feed let it go
and SITREP with it, while the news still led with it. What is proved:

- An extreme earthquake (magnitude 7, or PAGER red) is shown for a week
  from when it struck, a severe one (magnitude 6, or PAGER orange) for
  two days, and the rest for the day they always were.
- Beside an hour or day feed the week's feed is fetched too, and its
  magnitude 6 and up that the shorter feed no longer lists are added,
  none twice. It is asked for every half hour, not at every fetch.
- When the week's feed cannot be had the last one stands, and with none
  the day's feed is shown as it came, with a line in the log.
- A week or month feed of the operator's choosing is fetched alone.
- 33 hours on, the great one is still in the picture and still one of
  the world's worst on the bar; eight days on it is gone.

The feeds are written here in the USGS's shape. Nothing touches the network.
"""

import json

from _check import check, finish

from sitrep import catalog, config
from sitrep.events import Store, world
from sitrep.fetch import FetchError
from sitrep.sources import usgs

T = 1797627600.0            # 2026-12-18 21:00 UTC
H = 3600.0
DAY = 86400.0


def quake(qid, mag, hours_ago, alert=None, place="somewhere"):
    return {"type": "Feature", "id": qid, "geometry": {"type": "Point", "coordinates": [145.0, 42.0, 30.0]},
            "properties": {"mag": mag, "place": place, "time": (T - hours_ago * H) * 1000.0, "alert": alert,
                           "title": "M %s - %s" % (mag, place), "url": "https://example.org/" + qid}}


def feed(*quakes):
    return json.dumps({"type": "FeatureCollection", "features": list(quakes)}).encode("utf-8")


# --- how long each is shown ---
evs = {e.id: e for e in usgs.parse(feed(quake("seven", 7.1, 8), quake("six", 6.2, 8), quake("five", 5.9, 8),
                                        quake("red", 5.4, 8, "red"), quake("orange", 5.4, 8, "orange"),
                                        quake("small", 3.0, 8)), T)}
struck = T - 8 * H
check("a magnitude 7 is shown for a week from when it struck, and one PAGER rates red",
      [evs[k].expires - struck for k in ("seven", "red")], [7 * DAY, 7 * DAY])
check("a magnitude 6 for two days, and one PAGER rates orange",
      [evs[k].expires - struck for k in ("six", "orange")], [2 * DAY, 2 * DAY])
check("the rest have no end of their own, and go by the display's day", [evs[k].expires for k in ("five", "small")],
      [None, None])

# --- the week's strong ones, beside the day's feed ---
DAY_URL, WEEK_URL = usgs.FEED % "2.5_day", usgs.FEED % usgs.WEEK
asked = []
answers = {DAY_URL: feed(quake("today", 4.0, 2), quake("six-today", 6.0, 3)),
           WEEK_URL: feed(quake("hokkaido", 7.1, 33, "yellow", "East of Hokkaido, Japan"), quake("six-today", 6.0, 3),
                          quake("old-five", 5.8, 60), quake("old-six", 6.4, 90))}
clock = [T]


def getter(url, headers=None, **kw):
    asked.append(url)
    got = answers[url]
    if isinstance(got, Exception):
        raise got
    return got


get = usgs.with_week(getter, clock=lambda: clock[0])
ids = lambda body: sorted(e.id for e in usgs.parse(body, clock[0]))     # noqa: E731
check("the day's feed comes with the week's magnitude 6 and up that it no longer lists, none twice, nothing smaller",
      (ids(get(DAY_URL)), asked), (["hokkaido", "old-six", "six-today", "today"], [DAY_URL, WEEK_URL]))
clock[0] = T + 600
del asked[:]
check("ten minutes on, the day's feed is asked again and the week's is not", (ids(get(DAY_URL)), asked),
      (["hokkaido", "old-six", "six-today", "today"], [DAY_URL]))
clock[0] = T + 1800
del asked[:]
answers[WEEK_URL] = FetchError("timed out")
check("half an hour on the week's is asked again; it fails, and the last one stands",
      (ids(get(DAY_URL)), asked), (["hokkaido", "old-six", "six-today", "today"], [DAY_URL, WEEK_URL]))
del asked[:]
fresh = usgs.with_week(getter, clock=lambda: clock[0])
check("a unit that has never had the week's feed shows the day's as it came",
      (ids(fresh(DAY_URL)), asked), (["six-today", "today"], [DAY_URL, WEEK_URL]))
answers[WEEK_URL] = b"<html>busy</html>"
check("  and the same when the week's is not a feed at all", ids(usgs.with_week(getter, clock=lambda: clock[0])(DAY_URL)),
      ["six-today", "today"])
answers[DAY_URL] = FetchError("no route")
try:
    get(DAY_URL)
    failed = None
except FetchError as e:
    failed = str(e)
check("the day's feed failing is a failed fetch, as it was", failed, "no route")

# --- built from the settings ---
answers[DAY_URL] = feed(quake("today", 4.0, 2))
answers[WEEK_URL] = feed(quake("hokkaido", 7.1, 33, "yellow", "East of Hokkaido, Japan"))
answers[usgs.FEED % "4.5_week"] = answers[WEEK_URL]
only = {"sources": {k: {"enabled": False} for k in ("tsunami", "nws", "swpc", "eonet", "gdacs", "volcano", "gvp")}}
store = Store((46.6, -94.3))
del asked[:]
src = catalog.build(config.parse(only), store, getter=getter, clock=lambda: T)[0]
src.poll(T)
check("the source for the day feed asks for both", (src.name, asked), ("usgs", [DAY_URL, WEEK_URL]))
snap = {e["key"]: e for e in store.snapshot(T)}
check("33 hours after it struck, the magnitude 7.1 is in the picture, extreme, one of the world's worst on the bar",
      [(e["title"], e["severity"], world(e), e["pin"]) for k, e in snap.items() if k == "usgs:hokkaido"],
      [("M 7.1 - East of Hokkaido, Japan", 4, True, "world")])
check("  six days after it struck it still is", [k for k in {e["key"] for e in store.snapshot(T + 4.5 * DAY)}],
      ["usgs:hokkaido"])
check("  and eight days after, it is gone", store.snapshot(T + 7 * DAY), [])
wide = dict(only)
wide["sources"] = dict(only["sources"], usgs={"feed": "4.5_week"})
del asked[:]
catalog.build(config.parse(wide), Store((46.6, -94.3)), getter=getter, clock=lambda: T)[0].poll(T)
check("a week feed of the operator's choosing is fetched alone", asked, [usgs.FEED % "4.5_week"])

finish()
