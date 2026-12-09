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

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser

ROOT = Path(__file__).resolve().parent.parent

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

finish()
