"""Sound the alert: buzzer, push notification, speaker, phone page.

Which channels run is set in settings.toml ([alert] channels). Each steps
aside on its own: no GPIO (not a Pi, or gpiozero missing) means no buzzer,
no network means the push waits in the database and goes when it can, no
audio player means no speaker tone. Each absence is logged once, and one
channel failing never stops another.

The buzzer's GPIO handle is always closed in a finally: a pin left driven
high leaves the buzzer screaming until the next reboot.
"""

import math
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import wave
from datetime import datetime, timedelta, timezone

from . import config, paths, store
from .logs import Once, log

_absent = set()
_push_state = Once("push")
_buzz_lock = threading.Lock()


def _say_absent(channel, reason):
    if channel not in _absent:
        _absent.add(channel)
        log.info("alert channel %s not available: %s", channel, reason)


def sound(title, body, url=None):
    """Raise the alert on every configured channel. Returns {channel: result}.
    Buzzer and speaker run in a thread so the caller is not held for the
    length of the pattern."""
    s = config.settings()["alert"]
    results = {}
    log.info("ALERT: %s", title)
    for ch in s["channels"]:
        try:
            if ch == "buzzer":
                missing = buzzer_missing()
                if missing:
                    _say_absent("buzzer", missing)
                    results[ch] = "unavailable"
                else:
                    threading.Thread(target=buzz, args=(s["buzzer"],), daemon=True, name="buzzer").start()
                    results[ch] = "started"
            elif ch == "push":
                results[ch] = push(title, body, url, s["push"])
            elif ch == "speaker":
                threading.Thread(target=speaker, args=(s["speaker"],), daemon=True, name="speaker").start()
                results[ch] = "started"
            elif ch == "page":
                results[ch] = "the open page will sound on its next check"
        except Exception:  # noqa: BLE001 - one channel failing must not silence the rest
            log.exception("alert channel %s failed", ch)
            results[ch] = "failed"
    return results


# ------------------------------------------------------------------ buzzer

def buzzer_missing():
    """Why the buzzer cannot sound here, or None if it can be tried."""
    try:
        import gpiozero  # noqa: F401 - only asking whether it is there
    except ImportError:
        return "gpiozero is not installed (on a Pi: pip install gpiozero lgpio)"
    return None


def buzz(cfg):
    """Beep an active buzzer on a GPIO pin. One pattern at a time."""
    try:
        from gpiozero import Buzzer
        from gpiozero.exc import BadPinFactory, GPIOZeroError
    except ImportError:
        _say_absent("buzzer", "gpiozero is not installed (on a Pi: pip install gpiozero lgpio)")
        return "unavailable"
    if not _buzz_lock.acquire(blocking=False):
        log.debug("buzzer already sounding; not overlapping a second pattern")
        return "busy"
    bz = None
    try:
        try:
            bz = Buzzer(int(cfg["pin"]))
        except (BadPinFactory, GPIOZeroError, OSError) as exc:
            _say_absent("buzzer", "GPIO%s cannot be opened: %s" % (cfg["pin"], exc))
            return "unavailable"
        for r in range(int(cfg.get("rounds", 1))):
            for _ in range(int(cfg["beeps"])):
                bz.on()
                time.sleep(float(cfg["on_seconds"]))
                bz.off()
                time.sleep(float(cfg["off_seconds"]))
            if r + 1 < int(cfg.get("rounds", 1)):
                time.sleep(3)
        log.debug("buzzer pattern done on GPIO%s", cfg["pin"])
        return "sounded"
    finally:
        if bz is not None:
            try:
                bz.off()
                bz.close()
            except Exception as exc:  # noqa: BLE001 - closing must not raise over the pattern's result
                log.warning("buzzer on GPIO%s did not close cleanly: %s", cfg["pin"], exc)
        _buzz_lock.release()


# -------------------------------------------------------------------- push

