"""National Weather Service alerts: warnings, watches and advisories.

https://www.weather.gov/documentation/services-web-alerts

Most alerts arrive with no polygon, only the counties they cover as SAME
codes; those are placed at each county's internal point from the shipped
Census table (geo.counties). An alert's tier is set by the county nearest
the station, so a warning covering twenty counties is local if one is.

The request names a state or two only if the operator set nws.area;
otherwise it asks for every active alert in the country and filters here,
so nothing about where the station is goes out.
"""

import json
from urllib.parse import urlencode

from .. import geo, timeparse
from ..events import Event

API = "https://api.weather.gov/alerts/active"
HEADERS = {"Accept": "application/geo+json"}
SEVERITY = {"Extreme": 4, "Severe": 3, "Moderate": 2, "Minor": 1, "Unknown": 0}


def url(area=""):
    q = {"status": "actual"}
    area = ",".join(a.strip().upper() for a in str(area or "").split(",") if a.strip())
    if area:
        q["area"] = area
    return API + "?" + urlencode(q)


def parse(body, now=None, min_severity=0, unplaced_tier="global"):
    """unplaced_tier is for alerts with no polygon and no county: today,
    marine zones. Regional when the request was for the station's own
    states, Global when it was for the whole country."""
    data = json.loads(body)
    out = []
    for f in data.get("features") or []:
        try:
            p = f["properties"]
            if p.get("messageType") == "Cancel" or p.get("status", "Actual") != "Actual":
                continue
            sev = SEVERITY.get(p.get("severity") or "Unknown", 0)
            if sev < min_severity:
                continue
            points = geo.geometry_points(f.get("geometry"))
            if not points:
                points = geo.same_points((p.get("geocode") or {}).get("SAME"))
            issued = timeparse.iso(p.get("sent")) or timeparse.iso(p.get("effective"))
            ends = timeparse.iso(p.get("ends")) or timeparse.iso(p.get("expires"))
            if issued is None:
                continue
            event = p.get("event") or "Alert"
            bits = [b for b in (p.get("urgency"), p.get("certainty")) if b and b != "Unknown"]
            out.append(Event(
                id=str(p.get("id") or f.get("id")),
                source="nws",
                kind="weather",
                title=event,
                time=issued,
                severity=sev,
                points=points,
                summary=(p.get("headline") or "") + (" (" + ", ".join(bits) + ")" if bits else ""),
                place=p.get("areaDesc") or "",
                url=p.get("@id") or f.get("id") or "",
                expires=ends,
                tier_hint=unplaced_tier,
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return out
