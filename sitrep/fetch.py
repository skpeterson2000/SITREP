"""Fetching a feed over HTTP, standard library only.

A request carries a generic User-Agent naming the program and nothing about
the station: not its position, not its callsign. DESIGN.md lists every
address SITREP fetches from (What leaves a unit).

A request offers gzip, which makes a big feed a quarter of the size. Some
servers hang on that instead of answering: KARE 11's, on 2026-12-09,
answered HTTP/1.1 in 0.3 s without gzip and never with it, from any
machine. So a request that times out while offering gzip is tried once
more without it, and a host that answers that way is asked plainly from
then on, with a line in the log the first time.
"""

import gzip
import logging
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

USER_AGENT = "SITREP/%s (situation display)" % __version__
MAX_BYTES = 16 * 1024 * 1024

log = logging.getLogger(__name__)
_plain = set()          # hosts that answer only when gzip is not offered
_plain_lock = threading.Lock()


class FetchError(Exception):
    pass


class NotModified(Exception):
    """The server says the copy we have is still current (HTTP 304)."""


def get(url, headers=None, timeout=30.0, max_bytes=MAX_BYTES, validators=None):
    """The body at url, as bytes. Raises FetchError with a one-line reason
    on any failure, so the caller can log it and keep its last good set.

    validators, a dict, makes the request conditional: its "etag" and
    "last_modified" are sent as If-None-Match and If-Modified-Since, a 304
    raises NotModified, and a 200 puts the new ones back in the dict. A big
    feed that changes a few times a week is then a few hundred bytes a poll."""
    h = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    h.update(headers or {})
    if validators:
        if validators.get("etag"):
            h["If-None-Match"] = validators["etag"]
        if validators.get("last_modified"):
            h["If-Modified-Since"] = validators["last_modified"]
    host = urllib.parse.urlsplit(url).hostname or ""
    gzip_ours = not any(k.lower() == "accept-encoding" for k in (headers or {}))
    with _plain_lock:
        plain = gzip_ours and host in _plain
    if plain:
        del h["Accept-Encoding"]
    try:
        body, encoding, etag, modified = _once(url, h, timeout, max_bytes, validators)
    except _TimedOut as e:
        if plain or not gzip_ours:
            raise FetchError("cannot reach %s: %s" % (url, e)) from None
        del h["Accept-Encoding"]
        try:
            body, encoding, etag, modified = _once(url, h, timeout, max_bytes, validators)
        except _TimedOut as e2:
            raise FetchError("cannot reach %s: %s" % (url, e2)) from None
        with _plain_lock:
            _plain.add(host)
        log.warning("%s answers only when gzip is not offered; asking it plainly from now on",
                    host)
    if len(body) > max_bytes:
        raise FetchError("%s sent more than %d bytes" % (url, max_bytes))
    if "gzip" in encoding.lower():
        try:
            body = gzip.decompress(body)
        except OSError as e:
            raise FetchError("bad gzip from %s: %s" % (url, e)) from None
    if validators is not None:
        validators.clear()
        validators.update(etag=etag, last_modified=modified)
    return body


class _TimedOut(Exception):
    pass


def _once(url, h, timeout, max_bytes, validators):
    """One request: the body, its Content-Encoding, ETag and Last-Modified.
    A timeout raises _TimedOut, for get() to try again without gzip."""
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return (resp.read(max_bytes + 1), resp.headers.get("Content-Encoding", ""),
                    resp.headers.get("ETag", ""), resp.headers.get("Last-Modified", ""))
    except urllib.error.HTTPError as e:
        if e.code == 304 and validators:
            raise NotModified(url) from None
        raise FetchError("HTTP %d from %s" % (e.code, url)) from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise _TimedOut(e.reason) from None
        raise FetchError("cannot reach %s: %s" % (url, e.reason)) from None
    except (TimeoutError, socket.timeout) as e:
        raise _TimedOut(e) from None
    except OSError as e:
        raise FetchError("cannot reach %s: %s" % (url, e)) from None
