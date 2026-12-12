"""P25 activity from OP25's web terminal: who is talking, whether it is
encrypted, and whether a radio has pressed its emergency button.

OP25 (boatbod's, and KC9SP's fork of it) serves its HTTP terminal when
started with terminal_type "http:<host>:<port>". SITREP posts the same
request OP25's own page does, [{"command": "update", "arg1": 0, "arg2": 0}],
and reads the channel_update in the answer: per receiver, the talkgroup,
its tag, the system, the source radio, and the encrypted and emergency
flags. It never asks for the call log, because OP25 empties that log for
whoever reads it, and its own page would lose it.

What this can and cannot say: OP25 reports metadata, not what was said
and not where. So SITREP shows which talkgroups are busy, emergency
button presses, and when everything heard is encrypted. A talkgroup is put
on the map only where the talkgroup directory places it (talkgroups.py:
OP25's tags files, TowerWitch's import, and [[talkgroups]] in sitrep.toml). Incident types and addresses are in the audio, and
SITREP does not transcribe it.

OP25 decodes on its own Pi. This asks it over the network, a few seconds
apart, which costs that Pi almost nothing. For the meters, a needle for
each of the site's frequencies, it also reads OP25's configs in its apps
folder, when this unit can see it, to know which frequencies its dongles
reach.

The same answer carries OP25's view of its own receiver: the trunk_update
with the control channel's message count ("tsbks" in its top line), the
site, NAC and control frequency, and each receiver's frequency and tuning
error in the channel_update. So a quiet hour can be told from a deaf
receiver: when OP25 still answers but its count of control channel
messages stops rising, it is not decoding the control channel, and
without that it follows no calls at all. The rate is measured here, on
SITREP's clock, so the two machines' clocks need not agree.
"""

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from .events import Event
from .fetch import USER_AGENT
from .talkgroups import Directory

log = logging.getLogger("sitrep.op25")

UPDATE = [{"command": "update", "arg1": 0, "arg2": 0}]
CALL_GAP_S = 8          # a talkgroup silent this long has ended its call
SECURE_WITHIN_S = 120   # how far back the now-playing line is told of encrypted calls
ALL_ENCRYPTED_MIN = 5   # calls needed before "everything is encrypted" is said
NO_CONTROL_S = 20       # no new control channel message this long: not decoding
TUNE_WARN_HZ = 3000     # a receiver this far off is near the edge of locking
CONFIG_CHECK_S = 60     # OP25's config is read again this often, for its dongles' windows
USED_WRITE_S = 600      # when each frequency was last used is written at most this often
USB_ROOT = "/sys/bus/usb/devices"   # where Linux lists what is on the USB bus
RTL_VENDORS = {"0bda"}  # Realtek: the RTL2832U in every RTL-SDR dongle
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def post_update(url, timeout=3.0):
    req = urllib.request.Request(url, data=json.dumps(UPDATE).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "[]")


def channels(messages):
    """The busy channels in one answer from OP25: dicts with tgid, tag,
    system, srcaddr, srctag, encrypted, emergency. Idle receivers and the
    control channel have no talkgroup and are left out."""
    out = []
    for m in messages if isinstance(messages, list) else []:
        if not isinstance(m, dict) or m.get("json_type") != "channel_update":
            continue
        for cid in m.get("channels") or []:
            ch = m.get(str(cid))
            if not isinstance(ch, dict):
                continue
            tgid = ch.get("tgid")
            if not tgid:
                continue
            out.append({"tgid": int(tgid), "tag": str(ch.get("tag") or "").strip(),
                        "system": str(ch.get("system") or "").strip(),
                        "srcaddr": int(ch.get("srcaddr") or 0),
                        "srctag": str(ch.get("srctag") or "").strip(),
                        "encrypted": bool(ch.get("encrypted")),
                        "emergency": bool(ch.get("emergency"))})
    return out


