"""RSS 2.0 and Atom feeds: news, logistics and anything else the operator
lists, and GDACS, the UN and EU's global disaster alerts, which publishes
its events as RSS with coordinates and an alert level.

Items that carry a position (geo:lat and geo:long, or georss:point) go on
the map and are ranked by distance like everything else. Items that do not
take the feed's configured tier, since a city paper's stories are local
and a wire service's are global, and SITREP cannot tell which from the text.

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
TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")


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


def parse_feed(body, now, name, kind="news", tier="global", severity=0, limit=40):
    """A plain feed of the operator's choosing."""
    out = []
    for el, kids in items(body):
        title = plain(_text(kids.get("title")), 200)
        if not title:
            continue
        t = None
        for key in ("pubDate", "published", "updated", "date"):
            t = timeparse.any_time(_text(kids.get(key)))
            if t:
                break
        if t is None:
            t = now     # undated: as of this fetch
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
        ))
    out.sort(key=lambda e: e.time, reverse=True)
    return out[:limit]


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
        out.append(Event(
            id=guid,
            source="gdacs",
            kind="disaster",
            title=plain(_text(kids.get("title")), 200),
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
