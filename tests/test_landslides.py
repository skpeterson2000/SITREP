"""Deadly landslides, from the world's headlines (sitrep/sources/landslides.py).

No agency's feed reports a landslide within days; the news does, a
hundred headlines for one event. What is proved here:

- The headlines are folded into one event a country, at the middle of
  it, with the deaths two headlines agree on, and said to be "by the
  headlines".
- What is not an event: "a landslide victory", a slide with nobody hurt,
  one in a place whose country the headline leaves out, an old one in the
  news again, one outlet alone with no figure, and one alone with a
  great or a running toll (an old story that Google dates anew).
- The severity follows the deaths, and 100 dead is one of the world's
  worst on the bar.
- The source is off until switched on, shares the bar's chip with GDACS,
  and Settings can switch it.

The feed below is written for the test in the shape Google News sends
(title with " - Outlet", a source element, a pubDate). Its headlines are
after those of 2026-12-18, under outlets that do not exist. Nothing here
touches the network.
"""

import calendar
import time
from xml.sax.saxutils import escape

from _check import check, finish

from sitrep import catalog, config, settings
from sitrep.events import Store, world
from sitrep.fetch import FetchError
from sitrep.sources import landslides

T = calendar.timegm((2026, 12, 18, 20, 0, 0))
DAY = "Fri, 18 Dec 2026 %02d:%02d:00 GMT"


def feed(rows):
    """rows of (hour, minute, headline, outlet); an outlet of "" leaves the
    source element out, as a feed with the outlet in the title alone."""
    items = []
    for hour, minute, title, outlet in rows:
        named = outlet or "The Plain Wire"
        items.append("<item><title>%s - %s</title><link>https://news.example/%d%d</link>"
                     "<pubDate>%s</pubDate>%s</item>"
                     % (escape(title), escape(named), hour, minute, DAY % (hour, minute),
                        '<source url="https://x.example">%s</source>' % escape(named) if outlet else ""))
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>search</title>%s'
            "</channel></rss>" % "".join(items)).encode("utf-8")


ROWS = [
    (17, 1, "At least 21 killed by mudslide in Peruvian Andes", "Harbor Post"),
    (16, 0, "Death toll rises to 21 in Peru's Andes landslide", "North Wire"),
    (10, 0, "Landslide in Peru's Andes kills at least 19, more than a dozen still missing", "Ridge News"),
    (9, 30, "At least 19 people killed after mudslide in Peruvian Andes", "Valley Sun"),
    (7, 14, "Peru landslide kills at least 13 after heavy rain", "Harbor Post"),
    (6, 31, "Landslide in Peru leaves at least ten people dead", ""),
    (4, 21, "Peru landslide kills at least 19; over 300 police deployed for rescue", "Coast Herald"),
    (8, 0, "Rescue teams search for survivors after deadly landslide in Peru", "Lake Ledger"),
    (15, 0, "Peru mudslide toll could reach 40, mayor fears", "One Voice Daily"),
    # other countries, one outlet each
    (5, 0, "Five people killed, 15 missing in Myanmar jade mine landslide", "Delta Times"),
    (3, 0, "5 children killed as heavy rains in Ecuador unleash landslide and floods", "Valley Sun"),
    (2, 0, "Maldives president conveys condolences over flood, landslide deaths in Bangladesh", "Delta Times"),
    # not events
    (19, 0, "Racing driver crushes his rivals in landslide victory", "Pit Lane"),
    (18, 0, "Governor wins Georgia in a landslide, opponent's bill killed", "Statehouse Wire"),
    (6, 12, "Senate overrides veto in historic landslide", "Statehouse Wire"),
    (4, 27, "County landslide hinders search for missing elderly woman", "Sound Reporter"),
    (11, 0, "Nepal confirms 4,627 people dead or missing from August mudslide", "Summit Daily"),
    (11, 5, "Nepal announces that the mudslide disaster in August has caused 4,627 deaths", "Hill Wire"),
    (12, 0, "Council pleads guilty to charges over fatal New Zealand landslide", "South News"),
    (13, 0, "3 family members killed in Cebu City landslide amid heavy rains", "Island Wire"),
    (14, 0, "Landslide kills 3 in New Mexico canyon", "Mesa Sun"),
    (12, 30, "Mudslide closes the highway in Colombia, no one hurt", "Ridge News"),
    (11, 42, "Why mountains get so much rain", "Sky Channel"),
]
evs = landslides.parse(feed(ROWS), now=T)
by = {e.id: e for e in evs}

