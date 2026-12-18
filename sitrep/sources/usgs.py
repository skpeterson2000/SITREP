"""USGS earthquakes, from the GeoJSON summary feeds.

https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php

Severity is by magnitude, raised to USGS's own PAGER alert level when that
is higher: PAGER estimates casualties and losses, which is what a moderate
quake under a city has and a strong one under the ocean does not.
"""

import json

from ..events import Event

FEED = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/%s.geojson"
PAGER = {"green": 1, "yellow": 2, "orange": 3, "red": 4}
# The USGS's own meaning of each PAGER level, shortly.
PAGER_SAYS = {"green": "little or no harm expected", "yellow": "some casualties and damage possible, a local response",
              "orange": "significant casualties and damage likely, a national response",
              "red": "high casualties and extensive damage probable, an international response"}


def row(label, text):
    return {"label": label, "text": text}


def by_magnitude(mag):
    if mag is None:
        return 0
    if mag >= 7.0:
        return 4
    if mag >= 6.0:
        return 3
    if mag >= 5.0:
        return 2
    if mag >= 4.0:
        return 1
    return 0


def parse(body, now=None):
    data = json.loads(body)
    out = []
    for f in data.get("features") or []:
        try:
            p = f["properties"]
            lon, lat = f["geometry"]["coordinates"][:2]
            depth = f["geometry"]["coordinates"][2] if len(f["geometry"]["coordinates"]) > 2 else None
            mag = p.get("mag")
            mag = None if mag is None else float(mag)
            sev = max(by_magnitude(mag), PAGER.get(p.get("alert") or "", 0))
            bits = []
            if depth is not None:
                bits.append("depth %.0f km" % float(depth))
            if p.get("tsunami"):
                bits.append("tsunami flag set: check the tsunami warning centers")
            if p.get("felt"):
                bits.append("%d felt reports" % int(p["felt"]))
            if p.get("alert"):
                bits.append("PAGER %s" % p["alert"])
            det = []
            if mag is not None:
                det.append(row("Magnitude", "%g%s" % (mag, " (" + str(p["magType"]) + ")" if p.get("magType") else "")))
            if depth is not None:
                det.append(row("Depth", "%.0f km (%.0f mi)" % (float(depth), float(depth) / 1.609344)))
            det.append({"label": "Origin time", "time": float(p["time"]) / 1000.0})
            if p.get("mmi") is not None:
                det.append(row("Strongest shaking", "intensity %.1f, estimated (Mercalli, USGS ShakeMap)" % float(p["mmi"])))
            if p.get("cdi") is not None:
                det.append(row("Felt as", "intensity %.1f at most, by people's reports" % float(p["cdi"])))
            if p.get("felt"):
                det.append(row("Felt reports", "%d" % int(p["felt"])))
            if p.get("alert"):
                det.append(row("PAGER", "%s: %s" % (p["alert"], PAGER_SAYS.get(p["alert"], "the USGS's estimate of harm"))))
            det.append(row("Tsunami", "flag set by the USGS: check the tsunami warning centers" if p.get("tsunami")
                           else "no flag set by the USGS"))
            if p.get("sig") is not None:
                det.append(row("Significance", "%d on the USGS's scale (600 and up is a significant earthquake)" % int(p["sig"])))
            if p.get("status"):
                det.append(row("Review", "reviewed by a seismologist" if p["status"] == "reviewed"
                               else "automatic, not yet reviewed" if p["status"] == "automatic" else str(p["status"])))
            out.append(Event(
                details=det,
                id=str(f["id"]),
                source="usgs",
                kind="quake",
                title=p.get("title") or ("M %s earthquake" % mag),
                time=float(p["time"]) / 1000.0,
                severity=sev,
                points=[(float(lat), float(lon))],
                summary="; ".join(bits),
                place=p.get("place") or "",
                url=p.get("url") or "",
            ))
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return out
