"""The Monitor's reach: the slider in the map's panel.

Scott, 2026-12-17: "Let's add a switch, or slider with detents for each
monitoring level; from global to local", and, asked which it sets, "The
slider sets how far out the Monitor reaches". Proves, in a real page when
there is a Chromium:

- A display starts at Global, which is what the Monitor did before there
  was a slider; ?reach= in the address sets it, and what is not a stop is
  passed over.
- The slider has four stops, Local to Global; moved, it names the stop,
  says how far that is in the display's units, and is remembered by the
  display.
- At each stop the Monitor shows a severe alert only inside that ring;
  a moderate one inside the Regional ring and the stop's; never a minor.
- At any stop: an incident entered by hand, S2's, and an alert at a place
  the unit follows. The world's weather warnings keep their own rule
  inside the reach (extreme, or at a followed place).
- With the Monitor off the slider is dimmed and says nothing.
"""

import json
import socket
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import _browser  # noqa: E402
from _check import check, finish  # noqa: E402
from sitrep import config, server  # noqa: E402
from sitrep.events import Store  # noqa: E402

if not _browser.available():
    print("skipped: no Chromium here, so the Monitor's reach is not looked at")
    finish()
    sys.exit(0)

with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
cfg = config.load(None)
httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(41.59, -93.62)), [], cfg)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/" % port

LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 150));
  for (let i = 0; i < 60 && !(typeof picture !== "undefined" && picture && document.getElementById("monitor-reach")); i++) await nap();
  const out = {};
  const slider = document.getElementById("monitor-reach");
  const row = slider.closest(".row");
  const text = () => [document.getElementById("reach-name").textContent, document.getElementById("reach-say").textContent];
  out.start = [monitor.reach, slider.value, slider.min, slider.max, slider.step, row.classList.contains("idle"), text()];
  document.querySelector('input[name="mapctl-monitor"][value="on"]').click();
  out.on = [row.classList.contains("idle"), text()];
  const set = (i) => { slider.value = String(i); slider.dispatchEvent(new Event("input", { bubbles: true })); };
  const ev = (o) => Object.assign({ source: "nws", kind: "weather", lat: 1, lon: 2, near: [], severity: 3 }, o);
  const here = [{ place: "Lake cabin", distance_km: 30, compass: "N" }];
  out.stops = [];
  out.said = [];
  for (const i of [0, 1, 2, 3]) {
    set(i);
    out.said.push(text().concat(localStorage.getItem("sitrep-reach")));
    out.stops.push(["local", "regional", "national", "global"].map(t => monitorCounts(ev({ tier: t }))).concat(
      ["local", "regional", "national"].map(t => monitorCounts(ev({ tier: t, severity: 2 }))),
      monitorCounts(ev({ tier: "local", severity: 1 }))));
  }
  set(0);
  out.always = [monitorCounts(ev({ source: "manual", tier: "global", severity: 1 })),
                monitorCounts(ev({ source: "s2_cip", tier: "global", severity: 1 })),
                monitorCounts(ev({ tier: "global", near: here })),
                monitorCounts(ev({ tier: "global", severity: 2, near: here })),
                monitorCounts(ev({ source: "wmo", tier: "global", severity: 2, near: here })),
                monitorCounts(ev({ source: "wmo", tier: "global", severity: 4 }))];
  set(3);
  out.world = [monitorCounts(ev({ source: "wmo", tier: "global", severity: 4 })),
               monitorCounts(ev({ source: "wmo", tier: "global", severity: 3 }))];
  set(1);
  resolve(JSON.stringify(out));
})
"""
seen = json.loads(_browser.evaluate(BASE + "?monitor=off", LOOK, 1200, 800) or "{}")
check("a display starts at Global, as the Monitor was before the slider; four stops; dimmed and silent while the "
      "Monitor is off",
      seen.get("start"), ["global", "3", "0", "3", "1", True, ["Global", ""]])
check("  the Monitor on: the slider lit, and it says how far it reaches",
      seen.get("on"), [False, ["Global", "Shows new alerts anywhere"]])
check("  each stop is named, says its ring's distance in the display's units, and is remembered",
      seen.get("said"),
      [["Local", "Shows new alerts within 93 mi", "local"], ["Regional", "Shows new alerts within 621 mi", "regional"],
       ["National", "Shows new alerts within 1,553 mi", "national"], ["Global", "Shows new alerts anywhere", "global"]])
T, F = True, False
check("  what it shows at each stop: a severe alert inside that ring only; a moderate one inside the Regional ring "
      "and the stop's; a minor one never",
      seen.get("stops"),
      # severe local, regional, national, global; moderate local, regional, national; minor local
      [[T, F, F, F, T, F, F, F],
       [T, T, F, F, T, T, F, F],
       [T, T, T, F, T, T, F, F],
       [T, T, T, T, T, T, F, F]])
check("  at Local still: an incident entered by hand, S2's, an alert at a followed place however far, a world "
      "warning there; but not an extreme world warning elsewhere",
      seen.get("always"), [T, T, T, T, T, F])
check("  at Global the world's warnings keep their own rule: the extreme, not the severe",
      seen.get("world"), [T, F])
check("?reach= in the address sets it", json.loads(_browser.evaluate(
    BASE + "?reach=national",
    'new Promise(async r => { for (let i = 0; i < 60 && !document.getElementById("monitor-reach"); i++) '
    'await new Promise(x => setTimeout(x, 150)); r(JSON.stringify([monitor.reach, '
    'document.getElementById("monitor-reach").value])); })', 1000, 700) or "[]"), ["national", "2"])
check("  and what is not a stop is passed over", json.loads(_browser.evaluate(
    BASE + "?reach=galaxy",
    'new Promise(async r => { for (let i = 0; i < 60 && !document.getElementById("monitor-reach"); i++) '
    'await new Promise(x => setTimeout(x, 150)); r(JSON.stringify(monitor.reach)); })', 1000, 700) or '""'), "global")
httpd.shutdown()
finish()
