"""The pinned warnings leave the list for the bar under the map on a wide screen.

Scott, 2026-12-12: "it might be useful to move the pinned warnings down
there to help the feed stay clean and clear of clutter." The pinned last
for hours, and the list is what just happened: on the demo the three of
them held the top half of the panel above the first radio call. Then:
"splitting that row with the meters on it into 3 fields, with the meters
in the center one and the standing alerts flanking it on both sides."
Proves, in a real browser on the demo:

- At 1920 by 1080 (a kiosk), with the meters of a unit like the OP25 Pi's
  (the site's P25 frequencies alone; the test takes away the demo's SongBird
  needles and its calibration card): the meters in the middle of the
  bar, the warnings either side of them, worst first, the worst two at
  the top of either side, two a side; and the bar no taller than the
  meters alone made it.
- Each card gives the title, the severity, the distance, the age, and
  the NWS's line on what it is about where there is one.
- The list holds none of them: its top is the newest of the rest.
- Touching a card chooses the entry and the card shows it; since
  2026-12-18 its detail card opens on the map in place of the popup
  (tests/test_detail.py).
- On the Radio tab the list is the radio alone, and the bar still shows
  the pinned.
- More than the two sides hold: the last is "+N more", and touched, the
  bar grows to show them all, until "Fewer". (Made-up pinned events are
  slipped into the page's picture.)
- With the demo's own meters, the SongBird needles and a calibration card
  beside the site's, too little is left either side: the warnings stand
  above the meters, in two halves of a row, read left to right.
- The map ends where the bar begins.
- At 1280 by 800 (a laptop: no bar) the pinned are at the top of the
  list, as before.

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

WAIT = """
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  for (let i = 0; i < 80 && !(picture && document.querySelectorAll("#list li").length && markers.size); i++) await nap();
  await nap(1500);
  const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const ev = key => picture.events.find(e => e.key === key);
  const r = e => e.getBoundingClientRect();
