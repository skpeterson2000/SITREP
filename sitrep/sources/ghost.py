"""GhostNet traffic heard by this station's own radio, through GHOST.

GHOST (KC9SP's GhostNet program) talks to JS8Call over JS8Call's API and
serves what has been heard at /api/js8/heard. SITREP asks GHOST rather than
JS8Call, so there is one JS8Call client, not two. GHOST is a neighbor on
this network: nothing here goes to the internet.

Only lines addressed to the plan's groups are taken: @GHOSTNET, @GSTFLASH
and the regional @GN groups. @GSTFLASH is emergency FLASH traffic, which
the plan says to relay at once, so it is extreme. Check-ins and heartbeats
are info; anything else on the net is minor. A message goes on the map at
the sender's grid square when JS8Call has heard one from them.
"""

import hashlib
import json
import re

from .. import geo
from ..events import Event
from ..fetch import FetchError

PATH = "/api/js8/heard"
GROUPS = ("@GSTFLASH", "@GHOSTNET", "@GN")
SENDER = re.compile(r"^\s*([A-Z0-9/]+):\s*(.*)$", re.S)
ROUTINE = re.compile(r"\b(CHECKING IN|CHECK IN|HB|HEARTBEAT|SNR)\b")


def url(base):
    return base.rstrip("/") + PATH


def group_of(text):
    up = (text or "").upper()
    for g in GROUPS:
        i = up.find(g)
        if i >= 0:
            m = re.match(r"@[A-Z0-9]+", up[i:])
            return m.group(0) if m else g
    return None


def severity(group, text):
    if group == "@GSTFLASH":
        return 4
    if ROUTINE.search((text or "").upper()):
        return 0
    return 1


FOLD_S = 6 * 3600      # the relay's window too (sitrep/relay.py)
SPACES = re.compile(r"\s+")


def words(said):
    """What two hearings are compared on: the words after the sender, upper
    case, spaces squeezed. The group stays in: the same words to @GSTFLASH
    and to @GHOSTNET are two messages."""
    return SPACES.sub(" ", (said or "").upper()).strip()


def parse(body, now=None):
    """One event per message. The same words heard from several stations
    within FOLD_S are one event: the first station heard is its origin,
    and the others are listed as relaying it. The event keeps the origin's
    time, place and id, so a later relay does not make it new again."""
    data = json.loads(body)
    if data.get("error"):
        # GHOST is up but JS8Call is not, or its API is off: GHOST says which.
        raise FetchError(data["error"])
    calls = data.get("calls") or {}
    heard = []
    for row in data.get("ghostnet") or []:
        try:
            # JS8Call ends a complete message with \u2662; it is not the text.
            text = str(row.get("TEXT") or "").replace("\u2662", " ").strip()
            group = group_of(text)
            if not text or group is None:
                continue
            m = SENDER.match(text.upper())
            sender, said = (m.group(1), m.group(2).strip()) if m else ("", text)
            heard.append((float(row["UTC"]) / 1000.0, sender, words(said), group, row))
        except (KeyError, TypeError, ValueError):
            continue
    heard.sort(key=lambda h: h[0])

    messages = []           # [origin hearing, [(time, relaying station), ...]]
    latest = {}             # words -> the message they last folded into
    for h in heard:
        t, sender, said, _, _ = h
        msg = latest.get(said)
        if msg is not None and t - msg[0][0] <= FOLD_S:
            origin = msg[0][1]
            if sender and sender != origin and sender not in [r[1] for r in msg[1]]:
                msg[1].append((t, sender))
            continue
        msg = [h, []]
        messages.append(msg)
        latest[said] = msg

    out = []
    for (t, sender, said, group, row), relays in messages:
        grid = (calls.get(sender) or {}).get("GRID") or ""
        pos = geo.maidenhead(grid)
        bits = []
        if row.get("FREQ"):
            bits.append("%.4f MHz" % (float(row["FREQ"]) / 1e6))
        if row.get("SNR") is not None:
            bits.append("SNR %+d dB" % int(row["SNR"]))
        if grid:
            bits.append("grid " + grid)
        summary = "Heard on JS8Call, to %s. %s" % (group, ", ".join(bits))
        if relays:
            summary += ". Relayed by " + ", ".join(
                "%s (%s later)" % (call, _later(rt - t)) for rt, call in relays)
        out.append(Event(
            id=hashlib.sha1(("%s|%s" % (row["UTC"], row.get("TEXT"))).encode("utf-8")).hexdigest()[:16],
            source="ghost",
            kind="ghostnet",
            title="%s %s" % (sender, said) if sender else said,
            time=t,
            severity=severity(group, said),
            points=[pos] if pos else [],
            summary=summary,
            place=sender,
            tier_hint="regional",
            relayed_by=[call for _, call in relays],
        ))
    return out


def _later(seconds):
    m = int(round(seconds / 60))
    return "%d min" % m if m < 90 else "%.1f h" % (seconds / 3600)
