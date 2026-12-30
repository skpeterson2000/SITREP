"""The receiver meters: each SongBird's channel above the noise, and OP25's channels.

Scott, 2026-12-09, setting the HackRF to hear GhostNet on 14.107 MHz:
"Let's include a pseudo-analog SNR meter with it - I am nearly positive
this will have terrible reception with the present antenna in the present
location." And then: "I think we should meter the OP25 dongles, as well.
The meter could possibly be a reduced size to accommodate the additional
need." And then, with the virtual channels and the fourth dongle on the
NOAA watch: "we would have 2 rows of the gauges"; "Build the two rows of
meters with NOAA."

Proves:

- The SNR is SongBird's channel power less its noise floor raised to the
  channel's width: the numbers read off the OP25 Pi's HackRF on an empty
  14.107 MHz come to about 0 dB, and a channel's width follows its mode.
- SongBird is asked at most once in SONGBIRD_FRESH_S however many displays ask,
  and GHOST once a JS8 cycle; a neighbor's requests offer no gzip.
- SongBird up but listening to nothing (its 404), SongBird unreachable, and
  GHOST with JS8Call down each give the reason, never a raise; the log
  gets one line when a neighbor stops answering, not one a poll, and one
  when it answers again.
- What JS8Call has decoded lately: the signals from the last hour, the
  latest with its age and SNR, and the best; nothing decoded says so; and
  without GHOST there is no JS8Call line.
- SongBird on its NOAA watch: the reading says so, and the 404 while the
  watch's reading starts says that, not "listening to nothing", and puts
  no line in the log.
- OP25: KC9SP's multi_rx.py reports each channel's MER and its dongle;
  boatbod's reports neither, and then neither is read. A needle for each
  channel, a dongle's side by side with its control channel first; one
  with no call is idle. An OP25 without MER, or not answering, gives its
  reason.
- /api/receiver answers with each SongBird's reading, in order, and OP25's
  channels when each meter is on, and {"on": false} when neither is;
  /api/settings says which; both are off by default and the Settings
  dialog can switch them.
- In a real browser on the radio demo: two rows of three small meters,
  the HF SongBird, the NOAA watch and sdr0's channel, then sdr1's control
  channel and two voice channels, each card at most 170 px wide; each
  needle stands at the angle for its reading on its own scale (S/N
  upright at 20 dB, MER upright at 22.5) and on its peg below the scale;
  an idle channel says so; a reason replaces a reading; a channel no
  longer reported loses its meter; and the demo without its radio
  (--demo=web), the meters off, shows none.
- On a screen 1400 px wide or more (the kiosk's is 1920), Scott,
  2026-12-10: "maybe we need to put the sensor panel on the opposing side
  of the screen, as a frame for the map view"; and 2026-12-11, the news
  to that side instead: "On the bottom, place the CC meter in the center
  of the cluster of meters, and have a balanced set on either side of the
  CC meter that 'come alive' when in use." The meters stand in a bar
  under the map, the whole width, one row: the site's control channel in
  the middle of the bar, its other frequencies low on the left and high
  on the right, an empty slot keeping it centered when they do not split
  evenly; the site not at the bar's left (the now-playing line names
  it); the SongBird and NOAA needles at its right. Five states, five
  brightnesses, brightest first (Scott, 2026-12-12): active, a call on
  it, glowing; monitoring, a running dongle's window reaches it;
  standby, an alternate control channel a dongle reaches, the same face
  as monitoring, no wear; off, no dongle reaches it; INOP, the dongle
  that should reach it is not running, flagged INOP at full strength.
  An OP25 that has stopped answering, on a site the export names, shows
  every frequency INOP rather than one card. The windows come from
  OP25's config: the one in its apps folder whose channels are OP25's
  receivers on their dongles, though another changed later; a dongle
  with no receiver hears nothing, and its frequencies are INOP; with no
  windows known, ready is None. A dongle switched off (Scott,
  2026-12-12) is INOP at the next poll, named with its serial, found
  missing from a stand-in USB bus: while OP25 answers, its receivers'
  last MER not read; when OP25 cannot start, the reason naming it
  first, its frequencies INOP for it and the rest for OP25; after a
  restart, the site kept and the config read from OP25's folder. The
  log says once when it leaves and once when it is back. A control
  channel silent 20 s while OP25 answers puts its dongle's frequencies
  INOP, and messages again clear it. The news has a column
  at the map's left, the panel's width, each station's name hanging out
  beside its headline, and no news line. Narrower, the meters stay in the
  panel; with the meters off there is no bar.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import json
import logging
import subprocess
import sys
import os
import tempfile
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import config, demo, op25, receiver, server, settings, sites
from sitrep.events import Store
from sitrep.fetch import FetchError

ROOT = Path(__file__).resolve().parent.parent
NOW = 1796872650.0

# SongBird's scope on the OP25 Pi, 2026-12-09, 14.107 MHz USB with nothing on it.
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
    """SongBird and GHOST as a getter: what each answers, and what was asked."""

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

# -- asking SongBird --
net = Net()
rx = receiver.Receiver("http://songbird.test:7283/", getter=net, clock=lambda: NOW)
first = rx.reading()
check("the reading: the SNR, the frequency, the mode and its width",
      [first.get(k) for k in ("ok", "snr_db", "freq_mhz", "mode", "width_hz")],
      [True, -0.5, 14.107, "usb", 2400])
check("  with the floor, the channel, the gains and the converter's peak, for the tooltip",
      [first.get(k) for k in ("floor_db", "signal_db", "lna_db", "vga_db", "peak")], [-57.4, -51.8, 24, 0, 0.492])
check("  asked of SongBird's /api/scope, with no gzip offered",
      (net.asked, net.headers[0].get("Accept-Encoding")), (["http://songbird.test:7283/api/scope"], "identity"))
check("  without GHOST there is no JS8Call line", "js8" in first, False)
for _ in range(5):
    rx.reading()
check("six displays asking at once are one question to SongBird", len(net.asked), 1)
saved = receiver.SONGBIRD_FRESH_S
receiver.SONGBIRD_FRESH_S = 0
net.scope = dict(EMPTY, signal_db=-39.8)
check("  and once it is stale, SongBird is asked again", (rx.reading()["snr_db"], len(net.asked)), (11.5, 2))

net.scope = FetchError("HTTP 404 from http://songbird.test:7283/api/scope")
lines.lines.clear()
got = [rx.reading() for _ in range(3)][-1]
check("SongBird up and listening to nothing: its reason, not a raise",
      (got["ok"], got["reason"]), (False, "SongBird is not listening to anything"))
net.scope = FetchError("cannot reach http://songbird.test:7283/api/scope: [Errno 111] Connection refused")
got = rx.reading()
check("SongBird unreachable: the fetch's own reason", got["reason"].endswith("Connection refused"), True)
net.scope = dict(EMPTY, ok=False, reason="nothing is being listened to")
check("a scope that says it has no reading gives SongBird's reason", rx.reading()["reason"], "nothing is being listened to")
net.scope = EMPTY
rx.reading()
rx.reading()
check("the log: one line each time the reason changes, not one a poll, and one when SongBird answers again",
      [lvl for lvl, _ in lines.lines], ["WARNING", "WARNING", "WARNING", "INFO"])
check("  the last says SongBird answers again", lines.lines[-1][1], "receiver meter: SongBird answers again")

net = Net()
net.scope = dict(EMPTY, watch=True, mode="nfm", tuned_hz=162550000)
rx = receiver.Receiver("http://songbird.test:7284", getter=net, clock=lambda: NOW)
got = rx.reading()
check("SongBird on its NOAA watch: the reading says so", (got["ok"], got["watch"], got["mode"], got["freq_mhz"]),
      (True, True, "nfm", 162.55))
net.scope = FetchError("HTTP 404 from http://songbird.test:7284/api/scope")
lines.lines.clear()
check("  its 404 while the watch's reading starts says that, and logs nothing",
      (rx.reading()["reason"], lines.lines), ("the NOAA watch's reading is starting", []))
receiver.SONGBIRD_FRESH_S = saved


# -- what JS8Call has decoded, through GHOST --
def row(ago_s, snr, offset):
    return {"FREQ": 14107000 + offset, "OFFSET": offset, "SNR": snr, "UTC": int((NOW - ago_s) * 1000),
            "TEXT": "N0CALL: @GHOSTNET HB EN35 ♢"}


net = Net()
net.heard = {"band": {"1200": row(120, -12, 1200), "1650": row(600, -5, 1650), "800": row(7200, 3, 800),
                      "900": {"SNR": "?", "UTC": 0}}, "calls": {}, "ghostnet": []}
rx = receiver.Receiver("http://songbird.test:7283", "http://ghost.test:5200", getter=net, clock=lambda: NOW)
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
check("GHOST unreachable: the reason, and SongBird's reading still there",
      (got["js8"]["ok"], got["js8"]["reason"].endswith("refused"), got["ok"], got["snr_db"]), (False, True, True, -0.5))
receiver.GHOST_FRESH_S = saved

# -- the demo's made-up receiver --
scope = json.loads(demo.songbird_scope(NOW))
snrs = [receiver.snr_db(json.loads(demo.songbird_scope(NOW + s))) for s in range(0, 600, 7)]
check("the radio demo's SongBird: 7.107 MHz USB, fading between about 0 and 16 dB",
      (scope["tuned_hz"], scope["mode"], min(snrs) >= -0.5, max(snrs) <= 16.5, max(snrs) - min(snrs) > 8),
      (7107000, "usb", True, True, True))

# -- OP25's dongles --
def chan(name, mhz, device=None, mer="absent", tag=""):
    c = {"name": name, "freq": int(mhz * 1e6), "tag": tag, "tgid": None, "error": None}
    if device:
        c["device"] = device
    if mer != "absent":
        c["mer"] = mer
    return c


# The OP25 Pi's own channels, 2026-12-09: sdr1 has the control channel and two
# voice channels, sdr0 one voice channel.
PI = [{"json_type": "trunk_update", "0": {"top_line": "P25 ... CC 858.262500  tsbks 238652", "rxchan": 858262500}},
      {"json_type": "channel_update", "channels": ["0", "1", "2", "3"],
       "0": chan("A1", 858.2625, "sdr1", 27.4), "1": chan("A2", 856.2625, "sdr1", None),
       "2": chan("A3", 857.2625, "sdr1", 19.0, tag="LAW MAIN 1"), "3": chan("B1", 853.6875, "sdr0", None)}]
rx = op25.receiver(PI)
check("KC9SP's OP25: each channel's MER, None while idle, and its dongle",
      [(r["name"], r.get("mer_db"), r.get("device")) for r in rx["receivers"]],
      [("A1", 27.4, "sdr1"), ("A2", None, "sdr1"), ("A3", 19.0, "sdr1"), ("B1", None, "sdr0")])
plain = op25.receiver([{"json_type": "channel_update", "channels": ["0"], "0": chan("A1", 858.2625)}])
check("  boatbod's, with neither: neither is read", sorted(plain["receivers"][0]), ["error_hz", "mhz", "name", "on"])


class Clock:
    def __init__(self):
        self.t = NOW

    def __call__(self):
        return self.t


clock = Clock()
answer = {"now": PI}
mon = op25.Monitor("http://op25.test:8080", Store(station=(46.6, -94.3)), interval=3, clock=clock,
                   getter=lambda url: answer["now"])
check("an OP25 not yet heard from says so", mon.meter(), {"ok": False, "reason": "OP25 has not answered yet"})

# -- the sites by name, from TowerWitch's RadioReference site export --
EXPORT = (
    "RFSS,Site Dec,Site Hex,Site NAC,Description,County Name,Lat,Lon,Range,Frequencies,,,,,,,,\n"
    "1,1,1,400,Minneapolis City Center Simulcast,Hennepin,44.97,-93.26,40,856.2375,858.237500c,,,,,,,\n"
    "5,18,12,406,Jenkins,Crow Wing,46.614964,-94.305376,20,851.375,852.975000c,856.2625,857.2625,"
    "858.262500c,851.7,853.6875,,\n"
    "x,y,,,a row that is not a site,,,,,,,,,,,,,\n")
table = sites.parse(EXPORT)
check("the export: each site by its RFSS and site numbers, a row that is not one passed over",
      sorted(table), [(1, 1), (5, 18)])
j = table[(5, 18)]
check("  its name, county, place and range", (j["name"], j["county"], j["lat"], j["range_mi"]),
      ("Jenkins", "Crow Wing", 46.614964, 20.0))
check("  and every frequency, the control channels marked", j["freqs"],
      [(851.375, False), (852.975, True), (856.2625, False), (857.2625, False), (858.2625, True),
       (851.7, False), (853.6875, False)])
with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "trs_sites_3508.csv"
    f.write_text(EXPORT)
    named = sites.Sites(str(Path(d) / "trs_sites_*.csv"))
    check("  found by its pattern, as TowerWitch names it", (named.get(5, 18) or {}).get("name"), "Jenkins")
    check("  a site not in it: None", named.get(5, 99), None)
    f.write_text(EXPORT.replace("Jenkins", "Jenkins Tower"))
    os.utime(f, (NOW + 5, NOW + 5))
    check("  read again when it changes", (named.get(5, 18) or {}).get("name"), "Jenkins Tower")
    check("  no file there: None, never a raise", sites.Sites(str(Path(d) / "none.csv")).get(5, 18), None)
    check("  none named: None", sites.Sites("").get(5, 18), None)

WIDE_PI = [{"name": "A1", "mhz": 858.2625, "on": "control channel", "mer_db": 27.0, "device": "sdr1"},
           {"name": "A2", "mhz": 856.2625, "on": "LAW MAIN 1", "mer_db": 24.0, "device": "sdr1"},
           {"name": "A3", "mhz": 857.2625, "on": "", "mer_db": None, "device": "sdr1"},
           {"name": "B1", "mhz": 853.6875, "on": "", "mer_db": None, "device": "sdr0"},
           {"name": "C1", "mhz": 851.7, "on": "CW HWY", "mer_db": 19.5, "device": "sdr0"}]
fq = op25.meter_frequencies(WIDE_PI, 858.2625, j)
check("a needle for each of the site's frequencies: control first, voice up the band, the alternate last",
      [(c["mhz"], c["role"]) for c in fq],
      [(858.2625, "control"), (851.375, "voice"), (851.7, "voice"), (853.6875, "voice"), (856.2625, "voice"),
       (857.2625, "voice"), (852.975, "alternate")])
check("  each reads the channel decoding it, and a frequency nobody is on is idle",
      [(c["mhz"], c["mer_db"], c["channel"]) for c in fq],
      [(858.2625, 27.0, "A1"), (851.375, None, None), (851.7, 19.5, "C1"), (853.6875, None, None),
       (856.2625, 24.0, "A2"), (857.2625, None, None), (852.975, None, None)])
moved = op25.meter_frequencies(WIDE_PI[1:] + [dict(WIDE_PI[0], mhz=852.975)], 852.975, j)
check("  the control channel moved to its alternate: that one is the control channel now",
      [(c["mhz"], c["role"], c["mer_db"]) for c in moved if c["role"] != "voice"],
      [(852.975, "control", 27.0), (858.2625, "alternate", None)])
seen = {853.6875: "voice", 856.2625: "voice", 857.2625: "voice", 858.2625: "control", 852.975: "alternate"}
check("  no export: the frequencies OP25 has seen the site use, and any a receiver is on",
      [(c["mhz"], c["role"]) for c in op25.meter_frequencies(WIDE_PI, 858.2625, None, seen)],
      [(858.2625, "control"), (851.7, "voice"), (853.6875, "voice"), (856.2625, "voice"), (857.2625, "voice"),
       (852.975, "alternate")])
# Which frequencies a running dongle reaches: the Pi's armer.json, sdr0 at
# 852.69375 MHz and sdr1 at 857.2125, each 2.4 Msps, 95% of it usable.
PI_DEVICES = [{"name": "sdr0", "args": "rtl=00000120", "frequency": 852693750, "rate": 2400000,
               "usable_bw_pct": 0.95},
              {"name": "sdr1", "args": "rtl=00000200", "frequency": 857212500, "rate": 2400000,
               "usable_bw_pct": 0.95}]
check("how far OP25 tunes from a dongle's center: 2.4 Msps at 95%, 1.14 MHz less half of 96 kHz",
      round(op25.reach_mhz(2400000, 0.95), 6), 1.092)
check("  2.56 Msps at 97%: 1.2416 MHz less half of 128 kHz", round(op25.reach_mhz(2560000, 0.97), 6), 1.1776)
check("  no usable part set: all of it, as OP25 takes it", round(op25.reach_mhz(2400000), 6), 1.152)
check("  a rate no two-stage decimator fits: the whole half", round(op25.reach_mhz(1234000), 6), 0.617)
win = op25.device_windows(PI_DEVICES, WIDE_PI)
check("each running dongle's window, as far as OP25 will tune",
      win, {"sdr0": (851.60175, 853.78575), "sdr1": (856.1205, 858.3045)})
check("  each frequency ready when one reaches it: all but 851.375, which neither does",
      [(c["mhz"], c["ready"]) for c in op25.meter_frequencies(WIDE_PI, 858.2625, j, None, win)],
      [(858.2625, True), (851.375, False), (851.7, True), (853.6875, True), (856.2625, True), (857.2625, True),
       (852.975, True)])
wide = [dict(PI_DEVICES[0], frequency=852531250, rate=2560000, usable_bw_pct=0.97), PI_DEVICES[1]]
check("  sdr0 at 852.53125 MHz, 2.56 Msps, 97%: 851.375 reached too, and still 853.6875",
      [(c["mhz"], c["ready"]) for c in op25.meter_frequencies(WIDE_PI, 858.2625, j, None,
                                                              op25.device_windows(wide, WIDE_PI)) if c["mhz"] < 856],
      [(851.375, True), (851.7, True), (853.6875, True), (852.975, True)])
only_sdr1 = [r for r in WIDE_PI if r["device"] == "sdr1"]
check("  a dongle OP25 reports no receiver on hears nothing: sdr0's frequencies not ready",
      [(c["mhz"], c["ready"]) for c in op25.meter_frequencies(only_sdr1, 858.2625, j, None,
                                                              op25.device_windows(PI_DEVICES, only_sdr1))
       if c["mhz"] < 856],
      [(851.375, False), (851.7, False), (853.6875, False), (852.975, False)])
down = op25.device_windows(PI_DEVICES, only_sdr1, down=True)
check("  the config's dongles OP25 reports nothing on: sdr0, expected and not running", down,
      {"sdr0": (851.60175, 853.78575)})
check("  its frequencies INOP, naming it; 851.375, which no dongle is meant to reach, only off",
      [(c["mhz"], c["ready"], c["inop"]) for c in op25.meter_frequencies(
          only_sdr1, 858.2625, j, None, op25.device_windows(PI_DEVICES, only_sdr1), down) if c["mhz"] < 856],
      [(851.375, False, None), (851.7, False, "dongle sdr0 is not running"),
       (853.6875, False, "dongle sdr0 is not running"), (852.975, False, "dongle sdr0 is not running")])
check("  every dongle running: none INOP",
      [c["inop"] for c in op25.meter_frequencies(WIDE_PI, 858.2625, j, None, win,
                                                  op25.device_windows(PI_DEVICES, WIDE_PI, down=True))],
      [None] * 7)
check("  windows not known: ready None, but a frequency on a call is ready",
      [c["ready"] for c in op25.meter_frequencies(WIDE_PI, 858.2625, j)][:3], [True, None, True])
with tempfile.TemporaryDirectory() as d:
    chans = [{"name": n, "device": dv} for n, dv in (("A1", "sdr1"), ("A2", "sdr1"), ("A3", "sdr1"),
                                                    ("B1", "sdr0"), ("C1", "sdr0"))]
    (Path(d) / "armer.json").write_text(json.dumps({"devices": PI_DEVICES, "channels": chans}))
    os.utime(Path(d) / "armer.json", (NOW - 100, NOW - 100))
    (Path(d) / "armer_single.json").write_text(json.dumps({"devices": PI_DEVICES[:1],
                                                           "channels": [{"name": "A1", "device": "sdr0"}]}))
    (Path(d) / "meta.json").write_text(json.dumps({"gap": 1.5}))
    (Path(d) / "broken.json").write_text("{")
    check("the running config: the one whose channels are OP25's receivers, each on its dongle, "
          "though another changed later", op25.running_devices(d, WIDE_PI), PI_DEVICES)
    check("  receivers no config there has: None", op25.running_devices(d, [dict(WIDE_PI[0], name="Z9")]), None)
    check("  an OP25 that names no dongles (boatbod's): None",
          op25.running_devices(d, [{k: v for k, v in r.items() if k != "device"} for r in WIDE_PI]), None)
    check("  no folder set: None", op25.running_devices("", WIDE_PI), None)

trunk = {"json_type": "trunk_update", "0": {
    "top_line": "P25 WQPR647  System BEE07.40F  Site 5.18  NAC 406  CC 858.262500  tsbks 231458",
    "system": "MN ARMER", "rfid": 5, "stid": 18, "rxchan": 858262500, "secondary": [852975000],
    "frequency_data": {"853687500": {"type": "voice"}, "858262500": {"type": "control"}}}}
got = op25.receiver([trunk])
check("OP25's answer: the site's numbers, and the frequencies it has seen, its alternate among them",
      (got.get("site_ids"), got.get("seen")),
      ((5, 18), {853.6875: "voice", 858.2625: "control", 852.975: "alternate"}))

mon.poll()
m = mon.meter()
check("the monitor's meter: each frequency, from the answer it already polls for, the site unnamed with no export",
      (m["ok"], [(c["mhz"], c["mer_db"]) for c in m["frequencies"]], m["site"]["name"], "channels" in m),
      (True, [(858.2625, 27.4), (853.6875, None), (856.2625, None), (857.2625, 19.0)], None, False))
answer["now"] = [dict(trunk), PI[1]]
named_mon = op25.Monitor("http://op25.test:8080", Store(station=(46.6, -94.3)), interval=3, clock=clock,
                         getter=lambda url: answer["now"], sites=sites.Sites(table=table))
named_mon.poll()
nm = named_mon.meter()
check("  with the export, named for the site OP25 is on, and every frequency there",
      (nm["site"], len(nm["frequencies"])),
      ({"id": "5.18", "system": "MN ARMER", "name": "Jenkins", "county": "Crow Wing"}, 7))
check("  the site on its own, for the now-playing line, the same; an OP25 that has named no site, None",
      (named_mon.site_now(), mon.site_now()),
      ({"id": "5.18", "system": "MN ARMER", "name": "Jenkins", "county": "Crow Wing"}, None))
answer["now"] = PI
answer["now"] = [PI[0], {"json_type": "channel_update", "channels": ["0"], "0": chan("A1", 858.2625)}]
mon.poll()
check("  boatbod's OP25 gives the reason: it does not report MER", mon.meter()["reason"],
      "this OP25 does not report MER (KC9SP's multi_rx.py does)")
clock.t += 60
check("  an OP25 that has stopped answering is not read from its last answer", mon.meter()["ok"], False)
check("  nor is its site", mon.site_now(), None)
gone = named_mon.meter()
check("  one on a site the export names: the site's frequencies, each INOP for the reason",
      (gone["ok"], gone["reason"], gone["site"]["name"], len(gone["frequencies"]),
       {(c["inop"], c["ready"], c["mer_db"]) for c in gone["frequencies"]},
       [c["role"] for c in gone["frequencies"]][:2]),
      (False, "OP25 has not answered for 60 s", "Jenkins", 7,
       {("OP25 has not answered for 60 s", False, None)}, ["control", "voice"]))

# -- a dongle switched off: missing from the USB bus, named by its serial --
# Scott, 2026-12-12, switched the Pi's dongles off at their hub to see what
# the program did: OP25 froze for three and a half minutes with every meter
# lit, then could not start, and the meters said only that OP25 refused the
# connection.
check("a config's dongle is chosen by its serial", op25.device_serial(PI_DEVICES[1]), "00000200")
check("  with more after it too", op25.device_serial({"args": "rtl=00000120,buflen=65536"}), "00000120")
check("  by its place in the USB list, or not at all: no serial to look for",
      (op25.device_serial({"args": "rtl=0"}), op25.device_serial({"name": "sdr0"})), (None, None))


def usb_bus(root, serials):
    """A stand-in for /sys/bus/usb/devices: a hub, a keyboard, and an
    RTL-SDR dongle for each serial, plus one whose serial cannot be read."""
    root = Path(root)
    for p in root.glob("*/*"):
        p.unlink()
    for p in root.glob("*"):
        p.rmdir()
    devs = [("usb1", "1d6b", None), ("1-1.2", "046d", "K120")] + [
        ("3-1.%d" % i, "0bda", s) for i, s in enumerate(serials, 1)] + [("3-1.9", "0bda", None)]
    for name, vendor, serial in devs:
        (root / name).mkdir(parents=True)
        (root / name / "idVendor").write_text(vendor + "\n")
        if serial:
            (root / name / "serial").write_text(serial + "\n")


with tempfile.TemporaryDirectory() as d:
    bus = Path(d) / "usb"
    usb_bus(bus, ["00000120", "73795933"])
    check("the RTL-SDR dongles on the USB bus, by serial: not the hub nor the keyboard",
          op25.usb_serials(bus), {"00000120", "73795933"})
    check("  a bus that cannot be read: None, never a raise", op25.usb_serials(Path(d) / "none"), None)
check("one missing dongle said", op25.gone({"sdr1": "00000200"}), "dongle sdr1 (00000200) is not connected")
check("  and two", op25.gone({"sdr1": "00000200", "sdr0": "00000120"}),
      "dongles sdr0 (00000120) and sdr1 (00000200) are not connected")
check("the bus is looked at when OP25 is on this machine, and not when it is on another",
      (op25.Monitor("http://127.0.0.1:8080", Store()).usb_root, op25.Monitor("http://op25.test:8080", Store()).usb_root),
      (op25.USB_ROOT, None))

op25_lines = Lines()
logging.getLogger("sitrep.op25").addHandler(op25_lines)
logging.getLogger("sitrep.op25").setLevel(logging.INFO)
with tempfile.TemporaryDirectory() as d:
    bus, kept = Path(d) / "usb", Path(d) / "state" / "p25-used.json"
    usb_bus(bus, ["00000120", "00000200"])
    hot_clock = Clock()
    said = {"now": [dict(trunk), PI[1]]}

    def hot_get(url):
        if said["now"] is None:
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        return said["now"]

    hot = op25.Monitor("http://op25.test:8080", Store(), interval=3, clock=hot_clock, getter=hot_get,
                       sites=sites.Sites(table=table), devices=PI_DEVICES, usb_root=bus, used_path=kept)
    hot.poll()
    check("every dongle on the bus: none missing, none INOP",
          (hot.missing, [c["inop"] for c in hot.meter()["frequencies"]]), ({}, [None] * 7))
    usb_bus(bus, ["00000120"])
    hot_clock.t += 3
    hot.poll()
    hm = hot.meter()
    check("sdr1 switched off: missing at the next poll, though OP25 still answers", hot.missing, {"sdr1": "00000200"})
    check("  its frequencies INOP, naming it and its serial, its receivers' last MER not read; sdr0's lit",
          [(c["mhz"], c["mer_db"], c["inop"]) for c in hm["frequencies"]],
          [(858.2625, None, "dongle sdr1 (00000200) is not connected"), (851.375, None, None),
           (851.7, None, None), (853.6875, None, None),
           (856.2625, None, "dongle sdr1 (00000200) is not connected"),
           (857.2625, None, "dongle sdr1 (00000200) is not connected"), (852.975, None, None)])
    check("  said once in the log", [m for _, m in op25_lines.lines if "USB" in m],
          ["dongle sdr1 (00000200) is not on the USB bus"])
    hot_clock.t += 3
    hot.poll()
    check("  not again at the next poll", len([m for _, m in op25_lines.lines if "USB" in m]), 1)

    said["now"] = None
    hot_clock.t += 60
    hot.poll()
    hm = hot.meter()
    check("OP25 cannot start without it: the reason names the dongle, then what OP25 did",
          hm["reason"], "dongle sdr1 (00000200) is not connected; "
          "cannot reach OP25 at http://op25.test:8080/: [Errno 111] Connection refused")
    check("  sdr1's frequencies INOP for the dongle, the rest for OP25",
          [(c["mhz"], c["inop"].split(":")[0]) for c in hm["frequencies"]],
          [(858.2625, "dongle sdr1 (00000200) is not connected"), (851.375, "cannot reach OP25 at http"),
           (851.7, "cannot reach OP25 at http"), (853.6875, "cannot reach OP25 at http"),
           (856.2625, "dongle sdr1 (00000200) is not connected"),
           (857.2625, "dongle sdr1 (00000200) is not connected"), (852.975, "cannot reach OP25 at http")])

    # This program started again with sdr1 still off: OP25 has never
    # answered it, and its config is found in OP25's apps folder.
    apps = Path(d) / "apps"
    apps.mkdir()
    (apps / "armer.json").write_text(json.dumps({"devices": PI_DEVICES, "channels": [{"name": "A1", "device": "sdr1"}]}))
    (apps / "meta.json").write_text(json.dumps({"gap": 1.5}))
    check("an OP25 not running: its dongles from the newest config in its folder with devices and channels",
          (op25.newest_devices(apps), op25.newest_devices("")), (PI_DEVICES, None))
    again = op25.Monitor("http://op25.test:8080", Store(), interval=3, clock=hot_clock, getter=hot_get,
                         sites=sites.Sites(table=table), apps=str(apps), usb_root=bus, used_path=kept)
    again.poll()
    am = again.meter()
    check("  after a restart, sdr1 still off: the site kept from before, sdr1's frequencies INOP for it",
          (am["site"]["name"], [(c["mhz"], c["inop"]) for c in am["frequencies"] if "sdr1" in c["inop"]]),
          ("Jenkins", [(858.2625, "dongle sdr1 (00000200) is not connected"),
                       (856.2625, "dongle sdr1 (00000200) is not connected"),
                       (857.2625, "dongle sdr1 (00000200) is not connected")]))
    usb_bus(bus, ["00000120", "00000200"])
    again.poll()
    check("  sdr1 back: said in the log, and OP25 not yet answering gives only its reason, no INOP yet",
          (("INFO", "dongle sdr1 (00000200) is back on the USB bus") in op25_lines.lines, again.meter()),
          (True,
           {"ok": False, "reason": "cannot reach OP25 at http://op25.test:8080/: [Errno 111] Connection refused"}))

    # OP25 answering and its control channel silent: deaf, as it was for
    # three and a half minutes after sdr1 came back in Scott's test. Started
    # again, it counts its messages from zero.
    def counted(n):
        return [{"json_type": "trunk_update", "0": dict(trunk["0"], top_line=trunk["0"]["top_line"].replace(
            "231458", str(n)))}, PI[1]]
    said["now"] = counted(40)
    hot_clock.t += 3
    hot.poll()
    hot_clock.t += 25
    hot.poll()
    hm = hot.meter()
    check("the control channel silent NO_CONTROL_S while OP25 answers: its dongle's frequencies INOP, saying so",
          [(c["mhz"], c["inop"]) for c in hm["frequencies"] if c["inop"]],
          [(858.2625, "no control channel message for 25 s on dongle sdr1"),
           (856.2625, "no control channel message for 25 s on dongle sdr1"),
           (857.2625, "no control channel message for 25 s on dongle sdr1")])
    said["now"] = counted(90)
    hot_clock.t += 3
    hot.poll()
    check("  messages again: none INOP", [c["inop"] for c in hot.meter()["frequencies"]], [None] * 7)

# -- the settings, and the server --
cfg = config.load(None)
check("both meters are off by default", (cfg["sources"]["songbird"]["meter"], cfg["sources"]["op25"]["meter"]),
      (False, False))
check("  and the Settings dialog may switch them",
      ("sources.songbird.meter" in settings.FIELDS, "sources.op25.meter" in settings.FIELDS), (True, True))


def serve(rx, op25_on=False):
    port = _browser._free_port()
    cfg = config.load(None)
    cfg["sources"]["op25"]["meter"] = op25_on
    clock.t = NOW
    answer["now"] = PI
    mon.poll()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [mon], cfg,
                                receiver=rx, clock=clock)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/" % port
    get = lambda p: json.loads(urllib.request.urlopen(base + p, timeout=5).read())  # noqa: E731
    s = get("api/settings")
    out = (get("api/receiver"), s["receiver_meter"], s["op25_meter"])
    httpd.shutdown()
    httpd.server_close()
    return out


reading, said, said25 = serve(receiver.Receiver("http://songbird.test", getter=Net(), clock=lambda: NOW))
check("/api/receiver with SongBird's meter on: its reading, and no OP25",
      (reading["on"], [x["snr_db"] for x in reading["songbird"]], "op25" in reading, said, said25),
      (True, [-0.5], False, True, False))
watching = Net()
watching.scope = dict(EMPTY, watch=True, mode="nfm", tuned_hz=162550000)
reading = serve([receiver.Receiver("http://songbird.test", getter=Net(), clock=lambda: NOW),
                 receiver.Receiver("http://songbird.test:7284", getter=watching, clock=lambda: NOW)])[0]
check("  two SongBirds, the station's and the NOAA watch's: a reading each, in that order",
      [(x["freq_mhz"], x["watch"]) for x in reading["songbird"]], [(14.107, False), (162.55, True)])
reading, said, said25 = serve(None, op25_on=True)
check("  with OP25's on: its frequencies, and no SongBird",
      (reading["on"], [c["mhz"] for c in reading["op25"]["frequencies"]], "songbird" in reading, said, said25),
      (True, [858.2625, 853.6875, 856.2625, 857.2625], False, False, True))
check("  with neither: {on: false}, and the settings say so", serve(None)[0:3], ({"on": False}, False, False))

# -- in a real browser --
LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const box = document.getElementById("rxmeter");
  const card = key => box.querySelector('.meter[data-key="' + key + '"]');
  const CC = "op25:851.0125";
  for (let i = 0; i < 60 && !(settings && (box.hidden || (card("songbird") && card("songbird:1") && card(CC)))); i++) await nap();
  const out = {shown: !box.hidden, settings: [!!document.getElementById("s-songbird-meter"), !!document.getElementById("s-op25-meter")]};
  if (box.hidden) { resolve(JSON.stringify(out)); return; }
  for (let i = 0; i < 40 && !box.querySelector(".rx-js8").textContent; i++) await nap();
  const text = (key, cls) => card(key).querySelector(cls).textContent;
  const cards = [...box.querySelectorAll(".meter")];
  out.row = cards.map(m => m.dataset.key);
  out.widths = cards.map(m => Math.round(m.getBoundingClientRect().width));
  const tops = [...new Set(cards.map(m => Math.round(m.getBoundingClientRect().top)))];
  out.rows = tops.map(t => cards.filter(m => Math.round(m.getBoundingClientRect().top) === t).length);
  out.songbird = [text("songbird", ".m-name"), text("songbird", ".m-value")];
  out.noaa = [text("songbird:1", ".m-name"), text("songbird:1", ".m-value"), card("songbird:1").title.startsWith("SongBird's NOAA weather watch")];
  out.cc = [text(CC, ".m-name"), text(CC, ".m-value")];
  out.spare = [text("op25:852.2875", ".m-name"), text("op25:852.2875", ".m-value"),
               text("op25:852.5125", ".m-name"), text("op25:852.5125", ".m-value")];
  out.waiting = [text("op25:852.0375", ".m-value"), card("op25:852.0375").dataset.state,
                 card("op25:852.2875").dataset.state, card(CC).dataset.state];
  out.home = box.parentElement.id;
  out.railShown = !document.getElementById("rail").hidden;
  out.js8 = box.querySelector(".rx-js8").textContent;
  out.numbers = [...card("songbird").querySelectorAll(".rx-num")].map(t => t.textContent)
    .concat(["|"], [...card(CC).querySelectorAll(".rx-num")].map(t => t.textContent));
  out.ticks = [card("songbird").querySelectorAll(".rx-tick").length, card(CC).querySelectorAll(".rx-tick").length];
  clearInterval(RX.timer);
  const angle = key => {
    const m = new DOMMatrix(getComputedStyle(card(key).querySelector(".rx-needle")).transform);
    return Math.round(Math.atan2(m.b, m.a) * 180 / Math.PI * 10) / 10;
  };
  const songbird = {ok: true, snr_db: 20, mode: "usb", freq_mhz: 14.107, width_hz: 2400,
                 floor_db: -57.4, signal_db: -31.3, lna_db: 24, vga_db: 0, peak: 0.5};
  const freq = (mhz, mer, role) => ({mhz, role, mer_db: mer, channel: "A1", device: "sdr1"});
  rxDraw({on: true, songbird: [songbird],
          op25: {ok: true, frequencies: [freq(853.6875, null, "voice"), freq(858.2625, 22.5, "control")]}});
  await nap(1400);
  out.upright = [angle("songbird"), angle("op25:858.2625"), text("songbird", ".m-value"), text("op25:858.2625", ".m-name"),
                 text("op25:858.2625", ".m-value")];
  out.idle = [card("op25:853.6875").classList.contains("off"), text("op25:853.6875", ".m-value"), angle("op25:853.6875") < -46];
  rxDraw({on: true, songbird: [Object.assign({}, songbird, {snr_db: 10})],
          op25: {ok: true, frequencies: [freq(858.2625, 4.0, "control")]}});
  await nap(1400);
  out.quarter = angle("songbird");
  out.below = [angle("op25:858.2625"), text("op25:858.2625", ".m-value")];
  out.gone = !card("op25:853.6875") && !card("songbird:1");
  rxDraw({on: true, songbird: [{ok: false, reason: "SongBird is not listening to anything"}],
          op25: {ok: false, reason: "OP25 has not answered yet"}});
  await nap(1400);
  out.down = [card("songbird").classList.contains("off"), text("songbird", ".m-value"), angle("songbird") < -46,
              text("op25", ".m-value"), [...box.querySelectorAll(".meter")].length];
  resolve(JSON.stringify(out));
})
"""