"""

WIDE = """
new Promise(async resolve => {
""" + WAIT + """
  const out = {};
  const pins = picture.events.filter(e => e.pinned)
    .sort((a, b) => b.severity - a.severity || b.time - a.time).map(e => e.key);
  out.pinned = pins.length;

  // The demo's own meters: too wide to flank.
  out.above = [$("#rail").classList.contains("above"), $$("#pins-l .pin").map(c => c.dataset.key)
               .concat($$("#pins-r .pin").map(c => c.dataset.key)).join() === pins.join(),
               r($("#pins-l")).bottom <= r($("#rxmeter")).top + 1];

  // A unit with the site's P25 meters alone, as the OP25 Pi's kiosk.
  clearInterval(RX.timer); RX.timer = null;
  $("#rxmeter .meters-x").replaceChildren(); $(".rx-cal").hidden = true; $(".rx-js8").hidden = true;
  const metersOnly = (() => { $("#pins-l").hidden = $("#pins-r").hidden = true; $("#rail").classList.remove("above");
                              return Math.round(r($("#rail")).height); })();
  PIN.room = ""; PIN.sig = ""; drawPins(); await nap(600);
  out.rail = !$("#rail").hidden;
  out.flank = !$("#rail").classList.contains("above");
  const L = $$("#pins-l .pin").map(c => c.dataset.key), R = $$("#pins-r .pin").map(c => c.dataset.key);
  out.sides = [L, R];
  out.want_sides = [pins.filter((_, i) => i % 2 === 0), pins.filter((_, i) => i % 2 === 1)];
  const box = r($("#rxmeter"));
  out.beside = [Math.round(r($("#pins-l")).right) <= Math.round(box.left) + 1,
                Math.round(r($("#pins-r")).left) >= Math.round(box.right) - 1];
  const cc = r($("#rxmeter .meter.cc")), rail = r($("#rail"));
  out.cc_middle = Math.abs((cc.left + cc.right) / 2 - (rail.left + rail.right) / 2) <= 1;
  out.height = [Math.round(r($("#rail")).height), metersOnly];
  const cards = $$("#rail .pin");
  const flood = cards.find(c => ev(c.dataset.key).summary);
  out.card_text = flood ? [flood.querySelector(".title").textContent, flood.querySelector(".meta").textContent,
                           flood.querySelector(".gist").textContent === ev(flood.dataset.key).summary] : null;
  const rows = $$("#list li").map(li => ev(li.dataset.key));
  out.list_pinned = rows.filter(e => e && e.pinned).length;
  const rest = picture.events.filter(e => !e.pinned && listed(e));
  out.list_top_newest = rows[0] && rows[0].time === Math.max(...rest.map(e => e.time));
  out.map_above_bar = Math.round(r($("#map")).bottom) <= Math.round(r($("#rail")).top) + 1;

  const card = $("#pins-r .pin");
  card.click();
  await nap(1500);
  const dc = document.getElementById("detail");
  out.chose = [selected === card.dataset.key, card.classList.contains("sel"), !!dc && !dc.hidden,
               !!document.querySelector(".leaflet-popup")];
  if (dc) dc.querySelector(".d-close").click();

  $('#tiers button[data-tier="radio"]').click();
  await nap(600);
  const radioRows = $$("#list li").map(li => ev(li.dataset.key));
  out.radio_list = [radioRows.length > 0, radioRows.every(e => e && isRadio(e))];
  out.radio_bar = $$("#rail .pin").length;

  // Twelve more pinned, made up: more than the two sides hold.
  const first = picture.events.find(e => e.key === pins[0]);
  for (let i = 0; i < 12; i++) {
    picture.events.push(Object.assign({}, first, { key: "test:pin" + i, title: "Made-up warning " + i, severity: 3,
                                                    time: picture.time - i * 60 }));
  }
  const total = pins.length + 12;
  PIN.sig = ""; drawPins();
  const one = $$("#rail .pin").length, more = $("#rail .more");
  out.overflow = [one, more ? more.textContent : null];
  const h1 = Math.round(r($("#rail")).height);
  more.click();
  await nap(300);
  out.expanded = [$$("#rail .pin").length, Math.round(r($("#rail")).height) > h1,
                  $("#rail .more") ? $("#rail .more").textContent : null, total];
  $("#rail .more").click();
  await nap(300);
  out.collapsed = [$$("#rail .pin").length === one, Math.round(r($("#rail")).height) === h1];
  resolve(JSON.stringify(out));
})
"""

NARROW = """
new Promise(async resolve => {
""" + WAIT + """
  const n = picture.events.filter(e => e.pinned).length;
  const rows = $$("#list li").map(li => ev(li.dataset.key));
  resolve(JSON.stringify({ bar: !$("#rail").hidden, cards: $$("#rail .pin").length, pinned: n,
                           top: rows.slice(0, n).every(e => e && e.pinned) }));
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
        w = json.loads(_browser.evaluate(base, WIDE, width=1920, height=1080) or "{}")
        check("the demo has three pinned", w.get("pinned"), 3)
        check("wide, P25 meters alone: the warnings either side of the meters",
              (w.get("rail"), w.get("flank"), w.get("beside")), (True, True, [True, True]))
        check("  worst first, the worst two at the top of either side",
              w.get("sides"), w.get("want_sides"))
        check("  the control channel still the middle of the bar", w.get("cc_middle"), True)
        h = w.get("height") or [0, 1]
        check("  the bar no taller than the meters made it", (h[0] <= h[1] + 2, h), (True, h))
        card = w.get("card_text") or ["", "", False]
        check("  a card gives the title, severity, distance and age, and the summary",
              (card[0], "SEVERE" in card[1].upper(), " mi " in card[1], " ago" in card[1], card[2]),
              ("Flood Warning", True, True, True, True))
        check("  the list holds none of them, and its top is the newest of the rest",
              (w.get("list_pinned"), w.get("list_top_newest")), (0, True))
        check("  the map ends where the bar begins", w.get("map_above_bar"), True)
        check("  a card touched is chosen and marked, its detail card open, and no popup", w.get("chose"),
              [True, True, True, False])
        check("  Radio: the list is the radio alone, the bar still showing the pinned",
              (w.get("radio_list"), w.get("radio_bar")), ([True, True], 3))
        check("  more than two a side: three cards and \"+12 more\"", w.get("overflow"), [3, "+12 more"])
        check("  touched, the bar grows to show them all, and offers Fewer", w.get("expanded"),
              [15, True, "Fewer", 15])
        check("  Fewer puts it back", w.get("collapsed"), [True, True])
        check("the demo's own meters leave too little either side: the warnings above them, left to right",
              w.get("above"), [True, True, True])

        n = json.loads(_browser.evaluate(base, NARROW, width=1280, height=800) or "{}")
        check("narrow: no warnings in a bar, and the pinned at the top of the list",
              (n.get("cards"), n.get("pinned"), n.get("top")), (0, 3, True))
    finally:
        server.terminate()
        server.wait(timeout=20)

finish()
