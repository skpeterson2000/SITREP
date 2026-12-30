"""A station to listen to, buffered on the unit, turned down under the scanner;
and the Settings dialog locked to the part a suggestion opened it for.

Scott, 2026-12-09, with 102.7 FM playing over the P25 calls: "record to a
file that we can discard the excess at a buffer, and then we can control
it locally." And, after a stray tap on the map moved the station 400 km
while he set up SongBird from a suggestion: "Perhaps we should lock the other
fields when accessing through a prompted button?"

Proves:

- The recorder writes SongBird's audio into SEGMENT_S segment files and
  deletes those past the buffer: the excess is discarded, and what is
  kept is the last buffer_s, byte for byte as SongBird sent it.
- SongBird refusing (its JSON reason), SongBird unreachable and a stream that
  ends each give the reason, never a raise, and the log one line per
  reason, not one per try.
- A listener is played from the segment being written, follows it as it
  grows, goes on to the next, is moved up to live when it falls behind
  the buffer, and is let go at once when the server stops.
- The server offers the station in /api/settings, its status at
  /api/listen and the sound at /api/listen.wav, a WAV stream; without a
  station none of these; and closing the server does not wait on a
  display still listening.
- On demand ([listen] service, 2026-12-11): nobody playing it, SongBird is
  neither started nor asked; the first display to play it starts SongBird's
  unit once and hears the station; when the last goes, recording stops
  after IDLE_GRACE_S and the unit is stopped after REST_AFTER_S, once. A
  service that is not a unit name is refused.
- sitrep.py refuses a [listen] with no frequency or a mode SongBird does not
  have, before any feed is fetched.
- In a real browser: the station's row in the map panel, named by its
  frequency; switched on, it plays; while a P25 call plays it is turned
  down to DUCK within half a second, and it comes back after the hold;
  it goes down DUCK_LEAD_MS before a call's title is due, so the spoken
  name before the call is under it too; the monitor's tone turns it down.
- Settings opened from a suggestion's "Set it here": the other parts are
  locked, a click on the map moves nothing, and "Show all settings"
  unlocks them; opened for the station, or from the bar, the map sets the
  position as before.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import http.client
import io
import json
import logging
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import config, listen, server, settings
from sitrep.events import Store

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())


class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelname, record.getMessage()))


lines = Lines()
logging.getLogger("sitrep.listen").addHandler(lines)
logging.getLogger("sitrep.listen").setLevel(logging.INFO)
logging.getLogger("sitrep.listen").propagate = False


def sound(seconds, start=0):
    """Audio whose every pair of bytes says where it is: sample i is i mod 65536."""
    n = int(seconds * listen.RATE)
    out = bytearray()
    for i in range(start, start + n):
        out += (i % 65536).to_bytes(2, "little")
    return bytes(out)


class Stream(io.BytesIO):
    """SongBird's /api/audio as the recorder reads it; pace slows each read."""

    def __init__(self, data, pace=0.0):
        super().__init__(data)
        self.pace = pace

    def read(self, n=-1):
        if self.pace:
            time.sleep(self.pace)
        return super().read(n)


# -- the WAV header --
h = listen.wav_header()
check("the WAV header: 44 bytes, RIFF WAVE, PCM mono 16-bit at 48 kHz, sizes the largest there are",
      (len(h), h[:4], h[8:12], int.from_bytes(h[22:24], "little"), int.from_bytes(h[24:28], "little"),
       int.from_bytes(h[34:36], "little"), h[40:44]),
      (44, b"RIFF", b"WAVE", 1, 48000, 16, b"\xff\xff\xff\xff"))
check("the buffer goes in RAM where there is one, or where it is told",
      (str(listen.buffer_dir("", 8095)).startswith(("/dev/shm", tempfile.gettempdir())),
       listen.buffer_dir("/x/y", 8095)), (True, Path("/x/y")))

# -- recording, and discarding the excess --
data = sound(32)
asked = []
st = listen.Station("http://songbird.test:7283/", 102.7, "wfm", volume=0.5, buffer_s=10, folder=TMP / "a",
                    opener=lambda url: (asked.append(url), Stream(data))[1])
