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
and SongBird hears them on NOAA Weather Radio.

Severity is the bulletin's level: a Warning is extreme, as SongBird's is; an
Advisory and the Pacific center's Threat message are severe; a Watch is
moderate; an Information Statement (most often "there is NO tsunami
danger from this earthquake") and a cancellation are info. The level is
read from the entry's Category and from the bulletin's own name, the
feed's title, when the entry is the feed's newest: the higher of the two
stands, since the Pacific center's messages for other nations are filed
under more than one category. The event's id carries the level, so a
Watch raised to a Warning is new again, and a Warning's next bulletin is
not.

The Pacific center's messages for the other nations of the Pacific
(product WEPA40, "Tsunami Message Number 1 ... PTWC TSUNAMI THREAT
MESSAGE") come with no entry at all: the feed is a header naming the
message and a link to its folder, and where the earthquake was and what
is forecast are only in the message's text. On 2026-12-18, the day this
source was written, a magnitude 7.2 in the Kuril Islands brought one,
hazardous waves possible within 300 km, and SITREP showed nothing of it.
So for a feed with no entry the text is fetched too, once for each
message (with_bulletin), and read here: its headline between the dots
for the level, and its magnitude, coordinates and location.

Both feeds as first saved on 2026-12-18 held Information Statements. The
Threat message and its final one are proved on that day's real messages
(tests/data); a Warning, an Advisory and a Watch are read by the centers'
published names for them and proved on hand-made entries
(tests/test_tsunami.py), not yet on a real one.
"""

import logging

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
log = logging.getLogger("sitrep.sources.tsunami")
# Between a feed and its message's text, when one was fetched for it.
MARK = b"\n<!-- sitrep: the bulletin's text -->\n"
EVENTS = "https://www.tsunami.gov/events/"
HEADLINE = re.compile(r"^\.\.\.(.+?)\.\.\.\s*$", re.M)
COORDS = re.compile(r"COORDINATES\s+([\d.]+)\s+(NORTH|SOUTH)\s+([\d.]+)\s+(EAST|WEST)")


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


def bulletin_url(feed):
    """The address of the text of a feed's message, when the feed has no
    entry to say what it is; None when it has one, or names no message."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(feed)
    if any(rss._local(el.tag) == "entry" for el in root.iter()):
        return None
    for c in root:
        if rss._local(c.tag) == "link" and c.get("rel") == "related":
            folder = c.get("href", "").strip().rstrip("/")
            name = folder.rsplit("/", 1)[-1]
            if folder.startswith(EVENTS) and re.fullmatch(r"[A-Z0-9]{4,8}", name):
                return "%s/%s.txt" % (folder, name)
    return None


def with_bulletin(getter):
    """A getter that, for a feed with no entry, fetches its message's
    text as well and hands both to parse. The text is kept, so a message
    is fetched once, not every two minutes while it stands."""
    kept = {}

    def get(url, headers=None, **kw):
        body = getter(url, headers=headers, **kw)
        try:
            link = bulletin_url(body)
        except Exception:       # not XML: parse will say so
            return body
        if not link:
            return body
        if link not in kept:
            text = getter(link, headers=headers)
            kept.clear()
            kept[link] = text
            log.info("read the message's text: %s", link)
        return body + MARK + kept[link]
    return get


def _sentence(text):
    text = SPACE.sub(" ", text).strip().replace("...", ",")
    return text[:1].upper() + text[1:].lower() if text.isupper() else text


def parse_message(feed, text, source, url=""):
    """The one event of a feed with no entry, from its message's text."""
    import xml.etree.ElementTree as ET
    top = rss._children(ET.fromstring(feed))
    t = timeparse.iso(rss._text(top.get("updated")))
    text = text.decode("utf-8", "replace") if isinstance(text, bytes) else text
    m = COORDS.search(text)
    if t is None or not m:
        return []
    lat = float(m.group(1)) * (-1 if m.group(2) == "SOUTH" else 1)
    lon = float(m.group(3)) * (-1 if m.group(4) == "WEST" else 1)
    head = HEADLINE.search(text)
    sev, title = (level(head.group(1)) if head else None) or level(rss._text(top.get("title"))) or (0, INFO)
    place = re.search(r"\*\s*LOCATION\s+(.+)", text)
    mag = re.search(r"\*\s*MAGNITUDE\s+([\d.]+)", text)
    bits = ["preliminary magnitude " + mag.group(1)] if mag else []
    # What is forecast: the evaluation's last point.
    part = re.search(r"\nEVALUATION\n-+\n(.*?)\n\n\n", text, re.S)
    points = [p for p in re.split(r"\n\s*\*\s+", "\n" + part.group(1)) if p.strip()] if part else []
    if points:
        bits.append(_sentence(points[-1]).rstrip("."))
    bits.append(CENTERS.get(source, source))
    b = BULLETIN.search(url)
    ident = "%s-%s" % (b.group(1), b.group(2)) if b else rss._text(top.get("id"))
    if not ident:
        return []
    forecast = re.search(r"\nTSUNAMI THREAT FORECAST[^\n]*\n-+\n(.*?)\n\n\n", text, re.S)
    actions = re.search(r"\nRECOMMENDED ACTIONS\n-+\n(.*?)\n\n\n", text, re.S)
    depth = re.search(r"\*\s*DEPTH\s+(.+)", text)
    det = [{"label": "Level", "text": title}, {"label": "Issued", "time": t}]
    if mag:
        det.append({"label": "Magnitude", "text": mag.group(1) + ", preliminary"})
    if depth:
        det.append({"label": "Depth", "text": SPACE.sub(" ", depth.group(1)).strip().lower()})
    for label, section in (("Evaluation", part), ("Forecast", forecast), ("What to do", actions)):
        # As the center wrote it, capitals and all: put in sentence case
        # its "KURIL ISLANDS" and "UTC" lose theirs.
        said = " ".join(SPACE.sub(" ", x).strip() for x in re.split(r"\n\s*\*\s+", "\n" + section.group(1))
                        if x.strip()) if section else ""
        if said:
            det.append({"label": label, "text": said[:900]})
    det.append({"label": "Issued by", "text": CENTERS.get(source, source) + ", for the national authorities of the "
                "Pacific: each country sets its own level of alert"})
    return [Event(
        details=det,
        id="%s-%s" % (ident, title.rsplit(" ", 1)[-1].lower() if sev else "info"),
        source=source,
        kind="tsunami",
        title=title,
        time=t,
        severity=sev,
        points=[(lat, lon)],
        summary="; ".join(bits),
        place=_place(place.group(1)) if place else "",
        url=url if url.startswith("https://") else "",
    )]


def parse(body, now=None, source="ntwc"):
    import xml.etree.ElementTree as ET
    body, mark, text = body.partition(MARK) if isinstance(body, bytes) else (body, b"", b"")
    if mark:
        return parse_message(body, text, source, bulletin_url(body) or "")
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
            det = [{"label": "Level", "text": title}, {"label": "Issued", "time": t}]
            if mag:
                det.append({"label": "Magnitude", "text": mag.replace("(", " (", 1) + ", preliminary"})
            if note:
                det.append({"label": "Evaluation", "text": SPACE.sub(" ", note.replace(" * ", " "))})
            det.append({"label": "Issued by", "text": CENTERS.get(source, source)})
            out.append(Event(
                details=det,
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
