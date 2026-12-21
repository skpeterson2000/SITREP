"""The Joint Typhoon Warning Center's storms: the typhoons of the western
Pacific and the cyclones of the Indian Ocean and the South Pacific, each
with its forecast track, its wind field and its danger swath.

Scott, 2026-12-20, of the one thing the Hurricane Center's feed left
listed as not done: "add the western Pacific and Indian Ocean storms".

Nothing was active that day, so this is proved on the Internet Archive's
copies of what JTWC published of four storms of 2026:

- its feed of 2026-10-28, a super typhoon and a cyclone on India's coast,
  with each one's data file and overlay (the demo's, sitrep/data/demo);
- its feed of 2026-09-27, a typhoon and four storms of the eastern
  Pacific, and the typhoon's data file (tests/data);
- a South Pacific cyclone's data file of 2026-04-06, and the feed of
  2026-12-20 itself, with no storm in it.

Proves:

- The feed's storms west of the date line and south of the equator are
  read, each with the addresses of its data file, its overlay and its
  warning's text; the eastern and central Pacific's, which are the
  Hurricane Center's, are not. A quiet feed is no storms and no error;
  what is not the feed is an error.
- A data file gives the warning's hour and its issue time, the storm's
  wind, pressure and movement, and each forecast position with its
  hours ahead, its wind and its wind radii, the numbers of the warning's
  own text. South latitudes are south. What JTWC says becomes of the
  storm at a point (extratropical, dissipating) is kept.
- A storm is one event at its center, named as JTWC names it, severity
  by its wind. Its forecast points say "typhoon" in the western Pacific
  and "tropical cyclone" elsewhere, with no category. Its wind field is
  drawn from the radii, a quarter circle each quarter. Its danger swath
  is JTWC's outline, thinned.
- A storm's files are fetched once a warning and not at every poll, and
  only from JTWC's own address over https. A data file that cannot be
  had leaves the storm out, an overlay the storm without its swath, and
  each is asked for again.
- A place inside the swath has the storm as its own.
- The demo has the two storms, on its own day.
- On the page the swath, the wind field and the track are drawn; a
  forecast point says what JTWC forecasts there and does not speak of a
  cone; the swath touched says what it is.
"""

import calendar
import json
import logging
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import catalog, config, demo, geo, places
from sitrep.events import Store
from sitrep.fetch import FetchError
from sitrep.sources import jtwc

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"
DEMO = ROOT / "sitrep" / "data" / "demo"
P = "https://www.metoc.navy.mil/jtwc/products/"
logging.disable(logging.CRITICAL)


def utc(*when):
    return float(calendar.timegm(when + (0,) * (9 - len(when))))


# --- the feed ---
feed = (DEMO / "jtwc.rss").read_bytes()
got = jtwc.listed(feed)
check("the feed of 2026-10-28: the cyclone and the typhoon, and not the eastern Pacific's storm",
      [(s["id"], s["kind"], s["num"], s["name"], s["warning"], s["final"]) for s in got],
      [("io0226", "Tropical Cyclone", "02B", "Arnab", "10", True), ("wp3026", "Super Typhoon", "30W", "In-fa", "20", False)])
check("  each with its data file, its overlay and its warning's text",
      [(s["tcw"], s["kmz"], s["url"]) for s in got],
      [(P + "io0226.tcw", P + "io0226.kmz", P + "io0226web.txt"), (P + "wp3026.tcw", P + "wp3026.kmz", P + "wp3026web.txt")])
sep = jtwc.listed((DATA / "jtwc_rss_2026-09-27.xml").read_bytes())
check("the feed of 2026-09-27: the typhoon, and none of the four the Hurricane Center has",
      [(s["id"], s["name"], s["warning"]) for s in sep], [("wp2526", "Surigae", "17")])
check("  each with its satellite fix bulletin, and the typhoon of September with its 3-hour update picture",
      [(x["fixes"], x["update"]) for x in got + sep],
      [(P + "io0226fix.txt", ""), (P + "wp3026fix.txt", ""), (P + "wp2526fix.txt", P + "wp25262709.gif")])
