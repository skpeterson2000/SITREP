"""NASA EONET: open natural events tracked from orbit (wildfires, storms,
volcanoes, ice, dust).

https://eonet.gsfc.nasa.gov/docs/v3

An EONET event is a track, one geometry per observation; SITREP places it
at the latest one and dates it by that observation, so an iceberg first
seen in 2011 reads as when it was last seen.
"""

import json

from .. import geo, timeparse
from ..events import Event

URL = "https://eonet.gsfc.nasa.gov/api/v3/events?status=open&days=%d"
CATEGORY_SEVERITY = {"severeStorms": 2, "volcanoes": 2, "wildfires": 1, "floods": 2,
                     "earthquakes": 1, "landslides": 2}


def parse(body, now=None):
    data = json.loads(body)
    out = []
    for e in data.get("events") or []:
        try:
            geoms = [g for g in e.get("geometry") or [] if g.get("date")]
            if not geoms:
                continue
            last = max(geoms, key=lambda g: timeparse.iso(g["date"]) or 0)
            t = timeparse.iso(last["date"])
            if t is None:
                continue
            cats = e.get("categories") or [{}]
            cat = cats[0].get("id", "")
            bits = [cats[0].get("title", "")]
            if last.get("magnitudeValue") is not None:
                bits.append("%g %s" % (last["magnitudeValue"], last.get("magnitudeUnit") or ""))
            src = (e.get("sources") or [{}])[0]
            out.append(Event(
                id=str(e["id"]),
                source="eonet",
                kind="hazard",
                title=e.get("title") or "Natural event",
                time=t,
                severity=CATEGORY_SEVERITY.get(cat, 1),
                points=geo.geometry_points(last),
                summary=", ".join(b.strip() for b in bits if b and b.strip()),
                url=src.get("url") or e.get("link") or "",
                # Open events stay while EONET lists them; the store's age
                # limit is not theirs, so give them a day past this fetch.
                expires=(now or t) + 86400,
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return out
