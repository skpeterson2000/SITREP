"""A radio station to listen to, through SongBird, buffered on the unit.

Scott, 2026-12-09, with an FM station playing over the scanner: "record to
a file that we can discard the excess at a buffer, and then we can control
it locally." So SITREP holds one connection to SongBird's /api/audio (SongBird
serves one listener at a time) and writes what comes into a rolling buffer
of segment files, SEGMENT_S each, deleting those older than buffer_s. Any
number of displays then play the buffer from /api/listen.wav, and each
display turns the station down under the scanner itself, in step with the
P25 audio it is playing (app.js): the ducking is local to the display.

The buffer is in RAM where there is one (/dev/shm): 48 kHz 16-bit mono is
96 kB a second, about 8 GB a day, which an SD card should not be written.

The SongBird window in the panel (2026-12-10) can tune the station to another
frequency and mode while it plays: tune() changes what the next connection
asks SongBird for and ends the one open now. It shows the station's RDS name
and RadioText and offers SongBird's memory channels, asked of SongBird only
while a display shows the window, and kept a while (about()).

SongBird is a neighbor on this network, asked for the one stream, its
/api/listen and its /api/memories; nothing here goes to the internet.

On demand (2026-12-11), when [listen] service names SongBird's systemd user
unit: SongBird reads its dongle only while something takes its audio, and
SITREP's always-open connection had kept it streaming around the clock,
about 56% of a Pi 5 core for a station nobody was playing. Scott: "We
could fix the message by launching RAVEN with the 'On' button, and close
RAVEN with the 'Off' button." So the station records only while a display
is playing it (and IDLE_GRACE_S after the last stops, so a page that
reconnects does not lose it), starting the unit when the first display
plays; REST_AFTER_S after the recording stops, SITREP stops the unit it
started, and the dongle rests. A SongBird somebody else started is left
running. One display's Off does not take the station from another still
playing it. Without a service named, it records all the time, as before,
except from a SongBird found on the network (2026-12-13), another machine's
radio: that one is borrowed only while a display plays the station, and
never started or stopped from here.
"""

import http.client
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import songbirds
from .fetch import USER_AGENT
from .receiver import WIDTH_HZ

log = logging.getLogger("sitrep.listen")

RATE = 48000                    # SongBird's audio: 48 kHz, 16-bit, mono
BYTES_PER_S = RATE * 2
SEGMENT_S = 5
SEGMENT_BYTES = SEGMENT_S * BYTES_PER_S
CHUNK = BYTES_PER_S // 10       # read and write a tenth of a second at a time
RETRY_S = (5, 10, 30, 60)       # waits between tries when SongBird will not play
TIMEOUT_S = 10.0
RETUNE_S = 5.0                  # after a tune, SongBird is asked every half second this long
RDS_FRESH_S = 5.0               # SongBird's /api/listen, for the RDS name and RadioText
PRESETS_FRESH_S = 60.0          # SongBird's memory channels
ASK_TIMEOUT_S = 3.0
MODES = tuple(sorted(WIDTH_HZ))     # the demodulators SongBird has that SITREP knows the width of
LOWEST_MHZ, HIGHEST_MHZ = 0.5, 6000.0
SQUELCH_MAX_DB = 60.0
RETUNED = "retuned"
IDLE = "nobody is playing it"
IDLE_GRACE_S = 15.0             # on demand: recording stops this long after the last display stops
REST_AFTER_S = 60.0             # and SongBird's unit this long after that
SERVICE_START_S = 20.0          # a SongBird just started is waited for this long without a warning
SERVICE = re.compile(r"^[A-Za-z0-9@_.-]{1,64}\.service$")