check("a quiet feed is no storms", jtwc.listed((DATA / "jtwc_rss_quiet_2026-12-20.xml").read_bytes()), [])
try:
    jtwc.listed(b"<html><body>Access denied</body></html>")
    check("what is not the feed is an error", "read", "refused")
except ValueError:
    check("what is not the feed is an error", "refused", "refused")
elsewhere = feed.replace(b"https://www.metoc.navy.mil/jtwc/products/wp3026.tcw", b"https://example.com/jtwc/products/wp3026.tcw")
check("a storm whose data file is at another address is not read",
      [s["id"] for s in jtwc.listed(elsewhere)], ["io0226"])
plain = feed.replace(b"https://www.metoc.navy.mil/jtwc/products/io0226.tcw", b"http://www.metoc.navy.mil/jtwc/products/io0226.tcw")
check("  nor one not over https", [s["id"] for s in jtwc.listed(plain)], ["wp3026"])

# --- a data file ---
w = jtwc.parse_tcw((DEMO / "jtwc_wp3026.tcw").read_bytes())
check("In-fa's warning 20: its position's hour and its issue, three hours on",
      (w["at"], w["issued"], w["num"], w["name"], w["warning"], w["kind"]),
      (utc(2026, 10, 28, 6), utc(2026, 10, 28, 9), "30W", "IN-FA", "20", "SUPER TYPHOON"))
check("  moving 280 degrees at 10 knots, 934 mb", (w["heading"], w["knots"], w["mb"]), (280, 10, 934))
check("  its position and eight forecast positions, by their hours",
      [p["h"] for p in w["points"]], [0, 12, 24, 36, 48, 60, 72, 96, 120])
check("  the position, wind and radii of the warning's own text, the widest first",
      (w["points"][0]["lat"], w["points"][0]["lon"], w["points"][0]["kt"], w["points"][0]["radii"]),
      (15.1, 158.9, 130, [{"kt": 34, "nm": [105, 80, 80, 90]}, {"kt": 50, "nm": [65, 55, 60, 60]},
                          {"kt": 64, "nm": [40, 40, 40, 40]}]))
check("  and at 24 hours", (w["points"][2]["lat"], w["points"][2]["lon"], w["points"][2]["kt"],
                           w["points"][2]["radii"][0]), (16.1, 153.2, 135, {"kt": 34, "nm": [130, 90, 80, 120]}))
a = jtwc.parse_tcw((DEMO / "jtwc_io0226.tcw").read_bytes())
check("Arnab: a quarter the wind does not reach is none, a wind it has not is left out",
      a["points"][0]["radii"], [{"kt": 34, "nm": [70, 65, 70, 0]}, {"kt": 50, "nm": [0, 40, 40, 0]}])
check("  what JTWC says becomes of it at each point",
      [(p["h"], p["kt"], p["note"].split(" AS ")[0]) for p in a["points"][1:]],
      [(12, 45, "DISSIPATING"), (24, 35, "DISSIPATING"), (36, 25, "DISSIPATED")])
check("  its pressure, from remarks that break the line before MB", a["mb"], 988)
v = jtwc.parse_tcw((DATA / "jtwc_sh3126.tcw").read_bytes())
check("a South Pacific cyclone: south is south", (v["num"], v["points"][0]["lat"], v["points"][0]["lon"],
                                                  v["points"][-1]["lat"], v["points"][-1]["h"]),
      ("31P", -16.5, 173.8, -32.0, 120))
check("  issued the same day", (v["at"], v["issued"]), (utc(2026, 4, 6, 12), utc(2026, 4, 6, 15)))
check("where a storm has been, under the remarks: In-fa's 27 positions six hours apart, each read once though"
      " written once for each wind, from 15 knots on the 21st to the one before the warning's own",
      (len(w["past"]), w["past"][0], w["past"][-1]),
      (27, [utc(2026, 10, 21, 12), 10.9, 166.5, 15, ""], [utc(2026, 10, 28, 0), 14.9, 159.9, 120, ""]))
check("  a southern storm's are south, and a file cut off before them has none",
      (v["past"][0], len(v["past"]), jtwc.parse_tcw((DATA / "jtwc_sh3126.tcw").read_text().split("\n//")[0])["past"]),
      ([utc(2026, 4, 2, 12), -7.7, 176.6, 15, ""], 16, []))
