"""The page on a touch screen, and in the full-screen window launch.sh opens.

Proves, in a real browser told it has a touchscreen and no mouse, at the
1024 by 600 of a 7-inch Pi screen (Scott, 2026-12-09: "make it functional
on touch screens"):

- Everything pressed is fingertip-sized: the map panel's switches 40 px
  tall with 20 px buttons (13 and 20 with a mouse), the zoom buttons
  44 px, the buttons on the bar 40 px, the source chips 32 px, and the
  bar still takes two rows, not three.
- The map's switches, which on this small map would cover its top right
  (SaintPaul, 2026-12-12), are folded to one fingertip-sized button that
  names the map and what is on; a tap opens them, a switch changed there
  shows on the button, and a tap on the map folds them again. The
  rotation's caption stands beside the button, not under it.
- A tap on a source chip shows what a mouse reads in its tooltip, and
  the tip goes when tapped; a radio chip still opens the Radio tab.
- With kiosk=1, as launch.sh opens it, the bar has an Exit button (on the
  unit's own screen it asks, then has the unit shut SITREP down and
  closes the window; on another unit's it only closes the window), a
  long press opens no browser menu, and a popup and
  the news dialog carry no links out: a page opened from one would fill
  the screen with no way back. Without kiosk=1 there is no Exit button
  and the links are there.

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

# A touchscreen and no mouse, for every page this script opens.
_plain_load = _browser._load


def _touch_load(page, url, w, h):
    page.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
    page.call("Emulation.setEmitTouchEventsForMouse", enabled=True, configuration="mobile")
    return _plain_load(page, url, w, h)


_browser._load = _touch_load

LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  for (let i = 0; i < 60 && !(picture && stationMarker && markers.size); i++) await nap();
  await nap(500);
  const out = {};
  const tall = sel => Math.min(...[...document.querySelectorAll(sel)].filter(e => e.offsetParent)
    .map(e => Math.round(e.getBoundingClientRect().height)));
  const wide = sel => Math.min(...[...document.querySelectorAll(sel)].filter(e => e.offsetParent)
    .map(e => Math.round(e.getBoundingClientRect().width)));
  out.touch = [matchMedia("(pointer: coarse)").matches, TOUCH];
  // The map's switches, folded to one button on this small map; a tap opens them.
  const box = document.querySelector(".mapctl"), fold = box.querySelector(".mc-fold");
  const body = box.querySelector(".mc-body"), rect = e => e.getBoundingClientRect();
  const mr = rect(document.getElementById("map")), br = rect(box);
  out.folded = [box.classList.contains("folded"), !body.offsetParent, Math.round(br.height)];
  out.fold_says = box.querySelector(".mc-on").textContent;
  out.fold_share = br.width * br.height / (mr.width * mr.height);
  fold.click(); await nap();
  out.opened = [box.classList.contains("open"), !!body.offsetParent, fold.getAttribute("aria-expanded")];
  const was = out.fold_says;
  document.querySelector('input[name="mapctl-monitor"][value="on"]').click(); await nap();
  out.fold_follows = [was.includes("Monitor"), box.querySelector(".mc-on").textContent.includes("Monitor")];
  document.querySelector('input[name="mapctl-monitor"][value="off"]').click(); await nap();
  out.sizes = [tall(".mapctl label"), wide(".mapctl input"), tall(".leaflet-control-zoom a"),
               tall("#bar button:not([hidden])"), tall("#sources .src")];
  const chips = [...document.querySelectorAll("#sources .src")].map(c => Math.round(c.getBoundingClientRect().top));
  out.bar_rows = new Set([Math.round(document.getElementById("brand").getBoundingClientRect().top), ...chips]).size;
  map.fire("click", { latlng: map.getCenter() }); await nap();
  out.map_folds = [box.classList.contains("open"), !body.offsetParent];

  // A tap on a chip that is not the radio's: its tooltip, shown.
  const chip = [...document.querySelectorAll("#sources .src")].find(c => !c.classList.contains("radio"));
  chip.click(); await nap();
  const tip = document.getElementById("tip");
  out.chip_tip = [!tip.hidden, tip.textContent === chip.textContent + ": " + chip.title];
  tip.click(); await nap();
  out.tip_gone = tip.hidden;
  const radioChip = document.querySelector("#sources .src.radio");
  radioChip.click(); await nap();
  out.radio_chip = [tier, tip.hidden];

  // The kiosk: Exit, no menu on a long press, no links out.
  const exit = document.getElementById("exit");
  out.exit_shown = !exit.hidden;
  // Its window's close, the question it asks and its POST are stood in
  // for: the real ones would end this page and the SITREP under test.
  let closed = 0, posted = 0;
  const asked = [];
  const realClose = window.close, realConfirm = window.confirm, realFetch = window.fetch;
  window.close = () => { closed += 1; };
  window.fetch = (u, o) => (String(u) === "api/exit" && o && o.method === "POST"
    ? (posted += 1, Promise.resolve(new Response("{}"))) : realFetch(u, o));
  out.at_unit = settings.at_unit;
  if (!exit.hidden) {
    window.confirm = (q) => { asked.push(q); return false; };
    exit.click(); await nap();
    out.exit_declined = [asked.length, posted, closed];
    window.confirm = (q) => { asked.push(q); return true; };
    exit.click(); await nap();
    out.exit_shuts = [asked.length, posted, closed];
    out.exit_asks = asked[0];
    settings.at_unit = false;       // as another unit's screen is told
    exit.click(); await nap();
    out.exit_remote = [asked.length, posted, closed];
    settings.at_unit = true;
  }
  window.close = realClose; window.confirm = realConfirm; window.fetch = realFetch;
  const menu = new MouseEvent("contextmenu", { bubbles: true, cancelable: true });
  document.getElementById("map").dispatchEvent(menu);
  out.menu_blocked = menu.defaultPrevented;
  const withUrl = picture.events.find(e => e.url && /^https?:/.test(e.url) && e.lat !== null);
  out.popup_link = !!popup(withUrl).querySelector("a[href^='http']");
  out.news_link = null;
  if (news.items.some(n => n.url)) {
    openNews(); await nap();
    out.news_link = !!document.querySelector("#news-list a[href^='http']");
    document.getElementById("news").close();
  }
  resolve(JSON.stringify(out));
})
"""

