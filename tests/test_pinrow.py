"""The pinned warnings have a row of their own under the map on a wide screen.

Scott, 2026-12-12: "it might be useful to move the pinned warnings down
there to help the feed stay clean and clear of clutter." The pinned last
for hours, and the list is what just happened: on the demo the three of
them held the top half of the panel above the first radio call. Proves,
in a real browser on the demo:

- At 1920 by 1080 (a kiosk) the bar under the map holds a row of cards
  above the meters, one for each pinned event, worst first, and the list
  holds none of them: its top is the newest of the rest.
- Each card gives the title, the severity, the distance, the age and the
  source, and the NWS's line on what it is about where there is one.
- Touching a card is touching the entry: it is chosen, on the map with
  its popup open, and the card shows it.
- On the Radio tab the list is the radio alone, and the row still shows
  the pinned.
- Too many to fit in one row: the last card is "+N more", and touched,
  the row wraps to show them all, until "Fewer". (Made-up pinned events
  are slipped into the page's picture.)
- The map ends where the bar begins.
- At 1280 by 800 (a laptop: no bar) there is no row, and the pinned are
  at the top of the list, as before.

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
  await nap(800);
  const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const ev = key => picture.events.find(e => e.key === key);
"""

WIDE = """
new Promise(async resolve => {
""" + WAIT + """
  const out = {};
  const pins = picture.events.filter(e => e.pinned);
  out.pinned = pins.map(e => e.key).sort();
  out.rail = !$("#rail").hidden;
  out.row = !$("#pinrow").hidden;
  out.row_first = $("#rail").firstElementChild === $("#pinrow");
  const cards = $$("#pinrow .pin");
  out.cards = cards.map(c => c.dataset.key).sort();
  out.sevs = cards.map(c => ev(c.dataset.key).severity);
  out.worst_first = out.sevs.every((s, i) => i === 0 || out.sevs[i - 1] >= s);
  const flood = cards.find(c => ev(c.dataset.key).summary);
  out.card_text = flood ? [flood.querySelector(".title").textContent, flood.querySelector(".meta").textContent,
                           flood.querySelector(".gist").textContent === ev(flood.dataset.key).summary] : null;
  const rows = $$("#list li").map(li => ev(li.dataset.key));
  out.list_pinned = rows.filter(e => e && e.pinned).length;
  const rest = picture.events.filter(e => !e.pinned && listed(e));
  out.list_top_newest = rows[0] && rows[0].time === Math.max(...rest.map(e => e.time));
  const mapBox = $("#map").getBoundingClientRect(), railBox = $("#rail").getBoundingClientRect();
  out.map_above_bar = Math.round(mapBox.bottom) <= Math.round(railBox.top) + 1;

  const card = cards[cards.length - 1];
  card.click();
  await nap(1500);
  out.chose = [selected === card.dataset.key, card.classList.contains("sel"),
               !!document.querySelector(".leaflet-popup")];

  $('#tiers button[data-tier="radio"]').click();
  await nap(600);
  const radioRows = $$("#list li").map(li => ev(li.dataset.key));
  out.radio_list = [radioRows.length > 0, radioRows.every(e => e && isRadio(e))];
  out.radio_row = $$("#pinrow .pin").length;

  // Twelve more pinned, made up: more than one row holds.
  const made = [];
  for (let i = 0; i < 12; i++) {
    made.push(Object.assign({}, pins[0], { key: "test:pin" + i, title: "Made-up warning " + i, severity: 3,
                             time: picture.time - i * 60 }));
  }
  picture.events.push(...made);
  PIN.sig = "";
  drawPins();
  const one = $$("#pinrow .pin").length, more = $("#pinrow .more");
  out.overflow = [one < made.length + pins.length, more ? more.textContent : null,
                  one + Number((more ? more.textContent : "").replace(/\\D/g, "")) === made.length + pins.length];
  const h1 = $("#pinrow").offsetHeight;
  more.click();
  await nap(300);
  out.expanded = [$$("#pinrow .pin").length, $("#pinrow").offsetHeight > h1,
                  $("#pinrow .more") ? $("#pinrow .more").textContent : null];
  $("#pinrow .more").click();
  await nap(300);
  out.collapsed = [$$("#pinrow .pin").length === one, $("#pinrow").offsetHeight === h1];
  resolve(JSON.stringify(out));
})
"""

NARROW = """
new Promise(async resolve => {
""" + WAIT + """
  const n = picture.events.filter(e => e.pinned).length;
  const rows = $$("#list li").map(li => ev(li.dataset.key));
  resolve(JSON.stringify({ row: !$("#pinrow").hidden, cards: $$("#pinrow .pin").length, pinned: n,
                           top: rows.slice(0, n).every(e => e && e.pinned) }));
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
        w = json.loads(_browser.evaluate(base, WIDE, width=1920, height=1080) or "{}")
        check("wide: the bar holds the pinned row, above the meters",
              (w.get("rail"), w.get("row"), w.get("row_first")), (True, True, True))
        check("  a card for each pinned event, the demo's three", (w.get("cards"), len(w.get("pinned") or [])),
              (w.get("pinned"), 3))
        check("  worst first", w.get("worst_first"), True)
        card = w.get("card_text") or ["", "", False]
        check("  a card gives the title, severity, distance, age and source, and the summary",
              (card[0], "SEVERE" in card[1].upper(), " mi " in card[1], " ago" in card[1], "nws" in card[1], card[2]),
              ("Flood Warning", True, True, True, True, True))
        check("  the list holds none of them, and its top is the newest of the rest",
              (w.get("list_pinned"), w.get("list_top_newest")), (0, True))
        check("  the map ends where the bar begins", w.get("map_above_bar"), True)
        check("  a card touched is chosen, its popup open, the card marked", w.get("chose"), [True, True, True])
        check("  Radio: the list is the radio alone, the row still there",
              (w.get("radio_list"), w.get("radio_row")), ([True, True], 3))
        ov = w.get("overflow") or [False, None, False]
        check("  too many for a row: the last card says how many more",
              (ov[0], (ov[1] or "").endswith(" more"), ov[2]), (True, True, True))
        ex = w.get("expanded") or [0, False, None]
        check("  touched, the row shows them all, wrapped, and offers Fewer", ex, [15, True, "Fewer"])
        check("  Fewer puts it back to one row", w.get("collapsed"), [True, True])

        n = json.loads(_browser.evaluate(base, NARROW, width=1280, height=800) or "{}")
        check("narrow: no row, and the pinned at the top of the list",
              (n.get("row"), n.get("cards"), n.get("pinned"), n.get("top")), (False, 0, 3, True))
    finally:
        server.terminate()
        server.wait(timeout=20)

finish()