late = (DATA / "jtwc_sh3126.tcw").read_text().replace("PGTW 061500", "PGTW 010300").replace("2026040612 31P", "2026043118 31P")
late = late.replace("2026043118", "2026043018")
check("a warning issued after midnight on the first is next month's",
      jtwc.parse_tcw(late)["issued"], utc(2026, 5, 1, 3))
try:
    jtwc.parse_tcw("WTPN21 PGTW 270200\nSUBJ/TROPICAL CYCLONE FORMATION ALERT//\n")
    check("a file with no warning in it is an error", "read", "refused")
except ValueError:
    check("a file with no warning in it is an error", "refused", "refused")

# --- a satellite fix bulletin ---
check("a fix bulletin: the storm's number, the picture's day and hour, where it put the center, and the satellite",
      [jtwc.parse_fix((d / n).read_bytes()) for d, n in ((DEMO, "jtwc_wp3026fix.txt"), (DATA, "jtwc_sh3126fix.txt"))],
      [{"num": "30W", "day": 28, "hour": 8, "minute": 30, "lat": 15.21, "lon": 158.38, "by": "GK2A"},
       {"num": "31P", "day": 6, "hour": 14, "minute": 30, "lat": -16.9, "lon": 174.09, "by": "HMWRI9"}])
try:
    jtwc.parse_fix("TPPN11 PGTW 280851\nA. SUPER TYPHOON 30W (IN-FA)\nB. 28/0830Z\nC. N/A\n")
    check("one with no position in it is an error", "read", "refused")
except ValueError:
    check("one with no position in it is an error", "refused", "refused")
check("a day and hour with no month is the one nearest the warning's: the 1st after the 30th is next month's, the"
      " 31st after the 2nd last month's, and across New Year",
      [jtwc._near(utc(*a), *b) for a, b in (((2026, 9, 30, 18), (1, 2, 30)), ((2026, 11, 2, 0), (31, 21, 0)),
                                             ((2026, 12, 31, 18), (1, 0, 30)), ((2026, 3, 1, 0), (31, 0, 0)))],
      [utc(2026, 10, 1, 2, 30), utc(2026, 10, 31, 21), utc(2027, 1, 1, 0, 30), utc(2026, 3, 31)])


def one(sid, tcw, **more):
    """A storm as with_files hands it to parse, from its data file."""
    return jtwc.parse(json.dumps({"storms": [dict({"id": sid, "data": tcw}, **more)]}).encode(), utc(2026, 9, 27, 18))


surigae = (DATA / "jtwc_wp2526.tcw").read_text()
sfix = (DATA / "jtwc_wp2526fix.txt").read_text()
ev = one("wp2526", surigae, fix=sfix)[0]
check("a storm's newest fix goes with it: Surigae's of 17:30 UTC, five and a half hours after its warning's position",
      (ev.track["fix"], ev.points), ({"lat": 26.31, "lon": 129.94, "t": utc(2026, 9, 27, 17, 30), "by": "GK2A"}, [(25.9, 129.1)]))
det = {d["label"]: d.get("text", d.get("time")) for d in ev.details}
check("  the storm stays at its warning's position, and the card gives the fix, its hour, and what it is",
      (det["Satellite fix"], det["Fix as of"]),
      ("26.3 N, 129.9 E, from GK2A. " + jtwc.FIX_CAVEAT, utc(2026, 9, 27, 17, 30)))
check("a fix no newer than the warning's position, one of another storm, one far from it, and a bulletin that is"
      " not one are none",
      [one("wp2526", surigae, fix=f)[0].track.get("fix") for f in (
          sfix.replace("B. 27/1730Z", "B. 27/1130Z"), sfix.replace("25W", "26W"), sfix.replace("C. 26.31N", "C. 36.31N"),
          "Service unavailable")], [None] * 4)
