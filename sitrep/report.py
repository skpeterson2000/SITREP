"""Reporting an event on GhostNet: always by a person pressing send.

SITREP composes a short plain-language line from an event, the operator
reads and edits it, and only their press hands it to GHOST, which hands it
to JS8Call. Nothing here sends on its own: there is no timer, no rule, and
no feed that can start a transmission.

The limits keep the net clear in ordinary use: each event goes out once,
only events at or above a chosen severity, and no more than a few reports
an hour. The emergency switch lifts those three limits for a set time, for
the operator acting under 47 CFR 97.403; it does not make anything
automatic, and every display shows a banner while it is on. @GSTFLASH,
which the plan says any station hearing must relay at once, can be sent
only with its own confirmation.

Every transmission handed to GHOST, and every refusal, goes to the log and
to reports.jsonl in the state folder, with its full text.
"""

import json
import logging
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request

from .fetch import USER_AGENT

log = logging.getLogger("sitrep.report")

FLASH = "@GSTFLASH"
GROUP = re.compile(r"^@[A-Z0-9]{2,16}$")
# What JS8Call's free text carries; anything else is dropped, not guessed at.
NOT_JS8 = re.compile(r"[^A-Z0-9 .,/?+\-!():]")
SPACE = re.compile(r"\s+")


RX_ONLY = ("this is a receive-only station: it never transmits"
           " (station.receive_only in sitrep.toml)")


class Refused(Exception):
    """The report was not sent; the message says why, for the operator."""


