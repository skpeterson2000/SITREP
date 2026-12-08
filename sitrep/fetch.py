"""Fetching a feed over HTTP, standard library only.

A request carries a generic User-Agent naming the program and nothing about
the station: not its position, not its callsign. DESIGN.md lists every
address SITREP fetches from (What leaves a unit).
"""

import gzip
import urllib.error
import urllib.request

from . import __version__

USER_AGENT = "SITREP/%s (situation display)" % __version__
MAX_BYTES = 16 * 1024 * 1024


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
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(max_bytes + 1)
            encoding = resp.headers.get("Content-Encoding", "")
            etag = resp.headers.get("ETag", "")
            modified = resp.headers.get("Last-Modified", "")
    except urllib.error.HTTPError as e:
        if e.code == 304 and validators:
            raise NotModified(url) from None
        raise FetchError("HTTP %d from %s" % (e.code, url)) from None
    except urllib.error.URLError as e:
        raise FetchError("cannot reach %s: %s" % (url, e.reason)) from None
    except (TimeoutError, OSError) as e:
        raise FetchError("cannot reach %s: %s" % (url, e)) from None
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
