"""Each parser reads what its service really sends.

The payloads are the trimmed copies under sitrep/data/demo/, saved from
the live services on 2026-11-08, so a change in a parser is checked
against real data and the test never touches the network. Hand-made
records then prove the edges: a record a parser cannot use is skipped,
never raised, because one bad record must not empty a whole feed.
"""

import json
from email.utils import formatdate
from pathlib import Path

from _check import check, finish

from sitrep import demo, geo, timeparse
from sitrep.sources import eonet, nws, rss, swpc, usgs

NOW = demo.SAVED_AT


def load(name):
    return (demo.DIR / name).read_bytes()


# --- USGS ---
q = usgs.parse(load("usgs.json"), NOW)
check("USGS: every saved quake read", len(q), 25)
check("USGS: every quake placed", all(len(e.points) == 1 for e in q), True)
first = q[0]
check("USGS: first title", first.title, "M 2.6 - 35 km N of Sutton-Alpine, Alaska")
check("USGS: point is lat, lon", first.points[0], (62.088, -148.881))
check("USGS: time in seconds", int(first.time), 1794107416)
check("USGS: magnitude bands", [usgs.by_magnitude(m) for m in (None, 3.9, 4.0, 5.5, 6.1, 7.0)],
      [0, 0, 1, 2, 3, 4])
pager = json.dumps({"features": [{"id": "x", "properties": {"mag": 5.1, "time": 0, "alert": "red",
                                                           "title": "t"},
                                  "geometry": {"coordinates": [10, 20, 5]}},
                                 {"id": "bad", "properties": {}, "geometry": None}]})
got = usgs.parse(pager)
check("USGS: PAGER red raises an M5.1 to extreme", [e.severity for e in got], [4])
check("USGS: a broken record is skipped, not raised", len(got), 1)

# --- NWS ---
w = nws.parse(load("nws.json"), NOW)
check("NWS: every saved alert read", len(w), 37)
placed = [e for e in w if e.points]
check("NWS: polygon and county alerts placed, marine zones not", len(placed), 33)
keokuk = next(e for e in w if e.place == "Keokuk, IA")
check("NWS: Flood Warning is severe", (keokuk.title, keokuk.severity), ("Flood Warning", 3))
check("NWS: expiry read from ends", keokuk.expires, timeparse.iso("2026-11-08T23:25:00-06:00"))
frost = next(e for e in w if e.title == "Frost Advisory")
check("NWS: county alert placed at each county", len(frost.points) > 5, True)
check("NWS: and names its counties, by FIPS, for the map to shade",
      (len(frost.counties), len(frost.points)), (len(frost.points), len(frost.points)))
check("NWS: a polygon alert names none", keokuk.counties, [])
check("NWS: and brings its polygon for the map, as (lat, lon), its dot inside the box it draws",
      (len(keokuk.shape), len(keokuk.shape[0]) >= 3,
       min(p[0] for p in keokuk.shape[0]) <= keokuk.points[0][0] <= max(p[0] for p in keokuk.shape[0]),
       min(p[1] for p in keokuk.shape[0]) <= keokuk.points[0][1] <= max(p[1] for p in keokuk.shape[0])),
      (1, True, True, True))
check("NWS: a county alert brings no polygon", frost.shape, [])
check("NWS: a polygon with a corner at 0,0 or off the earth is not drawn",
      [geo.geometry_rings({"type": "Polygon", "coordinates": [r]}) for r in
       ([[0, 0], [1, 1], [1, 0], [0, 0]], [[-94, 46], [-94, 99], [-93, 46], [-94, 46]])], [[], []])
check("NWS: severity floor drops minor", any(e.severity < 2 for e in nws.parse(load("nws.json"), NOW,
                                                                               min_severity=2)), False)
marine = [e for e in nws.parse(load("nws.json"), NOW, unplaced_tier="regional") if not e.points]
check("NWS: unplaced alerts take the given tier", {e.tier_hint for e in marine}, {"regional"})
check("NWS: url names no area by default", nws.url(""),
      "https://api.weather.gov/alerts/active?status=actual")
check("NWS: url area is upper-cased and trimmed", nws.url(" mn, wi "),
      "https://api.weather.gov/alerts/active?status=actual&area=MN%2CWI")
cancel = json.dumps({"features": [{"properties": {"id": "c", "messageType": "Cancel",
                                                  "sent": "2026-11-08T00:00:00Z"}}]})
check("NWS: a cancellation is not shown", nws.parse(cancel), [])
# Real alerts with their text, 2026-12-08: the summary is the NWS's own line on what it is about.
real = nws.parse((Path(__file__).resolve().parent / "data" / "nws_alerts_text_2026-12-08.json").read_bytes(), NOW)
text = {(e.title, e.place.split(";")[0]): e.summary for e in real}
sps = next(e for e in real if e.title == "Special Weather Statement" and e.place.startswith("West Polk"))
check("NWS: Grand Forks's statement names Hubbard, Wadena and East Otter Tail's counties among its own",
      {"27057", "27159", "27111"} <= set(sps.counties), True)
