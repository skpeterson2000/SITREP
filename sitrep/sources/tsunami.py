"""Tsunami bulletins, from the two US warning centers at tsunami.gov.

The National Tsunami Warning Center (Palmer, Alaska: the US and Canadian
coasts but Hawaii's) and the Pacific Tsunami Warning Center (Honolulu:
Hawaii, the US territories, and the Pacific and Caribbean nations) each
publish an Atom feed of their latest bulletin:

    https://www.tsunami.gov/events/xml/PAAQAtom.xml
    https://www.tsunami.gov/events/xml/PHEBAtom.xml

An entry is one earthquake: its title is where it was, geo:lat and
geo:long its epicenter, and its summary a few labelled lines (Category,
Preliminary Magnitude, Note) with a link to the bulletin's text. So a
bulletin is placed at its earthquake, not on the coasts it warns; the
coasts of a US warning arrive placed from the Weather Service's alerts,
and RAVEN hears them on NOAA Weather Radio.

Severity is the bulletin's level: a Warning is extreme, as RAVEN's is; an
Advisory and the Pacific center's Threat message are severe; a Watch is
moderate; an Information Statement (most often "there is NO tsunami
danger from this earthquake") and a cancellation are info. The level is
read from the entry's Category and from the bulletin's own name, the
feed's title, when the entry is the feed's newest: the higher of the two
stands, since the Pacific center's messages for other nations are filed
under more than one category. The event's id carries the level, so a
Watch raised to a Warning is new again, and a Warning's next bulletin is
not.

Both feeds as saved on 2026-12-18 held Information Statements, so the
other levels are read by the centers' published names for them and
proved on hand-made entries (tests/test_tsunami.py), not yet on a real
one.
"""

import re

from .. import timeparse
from ..events import Event
from . import rss

URLS = {
    "ntwc": "https://www.tsunami.gov/events/xml/PAAQAtom.xml",
    "ptwc": "https://www.tsunami.gov/events/xml/PHEBAtom.xml",
}
CENTERS = {
    "ntwc": "National Tsunami Warning Center",
    "ptwc": "Pacific Tsunami Warning Center",
}
# The first word found names the level: (word, severity, the title shown).
LEVELS = (
    ("warning", 4, "Tsunami Warning"),
    ("advisory", 3, "Tsunami Advisory"),
    ("threat", 3, "Tsunami Threat"),
    ("watch", 2, "Tsunami Watch"),
)
INFO = "Tsunami Information Statement"
ENDED = "Tsunami bulletin canceled"
LABELS = ("Category", "Bulletin Issue Time", "Preliminary Magnitude", "Lat/Lon", "Affected Region",
          "Note", "Definition")
# No word boundary before a label: the lines are parted by <br/>, which
# leaves no space in the text ("InformationBulletin Issue Time:").
LABEL = re.compile(r"(%s)\s*:" % "|".join(re.escape(x) for x in LABELS))
BULLETIN = re.compile(r"/events/([A-Z]{4})/\d{4}/\d{2}/\d{2}/([A-Za-z0-9]+)/")
SPACE = re.compile(r"\s+")


def level(text):
    """(severity, title) for a category or a bulletin's name; None when it
    names no level. A cancellation or a final bulletin is info whatever
    else its name holds ("Tsunami Warning Cancellation")."""
    low = str(text or "").lower()
    if not low.strip():
        return None
    if "cancel" in low or re.search(r"\bfinal\b", low):
        return 0, ENDED
    for word, sev, title in LEVELS:
        if re.search(r"\b%s\b" % word, low):
            return sev, title
    if "information" in low or "statement" in low:
        return 0, INFO
    return None


def fields(summary):
    """The summary's labelled lines as {label: text}."""
    text = SPACE.sub(" ", summary or "").strip()
    out, last, at = {}, None, 0
    for m in LABEL.finditer(text):
        if last is not None:
            out.setdefault(last, text[at:m.start()].strip())
        last, at = m.group(1), m.end()
    if last is not None:
        out.setdefault(last, text[at:].strip())
    return out


def _place(text):
    """Where the earthquake was, as the center wrote it; the Pacific
    center's capitals ("CHIAPAS  MEXICO") as a name."""
    text = SPACE.sub(" ", text or "").strip()
    return text.title() if text.isupper() else text


def _bulletin(entry):
    for c in entry:
        if rss._local(c.tag) == "link" and c.get("rel", "alternate") == "alternate":
            return c.get("href", "").strip()
    return ""


def parse(body, now=None, source="ntwc"):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(body)
    top = rss._children(root)
    feed_title = SPACE.sub(" ", rss._text(top.get("title"))).strip()
    feed_time = timeparse.iso(rss._text(top.get("updated")))
    out = []
    for el, kids in rss.items(body):
        try:
            t = timeparse.iso(rss._text(kids.get("updated")))
            points = rss._position(kids)
            if t is None or not points:
                continue
            f = fields(rss._text(kids.get("summary")))
            found = [level(f.get("Category"))]
            if feed_time is not None and abs(feed_time - t) < 1:
                found.append(level(feed_title))     # the bulletin's own name
            found = [x for x in found if x]
            ended = any(x[1] == ENDED for x in found)
            sev, title = (0, ENDED) if ended else max(found, default=(0, INFO))
            url = _bulletin(el)
            m = BULLETIN.search(url)
            ident = "%s-%s" % (m.group(1), m.group(2)) if m else rss._text(kids.get("id"))
            if not ident:
                continue
            bits = []
            mag = f.get("Preliminary Magnitude", "")
            if mag:
                bits.append("preliminary magnitude " + mag.replace("(", " (", 1))
            note = f.get("Note", "").lstrip("* ").strip()
            if note:
                bits.append(note.rstrip("."))
            bits.append(CENTERS.get(source, source))
            out.append(Event(
                id="%s-%s" % (ident, title.rsplit(" ", 1)[-1].lower() if sev else "info"),
                source=source,
                kind="tsunami",
                title=title,
                time=t,
                severity=sev,
                points=points,
                summary="; ".join(bits),
                place=_place(rss._text(kids.get("title")) or f.get("Affected Region", "")),
                url=url if url.startswith("https://") else "",
            ))
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return out
