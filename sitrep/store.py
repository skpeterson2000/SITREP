"""The item database: one SQLite file under STATE.

Each news item is kept once (by URL). Items whose titles say the same thing
in other words are joined into a cluster, so the report can say "also
reported by" and count independent outlets rather than headlines. Items older
than KEEP_DAYS are pruned on each collection so a Pi's card does not fill.
"""

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from . import paths
from .logs import log

KEEP_DAYS = 30
SAME_STORY = 0.5          # title-word overlap (Jaccard) that counts as one story
_lock = threading.Lock()  # the server's collector and a refresh may overlap

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    url TEXT UNIQUE NOT NULL,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT,
    published TEXT,
    fetched TEXT NOT NULL,
    cluster INTEGER,
    watch TEXT,            -- JSON list of watch keys, NULL until sorted
    weight INTEGER DEFAULT 0,
    sorted_by TEXT         -- 'claude' or 'keywords'
);
CREATE INDEX IF NOT EXISTS items_fetched ON items(fetched);
CREATE TABLE IF NOT EXISTS collections (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    new_items INTEGER,
    sources_ok INTEGER,
    failures TEXT
);
CREATE TABLE IF NOT EXISTS sentinel_events (
    event_key TEXT PRIMARY KEY,   -- sentinel key + the source's own event id
    sentinel TEXT NOT NULL,
    seen TEXT NOT NULL,
    fired INTEGER NOT NULL,       -- 1 alerted, 0 seen but not alerted (stale, or seeded)
    flash INTEGER,                -- report number of the FLASH SITREP, if any
    payload TEXT
);
CREATE TABLE IF NOT EXISTS pushes (
    id INTEGER PRIMARY KEY,
    created TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    url TEXT,
    tries INTEGER DEFAULT 0,
    last_error TEXT,
    done TEXT                     -- 'sent' or 'expired'; NULL while pending
);
CREATE TABLE IF NOT EXISTS reports (
    number INTEGER PRIMARY KEY,
    issued TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    mode TEXT NOT NULL,
    record TEXT NOT NULL
);
"""

_WORD = re.compile(r"[a-z0-9']{3,}")
_STOP = set("the and for with from that this after over into says said amid will has have are was were its their "
            "than more new not but who how what why when where about".split())


def now():
    return datetime.now(timezone.utc)


def iso(d):
    return d.astimezone(timezone.utc).isoformat(timespec="seconds") if d else None


def words(title):
    return {w for w in _WORD.findall(title.lower()) if w not in _STOP}


@contextmanager
def connect():
    """A connection under the module lock; committed on success, rolled back
    on any error. sqlite3.Error is logged here with the file's path and then
    raised for the caller, which decides whether the operation can go on."""
    with _lock:
        path = paths.STATE / "sitrep.db"
        try:
            db = sqlite3.connect(paths.ensure() / "sitrep.db", timeout=10)
        except (sqlite3.Error, OSError) as exc:
            log.error("cannot open the database %s: %s", path, exc)
            raise sqlite3.OperationalError(str(exc)) from exc
        db.row_factory = sqlite3.Row
        try:
            db.executescript(SCHEMA)
            yield db
            db.commit()
        except sqlite3.Error as exc:
            db.rollback()
            log.error("database error in %s: %s", path, exc)
            raise
        finally:
            db.close()


def add_items(items, sources_ok, failures):
    """Insert new items (by URL), cluster them, prune old ones. Returns the
    ids of the items that were new."""
    t = now()
    new_ids = []
    known = joined = 0
    with connect() as db:
        recent = [(r["id"], r["cluster"], words(r["title"])) for r in
                  db.execute("SELECT id, cluster, title FROM items WHERE fetched > ?",
                             (iso(t - timedelta(days=3)),))]
        for it in items:
            if db.execute("SELECT 1 FROM items WHERE url = ?", (it["url"],)).fetchone():
                known += 1
                continue
            w = words(it["title"])
            cluster = None
            for rid, rcluster, rw in recent:
                if w and rw and len(w & rw) / len(w | rw) >= SAME_STORY:
                    cluster = rcluster or rid
                    joined += 1
                    log.debug("same story: %r joins cluster %d", it["title"][:70], cluster)
                    break
            cur = db.execute(
                "INSERT INTO items (url, source, title, summary, published, fetched, cluster) VALUES (?,?,?,?,?,?,?)",
                (it["url"], it["source"], it["title"], it["summary"], iso(it["published"]), iso(t), cluster))
            iid = cur.lastrowid
            if cluster is None:
                db.execute("UPDATE items SET cluster = ? WHERE id = ?", (iid, iid))
                cluster = iid
            recent.append((iid, cluster, w))
            new_ids.append(iid)
        db.execute("INSERT INTO collections (at, new_items, sources_ok, failures) VALUES (?,?,?,?)",
                   (iso(t), len(new_ids), sources_ok, json.dumps(failures)))
        gone = db.execute("DELETE FROM items WHERE fetched < ?", (iso(t - timedelta(days=KEEP_DAYS)),)).rowcount
        if gone:
            log.info("pruned %d items older than %d days", gone, KEEP_DAYS)
    log.debug("stored %d new items (%d joined an existing story), %d already known", len(new_ids), joined, known)
    return new_ids


def unsorted():
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM items WHERE watch IS NULL ORDER BY id")]


def set_sorted(results, by):
    """results: {id: (watch_keys, weight)}"""
    log.debug("recording the sorting of %d items (by %s)", len(results), by)
    with connect() as db:
        db.executemany("UPDATE items SET watch = ?, weight = ?, sorted_by = ? WHERE id = ?",
                       [(json.dumps(keys), weight, by, iid) for iid, (keys, weight) in results.items()])


def items_since(start, grace=timedelta(days=2)):
    """Sorted items fetched since `start` that landed under at least one watch.
    Some feeds carry evergreen articles years old; an item published more
    than `grace` before the period began is not news for this period."""
    with connect() as db:
        rows = db.execute("SELECT * FROM items WHERE fetched > ? AND watch IS NOT NULL AND watch != '[]' "
                          "AND (published IS NULL OR published > ?) ORDER BY weight DESC, published DESC",
                          (iso(start), iso(start - grace))).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["watch"] = json.loads(d["watch"])
            except json.JSONDecodeError as exc:
                log.warning("item %d has an unreadable watch list, left out: %s", d["id"], exc)
                continue
            d["also"] = [s["source"] for s in db.execute(
                "SELECT DISTINCT source FROM items WHERE cluster = ? AND source != ?", (d["cluster"], d["source"]))]
            out.append(d)
        return out


def _with_also(db, rows):
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["watch"] = json.loads(d["watch"] or "[]")
        except json.JSONDecodeError:
            d["watch"] = []
        d["also"] = [s["source"] for s in db.execute(
            "SELECT DISTINCT source FROM items WHERE cluster = ? AND source != ?", (d["cluster"], d["source"]))]
        out.append(d)
    return out


def items_by_id(ids):
    if not ids:
        return []
    with connect() as db:
        marks = ",".join("?" * len(ids))
        return _with_also(db, db.execute("SELECT * FROM items WHERE id IN (%s)" % marks, list(ids)).fetchall())


def recent_items(hours):
    """Every item fetched in the last `hours`, with its cluster's other outlets."""
    with connect() as db:
        return _with_also(db, db.execute("SELECT * FROM items WHERE fetched > ? ORDER BY id",
                                         (iso(now() - timedelta(hours=hours)),)).fetchall())