check("NWS: each county once, though the NWS splits Polk in two zones",
      (len(sps.counties) == len(set(sps.counties)), sps.counties.count("27119")), (True, 1))
gf = next(v for k, v in text.items() if k == ("Special Weather Statement", "West Polk"))
check("NWS: a statement's summary is its headline, in sentence case, not the boilerplate",
      gf, "Light wintry mix may impact Wednesday morning commute")
check("NWS: no summary is the 'issued ... by NWS' boilerplate", any(" by NWS " in v for v in text.values()), False)
wind = next(v for k, v in text.items() if k[0] == "Wind Advisory")
check("NWS: an advisory whose headline only repeats it gives its WHAT",
      wind.startswith("Northeast winds 15 to 25 mph with gusts up to 40 mph expected."), True)
check("NWS: May the month only before a date", (nws.sentence_case("MIX MAY IMPACT"), nws.sentence_case("UNTIL MAY 3")),
      ("Mix may impact", "Until May 3"))

# The figure a map badge shows (Scott, 2026-12-09), from the same real alerts' words.
fig = {(e.title, e.place.split(";")[0]): e.figure for e in real}
check("NWS figure: a wind advisory's gusts, 'gusts up to 40 mph'",
      fig[("Wind Advisory", "Santa Clarita Valley")], {"what": "gust", "value": 40, "low": None})
check("NWS figure: the highest gust, 'isolated gusts to 60 mph' after 'gusts up to 50'",
      fig[("Wind Advisory", "Western Santa Monica Mountains Recreational Area")]["value"], 60)
check("NWS figure: a statement's 'gusts of up to 50 to 60 mph'",
      fig[("Special Weather Statement", "Lewiston Area")]["value"], 60)
check("NWS figure: a winter advisory's snow as its range, 'between 5 and 10 inches'",
      fig[("Winter Weather Advisory", "Upper Slopes of the Eastern Washington Cascades Crest")],
      {"what": "snow", "value": 10, "low": 5})
check("NWS figure: the larger of two ranges, 1 to 3 then 3 to 5 then 4 to 6 inches",
      fig[("Winter Weather Advisory", "Municipality of Skagway")], {"what": "snow", "value": 6, "low": 4})
check("NWS figure: Grand Forks's wintry mix gives no number, so none",
      fig[("Special Weather Statement", "West Polk")], None)


def fig_of(event, text, **params):
    return nws.figure({"event": event, "description": text, "parameters": params})


check("NWS figure: a wind chill below zero is negative",
      fig_of("Cold Weather Advisory", "* WHAT...Very cold wind chills. Wind chills as low as 35 below zero."),
      {"what": "chill", "value": -35, "low": None})
check("NWS figure: and one written with its sign",
      fig_of("Extreme Cold Warning", "Dangerously cold wind chills as low as -45 expected.")["value"], -45)
check("NWS figure: a frost advisory's low, 'temperatures as low as 33'",
      fig_of("Frost Advisory", "* WHAT...Temperatures as low as 33 will result in frost formation."),
      {"what": "low", "value": 33, "low": None})
check("NWS figure: 'in the middle 30s' is no number",
      fig_of("Cold Weather Advisory", "Cold conditions with low temperatures in the middle 30s."), None)
check("NWS figure: a heat index", fig_of("Heat Advisory", "* WHAT...Heat index values up to 108 expected.")["value"], 108)
check("NWS figure: numbers in words, 'two to five inches' of snow",
      fig_of("Winter Weather Advisory", "Additional snow accumulations of two to five inches."),
      {"what": "snow", "value": 5, "low": 2})
check("NWS figure: a word is not read inside another, 'often'",
      fig_of("Wind Advisory", "Gusts often strong near ridges."), None)
check("NWS figure: a thunderstorm's own field first, maxWindGust 60 MPH",
      fig_of("Severe Thunderstorm Warning", "Hail and 70 mph gusts.", maxWindGust=["60 MPH"], maxHailSize=["1.00"])["value"],
      60)
check("NWS figure: else its hail, maxHailSize 1.75",
      fig_of("Severe Thunderstorm Warning", "", maxHailSize=["1.75"]), {"what": "hail", "value": 1.75, "low": None})
check("NWS figure: knots are not mph", fig_of("Gale Warning", "West winds 25 to 35 kt with gusts up to 45 kt."), None)