# --- one event a country ---
check("the headlines make three events, the worst first: Peru, then the two with five dead, the newer first",
      [e.id for e in evs], ["landslide-PER", "landslide-MMR", "landslide-ECU"])
peru = by["landslide-PER"]
check("Peru's nine headlines are one event, a disaster, with the deaths in its name",
      (peru.title, peru.kind, peru.source, peru.place), ("Landslide in Peru: 21 dead", "disaster", "landslides", "Peru"))
check("  the deaths are the highest figure two headlines agree on, not the 40 one fears: severe",
      peru.severity, 3)
check("  it stands at the middle of its country", peru.points, [(-9.19, -75.015)])
check("  its time is the first report's, 04:21 UTC", int(peru.time), calendar.timegm((2026, 12, 18, 4, 21, 0)))
check("  its line says whose figure it is, and gives the latest headline with its outlet",
      peru.summary, "By the headlines: 9 headlines from 8 outlets. "
                    "Latest: At least 21 killed by mudslide in Peruvian Andes (Harbor Post).")
check("  it is shown for the search's three days from its latest headline, not dropped a day after its first",
      peru.expires, calendar.timegm((2026, 12, 21, 17, 1, 0)))
check("  its link is the latest headline's", peru.url, "https://news.example/171")
rows = [(d["label"], d.get("text", d.get("time"))) for d in peru.details]
check("the detail card: the deaths by the headlines, the reports, first and latest",
      rows[:4], [("Deaths", "21, by the headlines"), ("Reports", "9 headlines from 8 outlets"),
                 ("First reported", float(calendar.timegm((2026, 12, 18, 4, 21, 0)))),
                 ("Latest", float(calendar.timegm((2026, 12, 18, 17, 1, 0))))])
check("  five of the headlines, the newest first, each with its outlet",
      [t for label, t in rows if label == "Headline"],
      ["At least 21 killed by mudslide in Peruvian Andes (Harbor Post)",
       "Death toll rises to 21 in Peru's Andes landslide (North Wire)",
       "Peru mudslide toll could reach 40, mayor fears (One Voice Daily)",
       "Landslide in Peru's Andes kills at least 19, more than a dozen still missing (Ridge News)",
       "At least 19 people killed after mudslide in Peruvian Andes (Valley Sun)"])
check("  and that it is shown at the middle of the country, and where the headlines are from",
      rows[-2:], [("Where", "Shown at the middle of Peru: the headlines give no position"),
                  ("From", "Google News, the last three days' headlines")])
check("an outlet named in the headline alone is read from it, and taken off the headline",
      [(t, o) for t, o, _, _ in landslides.headlines(feed(ROWS)) if "ten people" in t],
      [("Landslide in Peru leaves at least ten people dead", "The Plain Wire")])
check("one outlet with a figure is an event: Myanmar's five, in words, moderate",
      (by["landslide-MMR"].title, by["landslide-MMR"].severity, by["landslide-MMR"].summary[:44]),
      ("Landslide in Myanmar: 5 dead", 2, "By the headlines: 1 headline from 1 outlet. "))
check("  and Ecuador's five children", by["landslide-ECU"].title, "Landslide in Ecuador: 5 dead")

# --- what is not an event ---
check("one outlet with no figure is not: Bangladesh's deaths, uncounted", "landslide-BGD" in by, False)
check("  though the country is read as the one after \"in\", not the president's",
      landslides.country("Maldives president conveys condolences over flood, landslide deaths in Bangladesh"), "BGD")