def items_mentioning(words, hours=24, limit=12):
    """Recent items whose title holds any of `words` (for a FLASH's 'related')."""
    words = [w for w in words if w and len(w) > 2]
    if not words:
        return []
    since = iso(now() - timedelta(hours=hours))
    with connect() as db:
        where = " OR ".join("title LIKE ?" for _ in words)
        rows = db.execute("SELECT * FROM items WHERE fetched > ? AND (%s) ORDER BY published DESC LIMIT ?" % where,
                          [since] + ["%%%s%%" % w for w in words] + [limit]).fetchall()
        return _with_also(db, rows)


def last_collection():
    with connect() as db:
        r = db.execute("SELECT * FROM collections ORDER BY id DESC LIMIT 1").fetchone()
        last_ok = db.execute("SELECT at FROM collections WHERE sources_ok > 0 ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        return None
    d = dict(r)
    try:
        d["failures"] = json.loads(d["failures"] or "[]")
    except json.JSONDecodeError:
        log.warning("collection %d has an unreadable failure list", d["id"])
        d["failures"] = []
    d["last_ok"] = last_ok["at"] if last_ok else None
    return d


def last_report(flash=False):
    """The newest regular SITREP, or with flash=True the newest FLASH.
    Regular reports' periods chain from one regular report to the next; a
    FLASH in between does not cut the period short."""
    with connect() as db:
        r = db.execute("SELECT * FROM reports WHERE (mode LIKE 'flash%') = ? ORDER BY number DESC LIMIT 1",
                       (1 if flash else 0,)).fetchone()
    return _decode(r)


def report(number):
    with connect() as db:
        return _decode(db.execute("SELECT * FROM reports WHERE number = ?", (number,)).fetchone())


def recent_flashes(hours=24):
    since = iso(now() - timedelta(hours=hours))
    with connect() as db:
        rows = db.execute("SELECT number, issued, record FROM reports WHERE mode LIKE 'flash%' AND issued > ? "
                          "ORDER BY number DESC", (since,)).fetchall()
    out = []
    for r in rows:
        rec = _decode(r)
        if rec:
            out.append({"number": r["number"], "issued": r["issued"],
                        "title": rec["identification"]["incident_name"]})
    return out


def _decode(r):
    if not r:
        return None
    try:
        return json.loads(r["record"])
    except json.JSONDecodeError as exc:
        log.error("SITREP %d is stored unreadably and cannot be shown: %s", r["number"], exc)
        return None


def event_seen(event_key):
    with connect() as db:
        return db.execute("SELECT 1 FROM sentinel_events WHERE event_key = ?", (event_key,)).fetchone() is not None


def mark_event(event_key, sentinel, fired, payload, flash=None):
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO sentinel_events (event_key, sentinel, seen, fired, flash, payload) "
                   "VALUES (?,?,?,?,?,?)", (event_key, sentinel, iso(now()), 1 if fired else 0, flash,
                                             json.dumps(payload, default=str)))


