"""Which SongBird SITREP uses: one already running on the network, or this unit's own.

SITREP serves information more than it creates it (Scott, 2026-12-13):
"when a remote unit on the network is using RAVEN, that should be the
RAVEN feed employed by SITREP by default. There can be a switch for local
raven ... That's the system design and splitting up the heat-generators
and power consumers across multiple cores and systems." A SongBird streaming
holds a dongle and about half a Pi 5 core, so the one doing the receiving
can be on another machine, and the display only shows what it hears.

The switch is never hidden. A remote SongBird may be busy with signal
sampling and other work of its own, and that is when the station is
wanted from this unit's own SongBird. Whether a dongle here is free is the
operator's knowledge, not something SITREP guesses at.

How a SongBird is found: every SongBird with a radio greets the suite's room
(HallPass) on udp/12348 every 5 s, by broadcast on each network it is on,
saying its address and machine name (SongBird's songbird/suite.py). A SongBird with
no radio says nothing, so a greeting means a SongBird that can hear. SITREP
listens for those greetings and sends nothing; it binds the port shared,
so HallPass on the same machine still hears them.

[songbird] from = "network" (the default) uses a SongBird heard greeting: the
one on [songbird] machine when that is named, otherwise the one in use for as
long as it is still heard, otherwise the first heard. When it goes quiet
the sources say so, and SITREP moves to another heard SongBird; it never
starts this unit's own in its place. from = "unit" uses SongBird on this
machine, http://127.0.0.1:7283, which SITREP may start and stop on demand
([listen] service).

An address written in [sources.songbird] url or [listen] url, rather than
"auto", is used as it is, whatever [songbird] says.
"""

import json
import logging
import socket
import threading
import time

log = logging.getLogger("sitrep.songbirds")

PORT = 12348            # HallPass's room, SongBird's songbird/suite.py HELLO_PORT
LOCAL_URL = "http://127.0.0.1:7283"
AUTO = "auto"
FROM = ("network", "unit")
STALE_S = 20.0          # four greetings missed
MEMBERS = ("songbird", "raven")    # "raven" from a unit not yet updated: its name until 2026-12-30
MAX_HEARD = 32          # a room is a handful of machines; more is noise


class NotHeard(Exception):
    """No SongBird to use now; the message says why."""


def greeting(data, sender=None):
    """A SongBird's greeting as {url, machine, state, holding}, or None for
    anything else heard on the port: another member, junk, a SongBird with no
    address."""
    try:
        body = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(body, dict) or body.get("hallpass") != 1 or body.get("member") not in MEMBERS:
        return None
    url = body.get("url")
    if not isinstance(url, str) or not url.startswith(("http://", "https://")) or len(url) > 200:
        return None
    machine = body.get("machine")
    machine = machine.strip()[:64] if isinstance(machine, str) and machine.strip() else (sender or "?")
    holding = body.get("holding") if isinstance(body.get("holding"), dict) else None
    return {"url": url.rstrip("/"), "machine": machine,
            "state": str(body.get("state") or "")[:200], "holding": holding}


class Finder:
    """The SongBirds heard greeting on the network, and which one is in use."""

    def __init__(self, machine="", port=PORT, clock=None):
        self.machine = str(machine or "").strip()
        self.port = int(port)
        self.clock = clock or time.time
        self.lock = threading.Lock()
        self.heard = {}             # url -> greeting, with "first" and "last" heard
        self.using = None           # the url in use
        self.error = None
        self.sock = None
        self._stop = threading.Event()

    # --- hearing ---

    def hear(self, data, sender=None, now=None):
        g = greeting(data, sender)
        if g is None:
            return False
        now = self.clock() if now is None else now
        with self.lock:
            had = self.heard.get(g["url"])
            if had is None and len(self.heard) >= MAX_HEARD:
                self._forget(now)
                if len(self.heard) >= MAX_HEARD:
                    return False
            g["first"] = had["first"] if had else now
            g["last"] = now
            self.heard[g["url"]] = g
        if had is None:
            log.info("SongBird heard on %s at %s", g["machine"], g["url"])
        return True

    def _forget(self, now):
        for url in [u for u, g in self.heard.items() if now - g["last"] > STALE_S * 3]:
            del self.heard[url]

    def current(self, now=None):
        """The SongBirds heard lately, first heard first."""
        now = self.clock() if now is None else now
        with self.lock:
            live = [dict(g) for g in self.heard.values() if now - g["last"] <= STALE_S]
        return sorted(live, key=lambda g: (g["first"], g["machine"]))

    # --- choosing ---

    def base(self, now=None):
        """The address of the SongBird to use now. Raises NotHeard."""
        live = self.current(now)
        if self.machine:
            pick = [g for g in live if g["machine"].lower() == self.machine.lower()]
            if not pick:
                self._use(None)
                raise NotHeard("SongBird on %s is not heard on the network" % self.machine)
        else:
            pick = [g for g in live if g["url"] == self.using] or live
            if not pick:
                self._use(None)
                raise NotHeard("no SongBird heard on the network"
                               + (" (%s)" % self.error if self.error else ""))
        return self._use(pick[0])

    def _use(self, g):
        url = g["url"] if g else None
        with self.lock:
            was, self.using = self.using, url
        if url != was:
            if url:
                log.info("using SongBird on %s at %s", g["machine"], url)
            elif was:
                log.warning("SongBird at %s is no longer heard on the network", was)
        return url

    def status(self, now=None):
        live = self.current(now)
        return {"using": self.using, "machine": self.machine, "error": self.error,
                "heard": [{"machine": g["machine"], "url": g["url"], "state": g["state"],
                           "busy": bool(g["holding"])} for g in live]}

    # --- listening ---

    def start(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            s.bind(("", self.port))
            s.settimeout(1.0)
        except OSError as e:
            self.error = "cannot listen on udp/%d: %s" % (self.port, e)
            log.warning("SongBird finder: %s; no network SongBird can be found", self.error)
            return self
        self.sock = s
        threading.Thread(target=self._run, name="songbirds", daemon=True).start()
        log.info("listening on udp/%d for SongBirds on the network", self.port)
        return self

    def _run(self):
        while not self._stop.is_set():
            try:
                data, addr = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError as e:
                self.error = str(e)
                log.warning("SongBird finder stopped: %s", e)
                return
            self.hear(data, addr[0])

    def stop(self):
        self._stop.set()
        if self.sock is not None:
            self.sock.close()


def address(spec, use, finder):
    """What a consumer is given for [sources.songbird] url or [listen] url:
    the address itself when one is written, else a function that answers
    the SongBird to use now (raising NotHeard)."""
    spec = str(spec or AUTO).strip()
    if spec != AUTO:
        return spec
    if use == "unit" or finder is None:
        return LOCAL_URL
    return finder.base


def resolve(where):
    """An address or such a function, as an address. Raises NotHeard."""
    return where() if callable(where) else where
