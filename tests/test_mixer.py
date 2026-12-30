"""The Mixer: this display's level for each kind of sound.

Scott, 2026-12-20, first of one overall volume, "separate from the RAVEN
radio", and then: "maybe we should change it to a Mixer dropdown? That
way we can adjust the warning, scanner (OP25), and other components to
suit one's preferences across the board".

Proves, in a real browser on the demo:

- The top bar has a Mixer button, and a press drops down a slider for
  all sound and one for the alerts; a unit with P25 audio and a
  receiver has those two as well. Another press, or Escape, shuts it.
- All sound scales everything: the gain every Web Audio sound leaves
  through, the P25 audio's element and the station's.
- Alerts scales the alerts' level on top of the unit's [voice]
  alert_level, and nothing else; Scanner the P25 audio only, with its
  turn-down under an alert still applied; Receiver the receiver only,
  and is the same level as the slider in the Receiver window, either
  moving the other.
- Each level is kept by the display and read back when the page opens.
- At zero a row says "off", and the button says so when all sound or
  the alerts cannot be heard on this display.
"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from _check import check, finish

import _browser

TMP = Path(tempfile.mkdtemp(prefix="sitrep-mixer-test-"))
conf = TMP / "sitrep.toml"
conf.write_text("")
port = _browser._free_port()
proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", "--demo-town", "Des Moines, IA",
                         "--port", str(port), "--config", str(conf)], cwd=str(ROOT),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d/" % port
for _ in range(100):
    try:
        urllib.request.urlopen(base + "api/events", timeout=1).read()
        break
    except OSError:
        time.sleep(0.2)

PAGE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 40000);
  await until(() => settings && !document.getElementById("open-mixer").hidden, 30000);
  const b = document.getElementById("open-mixer"), box = document.getElementById("mixer");
  const rows = () => [...box.querySelectorAll(".mx-row")].map(r => r.querySelector(".mx-name").textContent);
  const r2 = (v) => Math.round(v * 1000) / 1000;
  const slide = (key, pct) => { const i = box.querySelector('.mx-row[data-mix="' + key + '"] input');
    i.value = pct; i.dispatchEvent(new Event("input")); };
  const said = (key) => box.querySelector('.mx-row[data-mix="' + key + '"] output').textContent;
  out.button = [b.textContent, box.hidden, b.getAttribute("aria-expanded")];
  out.plain = rows();
  b.click();
  out.open = [box.hidden, b.getAttribute("aria-expanded"), box.querySelector(".mx-say").textContent,
              box.getBoundingClientRect().top >= b.getBoundingClientRect().bottom];
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
  out.escaped = box.hidden;
  b.click(); b.click();
  out.pressed = box.hidden;

  // A unit with P25 audio and a station has their rows too.
  settings.p25_feed = true; settings.listen = { freq_mhz: 162.55, mode: "nfm" };
  mixerRows();
  setupSongBird();             // the SongBird window, as a unit with a station has it
  out.full = rows();
  out.start = MIX.map(m => mixGet(m.key));

  // What the sounds leave through, and the two elements.
  const ctx = new AudioContext();
  const master = mixOut(ctx);
  out.one = mixOut(ctx) === master;
  station.level = 1; p25Volume(1);
  slide("all", 50);
  out.all = [r2(master.gain.value), r2(audio.el.volume), r2(station.el.volume), said("all"), alertLevel(),
             localStorage.getItem("sitrep-mix-all")];
  slide("alerts", 40);
  out.alerts = [r2(alertLevel()), r2(audio.el.volume), r2(station.el.volume), r2(master.gain.value),
                localStorage.getItem("sitrep-mix-alerts")];
  settings.alert_level = 1.5;
  out.unit = r2(alertLevel());
  settings.alert_level = 1;
  slide("p25", 60);
  out.p25 = [r2(audio.el.volume), r2(station.el.volume), localStorage.getItem("sitrep-mix-p25")];
  p25Volume(0.5);
  out.under = r2(audio.el.volume);
  p25Volume(1);
  slide("station", 80);
  const rw = document.querySelector("#songbirdwin .rw-vol input");
  out.station = [r2(station.el.volume), r2(audio.el.volume), rw.value, document.querySelector("#songbirdwin .rw-pct").textContent,
                 localStorage.getItem("sitrep-station-volume")];
  station.level = 0.25; stationVolume();
  out.ducked = r2(station.el.volume);
  station.level = 1;
  rw.value = 30; rw.dispatchEvent(new Event("input"));
  out.window = [r2(station.el.volume), said("station"), localStorage.getItem("sitrep-station-volume")];

  // Kept by the display: read back as the page would at its start.
  mix.alerts = 1; mix.p25 = 1; station.vol = 1; mixAll(1);
  mixerRows();
  out.kept = MIX.map(m => r2(mixGet(m.key)));
  out.keptGain = r2(master.gain.value);

  slide("alerts", 0);
  out.noAlerts = [said("alerts"), b.textContent, b.classList.contains("muted"), alertLevel()];
  slide("all", 0);
  out.silent = [said("all"), b.textContent, r2(master.gain.value), audio.el.volume, station.el.volume];
  slide("all", 100); slide("alerts", 100);
  out.back = [b.textContent, b.classList.contains("muted"), r2(master.gain.value)];
  localStorage.setItem("sitrep-mix-all", "banana");
  mixerRows();
  out.nonsense = mixGet("all");
  ctx.close();
  resolve(JSON.stringify(out));
})
"""
try:
    got = json.loads(_browser.evaluate(base, PAGE) or "{}")
