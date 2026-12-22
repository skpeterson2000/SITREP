"""Deadly landslides, from the world's news.

No agency's feed reports a landslide within days. NASA's EONET has a
landslide category that stays empty, GDACS has no landslide type, and
ReliefWeb's reports come a week or more behind. A mudslide in Peru's
Andes on 2026-12-17 that killed 21 was in none of them (Scott,
2026-12-18: "we missed the landslides in South America yesterday"). The
news had it within the hour.

So this source asks Google News for the last three days' headlines with
landslide or mudslide and a word of harm in them: one fetch, at most a
hundred headlines, each with its outlet and its time, none with a
position. A hundred headlines are not a hundred events: on that day 70
were the one in Peru. They are folded into one event a country:

- A headline counts when it names a landslide and harm to people, names
  one country (by its name or its people's, "Peru", "Peruvian"), and is
  not about an old one (a month's name, a court case, an anniversary).
  "A landslide victory" names no dead and is not counted.
- The event stands at the middle of its country and says so: a headline
  gives no better.
- Its deaths are the highest figure two headlines agree on, or the
  highest any gives when no two agree. They are the headlines' figure,
  and the event says that too.
- One outlet alone makes an event only when its headline gives a figure,
  and not when the figure is 100 or more, or when all it has is a "toll":
  that is a later report, and a real one has company. Google gave a
  Ugandan paper's "Ethiopia landslide death toll up to 229", of July 2024,
  the date 2026-12-19, and nothing in the headline says it is old.

Severity by the deaths: 100 and up extreme, 10 and up severe, any
moderate, none given minor. A landslide in a country whose name the
headlines leave out ("Cebu City") is missed.

The search now and then answers with an empty feed; steady() asks again.

Off until switched on, as the WMO's warnings are. Google offers its
news feeds for personal, non-commercial use; an operator decides whether
a unit's use is that. The headlines are each outlet's own.
"""
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter

from .. import places, timeparse
from ..events import Event
from ..fetch import FetchError

URL = ("https://news.google.com/rss/search?q=(landslide+OR+mudslide)+"
       "(killed+OR+dead+OR+deaths+OR+missing+OR+buried)+when:3d&hl=en-US&gl=US&ceid=US:en")
SOURCE = "Google News"
SLIDE = re.compile(r"\b(?:land|mud|rock)slides?\b|\blandslips?\b|\bmudflows?\b|\bdebris flows?\b", re.I)
HARM = re.compile(r"\b(?:dead|deadly|deaths?|die[sd]?|kill\w*|fatal\w*|buri\w+|bury|missing|survivors?|bodies|toll)\b",
                  re.I)
# An old one in the news again: its count confirmed months on, its day in court.
OLD = re.compile(r"\b(?:january|february|march|april|june|july|august|september|october|november|december|"
                 r"jan|feb|aug|sept?|oct|nov|dec|anniversary|last year|years? ago|years? on|months? (?:ago|on|after)|"
                 r"charges?|charged|guilty|court|trial|lawsuit|sued|inquest|inquiry|verdict|sentenced|memorial)\b\.?",
                 re.I)
