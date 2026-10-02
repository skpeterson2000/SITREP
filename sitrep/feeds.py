"""Fetch RSS and Atom feeds with the standard library alone.

The Pi Zero this is meant for has little room, so there is no feedparser:
ElementTree reads RSS 2.0 and Atom, which covers every source in
sources.toml. A feed that fails returns a reason and the others carry on;
the caller decides how loudly to log it (once per failure, see pipeline).

At debug level each fetch logs its HTTP status, size, time, and what was
dropped from it and why: the wire, for reading after a feed goes strange.
"""

import concurrent.futures
import email.utils
import gzip
import html
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from .logs import log

ATOM = "{http://www.w3.org/2005/Atom}"
DC_DATE = "{http://purl.org/dc/elements/1.1/}date"
UA = "SITREP/0.1 (news monitor)"
MAX_BYTES = 5_000_000
_TAGS = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


def clean(s, limit=600):
    """HTML fragment -> plain text, trimmed at a word."""
    s = html.unescape(_TAGS.sub(" ", s or ""))
    s = _SPACE.sub(" ", s).strip()
    return s[:limit].rsplit(" ", 1)[0] + "..." if len(s) > limit else s


def when(s):
    """RFC 822 (RSS) or ISO 8601 (Atom) -> aware UTC datetime, or None."""
    if not s:
        return None
    s = s.strip()
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def parse(blob, name="feed"):
    """Feed bytes -> list of {title, url, summary, published}. Raises
    ET.ParseError for a body that is not XML."""
    root = ET.fromstring(blob)
    raw = []
    for it in root.iter("item"):
        date = it.findtext("pubDate") or it.findtext(DC_DATE)
        raw.append(({
            "title": clean(it.findtext("title"), 300),
            "url": (it.findtext("link") or it.findtext("guid") or "").strip(),
            "summary": clean(it.findtext("description")),
            "published": when(date),
        }, date))
    for e in root.iter(ATOM + "entry"):
        link = ""
        for ln in e.findall(ATOM + "link"):
            if ln.get("rel", "alternate") == "alternate":
                link = ln.get("href", "")
                break
        date = e.findtext(ATOM + "updated") or e.findtext(ATOM + "published")
        raw.append(({
            "title": clean(e.findtext(ATOM + "title"), 300),
            "url": link.strip(),
            "summary": clean(e.findtext(ATOM + "summary") or e.findtext(ATOM + "content")),
            "published": when(date),
        }, date))
    items = []
    untitled = unlinked = undated = 0
    for item, date in raw:
        if not item["title"]:
            untitled += 1
        elif not item["url"]:
            unlinked += 1
        else:
            if date and item["published"] is None:
                undated += 1
                log.debug("%s: unreadable date %r on %r", name, date[:40], item["title"][:60])
            items.append(item)
    if not raw:
        log.debug("%s: the feed parsed but held no items (root <%s>)", name, root.tag)
    if untitled or unlinked:
        log.debug("%s: dropped %d untitled and %d unlinked items", name, untitled, unlinked)
    if undated:
        log.debug("%s: %d items kept without a date", name, undated)
    return items


def fetch(source, timeout=20):
    """(items, reason). Items carry the source key; `skip` titles are dropped."""
    key = source["key"]
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(source["url"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status = r.status
            ctype = r.headers.get("Content-Type", "?")
            blob = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        return [], "%s: HTTP %d %s" % (key, exc.code, exc.reason)
    except urllib.error.URLError as exc:
        return [], "%s: cannot reach %s (%s)" % (key, source["url"], exc.reason)
    except (OSError, ValueError) as exc:  # timeouts, resets, a malformed URL in sources.toml
        return [], "%s: %s" % (key, exc)
    elapsed = time.monotonic() - t0
    log.debug("%s: HTTP %s, %s, %d bytes in %.2f s", key, status, ctype, len(blob), elapsed)
    if blob[:2] == b"\x1f\x8b":
        # Some servers gzip the body whether or not it was asked for.
        try:
            blob = gzip.decompress(blob)
            log.debug("%s: body was gzip-compressed; %d bytes unpacked", key, len(blob))
        except (OSError, EOFError) as exc:
            return [], "%s: compressed body could not be unpacked (%s)" % (key, exc)
    if len(blob) > MAX_BYTES:
        log.warning("%s: feed larger than %d bytes, reading only the first part", key, MAX_BYTES)
        blob = blob[:MAX_BYTES]
    try:
        items = parse(blob, key)
    except ET.ParseError as exc:
        head = blob[:80].decode("utf-8", "replace").replace("\n", " ")
        return [], "%s: not a feed (%s); it begins %r" % (key, exc, head)
    skip = tuple(source.get("skip", ()))
    if skip:
        before = len(items)
        items = [i for i in items if not i["title"].startswith(skip)]
        if before != len(items):
            log.debug("%s: skipped %d items by title (%s)", key, before - len(items), ", ".join(skip))
    if not items:
        return [], "%s: answered but carried no usable items" % key
    for i in items:
        i["source"] = key
    log.debug("%s: %d items", key, len(items))
    return items, None


def fetch_all(sources, workers=6):
    """(items, {key: reason}) across all sources, fetched a few at a time.
    One source raising something unforeseen costs that source only."""
    items, failures = [], {}

    def guarded(source):
        try:
            return fetch(source)
        except Exception as exc:  # noqa: BLE001 - one odd feed must not end the pass
            log.exception("unexpected failure fetching %s", source.get("key"))
            return [], "%s: unexpected %s" % (source.get("key"), exc.__class__.__name__)

    with concurrent.futures.ThreadPoolExecutor(workers, thread_name_prefix="feed") as pool:
        for source, (got, reason) in zip(sources, pool.map(guarded, sources)):
            items.extend(got)
            if reason:
                failures[source["key"]] = reason
    return items, failures
