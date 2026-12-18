"""The world's official weather warnings, from the World Meteorological
Organization's Severe Weather Information Centre.

https://severeweather.wmo.int/json/wmo_all.json is one file of the
warnings now in force from the national weather services that publish
them in the Common Alerting Protocol: about 2,300 from some fifty
services on 2026-12-17, 1.1 MB. One fetch for the world. Each item has
the service's own words for the event and the area, when it was sent and
ends, the service's member number (mid), and severity, urgency and
certainty as numbers (s, u, c: 0 unknown, then 1 to 4, severity being
Minor, Moderate, Severe, Extreme as SITREP's own scale has them).

What it does not have is a position: the area is words, "Rhône", in the
service's language. Each warning's own file, which has its outline, is
not offered at an address a program may ask (the site's robots.txt
closes /v2/, where its page reads them). So a warning is put on the map
at the middle of its country, and is said to be so; a followed place
finds its own by country and by words (sitrep/places.py).

Kept: the severe and extreme everywhere (min_severity), and every
warning of a country a followed place names. Left out: the United
States', which the Weather Service source has whole, with outlines.

Off until switched on. The WMO's terms (https://wmo.int/copyright) allow
its material for personal, non-commercial use with the source named, and
the warnings are each national service's own; an operator decides whether
a unit's use is that.
"""
import calendar
import hashlib
import json
import time

from .. import places
from ..events import Event

URL = "https://severeweather.wmo.int/json/wmo_all.json"
SOURCE = "World Meteorological Organization, Severe Weather Information Centre"
LEVEL = {"minor": 1, "moderate": 2, "severe": 3, "extreme": 4}
LONGEST_S = 7 * 86400.0     # a warning with no end, or one a week off, is shown this long from when it was sent
_by_mid = None


def _members():
    """{mid: (code, name, lat, lon)}"""
    global _by_mid
    if _by_mid is None:
        import csv
        table = {}
        with places.MEMBERS.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                table[r["mid"]] = (r["code"], r["name"], float(r["lat"]), float(r["lon"]))
        _by_mid = table
    return _by_mid


def _when(text):
    """ "2026-12-17 07:58:00", UTC, as epoch seconds; None for none."""
    try:
        return float(calendar.timegm(time.strptime(str(text).strip()[:19], "%Y-%m-%d %H:%M:%S")))
    except ValueError:
        return None


def parse(body, now=None, min_severity=3, countries=()):
    """The warnings worth showing. countries are the codes followed places
    name: theirs are kept whatever their severity."""
    now = time.time() if now is None else now
    data = json.loads(body)
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError("not the WMO's list of warnings")
    members, keep, out, seen = _members(), set(countries), [], set()
    for it in items:
        try:
            link = str(it.get("capURL") or it.get("url") or "")
            if link.startswith("us-"):
                continue
            member = members.get(str(it.get("mid") or ""))
            if member is None:
                continue
            code, country, lat, lon = member
            if code == "USA":
                continue
            sev = it.get("s")
            sev = sev if isinstance(sev, int) and not isinstance(sev, bool) and 0 <= sev <= 4 else 0
            if sev < min_severity and code not in keep:
                continue
            sent = _when(it.get("sent"))
            if sent is None or sent > now + 86400:
                continue
            ends = _when(it.get("expires"))
            ends = min(ends, sent + LONGEST_S) if ends is not None else sent + LONGEST_S
            if ends <= now:
                continue
            title = " ".join(str(it.get("event") or it.get("headline") or "").split())
            if not title:
                continue
            area = " ".join(str(it.get("areaDesc") or "").split())
            headline = " ".join(str(it.get("headline") or "").split())
            # A service that writes in two languages lists a warning twice,
            # the same id and file: the first is kept (English, where there is one).
            eid = hashlib.sha1((str(it.get("id")) + link).encode("utf-8")).hexdigest()[:16]
            if eid in seen:
                continue
            seen.add(eid)
            out.append(Event(
                details=[d for d in (
                    {"label": "Headline", "text": headline} if headline else None,
                    {"label": "Area", "text": area[:700]} if area else None,
                    {"label": "Country", "text": country},
                    {"label": "Sent", "time": sent}, {"label": "Ends", "time": ends},
                    {"label": "From", "text": "%s's weather service, through the WMO, in its own language. Shown at the "
                                              "middle of the country: the warning gives its area in words only." % country},
                ) if d],
                id=eid,
                source="wmo",
                kind="weather",
                title=title[:120],
                time=sent,
                severity=sev,
                points=[(lat, lon)],
                summary=((headline + ". ") if headline and headline.lower() != title.lower() else "")
                        + "From %s's weather service, through the WMO. Shown at the middle of the country:"
                          " the warning gives its area in words only." % country,
                place=(area[:300] + ", " if area else "") + country,
                expires=ends,
                country=code,
            ))
        except (TypeError, ValueError, AttributeError):
            continue
    return out