check("a landslide victory, a veto, a bill killed in Georgia: none", [k for k in by if k.endswith(("GEO", "USA"))], [])
check("an old one in the news again is none: Nepal's count for August, a guilty plea in New Zealand",
      [k for k in by if k.endswith(("NPL", "NZL"))], [])


def found(*rows):
    return [(e.title, e.severity) for e in landslides.parse(feed([(9, n, t, o) for n, (t, o) in enumerate(rows)]), now=T)]


# Google's search gave this one, of July 2024, the date 2026-12-19.
OLD_TOLL = ("World: Devastating Ethiopia landslide death toll up to 229", "NewVision.co.ug")
check("an old toll that Google dates anew, from one outlet alone, is none: Ethiopia's 229 of July 2024",
      found(OLD_TOLL), [])
check("  nor when that outlet has it twice", found(OLD_TOLL, ("Ethiopia landslide death toll hits 229", OLD_TOLL[1])), [])
check("  with a second outlet it is one", found(OLD_TOLL, ("Ethiopia landslide kills 229", "North Wire")),
      [("Landslide in Ethiopia: 229 dead", 4)])
check("one outlet alone: 99 killed is an event, 100 is not until another has it",
      (found(("Landslide in Peru kills 99", "A")), found(("Landslide in Peru kills 100", "A"))),
      ([("Landslide in Peru: 99 dead", 3)], []))
check("  a small toll alone is none either, but its outlet's first report and then the toll is one",
      (found(("Peru landslide death toll rises to 15", "A")),
       found(("Landslide in Peru kills 13", "A"), ("Peru landslide death toll rises to 15", "A"))),
      ([], [("Landslide in Peru: 15 dead", 3)]))
check("nobody hurt is none: Colombia's closed highway", "landslide-COL" in by, False)
check("New Mexico is not Mexico", (landslides.country("Landslide kills 3 in New Mexico canyon"), "landslide-MEX" in by),
      ("", False))
check("a place whose country the headline leaves out is missed, and the guide says so",
      landslides.country("3 family members killed in Cebu City landslide amid heavy rains"), "")
check("the longest name wins: Papua New Guinea is not Guinea, South Sudan not Sudan, Nigeria not Niger",
      [landslides.country(t) for t in ("Landslide in Papua New Guinea buries a village", "Mudslide hits South Sudan",
                                       "Nigeria landslide kills 12", "Vietnamese rescuers dig after landslide")],
      ["PNG", "SSD", "NGA", "VNM"])

# --- the deaths ---
check("the figures a headline gives: kills, killed, dead, die, a toll, lives, a number in words or with a comma",
      [landslides.toll(t) for t in (
          "Landslide kills at least 19", "21 killed by mudslide", "leaves at least ten people dead", "13 die in slide",
          "Death toll rises to 21", "Landslide claims 13 lives", "Mudslide killing more than 2,000", "eight children among 19 killed",
          "over 300 police deployed", "82-year-old woman missing", "Landslide buries homes")],
      [19, 21, 10, 13, 21, 13, 2000, 19, None, None, None])


def one(deaths):
    rows = [(9, 0, "Landslide in Peru kills %d" % deaths, "A"), (9, 5, "Peru landslide: %d dead" % deaths, "B")]
    return landslides.parse(feed(rows), now=T)[0]


check("severity by the deaths: 1 and 9 moderate, 10 and 99 severe, 100 extreme",
      [one(n).severity for n in (1, 9, 10, 99, 100)], [2, 2, 3, 3, 4])
vague = landslides.parse(feed([(9, 0, "Deadly landslide buries homes in Peru", "A"),
                               (9, 5, "Rescuers dig for survivors of Peru mudslide", "B")]), now=T)
check("two outlets and no figure: an event, minor, with no deaths in its name or its card",
      [(e.title, e.severity, [d["label"] for d in e.details][:2]) for e in vague],
      [("Landslide in Peru", 1, ["Reports", "First reported"])])
check("no headlines, no events", landslides.parse(feed([]), now=T), [])

# --- an empty answer is not "no landslides" (the Pi's first fetch, 2026-12-18) ---
EMPTY = feed([])
FULL = feed(ROWS)


