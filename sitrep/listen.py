"""A radio station to listen to, through RAVEN, buffered on the unit.

Scott, 2026-12-09, with an FM station playing over the scanner: "record to
a file that we can discard the excess at a buffer, and then we can control
it locally." So SITREP holds one connection to RAVEN's /api/audio (RAVEN
serves one listener at a time) and writes what comes into a rolling buffer
of segment files, SEGMENT_S each, deleting those older than buffer_s. Any
number of displays then play the buffer from /api/listen.wav, and each
display turns the station down under the scanner itself, in step with the
P25 audio it is playing (app.js): the ducking is local to the display.

The buffer is in RAM where there is one (/dev/shm): 48 kHz 16-bit mono is
96 kB a second, about 8 GB a day, which an SD card should not be written.

RAVEN is a neighbor on this network, asked for the one stream; nothing
here goes to the internet.
"""

import json
import logging
import os
import shutil
import struct
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .fetch import USER_AGENT

log = logging.getLogger("sitrep.listen")

RATE = 48000                    # RAVEN's audio: 48 kHz, 16-bit, mono
BYTES_PER_S = RATE * 2
SEGMENT_S = 5
SEGMENT_BYTES = SEGMENT_S * BYTES_PER_S
CHUNK = BYTES_PER_S // 10       # read and write a tenth of a second at a time
RETRY_S = (5, 10, 30, 60)       # waits between tries when RAVEN will not play
TIMEOUT_S = 10.0


def buffer_dir(configured, port):
    """Where the segments go: the configured folder, else RAM (/dev/shm)
    where there is one, else the system's temporary folder."""
    if configured:
        return Path(configured)
    shm = Path("/dev/shm")
    base = shm if shm.is_dir() and os.access(shm, os.W_OK) else Path(tempfile.gettempdir())
    return base / ("sitrep-listen-%d" % port)


def wav_header():
    """A WAV header for a stream with no end: the sizes are the largest there are."""
    return (b"RIFF" + struct.pack("<I", 0xFFFFFFFF) + b"WAVE" +
            b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, BYTES_PER_S, 2, 16) +
            b"data" + struct.pack("<I", 0xFFFFFFFF))


def audio_url(base, freq_mhz, mode, volume):
    return "%s/api/audio?freq=%s&mode=%s&agc=1&volume=%s" % (base.rstrip("/"), freq_mhz, mode, volume)