# A running count, so not the first report of one.
RUNNING = re.compile(r"\btoll\b", re.I)
WORDS = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_N = r"(\d{1,3}(?:,\d{3})+|\d+|%s)" % "|".join(w for w in WORDS if w != "zero")
# "kills at least 19", "killing 13"; "21 killed", "19 people dead", "ten
# people dead", "13 die"; "death toll rises to 21"; "claims 13 lives".
TOLLS = (
    re.compile(r"\bkill\w*\s+(?:(?:at\s+least|more\s+than|over|nearly|about|some|up\s+to|as\s+many\s+as)\s+)?" + _N
               + r"\b", re.I),
    re.compile(r"\b" + _N + r"(?:\s+[a-z]+){0,2}?\s+(?:killed|dead|die|dies|died|deaths|bodies)\b", re.I),
    re.compile(r"\bdeath\s+toll\D{0,40}?" + _N + r"\b", re.I),
    re.compile(r"\b" + _N + r"\s+lives\b", re.I),
)
# What a headline calls a country, beside the name in the weather
# services' list (sitrep/data/wmo-members.csv): its everyday name, and its
# people's, for the countries where the ground slides most.
ALSO = {
    "AFG": ["Afghan"], "BGD": ["Bangladeshi"], "BOL": ["Bolivia", "Bolivian"], "BRA": ["Brazilian"],
    "BRN": ["Brunei"], "CHL": ["Chilean"], "CHN": ["Chinese"], "CIV": ["Ivory Coast"], "CMR": ["Cameroonian"],
    "COD": ["DR Congo", "Democratic Republic of Congo", "DRC"], "COL": ["Colombian"], "CPV": ["Cape Verde"],
    "CZE": ["Czech Republic"], "ECU": ["Ecuadorian", "Ecuadorean"], "ETH": ["Ethiopian"], "GMB": ["Gambia"],
    "GBR": ["United Kingdom", "Britain", "UK", "England", "Scotland", "Wales", "Northern Ireland"],
    "GTM": ["Guatemalan"], "HKG": ["Hong Kong"], "HND": ["Honduran"], "HTI": ["Haitian"],
    "IDN": ["Indonesian"], "IND": ["Indian"], "IRN": ["Iran", "Iranian"], "ITA": ["Italian"],
    "JPN": ["Japanese"], "KEN": ["Kenyan"], "KOR": ["South Korea", "South Korean"], "LAO": ["Laos"],
    "LBY": ["Libya"], "LKA": ["Sri Lankan"], "MAC": ["Macao", "Macau"], "MDA": ["Moldova"],
    "MEX": ["Mexican"], "MMR": ["Burma", "Burmese"], "MYS": ["Malaysian"], "NLD": ["Netherlands"],
    "NPL": ["Nepali", "Nepalese"], "PAK": ["Pakistani"], "PER": ["Peruvian"],
    "PHL": ["Philippine", "Filipino"], "PRK": ["North Korea", "North Korean"], "RUS": ["Russia", "Russian"],
    "RWA": ["Rwandan"], "SYR": ["Syria", "Syrian"], "TJK": ["Tajik"], "TUR": ["Turkey", "Turkish", "Turkiye"],
    "TZA": ["Tanzania", "Tanzanian"], "UGA": ["Ugandan"], "USA": ["United States"],
    "VEN": ["Venezuela", "Venezuelan"], "VNM": ["Vietnam", "Vietnamese"],
}
WINDOW_S = 3 * 86400.0     # the search's "when:3d"
LONE_MAX = 100      # one outlet alone is not believed at this many dead or more
HEADLINES = 5       # how many the detail card quotes
_names = None


def _countries():
    """[(pattern, code)], the longest name first, so that Papua New Guinea
    is not Guinea and South Sudan is not Sudan."""
    global _names
    if _names is None:
        pairs = []
        for code, (name, _, _) in places.countries().items():
            code = code.split(",")[0]
            short = re.split(r"\s*[(,]", name)[0].strip()
            for n in [short] + ALSO.get(code, []):
                pairs.append((n, code))
        pairs.sort(key=lambda p: -len(p[0]))
        # "New Mexico" is not Mexico; a name is matched whole, in its own capitals.
        _names = [(re.compile(r"(?<!New )(?<![\w-])%s(?![\w-])" % re.escape(n)), code) for n, code in pairs]
    return _names


