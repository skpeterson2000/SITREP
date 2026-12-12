"""Map symbols that come inside a feed, such as the PNG icons in a KMZ.

A source puts an icon's bytes here and gets back a key; the event carries
the address /api/icons/<key>.png, and the server hands the bytes to the
page from here. The key is a hash of the bytes, so one symbol used by a
hundred markers is held once, and a browser keeps it for a day without
asking again.

Only a small, well-formed PNG is taken: the eight-byte signature, an IHDR
chunk first, and no side over MAX_SIDE pixels. Anything else in a feed's
archive (stylesheets, scripts, HTML) never gets this far.
"""

import hashlib
import struct
import threading

SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_BYTES = 64 * 1024
MAX_SIDE = 256
KEPT = 512


def is_png(data):
    if not isinstance(data, (bytes, bytearray)) or not 24 <= len(data) <= MAX_BYTES:
        return False
    if data[:8] != SIGNATURE or data[12:16] != b"IHDR":
        return False
    w, h = struct.unpack(">II", data[16:24])
    return 0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE


class Icons:
    def __init__(self, kept=KEPT):
        self.kept = kept
        self._by_key = {}
        self._lock = threading.Lock()

    def put(self, data):
        """The key for a good PNG, or None for anything else."""
        if not is_png(data):
            return None
        key = hashlib.sha1(data).hexdigest()[:16]
        with self._lock:
            if key in self._by_key:
                return key
            if len(self._by_key) >= self.kept:
                self._by_key.pop(next(iter(self._by_key)))     # the oldest
            self._by_key[key] = bytes(data)
        return key

    def get(self, key):
        with self._lock:
            return self._by_key.get(key)

    def url(self, data):
        """put(), as the address the page asks for; "" for no icon."""
        key = self.put(data)
        return "" if key is None else "/api/icons/%s.png" % key


STORE = Icons()