def push(title, body, url, cfg):
    """Queue a push and try to send everything queued. 'sent' or 'queued'."""
    if not cfg.get("topic"):
        _say_absent("push", "no ntfy topic set in settings ([alert.push] topic)")
        return "unavailable"
    try:
        store.queue_push(title, body, url or cfg.get("click") or "")
    except Exception:  # noqa: BLE001 - the database being down must not stop the attempt
        log.exception("could not queue the push; trying it once directly")
        return "sent" if _send(title, body, url, cfg)[0] else "failed"
    sent = flush(cfg)
    return "sent" if sent else "queued"


def flush(cfg=None):
    """Send queued pushes, oldest first. Called on each sentinel pass, so an
    alert raised offline goes out once the network is back. Returns how
    many went."""
    cfg = cfg or config.settings()["alert"]["push"]
    if not cfg.get("topic"):
        return 0
    sent = 0
    limit = datetime.now(timezone.utc) - timedelta(hours=float(cfg.get("retry_hours", 24)))
    for p in store.pending_pushes():
        created = datetime.fromisoformat(p["created"])
        if created < limit:
            log.warning("push %r dropped after %s h undelivered", p["title"], cfg.get("retry_hours", 24))
            store.push_done(p["id"], "expired")
            continue
        late = datetime.now(timezone.utc) - created
        title = p["title"] if late < timedelta(minutes=10) else "%s (delayed %d min)" % (
            p["title"], late.total_seconds() // 60)
        ok, reason = _send(title, p["body"], p["url"], cfg)
        if ok:
            store.push_done(p["id"], "sent")
            sent += 1
        else:
            store.push_retry(p["id"], reason)
            break  # the network is down; the rest would fail the same way
    return sent


def _header(value):
    """HTTP headers are Latin-1; ntfy reads UTF-8 titles sent this way."""
    return value.encode("utf-8").decode("latin-1")


def _send(title, body, url, cfg):
    target = "%s/%s" % (cfg["server"].rstrip("/"), cfg["topic"])
    headers = {"Title": _header(title), "Priority": str(cfg.get("priority", "urgent")), "Tags": "rotating_light",
               "User-Agent": "SITREP/0.1"}
    if url:
        headers["Click"] = url
    try:
        req = urllib.request.Request(target, data=body.encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as r:
            log.debug("push sent: HTTP %s for %r", r.status, title)
        _push_state.ok("ntfy")
        return True, None
    except urllib.error.HTTPError as exc:
        reason = "HTTP %d %s" % (exc.code, exc.reason)
    except (urllib.error.URLError, OSError) as exc:
        reason = str(getattr(exc, "reason", exc))
    _push_state.fail("ntfy", "%s (queued for retry)" % reason)
    return False, reason


# ----------------------------------------------------------------- speaker

def _tone_file(cfg):
    """A WAV of the alert pattern, made once with the standard library."""
    path = paths.ensure("alert") / ("tone_%d_%d.wav" % (int(cfg["hz"]), int(cfg["beeps"])))
    if path.exists():
        return path
    rate, hz = 22050, float(cfg["hz"])
    frames = bytearray()
    for _ in range(int(cfg["beeps"])):
        for i in range(int(rate * 0.5)):
            frames += struct.pack("<h", int(12000 * math.sin(2 * math.pi * hz * i / rate)))
        frames += b"\x00\x00" * int(rate * 0.25)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    log.debug("alert tone written to %s", path)
    return path


def speaker(cfg):
    try:
        path = _tone_file(cfg)
    except OSError as exc:
        _say_absent("speaker", "cannot write the tone file: %s" % exc)
        return "unavailable"
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME)
        return "sounded"
    player = shutil.which("aplay") or shutil.which("afplay") or shutil.which("paplay")
    if not player:
        _say_absent("speaker", "no audio player found (aplay, afplay or paplay)")
        return "unavailable"
    try:
        subprocess.run([player, "-q", str(path)] if player.endswith("aplay") else [player, str(path)],
                       timeout=30, check=True, capture_output=True)
        return "sounded"
    except (subprocess.SubprocessError, OSError) as exc:
        log.warning("speaker tone failed with %s: %s", os.path.basename(player), exc)
        return "failed"
