"""The sources, and the thread that runs each one.

A source is a URL, a parser and an interval. The parser is a pure function
from the fetched bytes to a list of Events, so the tests can feed it saved
payloads and never touch the network. A parser must not raise on one bad
record: it skips that record and keeps the rest.
"""

import ipaddress
import logging
import threading
import time
import weakref
from urllib.parse import urlsplit

from .. import fetch

log = logging.getLogger("sitrep.sources")

# One failed fetch is usually a dropped connection, not a dead service:
# the next try comes after RETRY_S, so one bad moment does not leave a
# red chip for twice the interval. Two or more in a row back off.
RETRY_S = 60.0

# The internet coming back. A source that has failed for two hours is
# asleep for up to four times its interval, and on 2026-12-15 the news
# feeds on RedwoodFalls stayed stale for 27 minutes after the weather
# alerts were through again. So the first source on the internet to get
# through after a failure wakes every other one still waiting out a
# failure, REVIVE_GAP_S apart so they do not all open a connection in the
# same second. One that fails again goes back to its own wait.
REVIVE_GAP_S = 1.0
_running = weakref.WeakSet()
_running_lock = threading.Lock()


def _far(url):
    """Whether url is out on the internet. A source on this unit or this
    network (SongBird, GhostNet) answering again says nothing about that."""
    if callable(url):
        return False
    host = (urlsplit(str(url)).hostname or "").lower()
    if not host or host == "localhost" or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (ip.is_private or ip.is_loopback or ip.is_link_local)


def _revive(first):
    with _running_lock:
        waiting = sorted((s for s in _running if s is not first and s.failures), key=lambda s: s.name)
    if waiting:
        log.info("%s is through: asking %d waiting source(s) again now", first.name, len(waiting))
    for i, s in enumerate(waiting):
        s.nudge(i * REVIVE_GAP_S)


class Source:
    def __init__(self, name, label, url, parse, interval, store,
                 headers=None, getter=None, clock=None, on_events=None, conditional=False,
                 group=""):
        self.name = name
        self.label = label
        # The operator's [[feeds]] of one kind share a chip on the page.
        self.group = group
        self.url = url
        self.parse = parse
        self.interval = max(60.0, float(interval))
        self.store = store
        self.headers = headers or {}
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        self.on_events = on_events      # called with each good set, e.g. the relay's watch
        # A conditional source asks "changed since?" and, when the answer
        # is no, keeps what it has without fetching or reading it again.
        self.validators = {} if conditional else None
        self.last_ok = None
        self.last_try = None
        self.last_error = None
        self.failures = 0
        self.first_wait = 0.0       # seconds before the first fetch; see catalog.build
        self._stop = threading.Event()
        self._nudge = threading.Event()     # set by nudge(): fetch now, not when the wait ends
        self._nudge_after = 0.0
        self._nudged = False                # this fetch was asked for by another source's return
        self._thread = None

    def poll(self, now=None):
        """One fetch and parse. On failure the store keeps the last good set."""
        now = self.clock() if now is None else now
        self.last_try = now
        try:
            # A function, for an address found as it runs (sitrep/songbirds.py).
            url = self.url() if callable(self.url) else self.url
            if self.validators is None:
                body = self.getter(url, headers=self.headers)
            else:
                body = self.getter(url, headers=self.headers, validators=self.validators)
            events = self.parse(body, now)
        except fetch.NotModified:
            return self._unchanged(now)
        except fetch.FetchError as e:
            return self._failed(str(e))
        except Exception as e:      # a parser bug must not kill the thread
            log.exception("%s: parse failed", self.name)
            if self.validators is not None:
                self.validators.clear()     # so the next poll reads it whole again
            return self._failed("could not read the feed: %s" % e)
        self.store.replace(self.name, events, now)
        if self.on_events is not None:
            try:
                self.on_events(events, now)
            except Exception:
                log.exception("%s: a watcher failed", self.name)
        self._back(now)
        log.debug("%s: %d events", self.name, len(events))
        return True

    def _unchanged(self, now):
        """Nothing new at the source: the last good set stands, and the
        source is as current as it would be after a fetch."""
        self._back(now)
        log.debug("%s: unchanged", self.name)
        return True

    def _back(self, now):
        """A good fetch. After a failure, one that was not itself woken by
        another source's return wakes the rest (see REVIVE_GAP_S)."""
        was = self.failures
        self.last_ok = now
        self.last_error = None
        self.failures = 0
        if was:
            log.info("%s: back after %d failed fetch(es)", self.name, was)
            if not self._nudged and _far(self.url):
                _revive(self)

    def _failed(self, why):
        self.failures += 1
        self.last_error = why
        log.warning("%s: %s (keeping the last good picture)", self.name, why)
        return False

    def wait_seconds(self):
        """The next wait: the interval; RETRY_S after one failure, since
        that is most often a dropped connection; then stretched after
        repeated failures so a dead service is not hammered, up to four
        times the interval."""
        if not self.failures:
            return self.interval
        if self.failures == 1:
            return min(self.interval, RETRY_S)
        return self.interval * min(4, 2 ** (self.failures - 1))

    def _run(self):
        if self.first_wait and self._stop.wait(self.first_wait):
            return
        while not self._stop.is_set():
            self.poll()
            self._nudged = False
            self._nudge.clear()
            if self._nudge.wait(self.wait_seconds()) and not self._stop.is_set():
                self._nudged = True
                self._stop.wait(self._nudge_after)

    def nudge(self, after=0.0):
        """Fetch again `after` seconds from now, whatever is left of the wait."""
        self._nudge_after = float(after)
        self._nudge.set()

    def start(self):
        with _running_lock:
            _running.add(self)
        self._thread = threading.Thread(target=self._run, name="src-" + self.name, daemon=True)
        self._thread.start()

    def stop(self):
        with _running_lock:
            _running.discard(self)
        self._stop.set()
        self._nudge.set()

    def status(self, now=None):
        now = self.clock() if now is None else now
        if self.last_ok is None:
            state = "waiting" if self.last_error is None else "down"
        elif self.last_error or now - self.last_ok > 3 * self.interval:
            state = "stale"
        else:
            state = "live"
        return {
            "name": self.name,
            "label": self.label,
            "state": state,
            "events": self.store.count(self.name, now),
            "last_ok": self.last_ok,
            "error": self.last_error,
            "group": self.group,
        }