ev = one("wp2526", surigae, update=P + "wp25262715.gif")[0]
check("JTWC's 3-hour update, a picture, is said on the card with its hour and linked, and not read",
      [d for d in ev.details if d["label"] in ("Position update", "Update as of")],
      [{"label": "Position update", "text": "JTWC's 3-hour position update, a picture", "url": P + "wp25262715.gif"},
       {"label": "Update as of", "time": utc(2026, 9, 27, 15)}])
check("  one older than the warning's position, or at another address, is not",
      [[d for d in one("wp2526", surigae, update=u)[0].details if d["label"] == "Position update"]
       for u in (P + "wp25262709.gif", "https://example.com/jtwc/products/wp25262715.gif")], [[], []])

# --- the storms as events, and what is fetched for them ---
asked, broken = [], set()
ticks = [0.0]


def getter(url, headers=None, **kw):
    asked.append(url)
    if url in broken:
        raise FetchError("no answer")
    if url == jtwc.URL:
        return feed
    name = url.rsplit("/", 1)[1]
    return (DEMO / ("jtwc_" + name)).read_bytes()


NOW = utc(2026, 10, 28, 10)
get = jtwc.with_files(getter, clock=lambda: ticks[0])
evs = jtwc.parse(get(jtwc.URL), NOW)
check("the feed, and each storm's three files, are fetched", asked,
      [jtwc.URL, P + "io0226.tcw", P + "io0226.kmz", P + "io0226fix.txt", P + "wp3026.tcw", P + "wp3026.kmz",
       P + "wp3026fix.txt"])
check("each has its fix of 08:30 UTC", [e.track["fix"]["t"] for e in evs], [utc(2026, 10, 28, 8, 30)] * 2)
check("each storm is one event, named as JTWC names it, severity by its wind",
      [(e.id, e.source, e.kind, e.title, e.severity, e.points, e.time) for e in evs],
      [("io0226", "jtwc", "weather", "Tropical Cyclone Arnab", 3, [(16.4, 81.8)], utc(2026, 10, 28, 9)),
       ("wp3026", "jtwc", "weather", "Super Typhoon In-fa", 4, [(15.1, 158.9)], utc(2026, 10, 28, 9))])
arnab, infa = evs
check("  its wind, the way it moves and its pressure", infa.summary,
      "Maximum sustained winds 150 mph (240 km/h), moving west, minimum pressure 934 mb.")
check("  a final warning says so", arnab.summary,
      "Maximum sustained winds 65 mph (100 km/h), moving northeast, minimum pressure 988 mb. JTWC's final warning on it.")
check("  it links to the warning's text and shows its wind", (infa.url, infa.figure),
      (P + "wp3026web.txt", {"what": "wind", "value": 150, "kt": 130}))
check("  it is kept half a day past the fetch", infa.expires, NOW + 12 * 3600)
det = {d["label"]: d.get("text", d.get("time")) for d in infa.details}
check("its past track for the page: each position with JTWC's name for that wind, none hollow",
      (len(infa.track["past"]), infa.track["past"][0], infa.track["past"][-1], len(arnab.track["past"])),
      (27, {"lat": 10.9, "lon": 166.5, "t": utc(2026, 10, 21, 12), "kt": 15, "says": "tropical depression", "post": False},
       {"lat": 14.9, "lon": 159.9, "t": utc(2026, 10, 28, 0), "kt": 120, "says": "typhoon", "post": False}, 26))
check("  the card says since when, and that the positions are working ones",
      (det["Followed since"], det["Past track"]), (utc(2026, 10, 21, 12), jtwc.PAST_CAVEAT))
check("its card: what it is, where, how it moves, whose it is",
      (det["Kind"], det["Winds"], det["Center"], det["Position as of"], det["Basin"], det["Warning"], det["Issued"],
       det["Moving"]),
      ("Super Typhoon", "Highest sustained, 150 mph (240 km/h, 130 knots)", "15.1 N, 158.9 E", utc(2026, 10, 28, 6),
       "Western North Pacific", "20", utc(2026, 10, 28, 9), "Toward the west, 280 degrees, at 10 knots (12 mph, 19 km/h)"))
