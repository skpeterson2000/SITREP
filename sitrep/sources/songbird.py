"""NOAA Weather Radio alerts heard by this station's own radio, through SongBird.

SongBird (KC9SP's radio program) keeps a standing watch on NOAA Weather Radio
with an SDR and reads the SAME header that goes out before every warning:
the event, the counties by FIPS code, and how long it is valid. It serves
what it has heard at /api/alerts. SongBird is a neighbor on this network, and
the alerts came over the air: nothing here goes to the internet, and a
warning still arrives when the internet is down.

Each alert is placed at the internal point of every county it names, from
the same Census table the NWS source uses. A code for a whole state, or a
marine zone, has no point and is shown as regional: it came from a
transmitter this station can hear.

Severity follows the event. The warnings that mean act now (tornado,
extreme wind, evacuation, shelter in place, the national alert, civil
danger, radiological, nuclear plant, hazardous materials, tsunami) are
extreme; other warnings and emergencies are severe; watches moderate;
statements minor; the weekly and monthly tests info.
"""

import hashlib
import json

from .. import geo
from ..events import Event
from ..fetch import FetchError

PATH = "/api/alerts?active=1"
EXTREME = {"TOR", "EWW", "EAN", "CDW", "EVI", "NUW", "RHW", "TSW", "HMW", "SPW"}
BY_CATEGORY = {"warning": 3, "emergency": 3, "watch": 2, "statement": 1, "test": 0, "administrative": 0}


def url(base):
    return base.rstrip("/") + PATH


def severity(alert):
    if alert.get("event") in EXTREME:
        return 4
    return BY_CATEGORY.get(alert.get("category"), 1)


def place(locations):
    """'Carlton County MN, northeast St. Louis County MN', from the county table."""
    table = geo.counties()
    names = []
    for loc in locations:
        hit = table.get(str(loc.get("fips", "")))
        if hit:
            name = "%s %s" % (hit[2], hit[3])
        elif loc.get("whole_state"):
            name = "all of state %s" % loc.get("state_fips", "?")
        else:
            name = str(loc.get("code", ""))
        names.append(((loc.get("part") or "") + " " + name).strip())
    return ", ".join(names)


def parse(body, now=None):
    data = json.loads(body)
    watch = data.get("watch") or {}
    if not watch.get("on"):
        raise FetchError("SongBird is not keeping a NOAA watch (start it with --watch noaa)")
    if watch.get("state") == "no radio":
        raise FetchError("SongBird's NOAA watch has no radio: %s" % (watch.get("reason") or "no reason given"))
    out = []
    for a in data.get("alerts") or []:
        try:
            if not a.get("active", True):
                continue
            locations = a.get("locations") or []
            bits = []
            if a.get("freq_hz"):
                bits.append("%.3f MHz" % (a["freq_hz"] / 1e6))
            if a.get("station"):
                bits.append("from " + a["station"])
            if int(a.get("times_heard") or 1) > 1:
                bits.append("heard %d times" % int(a["times_heard"]))
            det = [{"label": "Heard", "text": "on NOAA Weather Radio by SongBird, as the alert's own data burst"},
                   {"label": "Issued", "time": float(a["issued"])}, {"label": "Ends", "time": float(a["expires"])}]
            if a.get("freq_hz"):
                det.append({"label": "Frequency", "text": "%.3f MHz" % (a["freq_hz"] / 1e6)})
            if a.get("station"):
                det.append({"label": "Station", "text": str(a["station"])})
            if int(a.get("times_heard") or 1) > 1:
                det.append({"label": "Times heard", "text": "%d" % int(a["times_heard"])})
            out.append(Event(
                details=det,
                id=hashlib.sha1(str(a["raw"]).encode("utf-8")).hexdigest()[:16],
                source="songbird",
                kind="weather" if a.get("originator") == "WXR" else "alert",
                title=str(a.get("event_name") or a.get("event")),
                time=float(a["issued"]),
                severity=severity(a),
                points=geo.same_points([loc.get("code") for loc in locations]),
                counties=geo.same_fips([loc.get("code") for loc in locations]),
                states=geo.same_states([loc.get("code") for loc in locations]),
                summary="Heard on NOAA Weather Radio" + (", " + ", ".join(bits) if bits else "") + ".",
                place=place(locations),
                expires=float(a["expires"]),
                tier_hint="regional",
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return out