def receiver(messages):
    """OP25's view of its own receiver in one answer: from the trunk_update,
    the control channel message count, system, site, NAC and control
    frequency; from the channel_update, each receiver's frequency, what it
    is on, and its tuning error. Only what the answer holds is returned, so
    an OP25 that reports less is never taken for a broken one."""
    out = {}
    for m in messages if isinstance(messages, list) else []:
        if not isinstance(m, dict):
            continue
        if m.get("json_type") == "trunk_update":
            for v in m.values():
                if not isinstance(v, dict) or not v.get("top_line"):
                    continue
                count = re.search(r"tsbks (\d+)", str(v["top_line"]))
                if count:
                    out["tsbks"] = int(count.group(1))
                out["system"] = str(v.get("system") or "")
                if v.get("rfid") is not None and v.get("stid") is not None:
                    out["site"] = "%s.%s" % (v["rfid"], v["stid"])
                if isinstance(v.get("nac"), int) and v["nac"]:
                    out["nac"] = "%X" % v["nac"]
                if v.get("rxchan"):
                    out["cc_mhz"] = round(float(v["rxchan"]) / 1e6, 5)
                # The frequencies OP25 has seen the site use: voice grants,
                # the control channel and its alternates ("secondary").
                seen = {}
                fd = v.get("frequency_data")
                for f, d in (fd.items() if isinstance(fd, dict) else []):
                    try:
                        seen[round(float(f) / 1e6, 5)] = str((d or {}).get("type") or "voice")
                    except (TypeError, ValueError):
                        pass
                for f in v.get("secondary") or []:
                    try:
                        seen.setdefault(round(float(f) / 1e6, 5), "alternate")
                    except (TypeError, ValueError):
                        pass
                if seen:
                    out["seen"] = seen
                if isinstance(v.get("rfid"), int) and isinstance(v.get("stid"), int):
                    out["site_ids"] = (v["rfid"], v["stid"])
                break
        elif m.get("json_type") == "channel_update":
            rx = []
            for cid in m.get("channels") or []:
                c = m.get(str(cid))
                if not isinstance(c, dict):
                    continue
                err = c.get("error")
                r = {"name": str(c.get("name") or cid),
                     "mhz": round(float(c["freq"]) / 1e6, 5) if c.get("freq") else None,
                     "on": str(c.get("tag") or "").strip(),
                     "error_hz": int(err) if isinstance(err, (int, float)) else None}
                # KC9SP's multi_rx.py adds the symbols' MER and the dongle's
                # name; boatbod's sends neither, and then neither is here.
                if "mer" in c:
                    mer = c.get("mer")
                    r["mer_db"] = round(float(mer), 1) if isinstance(mer, (int, float)) else None
                if c.get("device"):
                    r["device"] = str(c["device"])
                rx.append(r)
            out["receivers"] = rx
    return out


def is_control(r, cc_mhz):
    """Whether a receiver from receiver() is on the control channel."""
    return r["on"].lower() == "control channel" or bool(cc_mhz and r["mhz"] == cc_mhz)


def running_devices(apps_dir, receivers):
    """The devices section of the OP25 config that is running: in OP25's
    apps folder, the most recently changed config whose channels include
    every receiver OP25 reports, each on the same dongle. None when no
    config there matches, or OP25 names no dongles (boatbod's does not)."""
    want = {(r["name"], r["device"]) for r in receivers if r.get("device")}
    if not apps_dir or not want:
        return None
    best = None
    for p in Path(apps_dir).expanduser().glob("*.json"):
        try:
            cfg = json.loads(p.read_text())
            changed = p.stat().st_mtime
        except (OSError, ValueError):
            continue
        if not (isinstance(cfg, dict) and isinstance(cfg.get("devices"), list)
                and isinstance(cfg.get("channels"), list)):
            continue
        have = {(str(c.get("name")), str(c.get("device") or "")) for c in cfg["channels"] if isinstance(c, dict)}
        if want <= have and (best is None or changed > best[0]):
            best = (changed, cfg["devices"])
    return best[1] if best else None


def newest_devices(apps_dir):
    """The devices section of the most recently changed config in OP25's
    apps folder that has devices and channels: OP25's dongles when OP25
    is not running to say which config it has, as when a dongle it needs
    is missing and it cannot start. None when there is none."""
    best = None
    for p in Path(apps_dir).expanduser().glob("*.json") if apps_dir else []:
        try:
            cfg = json.loads(p.read_text())
            changed = p.stat().st_mtime
        except (OSError, ValueError):
            continue
        if (isinstance(cfg, dict) and isinstance(cfg.get("devices"), list) and cfg["devices"]
                and isinstance(cfg.get("channels"), list) and (best is None or changed > best[0])):
            best = (changed, cfg["devices"])
    return best[1] if best else None


def device_serial(d):
    """The serial a config's dongle is chosen by, from its args
    ("rtl=00000120"), or None when it is chosen by its place in the USB
    list ("rtl=0") or not at all: only a serial says which dongle it is."""
    m = re.search(r"\brtl=([^,\s]+)", str((d or {}).get("args") or ""))
    return m.group(1) if m and len(m.group(1)) >= 3 else None


def usb_serials(root=USB_ROOT):
    """The serials of the RTL-SDR dongles on this machine's USB bus, read
    from sysfs, or None when the bus cannot be read (not Linux)."""
    try:
        entries = list(Path(root).iterdir())
    except OSError:
        return None
    out = set()
    for d in entries:
        try:
            if (d / "idVendor").read_text().strip().lower() in RTL_VENDORS:
                out.add((d / "serial").read_text().strip())
        except OSError:
            continue
    return out