def clean(text):
    """A line JS8Call can send: accents to their plain letters, upper case,
    anything else dropped, and the spaces that leaves squeezed out."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).upper()
    return SPACE.sub(" ", NOT_JS8.sub(" ", text)).strip()


GROUP_WORD = re.compile(r"^(?:@[A-Z0-9]+\s+)+")


def compose(ev, units="mi"):
    """The suggested body for an event: what, where, and whose report it
    is. Not the station's position: the operator adds that if they mean to.
    A GhostNet message heard on the air is passed on as what was said and
    who said it, without the group it was sent to (the operator picks the
    group this line goes to)."""
    if ev["source"] == "op25":
        # Nothing suggested: P25 gives only who keyed up, and passing on
        # what public safety radio carried is the operator's own words to
        # write, not a retransmission (DESIGN.md, P25).
        return ""
    if ev["source"] == "manual":
        summary = ev.get("summary") or ""
        how = "WITNESSED" if "witnessed" in summary else summary.replace(
            "Entered here, received from ", "PER ").rstrip(".")
        parts = [ev["title"]]
        if ev.get("place"):
            parts.append(ev["place"])
        return clean(", ".join(parts) + " " + how)
    if ev["source"] == "ghost":
        sender = (ev.get("place") or "").upper()
        said = ev["title"].upper()
        if sender and said.startswith(sender + " "):
            said = said[len(sender) + 1:]
        said = GROUP_WORD.sub("", said.strip())
        return clean("%s, HEARD FROM %s" % (said, sender) if sender else said)
    parts = [ev["title"]]
    place = (ev.get("place") or "").split(";")[0].strip()
    if place and place.upper() not in ev["title"].upper() and len(place) <= 40:
        parts.append(place)
    parts.append("PER " + ev["source"].upper())
    return clean(" ".join(parts))


def post_json(url, obj, timeout=10.0):
    body = json.dumps(obj).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8", "replace"))
        except ValueError:
            return {"error": "GHOST answered HTTP %d" % e.code}
    except (OSError, ValueError) as e:
        return {"error": "cannot reach GHOST at %s: %s" % (url, e)}


class Reporter:
    def __init__(self, cfg, ghost_url, state_dir, clock=None, poster=None, receive_only=False):
        # Receive-only is a hard switch above report.enabled: nothing turns
        # it off at run time, and every way to transmit checks it first.
        self.receive_only = bool(receive_only)
        self.enabled = bool(cfg["enabled"])
        self.groups = [g.upper() for g in cfg["groups"]]
        self.min_severity = int(cfg["min_severity"])
        self.max_per_hour = int(cfg["max_per_hour"])
        self.max_chars = int(cfg["max_chars"])
        self.allow_from = set(cfg["allow_from"])
        self.emergency_minutes = float(cfg["emergency_minutes"])
        self.send_url = ghost_url.rstrip("/") + "/api/js8/send"
        self.state_dir = state_dir
        self.clock = clock or time.time
        self.poster = poster or post_json
        self.sent = []                  # [{"time", "key", "text"}], newest last
        self.emergency_until = 0.0
        self.emergency_by = ""
        self._lock = threading.Lock()
        for g in self.groups:
            if not GROUP.match(g) or g == FLASH:
                raise ValueError("report.groups: %r is not a group SITREP may send to"
                                 " (@GSTFLASH has its own confirmation)" % g)

    # --- state the page shows ---

    def emergency(self, now=None):
        if self.receive_only:
            return False
        now = self.clock() if now is None else now
        return now < self.emergency_until

    def allowed(self, client):
        return not self.receive_only and self.enabled and client in self.allow_from

    def status(self, client, now=None):
        now = self.clock() if now is None else now
        hour = [s for s in self.sent if now - s["time"] < 3600]
        return {
            "receive_only": self.receive_only,
            "enabled": self.enabled and not self.receive_only,
            "can_send": self.allowed(client),
            "groups": self.groups + [FLASH],
            "min_severity": self.min_severity,
            "max_per_hour": self.max_per_hour,
            "sent_this_hour": len(hour),
            "max_chars": self.max_chars,
            "emergency": self.emergency(now),
            "emergency_until": self.emergency_until if self.emergency(now) else None,
            "emergency_by": self.emergency_by if self.emergency(now) else "",
            "sent_keys": sorted({s["key"] for s in self.sent if s["key"]}),
            "recent": [{"time": s["time"], "text": s["text"]} for s in self.sent[-5:]][::-1],
        }

    # --- what the operator does ---

    def set_emergency(self, on, client, now=None):
        now = self.clock() if now is None else now
        if self.receive_only:
            raise Refused(RX_ONLY)
        if not self.allowed(client):
            raise Refused("this display may not change emergency operation")
        with self._lock:
            if on:
                self.emergency_until = now + self.emergency_minutes * 60
                self.emergency_by = client
            else:
                self.emergency_until = 0.0
                self.emergency_by = ""
        log.warning("EMERGENCY OPERATION %s from %s%s", "ON" if on else "OFF", client,
                    " for %d min" % self.emergency_minutes if on else "")
        self._record({"time": now, "client": client,
                      "emergency": "on" if on else "off"})

    def send(self, client, group, body, event=None, flash_confirmed=False, now=None):
        """Check, then hand one line to GHOST. Raises Refused with the reason."""
        now = self.clock() if now is None else now
        group = (group or "").strip().upper()
        body = clean(body)
        key = event["key"] if event else ""
        try:
            if self.receive_only:
                raise Refused(RX_ONLY)
            if not self.allowed(client):
                raise Refused("this display may not transmit; report.allow_from"
                              " names the ones that may")
            if group != FLASH and group not in self.groups:
                raise Refused("%s is not one of the groups in report.groups" % (group or "no group"))
            if group == FLASH and not flash_confirmed:
                raise Refused("@GSTFLASH is emergency traffic every station relays at once;"
                              " confirm it as FLASH to send it")
            if not body:
                raise Refused("nothing to send")
            text = "%s %s" % (group, body)
            if len(text) > self.max_chars:
                raise Refused("%d characters is over report.max_chars (%d): JS8 sends"
                              " about 13 a frame, so long lines hold the band"
                              % (len(text), self.max_chars))
            with self._lock:
                emergency = self.emergency(now)
                if not emergency:
                    if event is not None and event["severity"] < self.min_severity:
                        raise Refused("this event is below report.min_severity")
                    if key and any(s["key"] == key for s in self.sent):
                        raise Refused("this event has already been reported")
                    hour = [s for s in self.sent if now - s["time"] < 3600]
                    if len(hour) >= self.max_per_hour:
                        raise Refused("%d reports in the last hour is report.max_per_hour"
                                      % len(hour))
                # Held under the lock so two presses cannot both pass the cap.
                self.sent.append({"time": now, "key": key, "text": text})
            ans = self.poster(self.send_url, {"text": text})
            if not isinstance(ans, dict) or ans.get("error") or "sent" not in ans:
                with self._lock:
                    self.sent = [s for s in self.sent if not (s["time"] == now and s["text"] == text)]
                why = ans.get("error") if isinstance(ans, dict) else "no answer"
                raise Refused("GHOST did not take it: %s" % why)
        except Refused as e:
            log.info("report refused (%s): %s", client, e)
            self._record({"time": now, "client": client, "event": key, "group": group,
                          "text": body, "refused": str(e)})
            raise
        log.warning("TRANSMIT via GHOST from %s%s: %s", client,
                    " (emergency)" if emergency else "", text)
        self._record({"time": now, "client": client, "event": key, "text": text,
                      "emergency": emergency, "sent": True})
        return {"sent": text, "emergency": emergency}

    def _record(self, row):
        if self.state_dir is None:
            return
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            with (self.state_dir / "reports.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        except OSError as e:
            log.error("cannot write the report log in %s: %s", self.state_dir, e)
