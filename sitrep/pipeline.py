"""The two operations everything else calls: collect, and issue a SITREP.

Both can run from the command line or from the server's threads. Neither
raises for an ordinary failure (no network, no Claude, a read-only card);
each returns a reason the caller can show, and the last good SITREP stays
readable throughout.

A source that keeps failing is logged once when it starts, at debug while it
stays down, and once more when it comes back; an hourly collector on a Pi
that has lost its network should not write the same seventeen warnings
every hour.
"""

import json
import sqlite3
import threading
import time

from . import compose, config, feeds, geology, measures, paths, render, seasons, sentinels, store, triage
from .logs import Once, log

_issuing = threading.Lock()
_sources = Once("source")
_offline = Once("network")


def collect(use_claude=True):
    """Fetch every source, store what is new, sort it. Returns a summary line."""
    t0 = time.monotonic()
    sources = config.sources()
    if not sources:
        log.error("no usable sources in sources.toml; nothing to collect")
        return "no sources configured"
    _seed_from_last_run()
    items, failures = feeds.fetch_all(sources)
    for s in sources:
        if s["key"] in failures:
            _sources.fail(s["key"], failures[s["key"]])
        else:
            _sources.ok(s["key"])
    ok = len(sources) - len(failures)
    if ok == 0:
        _offline.fail("all sources", "none answered: offline? the last SITREP stands")
    else:
        _offline.ok("all sources")
    log.debug("fetched %d items from %d sources in %.1f s", len(items), ok, time.monotonic() - t0)

    try:
        new = store.add_items(items, ok, sorted(failures.values()))
    except sqlite3.Error as exc:
        log.error("could not store collected items in %s: %s", paths.STATE / "sitrep.db", exc)
        return "%d of %d sources answered, but the database could not be written (%s)" % (ok, len(sources), exc)
    try:
        sorted_n, how = triage.run(use_claude)
    except sqlite3.Error as exc:
        log.error("could not sort items: %s", exc)
        sorted_n, how = 0, "nothing (database error)"
    try:
        fired = sentinels.check_news(new)
        if fired:
            log.warning("%d news sentinel%s fired this pass", len(fired), "" if len(fired) == 1 else "s")
    except Exception:  # noqa: BLE001 - a sentinel failure must not cost the collection
        log.exception("news sentinel check failed")
    for name, step in (("earthquake catalogue sync", geology.sync), ("measures refresh", measures.refresh),
                       ("calendar refresh", seasons.refresh)):
        try:
            step()
        except Exception:  # noqa: BLE001 - each is a refinement; the pass stands without it
            log.exception("%s failed", name)
    line = "%d of %d sources answered, %d new items, %d sorted by %s" % (ok, len(sources), len(new), sorted_n, how)
    log.info("%s (%.1f s)", line, time.monotonic() - t0)
    return line


_seeded = False


def _seed_from_last_run():
    """A collection run from cron or by hand is a new process; without this
    it would re-announce every source that was already down last time."""
    global _seeded
    if _seeded:
        return
    _seeded = True
    try:
        lc = store.last_collection()
    except sqlite3.Error:
        return  # connect() has logged it; the first pass will simply warn afresh
    if not lc:
        return
    for reason in lc["failures"]:
        _sources.seed(reason.split(":", 1)[0])
    if lc["sources_ok"] == 0:
        _offline.seed("all sources")
    if lc["failures"]:
        log.debug("carried over from the last run: %d sources already failing", len(lc["failures"]))


def issue(use_claude=True):
    """Compose, store and write out a new SITREP. Returns (record, reason).
    Only one issue runs at a time; a second caller is told so."""
    if not _issuing.acquire(blocking=False):
        log.info("a SITREP was requested while one is being prepared; not starting a second")
        return None, "a SITREP is already being prepared"
    t0 = time.monotonic()
    try:
        try:
            record, reason = compose.build(use_claude)
        except sqlite3.Error as exc:
            log.error("could not read or save items for the SITREP: %s", exc)
            return None, "database error: %s" % exc
        if record is None:
            log.error("no SITREP issued: %s", reason)
            return None, reason
        write_files(record)
        log.debug("SITREP %d prepared in %.1f s", record["identification"]["report_number"],
                  time.monotonic() - t0)
        return record, None
    finally:
        _issuing.release()


def busy():
    return _issuing.locked()


def write_files(record):
    """reports/sitrep_NNN_<type>.{json,md,html} after the repository's naming."""
    n = record["identification"]["report_number"]
    base = "sitrep_%03d_%s" % (n, record["identification"]["report_type"])
    try:
        folder = paths.ensure("reports")
        (folder / (base + ".json")).write_text(json.dumps(record, indent=1), encoding="utf-8")
        (folder / (base + ".md")).write_text(render.markdown(record, full=True), encoding="utf-8")
        (folder / (base + ".html")).write_text(render.html_page(record, full=True), encoding="utf-8")
        log.info("wrote %s/%s.{json,md,html}", folder, base)
    except OSError as exc:
        # The record is already in the database and the server renders from
        # there; the files are a convenience for reading or copying off.
        log.warning("could not write report files for SITREP %d: %s", n, exc)
