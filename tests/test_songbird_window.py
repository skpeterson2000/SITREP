"""The SongBird window: the station's volume on each display, and tuning it.

Scott, 2026-12-10: "add a RAVEN window that allows the user to change
broadcast radio's volume relative to the rest of the system, and change
frequencies", above the meters, with OP25's now-playing line moved down
beside the P25 entries it is about.

Proves:

- listen.tuning() takes a frequency in MHz and one of SongBird's modes, and
  refuses anything else with a sentence.
- The squelch (Scott, 2026-12-10, on the air band guard channel: "much
  noise and no signals") is off, auto, or dB over the noise, which SongBird
  is asked for as its S/N squelch, snr:N; anything else is refused.
- Station.tune() ends the connection open now and the next asks SongBird for
  the new frequency and mode; SongBird still holding the radio for a moment
  after is asked again soon, without a line in the log; until it plays,
  the status says it is tuning.
- Station.about() gives the RDS name and RadioText only when SongBird is
  playing this station's frequency and mode, SongBird's memory channels in
  the modes SITREP knows, asks SongBird no more than its freshness allows,
  and a SongBird that does not answer is one log line, not one per ask.
- The server: /api/listen says whether this display may tune; POST
  /api/listen tunes and writes [listen] to sitrep.toml, refused (403) for
  a display settings.allow_from does not name or a request from another
  site, and a bad mode is a 400 that writes nothing. /api/listen/about
  passes about() on.
- In a real browser: the window sits above the meters, and the P25
  now-playing line below them, just above the list; it names the station
  by its RDS name, with the RadioText and the frequency; On plays it;
  the volume slider sets this display's level and the ducking works on top
  of it; the level is remembered; a step up tunes the unit once the taps
  stop, and the map panel's row follows; a memory channel tunes to it;
  the squelch asks SongBird for it at once, and is kept.
- Under the controls (Scott, 2026-12-10: "so one can see the signal and
  the product"): the station's S/N needle, moved there from the meters,
  beside a VU needle on the audio the page plays. A tone at -18 dBFS
  reads 0 VU at full volume, at 40%, and turned down under P25, since the
  needle reads the station, not the slider. The needle steps five times
  a second with no glide, and a meter shown again as it was writes
  nothing: drawn ten times a second with a glide, the OP25 Pi's kiosk
  browser ran at 70% of a core while the station played (2026-12-12). With the station's needle
  gone, no empty meter box is left beside the map.
- The needles at the meter bar's brightnesses (Scott, 2026-12-12: off
  "should go down to the Standby level of brightness. It can then
  progress through the levels of brightness while the radio starts"):
  off, standby; starting, monitoring; playing, active; turned down for
  P25, monitoring; not playing, off.
- A play that fails because SongBird is not there keeps the station on and
  says nothing about a press; only a browser that blocks sound asks for
  one (it said "press On" for a stopped SongBird, 2026-12-11).

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import io
import json
import re
import logging
import math
import shutil
import struct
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
log = logging.getLogger("sitrep.listen")
log.addHandler(lines)
log.setLevel(logging.INFO)
log.propagate = False


class Stream(io.BytesIO):
    """SongBird's /api/audio, a tenth of a second a read, for as long as asked."""

    def read(self, n=-1):
        time.sleep(0.05)
        return b"\x00\x01" * (listen.CHUNK // 2)


# A 1 kHz tone at -18 dBFS RMS, the VU needle's 0 VU: a tenth of a second
# is a hundred whole cycles, so the reads join without a click.
TONE = b"".join(struct.pack("<h", round(10 ** (-18 / 20) * math.sqrt(2) * 32767 *
                                        math.sin(2 * math.pi * 1000 * i / listen.RATE)))
                for i in range(listen.RATE // 10))


class Tone(io.BytesIO):
    """SongBird playing a steady tone at 0 VU."""
    def read(self, n=-1):
        time.sleep(0.05)
        return TONE


class Busy(urllib.error.HTTPError):
    def __init__(self):
        super().__init__("http://songbird.test", 409, "busy", {},
                         io.BytesIO(json.dumps({"reason": "radio is busy with another request"}).encode()))


class SongBird:
    """SongBird's /api/audio, refusing the first `busy` connections after each tune."""

    def __init__(self, stream=None):
        self.asked = []
        self.busy = 0
        self.stream = stream or Stream

    def __call__(self, url):
        self.asked.append(url)
        if self.busy:
            self.busy -= 1
            raise Busy()
        return self.stream()


def wait_for(cond, s=5.0):
    end = time.time() + s
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def refused(fn):
    try:
        fn()
    except listen.Invalid as e:
        return str(e)
    return None


# -- what a tune may be --
check("a frequency in MHz and a mode SongBird has",
      (listen.tuning(102.7, "wfm"), listen.tuning(162.55, "nfm"), listen.tuning(7, "usb")),
      ((102.7, "wfm"), (162.55, "nfm"), (7.0, "usb")))
check("  refused with a sentence: no number, a bool, out of range, an unknown mode",
      [refused(lambda: listen.tuning("102.7", "wfm")), refused(lambda: listen.tuning(True, "wfm")),
       refused(lambda: listen.tuning(0, "wfm")), refused(lambda: listen.tuning(102.7, "fm"))],
      ["give the frequency in MHz", "give the frequency in MHz", "the frequency must be from 0.5 to 6000 MHz",
       "the mode must be one of am, disc, lsb, nfm, usb, wfm"])

# -- the squelch --
check("the squelch: off, auto, or dB over the noise",
      [listen.squelch_value(v) for v in (None, "", "off", "Auto", 6, "10", 0)],
      ["off", "off", "off", "auto", 6.0, 10.0, 0.0])
check("  refused with a sentence",
      [refused(lambda: listen.squelch_value("loud")), refused(lambda: listen.squelch_value(-3)),
       refused(lambda: listen.squelch_value(True)), refused(lambda: listen.squelch_value(99))],
      ["the squelch is off, auto, or dB over the noise", "the squelch is 0 to 60 dB over the noise",
       "the squelch is off, auto, or dB over the noise", "the squelch is 0 to 60 dB over the noise"])
check("  SongBird is asked for none, auto, or its S/N squelch",
      [listen.audio_url("http://r", 121.5, "am", 0.5, v).split("volume=0.5")[1] for v in ("off", "auto", 6, 7.5)],
      ["", "&squelch=auto", "&squelch=snr:6", "&squelch=snr:7.5"])

# -- tuning while it plays --
songbird = SongBird()
st = listen.Station("http://songbird.test", 102.7, "wfm", volume=0.5, buffer_s=30, folder=TMP / "a",
                    opener=songbird, asker=lambda url: {})
st.start()
check("playing 102.7", wait_for(lambda: st.status()["ok"]), True)
lines.lines.clear()
songbird.busy = 2          # SongBird has not yet noticed the old connection go
st.tune(162.55, "nfm")
check("  tuned: the status says so until SongBird plays it",
      (st.status()["ok"], st.status()["reason"], st.status()["freq_mhz"], st.status()["mode"]),
      (False, "tuning to 162.55 MHz NFM", 162.55, "nfm"))
check("  the connection open ends and the next asks for the new frequency and mode",
      (wait_for(lambda: st.status()["ok"]), songbird.asked[-1]),
      (True, "http://songbird.test/api/audio?freq=162.55&mode=nfm&agc=1&volume=0.5"))
check("  SongBird still busy for a moment was asked again soon, three asks in all",
      songbird.asked[-3:], ["http://songbird.test/api/audio?freq=162.55&mode=nfm&agc=1&volume=0.5"] * 3)
check("  the log: the tune and the station playing again, no warning",
      [x for x in lines.lines if x[0] == "WARNING"], [])
check("  the tune is logged", ("INFO", "listen: tuned to 162.55 MHz NFM, squelch off") in lines.lines, True)
st.tune(121.5, "am", 6)
check("  tuned with a squelch: SongBird is asked for it, and the status says it",
      (wait_for(lambda: songbird.asked[-1].endswith("&squelch=snr:6") and st.status()["ok"]), st.status()["squelch"]),
      (True, 6.0))
st.tune(121.5, "am")
check("  a tune that does not say keeps the squelch",
      (wait_for(lambda: st.status()["ok"]), songbird.asked[-1].endswith("&squelch=snr:6")), (True, True))
st.stop()

# -- what SongBird says about it --
now = [1000.0]
heard = {"listening": True, "freq_mhz": 102.7, "mode": "wfm",
         "rds": {"ps": "The Word", "rt": "O Holy Night", "call": "KTIG", "pty_name": "Religious Talk", "pi": "4302"}}
mem = {"memories": [{"name": "NOAA WX1", "mhz": 162.55, "mode": "nfm"}, {"name": "Odd", "mhz": 99.0, "mode": "fm"},
                    {"name": "No number", "mhz": None, "mode": "nfm"}, {"name": "Air guard", "mhz": 121.5, "mode": "am"},
                    {"name": "The Word", "mhz": 102.7, "mode": "wfm", "added": 1765650000.0}]}
asks = []


def asker(url):
    asks.append(url)
    if "down" in url:
        raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
    return heard if url.endswith("/api/listen") else mem


st = listen.Station("http://songbird.test", 102.7, "wfm", folder=TMP / "b", asker=asker, clock=lambda: now[0])
got = st.about()
check("the RDS name and RadioText of the station SongBird is playing",
      got["rds"], {"ps": "The Word", "rt": "O Holy Night", "call": "KTIG", "pty_name": "Religious Talk"})
check("  SongBird's memory channels in the modes SITREP knows, the operator's saved one first", got["presets"],
      [{"name": "The Word", "mhz": 102.7, "mode": "wfm", "saved": True},
       {"name": "NOAA WX1", "mhz": 162.55, "mode": "nfm", "saved": False},
       {"name": "Air guard", "mhz": 121.5, "mode": "am", "saved": False}])
check("  and the modes to choose from", got["modes"], ["am", "disc", "lsb", "nfm", "usb", "wfm"])
st.about()
now[0] += listen.RDS_FRESH_S + 0.1
st.about()
check("  SongBird asked no more than its freshness allows: the RDS again after 5 s, the memories not",
      asks, ["http://songbird.test/api/listen", "http://songbird.test/api/memories", "http://songbird.test/api/listen"])
heard = dict(heard, freq_mhz=99.5)
now[0] += listen.RDS_FRESH_S + 0.1
check("  SongBird playing another frequency: no RDS name", st.about()["rds"], None)
heard = dict(heard, freq_mhz=102.7, listening=False)
now[0] += listen.RDS_FRESH_S + 0.1
check("  SongBird not playing: no RDS name", st.about()["rds"], None)

lines.lines.clear()
down = listen.Station("http://down.test", 102.7, "wfm", folder=TMP / "c", asker=asker, clock=lambda: now[0])
for _ in range(3):
    got = down.about()
    now[0] += listen.PRESETS_FRESH_S + 1
check("SongBird not answering: no name, no memories", (got["rds"], got["presets"]), (None, []))
check("  one log line for each thing asked, not one per ask",
      [m for lv, m in lines.lines if lv == "WARNING"],
      ["listen: SongBird's /api/listen did not answer: [Errno 111] Connection refused",
       "listen: SongBird's /api/memories did not answer: [Errno 111] Connection refused"])


# -- the server --
class Meter:
    """The station's SongBird meter (receiver.Receiver), its reading made up."""
    def reading(self):
        return {"ok": True, "freq_mhz": 102.7, "mode": "wfm", "snr_db": 31.5, "width_hz": 200000,
                "floor_db": -98.0, "signal_db": -66.5, "lna_db": None, "vga_db": None, "peak": 0.2,
                "watch": False}


def serve(station, editor=None, receiver=None):
    port = _browser._free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [], config.load(None),
                                station=station, editor=editor, receiver=receiver)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % port


def post(base, path, body, origin=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    if origin:
        req.add_header("Origin", origin)
    try:
        r = urllib.request.urlopen(req, timeout=5)
        return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def get(base, path):
    return json.loads(urllib.request.urlopen(base + path, timeout=5).read())


toml = TMP / "sitrep.toml"
shutil.copy(ROOT / "sitrep.example.toml", toml)
st = listen.Station("http://songbird.test", 102.7, "wfm", folder=TMP / "d", buffer_s=30, opener=SongBird(),
                    asker=lambda url: heard if url.endswith("/api/listen") else mem)
st.start()
httpd, base = serve(st)
check("no Settings editor: this display may not tune", get(base, "api/listen")["can_tune"], False)
check("  and a tune is refused", post(base, "api/listen", {"freq_mhz": 99.5, "mode": "wfm"})[0], 403)
httpd.shutdown()
httpd.server_close()

httpd, base = serve(st, editor=settings.Editor(toml, ROOT / "sitrep.example.toml"))
check("a display settings.allow_from names may tune", get(base, "api/listen")["can_tune"], True)
before = toml.read_text()
code, ans = post(base, "api/listen", {"freq_mhz": 162.55, "mode": "fm"})
check("  a mode SongBird does not have: 400, and nothing written",
      (code, ans.get("error"), toml.read_text() == before),
      (400, "the mode must be one of am, disc, lsb, nfm, usb, wfm", True))
check("  from another site: refused",
      post(base, "api/listen", {"freq_mhz": 162.55, "mode": "nfm"}, origin="http://evil.test")[0], 403)
code, ans = post(base, "api/listen", {"freq_mhz": 162.55, "mode": "nfm"})
check("  a tune: the station plays it at once, and it is kept",
      (code, ans["freq_mhz"], ans["mode"], ans["saved"], st.freq_mhz),
      (200, 162.55, "nfm", True, 162.55))
check("  written to [listen] in sitrep.toml", (config.load(toml)["listen"]["freq_mhz"],
                                               config.load(toml)["listen"]["mode"]), (162.55, "nfm"))
code, ans = post(base, "api/listen", {"freq_mhz": 121.5, "mode": "am", "squelch": "loud"})
check("  a squelch that is neither off, auto nor dB: 400", (code, st.freq_mhz), (400, 162.55))
code, ans = post(base, "api/listen", {"freq_mhz": 121.5, "mode": "am", "squelch": 6})
check("  a tune with a squelch: played, and written to [listen]",
      (code, ans["squelch"], st.squelch, config.load(toml)["listen"]["squelch"]), (200, 6.0, 6.0, 6.0))
code, ans = post(base, "api/listen", {"freq_mhz": 121.6, "mode": "am"})
check("  a tune that does not say keeps it", (ans["squelch"], config.load(toml)["listen"]["squelch"]), (6.0, 6.0))
check("/api/listen/about passes on SongBird's memory channels", len(get(base, "api/listen/about")["presets"]), 3)
httpd.shutdown()
httpd.server_close()
st.stop()

# -- in a real browser --
PAGE = """
new Promise(async resolve => {
  const nap = (ms = 100) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 60 && !(settings && document.getElementById("songbirdwin") && station.about); i++) await nap();
  const out = {};
  const panel = [...document.getElementById("panel").children].map(e => e.id).filter(Boolean);
  out.order = ["songbirdwin", "rxmeter", "nowplaying", "list"].map(id => panel.indexOf(id));
  const w = document.getElementById("songbirdwin");
  const q = (c) => w.querySelector("." + c);
  for (let i = 0; i < 30 && !station.status; i++) await nap();
  songbirdDraw();
  out.off = [w.hidden, q("rw-state").textContent, q("rw-name").textContent, q("rw-rt").textContent,
             q("rw-freq").textContent, q("rw-power").textContent, q("rw-tune").hidden];
  // A station with no RDS name is headed "Receiver" (Scott, 2026-12-21).
  { const rds = station.about.rds; station.about.rds = null; songbirdDraw();
    out.plain = q("rw-name").textContent; station.about.rds = rds; songbirdDraw(); }
  // Each needle's state and brightness (its --lvl; the opacity fades to it).
  const lv = () => [...q("rw-meters").querySelectorAll(".meter")].map(m =>
    [m.dataset.state, Number(getComputedStyle(m).getPropertyValue("--lvl"))]);
  await nap(300);
  out.lv_off = lv();
  q("rw-power").click();
  for (let i = 0; i < 40 && !(station.el.currentTime > 0.5); i++) await nap();
  out.on = [station.on, q("rw-state").textContent, q("rw-power").textContent,
            document.querySelector('input[name="mapctl-station"][value="on"]').checked];
  const vu = () => { const m = q("rw-meters").querySelector(".meter.vu"); return m ? m.querySelector(".m-value").textContent : null; };
  for (let i = 0; i < 30 && !(vu() || "").endsWith(" VU"); i++) await nap();
  await nap(1200);
  out.vu_on = vu();
  // What a Pi pays for (2026-12-12): the VU needle steps, with no glide;
  // a meter shown again as it was writes nothing; the window is drawn
  // every other tick, five times a second.
  const vuNeedle = document.querySelector("#songbirdwin .meter.vu .rx-needle");
  out.vu_glide = getComputedStyle(vuNeedle).transitionDuration;
  const card = rxShow("t-steady", SPEC_VU, -6, "Steady", "-6 VU");
  const text = card.querySelector(".m-value").firstChild, look = card.querySelector(".rx-needle").style.transform;
  rxShow("t-steady", SPEC_VU, -6, "Steady", "-6 VU");
  out.steady = [card.querySelector(".m-value").firstChild === text, card.querySelector(".rx-needle").style.transform === look];
  card.remove();
  let draws = 0;
  const was = stationDraw;
  stationDraw = () => { draws++; was(); };
  await new Promise((r) => setTimeout(r, 2000));
  stationDraw = was;
  out.draws = draws;
  out.meters = [q("rw-meters").hidden, [...q("rw-meters").children].map(m => m.querySelector(".m-name").textContent),
                [...q("rw-meters").children].map(m => m.querySelector(".m-value").textContent.split(" ")[0])];
  out.lv_on = lv();
  const real = station.status;
  station.status = Object.assign({}, real, { ok: false, on_demand: true, reason: "starting SongBird" });
  songbirdDraw();
  out.lv_wake = lv();
  station.status = Object.assign({}, real, { ok: false, on_demand: false, reason: "cannot reach SongBird" });
  songbirdDraw();
  out.lv_bad = lv();
  station.status = real;
  songbirdDraw();
  out.rail = [document.getElementById("rxmeter").classList.contains("empty"),
              document.querySelectorAll("#rxmeter .meter").length];
  const vol = q("rw-vol").querySelector("input");
  vol.value = 40; vol.dispatchEvent(new Event("input"));
  await nap(1200);
  out.vol = [Math.round(station.el.volume * 100) / 100, q("rw-pct").textContent,
             localStorage.getItem("sitrep-station-volume")];
  out.vu_vol = vu();
  audio.on = true;
  np.shown = { tag: "Law Main 1" };
  await nap(1500);
  out.ducked = [Math.round(station.el.volume * 1000) / 1000, q("rw-state").textContent];
  out.vu_duck = vu();
  out.lv_duck = lv();
  np.shown = null; audio.on = false;
  q("rw-up").click(); q("rw-up").click();
  out.stepped = q("rw-mhz").value;
  for (let i = 0; i < 40 && !(station.status && station.status.freq_mhz === 103.1); i++) await nap();
  out.tuned = [station.status.freq_mhz, q("rw-freq").textContent, document.getElementById("station-freq").textContent];
  const quick = q("rw-quick");
  out.quick = [quick.hidden, [...quick.children].map(b => [b.textContent, b.classList.contains("on")])];
  quick.children[0].click();
  for (let i = 0; i < 40 && !(station.status && station.status.freq_mhz === 102.7); i++) await nap();
  await nap(300);
  out.quick_tuned = [station.status.freq_mhz, station.status.mode, quick.children[0].classList.contains("on")];
  const tunable = station.status;
  station.status = Object.assign({}, tunable, { can_tune: false });
  songbirdDraw();
  out.quick_other = quick.hidden;
  station.status = tunable;
  songbirdDraw();
  const sel = q("rw-preset");
  out.presets = [...sel.options].map(o => o.textContent);
  sel.value = sel.options[2].value; sel.dispatchEvent(new Event("change"));
  for (let i = 0; i < 40 && !(station.status && station.status.mode === "nfm"); i++) await nap();
  out.preset = [station.status.freq_mhz, station.status.mode, q("rw-freq").textContent, q("rw-mode").value,
                q("rw-mhz").value];
  const sq = w.querySelector(".rw-sq select");
  out.sq_before = [sq.value, [...w.querySelectorAll(".rw-tune")].map(r => r.hidden)];
  sq.value = "6"; sq.dispatchEvent(new Event("change"));
  for (let i = 0; i < 40 && !(station.status && station.status.squelch === 6); i++) await nap();
  await nap(300);
  out.sq_after = [station.status.squelch, station.status.freq_mhz, sq.value];
  // A play that fails for want of SongBird is not the browser asking for a press.
  const realPlay = station.el.play.bind(station.el);
  station.el.play = () => Promise.reject(Object.assign(new Error("no source"), { name: "NotSupportedError" }));
  songbirdSay("");
  stationStart(); await nap(300);
  out.failed = [station.on, q("rw-say").textContent.includes("press")];
  station.el.play = () => Promise.reject(Object.assign(new Error("blocked"), { name: "NotAllowedError" }));
  stationStart(); await nap(300);
  out.blocked = [station.on, q("rw-say").textContent];
  station.el.play = realPlay;
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    toml = TMP / "page.toml"
    shutil.copy(ROOT / "sitrep.example.toml", toml)
    heard = dict(heard, freq_mhz=102.7, listening=True)
    songbird = SongBird(stream=Tone)
    st = listen.Station("http://songbird.test", 102.7, "wfm", folder=TMP / "e", buffer_s=30, opener=songbird,
                        asker=lambda url: heard if url.endswith("/api/listen") else mem)
    st.start()
    httpd, base = serve(st, editor=settings.Editor(toml, ROOT / "sitrep.example.toml"), receiver=Meter())
    try:
        got = json.loads(_browser.evaluate(base, PAGE, settle=1.0, gesture=True) or "{}")
    finally:
        httpd.shutdown()
        httpd.server_close()
        st.stop()
    order = got.get("order") or []
    check("the window above the meters, the P25 now-playing line below them, above the list",
          (len(order) == 4 and all(i >= 0 for i in order) and order == sorted(order)), True)
    check("  named by its RDS name, with the RadioText and the frequency; off; tunable here",
          got.get("off"), [False, "Off", "The Word", "O Holy Night", "102.7 MHz WFM", "On", False])
    check("  with no RDS name, the heading is Receiver", got.get("plain"), "Receiver")
    check("On plays it, and the map panel's switch follows", got.get("on"), [True, "Playing", "Off", True])
    # The VU's value is read again here, 2 s after vu_on, from a live level:
    # it is checked for being a reading, not for matching the first to the dB.
    meters = got.get("meters") or [None, None, [None, ""]]
    check("under the controls: the station's S/N needle, moved from the meters, beside its VU needle",
          [meters[0], meters[1], meters[2][0], bool(re.fullmatch(r"[+\u2212]?\d+", meters[2][1] or ""))],
          [False, ["102.700 MHz WFM", "Receiver audio"], "S/N", True])
    check("  with the station's needle gone, no empty meter box is left beside the map", got.get("rail"), [True, 0])
    check("its needles at the bar's brightnesses (Scott, 2026-12-12): off, standby",
          got.get("lv_off"), [["standby", 0.58], ["standby", 0.58]])
    check("  starting, monitoring", got.get("lv_wake"), [["monitoring", 0.8], ["monitoring", 0.8]])
    check("  playing, each needle with a reading active", got.get("lv_on"), [["active", 1], ["active", 1]])
    check("  not playing, off", got.get("lv_bad"), [["off", 0.36], ["off", 0.36]])
    check("  a tone at -18 dBFS reads 0 VU, with no sign on the zero", got.get("vu_on"), "0 VU")
    check("  the VU needle steps, with no glide between readings", got.get("vu_glide"), "0s")
    check("  a meter shown again as it was writes nothing", got.get("steady"), [True, True])
    check("  the window drawn about five times a second, not ten", 7 <= (got.get("draws") or 0) <= 12, True)
    check("  the volume slider sets this display's level, and it is remembered",
          got.get("vol"), [0.4, "40%", "0.4"])
    check("    and the VU needle still reads the station, not the slider", got.get("vu_vol") == "0 VU", True)
    check("  the ducking works on top of it", got.get("ducked"), [0.048, "Down for P25"])
    check("    the needles back to monitoring while it is turned down", got.get("lv_duck"),
          [["monitoring", 0.8], ["monitoring", 0.8]])
    check("    and the VU needle still reads the station, not the turn-down",
          got.get("vu_duck") in ("0 VU", "\u22121 VU", "+1 VU"), True)
    check("two steps up show at once, and tune once", got.get("stepped"), "103.1")
    check("  the unit tunes, and the window and the map panel's row follow",
          got.get("tuned"), [103.1, "103.1 MHz WFM", "103.1"])
    check("  SongBird was asked for 102.7, 103.1 and 162.55: never 102.9, the step between",
          sorted(set(u.split("freq=")[1].split("&")[0] for u in songbird.asked)), ["102.7", "103.1", "162.55"])
    check("the stations saved in SongBird, a button each, on a display that may tune; not the one tuned",
          got.get("quick"), [False, [["The Word", False]]])
    check("  a tap tunes to it, and its button says so", got.get("quick_tuned"), [102.7, "wfm", True])
    check("  a display that may not tune has no buttons", got.get("quick_other"), True)
    check("SongBird's memory channels to choose from, the saved one first", got.get("presets"),
          ["Memories", "The Word: 102.7 WFM", "NOAA WX1: 162.550 NFM", "Air guard: 121.500 AM"])
    check("  choosing one tunes to it", got.get("preset"), [162.55, "nfm", "162.550 MHz NFM", "nfm", "162.550"])
    check("the squelch, off, beside the memories, on a display that may tune",
          got.get("sq_before"), ["off", [False, False]])
    check("  set to 6 dB S/N: on what is tuned, at once", got.get("sq_after"), [6, 162.55, "6"])
    check("  SongBird asked for its S/N squelch",
          songbird.asked[-1].endswith("freq=162.55&mode=nfm&agc=1&volume=0.5&squelch=snr:6"), True)
    check("a play that fails for want of SongBird keeps the station on, and asks for no press",
          got.get("failed"), [True, False])
    check("  only a browser that blocks sound asks for a press",
          got.get("blocked"), [False, "This browser plays only after a press; press On"])
    check("  and the last tune is the one kept", (config.load(toml)["listen"]["freq_mhz"],
                                                   config.load(toml)["listen"]["mode"],
                                                   config.load(toml)["listen"]["squelch"]), (162.55, "nfm", 6.0))

shutil.rmtree(TMP, ignore_errors=True)
finish()
