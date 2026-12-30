"""RSS 2.0 and Atom feeds: news, logistics and anything else the operator
lists, and GDACS, the UN and EU's global disaster alerts, which publishes
its events as RSS with coordinates and an alert level.

Items that carry a position (geo:lat and geo:long, or georss:point) go on
the map and are ranked by distance like everything else. Items that do not
take the feed's configured tier, since a city paper's stories are local
and a wire service's are global, and SITREP cannot tell which from the text.

A feed may keep only some of its items: those whose headline holds one of
a list of words (BREAKING, SITREP's own, and the operator's), and those
younger than an age. A TV station's feed is mostly sports, recipes and
politics; the few headlines about a crash, a fire or a road closed are the
ones a situation display is for (DESIGN.md, "Breaking news from the
stations").

Elements are matched by local name, so a feed's choice of namespace
prefixes does not matter.
"""

import hashlib
import html
import re
import xml.etree.ElementTree as ET

from .. import timeparse
from ..events import Event

GDACS_URL = "https://www.gdacs.org/xml/rss.xml"
GDACS_LEVEL = {"green": 1, "orange": 3, "red": 4}
# GDACS begins each title with its alert level as a word: "Green
# earthquake (Magnitude 6M ...) in Argentina". Read down a list that is
# "Green ... Green ... Green", as though green were a kind of earthquake
# (Scott, 2026-12-30). The level is shown as the color of the title's
# letters, and said in words in the detail card; the word comes off the
# title.
GDACS_COLOR = {"green": "#3fb950", "orange": "#fb923c", "red": "#ef4444"}


def gdacs_title(title, level):
    """GDACS's title without its alert level in front."""
    if level and title.lower().startswith(level.lower() + " "):
        title = title[len(level) + 1:].lstrip()
        title = title[:1].upper() + title[1:]
    return title
TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")

# The words that keep a headline when a feed has breaking = true: something
# happening now, nearby, that a station might act on. Tried on 225
# headlines from ten Minnesota newsroom feeds on 2026-12-09, it kept 21,
# and the ones it passed over were sports, court cases and politics.
# Whole words, case aside; a * at the end takes any ending; a space is any
# run of space. A hyphen joins words, so "fire" does not keep "cease-fire".
# "Breaking" and "developing" are not here: in a headline they are far
# more often "breaking a 168-year record" than breaking news.
BREAKING = (
    "crash*", "collision", "rollover", "pileup", "pile-up", "jackknife*", "hit-and-run",
    "hit by", "struck by", "pedestrian",
    "fire", "fires", "blaze", "wildfire*", "firefighter*", "smoke", "explosion", "explode*",
    "evacuat*",
    "missing", "amber alert", "endangered",
    "shooting", "shootings", "gunfire", "stabbing", "standoff", "lockdown", "manhunt",
    "barricade*", "hostage",
    "killed", "fatal", "fatally", "injured", "injuring", "injuries",
    "closed", "closes", "closure", "closures", "detour",
    "outage*", "without power",
    "boil water", "water main", "gas leak", "hazmat", "hazardous", "spill", "derail*",
    "chemical",
    "tornado*", "funnel", "flood*", "blizzard", "storm", "storms", "whiteout", "ice jam",
    "drown*", "rescue*", "search", "searching", "airlift*",
)


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _children(el):
    """The element's direct children, by local name (first one wins)."""
    out = {}
    for c in el:
        out.setdefault(_local(c.tag), c)
    return out


def _text(el):
    return "" if el is None else "".join(el.itertext()).strip()


def plain(text, limit=400):
    """HTML in a description, as one line of plain text."""
    text = html.unescape(TAG.sub(" ", text or ""))
    text = SPACE.sub(" ", text).strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _position(kids):
    point = kids.get("Point")
    if point is not None:
        pk = _children(point)
        lat, lon = _text(pk.get("lat")), _text(pk.get("long"))
    else:
        lat, lon = _text(kids.get("lat")), _text(kids.get("long"))
    try:
        if lat and lon:
            return [(float(lat), float(lon))]
    except ValueError:
        pass
    gp = _text(kids.get("point"))
    if gp:
        try:
            a, b = gp.split()[:2]
            return [(float(a), float(b))]
        except ValueError:
            pass
    return []


def _link(kids, entry):
    link = kids.get("link")
    if link is None:
        return ""
    if link.get("href"):        # Atom: prefer rel="alternate"
        for c in entry:
            if _local(c.tag) == "link" and c.get("rel", "alternate") == "alternate":
                return c.get("href", "")
        return link.get("href", "")
    return _text(link)


def items(body):
    """Each item or entry as (element, its children by local name)."""
    root = ET.fromstring(body)
    for el in root.iter():
        if _local(el.tag) in ("item", "entry"):
            yield el, _children(el)