def asked(answers):
    """steady() over a getter that gives these answers in turn: what came
    back (or the failure's words), how often it asked, how long it waited."""
    left, waits = list(answers), []
    get = landslides.steady(lambda url, **kw: left.pop(0), sleep=waits.append)
    try:
        got = get(landslides.URL)
    except FetchError as e:
        got = str(e)
    return got, len(answers) - len(left), waits


check("the search's answer with headlines is taken at once", asked([FULL, EMPTY]), (FULL, 1, []))
check("an empty answer is asked again after five seconds, and the next one taken",
      asked([EMPTY, FULL]), (FULL, 2, [5.0]))
check("  three empty answers running are a failed fetch, so the last good set stands",
      asked([EMPTY, EMPTY, EMPTY, FULL]), ("the search answered with no headlines, 3 times running", 3, [5.0, 5.0]))
turns = [EMPTY, FULL, EMPTY, EMPTY, EMPTY]
kept = Store((41.5868, -93.625))
src = {s.name: s for s in catalog.build(config.parse({"sources": {"landslides": {"enabled": True}}}), kept,
                                        getter=lambda url, **kw: turns.pop(0) if "news.google" in url else b"")}["landslides"]
landslides_sleep = time.sleep
time.sleep = lambda s: None         # the source's own waits, not five real seconds each
try:
    first = (src.poll(T), len(kept.snapshot(T)))
    second = (src.poll(T + 1800), len(kept.snapshot(T + 1800)), src.status()["state"] != "live")
finally:
    time.sleep = landslides_sleep
check("the source built from the settings does so: an empty first answer, and the map still gets its three",
      first, (True, 3))
check("  and when the search stays empty the three stay, with the source marked as not live",
      second, (False, 3, True))

# --- in the picture ---
store = Store((41.5868, -93.625))
store.replace("landslides", [one(21), ], T)
snap = store.snapshot(T)
check("far from the station it is in the Global tier, and at 21 dead not held on the bar",
      [(e["tier"], e["pinned"], world(e)) for e in snap], [("global", False, False)])
store.replace("landslides", [one(140)], T)
far = store.snapshot(T)[0]
check("at 100 dead and more it is one of the world's worst, kept on the bar", (world(far), far["pin"]), (True, "world"))
store.replace("landslides", [one(21)], T)
check("a day and a half after its first report it is still in the picture",
      [e["title"] for e in store.snapshot(T + 1.5 * 86400)], ["Landslide in Peru: 21 dead"])
check("the detail card is the store's to give", store.detail("landslides:landslide-PER")[0]["label"], "Deaths")

# --- the switch ---
check("off until switched on, as the WMO's warnings are",
      (config.parse({})["sources"]["landslides"], "landslides" in {s.name for s in catalog.build(config.parse({}), Store())}),
      ({"enabled": False, "interval": 1800}, False))
on = {s.name: s for s in catalog.build(config.parse({"sources": {"landslides": {"enabled": True}}}), Store(),
                                       getter=lambda *a, **k: b"")}
check("  on, it is one fetch: the search, every 30 minutes",
      (on["landslides"].url, on["landslides"].interval, on["landslides"].label),
      (landslides.URL, 1800, "Landslides"))
check("  the search asks for the same words from every unit, and nothing of the station",
      landslides.URL, "https://news.google.com/rss/search?q=(landslide+OR+mudslide)+"
                      "(killed+OR+dead+OR+deaths+OR+missing+OR+buried)+when:3d&hl=en-US&gl=US&ceid=US:en")
check("  it shares the bar's chip with GDACS", (on["landslides"].group, on["gdacs"].group), ("disasters", "disasters"))
check("  a feed of the operator's own cannot take its name", "landslides" in catalog.BUILTIN, True)
check("Settings names it with its terms, and can switch it",
      (settings.PUBLIC["landslides"], "sources.landslides.enabled" in settings.FIELDS),
      ("Deadly landslides, from the world's headlines (Google News; for personal, non-commercial use)", True))

finish()
