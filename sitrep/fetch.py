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


def get(url, headers=None, timeout=30.0, max_bytes=MAX_BYTES):
    """The body at url, as bytes. Raises FetchError with a one-line reason
    on any failure, so the caller can log it and keep its last good set."""
    h = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(max_bytes + 1)
            encoding = resp.headers.get("Content-Encoding", "")
    except urllib.error.HTTPError as e:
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
    return body