def word_error(word):
    """Why word cannot be a headline word, or "" if it can."""
    if not isinstance(word, str) or not word.strip():
        return "a word must be some text"
    w = word.strip()
    if "*" in w[:-1]:
        return "%r: a * goes only at the end" % word
    if len(w.rstrip("*")) < 2:
        return "%r: too short to mean anything" % word
    return ""


def matcher(words):
    """A pattern that finds any of words in a headline (see BREAKING), or
    None for no words, which keeps everything."""
    alts = []
    for w in words:
        w = w.strip()
        rx = r"\s+".join(re.escape(p) for p in w.rstrip("*").split())
        alts.append(rx + (r"\w*" if w.endswith("*") else ""))
    if not alts:
        return None
    return re.compile(r"(?<![\w-])(?:%s)(?![\w-])" % "|".join(alts), re.IGNORECASE)


def parse_feed(body, now, name, kind="news", tier="global", severity=0, limit=40,
               keep=None, max_age=0):
    """A plain feed of the operator's choosing. keep, a pattern from
    matcher(), keeps only the items whose headline it finds; max_age, in
    seconds, keeps only the younger items, and drops each from the display
    when it reaches that age. Both come before the limit, so a feed's few
    matching items are not crowded out by the many others."""
    out = []
    for el, kids in items(body):
        title = plain(_text(kids.get("title")), 200)
        if not title:
            continue
        if keep is not None and not keep.search(title):
            continue
        t = None
        for key in ("pubDate", "published", "updated", "date"):
            t = timeparse.any_time(_text(kids.get(key)))
            if t:
                break
        if t is None:
            t = now     # undated: as of this fetch
        if max_age and now - t > max_age:
            continue
        link = _link(kids, el)
        guid = _text(kids.get("guid")) or _text(kids.get("id")) or link or title
        out.append(Event(
            id=hashlib.sha1(guid.encode("utf-8")).hexdigest()[:16],
            source=name,
            kind=kind,
            title=title,
            time=t,
            severity=severity,
            points=_position(kids),
            summary=plain(_text(kids.get("description")) or _text(kids.get("summary"))
                          or _text(kids.get("content"))),
            url=link,
            tier_hint=tier,
            expires=t + max_age if max_age else None,
        ))
    out.sort(key=lambda e: e.time, reverse=True)
    return out[:limit]


def _span(seconds):
    """A length of time in words: "5 hours", "3 days", "2 weeks"."""
    for size, word in ((7 * 86400, "week"), (86400, "day"), (3600, "hour")):
        if seconds >= size:
            n = int(round(seconds / size))
            return "%d %s%s" % (n, word, "" if n == 1 else "s")
    return "under an hour"


def parse_gdacs(body, now=None, min_level=1, wildfire_min_level=3):
    out = []
    for el, kids in items(body):
        if _text(kids.get("iscurrent")).lower() == "false":
            continue
        level = GDACS_LEVEL.get(_text(kids.get("alertlevel")).lower(), 0)
        etype = _text(kids.get("eventtype")).upper()
        floor = wildfire_min_level if etype == "WF" else min_level
        if level < floor:
            continue
        t = (timeparse.any_time(_text(kids.get("fromdate")))
             or timeparse.any_time(_text(kids.get("pubDate"))))
        if t is None:
            continue
        guid = _text(kids.get("guid")) or _link(kids, el)
        country = _text(kids.get("country"))
        sev_el = kids.get("severity")
        word = _text(kids.get("alertlevel"))
        det = [{"label": "Alert level", "text": "%s: GDACS's estimate of the harm, not of the event's size"
                % (_text(kids.get("alertlevel")) or "none")}]
        if sev_el is not None and _text(sev_el):
            det.append({"label": "Size", "text": plain(_text(sev_el))})
        pop = kids.get("population")
        if pop is not None and _text(pop):
            det.append({"label": "People affected", "text": plain(_text(pop))})
        began, until = timeparse.any_time(_text(kids.get("fromdate"))), timeparse.any_time(_text(kids.get("todate")))
        if began is not None:
            det.append({"label": "Began", "time": began})
        if began is not None and until is not None and until - began >= 3600:
            det.append({"label": "Latest report", "time": until})
            det.append({"label": "Duration so far", "text": _span(until - began)})
        if _text(kids.get("description")):
            det.append({"label": "Details", "text": plain(_text(kids.get("description")), 700)})
        out.append(Event(
            details=det,
            id=guid,
            source="gdacs",
            kind="disaster",
            title=gdacs_title(plain(_text(kids.get("title")), 200), word),
            color=GDACS_COLOR.get(word.lower(), ""),
            time=t,
            severity=level,
            points=_position(kids),
            summary=plain(_text(sev_el) if sev_el is not None else _text(kids.get("description"))),
            place=country if country and country != "[unknown]" else "",
            url=_link(kids, el),
            tier_hint="global",
            # GDACS keeps an event current while it runs (a drought for
            # months); it is dropped when GDACS stops listing it.
            expires=(now or t) + 86400,
        ))
    return out