check("  its wind field in words, and that the radii are over open water", det["Wind field"],
      "Hurricane-force winds out to 45 miles (75 km) from the center, tropical-storm-force winds out to 120 miles "
      "(195 km) from the center. Each is the farthest that wind reaches in each quarter of the storm, at the hour "
      "of the warning's position: not every place inside has it. JTWC gives its wind radii over open water only.")
check("  each forecast point, in JTWC's words and with no category", (det["In 12 hours"], det["In 120 hours"]),
      ("15.5 N, 156.3 E: super typhoon, 155 mph (250 km/h, 135 knots); hurricane-force winds out to 45 miles (75 km), "
       "tropical-storm-force winds out to 125 miles (205 km)",
       "22.0 N, 138.1 E: typhoon, 120 mph (195 km/h, 105 knots); hurricane-force winds out to 45 miles (75 km), "
       "tropical-storm-force winds out to 140 miles (220 km)"))
check("  the swath for what it is, and JTWC for what it is", (det["Danger swath"], det["From"]),
      (jtwc.SWATH_CAVEAT, "Joint Typhoon Warning Center, the US Navy's and Air Force's. The warnings for a country's "
       "own coast are its weather service's."))
adet = {d["label"]: d.get("text") for d in arnab.details}
check("a cyclone's points say tropical cyclone, and what becomes of it",
      (adet["Basin"], adet["Warning"], adet["In 12 hours"], adet["In 36 hours"]),
      ("Bay of Bengal", "10, JTWC's final on this storm",
       "17.8 N, 81.9 E: tropical cyclone, dissipating, 50 mph (85 km/h, 45 knots); tropical-storm-force winds out to "
       "65 miles (100 km)", "21.9 N, 81.6 E: dissipated, 30 mph (45 km/h, 25 knots)"))

tr = infa.track
check("the track: eight points ahead, each with its time, wind, letter and name",
      [(p["h"], p["t"] - utc(2026, 10, 28, 6), p["kt"], p["letter"], p["says"]) for p in tr["points"]][:2] + [
          (tr["points"][-1]["h"], tr["points"][-1]["letter"], tr["points"][-1]["says"], len(tr["points"]))],
      [(12, 12 * 3600.0, 135, "T", "super typhoon"), (24, 24 * 3600.0, 135, "T", "super typhoon"), (120, "T", "typhoon", 8)])
check("  and its forecast radii", tr["points"][0]["radii"][0], {"kt": 34, "nm": [110, 90, 80, 100]})
check("  no cone, surge or warnings: JTWC has none", (tr["cone"], tr["surge"], tr["warn"], tr["flood"]), ([], [], [], []))
check("the wind field: 34, 50 and 64 knots, by their farthest reach", [(x["kt"], x["nm"]) for x in tr["wind"]],
      [(34, 105), (50, 65), (64, 40)])
ring = tr["wind"][0]["ring"]
far = [round(geo.distance_km(15.1, 158.9, a, b) / 1.852) for a, b in ring]
bear = [geo.bearing_deg(15.1, 158.9, a, b) % 360 for a, b in ring]
check("  its outline a quarter circle each quarter: 105 nm northeast, 80 southeast and southwest, 90 northwest",
      [sorted({d for d, b in zip(far, bear) if q * 90 + 3 < b < q * 90 + 87}) for q in range(4)], [[105], [80], [80], [90]])
check("  the storm's center is inside it", geo.inside(15.1, 158.9, [ring]), True)
check("  a quarter with no wind goes to the center", (16.4, 81.8) in arnab.track["wind"][0]["ring"], True)
sw = tr["swath"]
check("the danger swath: JTWC's one outline, thinned from 832 corners, closed",
      (len(sw), 100 < len(sw[0]) <= 400, sw[0][0] == sw[0][-1]), (1, True, True))
check("  it holds the center and every forecast point",
      all(geo.inside(p["lat"], p["lon"], sw) for p in tr["points"]) and geo.inside(15.1, 158.9, sw), True)
check("  and Saipan, three degrees south of the track, but not Guam, five south, nor Tokyo",
      (geo.inside(15.19, 145.75, sw), geo.inside(13.45, 144.79, sw), geo.inside(35.68, 139.69, sw)), (True, False, False))
