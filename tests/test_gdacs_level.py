"""GDACS's alert level is the color of the title, not a word in it.

GDACS begins each of its titles with its alert level: "Green earthquake
(Magnitude 6M ...) in Argentina". In the feed panel that read "Green ...
Green ... Green" down the column. Scott, 2026-12-30: "The currently
selected tab starts each report with the word Green - as though that
means something to the reader. I think we intended that to be a color
representation", and, of how: "recoloring the font to reflect the alert
level". Proves, in a real browser, from GDACS's own saved feed:

- No entry of the Disasters panel or of the list begins with the level's
  word.
- Each title's letters are in the level's color instead, and the title
  says the level in words to a pointer.
- An event of another source keeps the page's own color and says nothing.
"""

import json
import pathlib
import threading
import types

from _check import check, finish

import _browser
from sitrep import config, demo, server
from sitrep.events import Event, Store
from sitrep.sources import rss

NOW = 1_800_000_000.0
feed = (pathlib.Path(demo.__file__).parent / "demo_data" / "gdacs.xml")
if not feed.exists():
    feed = next(pathlib.Path(demo.__file__).parent.rglob("gdacs.xml"))
events = rss.parse_gdacs(feed.read_bytes())[:6]
for e in events:
    e.time, e.expires = NOW - 600, NOW + 86400      # the saved feed is from 2026: make them current
# One is given red's color to prove a second level; its severity is left
# alone, because a severe disaster leaves the list for the pinned row.
events[0].color = rss.GDACS_COLOR["red"]

store = Store(station=demo.STATION, max_age_hours=48)
store.replace("gdacs", events, NOW)
store.replace("usgs", [Event(id="1", source="usgs", kind="quake", title="M 3.1 - 5 km N of Ames, Iowa",
                             time=NOW - 600, severity=1, points=[(42.08, -93.62)], place="")], NOW)


def source(name, label):
    return types.SimpleNamespace(name=name, label=label, group="",
                                 status=lambda now: {"name": name, "label": label, "group": None,
                                                     "state": "live", "events": 0, "error": None})


port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [source("gdacs", "Disasters"), source("usgs", "Quakes")],
                            config.load(None), clock=lambda: NOW, demo=True)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

PAGE = """(async () => {
  const until = async (what) => { for (let i = 0; i < 100 && !what(); i++) await new Promise(r => setTimeout(r, 50)); };
  await until(() => typeof picture !== "undefined" && picture && document.querySelectorAll("#sources .src").length);
  [...document.querySelectorAll("#sources .src")].find(c => c.textContent.startsWith("Disasters")).click();
  await until(() => document.querySelectorAll("#news-col li").length >= 6);
  const out = {};
  out.list = [...document.querySelectorAll("ol:not(#news-col) li .title")].map(t =>
    [t.textContent.trim(), t.style.color, t.title]);
  out.panel = [...document.querySelectorAll("#news-col li .nc-title")].map(t => {
    const s = t.querySelector(".nc-level");
    return [t.textContent.trim(), s ? getComputedStyle(s).color : "", s ? s.title : "", s ? s.textContent : ""];
  });
  localStorage.removeItem("sitrep-feedpanel");
  return JSON.stringify(out);
})()"""

GREEN, RED = "rgb(63, 185, 80)", "rgb(239, 68, 68)"
SAY = "GDACS alert level: %s, its estimate of the harm"
WORDS = ("green ", "orange ", "red ")
if _browser.available():
    got = json.loads(_browser.evaluate("http://127.0.0.1:%d/" % port, PAGE, width=1920, height=1080) or "{}")
    panel, rows = got.get("panel", []), got.get("list", [])
    check("the Disasters panel lists GDACS's events", len(panel), 6)
    check("none of them begins with the alert level's word", [r[0] for r in panel if r[0].lower().startswith(WORDS)], [])
    check("each title's letters are in its level's color: one red, the rest green",
          sorted(r[1] for r in panel), [RED] + [GREEN] * 5)
    check("and the title says the level in words to a pointer",
          sorted({r[2] for r in panel}), [SAY % "Green", SAY % "Red"])
    check("what is colored is the title itself, whole", all(r[3] and r[3] in r[0] for r in panel), True)
    gd = [r for r in rows if r[1]]
    check("the list shows the same six in their colors, saying the level",
          (sorted(r[1] for r in gd), sorted({r[2] for r in gd})), ([RED] + [GREEN] * 5, [SAY % "Green", SAY % "Red"]))
    check("no title in the list begins with the word either", [r[0] for r in rows if r[0].lower().startswith(WORDS)], [])
    check("the quake keeps the page's own color and says nothing",
          [r for r in rows if not r[1]], [["M 3.1 - 5 km N of Ames, Iowa", "", ""]])
else:
    check("a browser to test with (chromium or google-chrome on PATH)", False, True)

finish()
