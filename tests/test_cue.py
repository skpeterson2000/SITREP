"""The P25 cue, in a real browser: "Public service communications", played
on the display before a call that comes after a quiet spell (Scott,
2026-12-09).

The page learns of a call when Icecast's title changes at the live edge,
and hears it the listening lag later. This drives the page's own title
handling (nowTitle) with that lag held where the test wants it, and
records when the cue is played instead of playing it. Proves:

- A call after the stream has been idle the quiet spell or longer gets
  the cue, timed to end just before the call is heard.
- The first title the display sees, a call already going, does not: it
  is where the display came in, not a call starting.
- A call straight after another, or after a short idle, does not: a busy
  exchange is not cued call by call.
- With too little lag to fit the cue before the call, it is skipped, not
  said over the call.
- Turning the audio off cancels a cue not yet played.
- The cue plays at half volume, and the clip comes from the unit.
- The listening lag is measured, not guessed from the browser's buffer:
  against a stand-in Icecast that sends a 16 s burst on connecting, as
  the real one does, the page reads the burst from the MP3 frames, and its
  lag is the burst and the player's start, steady while it plays. The
  browser's buffered range had shown 2.3 s against 16 heard, so the first
  call on the kiosk went uncued (2026-12-09).

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import json
import socket
import subprocess
import threading
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser

ROOT = Path(__file__).resolve().parent.parent

# MPEG-2 Layer III, 32 kbps, 22050 Hz, mono: what OP25's stream sends.
# A frame of silence: its header, then nothing. 576 samples, 104 bytes.
FRAME = bytes([0xFF, 0xF3, 0x40, 0xC4]) + bytes(100)
FRAME_S = 576 / 22050
BURST_S = 16


class FakeIcecast(threading.Thread):
    """A stream like Icecast's: on connecting, BURST_S seconds of frames at
    once, then frames in real time; and a status page naming it idle."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]

    def run(self):
        while True:
            conn, _ = self.sock.accept()
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        try:
            req = conn.recv(4096).decode("latin-1")
            path = req.split(" ")[1] if " " in req else "/"
            if path.startswith("/status-json.xsl"):
                body = json.dumps({"icestats": {"source": {
                    "listenurl": "http://127.0.0.1:%d/stream" % self.port, "title": "[idle]"}}}).encode()
                conn.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n"
                             b"Access-Control-Allow-Origin: *\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
                return
            conn.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: audio/mpeg\r\nCache-Control: no-cache\r\n"
                         b"Access-Control-Allow-Origin: *\r\n\r\n")
            conn.sendall(FRAME * int(BURST_S / FRAME_S))
            start, sent = time.time(), 0
            while True:
                due = int((time.time() - start) / FRAME_S) - sent
                if due > 0:
                    conn.sendall(FRAME * due)
                    sent += due
                time.sleep(0.05)
        except OSError:
            pass
        finally:
            conn.close()