def country(title):
    """The code of the country a headline is about, or "": the one it puts
    after "in" ("deaths in Bangladesh"), else the first it names."""
    found = []
    rest = title
    for rx, code in _countries():
        m = rx.search(rest)
        if m:
            found.append((m.start(), code, rest[max(0, m.start() - 3):m.start()].lower() == "in "))
            rest = rest[:m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
    if not found:
        return ""
    found.sort()
    after_in = [f for f in found if f[2]]
    return (after_in or found)[0][1]


def toll(title):
    """The deaths a headline gives, or None."""
    best = None
    for rx in TOLLS:
        for m in rx.finditer(title):
            word = m.group(1).lower()
            n = WORDS[word] if word in WORDS else int(word.replace(",", ""))
            best = n if best is None else max(best, n)
    return best


def headlines(body):
    """Each headline as (title, outlet, time or None, link)."""
    for item in ET.fromstring(body).iter("item"):
        title = " ".join((item.findtext("title") or "").split())
        outlet = " ".join((item.findtext("source") or "").split())
        if outlet and title.endswith(" - " + outlet):
            title = title[:-len(outlet) - 3].rstrip()
        elif not outlet and " - " in title:
            title, outlet = (s.strip() for s in title.rsplit(" - ", 1))
        if title:
            yield (title, outlet or "an outlet it does not name",
                   timeparse.any_time(item.findtext("pubDate") or ""), (item.findtext("link") or "").strip())


def steady(getter, tries=3, wait_s=5.0, sleep=time.sleep):
    """getter, asking again when the search answers with no headlines at
    all. Google does that now and then (two answers in six from one unit
    on 2026-12-18, each a feed of 1,253 bytes with no item), and the next
    answer has the hundred. An empty answer taken at its word would wipe
    the landslides off the map until the next fetch. After `tries` empty
    answers it is a failed fetch, and the last good set stands."""
    def get(url, **kw):
        for n in range(tries):
            body = getter(url, **kw)
            if b"<item" in (body if isinstance(body, bytes) else body.encode("utf-8")):
                return body
            if n + 1 < tries:
                sleep(wait_s)
        raise FetchError("the search answered with no headlines, %d times running" % tries)
    return get


def _level(deaths):
    if deaths is None:
        return 1
    return 4 if deaths >= 100 else 3 if deaths >= 10 else 2 if deaths >= 1 else 1


def parse(body, now=None):
    by = {}
    for title, outlet, t, link in headlines(body):
        if not SLIDE.search(title) or not HARM.search(title) or OLD.search(title):
            continue
        code = country(title)
        if code:
            by.setdefault(code, []).append((t if t is not None else now or 0.0, title, outlet, link, toll(title)))
    table = {c.split(",")[0]: v for c, v in places.countries().items()}
    out = []
    for code, rows in by.items():
        rows.sort(key=lambda r: -r[0])
        outlets = {r[2] for r in rows}
        figures = Counter(r[4] for r in rows if r[4] is not None)
        if len(outlets) < 2 and not figures:
            continue                    # one outlet, and no figure: not enough to stand on
        if len(outlets) < 2 and (max(figures) >= LONE_MAX or all(RUNNING.search(r[1]) for r in rows)):
            continue                    # a great or a running toll nobody else has: an old story, dated anew
        agreed = [n for n, count in figures.items() if count >= 2]
        deaths = max(agreed) if agreed else max(figures) if figures else None
        name, lat, lon = table[code]
        name = re.split(r"\s*[(,]", name)[0].strip()
        latest = rows[0]
        reports = "%d headline%s from %d outlet%s" % (len(rows), "" if len(rows) == 1 else "s",
                                                      len(outlets), "" if len(outlets) == 1 else "s")
        details = []
        if deaths is not None:
            details.append({"label": "Deaths", "text": "%s, by the headlines" % format(deaths, ",")})
        details += [{"label": "Reports", "text": reports},
                    {"label": "First reported", "time": rows[-1][0]},
                    {"label": "Latest", "time": latest[0]}]
        seen = set()
        for r in rows:
            if r[1].lower() not in seen and len(seen) < HEADLINES:
                seen.add(r[1].lower())
                text = r[1] if len(r[1]) <= 140 else r[1][:139].rstrip() + "…"
                details.append({"label": "Headline", "text": "%s (%s)" % (text, r[2])})
        details += [{"label": "Where", "text": "Shown at the middle of %s: the headlines give no position" % name},
                    {"label": "From", "text": "%s, the last three days' headlines" % SOURCE}]
        out.append(Event(
            id="landslide-" + code,
            source="landslides",
            kind="disaster",
            title="Landslide in %s" % name + (": %s dead" % format(deaths, ",") if deaths else ""),
            time=rows[-1][0],
            severity=_level(deaths),
            points=[(lat, lon)],
            summary="By the headlines: %s. Latest: %s (%s)." % (reports, latest[1], latest[2]),
            place=name,
            url=latest[3],
            # Shown while the search still has it, and no longer: by its
            # first report's age alone it would be gone after a day.
            expires=latest[0] + WINDOW_S,
            details=details,
        ))
    out.sort(key=lambda e: (-e.severity, -e.time))
    return out
