"""The dongle scheduler's calibration suggestions, on the receiver meters.

Switchboard's dongle_scheduler.py, on the OP25 Pi, gives OP25 its dongles
and keeps a profile of each dongle, antenna and site. When a dongle hears
the control channel far enough off frequency, it suggests a correction,
and never makes one by itself: a live retune costs OP25 about 10 s of
poor decoding (Scott, 2026-12-12: "fairly interruptive to good listening,
let's make that manually triggered").

Who may answer depends on where the screen is (Scott, 2026-12-12): "a
user listening on a remote web server should not be able to independently
trigger a calibration. If a person is close enough to change the dongles,
or the antennae, then, they're close enough to attend to a monitor or
access the control panel through ssh." And: "A remote user can alert an
inattentive agent, however. Human or otherwise."

So a screen at the unit (its browser on this machine) shows a suggestion
with its three answers: now, at the dongle's next start, or no. A remote
screen shows it read-only, with one thing to do: tell the unit. That
lights the suggestion on the unit's screen, which chimes and says so, and
puts a warning in the log, for whoever, or whatever, watches it. The server
decides which a screen is, from where its request comes from; a page
cannot claim to be at the unit. It can ask to be shown as remote
(?view=remote), which takes away and never gives.

The scheduler answers one JSON line per connection on 127.0.0.1:12000
(status, retune, dismiss). It is asked at most every ASK_EVERY_S, however
many screens show the meters, and only while one does.
"""

import ipaddress
import json
import logging
import socket
import threading
import time

log = logging.getLogger("sitrep.dongles")

ASK_EVERY_S = 10.0
TIMEOUT_S = 3.0
ALERT_AGAIN_S = 300.0       # a second "tell the unit" for the same suggestion, only after this
ANSWERS = ("now", "later", "dismiss")
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def check_address(addr):
    """The scheduler's control port, "HOST:PORT", on this machine: the
    scheduler listens on 127.0.0.1 only. Raises ValueError otherwise."""
    host, _, port = str(addr).rpartition(":")
    if host not in LOOPBACK or not port.isdigit() or not 0 < int(port) < 65536:
        raise ValueError('sources.op25.dongles must be the dongle scheduler\'s port on this machine, '
                         'e.g. "127.0.0.1:12000", or ""')
    return host, int(port)


def local(addr):
    """Whether a client address is this machine: loopback, or one of its
    own addresses (a browser here that opened SITREP by the LAN address).
    An address can be bound to only on the machine that has it."""
    try:
        ip = ipaddress.ip_address(str(addr).split("%")[0])
    except ValueError:
        return False
    if ip.is_loopback or (ip.version == 6 and ip.ipv4_mapped is not None and ip.ipv4_mapped.is_loopback):
        return True
    fam = socket.AF_INET6 if ip.version == 6 else socket.AF_INET
    try:
        with socket.socket(fam, socket.SOCK_DGRAM) as s:
            s.bind((str(ip), 0))
        return True
    except OSError:
        return False


def ask_port(addr, req, timeout=TIMEOUT_S):
    """One command to the scheduler, its answer."""
    with socket.create_connection(addr, timeout=timeout) as s:
        s.sendall((json.dumps(req) + "\n").encode())
        return json.loads(s.makefile().read() or "{}")


