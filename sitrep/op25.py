"""P25 activity from OP25's web terminal: who is talking, whether it is
encrypted, and whether a radio has pressed its emergency button.

OP25 (boatbod's, and KC9SP's fork of it) serves its HTTP terminal when
started with terminal_type "http:<host>:<port>". SITREP posts the same
request OP25's own page does, [{"command": "update", "arg1": 0, "arg2": 0}],
and reads the channel_update in the answer: per receiver, the talkgroup,
its tag, the system, the source radio, and the encrypted and emergency
flags. It never asks for the call log, because OP25 empties that log for
whoever reads it, and its own page would lose it.

What this can and cannot say: OP25 reports metadata, not what was said
and not where. So SITREP shows which talkgroups are busy, emergency
button presses, and when everything heard is encrypted. A talkgroup is put
on the map only where the talkgroup directory places it (talkgroups.py:
OP25's tags files, TowerWitch's import, and [[talkgroups]] in sitrep.toml). Incident types and addresses are in the audio, and
SITREP does not transcribe it.

OP25 decodes on its own Pi. This only asks it over the network, a few
seconds apart, which costs that Pi almost nothing.
"""

import json
import logging
import threading
import time
import urllib.error
import urllib.request

from .events import Event
from .fetch import USER_AGENT
from .talkgroups import Directory

log = logging.getLogger("sitrep.op25")

UPDATE = [{"command": "update", "arg1": 0, "arg2": 0}]
CALL_GAP_S = 8          # a talkgroup silent this long has ended its call
ALL_ENCRYPTED_MIN = 5   # calls needed before "everything is encrypted" is said


def post_update(url, timeout=3.0):
    req = urllib.request.Request(url, data=json.dumps(UPDATE).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "[]")


def channels(messages):
    """The busy channels in one answer from OP25: dicts with tgid, tag,
    system, srcaddr, srctag, encrypted, emergency. Idle receivers and the
    control channel have no talkgroup and are left out."""
    out = []
    for m in messages if isinstance(messages, list) else []:
        if not isinstance(m, dict) or m.get("json_type") != "channel_update":
            continue
        for cid in m.get("channels") or []:
            ch = m.get(str(cid))
            if not isinstance(ch, dict):
                continue
            tgid = ch.get("tgid")
            if not tgid:
                continue
            out.append({"tgid": int(tgid), "tag": str(ch.get("tag") or "").strip(),
                        "system": str(ch.get("system") or "").strip(),
                        "srcaddr": int(ch.get("srcaddr") or 0),
                        "srctag": str(ch.get("srctag") or "").strip(),
                        "encrypted": bool(ch.get("encrypted")),
                        "emergency": bool(ch.get("emergency"))})
    return out