def systemctl(action, unit):
    """Start or stop a systemd user unit: (ok, what systemctl said)."""
    env = dict(os.environ)
    if hasattr(os, "getuid"):
        env.setdefault("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid())
    try:
        r = subprocess.run(["systemctl", "--user", action, unit], env=env, capture_output=True,
                           text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


SONGBIRD_UNIT = "songbird.service"    # what songbird.py --install writes


def exit_units(cfg):
    """The systemd user units the kiosk's Exit stops with SITREP: SongBird's,
    when this SITREP uses the SongBird on its own machine ([listen] or
    [sources.songbird] at a loopback address, or "auto" with [songbird] from =
    "unit"). Its name is [listen] service when that is set, else the one
    songbird.py --install writes. A SongBird on another machine is that
    machine's, and is never stopped from here."""
    ls, rv = cfg.get("listen") or {}, (cfg.get("sources") or {}).get("songbird") or {}
    use = (cfg.get("songbird") or {}).get("from")

    def here(spec):
        spec = str(spec or songbirds.AUTO).strip()
        if spec == songbirds.AUTO:
            return use == "unit"
        return urlsplit(spec).hostname in ("127.0.0.1", "localhost", "::1")
    used = [s["url"] for s, on in ((ls, ls.get("enabled")), (rv, rv.get("enabled") or rv.get("meter"))) if on]
    if not any(here(u) for u in used):
        return []
    return [str(ls.get("service") or "").strip() or SONGBIRD_UNIT]


def stop_at_exit(units, marker, runner=None):
    """The kiosk's Exit: stop each of these systemd user units that is
    running (SongBird's, which keeps its NOAA watch whether a display plays
    it or not), and write down which stopped, so the next start can bring
    them back. One that is not running (a SongBird started by hand, or
    resting) is passed over. Returns [(unit, ok, what systemctl said)]."""
    runner = runner or systemctl
    out, stopped = [], []
    for unit in units:
        if not SERVICE.match(str(unit or "")) or not runner("is-active", unit)[0]:
            continue
        ok, said = runner("stop", unit)
        out.append((unit, ok, said))
        if ok:
            stopped.append(unit)
    if stopped and marker is not None:
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(json.dumps({"stopped": stopped, "at": time.time()}), encoding="utf-8")
        except OSError as e:
            log.warning("exit: could not write %s (%s); start %s by hand", marker, e, ", ".join(stopped))
    return out


def start_after_exit(marker, runner=None):
    """A start after Exit: the units Exit stopped are started again, and
    the note of them removed. Returns [(unit, ok, what systemctl said)];
    empty when the last stop was not an Exit."""
    runner = runner or systemctl
    try:
        units = json.loads(marker.read_text(encoding="utf-8")).get("stopped") or []
    except (OSError, ValueError, AttributeError):
        units = []
    try:
        marker.unlink()
    except OSError:
        pass
    # The file is the unit's own, but a name is still checked before it
    # is handed to systemctl.
    return [(u,) + tuple(runner("start", u)) for u in units if isinstance(u, str) and SERVICE.match(u)]


class Invalid(ValueError):
    """A frequency or mode the station cannot be tuned to; says why."""


def squelch_value(value):
    """[listen] squelch, checked: "off", "auto" (SongBird's FM squelch, which
    opens when a carrier quiets the hiss), or a number of dB the channel
    must stand above the noise floor (SongBird's S/N squelch, for AM, the
    reading the station's meter shows). Raises Invalid."""
    if value is None or value is False:
        return "off"
    if isinstance(value, str):
        word = value.strip().lower()
        if word in ("", "off", "open", "none"):
            return "off"
        if word == "auto":
            return "auto"
        try:
            value = float(word)
        except ValueError:
            raise Invalid("the squelch is off, auto, or dB over the noise") from None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise Invalid("the squelch is off, auto, or dB over the noise")
    if not 0 <= value <= SQUELCH_MAX_DB:
        raise Invalid("the squelch is 0 to %g dB over the noise" % SQUELCH_MAX_DB)
    return float(value)


def songbird_squelch(value):
    """The squelch as SongBird's /api/audio spells it, or "" for none."""
    v = squelch_value(value)
    return "" if v == "off" else v if v == "auto" else "snr:%g" % v


def describe_squelch(value):
    v = squelch_value(value)
    return v if isinstance(v, str) else "%g dB S/N" % v


def tuning(freq_mhz, mode):
    """A frequency in MHz and a mode, checked: (float, str), or Invalid."""
    if isinstance(freq_mhz, bool) or not isinstance(freq_mhz, (int, float)):
        raise Invalid("give the frequency in MHz")
    f = round(float(freq_mhz), 4)
    if not LOWEST_MHZ <= f <= HIGHEST_MHZ:
        raise Invalid("the frequency must be from %g to %g MHz" % (LOWEST_MHZ, HIGHEST_MHZ))
    if mode not in MODES:
        raise Invalid("the mode must be one of %s" % ", ".join(MODES))
    return f, mode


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


def audio_url(base, freq_mhz, mode, volume, squelch="off"):
    url = "%s/api/audio?freq=%s&mode=%s&agc=1&volume=%s" % (base.rstrip("/"), freq_mhz, mode, volume)
    sq = songbird_squelch(squelch)
    return url + ("&squelch=" + sq if sq else "")


class Station:
    """Records SongBird's audio for one station into a rolling buffer of
    segment files, and plays the buffer to whoever asks."""

    def __init__(self, url, freq_mhz, mode="wfm", volume=0.5, buffer_s=120, folder=None,
                 opener=None, clock=None, asker=None, squelch="off", service="", runner=None, on_demand=None):
        # An address, or a function answering the SongBird heard on the
        # network now (sitrep/songbirds.py), asked at each connection.
        self.where = url if callable(url) else url.rstrip("/")
        self.freq_mhz = float(freq_mhz)
        self.mode = str(mode)
        self.volume = volume
        self.squelch = squelch_value(squelch)
        self.url = audio_url(self.base, self.freq_mhz, self.mode, volume, self.squelch)
        self.asker = asker or self._ask
        self._tuned = 0                 # counts tunes; a connection ends when it moves
        self._asked = {}                # SongBird's /api/listen and /api/memories: (at, answer)
        self.keep = max(2, int(buffer_s) // SEGMENT_S)
        self.folder = Path(folder)
        self.opener = opener or self._open
        self.clock = clock or time.time
        self.seq = 0                    # the segment being written; those below it are whole
        self.first = 1                  # the oldest segment still kept
        self.ok = False
        self.reason = "starting"
        self.since = None               # when SongBird last began to play
        self._said = None
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._thread = None
        # On demand: SongBird's systemd user unit, started and stopped here.
        self.service = str(service or "")
        if self.service and not SERVICE.match(self.service):
            raise ValueError("[listen] service must be a systemd unit name ending .service, not %r"
                             % self.service)
        self.runner = runner or systemctl
        # Recorded only while a display plays it: with a service to start,
        # and always for a SongBird found on the network, which is another
        # machine's radio, borrowed (sitrep/songbirds.py).
        self.on_demand = bool(self.service) if on_demand is None else bool(on_demand or self.service)
        self.listeners = 0              # displays playing it now
        self.last_listener = None       # when the last one came or went
        self.started_unit = False       # SITREP started the unit, so SITREP may stop it
        self.idle_since = None

    @property
    def base(self):
        """The SongBird's address now; "" when none is heard."""
        try:
            return songbirds.resolve(self.where).rstrip("/")
        except songbirds.NotHeard:
            return ""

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

    def tune(self, freq_mhz, mode, squelch=None):
        """Play another frequency, mode or squelch from now (squelch None
        keeps it): the connection open now ends, and the next asks SongBird
        for this. Raises Invalid."""
        f, m = tuning(freq_mhz, mode)
        sq = self.squelch if squelch is None else squelch_value(squelch)
        with self._cond:
            self.freq_mhz, self.mode, self.squelch = f, m, sq
            self.url = audio_url(self.base, f, m, self.volume, sq)
            self._tuned += 1
            self.ok = False
            self.reason = "tuning to %s MHz %s" % (f, m.upper())
            self._said = None
            self._asked.pop("/api/listen", None)
        log.info("listen: tuned to %s MHz %s, squelch %s", f, m.upper(), describe_squelch(sq))

    # --- on demand ---

    def listening(self, delta):
        """A display began (+1) or stopped (-1) playing the station."""
        with self._cond:
            self.listeners = max(0, self.listeners + delta)
            self.last_listener = self.clock()
            self._cond.notify_all()

    def wanted(self):
        if not self.on_demand:
            return True
        with self._cond:
            return self.listeners > 0 or (self.last_listener is not None
                                          and self.clock() - self.last_listener < IDLE_GRACE_S)

    def _rest(self):
        """Nobody is playing it: no connection to SongBird, and in time its unit stopped."""
        now = self.clock()
        if self.idle_since is None:
            self.idle_since = now
            with self._cond:
                self.ok = False
                self.reason = "off: " + IDLE
            self._said = None
            log.info("listen: nobody is playing the station; SongBird rests")
        if self.started_unit and now - self.idle_since >= REST_AFTER_S:
            ok, said = self.runner("stop", self.service)
            self.started_unit = False
            if ok:
                # Counted from the last display's stop, the grace included.
                with self._cond:
                    last = self.last_listener
                since = now - (last if last is not None else self.idle_since)
                log.info("listen: stopped %s, nobody has played the station for %d s",
                         self.service, int(since))
            else:
                log.warning("listen: could not stop %s: %s", self.service, said)

    def _wake(self):
        """A display is playing it: SongBird's unit started, if SITREP has not. True when started now."""
        self.idle_since = None
        if not self.service or self.started_unit:
            return False
        ok, said = self.runner("start", self.service)
        self.started_unit = True
        with self._cond:
            self.ok = False
            self.reason = "starting SongBird"
        if ok:
            log.info("listen: started %s for a display playing the station", self.service)
        else:
            log.warning("listen: could not start %s: %s", self.service, said)
        return ok

    def _run(self):
        tries = 0
        quick_until = 0.0
        while not self._stop.is_set():
            if not self.wanted():
                self._rest()
                tries = 0
                with self._cond:
                    self._cond.wait(0.5)
                continue
            if self._wake():
                quick_until = self.clock() + SERVICE_START_S
            began = self.clock()
            try:
                why = self.record_once()
            except Exception as e:      # noqa: BLE001 - the recorder must outlive anything SongBird does
                # A thread that died here left the station silent, and its
                # status saying "ok", until SITREP restarted (2026-12-10).
                log.exception("listen: the recorder failed")
                why = "the recorder failed: %s" % e
            if self._stop.is_set():
                break
            if why == IDLE:
                continue
            if why == RETUNED:
                # SongBird holds the radio until it notices the old connection
                # has gone, so for a few seconds a refusal is asked again soon.
                tries, quick_until = 0, self.clock() + RETUNE_S
                continue
            if self.clock() < quick_until:
                self._stop.wait(0.5)
                continue
            self._failed(why)
            # A stream that ran a good while is tried again at once; one that
            # would not start, or kept breaking, is given longer each time.
            tries = 0 if self.since is not None and self.since >= began and self.clock() - began >= 60 else tries + 1
            self._stop.wait(1 if tries == 0 else RETRY_S[min(tries - 1, len(RETRY_S) - 1)])

    def record_once(self):
        """One connection to SongBird, recorded until it ends; returns why it ended."""
        try:
            base = songbirds.resolve(self.where).rstrip("/")
        except songbirds.NotHeard as e:
            return str(e)
        with self._cond:
            self.url = audio_url(base, self.freq_mhz, self.mode, self.volume, self.squelch)
            url, tuned = self.url, self._tuned
        try:
            resp = self.opener(url)
        except urllib.error.HTTPError as e:
            # SongBird says why in JSON: busy with another listener, no radio...
            try:
                return "SongBird would not play: %s" % json.loads(e.read().decode("utf-8", "replace")).get("reason")
            except (ValueError, OSError, AttributeError):
                return "SongBird would not play: HTTP %d" % e.code
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            return "cannot reach SongBird at %s: %s" % (base, getattr(e, "reason", e))
        self.since = self.clock()
        out = None
        try:
            with resp:
                while not self._stop.is_set():
                    if self._tuned != tuned:
                        return RETUNED
                    if not self.wanted():
                        return IDLE
                    try:
                        data = resp.read(CHUNK)
                    except (OSError, ValueError, http.client.HTTPException) as e:
                        # A SongBird restarted mid-stream ends the chunked body
                        # short: http.client's IncompleteRead.
                        return "SongBird's stream broke: %s" % e
                    if not data:
                        return "SongBird ended the stream"
                    if not self.ok:
                        self._fine(tuned)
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

    def _fine(self, tuned=None):
        with self._cond:
            # A read already under way when the station was tuned is the
            # old station: it does not say the new one is playing.
            if tuned is not None and tuned != self._tuned:
                return
            self.ok = True
            self.reason = ""
        if self._said is not None:
            log.info("listen: SongBird is playing %s MHz %s again", self.freq_mhz, self.mode.upper())
        else:
            log.info("listen: recording %s MHz %s from SongBird into %s, %d s kept",
                     self.freq_mhz, self.mode.upper(), self.folder, self.keep * SEGMENT_S)
        self._said = None

    # --- what SongBird says about it ---

    def _ask(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=ASK_TIMEOUT_S) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))

    def _asking(self, path, fresh_s):
        """SongBird's answer at path, asked at most once in fresh_s; None
        when it does not answer, which is logged once."""
        now = self.clock()
        with self._cond:
            had = self._asked.get(path)
        if had is not None and now - had[0] < fresh_s:
            return had[1]
        try:
            got = self.asker(songbirds.resolve(self.where).rstrip("/") + path)
            if not isinstance(got, dict):
                raise ValueError("not a JSON object")
        except songbirds.NotHeard as e:
            if had is None or had[1] is not None:
                log.warning("listen: %s", e)
            got = None
        except (urllib.error.URLError, OSError, ValueError) as e:
            if had is None or had[1] is not None:
                log.warning("listen: SongBird's %s did not answer: %s", path, getattr(e, "reason", e))
            got = None
        with self._cond:
            self._asked[path] = (now, got)
        return got

    def about(self):
        """For the SongBird window: the station's RDS name and RadioText when
        SongBird is playing it on WFM, and SongBird's memory channels to tune to."""
        rds = None
        heard = self._asking("/api/listen", RDS_FRESH_S)
        if (heard and heard.get("listening") and heard.get("mode") == self.mode
                and abs(float(heard.get("freq_mhz") or 0) - self.freq_mhz) < 0.0005):
            r = heard.get("rds") or {}
            if r.get("ps") or r.get("rt") or r.get("call"):
                rds = {k: r.get(k) for k in ("ps", "rt", "call", "pty_name")}
        mem = self._asking("/api/memories", PRESETS_FRESH_S) or {}
        # The operator's own memories first (SongBird's "added" is the time one
        # was saved, 0 for its seeded channels), whatever order SongBird gives.
        presets = [{"name": str(m.get("name") or ""), "mhz": float(m["mhz"]), "mode": m["mode"],
                    "saved": isinstance(m.get("added"), (int, float)) and m["added"] > 0}
                   for m in mem.get("memories") or []
                   if isinstance(m, dict) and isinstance(m.get("mhz"), (int, float))
                   and m.get("mode") in MODES]
        presets.sort(key=lambda m: not m["saved"])
        return {"rds": rds, "presets": presets, "modes": list(MODES)}

    def buffered_s(self):
        with self._cond:
            whole = max(0, self.seq - max(self.first, 1))
        return whole * SEGMENT_S

    def status(self):
        return {"ok": self.ok, "reason": self.reason, "freq_mhz": self.freq_mhz, "mode": self.mode,
                "squelch": self.squelch, "buffered_s": self.buffered_s(),
                "on_demand": self.on_demand, "resting": self.on_demand and not self.wanted()}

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
            # when SongBird's stream broke) played to its end: on to the next.
            if pos >= SEGMENT_BYTES or (not data and writing > n):
                n, pos = n + 1, 0
                continue
            if not data:
                with self._cond:
                    self._cond.wait(0.5)
