"""The page on a touch screen, and in the full-screen window launch.sh opens.

Proves, in a real browser told it has a touchscreen and no mouse, at the
1024 by 600 of a 7-inch Pi screen (Scott, 2026-12-09: "make it functional
on touch screens"):

- Everything pressed is fingertip-sized: the map panel's switches 40 px
  tall with 20 px buttons (13 and 20 with a mouse), the zoom buttons
  44 px, the buttons on the bar 40 px, the source chips 32 px, and the
  bar still takes two rows, not three.
- A tap on a source chip shows what a mouse reads in its tooltip, and
  the tip goes when tapped; a radio chip still opens the Radio tab.
- With kiosk=1, as launch.sh opens it, the bar has an Exit button that
  closes the window, a long press opens no browser menu, and a popup and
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
  out.sizes = [tall(".mapctl label"), wide(".mapctl input"), tall(".leaflet-control-zoom a"),
               tall("#bar button:not([hidden])"), tall("#sources .src")];
  const chips = [...document.querySelectorAll("#sources .src")].map(c => Math.round(c.getBoundingClientRect().top));
  out.bar_rows = new Set([Math.round(document.getElementById("brand").getBoundingClientRect().top), ...chips]).size;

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
  let closed = 0;
  const realClose = window.close;
  window.close = () => { closed += 1; };
  if (!exit.hidden) exit.click();
  window.close = realClose;
  out.exit_closes = closed;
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
        check("fingertip-sized: panel switches 40 px with 20 px buttons, zoom 44, bar buttons 40, chips 32",
              [sizes[0] >= 40, sizes[1] >= 20, sizes[2] >= 44, sizes[3] >= 40, sizes[4] >= 32],
              [True] * 5)
        check("  and the bar still takes two rows at 1024 by 600", kiosk.get("bar_rows"), 2)
        check("a tap on a source chip shows its tooltip", kiosk.get("chip_tip"), [True, True])
        check("  tapped, the tip goes", kiosk.get("tip_gone"), True)
        check("  a radio chip still opens the Radio tab, and shows no tip", kiosk.get("radio_chip"),
              ["radio", True])
        check("kiosk=1: an Exit button, which closes the window", (kiosk.get("exit_shown"), kiosk.get("exit_closes")),
              (True, 1))
        check("  a long press opens no browser menu", kiosk.get("menu_blocked"), True)
        check("  no link out of a popup", kiosk.get("popup_link"), False)
        check("  nor out of the news dialog", kiosk.get("news_link"), False)

        plain = json.loads(_browser.evaluate(base, LOOK, 1024, 600) or "{}")
        check("without kiosk=1: no Exit button, and a popup keeps its link",
              (plain.get("exit_shown"), plain.get("exit_closes"), plain.get("menu_blocked"), plain.get("popup_link")),
              (False, 0, False, True))
        check("  and the news dialog its stories", plain.get("news_link"), True)
    finally:
        server.terminate()
        server.wait(timeout=10)

finish()