WIDE = """
new Promise(async resolve => {
  try {
    const nap = ms => new Promise(r => setTimeout(r, ms || 250));
    const box = document.getElementById("rxmeter");
    for (let i = 0; i < 60 && !(settings && (box.hidden || box.querySelectorAll(".meter").length >= 8)); i++) await nap();
    await nap(1000);
    const rail = document.getElementById("rail");
    // The bar may also hold the pinned row (test_pinrow.py): these are the
    // meters in it.
    const out = {home: box.parentElement.id, railShown: !rail.hidden && box.parentElement === rail};
    if (!out.railShown) { resolve(JSON.stringify(out)); return; }
    const r = el => el.getBoundingClientRect();
    const keyOf = new Map([...RX.cards].map(([k, c]) => [c.el, k]));
    const row = [...box.querySelectorAll(".meters > .meter")];
    out.row = row.map(m => m.classList.contains("spacer") ? "-" : keyOf.get(m));
    out.extra = [...box.querySelectorAll(".meters-x > .meter")].map(m => keyOf.get(m));
    const real = row.filter(m => !m.classList.contains("spacer"));
    out.bottoms = [...new Set(real.map(m => Math.round(r(m).bottom)))].length;
    const cc = box.querySelector(".meter.cc");
    out.ccMiddle = Math.round((r(cc).left + r(cc).right) / 2 - (r(rail).left + r(rail).right) / 2);
    out.ccWider = real.filter(m => m !== cc).every(m => r(m).width < r(cc).width);
    const state = m => m.dataset.state;
    const lvl = m => Number(getComputedStyle(m.querySelector("svg")).opacity);
    out.states = Object.fromEntries(real.map(m => [keyOf.get(m), state(m)]));
    out.glow = real.map(m => [state(m), getComputedStyle(m.querySelector("svg")).filter !== "none"])
                   .every(([st, g]) => g === (st === "active"));
    out.levels = {};
    out.site = [!!document.querySelector(".rx-site"), cc.querySelector(".m-name").textContent];
    const mapEl = document.getElementById("map"), panel = document.getElementById("panel");
    const col = document.getElementById("newscol");
    out.bar = [Math.round(r(rail).left), Math.round(r(rail).right), Math.round(r(rail).top) === Math.round(r(mapEl).bottom),
               Math.round(r(rail).bottom), Math.round(r(box).height)];
    out.order = [Math.round(r(col).left), Math.round(r(col).right), Math.round(r(mapEl).left),
                 Math.round(r(mapEl).right), Math.round(r(panel).left), Math.round(r(col).width)];
    out.news = [col.hidden, document.getElementById("newsline").hidden,
                [...document.querySelectorAll("#news-col li")].length,
                [...document.querySelectorAll("#news-col li")].slice(0, 1).map(li =>
                  [li.querySelector(".nc-src").firstChild.textContent, li.querySelector(".nc-title").textContent.replace(/ · since .*/, "")])[0]];
    const li = document.querySelector("#news-col li");
    out.hang = li ? Math.round(r(li.querySelector(".nc-title")).left - r(li.querySelector(".nc-src")).right) > 0 : false;
    out.leaflet = [map.getSize().x, Math.round(r(mapEl).width), map.getSize().y, Math.round(r(mapEl).height)];
    out.listTop = Math.round(r(document.getElementById("list")).top);
    out.inPanel = !!panel.querySelector("#rxmeter");
    // Standby: the demo's alternate control channel, as if a dongle reached
    // it, unused a day; INOP: a voice channel whose dongle is not running.
    const reading = await (await fetch("api/receiver", { cache: "no-store" })).json();
    const alt = reading.op25.frequencies.find(f => f.role === "alternate");
    Object.assign(alt, { ready: true, mer_db: null, idle_s: 86400 });
    const gone = reading.op25.frequencies.find(f => f.mhz === 852.2875);
    Object.assign(gone, { ready: false, mer_db: null, inop: "dongle sdr2 is not running" });
    Object.assign(reading.op25.frequencies.find(f => f.mhz === 851.5125), { ready: false, mer_db: null, inop: null });
    rxDraw(reading);
    await nap(800);             // the fade
    const altCard = RX.cards.get("op25:" + alt.mhz.toFixed(4)).el;
    const mon = RX.cards.get("op25:852.0375").el;
    const inop = RX.cards.get("op25:852.2875").el;
    const off = RX.cards.get("op25:851.5125").el;
    const ccCard = box.querySelector(".meter.cc");
    out.levels = {active: lvl(ccCard), monitoring: lvl(mon), standby: lvl(altCard), off: lvl(off), inop: lvl(inop)};
    out.standby = [state(altCard), altCard.querySelector(".m-value").textContent,
                   / In standby 24 hours that this unit has seen\\.$/.test(altCard.title),
                   getComputedStyle(altCard.querySelector("svg")).filter !== "none",
                   getComputedStyle(altCard.querySelector(".rx-face")).fill === getComputedStyle(mon.querySelector(".rx-face")).fill,
                   getComputedStyle(altCard, "::after").content];
    const flag = inop.querySelector(".m-flag");
    out.inop = [state(inop), inop.querySelector(".m-value").textContent, getComputedStyle(flag).display,
                flag.textContent, Number(getComputedStyle(flag).opacity), Number(getComputedStyle(inop).opacity),
                /INOP: dongle sdr2 is not running, so a call there is not heard\\.$/.test(inop.title),
                getComputedStyle(mon.querySelector(".m-flag")).display];
    // OP25 stopped answering, on a site the export names: each frequency INOP, no reason card
    rxDraw({on: true, op25: {ok: false, reason: "OP25 is not answering: timed out",
                             site: reading.op25.site,
                             frequencies: reading.op25.frequencies.map(f => Object.assign({}, f, {
                               mer_db: null, ready: false, inop: "OP25 is not answering: timed out"}))}});
    out.allOut = [[...box.querySelectorAll(".meters .meter:not(.spacer)")].map(state).every(st => st === "inop"),
                  !RX.cards.get("op25")];
    resolve(JSON.stringify(out));
  } catch (e) { resolve(JSON.stringify({error: String(e)})); }
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    empty = Path(tempfile.mkdtemp()) / "sitrep.toml"
    empty.write_text("")
    for kind in ("radio", "web"):
        port = _browser._free_port()
        cmd = [sys.executable, str(ROOT / "sitrep.py"), "--demo=" + kind, "--demo-town", "Des Moines, IA", "--port", str(port), "--config", str(empty)]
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
            wide = json.loads(_browser.evaluate(base, WIDE, 1920, 1080) or "{}")
        finally:
            proc.terminate()
            proc.wait(timeout=10)
        if kind == "radio":
            check("the radio demo shows the meters, and Settings has both switches",
                  (got.get("shown"), got.get("settings")), (True, [True, True]))
            check("  at 1280 px wide, in the panel, and no column", (got.get("home"), got.get("railShown")),
                  ("panel", False))
            check("  three to a row: the HF SongBird, the NOAA watch, then each of the site's frequencies, "
                  "the control channel first and the alternate last",
                  (got.get("row"), got.get("rows")),
                  (["songbird", "songbird:1", "op25:851.0125", "op25:851.2625", "op25:851.5125", "op25:852.0375",
                    "op25:852.2875", "op25:852.5125"], [3, 3, 2]))
            check("  each small: at most 170 px wide", all(0 < w <= 170 for w in got.get("widths") or [0]), True)
            check("  SongBird's: 7.107 MHz USB, and its S/N",
                  ((got.get("songbird") or ["", ""])[0], (got.get("songbird") or ["", ""])[1].startswith("S/N ")),
                  ("7.107 MHz USB", True))
            check("  the NOAA watch's: named so, its S/N, and its tooltip says whose",
                  ((got.get("noaa") or ["", "", False])[0], (got.get("noaa") or ["", "", False])[1].startswith("S/N "),
                   (got.get("noaa") or ["", "", False])[2]), ("NOAA 162.475 MHz", True, True))
            check("  the control channel, named for the site, and its decode quality",
                  ((got.get("cc") or ["", ""])[0], (got.get("cc") or ["", ""])[1].startswith("Quality ")),
                  ("Demo Tower \u00b7 CC 851.0125", True))
            check("  a frequency no running dongle's window reaches says so, the alternate control channel too",
                  got.get("spare"), ["Demo Tower \u00b7 852.2875", "off", "Demo Tower \u00b7 alt CC 852.5125",
                                     "off"])
            check("  one a dongle reaches, with no call, is monitoring; one none reaches, off; the control channel active",
                  got.get("waiting"), ["monitoring", "monitoring", "off", "active"])
            check("  and what JS8Call has decoded, through GHOST", (got.get("js8") or "").startswith("JS8Call: "), True)
            check("  S/N 0 to 40 dB and MER 10 to 35, a tick every 5", (got.get("numbers"), got.get("ticks")),
                  (["0", "20", "40", "|", "10", "20", "30"], [9, 6]))
            check("each needle upright at the middle of its own scale: S/N 20, MER 22.5", got.get("upright"),
                  [0, 0, "S/N +20.0 dB", "CC 858.2625", "Quality 22.5 dB"])
            check("  an idle frequency says so, its needle down", got.get("idle"), [True, "idle", True])
            check("  S/N 10 dB is a quarter of the way over: 22.5 degrees left", got.get("quarter"), -22.5)
            check("  below its scale the needle rests on its peg, and the figure says how far below",
                  got.get("below"), [-48.6, "Quality 4.0 dB"])
            check("  a frequency, or a SongBird, no longer reported loses its meter", got.get("gone"), True)
            check("a reason in place of each reading, the needles down",
                  got.get("down"), [True, "SongBird is not listening to anything", True, "OP25 has not answered yet", 2])
            check("at 1920 px wide the meters leave the panel for a bar under the map, the whole width",
                  (wide.get("error"), wide.get("home"), wide.get("railShown"), wide.get("inPanel"), (wide.get("bar") or [])[:4]),
                  (None, "rail", True, False, [0, 1920, True, 1080]))
            check("  one row: the control channel in the middle, the rest low on the left and high on the right, "
                  "an empty slot on the short side",
                  (wide.get("row"), wide.get("bottoms")),
                  (["op25:851.2625", "op25:851.5125", "-", "op25:851.0125", "op25:852.0375", "op25:852.2875",
                    "op25:852.5125"], 1))
            check("  the control channel centered in the bar, and the largest",
                  (abs(wide.get("ccMiddle") if wide.get("ccMiddle") is not None else 99) <= 1, wide.get("ccWider")), (True, True))
            st = wide.get("states") or {}
            check("  the states: the control channel active, a frequency a dongle reaches monitoring, "
                  "the two no dongle reaches off",
                  (st.get("op25:851.0125"), st.get("op25:852.0375"), st.get("op25:852.2875"), st.get("op25:852.5125")),
                  ("active", "monitoring", "off", "off"))
            check("  only the active glowing", wide.get("glow"), True)
            lv = wide.get("levels") or {}
            check("five brightnesses, brightest first: active, monitoring, standby, off, INOP",
                  [lv.get(k) for k in ("active", "monitoring", "standby", "off", "inop")], [1, 0.8, 0.58, 0.36, 0.28])
            check("standby: the alternate control channel a dongle reaches, subdued, the same face as monitoring, "
                  "no glow, no wear, its time unused in the tooltip",
                  wide.get("standby"), ["standby", "standby", True, False, True, "none"])
            check("INOP: a frequency whose dongle is not running, a shade under off, the flag at full strength, "
                  "the reason in the tooltip; no flag on the others",
                  wide.get("inop"), ["inop", "INOP", "block", "INOP", 1, 1, True, "none"])
            check("  OP25 stopped answering, the site known: every frequency INOP, and no reason card instead",
                  wide.get("allOut"), [True, True])
            check("  the site not at the bar's left (the now-playing line names it), nor on each needle",
                  wide.get("site"), [False, "CC 851.0125"])
            check("  the SongBird and the NOAA watch at the bar's right", wide.get("extra"), ["songbird", "songbird:1"])
            check("  the meters no taller than 130 px, the pinned row above them aside", 0 < ((wide.get("bar") or [0] * 5)[4]) <= 130, True)
            order = wide.get("order") or [0] * 6
            check("the news in a column at the map's left, the panel's width, and no news line",
                  ((wide.get("news") or [None] * 4)[:3], order[0], order[1] == order[2], order[5]),
                  ([False, True, 4], 0, True, 400))
            check("  the story two stations carry first, its newest station's name hanging out beside the headline, what is filed under it below",
                  ((wide.get("news") or [None] * 4)[3], wide.get("hang")),
                  (["KX 7 News", "Missing Altoona teenager found safe2 reports · 2 outlets"], True))
            check("  the map between the column and the panel", order[3] == order[4], True)
            check("  and the panel's list starts higher than under the meters", 0 < (wide.get("listTop") or 9999) < 200, True)
            lf = wide.get("leaflet") or [0, 1, 0, 1]
            check("  and the map knows its new size", (lf[0] == lf[1], lf[2] == lf[3]), (True, True))
        else:
            check("the demo without its radio, the meters off, shows none", got.get("shown"), False)
            check("  and at 1920 px no meter bar either", (wide.get("home"), wide.get("railShown")), ("panel", False))

# --- standby's age: when each frequency last carried something, kept across restarts
with tempfile.TemporaryDirectory() as d:
    kept = Path(d) / "state" / "p25-frequencies.json"
    m = op25.Monitor("http://op25", Store(), used_path=kept)
    T0 = 1796900000.0
    fr = [{"mhz": 858.2625, "mer_db": 27.0}, {"mhz": 852.975, "mer_db": None}]
    m._note_used(fr, T0)
    check("standby's age: the control channel on it now has none; one never seen used counts from the first look",
          [f["idle_s"] for f in fr], [None, 0])
    check("  kept in the state folder", sorted(json.loads(kept.read_text())["used"]), ["858.2625"])
    fr = [{"mhz": 858.2625, "mer_db": None}, {"mhz": 852.975, "mer_db": None}]
    m._note_used(fr, T0 + 3600)
    check("  an hour on, both idle: an hour each", [f["idle_s"] for f in fr], [3600, 3600])
    m._note_used([{"mhz": 852.975, "mer_db": 20.0}], T0 + 3700)
    check("  a call on 852.975: written", json.loads(kept.read_text())["used"].get("852.9750"), T0 + 3700)
    m._note_used([{"mhz": 852.975, "mer_db": 20.0}], T0 + 3800)
    check("  another 100 s on: not written again, at most every 10 minutes",
          json.loads(kept.read_text())["used"].get("852.9750"), T0 + 3700)
    m2 = op25.Monitor("http://op25", Store(), used_path=kept)
    fr = [{"mhz": 858.2625, "mer_db": None}, {"mhz": 852.975, "mer_db": None}]
    m2._note_used(fr, T0 + 86400)
    check("  after a restart the ages carry on, from what was written: the control channel's, the call's",
          [f["idle_s"] for f in fr], [86400, 86400 - 3700])
    kept.write_text("not json")
    m3 = op25.Monitor("http://op25", Store(), used_path=kept)
    fr = [{"mhz": 852.975, "mer_db": None}]
    m3._note_used(fr, T0)
    check("  a file it cannot read: the ages start again, no raise", fr[0]["idle_s"], 0)

finish()