# The rotation's caption on the same small map: beside the folded switches,
# not under them (SaintPaul, 2026-12-12).
CAPTION = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const cap = () => document.getElementById("rot-cap");
  for (let i = 0; i < 80 && !(picture && cap() && !cap().hidden); i++) await nap();
  await nap(500);
  const c = cap().getBoundingClientRect(), b = document.querySelector(".mapctl").getBoundingClientRect();
  const z = document.querySelector(".leaflet-control-zoom").getBoundingClientRect();
  resolve(JSON.stringify({shown: !cap().hidden, folded: document.querySelector(".mapctl").classList.contains("folded"),
                          clear: c.right <= b.left - 4 || c.top >= b.bottom, right_of_zoom: c.left >= z.right}));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    port = _browser._free_port()
    empty = Path(tempfile.mkdtemp()) / "sitrep.toml"
    empty.write_text("")
    server = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo", "--demo-town", "Des Moines, IA", "--port", str(port),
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
        kiosk = json.loads(_browser.evaluate(base + "?kiosk=1", LOOK, 1024, 600) or "{}")
        check("a touchscreen and no mouse, as the page sees it", kiosk.get("touch"), [True, True])
        sizes = kiosk.get("sizes") or [0] * 5
        folded = kiosk.get("folded") or [None, None, 0]
        check("1024 by 600: the map's switches folded to one button, the switches hidden",
              folded[:2], [True, True])
        check("  the button fingertip-sized, and covering little of the map",
              (folded[2] >= 44, (kiosk.get("fold_share") or 1) < 0.08), (True, True))
        check("  it says the map and what is on", (kiosk.get("fold_says") or "").split(" \u00b7 ")[0] in ("Dark", "Street"),
              True)
        check("  a tap opens them all", kiosk.get("opened"), [True, True, "true"])
        check("  a switch changed there shows on the button", kiosk.get("fold_follows"), [False, True])
        check("  a tap on the map folds them again", kiosk.get("map_folds"), [False, True])
        check("fingertip-sized: panel switches 40 px with 20 px buttons, zoom 44, bar buttons 40, chips 32",
              [sizes[0] >= 40, sizes[1] >= 20, sizes[2] >= 44, sizes[3] >= 40, sizes[4] >= 32],
              [True] * 5)
        check("  and the bar still takes two rows at 1024 by 600", kiosk.get("bar_rows"), 2)
        check("a tap on a source chip shows its tooltip", kiosk.get("chip_tip"), [True, True])
        check("  tapped, the tip goes", kiosk.get("tip_gone"), True)
        check("  a radio chip still opens the Radio tab, and shows no tip", kiosk.get("radio_chip"),
              ["radio", True])
        check("kiosk=1: an Exit button, on the unit's own screen", (kiosk.get("exit_shown"), kiosk.get("at_unit")),
              (True, True))
        check("  it asks before shutting SITREP down, and says what stops",
              "Shut SITREP down?" in (kiosk.get("exit_asks") or "") and "until SITREP is opened again" in kiosk.get("exit_asks"),
              True)
        check("  answered no: nothing asked of the unit, and the window stays", kiosk.get("exit_declined"), [1, 0, 0])
        check("  answered yes: the unit is asked to shut down, and the window closes", kiosk.get("exit_shuts"), [2, 1, 1])
        check("  on another unit's screen: the window closes, with no question and nothing asked of the unit",
              kiosk.get("exit_remote"), [2, 1, 2])
        check("  a long press opens no browser menu", kiosk.get("menu_blocked"), True)
        check("  no link out of a popup", kiosk.get("popup_link"), False)
        check("  nor out of the news dialog", kiosk.get("news_link"), False)

        cap = json.loads(_browser.evaluate(base + "?kiosk=1&rotate=on", CAPTION, 1024, 600) or "{}")
        check("the rotation's caption, with the switches folded: beside them, right of the zoom buttons",
              (cap.get("shown"), cap.get("folded"), cap.get("clear"), cap.get("right_of_zoom")),
              (True, True, True, True))

        big = json.loads(_browser.evaluate(base, LOOK, 1920, 1080) or "{}")
        check("1920 by 1080: folded there too, to a button covering little of the map, and a tap opens them",
              ((big.get("folded") or [None, None])[:2], (big.get("fold_share") or 1) < 0.03, big.get("opened")),
              ([True, True], True, [True, True, "true"]))

        plain = json.loads(_browser.evaluate(base, LOOK, 1024, 600) or "{}")
        check("without kiosk=1: no Exit button, and a popup keeps its link",
              (plain.get("exit_shown"), plain.get("exit_shuts"), plain.get("menu_blocked"), plain.get("popup_link")),
              (False, None, False, True))
        check("  and the news dialog its stories", plain.get("news_link"), True)
    finally:
        server.terminate()
        server.wait(timeout=10)

finish()