class Monitor:
    """Polls OP25 every few seconds, joins what it sees into calls, and
    hands the store a summary: one event per busy talkgroup, and one per
    emergency button press."""

    name = "op25"
    label = "P25"

    def __init__(self, url, store, talkgroups=None, interval=3.0, window_min=30,
                 clock=None, getter=None, directory=None):
        self.url = url.rstrip("/") + "/"
        self.store = store
        self.directory = directory or Directory(manual=talkgroups)
        self._next_refresh = 0.0
        self.interval = max(1.0, float(interval))
        self.window = float(window_min) * 60
        self.clock = clock or time.time
        self.getter = getter or post_update
        self.calls = []             # dicts: tgid, tag, system, start, end, encrypted, emergency, units
        self.open = {}              # tgid -> the call still going
        self.last_ok = None
        self.last_error = None
        self.failures = 0
        self._stop = threading.Event()
        self._lock = threading.Lock()

    # --- one poll ---

    def poll(self, now=None):
        now = self.clock() if now is None else now
        try:
            busy = channels(self.getter(self.url))
        except (urllib.error.URLError, OSError, ValueError) as e:
            self.failures += 1
            if self.failures == 1 or self.failures % 100 == 0:
                log.warning("cannot reach OP25 at %s: %s (keeping the last picture)", self.url, e)
            self.last_error = "cannot reach OP25 at %s: %s" % (self.url, getattr(e, "reason", e))
            return False
        if self.failures:
            log.info("OP25 back after %d failed polls", self.failures)
        self.failures, self.last_error, self.last_ok = 0, None, now
        with self._lock:
            for ch in busy:
                call = self.open.get(ch["tgid"])
                if call is None or now - call["end"] > CALL_GAP_S:
                    call = {"tgid": ch["tgid"], "tag": ch["tag"], "system": ch["system"],
                            "start": now, "end": now, "encrypted": False, "emergency": False,
                            "units": []}
                    self.calls.append(call)
                    self.open[ch["tgid"]] = call
                call["end"] = now
                call["tag"] = ch["tag"] or call["tag"]
                call["encrypted"] |= ch["encrypted"]
                if ch["emergency"] and not call["emergency"]:
                    call["emergency"] = True
                    log.warning("P25 emergency: %s on %s (%s)",
                                ch["srctag"] or ch["srcaddr"], ch["tag"] or ch["tgid"], ch["system"])
                unit = ch["srctag"] or (str(ch["srcaddr"]) if ch["srcaddr"] else "")
                if unit and unit not in call["units"]:
                    call["units"].append(unit)
            cutoff = now - self.window
            self.calls = [c for c in self.calls if c["end"] >= cutoff]
            self.open = {t: c for t, c in self.open.items() if c["end"] >= cutoff}
        if now >= self._next_refresh:
            self._next_refresh = now + 60
            try:
                self.directory.refresh()
            except Exception:
                log.exception("talkgroup directory refresh failed")
        self.store.replace("op25", self.events(now), now)
        return True

    # --- what it says ---

    def heard(self, now=None):
        """Counts over the window: calls, encrypted calls, emergencies."""
        with self._lock:
            calls = list(self.calls)
        return {"calls": len(calls), "encrypted": sum(c["encrypted"] for c in calls),
                "emergencies": sum(c["emergency"] for c in calls),
                "minutes": int(self.window // 60)}

    def all_encrypted(self):
        h = self.heard()
        return h["calls"] >= ALL_ENCRYPTED_MIN and h["encrypted"] == h["calls"]

    def events(self, now):
        with self._lock:
            calls = list(self.calls)
        by_tg = {}
        for c in calls:
            by_tg.setdefault(c["tgid"], []).append(c)
        out = []
        for tgid, cs in by_tg.items():
            last = max(cs, key=lambda c: c["end"])
            place = self.directory.get(tgid)
            label = self.directory.label(tgid, last["tag"])
            about = self.directory.details(tgid)
            known_enc = place.get("encrypted")
            clear = [c for c in cs if not c["encrypted"]]
            points = []
            if place.get("lat") is not None and place.get("lon") is not None:
                points = [(float(place["lat"]), float(place["lon"]))]
            enc = len(cs) - len(clear)
            out.append(Event(
                id="tg-%d" % tgid,
                source="op25",
                kind="radio",
                title="%s: %d call%s in %d min" % (label, len(cs), "" if len(cs) == 1 else "s",
                                                   self.window // 60),
                time=last["end"],
                severity=0,
                points=points,
                summary="Talkgroup %d on %s%s.%s%s Last heard %s." % (
                    tgid, last["system"] or "P25", " (" + about + ")" if about else "",
                    " %d of them encrypted." % enc if enc else "",
                    " RadioReference lists it as encrypted." if known_enc and not enc else "",
                    time.strftime("%H:%M:%SZ", time.gmtime(last["end"]))),
                place=place.get("area", ""),
                expires=last["end"] + self.window,
                tier_hint="local",
            ))
            for c in cs:
                if not c["emergency"]:
                    continue
                out.append(Event(
                    id="em-%d-%d" % (tgid, int(c["start"])),
                    source="op25",
                    kind="radio",
                    title="Emergency button on %s" % label,
                    time=c["start"],
                    severity=3,
                    points=points,
                    summary="A radio on talkgroup %d (%s) sent the P25 emergency flag. Units "
                            "heard on the call: %s. This is the flag only; what was said is "
                            "not shown." % (tgid, c["system"] or "P25", ", ".join(c["units"]) or "unknown"),
                    place=place.get("area", ""),
                    expires=c["end"] + self.window,
                    tier_hint="local",
                ))
        return out

    # --- the same face as a Source, for the bar ---

    def status(self, now=None):
        now = self.clock() if now is None else now
        h = self.heard()
        if self.last_ok is None:
            state = "waiting" if self.last_error is None else "down"
        elif self.last_error or now - self.last_ok > 10 * self.interval:
            state = "stale"
        elif self.all_encrypted():
            state = "encrypted"
        else:
            state = "live"
        note = None
        if state == "encrypted":
            note = ("All %d calls heard in the last %d min were encrypted. OP25 cannot decode "
                    "them, so P25 adds nothing here but activity." % (h["calls"], h["minutes"]))
        elif h["calls"] and h["encrypted"]:
            note = "%d of %d calls in the last %d min were encrypted." % (
                h["encrypted"], h["calls"], h["minutes"])
        return {"name": self.name, "label": self.label, "state": state,
                "events": self.store.count(self.name, now), "last_ok": self.last_ok,
                "error": self.last_error, "note": note, "heard": h}

    def _run(self):
        while not self._stop.is_set():
            self.poll()
            self._stop.wait(self.interval if not self.failures else min(60, self.interval * 10))

    def start(self):
        threading.Thread(target=self._run, name="src-op25", daemon=True).start()

    def stop(self):
        self._stop.set()