class Station:
    """Records RAVEN's audio for one station into a rolling buffer of
    segment files, and plays the buffer to whoever asks."""

    def __init__(self, url, freq_mhz, mode="wfm", volume=0.5, buffer_s=120, folder=None,
                 opener=None, clock=None):
        self.base = url.rstrip("/")
        self.freq_mhz = float(freq_mhz)
        self.mode = str(mode)
        self.url = audio_url(self.base, self.freq_mhz, self.mode, volume)
        self.keep = max(2, int(buffer_s) // SEGMENT_S)
        self.folder = Path(folder)
        self.opener = opener or self._open
        self.clock = clock or time.time
        self.seq = 0                    # the segment being written; those below it are whole
        self.first = 1                  # the oldest segment still kept
        self.ok = False
        self.reason = "starting"
        self.since = None               # when RAVEN last began to play
        self._said = None
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._thread = None

    # --- recording ---

    def _open(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        return urllib.request.urlopen(req, timeout=TIMEOUT_S)

    def start(self):
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._thread = threading.Thread(target=self._run, name="listen", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout=TIMEOUT_S + 2)
        shutil.rmtree(self.folder, ignore_errors=True)

    def segment(self, n):
        return self.folder / ("seg-%06d.pcm" % n)

    def _run(self):
        tries = 0
        while not self._stop.is_set():
            began = self.clock()
            why = self.record_once()
            if self._stop.is_set():
                break
            self._failed(why)
            # A stream that ran a good while is tried again at once; one that
            # would not start, or kept breaking, is given longer each time.
            tries = 0 if self.since is not None and self.since >= began and self.clock() - began >= 60 else tries + 1
            self._stop.wait(1 if tries == 0 else RETRY_S[min(tries - 1, len(RETRY_S) - 1)])

    def record_once(self):
        """One connection to RAVEN, recorded until it ends; returns why it ended."""
        try:
            resp = self.opener(self.url)
        except urllib.error.HTTPError as e:
            # RAVEN says why in JSON: busy with another listener, no radio...
            try:
                return "RAVEN would not play: %s" % json.loads(e.read().decode("utf-8", "replace")).get("reason")
            except (ValueError, OSError, AttributeError):
                return "RAVEN would not play: HTTP %d" % e.code
        except (urllib.error.URLError, OSError) as e:
            return "cannot reach RAVEN at %s: %s" % (self.base, getattr(e, "reason", e))
        self.since = self.clock()
        out = None
        try:
            with resp:
                while not self._stop.is_set():
                    try:
                        data = resp.read(CHUNK)
                    except (OSError, ValueError) as e:
                        return "RAVEN's stream broke: %s" % e
                    if not data:
                        return "RAVEN ended the stream"
                    if not self.ok:
                        self._fine()
                    out = self._write(out, data)
        finally:
            if out is not None:
                out.close()
        return "stopped"

    def _write(self, out, data):
        while data:
            if out is None:
                with self._cond:
                    self.seq += 1
                out = open(self.segment(self.seq), "wb")
                self._discard()
            room = SEGMENT_BYTES - out.tell()
            out.write(data[:room])
            out.flush()
            data = data[room:]
            if out.tell() >= SEGMENT_BYTES:
                out.close()
                out = None
            with self._cond:
                self._cond.notify_all()
        return out

    def _discard(self):
        """Delete the segments past the buffer: the excess."""
        oldest = self.seq - self.keep
        with self._cond:
            while self.first < oldest:
                try:
                    self.segment(self.first).unlink()
                except FileNotFoundError:
                    pass
                self.first += 1

    def _failed(self, why):
        self.ok = False
        self.reason = why
        if why != self._said:
            self._said = why
            log.warning("listen: %s", why)

    def _fine(self):
        self.ok = True
        self.reason = ""
        if self._said is not None:
            log.info("listen: RAVEN is playing %.1f MHz %s again", self.freq_mhz, self.mode.upper())
        else:
            log.info("listen: recording %.1f MHz %s from RAVEN into %s, %d s kept",
                     self.freq_mhz, self.mode.upper(), self.folder, self.keep * SEGMENT_S)
        self._said = None

    def buffered_s(self):
        with self._cond:
            whole = max(0, self.seq - max(self.first, 1))
        return whole * SEGMENT_S

    def status(self):
        return {"ok": self.ok, "reason": self.reason, "freq_mhz": self.freq_mhz, "mode": self.mode,
                "buffered_s": self.buffered_s()}

    # --- playing ---

    def play(self, write, stopping):
        """Write the station to a listener: a WAV header, then from the
        start of the segment being written (at most SEGMENT_S behind live),
        following it as it grows. A listener that falls behind the buffer
        is moved up to live. Returns when the listener goes, the server
        stops, or the station stops."""
        write(wav_header())
        with self._cond:
            n = max(self.seq, 1)
        pos = 0
        while not (stopping.is_set() or self._stop.is_set()):
            with self._cond:
                if n < self.first:
                    n, pos = max(self.seq, 1), 0        # fell behind the buffer: to live
                writing = self.seq
            try:
                with open(self.segment(n), "rb") as f:
                    f.seek(pos)
                    data = f.read(SEGMENT_BYTES)
            except FileNotFoundError:
                data = b""
            if data:
                write(data)
                pos += len(data)
            # A whole segment played, or one the writer has left (cut short
            # when RAVEN's stream broke) played to its end: on to the next.
            if pos >= SEGMENT_BYTES or (not data and writing > n):
                n, pos = n + 1, 0
                continue
            if not data:
                with self._cond:
                    self._cond.wait(0.5)
