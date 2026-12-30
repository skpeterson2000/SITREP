"""The receiver meter: how far what SongBird is listening to stands above the noise.

SongBird's /api/scope gives, for the channel it is demodulating, the mean
power in the channel's passband (signal_db, in dB of full scale) and the
median power of one FFT bin across the 1.2 MHz around it (noise_floor_db).
The median is the noise: a few signals in the span do not move it. A bin
is bin_hz wide and the channel is wider, so the floor is raised to the
channel's width before the two are compared:

    SNR = signal_db - (noise_floor_db + 10 log10(channel width / bin_hz))

On a channel with nothing in it this reads about 0 dB: -0.7 to +0.8 over
30 s on 14.107 MHz USB through the HackRF on the OP25 Pi, 2026-12-09.

It is the SNR of the channel's whole width. A JS8 or FT8 signal far below
0 dB in 2.4 kHz still decodes, so the needle can rest at 0 while JS8Call
hears stations. Where GHOST is on, the meter for [sources.songbird]'s SongBird
shows what JS8Call has decoded beside it, with JS8Call's own SNR for each.

SongBird keeping its standing NOAA watch, with nobody listening, answers
/api/scope for the watch's channel ("watch": true), worked out only while
something asks; its first answer after a quiet spell is a 404 while it
starts. A unit with a station on one SongBird and the watch on another
meters both, a Receiver each (sitrep.py).

Both are neighbors on this network, asked only while a page shows the
meter: SongBird at most every SONGBIRD_FRESH_S however many displays ask, GHOST
at most once a JS8 cycle. Nothing here goes to the internet.
"""

import json
import logging
import math
import threading
import time

from . import fetch, songbirds

log = logging.getLogger("sitrep.receiver")

# Each SongBird mode's channel width, Hz: twice its filter's cutoff (SongBird's
# songbird/demod.py MODES). SSB is 2.4 kHz, 300 to 2700 Hz.
WIDTH_HZ = {"usb": 2400, "lsb": 2400, "am": 10000, "nfm": 16000, "disc": 16000, "wfm": 200000}
SONGBIRD_FRESH_S = 1.5     # SongBird works its scope out about once a second
GHOST_FRESH_S = 15.0    # one JS8 normal-speed cycle
DECODE_WINDOW_S = 3600  # what counts as heard lately
TIMEOUT_S = 3.0
# Asked plainly: a neighbor's few kilobytes, and a timeout is not then tried twice.
PLAIN = {"Accept-Encoding": "identity"}


def snr_db(scope):
    """The channel's SNR in its own width, from SongBird's scope; None if it cannot say."""
    try:
        width = WIDTH_HZ.get(scope.get("mode"), 2400)
        floor = float(scope["noise_floor_db"]) + 10 * math.log10(width / float(scope["bin_hz"]))
        return round(float(scope["signal_db"]) - floor, 1)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None


def decodes(heard, now, window=DECODE_WINDOW_S):
    """What JS8Call has decoded lately, from GHOST's /api/js8/heard.

    JS8Call's band activity keeps the latest decode at each audio offset, so
    this counts the signals it holds from the last hour, not every frame."""
    rows = []
    for row in (heard.get("band") or {}).values():
        try:
            t = float(row["UTC"]) / 1000.0
            snr = int(row["SNR"])
        except (KeyError, TypeError, ValueError):
            continue
        if now - t <= window:
            rows.append((t, snr))
    if not rows:
        return {"ok": True, "signals": 0}
    latest = max(rows)
    return {"ok": True, "signals": len(rows), "latest_snr": latest[1],
            "latest_age_s": max(0, int(now - latest[0])), "best_snr": max(s for _, s in rows)}


class Receiver:
    """The meter's reading, asked of SongBird (and GHOST, if given) on demand."""

    def __init__(self, songbird_url, ghost_url=None, getter=None, clock=None):
        # An address, or a function answering the SongBird heard on the
        # network now (sitrep/songbirds.py).
        self.songbird_where = songbird_url
        self.ghost_url = ghost_url.rstrip("/") + "/api/js8/heard" if ghost_url else None
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        self._lock = threading.Lock()
        self._scope = (-1e9, None)      # (monotonic time asked, reading)
        self._js8 = (-1e9, None)
        self._said = {}                 # the last reason logged, per neighbor
        self._watch = False             # the last reading was SongBird's NOAA watch

    def reading(self):
        with self._lock:
            mono = time.monotonic()
            if mono - self._scope[0] >= SONGBIRD_FRESH_S:
                self._scope = (mono, self._ask_songbird())
            out = dict(self._scope[1])
            if self.ghost_url:
                if mono - self._js8[0] >= GHOST_FRESH_S:
                    self._js8 = (mono, self._ask_ghost())
                out["js8"] = self._js8[1]
        return out

    @property
    def songbird_url(self):
        return songbirds.resolve(self.songbird_where).rstrip("/") + "/api/scope"

    def _get(self, url):
        return json.loads(self.getter(url, headers=PLAIN, timeout=TIMEOUT_S))

    def _ask_songbird(self):
        try:
            scope = self._get(self.songbird_url)
        except songbirds.NotHeard as e:
            return self._failed("songbird", str(e))
        except fetch.FetchError as e:
            # SongBird answers 404 when it is up and listening to nothing, and
            # for the first second its watch is asked after a quiet spell.
            if "HTTP 404" in str(e):
                why = ("the NOAA watch's reading is starting" if self._watch
                       else "SongBird is not listening to anything")
                return self._failed("songbird", why, quiet=self._watch)
            return self._failed("songbird", str(e))
        except ValueError:
            return self._failed("songbird", "SongBird's scope is not JSON")
        snr = snr_db(scope)
        if not scope.get("ok") or snr is None:
            return self._failed("songbird", scope.get("reason") or "SongBird's scope has no reading")
        self._fine("songbird")
        self._watch = bool(scope.get("watch"))
        gains = scope.get("gains") or {}
        return {"ok": True, "snr_db": snr, "mode": scope.get("mode"), "watch": self._watch,
                "freq_mhz": round(float(scope.get("tuned_hz") or 0) / 1e6, 4),
                "width_hz": WIDTH_HZ.get(scope.get("mode"), 2400),
                "signal_db": scope.get("signal_db"), "floor_db": scope.get("noise_floor_db"),
                "peak": scope.get("peak"), "lna_db": gains.get("lna_db"), "vga_db": gains.get("vga_db")}

    def _ask_ghost(self):
        try:
            heard = self._get(self.ghost_url)
        except fetch.FetchError as e:
            return self._failed("ghost", str(e))
        except ValueError:
            return self._failed("ghost", "GHOST's answer is not JSON")
        if heard.get("error"):
            return self._failed("ghost", heard["error"])
        self._fine("ghost")
        return decodes(heard, self.clock())

    def _failed(self, who, why, quiet=False):
        if not quiet and self._said.get(who) != why:
            self._said[who] = why
            log.warning("receiver meter: %s", why)
        return {"ok": False, "reason": why}

    def _fine(self, who):
        if self._said.pop(who, None) is not None:
            log.info("receiver meter: %s answers again", {"songbird": "SongBird"}.get(who, who.upper()))