st.folder.mkdir(parents=True)
why = st.record_once()
check("asked SongBird for the station: the frequency, the mode, its AGC and the volume",
      asked, ["http://songbird.test:7283/api/audio?freq=102.7&mode=wfm&agc=1&volume=0.5"])
check("  recorded until SongBird ended the stream, and said so", why, "SongBird ended the stream")
files = sorted(p.name for p in st.folder.iterdir())
check("32 s in 5 s segments, a 10 s buffer: the excess deleted, two whole segments and the one being written kept",
      (st.seq, st.first, files), (7, 5, ["seg-000005.pcm", "seg-000006.pcm", "seg-000007.pcm"]))
kept = b"".join((st.folder / f).read_bytes() for f in files)
check("  what is kept is SongBird's last 12 s, byte for byte", kept, data[4 * listen.SEGMENT_BYTES:])
check("  10 s buffered, the whole segments", st.status()["buffered_s"], 10)


class Refused(urllib.error.HTTPError):
    def __init__(self, reason):
        super().__init__("http://songbird.test", 409, "busy", {}, io.BytesIO(json.dumps({"reason": reason}).encode()))


def opener(err):
    def go(url):
        raise err
    return go


lines.lines.clear()
st.opener = opener(Refused("radio is busy with another request"))
check("SongBird refusing: its own reason", st.record_once(), "SongBird would not play: radio is busy with another request")
st.opener = opener(urllib.error.URLError(ConnectionRefusedError(111, "Connection refused")))
check("SongBird unreachable: the reason", st.record_once().startswith("cannot reach SongBird at http://songbird.test:7283"), True)
for why in ["SongBird would not play: radio is busy", "SongBird would not play: radio is busy", "cannot reach SongBird"]:
    st._failed(why)
st._fine()
check("the log: one line a reason, not one a try, and one when SongBird plays again",
      [lvl for lvl, _ in lines.lines], ["WARNING", "WARNING", "INFO"])
st._failed("cannot reach SongBird")
check("  the status says why while it cannot play", (st.status()["ok"], st.status()["reason"]),
      (False, "cannot reach SongBird"))


# SongBird restarted mid-stream: the chunked body ends short, and http.client
# says so with IncompleteRead, which is neither an OSError nor a ValueError.
# It killed the recorder's thread on the Pi, leaving the station silent and
# its status saying "ok" until SITREP restarted (2026-12-10).
class Broken(io.BytesIO):
    def read(self, n=-1):
        raise http.client.IncompleteRead(b"")


st.opener = lambda url: Broken()
check("SongBird restarted mid-stream: the reason, not a raise", st.record_once(), "SongBird's stream broke: IncompleteRead(0 bytes read)")


class Flaky:
    """An opener that raises what nobody expected, then plays."""

    def __init__(self):
        self.n = 0

    def __call__(self, url):
        self.n += 1
        if self.n == 1:
            raise RuntimeError("something nobody expected")
        return Stream(sound(30), pace=0.05)


logging.getLogger("sitrep.listen").setLevel(logging.CRITICAL)     # the traceback is expected
flaky = listen.Station("http://songbird.test", 102.7, "wfm", folder=TMP / "flaky", buffer_s=30, opener=Flaky())
listen.RETRY_S, saved_retry = (0.2,), listen.RETRY_S
flaky.start()
end = time.time() + 5
while time.time() < end and not flaky.status()["ok"]:
    time.sleep(0.02)
alive = flaky.status()["ok"]
check("  anything else the recorder raises: the thread lives, says why, and plays again",
      (alive, flaky._thread.is_alive(), flaky.opener.n), (True, True, 2))
flaky.stop()
listen.RETRY_S = saved_retry
logging.getLogger("sitrep.listen").setLevel(logging.INFO)

# -- playing to a listener --
st = listen.Station("http://songbird.test", 102.7, folder=TMP / "b", buffer_s=60)
st.folder.mkdir(parents=True)
seg = listen.SEGMENT_BYTES
st.seq, st.first = 5, 4
(st.folder / "seg-000004.pcm").write_bytes(b"\x04" * seg)
(st.folder / "seg-000005.pcm").write_bytes(b"\x05" * 1000)
got = bytearray()
stopping = threading.Event()
player = threading.Thread(target=st.play, args=(got.extend, stopping), daemon=True)
player.start()