def last_fired(sentinel):
    with connect() as db:
        r = db.execute("SELECT seen FROM sentinel_events WHERE sentinel = ? AND fired = 1 ORDER BY seen DESC LIMIT 1",
                       (sentinel,)).fetchone()
    return datetime.fromisoformat(r["seen"]) if r else None


def queue_push(title, body, url):
    with connect() as db:
        db.execute("INSERT INTO pushes (created, title, body, url) VALUES (?,?,?,?)", (iso(now()), title, body, url))


def pending_pushes():
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM pushes WHERE done IS NULL ORDER BY id")]


def push_done(pid, how):
    with connect() as db:
        db.execute("UPDATE pushes SET done = ? WHERE id = ?", (how, pid))


def push_retry(pid, reason):
    with connect() as db:
        db.execute("UPDATE pushes SET tries = tries + 1, last_error = ? WHERE id = ?", (reason, pid))


def next_number():
    with connect() as db:
        r = db.execute("SELECT MAX(number) AS n FROM reports").fetchone()
    return (r["n"] or 0) + 1


def save_report(record):
    t = record["timing"]
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO reports (number, issued, period_start, period_end, mode, record) "
                   "VALUES (?,?,?,?,?,?)",
                   (record["identification"]["report_number"], t["issued_at"], t["period_start"], t["period_end"],
                    record["mode"], json.dumps(record)))
