"""The armed @GSTFLASH relay: a stub. It cannot be armed.

What it is for: the GhostNet plan says any station hearing @GSTFLASH
relays it at once by any means. The proposal (DESIGN.md, Armed FLASH
relay) is that while the operator has emergency operation on and has also
armed the relay, SITREP re-sends FLASH traffic heard through GHOST
automatically.

What it does today: it watches. Every FLASH line the GhostNet source
hears is put through the rules a built relay would apply, and the ones it
would have sent are kept as a dry run, shown on the page and logged as
"would relay". Nothing is ever handed to GHOST from here: this module
does not import the sender, and arm() refuses. The dry run is there so the
open questions in DESIGN.md can be answered from what this station really
hears, before anything transmits on its own.
"""

import hashlib
import logging
import re

log = logging.getLogger("sitrep.relay")

BUILT = False
FLASH = "@GSTFLASH"
KEEP = 50                       # dry-run rows kept
SENDER = re.compile(r"^\s*([A-Z0-9/]+):\s*(.*)$", re.S)
# JS8Call ends a complete message with this; a line without it may be a
# fragment still arriving. (To confirm against JS8Call: see DESIGN.md.)
EOM = "♢"


class NotBuilt(Exception):
    pass


def body_of(text):
    """The FLASH line without who sent it and without the end marker:
    what a relay would compare and resend."""
    up = (text or "").upper().replace(EOM, " ").strip()
    m = SENDER.match(up)
    if m:
        up = m.group(2)
    i = up.find(FLASH)
    if i < 0:
        return None
    return re.sub(r"\s+", " ", up[i + len(FLASH):]).strip() or None


def fingerprint(body):
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:12]


class Relay:
    def __init__(self, own_call="", window_s=6 * 3600):
        # own_call: this station's callsign, so its own FLASH is never
        # relayed. A built relay would read it from JS8Call through GHOST.
        self.own_call = own_call.upper()
        self.window_s = window_s
        self.seen = {}              # fingerprint -> first heard, epoch seconds
        self.dry_run = []           # what a built relay would have sent

    def arm(self, *_, **__):
        raise NotBuilt("the FLASH relay is not built; it watches and records only")

    def armed(self, now=None):
        return False

    def observe(self, events, now, own_sent=()):
        """Put each FLASH event from the GhostNet source through a built
        relay's rules, recording only. own_sent is the text of reports this
        station sent, so it never relays itself back."""
        mine = {fingerprint(b) for b in (body_of(t) for t in own_sent) if b}
        for ev in events:
            if ev.source != "ghost" or FLASH not in ev.title.upper():
                continue
            sender = (ev.place or "").upper()
            body = body_of(ev.title)
            if body is None:
                continue
            fp = fingerprint(body)
            why = None
            if self.own_call and sender == self.own_call:
                why = "our own transmission"
            elif fp in mine:
                why = "a line this station sent"
            elif fp in self.seen and ev.time - self.seen[fp] < self.window_s:
                why = "already heard (relayed by another station, or repeated)"
            first = fp not in self.seen
            self.seen.setdefault(fp, ev.time)
            if why is not None:
                if first:
                    log.info("relay dry run: would not relay %r from %s: %s", body, sender, why)
                continue
            row = {"time": ev.time, "heard_from": sender, "text": FLASH + " " + body,
                   "fingerprint": fp, "noted": now}
            self.dry_run.append(row)
            self.dry_run = self.dry_run[-KEEP:]
            log.warning("relay dry run: WOULD RELAY %r heard from %s (not sent: relay not built)",
                        row["text"], sender)
        cutoff = now - self.window_s
        self.seen = {k: v for k, v in self.seen.items() if v >= cutoff}

    def status(self):
        return {"built": BUILT, "armed": False,
                "would_relay": list(reversed(self.dry_run[-10:]))}