check("a place inside the swath has the storm as its own",
      (geo.inside(15.19, 145.75, places.storm_rings(tr)), geo.inside(35.68, 139.69, places.storm_rings(tr))), (True, False))

del asked[:]
again = jtwc.parse(get(jtwc.URL), NOW + 600)
check("while the warnings stand only the feed is fetched", (asked, [e.track == o.track for e, o in zip(again, evs)]),
      ([jtwc.URL], [True, True]))
ticks[0] = jtwc.FIX_EVERY_S - 1
del asked[:]
get(jtwc.URL)
quiet = list(asked)
ticks[0] = jtwc.FIX_EVERY_S
del asked[:]
get(jtwc.URL)
check("the fix bulletins are asked for again half an hour on, and not before",
      (quiet, asked), ([jtwc.URL], [jtwc.URL, P + "io0226fix.txt", P + "wp3026fix.txt"]))
ticks[0] = 2 * jtwc.FIX_EVERY_S
broken.add(P + "wp3026fix.txt")
kept = jtwc.parse(get(jtwc.URL), NOW)
broken.clear()
check("  one that cannot be had leaves the storm with its last fix", kept[1].track["fix"], evs[1].track["fix"])
newer = feed.replace(b"(In-fa) Warning #20", b"(In-fa) Warning #21")
del asked[:]
feed, old = newer, feed
jtwc.parse(get(jtwc.URL), NOW + 6 * 3600)
check("a newer warning's files are fetched, and only that storm's",
      asked, [jtwc.URL, P + "wp3026.tcw", P + "wp3026.kmz", P + "wp3026fix.txt"])
feed = old

get = jtwc.with_files(getter)
broken.add(P + "wp3026.kmz")
evs = jtwc.parse(get(jtwc.URL), NOW)
check("an overlay that cannot be had leaves the storm without its swath",
      [(e.title, len(e.track["swath"]), len(e.track["points"])) for e in evs],
      [("Tropical Cyclone Arnab", 1, 3), ("Super Typhoon In-fa", 0, 8)])
check("  and its card does not speak of one", [d for d in evs[1].details if d["label"] == "Danger swath"], [])
broken.clear()
del asked[:]
evs = jtwc.parse(get(jtwc.URL), NOW)
check("  it is asked for again at the next fetch", (asked, len(evs[1].track["swath"])), ([jtwc.URL, P + "wp3026.kmz"], 1))
get = jtwc.with_files(getter)
broken.add(P + "wp3026.tcw")
check("a data file that cannot be had leaves the storm out, and the other in",
      [e.title for e in jtwc.parse(get(jtwc.URL), NOW)], ["Tropical Cyclone Arnab"])
broken.clear()
check("  until it can", [e.title for e in jtwc.parse(get(jtwc.URL), NOW)], ["Tropical Cyclone Arnab", "Super Typhoon In-fa"])
feed, old = (DATA / "jtwc_rss_quiet_2026-12-20.xml").read_bytes(), feed
del asked[:]
check("a quiet feed: nothing on the map and nothing else fetched", (jtwc.parse(get(jtwc.URL), NOW), asked), ([], [jtwc.URL]))
feed = b"<html>Service unavailable</html>"
try:
    jtwc.parse(get(jtwc.URL), NOW)
    check("an answer that is not the feed is an error, so the storms it had are kept", "read", "refused")
except ValueError:
    check("an answer that is not the feed is an error, so the storms it had are kept", "refused", "refused")
feed = old

# --- in the catalog and the demo ---
clock = demo.Clock()
st = Store(station=demo.STATION)
src = [s for s in catalog.build(config.load(None), st, getter=demo.getter, clock=clock) if s.name == "jtwc"]
check("the catalog has the feed, on the weather's chip, every ten minutes",
      [(s.label, s.url, s.interval, s.group) for s in src], [("Typhoons", jtwc.URL, 600, "weather")])