def wait_for(cond, s=5.0):
    end = time.time() + s
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


check("a listener gets the WAV header, then the segment being written, not the older one",
      wait_for(lambda: len(got) >= 44 + 1000) and bytes(got[:44]) == listen.wav_header() and
      bytes(got[44:]) == b"\x05" * 1000, True)
with open(st.folder / "seg-000005.pcm", "ab") as f:
    f.write(b"\x05" * (seg - 1000))
(st.folder / "seg-000006.pcm").write_bytes(b"\x06" * 500)
with st._cond:
    st.seq = 6
    st._cond.notify_all()
check("  follows it as it grows, and goes on to the next",
      wait_for(lambda: len(got) == 44 + seg + 500) and bytes(got[44 + seg:]) == b"\x06" * 500, True)
# The writer races ahead and discards what the listener has not reached.
(st.folder / "seg-000009.pcm").write_bytes(b"\x09" * 700)
with st._cond:
    st.first, st.seq = 8, 9
    (st.folder / "seg-000006.pcm").write_bytes(b"\x06" * 500)    # left short: the writer moved on
    st._cond.notify_all()
check("  fallen behind the buffer, it is moved up to live",
      wait_for(lambda: bytes(got[-700:]) == b"\x09" * 700), True)
t0 = time.time()
stopping.set()
with st._cond:
    st._cond.notify_all()
player.join(3)
check("  and let go at once when the server stops", (player.is_alive(), time.time() - t0 < 1.5), (False, True))


def refused_value(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


# -- the server --
class Slow:
    """SongBird, playing as fast as real time would, until told to stop."""

    def __init__(self):
        self.i = 0

    def __call__(self, url):
        return Stream(sound(600), pace=0.1)


def serve(station, editor=None):
    port = _browser._free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [], config.load(None),
                                station=station, editor=editor)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % port


live = listen.Station("http://songbird.test", 102.7, "wfm", folder=TMP / "c", buffer_s=30, opener=Slow())
live.start()
httpd, base = serve(live)
get = lambda p: json.loads(urllib.request.urlopen(base + p, timeout=5).read())  # noqa: E731
check("/api/settings offers the station: its frequency and mode", get("api/settings")["listen"],
      {"freq_mhz": 102.7, "mode": "wfm"})
check("/api/listen: playing, and what", (wait_for(lambda: get("api/listen")["ok"]), get("api/listen")["freq_mhz"]),
      (True, 102.7))