class Dongles:
    def __init__(self, addr, clock=None, asker=None):
        self.addr = check_address(addr) if asker is None else addr
        self.clock = clock or time.time
        self.ask = asker or (lambda req: ask_port(self.addr, req))
        self.lock = threading.Lock()
        self._status = (None, None)     # (when asked, its answer)
        self.why = None                 # why the scheduler is not answering, said once
        self.alerts = {}                # serial -> {"at", "ppm", "from"}

    def _said(self, why):
        if why == self.why:
            return
        self.why = why
        if why:
            log.warning("the dongle scheduler is not answering (%s): no calibration suggestions", why)
        else:
            log.info("the dongle scheduler is answering")

    def status(self, fresh=False):
        with self.lock:
            at, st = self._status
            if not fresh and at is not None and time.time() - at < ASK_EVERY_S:
                return st
        try:
            st = self.ask({"cmd": "status"})
            if not st.get("ok"):
                raise ValueError(st.get("error") or "it refused")
            self._said(None)
        except (OSError, ValueError) as e:
            self._said(str(e))
            st = None
        with self.lock:
            self._status = (time.time(), st)
        return st

    def suggestions(self):
        """Each suggestion now, with the job its dongle has and the antenna."""
        st = self.status()
        if not st:
            return []
        out = []
        for d in st.get("dongles", []):
            s = d.get("suggest")
            if s:
                out.append(dict(s, serial=d["serial"], job=d.get("job"), antenna=d.get("antenna"),
                                site=d.get("site")))
        return out

    def view(self, at_unit):
        """What a screen shows: the suggestions, whether it may answer them,
        and, for each, when the unit was told of it."""
        sug = self.suggestions()
        with self.lock:
            for s in sug:
                a = self.alerts.get(s["serial"])
                s["alerted"] = a["at"] if a and a["ppm"] == s["ppm"] else None
                if at_unit and a and a["ppm"] == s["ppm"]:
                    s["alerted_from"] = a["from"]
            live = {s["serial"] for s in sug}
            for serial in [k for k in self.alerts if k not in live]:
                del self.alerts[serial]
        return {"at_unit": bool(at_unit), "suggestions": sug}

    def answer(self, serial, how, client):
        """The unit's answer to a suggestion: now, later or dismiss."""
        if how not in ANSWERS:
            return {"ok": False, "error": "answer now, later or dismiss"}
        req = {"cmd": "dismiss", "serial": serial} if how == "dismiss" else \
            {"cmd": "retune", "serial": serial, "later": how == "later"}
        try:
            out = self.ask(req)
        except (OSError, ValueError) as e:
            self._said(str(e))
            return {"ok": False, "error": "the dongle scheduler did not answer: %s" % e}
        if out.get("ok"):
            log.info("calibration of dongle %s: %s, from the unit's screen (%s)", serial,
                     {"now": "set now", "later": "set for its next start", "dismiss": "dismissed"}[how], client)
            with self.lock:
                self.alerts.pop(serial, None)
        self.status(fresh=True)
        return out

    def alert(self, serial, client):
        """A screen telling the unit about a suggestion: lit on the unit's
        screen, and a warning in the log."""
        sug = next((s for s in self.suggestions() if s["serial"] == serial), None)
        if sug is None:
            return {"ok": False, "error": "nothing is suggested for dongle %s now" % serial}
        now = self.clock()
        with self.lock:
            a = self.alerts.get(serial)
            if a and a["ppm"] == sug["ppm"] and now - a["at"] < ALERT_AGAIN_S:
                return {"ok": True, "alerted": a["at"], "again": False}
            self.alerts[serial] = {"at": now, "ppm": sug["ppm"], "from": client}
        log.warning("a display at %s asks the unit's operator to look at dongle %s: the dongle scheduler "
                    "suggests ppm %+d in place of %+d (the control channel %+d Hz off). Answer on the unit's "
                    "screen, or over ssh: dongle_scheduler.py status", client, serial, sug["ppm"],
                    sug["from_ppm"], sug["offset_hz"])
        return {"ok": True, "alerted": now, "again": True}

    def spoken(self):
        """What the unit's screen says when it has been told."""
        return ("A listener asks for a look at a dongle calibration. "
                "It is on the receiver meters.")


class Demo:
    """The radio demo's scheduler: one made-up suggestion, answered in memory."""

    def __init__(self):
        self.sug = {"ppm": 2, "from_ppm": 0, "offset_hz": -1512, "expected_hz": 205,
                    "tuned_to": "857.2125 MHz", "since": 0}

    def __call__(self, req):
        cmd = req.get("cmd")
        if cmd == "status":
            return {"ok": True, "site": "Demo Tower", "dongles": [
                {"serial": "00000200", "antenna": "unknown", "site": "Demo Tower", "job": "control",
                 "suggest": self.sug},
                {"serial": "00000120", "antenna": "unknown", "site": "Demo Tower", "job": "wide", "suggest": None}]}
        if cmd in ("retune", "dismiss") and req.get("serial") == "00000200" and self.sug:
            self.sug = None
            return {"ok": True, "serial": "00000200"}
        return {"ok": False, "error": "nothing is suggested"}