LAG = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms));
  const out = {};
  // A frame header MPEG-1 128 kbps 44.1 kHz, twice, 417 bytes apart; and noise.
  const f1 = new Array(417).fill(0); f1[0] = 0xff; f1[1] = 0xfb; f1[2] = 0x90;
  out.kbps_mpeg1 = mp3Kbps(f1.concat(f1).concat([0, 0, 0, 0]));
  out.kbps_noise = mp3Kbps([0xff, 0xfb, 0x90, 0, 1, 2, 3, 0xff, 0xe0, 0, 0, 0]);
  audioSet(true);
  for (let i = 0; i < 40 && audio.burstS === null; i++) await nap(100);
  out.burst = audio.burstS;
  await nap(3000);
  out.lag_a = listenLag();
  out.played_a = audio.el.currentTime;
  await nap(4000);
  out.lag_b = listenLag();
  out.played_b = audio.el.currentTime;
  const b = audio.el.buffered;
  out.buffered_ahead = b.length ? b.end(b.length - 1) - audio.el.currentTime : null;
  out.say = document.getElementById("audio-say").textContent;
  audioSet(false);
  resolve(JSON.stringify(out));
})
"""

DRIVE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 60 && !(isFinite(CUE.el.duration) && CUE.el.duration > 0); i++) await nap(100);
  const out = {duration: CUE.el.duration, volume: CUE.el.volume, quiet_default: CUE.quietMs};
  const played = [];
  CUE.el.play = () => { played.push(Date.now()); return Promise.resolve(); };
  audio.on = true;
  CUE.quietMs = 800;
  let lag = 5;
  listenLag = () => lag;
  const len = CUE.el.duration * 1000 + CUE.gapMs;

  // The display comes in on a call already going, which then ends.
  nowTitle("[1] Already on the air");
  nowTitle("[idle]");
  await nap(1200);
  out.first_title = played.length;

  // A call after the quiet spell: cued, to end just before it is heard.
  const t0 = Date.now();
  nowTitle("[38601] Law Main 1  Brainerd");
  await nap(lag * 1000 - len + 600);
  out.after_quiet = played.length;
  out.cue_at_ms = played.length ? played[0] - t0 : null;
  out.cue_should_ms = Math.round(lag * 1000 - len);

  // A busy exchange: call to call, and a call after a short idle.
  nowTitle("[38602] Fire Main");
  nowTitle("[idle]");
  await nap(200);
  nowTitle("[38603] EMS");
  await nap(lag * 1000 + 300);
  out.busy = played.length - 1;

  // Too little lag to fit the cue before the call.
  lag = 1;
  nowTitle("[idle]");
  await nap(1000);
  nowTitle("[38604] Sheriff");
  await nap(1500);
  out.too_near = played.length - 1;

  // Audio turned off while a cue waits.
  lag = 5;
  nowTitle("[idle]");
  await nap(1000);
  nowTitle("[38605] Law Main 2");
  await nap(300);
  out.waiting = CUE.timer !== null;
  audioSet(false);
  await nap(lag * 1000);
  out.after_off = played.length - 1;

  out.clip = performance.getEntriesByType("resource").map(e => e.name).filter(u => u.endsWith("p25-cue.mp3"))
    .map(u => u.startsWith(location.origin));
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    port = _browser._free_port()
    empty = Path(tempfile.mkdtemp()) / "sitrep.toml"
    empty.write_text("")
    server = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo", "--port", str(port),
                               "--config", str(empty)],
                              cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = "http://127.0.0.1:%d/" % port
        for _ in range(100):
            try:
                urllib.request.urlopen(base + "api/events", timeout=1).read()
                break
            except OSError:
                time.sleep(0.2)
        got = json.loads(_browser.evaluate(base, DRIVE, settle=1.0) or "{}")
        check("the clip loads from the unit, about 2.9 s long",
              (got.get("clip"), round(got.get("duration") or 0, 1)), ([True], 2.9))
        check("it plays at half volume", got.get("volume"), 0.5)
        check("the quiet spell is a minute", got.get("quiet_default"), 60000)
        check("the first title seen, a call already going, is not cued", got.get("first_title"), 0)
        check("a call after the quiet spell is cued", got.get("after_quiet"), 1)
        at, should = got.get("cue_at_ms"), got.get("cue_should_ms")
        check("  ending just before the call is heard (%s ms after the title, want %s)" % (at, should),
              at is not None and should is not None and abs(at - should) < 400, True)
        check("call after call, or after a short idle: no cue", got.get("busy"), 0)
        check("too little lag to fit it before the call: skipped", got.get("too_near"), 0)
        check("audio turned off while a cue waits: it never plays",
              (got.get("waiting"), got.get("after_off")), (True, 0))
    finally:
        server.terminate()
        server.wait(timeout=10)

    # --- the lag, against a stand-in Icecast ---
    ice = FakeIcecast()
    ice.start()
    conf = Path(tempfile.mkdtemp()) / "sitrep.toml"
    conf.write_text('[sources.op25]\nenabled = true\nstream_url = "http://127.0.0.1:%d/stream"\n' % ice.port)
    port = _browser._free_port()
    server = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo", "--port", str(port),
                               "--config", str(conf)],
                              cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = "http://127.0.0.1:%d/" % port
        for _ in range(100):
            try:
                urllib.request.urlopen(base + "api/events", timeout=1).read()
                break
            except OSError:
                time.sleep(0.2)
        got = json.loads(_browser.evaluate(base, LAG, settle=1.0, gesture=True) or "{}")
        check("the bitrate read from two MP3 frame headers, and none from noise",
              (got.get("kbps_mpeg1"), got.get("kbps_noise")), (128, None))
        check("the stream plays", (got.get("played_b") or 0) > (got.get("played_a") or 0) > 0, True)
        burst = got.get("burst")
        check("the burst measured from the stream: %s s, sent %d s" % (burst and round(burst, 2), BURST_S),
              burst is not None and abs(burst - BURST_S) < 0.6, True)
        lag_a, lag_b = got.get("lag_a") or 0, got.get("lag_b") or 0
        check("the lag is the burst and the player's start (%.2f s)" % lag_a, BURST_S - 0.6 < lag_a < BURST_S + 3, True)
        check("  steady while it plays (%.2f s, then %.2f s)" % (lag_a, lag_b), abs(lag_b - lag_a) < 0.5, True)
        ahead = got.get("buffered_ahead")
        check("  where the browser's buffered range shows far less (%s s)" % (ahead and round(ahead, 1)),
              ahead is not None and ahead < lag_a - 5, True)
    finally:
        server.terminate()
        server.wait(timeout=10)

finish()
