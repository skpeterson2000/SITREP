"""The page, in a real browser: what the list, the tabs, the map and the
crawl show, on the demo's saved feeds and its made-up radio.

Proves, by clicking each tab as a person would (Scott, 2026-12-08):

- A ring's tab takes in the nearer rings: Regional is everything within
  the Regional ring, Local's events included, on the map it frames and in
  the list, and its count is what it shows. Each tab held only its own
  band, and the station's own Special Weather Statement was missing from
  the Regional map that showed its counties.
- The radio's entries stay in the list on every tab, so choosing Global or
  National to look farther out never hides what is on the air round the
  station.
- The Radio tab is the radio and the immediately pertinent warnings - those
  pinned - in the list and on the map, and its count is what it shows.
- Pinned events are at the top of the list, above radio traffic that is
  newer: the demo's two Flood Warnings for counties near Des Moines, severe
  and local, and the road closure entered by hand, moderate, a hazard.
- The crawl runs in the server's order, nearest ring first, and the page
  draws it so.
- An alert placed by county (minor and up) is shaded over its counties, from the Census
  outlines shipped with SITREP, and a storm-based warning over its own
  polygon: every one within the Regional ring (the NWS frost advisories
  round Arkansas, Regional, and the Iowa flood warnings' boxes, Local),
  none farther out, until one is selected; and each covers the place the
  alert's dot is. An info alert is not shaded: the demo's RAVEN hears
  only its weekly test in the first minutes, and Polk County stays clear.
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
  const RING = ["local", "regional", "national", "global"];
  const within = (e, t) => RING.indexOf(e.tier) <= RING.indexOf(t);
  const out = {tabs: {}};
  for (const t of ["global", "national", "regional", "local", "radio", "all"]) {
    const b = document.querySelector('#tiers button[data-tier="' + t + '"]');
    b.click(); await nap(400);
    const rows = [...document.querySelectorAll("#list li")].map(li => ev(li.dataset.key)).filter(Boolean);
    out.tabs[t] = {
      hidden: b.hidden, count: +b.querySelector("b").textContent, rows: rows.length,
      radio_rows: rows.filter(radio).length,
      other_tiers: [...new Set(rows.filter(e => !radio(e)).map(e => e.tier))].sort(),
      other_unpinned: rows.filter(e => !radio(e) && !e.pinned).length,
      within: picture.events.filter(e => within(e, t)).length,
      within_radio: picture.events.filter(e => within(e, t) && radio(e)).length,
      markers: [...new Set([...markers.keys()].map(ev).filter(Boolean).map(e => radio(e) ? "radio" : e.tier))].sort(),
      first: rows.slice(0, 3).map(e => [e.title, !!e.pinned, radio(e)]),
    };
  }
  out.all_events = picture.events.length;

  // The counties, on the Regional tab.
  document.querySelector('#tiers button[data-tier="regional"]').click();
  for (let i = 0; i < 40 && !areas.size; i++) await nap();
  const byCounty = picture.events.filter(e => e.counties && e.counties.length);
  const withArea = picture.events.filter(e => (e.counties && e.counties.length) || (e.shape && e.shape.length));
  out.areas_want = withArea.filter(e => e.severity >= 1 && (e.tier === "local" || e.tier === "regional")).map(e => e.key).sort();
  out.info_areas = withArea.filter(e => e.severity === 0 && (e.tier === "local" || e.tier === "regional"))
    .map(e => [e.title, areas.has(e.key)]);
  out.areas_drawn = [...areas.keys()].sort();
  out.areas_pane = [...areas.values()].every(p => p.options.pane === "areas" && map.hasLayer(p));
  out.areas_sources = [...new Set([...areas.keys()].map(k => ev(k).source + ":" + ev(k).tier))].sort();
  out.area_holds_dot = [...areas.entries()].filter(([k, p]) => ev(k).lat !== null)
    .map(([k, p]) => p.getBounds().contains([ev(k).lat, ev(k).lon]));
  out.area_rings = [...areas.entries()].filter(([k, p]) => ev(k).counties.length)
    .map(([k, p]) => [ev(k).counties.length, p.getLatLngs().length]);
  out.boxes = [...areas.keys()].map(ev).filter(e => e.shape.length).map(e => e.source + ":" + e.tier + ":" + e.title).sort();
  const farBox = picture.events.find(e => e.shape && e.shape.length && (e.tier === "national" || e.tier === "global"));
  const far = byCounty.find(e => e.tier === "national" || e.tier === "global");
  out.far_title = far ? far.title : null;
  document.querySelector('#tiers button[data-tier="all"]').click(); await nap(400);
  out.far_before = far ? areas.has(far.key) : null;
  if (far) { select(far.key, false); await nap(400); }
  out.far_selected = far ? areas.has(far.key) : null;
  if (far) { select(null, false); await nap(400); }
  out.far_after = far ? areas.has(far.key) : null;
  out.farbox_before = farBox ? areas.has(farBox.key) : null;
  if (farBox) { select(farBox.key, false); await nap(400); }
  out.farbox_selected = farBox ? areas.has(farBox.key) : null;
  if (farBox) { select(null, false); await nap(400); }
  out.county_file = performance.getEntriesByType("resource").filter(e => e.name.endsWith("/maps/county-areas.json")).length;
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

        g, n, rg, lo = (tabs.get(t) or {} for t in ("global", "national", "regional", "local"))
        check("Global: every event, the nearer rings' included", (g.get("rows"), g.get("count")),
              (got.get("all_events"), got.get("all_events")))
        check("National: everything within its ring, Local and Regional too",
              (n.get("other_tiers"), n.get("rows"), n.get("count")),
              (["local", "national", "regional"], n.get("within", 0) + got.get("radio_total", 0) - n.get("within_radio", 0),
               n.get("within")))
        check("Regional: Local's events and its own, in the list and on the map it frames",
              (rg.get("other_tiers"), [t for t in rg.get("markers") or [] if t != "radio"], rg.get("count")),
              (["local", "regional"], ["local", "regional"], rg.get("within")))
        check("  and every radio entry in its list", rg.get("radio_rows"), got.get("radio_total"))
        check("Local: its own ring alone, and every radio entry",
              (lo.get("other_tiers"), lo.get("radio_rows")), (["local"], got.get("radio_total")))
        check("  the count runs outward: Local, Regional, National, Global",
              lo.get("count", 0) <= rg.get("count", 0) <= n.get("count", 0) <= g.get("count", 0) and lo.get("count", 0) > 0,
              True)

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
        check("counties or polygon shaded for every alert with an area within the Regional ring",
              (got.get("areas_drawn"), bool(got.get("areas_want"))), (got.get("areas_want"), True))
        check("  the NWS frost advisories (Regional) and flood warnings (Local), and nothing else",
              got.get("areas_sources"), ["nws:local", "nws:regional"])
        check("  but not an info alert: NOAA Weather Radio's weekly test leaves Polk County clear",
              got.get("info_areas"), [["Required Weekly Test", False]])
        check("  the Iowa flood warnings drawn as their own boxes",
              got.get("boxes"), ["nws:local:Flood Warning", "nws:local:Flood Warning"])
        check("  under the dots, in their own pane", got.get("areas_pane"), True)
        check("  each covers the place its dot is",
              bool(got.get("area_holds_dot")) and all(got.get("area_holds_dot")), True)
        check("  a county's outline for each county named",
              all(names == rings for names, rings in got.get("area_rings") or [[1, 0]]), True)
        check("  the outlines fetched once, from the unit", got.get("county_file"), 1)
        check("an alert by county farther out: not shaded, shaded while selected, then not",
              (bool(got.get("far_title")), got.get("far_before"), got.get("far_selected"), got.get("far_after")),
              (True, False, True, False))
        check("a storm-based warning farther out: drawn only while selected",
              (got.get("farbox_before"), got.get("farbox_selected")), (False, True))
        check("nothing asked of anywhere but the unit, by the page", got.get("away"), [])
    finally:
        server.terminate()
        server.wait(timeout=10)

finish()
