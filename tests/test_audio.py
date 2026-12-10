"""The P25 audio, in a real browser, against a stand-in Icecast that sends
a 16 s burst on connecting and then real-time frames, as OP25's does. The
burst comes in pieces over 0.7 s, as it does across the network.

The primer, "Public service communications" (Scott, 2026-12-09), is there
to wake the speakers when the audio is switched on, so the first calls
are not missed. Proves:

- Switching the audio on plays the primer once, at half volume, from the
  unit, and the stream connects only when it has ended: it can never walk
  on a call. A primer the browser will not play does not hold the stream.
- A reconnect plays no primer; switching off and on again does.
- Switched off while the primer plays, the stream does not start.
- Nothing is played before calls: cued before each call after a quiet
  minute, the clip walked on their beginnings.
- The listening lag is measured, not guessed from the browser's buffer:
  the page reads the burst from the MP3 frames, and its lag is the burst
  and the player's start, steady while it plays. The browser's buffered
  range had shown 2.3 s against 16 heard on the kiosk, so the now-playing
  line ran 14 s ahead of the audio. A burst that trickles in is counted
  whole: across the network it took 0.5-0.7 s, a 400 ms window counted 6 s
  of 15.5, and a display elsewhere turned its station down as each call
  was received rather than as it played (2026-12-09).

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
BURST_PIECES, BURST_GAP_S = 8, 0.1     # 0.7 s from the first piece to the last


class FakeIcecast(threading.Thread):
    """A stream like Icecast's: on connecting, BURST_S seconds of frames in
    BURST_PIECES pieces BURST_GAP_S apart, then frames in real time, the
    live edge moving on while the burst goes out; and a status page naming
    it idle."""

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
            start, sent = time.time(), 0
            burst = FRAME * int(BURST_S / FRAME_S)
            piece = -(-len(burst) // BURST_PIECES)
            for i in range(0, len(burst), piece):
                conn.sendall(burst[i:i + piece])
                time.sleep(BURST_GAP_S)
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


AUDIO = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, ms) => { for (let t = 0; t < ms && !f(); t += 100) await nap(100); return f(); };
  const out = {};
  // A frame header MPEG-1 128 kbps 44.1 kHz, twice, 417 bytes apart; and noise.
  const f1 = new Array(417).fill(0); f1[0] = 0xff; f1[1] = 0xfb; f1[2] = 0x90;
  out.kbps_mpeg1 = mp3Kbps(f1.concat(f1).concat([0, 0, 0, 0]));
  out.kbps_noise = mp3Kbps([0xff, 0xfb, 0x90, 0, 1, 2, 3, 0xff, 0xe0, 0, 0, 0]);
  out.no_cue = typeof cueBefore === "undefined" && typeof CUE === "undefined";

  const plays = [];
  const realPlay = PRIMER.el.play.bind(PRIMER.el);
  PRIMER.el.play = () => { plays.push(Date.now()); return realPlay(); };
  out.before = [audio.on, audio.startedAt];
  audioSet(true);
  await until(() => audio.startedAt, 10000);
  out.primer_plays = plays.length;
  out.primer_len = PRIMER.el.duration;
  out.primer_volume = PRIMER.el.volume;
  out.stream_after_ms = audio.startedAt - plays[0];
  out.primer_from = performance.getEntriesByType("resource").map(e => e.name)
    .filter(u => u.endsWith("p25-primer.mp3")).map(u => u.startsWith(location.origin));

  await until(() => audio.burstS !== null, 4000);
  out.burst = audio.burstS;
  await nap(3000);
  out.lag_a = listenLag();
  out.played_a = audio.el.currentTime;
  await nap(4000);
  out.lag_b = listenLag();
  out.played_b = audio.el.currentTime;
  const b = audio.el.buffered;
  out.buffered_ahead = b.length ? b.end(b.length - 1) - audio.el.currentTime : null;

  // Calls after a quiet spell, as the titles say: nothing played for them.
  nowTitle("[idle]"); await nap(300); nowTitle("[38601] Law Main 1"); await nap(1500);
  out.for_calls = plays.length - 1;

  // A reconnect: no primer.
  const s1 = audio.startedAt;
  audioStart();
  await until(() => audio.startedAt !== s1, 3000);
  await nap(1000);
  out.after_reconnect = plays.length - 1;

  // Off and on again: the primer again, then the stream.
  audioSet(false);
  await nap(300);
  const s2 = audio.startedAt;
  audioSet(true);
  await until(() => audio.startedAt !== s2, 10000);
  out.after_reswitch = plays.length - 1;

  // Off while the primer plays: the stream does not start.
  audioSet(false);
  await nap(300);
  const s3 = audio.startedAt;
  audioSet(true);
  await nap(800);
  audioSet(false);
  await nap(4000);
  out.started_after_off = audio.startedAt !== s3;

  // A primer the browser will not play: the stream starts at once.
  PRIMER.el.play = () => Promise.reject(new Error("blocked"));
  const s4 = audio.startedAt, t4 = Date.now();
  audioSet(true);
  await until(() => audio.startedAt !== s4, 3000);
  out.blocked_start_ms = audio.startedAt !== s4 ? audio.startedAt - t4 : null;
  audioSet(false);
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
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
        got = json.loads(_browser.evaluate(base, AUDIO, settle=1.0, gesture=True) or "{}")
        check("the audio starts off", got.get("before"), [False, 0])
        check("switched on: the primer plays once, from the unit, at half volume",
              (got.get("primer_plays"), got.get("primer_from"), got.get("primer_volume")), (1, [True], 0.5))
        length = got.get("primer_len") or 0
        after = (got.get("stream_after_ms") or 0) / 1000
        check("  and the stream connects when it has ended (%.2f s after it began, %.2f s long)" % (after, length),
              length > 2 and length - 0.1 <= after <= length + 1.0, True)
        check("nothing is played for calls after a quiet spell, and the per-call cue is gone",
              (got.get("for_calls"), got.get("no_cue")), (0, True))
        check("a reconnect plays no primer", got.get("after_reconnect"), 0)
        check("switched off and on again: the primer again", got.get("after_reswitch"), 1)
        check("switched off while the primer plays: the stream does not start", got.get("started_after_off"), False)
        blocked = got.get("blocked_start_ms")
        check("a primer the browser will not play does not hold the stream (%s ms)" % blocked,
              blocked is not None and blocked < 1000, True)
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