# --- SWPC ---
kp = swpc.parse_kp(load("kp.json"), NOW)
check("SWPC: one Kp event", len(kp), 1)
check("SWPC: latest Kp 5 is G1", (kp[0].title, kp[0].severity), ("Kp 5: G1 geomagnetic storm", 1))
old_shape = json.dumps([["time_tag", "Kp", "a_running", "station_count"],
                        ["2026-11-08 00:00:00.000", "7.33", "80", "8"]])
check("SWPC: the older header-row shape reads too", swpc.parse_kp(old_shape)[0].severity, 3)
check("SWPC: G scale", [swpc.g_scale(k) for k in (None, 4.67, 5, 6.3, 9)], [0, 0, 1, 2, 5])
alerts = swpc.parse_alerts(load("swpc_alerts.json"), NOW)
check("SWPC: alerts from the last day only", len(alerts), 7)
check("SWPC: G1 alert title", alerts[0].title, "G1 Alert: Geomagnetic K-index of 5")
check("SWPC: not placed on the map", any(e.points for e in alerts + kp), False)

# --- EONET ---
eo = eonet.parse(load("eonet.json"), NOW)
check("EONET: every saved event read", len(eo), 12)
berg = next(e for e in eo if e.id == "EONET_2736")
check("EONET: placed at the latest observation, dated by it",
      berg.time > timeparse.iso("2026-01-01T00:00:00Z"), True)

# --- GDACS and plain feeds ---
g = rss.parse_gdacs(load("gdacs.xml"), NOW)
check("GDACS: green wildfires held back by default", len(g), 15)
check("GDACS: all of them with wildfires let in",
      len(rss.parse_gdacs(load("gdacs.xml"), NOW, wildfire_min_level=1)), 18)
check("GDACS: placed from geo:Point", g[0].points, [(7.3411, -36.9727)])
check("GDACS: alert level is severity", {e.severity for e in g} <= {1, 3, 4}, True)
# GDACS writes "Green earthquake (Magnitude ...)": down a list that read as
# though green were a kind of earthquake (Scott, 2026-12-30).
check("GDACS: the alert level's word is off the front of every title",
      [e.title for e in g if e.title.split()[0].lower() in ("green", "orange", "red")], [])
check("GDACS: and what is left starts as a sentence does",
      sorted({e.title.split(" in ")[0].split(" (")[0].split(" for ")[0] for e in g}),
      ["Drought is on going", "Earthquake", "Flood alert", "Notification"])
check("GDACS: the level is the event's color instead, GDACS's green here",
      {e.color for e in g}, {"#3fb950"})
check("GDACS: a title with no level word is left alone, and one whose word is another level's",
      (rss.gdacs_title("Drought is on going in Nepal", "Green"), rss.gdacs_title("Red flood alert in Peru", "Orange"),
       rss.gdacs_title("Orange flood alert in Peru", "Orange"), rss.gdacs_title("Green flood alert", "")),
      ("Drought is on going in Nepal", "Red flood alert in Peru", "Flood alert in Peru", "Green flood alert"))
check("GDACS: the detail card still says the level in words", g[0].details[0]["text"].startswith("Green: "), True)

ATOM = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:georss="http://www.georss.org/georss">
 <entry><title>Port of Duluth closes for ice</title>
  <link rel="alternate" href="https://example.org/a"/><id>tag:a</id>
  <updated>2026-11-07T12:00:00Z</updated><summary>&lt;p&gt;Shipping &amp;amp; rail&lt;/p&gt;</summary>
  <georss:point>46.78 -92.10</georss:point></entry>
 <entry><title></title><id>tag:empty</id></entry>
