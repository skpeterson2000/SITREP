"""The page, in a real browser: what the list, the tabs, the map and the
crawl show, on the demo's saved feeds and its made-up radio.

Proves, by clicking each tab as a person would (Scott, 2026-12-08):

- The radio's entries stay in the list on every tab, so choosing Global or
  National to look farther out never hides what is on the air round the
  station; the map still frames the tab's own ring, with no radio on it,
  and each ring's count is its own events.
- The Radio tab is the radio and the immediately pertinent warnings - those
  pinned - in the list and on the map, and its count is what it shows.
- Pinned events are at the top of the list, above radio traffic that is
  newer: the demo's two Flood Warnings for counties near Des Moines, severe
  and local, and the road closure entered by hand, moderate, a hazard.
- The crawl runs in the server's order, nearest ring first, and the page
  draws it so.
- The page asks nothing of anywhere but the unit.

It fails, rather than skips, when no Chromium or Chrome is on the machine:
a page check that quietly does not run is a page nobody checked.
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
RADIO = ("op25", "ghost", "raven")

LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  for (let i = 0; i < 60 && !(picture && document.querySelectorAll("#list li").length && markers.size); i++) await nap();
  const radio = e => %(radio)s.includes(e.source);
  const ev = key => picture.events.find(e => e.key === key);
  const out = {tabs: {}};
  for (const t of ["global", "national", "local", "radio", "all"]) {
    const b = document.querySelector('#tiers button[data-tier="' + t + '"]');
    b.click(); await nap(400);
    const rows = [...document.querySelectorAll("#list li")].map(li => ev(li.dataset.key)).filter(Boolean);
    out.tabs[t] = {
      hidden: b.hidden, count: +b.querySelector("b").textContent, rows: rows.length,
      radio_rows: rows.filter(radio).length,
      other_tiers: [...new Set(rows.filter(e => !radio(e)).map(e => e.tier))].sort(),
      other_unpinned: rows.filter(e => !radio(e) && !e.pinned).length,
      own: picture.events.filter(e => e.tier === t).length,
      markers: [...markers.keys()].map(ev).filter(Boolean).map(e => radio(e) ? "radio" : e.tier),
      first: rows.slice(0, 3).map(e => [e.title, !!e.pinned, radio(e)]),
    };
  }
  out.radio_total = picture.events.filter(radio).length;
  out.pinned_total = picture.events.filter(e => e.pinned && !radio(e)).length;
  out.newest_radio_newer_than_pins = Math.max(...picture.events.filter(radio).map(e => e.time)) >
                                      Math.max(...picture.events.filter(e => e.pinned).map(e => e.time));
  out.crawl_server = picture.crawl.slice(0, 4).map(k => ev(k).title);
  out.crawl_tiers = picture.crawl.slice(0, 6).map(k => ev(k).tier);
  out.crawl_page = document.getElementById("crawl").innerText;
  out.away = performance.getEntriesByType("resource").map(e => e.name).filter(u => !u.startsWith(location.origin));
  resolve(JSON.stringify(out));
})
""" % {"radio": json.dumps(list(RADIO))}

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
        got = json.loads(_browser.evaluate(base, LOOK) or "{}")
        tabs = got.get("tabs") or {}
        g, n, r, a = (tabs.get(t) or {} for t in ("global", "national", "radio", "all"))
        check("the demo has radio, and the Radio tab shows", (got.get("radio_total", 0) > 0, r.get("hidden")), (True, False))

        check("Global: its own ring's events, and every radio entry too",
              (g.get("other_tiers"), g.get("radio_rows"), g.get("rows")),
              (["global"], got.get("radio_total"), g.get("own", 0) + got.get("radio_total", 0)))
        check("  the map frames Global alone, no radio on it", (set(g.get("markers") or []), bool(g.get("markers"))),
              ({"global"}, True))
        check("  its count is its own ring's events", g.get("count"), g.get("own"))
        check("National: its own ring, and every radio entry", (n.get("other_tiers"), n.get("radio_rows")),
              (["national"], got.get("radio_total")))
        check("  the map frames National alone", set(n.get("markers") or []), {"national"})

        check("Radio: the radio and the pinned warnings, nothing else",
              (r.get("radio_rows"), r.get("other_unpinned"), r.get("rows")),
              (got.get("radio_total"), 0, got.get("radio_total", 0) + got.get("pinned_total", 0)))
        check("  the pinned warnings are the Iowa flood warnings and the road closed",
              sorted(t for t, pin, radio in r.get("first") or [] if pin),
              ["Flood Warning", "Flood Warning", "Road closed: Tree down across both lanes"])
        check("  on its map too: the radio placed and the warnings", set(r.get("markers") or []) <= {"radio", "local"}, True)
        check("  its count is what it shows", r.get("count"), r.get("rows"))

        check("All: pinned first, above radio traffic newer than them",
              (got.get("newest_radio_newer_than_pins"), [pin for _, pin, _ in a.get("first") or []]), (True, [True, True, True]))

        check("the crawl: the server's order, nearest ring first",
              (got.get("crawl_tiers") or [])[:3], ["local", "local", "local"])
        page = got.get("crawl_page") or ""
        firsts = got.get("crawl_server") or []
        check("  and the page draws it in that order",
              bool(firsts) and all(page.find(firsts[i]) <= page.find(firsts[i + 1]) for i in range(len(firsts) - 1))
              and page.find(firsts[0]) >= 0, True)
        check("nothing asked of anywhere but the unit, by the page", got.get("away"), [])
    finally:
        server.terminate()
        server.wait(timeout=10)

finish()