src[0].poll()
rows = [e for e in st.snapshot(clock()) if e["source"] == "jtwc"]
hour = (demo.SAVED_AT // 3600 - 2) * 3600
check("the demo has both storms, issued two hours before its clock's hour, each with a track",
      sorted((e["title"], e["time"], e["tier"], len(e["track"]["points"]), len(e["track"]["swath"])) for e in rows),
      [("Super Typhoon In-fa", hour, "global", 8, 1), ("Tropical Cyclone Arnab", hour, "global", 3, 1)])
check("  its satellite fix moved to the demo's day too: half an hour before the warning was issued",
      [e["track"]["fix"]["t"] for e in rows], [hour - 1800] * 2)
check("  its past positions moved to the demo's day too: the last six hours before the warning's own",
      [e["track"]["past"][-1]["t"] for e in rows], [hour - 3 * 3600 - 6 * 3600] * 2)
check("  its forecast points counted from the demo's day",
      [e["track"]["points"][0]["t"] for e in rows], [hour - 3 * 3600 + 12 * 3600] * 2)
cfg = config.load(None)
cfg["sources"]["jtwc"]["enabled"] = False
check("switched off, it is not built", [s.name for s in catalog.build(cfg, Store(), getter=demo.getter) if s.name == "jtwc"], [])
guam = Store(station=(15.19, 145.75))
jsrc = [s for s in catalog.build(config.load(None), guam, getter=demo.getter, clock=clock) if s.name == "jtwc"][0]
jsrc.poll()
check("a unit on Saipan, 1,400 km from the center and inside the swath, has the typhoon as its own",
      sorted((e["title"], e["tier"]) for e in guam.snapshot(clock()) if e["source"] == "jtwc"),
      [("Super Typhoon In-fa", "local"), ("Tropical Cyclone Arnab", "global")])

# --- the page ---
TMP = Path(tempfile.mkdtemp(prefix="sitrep-jtwc-test-"))
conf = TMP / "sitrep.toml"
conf.write_text("")
port = _browser._free_port()
proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", "--demo-town", "Des Moines, IA",
                         "--port", str(port), "--config", str(conf)], cwd=str(ROOT),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d/" % port
for _ in range(100):
    try:
        urllib.request.urlopen(base + "api/events", timeout=1).read()
        break
    except OSError:
        time.sleep(0.2)