r = urllib.request.urlopen(base + "api/listen.wav", timeout=5)
head = r.read(44)
body = r.read(listen.BYTES_PER_S // 5)
check("/api/listen.wav: a WAV stream of the station", (r.headers["Content-Type"], head == listen.wav_header(),
                                                      len(body)), ("audio/wav", True, listen.BYTES_PER_S // 5))
t0 = time.time()
httpd.shutdown()
httpd.server_close()
check("closing the server does not wait on a display still listening", time.time() - t0 < 3, True)
r.close()
live.stop()
check("  and the station's buffer goes when it stops", live.folder.exists(), False)

httpd, base = serve(None)
try:
    urllib.request.urlopen(base + "api/listen.wav", timeout=5)
    code = 200
except urllib.error.HTTPError as e:
    code = e.code
check("without a station: none offered, its status says so, and no sound",
      (get("api/settings")["listen"], get("api/listen")["ok"], code), (None, False, 404))
httpd.shutdown()
httpd.server_close()

bad = TMP / "bad.toml"
bad.write_text("[listen]\nenabled = true\nfreq_mhz = 0\n")
run = subprocess.run([sys.executable, str(ROOT / "sitrep.py"), "--config", str(bad), "--port",
                      str(_browser._free_port())], cwd=str(ROOT), capture_output=True, text=True, timeout=30)
check("sitrep.py refuses a station with no frequency, before fetching anything",
      (run.returncode, "[listen] needs freq_mhz" in run.stderr), (2, True))

# -- in a real browser --
PAGE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  for (let i = 0; i < 60 && !(settings && document.querySelector('input[name="mapctl-station"]')); i++) await nap();
  const out = {};
  const row = document.querySelector('input[name="mapctl-station"]').closest(".row");
  out.row = [row.querySelector("span").textContent, row.title];
  document.querySelector('input[name="mapctl-station"][value="on"]').click();
  for (let i = 0; i < 40 && !(station.el.currentTime > 0.5); i++) await nap();
  out.playing = [station.on, station.el.currentTime > 0.5, Math.round(station.el.volume * 100) / 100];
  for (let i = 0; i < 8 && !/under P25/.test(document.getElementById("station-say").textContent); i++) await nap();
  out.say = document.getElementById("station-say").textContent;
  audio.on = true;
  np.shown = { tag: "Law Main 1" };
  await nap(500);
  out.ducked = [Math.round(station.el.volume * 100) / 100, document.getElementById("station-say").textContent];
  np.shown = null;
  await nap(1500);
  out.held = Math.round(station.el.volume * 100) / 100;
  await nap(3000);
  out.back = Math.round(station.el.volume * 100) / 100;
  // A call's title waiting to show, 3.5 s off: the station goes down
  // DUCK_LEAD_MS before it is due, for the spoken name; an idle title
  // waiting does nothing.
  np.pending = [{ at: Date.now() + 1000, raw: "[idle]" }, { at: Date.now() + 3500, raw: "[38601] Law Main 1" }];
  await nap(1200);
  out.lead_before = Math.round(station.el.volume * 100) / 100;
  await nap(800);
  out.lead = [Math.round(station.el.volume * 100) / 100, np.shown];
  np.pending = [];
  await nap(5000);
  audio.on = false;
  chime(); await nap(500);
  out.chime = Math.round(station.el.volume * 100) / 100;

  // Settings, opened from a suggestion for SongBird.
  const where = () => document.getElementById("s-where").value;
  await openSetup("songbird");
  const was = where();
  const fs = [...document.querySelectorAll("#setup-form fieldset")];
  out.locked = fs.filter(f => f.disabled).map(f => f.id).sort();
  out.open = fs.filter(f => !f.disabled).map(f => f.id);
  out.note = [!document.getElementById("s-focus").hidden, document.getElementById("s-focus-text").textContent];
  map.fire("click", { latlng: L.latLng(47.28498, -99.7998) });
  out.tap_ignored = where() === was;
  document.getElementById("s-unlock").click();
  out.unlocked = [fs.filter(f => f.disabled).length, document.getElementById("s-focus").hidden];
  map.fire("click", { latlng: L.latLng(47.28498, -99.7998) });
  out.tap_after_unlock = where();
  closeSetup();
  await openSetup("station");
  map.fire("click", { latlng: L.latLng(46.5, -94.1) });
  out.station_field = [where(), fs.filter(f => f.disabled).length];
  closeSetup();
  await openSetup(null);
  out.from_bar = [fs.filter(f => f.disabled).length, document.getElementById("s-focus").hidden];
  closeSetup();
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    toml = TMP / "sitrep.toml"
    shutil.copy(ROOT / "sitrep.example.toml", toml)
    live = listen.Station("http://songbird.test", 102.7, "wfm", folder=TMP / "d", buffer_s=30, opener=Slow(),
                          asker=lambda url: {})
    live.start()
    httpd, base = serve(live, editor=settings.Editor(toml, ROOT / "sitrep.example.toml"))
    try:
        got = json.loads(_browser.evaluate(base, PAGE, settle=1.0, gesture=True) or "{}")
    finally:
        httpd.shutdown()
        httpd.server_close()
        live.stop()
    check("the station's row in the map panel, named by its frequency",
          got.get("row"), ["102.7", "102.7 MHz WFM through SongBird, turned down under P25 calls"])
    check("  switched on, it plays, at full volume", got.get("playing"), [True, True, 1])
    check("  and says what it is", got.get("say"), "102.7 MHz WFM, turned down under P25 calls")
    check("a P25 call playing turns it down to DUCK within half a second",
          got.get("ducked"), [0.12, "102.7 MHz WFM, turned down for P25"])
    check("  held down through the gap after the call", got.get("held"), 0.12)
    check("  and back up after", got.get("back"), 1)
    check("a call's title waiting to show: not turned down 2.3 s ahead of it, nor for an idle one",
          got.get("lead_before"), 1)
    check("  turned down 1.5 s ahead, for the spoken name, before the title shows",
          got.get("lead"), [0.12, None])
    check("the monitor's tone turns it down too", (got.get("chime") or 1) < 0.5, True)
    check("Settings from a suggestion for SongBird: everything but SongBird locked",
          (got.get("open"), len(got.get("locked") or [])), (["s-songbird"], 9))      # nine since Sirens, 2026-12-18
    check("  and it says so", got.get("note"),
          [True, "Opened for SongBird: the other settings are locked, and a click on the map moves nothing."])
    check("  a click on the map moves nothing", got.get("tap_ignored"), True)
    check("  Show all settings unlocks them", got.get("unlocked"), [0, True])
    check("  after which the map sets the position as before", got.get("tap_after_unlock"), "47.28498, -99.79980")
    check("opened for the station, the map sets the position, and the rest is locked",
          got.get("station_field"), ["46.50000, -94.10000", 9])
    check("opened from the bar, nothing is locked", got.get("from_bar"), [0, True])

# -- on demand: SongBird started by the first display to play, rested after the last --
listen.IDLE_GRACE_S, listen.REST_AFTER_S = 0.4, 0.6
ran, dialed = [], []


def runner(action, unit):
    ran.append((action, unit))
    return True, ""


def dial(url):
    dialed.append(url)
    return Slow()(url)


check("a service that is not a unit name is refused",
      refused_value(lambda: listen.Station("http://songbird.test", 102.7, folder=TMP / "x", service="songbird; reboot")),
      True)
od = listen.Station("http://songbird.test", 102.7, "wfm", folder=TMP / "od", buffer_s=30, opener=dial,
                    service="songbird.service", runner=runner)
od.start()
time.sleep(0.8)
check("on demand, nobody playing: SongBird neither started nor asked, and the status says why",
      (ran, dialed, od.status()["reason"], od.status()["resting"]), ([], [], "off: nobody is playing it", True))
httpd, base = serve(od)
r = urllib.request.urlopen(base + "api/listen.wav", timeout=10)
r.read(44)
got = r.read(listen.BYTES_PER_S // 5)
check("a display plays it: SongBird's unit started once, and the station recorded and played",
      (ran, len(dialed), len(got), od.listeners), ([("start", "songbird.service")], 1, listen.BYTES_PER_S // 5, 1))
r.close()
check("  the display goes: recording stops after the grace",
      wait_for(lambda: od.listeners == 0 and od.status()["resting"], 5), True)
check("  and SongBird's unit is stopped after its rest", wait_for(lambda: ("stop", "songbird.service") in ran, 5), True)
check("  stopped once, not again while nobody plays it",
      (time.sleep(1.0), ran.count(("stop", "songbird.service")))[1], 1)
httpd.shutdown()
httpd.server_close()
od.stop()
listen.IDLE_GRACE_S, listen.REST_AFTER_S = 15.0, 60.0

# The log says how long nobody has played it from the last display's stop,
# the grace included (it once counted from the recording's stop, 15 s short).
fake = {"t": 1000.0}
quiet = listen.Station("http://songbird.test", 102.7, "wfm", folder=TMP / "quiet", clock=lambda: fake["t"],
                       service="songbird.service", runner=runner)
quiet.started_unit = True
quiet.listening(+1)
quiet.listening(-1)                     # the last display stops at 1000
fake["t"] += listen.IDLE_GRACE_S
quiet._rest()                           # the grace is over: the recording stops
fake["t"] += listen.REST_AFTER_S
lines.lines.clear()
quiet._rest()                           # and the rest is over: the unit stops
check("the log counts from the last display's stop, the grace included",
      [m for _, m in lines.lines if "stopped songbird.service" in m],
      ["listen: stopped songbird.service, nobody has played the station for %d s"
       % (listen.IDLE_GRACE_S + listen.REST_AFTER_S)])

shutil.rmtree(TMP, ignore_errors=True)
finish()
