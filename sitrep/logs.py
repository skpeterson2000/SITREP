"""One logger for the whole program, to console and a rotating file.

Console output is what you see when running by hand; the file under STATE is
what you read after a Pi has been riding in a pack for a week. urllib3 and
the Anthropic SDK's HTTP client are held at WARNING so a collection pass does
not write one line per request.

setup() also routes uncaught exceptions, in the main thread and in the
server's threads, into the log with their tracebacks, so nothing that kills a
thread on a headless Pi goes unrecorded.

Once is a helper for the rule "log once per failure, not once per pass": the
first failure of a thing is a warning, repeats drop to debug, and recovery
is logged at info.
"""

import logging
import logging.handlers
import sys
import threading

from . import paths

log = logging.getLogger("sitrep")


def setup(debug=False):
    if log.handlers:
        return log
    level = logging.DEBUG if debug else logging.INFO
    log.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S")
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    log.addHandler(console)
    try:
        logfile = paths.ensure() / "sitrep.log"
        rotating = logging.handlers.RotatingFileHandler(logfile, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        rotating.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(name)s: %(message)s"))
        # The file always keeps debug: it is read after the fact, when the
        # wire-level detail is what explains a failure.
        rotating.setLevel(logging.DEBUG)
        log.setLevel(logging.DEBUG)
        console.setLevel(level)
        log.addHandler(rotating)
    except OSError as exc:
        log.warning("no log file, console only: %s", exc)
    for noisy in ("urllib3", "httpx", "httpx2", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    def _uncaught(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        log.critical("uncaught %s, SITREP is stopping", exc_type.__name__, exc_info=(exc_type, exc, tb))

    def _uncaught_thread(args):
        log.critical("uncaught %s in thread %s", args.exc_type.__name__,
                     args.thread.name if args.thread else "?",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = _uncaught
    threading.excepthook = _uncaught_thread
    return log


class Once:
    """Track failing things by name so each failure is logged once."""

    def __init__(self, what):
        self.what = what
        self.failing = {}
        self._lock = threading.Lock()

    def seed(self, name):
        """Mark a thing as already failing (known from a previous run) without
        logging, so a separate process does not announce it again."""
        with self._lock:
            self.failing.setdefault(name, 1)

    def fail(self, name, reason):
        with self._lock:
            first = name not in self.failing
            self.failing[name] = self.failing.get(name, 0) + 1
            count = self.failing[name]
        if first:
            log.warning("%s %s failing: %s", self.what, name, reason)
        else:
            log.debug("%s %s still failing (%d in a row): %s", self.what, name, count, reason)

    def ok(self, name):
        with self._lock:
            count = self.failing.pop(name, 0)
        if count:
            log.info("%s %s recovered after %d failure%s", self.what, name, count, "" if count == 1 else "s")
