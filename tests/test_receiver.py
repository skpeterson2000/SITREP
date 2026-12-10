"""The receiver meter: how far what RAVEN is listening to stands above the noise.

Scott, 2026-12-09, setting the HackRF to hear GhostNet on 14.107 MHz:
"Let's include a pseudo-analog SNR meter with it - I am nearly positive
this will have terrible reception with the present antenna in the present
location."

Proves:

- The SNR is RAVEN's channel power less its noise floor raised to the
  channel's width: the numbers read off the OP25 Pi's HackRF on an empty
  14.107 MHz come to about 0 dB, and a channel's width follows its mode.
- RAVEN is asked at most once in RAVEN_FRESH_S however many displays ask,
  and GHOST once a JS8 cycle; a neighbor's requests offer no gzip.
- RAVEN up but listening to nothing (its 404), RAVEN unreachable, and
  GHOST with JS8Call down each give the reason, never a raise; the log
  gets one line when a neighbor stops answering, not one a poll, and one
  when it answers again.
- What JS8Call has decoded lately: the signals from the last hour, the
  latest with its age and SNR, and the best; nothing decoded says so; and
  without GHOST there is no JS8Call line.
- /api/receiver answers with the reading when the meter is on and
  {"on": false} when it is off, /api/settings says which, the meter is off
  by default and the Settings dialog can switch it.
- In a real browser on the radio demo: the meter is shown with its
  reading, the needle stands at the angle for the SNR, upright at 20 dB
  and on its peg below 0, RAVEN's reason replaces the reading when it has
  none, and the demo without its radio (--demo=web), the meter off,
  shows none.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import json
import logging
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import config, demo, receiver, server, settings
from sitrep.events import Store
from sitrep.fetch import FetchError

ROOT = Path(__file__).resolve().parent.parent
NOW = 1796872650.0

# RAVEN's scope on the OP25 Pi, 2026-12-09, 14.107 MHz USB with nothing on it.
EMPTY = {"ok": True, "mode": "usb", "tuned_hz": 14107000, "bin_hz": 585.9375, "noise_floor_db": -57.4,
         "signal_db": -51.8, "peak": 0.492, "gains": {"lna_db": 24, "vga_db": 0}, "load": 0.125}

# -- the arithmetic --
check("an empty 14.107 MHz on the Pi's HackRF reads about 0 dB", receiver.snr_db(EMPTY), -0.5)
check("  12 dB more in the channel reads 12 dB more", receiver.snr_db(dict(EMPTY, signal_db=-39.8)), 11.5)
check("a channel's width follows its mode: NFM is 16 kHz, so its floor is 8.2 dB higher than SSB's",
      abs(receiver.snr_db(dict(EMPTY, mode="usb")) - receiver.snr_db(dict(EMPTY, mode="nfm")) - 8.24) < 0.1, True)
check("a scope with no reading in it is None, not a raise",
      [receiver.snr_db({}), receiver.snr_db(dict(EMPTY, bin_hz=0)), receiver.snr_db(dict(EMPTY, signal_db=None))],
      [None, None, None])


class Net:
    """RAVEN and GHOST as a getter: what each answers, and what was asked."""

    def __init__(self):
        self.scope = EMPTY
        self.heard = {"band": {}, "calls": {}, "ghostnet": []}
        self.asked = []
        self.headers = []

    def __call__(self, url, headers=None, **_):
        self.asked.append(url)
        self.headers.append(headers or {})
        if url.endswith("/api/scope"):
            if isinstance(self.scope, Exception):
                raise self.scope
            return json.dumps(self.scope).encode()
        if isinstance(self.heard, Exception):
            raise self.heard
        return json.dumps(self.heard).encode()


class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelname, record.getMessage()))


lines = Lines()
logging.getLogger("sitrep.receiver").addHandler(lines)
logging.getLogger("sitrep.receiver").setLevel(logging.INFO)
logging.getLogger("sitrep.receiver").propagate = False

# -- asking RAVEN --
net = Net()
rx = receiver.Receiver("http://raven.test:7283/", getter=net, clock=lambda: NOW)
first = rx.reading()
check("the reading: on, the SNR, the frequency, the mode and its width",
      [first.get(k) for k in ("on", "ok", "snr_db", "freq_mhz", "mode", "width_hz")],
      [True, True, -0.5, 14.107, "usb", 2400])
check("  with the floor, the channel, the gains and the converter's peak, for the tooltip",
      [first.get(k) for k in ("floor_db", "signal_db", "lna_db", "vga_db", "peak")], [-57.4, -51.8, 24, 0, 0.492])
check("  asked of RAVEN's /api/scope, with no gzip offered",
      (net.asked, net.headers[0].get("Accept-Encoding")), (["http://raven.test:7283/api/scope"], "identity"))
check("  without GHOST there is no JS8Call line", "js8" in first, False)
for _ in range(5):
    rx.reading()
check("six displays asking at once are one question to RAVEN", len(net.asked), 1)
saved = receiver.RAVEN_FRESH_S
receiver.RAVEN_FRESH_S = 0
net.scope = dict(EMPTY, signal_db=-39.8)
check("  and once it is stale, RAVEN is asked again", (rx.reading()["snr_db"], len(net.asked)), (11.5, 2))

net.scope = FetchError("HTTP 404 from http://raven.test:7283/api/scope")
lines.lines.clear()
got = [rx.reading() for _ in range(3)][-1]
check("RAVEN up and listening to nothing: its reason, not a raise",
      (got["on"], got["ok"], got["reason"]), (True, False, "RAVEN is not listening to anything"))
net.scope = FetchError("cannot reach http://raven.test:7283/api/scope: [Errno 111] Connection refused")
got = rx.reading()
check("RAVEN unreachable: the fetch's own reason", got["reason"].endswith("Connection refused"), True)
net.scope = dict(EMPTY, ok=False, reason="nothing is being listened to")
check("a scope that says it has no reading gives RAVEN's reason", rx.reading()["reason"], "nothing is being listened to")
net.scope = EMPTY
rx.reading()
rx.reading()
check("the log: one line each time the reason changes, not one a poll, and one when RAVEN answers again",
      [lvl for lvl, _ in lines.lines], ["WARNING", "WARNING", "WARNING", "INFO"])
check("  the last says RAVEN answers again", lines.lines[-1][1], "receiver meter: RAVEN answers again")
receiver.RAVEN_FRESH_S = saved


# -- what JS8Call has decoded, through GHOST --
def row(ago_s, snr, offset):
    return {"FREQ": 14107000 + offset, "OFFSET": offset, "SNR": snr, "UTC": int((NOW - ago_s) * 1000),
            "TEXT": "N0CALL: @GHOSTNET HB EN35 ♢"}


net = Net()
net.heard = {"band": {"1200": row(120, -12, 1200), "1650": row(600, -5, 1650), "800": row(7200, 3, 800),
                      "900": {"SNR": "?", "UTC": 0}}, "calls": {}, "ghostnet": []}
rx = receiver.Receiver("http://raven.test:7283", "http://ghost.test:5200", getter=net, clock=lambda: NOW)
j = rx.reading()["js8"]
check("JS8Call's decodes: the last hour's signals, the latest with its age and SNR, and the best",
      j, {"ok": True, "signals": 2, "latest_snr": -12, "latest_age_s": 120, "best_snr": -5})
check("  asked of GHOST's /api/js8/heard", net.asked[-1], "http://ghost.test:5200/api/js8/heard")
for _ in range(4):
    rx.reading()
check("  once a JS8 cycle, however often the meter asks", sum(u.endswith("/heard") for u in net.asked), 1)
check("nothing decoded in the last hour says so",
      receiver.decodes({"band": {"800": row(7200, 3, 800)}}, NOW), {"ok": True, "signals": 0})
saved = receiver.GHOST_FRESH_S
receiver.GHOST_FRESH_S = 0
net.heard = {"error": "JS8Call is not running (or its TCP API is off)"}
check("GHOST up with JS8Call down: GHOST's reason", rx.reading()["js8"],
      {"ok": False, "reason": "JS8Call is not running (or its TCP API is off)"})
net.heard = FetchError("cannot reach http://ghost.test:5200/api/js8/heard: refused")
got = rx.reading()
check("GHOST unreachable: the reason, and RAVEN's reading still there",
      (got["js8"]["ok"], got["js8"]["reason"].endswith("refused"), got["ok"], got["snr_db"]), (False, True, True, -0.5))
receiver.GHOST_FRESH_S = saved

# -- the demo's made-up receiver --
scope = json.loads(demo.raven_scope(NOW))
snrs = [receiver.snr_db(json.loads(demo.raven_scope(NOW + s))) for s in range(0, 600, 7)]
check("the radio demo's RAVEN: 7.107 MHz USB, fading between about 0 and 16 dB",
      (scope["tuned_hz"], scope["mode"], min(snrs) >= -0.5, max(snrs) <= 16.5, max(snrs) - min(snrs) > 8),
      (7107000, "usb", True, True, True))

# -- the setting, and the server --
cfg = config.load(None)
check("the meter is off by default", cfg["sources"]["raven"]["meter"], False)
check("  and the Settings dialog may switch it", "sources.raven.meter" in settings.FIELDS, True)


def serve(rx):
    port = _browser._free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [], config.load(None),
                                receiver=rx)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/" % port
    get = lambda p: json.loads(urllib.request.urlopen(base + p, timeout=5).read())  # noqa: E731
    out = (get("api/receiver"), get("api/settings")["receiver_meter"])
    httpd.shutdown()
    httpd.server_close()
    return out


reading, said = serve(receiver.Receiver("http://raven.test", getter=Net(), clock=lambda: NOW))
check("/api/receiver with the meter on: the reading", (reading["on"], reading["snr_db"], said), (True, -0.5, True))
check("  with it off: {on: false}, and the settings say so", serve(None), ({"on": False}, False))

# -- in a real browser --
LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const box = document.getElementById("rxmeter");
  const tuned = box.querySelector(".rx-tuned");
  for (let i = 0; i < 60 && !(settings && (box.hidden || tuned.textContent)); i++) await nap();
  const out = {shown: !box.hidden, setting: !!document.getElementById("s-raven-meter")};
  if (box.hidden) { resolve(JSON.stringify(out)); return; }
  for (let i = 0; i < 40 && !box.querySelector(".rx-js8").textContent; i++) await nap();
  out.tuned = tuned.textContent;
  out.js8 = box.querySelector(".rx-js8").textContent;
  out.ticks = box.querySelectorAll(".rx-tick").length;
  out.numbers = [...box.querySelectorAll(".rx-num")].map(t => t.textContent);
  clearInterval(RX.timer);
  const angle = () => {
    const m = new DOMMatrix(getComputedStyle(box.querySelector(".rx-needle")).transform);
    return Math.round(Math.atan2(m.b, m.a) * 180 / Math.PI * 10) / 10;
  };
  const reading = {on: true, ok: true, snr_db: 20, mode: "usb", freq_mhz: 14.107, width_hz: 2400,
                   floor_db: -57.4, signal_db: -31.3, lna_db: 24, vga_db: 0, peak: 0.5};
  rxDraw(reading); await nap(1400);
  out.at20 = [angle(), tuned.textContent];
  rxDraw(Object.assign({}, reading, {snr_db: 10})); await nap(1400);
  out.at10 = angle();
  rxDraw(Object.assign({}, reading, {snr_db: -3.2})); await nap(1400);
  out.below = [angle(), tuned.textContent.includes("S/N −3.2 dB")];
  rxDraw({on: true, ok: false, reason: "RAVEN is not listening to anything"}); await nap(1400);
  out.down = [box.classList.contains("off"), tuned.textContent, angle() < -46];
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    empty = Path(tempfile.mkdtemp()) / "sitrep.toml"
    empty.write_text("")
    for kind in ("radio", "web"):
        port = _browser._free_port()
        cmd = [sys.executable, str(ROOT / "sitrep.py"), "--demo=" + kind, "--port", str(port), "--config", str(empty)]
        proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            base = "http://127.0.0.1:%d/" % port
            for _ in range(100):
                try:
                    urllib.request.urlopen(base + "api/events", timeout=1).read()
                    break
                except OSError:
                    time.sleep(0.2)
            got = json.loads(_browser.evaluate(base, LOOK, 1280, 800) or "{}")
        finally:
            proc.terminate()
            proc.wait(timeout=10)
        if kind == "radio":
            check("the radio demo shows the meter, and Settings has its switch", (got.get("shown"), got.get("setting")),
                  (True, True))
            check("  its reading: 7.107 MHz USB, the SNR in 2.4 kHz",
                  (got.get("tuned") or "").startswith("7.107 MHz USB · S/N ") and
                  (got.get("tuned") or "").endswith(" dB in 2.4 kHz"), True)
            check("  and what JS8Call has decoded, through GHOST", (got.get("js8") or "").startswith("JS8Call: "), True)
            check("  a scale from 0 to 40 dB, a tick every 5", (got.get("numbers"), got.get("ticks")),
                  (["0", "10", "20", "30", "40"], 9))
            check("the needle stands upright at 20 dB", got.get("at20"),
                  [0, "14.107 MHz USB · S/N +20.0 dB in 2.4 kHz"])
            check("  at 10 dB a quarter of the way over: 22.5 degrees left", got.get("at10"), -22.5)
            check("  below 0 it rests on its peg, and the figure says how far below", got.get("below"), [-48.4, True])
            check("RAVEN with no reading: its reason in place of the reading, the needle down",
                  got.get("down"), [True, "RAVEN is not listening to anything", True])
        else:
            check("the demo without its radio, the meter off, shows none", got.get("shown"), False)

finish()
