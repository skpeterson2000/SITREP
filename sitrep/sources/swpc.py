"""NOAA Space Weather Prediction Center: the planetary K index and SWPC's
alerts, watches and warnings.

https://services.swpc.noaa.gov/products/

Space weather has no place on the map: it is the whole sunlit or polar sky,
so its events are Global with no marker. Severity follows the NOAA scales
(G for geomagnetic storms, S for radiation, R for radio blackouts): levels
1 to 3 are minor, moderate and severe, and 4 and 5 are both extreme.
"""

import json
import re
import time

from .. import timeparse
from ..events import Event

KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
ALERTS_URL = "https://services.swpc.noaa.gov/products/alerts.json"
ALERT_HOURS = 24

SCALE = re.compile(r"NOAA Scale:\s*([GSR])([1-5])\b(?:\s*-\s*(\w+))?", re.I)
HEADLINE = re.compile(r"^(ALERT|WARNING|WATCH|EXTENDED WARNING|CANCEL WARNING|CANCEL WATCH|SUMMARY):\s*(.+)$", re.M)
SERIAL = re.compile(r"Serial Number:\s*(\d+)")


def _rows(data):
    """The K index rows as dicts. SWPC has sent both a header row followed
    by lists and a list of objects; either is read."""
    if not data:
        return []
    if isinstance(data[0], dict):
        return data
    head = data[0]
    return [dict(zip(head, r)) for r in data[1:]]


def g_scale(kp):
    """The G level a Kp reaches: Kp 5 is G1, up to Kp 9 at G5. 0 below storm."""
    if kp is None or kp < 5:
        return 0
    return min(5, int(kp) - 4)


def parse_kp(body, now=None):
    rows = _rows(json.loads(body))
    latest = None
    for r in rows:
        try:
            t = timeparse.iso(r["time_tag"])
            kp = float(r["Kp"])
        except (KeyError, TypeError, ValueError):
            continue
        if t is not None and (latest is None or t > latest[0]):
            latest = (t, kp)
    if latest is None:
        return []
    t, kp = latest
    g = g_scale(kp)
    if g == 0:
        title = "Kp %.2g: no geomagnetic storm" % kp
    else:
        title = "Kp %.2g: G%d geomagnetic storm" % (kp, g)
    # One event, always present, so the page can show the current Kp; it
    # stays "info" until a storm, and expires after the next 3-hour slot.
    return [Event(
        id="kp",
        source="swpc_kp",
        kind="space",
        title=title,
        time=t,
        severity=min(4, g),
        summary="Planetary K index, 3-hour period starting %s UTC; Kp 5 and above"
                " is a storm, and HF propagation at high latitudes suffers."
                % time_label(t),
        url="https://www.swpc.noaa.gov/products/planetary-k-index",
        expires=t + 6 * 3600,
        tier_hint="global",
    )]


def time_label(t):
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(t))


def parse_alerts(body, now=None):
    now = time.time() if now is None else now
    out = []
    for a in json.loads(body) or []:
        try:
            msg = a.get("message") or ""
            t = timeparse.iso(a.get("issue_datetime"))
            if t is None or now - t > ALERT_HOURS * 3600:
                continue
            head = HEADLINE.search(msg.replace("\r", ""))
            if head is None:
                continue
            kind, text = head.group(1).title(), head.group(2).strip()
            scale = SCALE.search(msg)
            sev = 0
            label = ""
            if scale:
                level = int(scale.group(2))
                sev = min(4, level)
                label = "%s%d " % (scale.group(1).upper(), level)
            if kind == "Summary" and not scale:
                sev = 0
            serial = SERIAL.search(msg)
            out.append(Event(
                id="%s-%s" % (a.get("product_id", "?"), serial.group(1) if serial else int(t)),
                source="swpc",
                kind="space",
                title="%s%s: %s" % (label, kind, text),
                time=t,
                severity=sev,
                summary=_body(msg),
                url="https://www.swpc.noaa.gov/products/alerts-watches-and-warnings",
                tier_hint="global",
            ))
        except (AttributeError, TypeError, ValueError):
            continue
    return out


def _body(msg):
    """The message after its header lines, squeezed to one paragraph."""
    lines = [ln.strip() for ln in msg.replace("\r", "").split("\n")]
    keep = [ln for ln in lines if ln and not ln.startswith(("Space Weather Message Code",
                                                             "Serial Number", "Issue Time"))]
    text = " ".join(keep)
    return text[:600]