</feed>"""
a = rss.parse_feed(ATOM, NOW, name="logi", kind="logistics", tier="regional")
check("Atom: untitled entry skipped", len(a), 1)
check("Atom: georss point placed", a[0].points, [(46.78, -92.10)])
check("Atom: link, kind and HTML stripped", (a[0].url, a[0].kind, a[0].summary),
      ("https://example.org/a", "logistics", "Shipping & rail"))
RSS = b"""<rss><channel><item><title>Wire story</title><link>https://example.org/b</link>
 <pubDate>Sat, 07 Nov 2026 23:36:33 GMT</pubDate></item></channel></rss>"""
r = rss.parse_feed(RSS, NOW, name="wire")
check("RSS: no position, so the feed's tier", (r[0].points, r[0].tier_hint), ([], "global"))
check("RSS: pubDate read", r[0].time, timeparse.rfc822("Sat, 07 Nov 2026 23:36:33 GMT"))

# --- a station's feed, kept to its breaking news ---
# Made-up headlines in the shapes the stations' feeds use. The words are
# whole words, so "Fired coach" is not news to keep, and "breaking" is not
# a word of the list: a headline's "breaking" is more often a record.
STATION = [
    ("Pedestrian killed in hit-and-run north of Cass Lake", 1),
    ("Hwy 371 closed after semi rollover near Nisswa", 2),
    ("Crashes slow the morning drive on I-94", 3),
    ("Boil water advisory for Crosby after water main break", 4),
    ("Fired coach sues the school district", 5),
    ("Mayor at 24, breaking a 168-year record", 6),
    ("12 days of cookies: lemon thumbprints", 7),
    ("Firefighters called to a barn blaze in Pillager", 30),
    ("Wild beat Oilers in overtime", 40),
]
BODY = ("<rss><channel>" + "".join(
    "<item><title>%s</title><guid>g%d</guid><pubDate>%s</pubDate></item>"
    % (t, i, formatdate(NOW - h * 3600, usegmt=True)) for i, (t, h) in enumerate(STATION)) + "</channel></rss>").encode()
news = rss.parse_feed(BODY, NOW, name="tv", keep=rss.matcher(list(rss.BREAKING)))
check("breaking: the news kept, the rest left out", [e.title for e in news],
      [t for t, _ in STATION[:4]] + ["Firefighters called to a barn blaze in Pillager"])
news = rss.parse_feed(BODY, NOW, name="tv", keep=rss.matcher(list(rss.BREAKING)), max_age=12 * 3600)
check("breaking, up to 12 hours: the day-old fire left out too", len(news), 4)
check("each leaves the display when it is 12 hours old",
      [round((e.expires - e.time) / 3600) for e in news], [12, 12, 12, 12])
check("with no age, the display's own age rules", {e.expires for e in rss.parse_feed(BODY, NOW, name="tv")},
      {None})
check("the operator's words: a town, and a road with any ending",
      [e.title for e in rss.parse_feed(BODY, NOW, name="tv", keep=rss.matcher(["nisswa", "I-94"]))],
      [STATION[1][0], STATION[2][0]])
check("no words keep everything", (rss.matcher([]), len(rss.parse_feed(BODY, NOW, name="tv"))), (None, 9))
check("the filter comes before the limit",
      len(rss.parse_feed(BODY, NOW, name="tv", keep=rss.matcher(["wild"]), limit=1)), 1)
check("a word that cannot work is named",
      [bool(rss.word_error(w)) for w in ("fire", "Pequot Lakes", "flood*", "a*b", "x", "", "  ", 3)],
      [False, False, False, True, True, True, True, True])

# --- volcanoes ---
from sitrep.events import Store  # noqa: E402
from sitrep.sources import volcano  # noqa: E402

v = volcano.parse_hans(load("volcano.json"), NOW)
check("USGS volcanoes: both elevated volcanoes read", [e.title for e in v],
      ["Great Sitkin Volcano: Watch / Orange", "Kilauea Volcano: Advisory / Yellow"])
check("USGS volcanoes: WATCH/ORANGE moderate, ADVISORY/YELLOW minor", [e.severity for e in v], [2, 1])
check("USGS volcanoes: placed", v[0].points, [(52.0765, -176.1109)])
check("USGS volcanoes: the color raises the level",
      [volcano.parse_hans(json.dumps([{"vnum": "1", "alert_level": a, "color_code": c,
                                       "sent_date_cap": "2026-11-07T09:50:05-09:00",
                                       "latitude": 1, "longitude": 1}]))[0].severity
       for a, c in (("ADVISORY", "RED"), ("WARNING", "ORANGE"))], [3, 4])
check("USGS volcanoes: a raised level is a new event",
      v[0].id != v[0].id.replace("WATCH", "WARNING"), True)
check("USGS volcanoes: NORMAL/GREEN is not shown",
      volcano.parse_hans(json.dumps([{"vnum": "1", "alert_level": "NORMAL", "color_code": "GREEN",
                                      "sent_date_cap": "2026-11-07T09:50:05-09:00",
                                      "latitude": 1, "longitude": 1}])), [])
g = volcano.parse_gvp(load("gvp.xml"), NOW)
check("GVP: every saved report read, placed", (len(g), all(e.points for e in g)), (8, True))
check("GVP: new eruptive activity is moderate", (g[0].title, g[0].severity),
      ("Krakatau (Indonesia): New Eruptive Activity", 2))
fresh = Store()
fresh.replace("gvp", g, NOW)
check("GVP: a report 23 days old is not shown as current", fresh.snapshot(NOW), [])
check("GVP: and the source's count says none", fresh.count("gvp", NOW), 0)
check("GVP: within eight days of its report it is",
      len(fresh.snapshot(g[0].time + 7 * 86400)), 8)

# --- geography ---
check("county table loaded", len(geo.counties()), 3222)
check("SAME code to county point", geo.same_points(["019111"]), [geo.counties()["19111"][:2]])
check("a marine SAME code is skipped", geo.same_points(["073530"]), [])
check("0,0 refused", geo.valid_position(0, 0), False)
check("compass", [geo.compass(b) for b in (0, 44, 180, 350)], ["N", "NE", "S", "N"])

finish()