PAGE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 50000);
  await until(() => picture && settings && picture.events.filter(e => e.source === "jtwc").length === 2, 30000);
  tier = "all"; drawMarkers();
  const ty = picture.events.find(e => e.title === "Super Typhoon In-fa");
  const cy = picture.events.find(e => e.title === "Tropical Cyclone Arnab");
  await until(() => tracks.has(ty.key) && tracks.has(cy.key));
  const parts = (ev) => { const n = { swath: 0, wind: 0, line: 0, past: 0, points: [] }; tracks.get(ev.key).eachLayer(l => {
    if (l.options.sitrepSwath) n.swath++;
    else if (l.options.sitrepPast) { if (l.options.sitrepPast === "dot") n.past++; }
    else if (l.options.sitrepFix) n.fix = (n.fix || 0) + 1;
    else if (l instanceof L.Marker) n.points.push(l.getElement().textContent);
    else if (l instanceof L.Polygon) n.wind++;
    else if (l instanceof L.Polyline) n.line++; }); return n; };
  out.typhoon = parts(ty); out.cyclone = parts(cy);
  const g = tracks.get(ty.key);
  map.fitBounds(g.getBounds(), { animate: false }); await nap(600);
  const dots = g.getLayers().filter(l => l instanceof L.Marker);
  out.title = dots[0].getElement().querySelector("span").title;
  dots[1].openPopup(); await nap(600);
  out.popup = document.querySelector(".leaflet-popup-content").innerText;
  out.field = map._layers ? Object.values(map._layers).filter(l => l.options && l.options.sitrepRadii).map(l => l.options.sitrepRadii) : [];
  map.closePopup(); await nap(300);
  out.cleared = Object.values(map._layers).filter(l => l.options && l.options.sitrepRadii).length;
  const pd = g.getLayers().filter(l => l.options.sitrepPast === "dot");
  out.was = pastPopup(ty, ty.track.past[ty.track.past.length - 1]).textContent;
  out.outside = g.getBounds().contains(pd[0].getLatLng());
  out.fix = fixPopup(ty, ty.track.fix).textContent;
  out.fixIn = g.getBounds().contains([ty.track.fix.lat, ty.track.fix.lon]);
  detailDraw(ty, [{ label: "Position update", text: "JTWC's picture", url: "https://www.metoc.navy.mil/jtwc/products/wp30262809.gif" },
                  { label: "Bad", text: "no link", url: "javascript:alert(1)" }]);
  out.links = [...document.querySelectorAll(".d-row a")].map(a => [a.textContent, a.href, a.rel]);
  detailClose();
  const sw = g.getLayers().find(l => l.options.sitrepSwath);
  sw.openPopup(); await nap(600);
  out.swath = document.querySelector(".leaflet-popup-content").innerText;
  map.closePopup();
  const c = tracks.get(cy.key).getLayers().filter(l => l instanceof L.Marker);
  c[2].openPopup(); await nap(600);
  out.gone = document.querySelector(".leaflet-popup-content").innerText;
  out.post = c[2].getElement().querySelector("span").className;
  map.closePopup();
  tier = "local"; drawMarkers(); await nap(300);
  out.hidden = tracks.size;
  resolve(JSON.stringify(out));
})
"""
try:
    got = json.loads(_browser.evaluate(base, PAGE) or "{}")
finally:
    proc.terminate()
    proc.wait(timeout=10)

check("the page ran to its end", got.get("unfinished"), None)
check("the typhoon is drawn: its swath, three winds, its track, its past positions and eight points, each a T",
      got.get("typhoon"), {"swath": 1, "wind": 3, "line": 2, "past": 27, "points": ["T"] * 8, "fix": 1})
check("the cyclone: its swath, two winds, its track, two points a C and the last a D",
      got.get("cyclone"), {"swath": 1, "wind": 2, "line": 2, "past": 26, "points": ["C", "C", "D"], "fix": 1})
was = got.get("was") or ""
check("where each has been is drawn, a dot each six hours (27 and 26, counted above); one touched says when, its"
      " wind and JTWC's name for it",
      [x in was for x in ("Super Typhoon In-fa", "Was here ", "140 mph, typhoon", "working positions")], [True] * 4)
check("  and the detail card's view of the storm is still its forecast", got.get("outside"), False)
fx = got.get("fix") or ""
check("the satellite fix is a ring ahead of the marker on a dashed line (the second line, counted above); touched,"
      " it says its hour, where, the satellite, and that it is not the warning's position",
      ([x in fx for x in ("Super Typhoon In-fa", "Satellite fix, ", "15.2 N, 158.4 E, from GK2A", "raw fix")],
       got.get("fixIn")), ([True] * 4, True))
check("a card row with an https address is a link to it, and one with any other is plain text",
      got.get("links"), [["JTWC's picture", "https://www.metoc.navy.mil/jtwc/products/wp30262809.gif", "noopener"]])
check("a forecast point's tip says what JTWC forecasts there", got.get("title"), "In 12 hours: 155 mph, super typhoon")
pop = got.get("popup") or ""
check("touched, it gives its hours, its wind and name, and its winds' reach",
      [s in pop for s in ("Super Typhoon In-fa", "Forecast, 24 hours ahead", "155 mph, super typhoon",
                          "Winds of 74 mph or more out to 60 miles, 58 mph or more out to 80 miles, "
                          "39 mph or more out to 150 miles", "The center's forecast position.")], [True] * 5)
check("  and says nothing of a cone, which JTWC has not", ("cone" in pop.lower(), "category" in pop.lower()), (False, False))
check("  its forecast wind field is drawn round it while it is open, and goes when it shuts",
      (got.get("field"), got.get("cleared")), ([34, 50, 64], 0))
check("the swath touched says what it is",
      [s in (got.get("swath") or "") for s in ("Super Typhoon In-fa", "JTWC's danger swath",
                                               "winds of tropical-storm force could be found", "past track errors")], [True] * 4)
check("a point where the storm is forecast gone says so, and is drawn hollow",
      ("30 mph, dissipated" in (got.get("gone") or ""), "post" in (got.get("post") or "")), (True, True))
check("on a tab the storms are not on, nothing of them is drawn", got.get("hidden"), 0)
finish()