finally:
    proc.terminate()
    proc.wait(timeout=10)

check("the page ran to its end", got.get("unfinished"), None)
check("the top bar has a Mixer button, shut", got.get("button"), ["Mixer", True, "false"])
check("a unit with no P25 audio and no station has two rows", got.get("plain"), ["All sound", "Alerts"])
check("a press drops it down under the button, and says whose the levels are",
      got.get("open"), [False, "true", "This display only. Each display keeps its own.", True])
check("Escape shuts it, and so does a second press", (got.get("escaped"), got.get("pressed")), (True, True))
check("a unit with P25 audio and a receiver has theirs too", got.get("full"), ["All sound", "Alerts", "Scanner", "Receiver"])
check("every level is full until a display moves one", got.get("start"), [1, 1, 1, 1])
check("every sound of one audio context leaves through the one gain", got.get("one"), True)
check("All sound at 50%: that gain, the P25 audio and the station at half, the alerts' own level untouched, and kept",
      got.get("all"), [0.5, 0.5, 0.5, "50%", 1, "0.5"])
check("Alerts at 40%: the alerts' level and nothing else, and kept", got.get("alerts"), [0.4, 0.5, 0.5, 0.5, "0.4"])
check("  on top of the unit's own alert level, 150% here", got.get("unit"), 0.6)
check("Scanner at 60%: the P25 audio at 60% of all sound's half, the station as it was, and kept",
      got.get("p25"), [0.3, 0.5, "0.6"])
check("  its turn-down under an alert still applies", got.get("under"), 0.15)
check("Receiver at 80%: the receiver only, its window's slider with it, kept under the key it always had",
      got.get("station"), [0.4, 0.3, "80", "80%", "0.8"])
check("  its turn-down under a call still applies", got.get("ducked"), 0.1)
check("the Receiver window's slider moves the Mixer's Receiver: one level", got.get("window"), [0.15, "30%", "0.3"])
check("the levels are read back from what the display kept", (got.get("kept"), got.get("keptGain")), ([0.5, 0.4, 0.6, 0.3], 0.5))
check("Alerts at zero says off, and the button says the alerts cannot be heard here",
      got.get("noAlerts"), ["off", "Mixer: alerts off", True, 0])
check("All sound at zero: nothing is heard, and the button says so",
      got.get("silent"), ["off", "Mixer: all sound off", 0, 0, 0])
check("brought back up, the button is plain again", got.get("back"), ["Mixer", False, 1])
check("a kept level that is not a number is passed over", got.get("nonsense"), 1)
finish()