def reach_mhz(rate, usable=1.0):
    """How far from a dongle's center OP25 will tune a channel, MHz: as
    p25_demodulator.py's set_relative_frequency, half the usable part of
    the sample rate (the config's usable_bw_pct, 1.0 when unset) less half
    the rate out of the first decimator (its get_decim). 2.4 Msps at 0.95:
    1.092 MHz, not the 1.2 that half the rate would say (2026-12-11)."""
    s, if1 = int(rate), 0
    for f in (24000, 25000, 32000):
        if s % f or (s // f) & 1:
            continue
        q = s // f
        if1 = s / (q // 4 if q >= 40 and q & 3 == 0 else q // 2)
        break
    return max(0.0, (rate * usable / 2 - if1 / 2) / 1e6)


def device_windows(devices, receivers, down=False):
    """{dongle: (lowest MHz, highest MHz)} OP25 can tune a channel to, from
    the config's devices (each its center frequency, sample rate and usable
    part, reach_mhz), for each dongle OP25 reports a receiver on: one that
    is not running hears nothing. With `down`, the windows of the config's
    dongles OP25 reports no receiver on instead: expected, and not running
    (a dongle that failed or came unplugged), whose frequencies are INOP."""
    up = {r["device"] for r in receivers if r.get("device")}
    out = {}
    for d in devices or []:
        try:
            name, mhz, rate = str(d["name"]), float(d["frequency"]) / 1e6, float(d["rate"])
            usable = float(d.get("usable_bw_pct", 1.0))
        except (KeyError, TypeError, ValueError):
            continue
        if (name in up) != down:
            half = reach_mhz(rate, usable)
            out[name] = (round(mhz - half, 6), round(mhz + half, 6))
    return out


def meter_frequencies(receivers, cc_mhz, site=None, seen=None, windows=None, down=None, why=None):
    """A needle for each of the site's frequencies, rather than each of
    OP25's receivers: Scott, 2026-12-10, a dial "for each monitored channel
    or frequency". The frequencies are the site's own when the site export
    names them (sites.py), or else those OP25 has seen the site use, and
    any a receiver is on. The control channel first, then the voice
    channels from the bottom of the band, then the alternate control
    channels. Each reads the MER of whichever receiver is decoding it: the
    control channel always, a voice channel while it carries a call, and
    otherwise None (idle). A receiver on the active control channel decodes
    it; one on a voice channel without a call is not counted.

    Each is `ready` when a running dongle's window (device_windows) takes
    it in, so a call there would be heard; False when none does; None when
    the windows are not known. Scott, 2026-12-11: the waiting channels
    shown "unlit, with the needle resting", to "demonstrate to the user
    that all dongles are up, and functioning properly, ready to receive".

    `inop` names the dongle that should reach it and is not running, when
    no running one reaches it either (`down`, device_windows with down);
    None otherwise. Scott, 2026-12-12: an "INOP" flag "when a dongle has
    failed or is not connected to an expected meter". `why` says why a
    dongle is down, {dongle: text}, when there is more to say than that it
    is not running: that it is not on the USB bus, say."""
    freqs = {}
    for f, control in (site or {}).get("freqs") or []:
        freqs[round(f, 4)] = "alternate" if control else "voice"
    if not freqs:
        for f, kind in (seen or {}).items():
            freqs[round(f, 4)] = "alternate" if kind in ("control", "alternate") else "voice"
        for r in receivers:
            if r.get("mhz"):
                freqs.setdefault(round(r["mhz"], 4), "voice")
    cc = round(cc_mhz, 4) if cc_mhz else None
    if cc:
        freqs[cc] = "control"
    out = []
    for f, role in freqs.items():
        on = [r for r in receivers if r.get("mhz") and round(r["mhz"], 4) == f]
        if role == "control":
            dec = [r for r in on if is_control(r, cc_mhz)] or on
        else:
            dec = [r for r in on if r.get("mer_db") is not None and not is_control(r, cc_mhz)]
        r = dec[0] if dec else None
        ready = True if r and r.get("mer_db") is not None else (
            None if windows is None else any(lo <= f <= hi for lo, hi in windows.values()))
        inop = None
        if not ready:
            inop = next((d for d, (lo, hi) in sorted((down or {}).items()) if lo <= f <= hi), None)
        out.append({"mhz": f, "role": role, "mer_db": r.get("mer_db") if r else None,
                    "channel": r["name"] if r else None, "device": (r.get("device") or None) if r else None,
                    "ready": ready,
                    "inop": ((why or {}).get(inop) or "dongle %s is not running" % inop) if inop else None})
    rank = {"control": 0, "voice": 1, "alternate": 2}
    out.sort(key=lambda c: (rank[c["role"]], c["mhz"]))
    return out


def gone(missing):
    """{name: serial} of dongles not on the bus, said: "dongle sdr1
    (00000200) is not connected", "dongles sdr0 (00000120) and sdr1
    (00000200) are not connected"."""
    names = ["%s (%s)" % (d, missing[d]) for d in sorted(missing)]
    said = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return "dongle%s %s %s not connected" % ("s" if len(names) > 1 else "", said,
                                            "are" if len(names) > 1 else "is")


class Monitor:
    """Polls OP25 every few seconds, joins what it sees into calls, and
    hands the store a summary: one event per busy talkgroup, one per
    emergency button press, and the busy-day incident, if any (busy.py)."""

    name = "op25"
    label = "P25"

    def __init__(self, url, store, talkgroups=None, interval=3.0, window_min=30,
                 clock=None, getter=None, directory=None, sites=None, apps="", devices=None, used_path=None,
                 usb_root="auto"):
        self.url = url.rstrip("/") + "/"
        self.sites = sites          # sites.Sites: the site OP25 is on, by name
        self.apps = apps            # OP25's apps folder, for its config's dongles
        self.devices = devices      # or the dongles themselves (the demo's)
        self._devices = (None, None)    # (when read, the running config's devices)
        self._known = None          # the running config's devices, the last time there were any
        self._newest = (None, None)     # (when read, newest_devices), for an OP25 that is not running
        # Where to look for the dongles on the USB bus: this machine's, when
        # OP25 runs on it too, as on the Pi; a test's stand-in folder; or
        # None, not looked for (OP25 on another machine).
        if usb_root == "auto":
            usb_root = USB_ROOT if urlsplit(self.url).hostname in LOOPBACK else None
        self.usb_root = usb_root
        self.missing = {}           # the config's dongles not on the bus: {name: serial}
        self.store = store
        self.directory = directory or Directory(manual=talkgroups)
        self._next_refresh = 0.0
        self.interval = max(1.0, float(interval))
        self.window = float(window_min) * 60
        self.clock = clock or time.time
        self.getter = getter or post_update
        self.calls = []             # dicts: tgid, tag, system, start, end, encrypted, emergency, units
        self.open = {}              # tgid -> the call still going
        # The talk groups on the air at the last poll, each with the earliest
        # it can have started: the poll before the one that first saw it. A
        # display holds a conversation open while its reply is still being
        # said (on_air; Scott, 2026-12-11).
        self.air = {}
        self.last_ok = None
        self.last_error = None
        self.failures = 0
        self.rx = {}                # OP25's receiver, as receiver() reads it, plus the rate
        self.last_call = None       # when a call was last heard, past the window too
        self.busy = None            # busy.Busy: an incident's line in the list, when one is watched for
        # When each of the site's frequencies last carried something (the
        # control channel, a call), kept in used_path across restarts, so a
        # meter in standby can show its age (Scott, 2026-12-11).
        self.used_path = Path(used_path) if used_path else None
        self.used, self.used_since, self._used_written, self._used_dirty = {}, None, 0.0, False
        # The site OP25 was last on, kept with them, so the meters can show
        # its frequencies INOP when OP25 cannot start after a restart.
        self.kept_site = None
        if self.used_path and self.used_path.exists():
            try:
                kept = json.loads(self.used_path.read_text())
                self.used = {str(k): float(v) for k, v in kept.get("used", {}).items()}
                self.used_since = float(kept["since"]) if kept.get("since") else None
                self.kept_site = dict(kept["site"]) if isinstance(kept.get("site"), dict) else None
            except (OSError, ValueError, TypeError, AttributeError) as e:
                log.warning("cannot read %s (%s): the meters' ages start again", self.used_path, e)
        self._stop = threading.Event()
        self._lock = threading.Lock()

    # --- one poll ---

    def poll(self, now=None):
        now = self.clock() if now is None else now
        self.check_dongles(now)
        try:
            answer = self.getter(self.url)
            busy = channels(answer)
        except (urllib.error.URLError, OSError, ValueError) as e:
            self.failures += 1
            if self.failures == 1 or self.failures % 100 == 0:
                log.warning("cannot reach OP25 at %s: %s (keeping the last picture)", self.url, e)
            self.last_error = "cannot reach OP25 at %s: %s" % (self.url, getattr(e, "reason", e))
            return False
        if self.failures:
            log.info("OP25 back after %d failed polls", self.failures)
        before = self.last_ok
        self.failures, self.last_error, self.last_ok = 0, None, now
        self._track(receiver(answer), now)
        with self._lock:
            self.air = {str(ch["tgid"]): self.air.get(str(ch["tgid"]), now if before is None else before)
                        for ch in busy}
            if busy:
                self.last_call = now
            for ch in busy:
                call = self.open.get(ch["tgid"])
                if call is None or now - call["end"] > CALL_GAP_S:
                    call = {"tgid": ch["tgid"], "tag": ch["tag"], "system": ch["system"],
                            "start": now, "end": now, "encrypted": False, "emergency": False,
                            "units": []}
                    self.calls.append(call)
                    self.open[ch["tgid"]] = call
                call["end"] = now
                call["tag"] = ch["tag"] or call["tag"]
                call["encrypted"] |= ch["encrypted"]
                if ch["emergency"] and not call["emergency"]:
                    call["emergency"] = True
                    log.warning("P25 emergency: %s on %s (%s)",
                                ch["srctag"] or ch["srcaddr"], ch["tag"] or ch["tgid"], ch["system"])
                unit = ch["srctag"] or (str(ch["srcaddr"]) if ch["srcaddr"] else "")
                if unit and unit not in call["units"]:
                    call["units"].append(unit)
            cutoff = now - self.window
            self.calls = [c for c in self.calls if c["end"] >= cutoff]
            self.open = {t: c for t, c in self.open.items() if c["end"] >= cutoff}
        if now >= self._next_refresh:
            self._next_refresh = now + 60
            try:
                self.directory.refresh()
            except Exception:
                log.exception("talkgroup directory refresh failed")
        self.store.replace("op25", self.events(now), now)
        return True

    def on_air(self, now=None):
        """The talk groups on the air now, as {tgid: earliest start}, by
        this unit's clock; none when the last answer from OP25 is too old to
        say (two polls missed)."""
        now = self.clock() if now is None else now
        with self._lock:
            if self.last_ok is None or now - self.last_ok > 2 * self.interval + 1:
                return {}
            return dict(self.air)

    def secure(self, now=None, within=SECURE_WITHIN_S):
        """The encrypted calls that ended in the last `within` seconds, for
        the now-playing line. OP25 skips them, so nothing of them reaches
        the audio stream and the line would say "Quiet" through each one:
        it says "secure communications" instead, so a listener knows the
        call was there and could not be heard, and that the system is not
        having a moment (Scott, 2026-12-10). Each: the talkgroup, its name
        as the list gives it, the radios heard, when it started and last
        was heard, and whether it is still going."""
        now = self.clock() if now is None else now
        with self._lock:
            calls = [dict(c, units=list(c["units"])) for c in self.calls
                     if c["encrypted"] and c["end"] >= now - within]
        return [{"tgid": c["tgid"], "name": self.directory.label(c["tgid"], c["tag"]),
                 "units": c["units"], "start": c["start"], "end": c["end"],
                 "going": now - c["end"] <= CALL_GAP_S} for c in calls]

    def _track(self, info, now):
        """Keep OP25's receiver picture and time its control channel."""
        with self._lock:
            rx = self.rx
            for k in ("system", "site", "nac", "cc_mhz", "receivers", "seen", "site_ids"):
                if k in info:
                    rx[k] = info[k]
            n = info.get("tsbks")
            if n is None:
                return
            prev, prev_t = rx.get("tsbks"), rx.get("tsbks_at")
            if prev is None or n < prev:
                # first look, or OP25 started again and counts from zero
                rx["moving_at"], rx["rate"] = now, None
            elif n > prev:
                rx["moving_at"] = now
                rx["rate"] = (n - prev) / (now - prev_t) if now > prev_t else None
            rx["tsbks"], rx["tsbks_at"] = n, now

    def receiver_status(self, now=None):
        """What the page shows of OP25's receiver, or None before OP25 has
        said anything about it. control is "decoding", "lost" (OP25 answers
        but no control channel message for NO_CONTROL_S), or "unknown"
        (this OP25 does not report a message count)."""
        now = self.clock() if now is None else now
        with self._lock:
            rx = dict(self.rx)
            last_call = self.last_call
        if not rx:
            return None
        if rx.get("moving_at") is None:
            control = "unknown"
        elif now - rx["moving_at"] > NO_CONTROL_S:
            control = "lost"
        else:
            control = "decoding"
        cc = None
        for r in rx.get("receivers") or []:
            if is_control(r, rx.get("cc_mhz")):
                cc = r
                break
        err = cc["error_hz"] if cc else None
        return {"control": control,
                "rate": round(rx["rate"], 1) if rx.get("rate") is not None and control == "decoding" else None,
                "silent_s": int(now - rx["moving_at"]) if control == "lost" else None,
                "system": rx.get("system", ""), "site": rx.get("site", ""), "nac": rx.get("nac", ""),
                "cc_mhz": rx.get("cc_mhz"), "tuning_hz": err,
                "tuning_warn": err is not None and abs(err) >= TUNE_WARN_HZ,
                "receivers": rx.get("receivers") or [], "last_call": last_call}

    # --- what it says ---

    def heard(self, now=None):
        """Counts over the window: calls, encrypted calls, emergencies."""
        with self._lock:
            calls = list(self.calls)
        return {"calls": len(calls), "encrypted": sum(c["encrypted"] for c in calls),
                "emergencies": sum(c["emergency"] for c in calls),
                "minutes": int(self.window // 60)}

    def meter(self, now=None):
        """The receiver meters' P25 part: the site OP25 is on, by name when
        the site export has it, and a needle for each of its frequencies:
        its MER, whether a dongle reaches it, and how long since it was
        used. Or the reason there is none."""
        now = self.clock() if now is None else now
        missing = dict(self.missing)
        why = {d: "dongle %s (%s) is not connected" % (d, ser) for d, ser in missing.items()}
        if self.last_ok is None or now - self.last_ok > 10 * self.interval:
            said = self.last_error or (
                "OP25 has not answered for %d s" % (now - self.last_ok) if self.last_ok is not None
                else "OP25 has not answered yet")
            out = {"ok": False, "reason": "%s; %s" % (gone(missing), said) if missing else said}
            # The site's frequencies INOP: those a missing dongle reaches
            # for that, the rest for the OP25 that is not answering. On a
            # fresh start, only when a dongle is missing or OP25 has been
            # quiet for ten polls, not in the moment before it first answers.
            if self.last_ok is not None or missing or self.failures > 10:
                devices = self.known_devices(now)
                wins = {d: w for d, w in device_windows(devices, [], down=True).items() if d in why}
                out.update(self._inop_site(said, [(wins[d], why[d]) for d in sorted(wins)]))
            return out
        rx = self.receiver_status(now) or {}
        recs = rx.get("receivers") or []
        if not any("mer_db" in r for r in recs):
            return {"ok": False, "reason": "this OP25 does not report MER (KC9SP's multi_rx.py does)"}
        with self._lock:
            seen, ids = dict(self.rx.get("seen") or {}), self.rx.get("site_ids")
        known = self.sites.get(*ids) if self.sites and ids else None
        site = self._site(rx, known)
        self._keep_site(rx, ids)
        devices = self.devices if self.devices is not None else self.running_devices(now, recs)
        # A dongle pulled from under a running OP25 can leave its receiver
        # reporting the last thing it heard; one not on the bus hears nothing.
        # A control channel silent for NO_CONTROL_S while OP25 answers is a
        # dongle that hears nothing too, or an OP25 gone deaf: Scott's test,
        # 2026-12-12, froze it for three and a half minutes with every meter
        # still lit.
        out_of = set(missing)
        if rx.get("control") == "lost":
            cc = next((r for r in recs if is_control(r, rx.get("cc_mhz")) and r.get("device")), None)
            if cc and cc["device"] not in out_of:
                out_of.add(cc["device"])
                why[cc["device"]] = "no control channel message for %d s on dongle %s" % (
                    rx.get("silent_s") or 0, cc["device"])
        live = [r for r in recs if r.get("device") not in out_of] if out_of else recs
        windows = device_windows(devices, live) if devices is not None else None
        down = device_windows(devices, live, down=True) if devices is not None else None
        freqs = meter_frequencies(live, rx.get("cc_mhz"), known, seen, windows, down, why)
        self._note_used(freqs, now)
        return {"ok": True, "site": site, "frequencies": freqs}

    def check_dongles(self, now):
        """Look for the config's dongles on the USB bus, by serial, and say
        in the log when one leaves or comes back. Every poll: a dongle
        unplugged, or switched off at a powered hub, is INOP on the meters
        by the next one, named, rather than when OP25 notices (Scott,
        2026-12-12, who switched them off to see what the program did)."""
        if self.usb_root is None:
            return
        devices = self.known_devices(now)
        on = usb_serials(self.usb_root) if devices else None
        if on is None:
            return
        missing = {}
        for d in devices:
            ser = device_serial(d) if isinstance(d, dict) else None
            if ser and ser not in on:
                missing[str(d.get("name"))] = ser
        for d in sorted(set(missing) - set(self.missing)):
            log.warning("dongle %s (%s) is not on the USB bus", d, missing[d])
        for d in sorted(set(self.missing) - set(missing)):
            log.info("dongle %s (%s) is back on the USB bus", d, self.missing[d])
        self.missing = missing

    def known_devices(self, now):
        """The dongles OP25 is meant to have: the demo's, the running
        config's, the last running config's, or else the newest config in
        OP25's apps folder (read again every CONFIG_CHECK_S), for an OP25
        that has not run since this program started."""
        if self.devices is not None:
            return self.devices
        if self._known is not None:
            return self._known
        when, devices = self._newest
        if when is None or now - when >= CONFIG_CHECK_S:
            devices = newest_devices(self.apps)
            self._newest = (now, devices)
        return devices

    def _keep_site(self, rx, ids):
        """Note the site OP25 is on, for the used file (_inop_site after a restart)."""
        if not ids:
            return
        site = {"ids": list(ids), "cc_mhz": rx.get("cc_mhz"), "system": rx.get("system", ""),
                "site": rx.get("site", "")}
        if site != self.kept_site:
            with self._lock:
                self.kept_site, self._used_dirty = site, True

    def _inop_site(self, reason, per=()):
        """An OP25 that has stopped, or cannot start: the site it was on,
        and each of the site's frequencies INOP, for the reason, so the bar
        shows every dongle out rather than one card. `per`: [((lowest MHz,
        highest MHz), reason)] for the frequencies a missing dongle reaches.
        The site is the one OP25 last named, or the one kept from before a
        restart. {} without the site export."""
        with self._lock:
            rx, ids = dict(self.rx), self.rx.get("site_ids")
        if not ids and self.kept_site and self.kept_site.get("ids"):
            k = self.kept_site
            ids = tuple(k["ids"])
            rx = {"cc_mhz": k.get("cc_mhz"), "system": k.get("system", ""), "site": k.get("site", "")}
        known = self.sites.get(*ids) if self.sites and ids else None
        if not known or not known.get("freqs"):
            return {}
        cc = round(rx["cc_mhz"], 4) if rx.get("cc_mhz") else None
        freqs = []
        for f, control in known["freqs"]:
            f = round(f, 4)
            role = "control" if f == cc else "alternate" if control else "voice"
            freqs.append({"mhz": f, "role": role, "mer_db": None, "channel": None, "device": None,
                          "ready": False,
                          "inop": next((t for (lo, hi), t in per if lo <= f <= hi), reason)})
        rank = {"control": 0, "voice": 1, "alternate": 2}
        freqs.sort(key=lambda c: (rank[c["role"]], c["mhz"]))
        return {"site": self._site(rx, known), "frequencies": freqs}

    @staticmethod
    def _site(rx, known):
        return {"id": rx.get("site", ""), "system": rx.get("system", ""),
                "name": (known or {}).get("name") or None, "county": (known or {}).get("county") or None}

    def site_now(self, now=None):
        """The site OP25 is on: its numbers, its system, and its name and
        county when the site export has them (Jenkins, Crow Wing). None
        before OP25 has named one, or when it has not answered lately.
        The now-playing line names it with each call."""
        now = self.clock() if now is None else now
        if self.last_ok is None or now - self.last_ok > 10 * self.interval:
            return None
        with self._lock:
            rx, ids = dict(self.rx), self.rx.get("site_ids")
        if not rx.get("site"):
            return None
        return self._site(rx, self.sites.get(*ids) if self.sites and ids else None)

    def _note_used(self, freqs, now):
        """Each frequency's idle_s: how long since it last carried the
        control channel or a call, or since this unit began to look, for one
        it has never seen used. Kept in used_path, written at most every
        USED_WRITE_S: an age in hours and days needs no more."""
        with self._lock:
            if self.used_since is None:
                self.used_since, self._used_dirty = now, True
            for f in freqs:
                k = "%.4f" % f["mhz"]
                if f["mer_db"] is not None:
                    self.used[k] = now
                    self._used_dirty = True
                    f["idle_s"] = None
                else:
                    f["idle_s"] = max(0, round(now - self.used.get(k, self.used_since)))
            if not (self.used_path and self._used_dirty and now - self._used_written >= USED_WRITE_S):
                return
            self._used_written, self._used_dirty = now, False
            data = {"since": self.used_since, "used": dict(self.used)}
            if self.kept_site:
                data["site"] = dict(self.kept_site)
        try:
            self.used_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.used_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data))
            tmp.replace(self.used_path)
        except OSError as e:
            log.warning("cannot write %s: %s", self.used_path, e)

    def running_devices(self, now, receivers):
        """OP25's config's dongles (running_devices), read again every
        CONFIG_CHECK_S; a config that cannot be found is said once in the log."""
        when, devices = self._devices
        if when is None or now - when >= CONFIG_CHECK_S:
            devices = running_devices(self.apps, receivers)
            if devices is not None:
                self._known = devices
            if devices is None and self.apps and when is None:
                log.info("no config in %s matches OP25's receivers; the meters cannot say which "
                         "frequencies its dongles reach", self.apps)
            self._devices = (now, devices)
        return devices

    def all_encrypted(self):
        h = self.heard()
        return h["calls"] >= ALL_ENCRYPTED_MIN and h["encrypted"] == h["calls"]

    def events(self, now):
        with self._lock:
            calls = list(self.calls)
        by_tg = {}
        for c in calls:
            by_tg.setdefault(c["tgid"], []).append(c)
        out = []
        for tgid, cs in by_tg.items():
            last = max(cs, key=lambda c: c["end"])
            place = self.directory.get(tgid)
            label = self.directory.label(tgid, last["tag"])
            about = self.directory.details(tgid)
            known_enc = place.get("encrypted")
            clear = [c for c in cs if not c["encrypted"]]
            points = []
            if place.get("lat") is not None and place.get("lon") is not None:
                points = [(float(place["lat"]), float(place["lon"]))]
            enc = len(cs) - len(clear)
            out.append(Event(
                id="tg-%d" % tgid,
                source="op25",
                kind="radio",
                title="%s: %d call%s in %d min" % (label, len(cs), "" if len(cs) == 1 else "s",
                                                   self.window // 60),
                time=last["end"],
                severity=0,
                points=points,
                summary="Talkgroup %d on %s%s.%s%s Last heard %s." % (
                    tgid, last["system"] or "P25", " (" + about + ")" if about else "",
                    " %d of them encrypted." % enc if enc else "",
                    " RadioReference lists it as encrypted." if known_enc and not enc else "",
                    time.strftime("%H:%M:%SZ", time.gmtime(last["end"]))),
                place=place.get("area", ""),
                expires=last["end"] + self.window,
                tier_hint="local",
                color=self.directory.color(label),
            ))
            for c in cs:
                if not c["emergency"]:
                    continue
                out.append(Event(
                    id="em-%d-%d" % (tgid, int(c["start"])),
                    source="op25",
                    kind="radio",
                    title="Emergency button on %s" % label,
                    time=c["start"],
                    severity=3,
                    points=points,
                    summary="A radio on talkgroup %d (%s) sent the P25 emergency flag. Units "
                            "heard on the call: %s. This is the flag only; what was said is "
                            "not shown." % (tgid, c["system"] or "P25", ", ".join(c["units"]) or "unknown"),
                    place=place.get("area", ""),
                    expires=c["end"] + self.window,
                    tier_hint="local",
                    color=self.directory.color(label),
                ))
        if self.busy is not None:
            out += self.busy.events(now)
        return out

    # --- the same face as a Source, for the bar ---

    def status(self, now=None):
        now = self.clock() if now is None else now
        h = self.heard()
        if self.last_ok is None:
            state = "waiting" if self.last_error is None else "down"
        elif self.last_error or now - self.last_ok > 10 * self.interval:
            state = "stale"
        elif self.all_encrypted():
            state = "encrypted"
        else:
            state = "live"
        rx = self.receiver_status(now)
        note = None
        if state in ("live", "encrypted") and rx and rx["control"] == "lost":
            state = "no-control"
            mins = rx["silent_s"] // 60
            note = ("OP25 answers, but has decoded no control channel message for %s%s, so it "
                    "follows no calls. Usually the receiver has drifted off frequency%s, the "
                    "antenna or its cable, or the site is off the air." % (
                        "%d min" % mins if mins else "%d s" % rx["silent_s"],
                        " (control channel %.4f MHz)" % rx["cc_mhz"] if rx.get("cc_mhz") else "",
                        " (tuning error %.1f kHz)" % (rx["tuning_hz"] / 1000.0)
                        if rx.get("tuning_hz") is not None else ""))
        elif state == "encrypted":
            note = ("All %d calls heard in the last %d min were encrypted. OP25 cannot decode "
                    "them, so P25 adds nothing here but activity." % (h["calls"], h["minutes"]))
        elif h["calls"] and h["encrypted"]:
            note = "%d of %d calls in the last %d min were encrypted." % (
                h["encrypted"], h["calls"], h["minutes"])
        return {"name": self.name, "label": self.label, "state": state,
                "events": self.store.count(self.name, now), "last_ok": self.last_ok,
                "error": self.last_error, "note": note, "heard": h, "receiver": rx}

    def _run(self):
        while not self._stop.is_set():
            self.poll()
            self._stop.wait(self.interval if not self.failures else min(60, self.interval * 10))

    def start(self):
        threading.Thread(target=self._run, name="src-op25", daemon=True).start()

    def stop(self):
        self._stop.set()
