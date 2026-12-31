"""The feed panel: the chips are buttons, and the panel left of the map
shows the feed whose chip was pressed.

The column left of the map was the news' alone. Scott, 2026-12-30: "I'd
like it to dynamically display the selected field - as selected from the
monitoring ellipses (they can become buttons), so if a user selects
Quakes ... the feed would show the user an information panel pertaining
specifically to those, and the feed would follow the selection", the
chosen chip "highlighted in an active feed color", the panel carrying "a
label informing readers at a glance which feed they're viewing", and "a
control in the upper right corner of the feed panel to select between
automatically collapsing (after a period of inactivity in the feed,
denoting all's quiet) and remaining on the screen. The map would fill the
space abandoned by the collapsing side panel." Proves, in a real browser:

- A display nobody has touched shows the news, its chip lit, as before.
- A chip pressed lights in its kind's color and no other chip is lit; the
  panel's tag names the feed in the same color and lists that feed's
  events, newest first, with how far and how old; weather is nearest
  first instead (Scott, 2026-12-31: a country's alerts newest first put
  the Aleutians above slick roads 33 miles away). A chip that stands for
  several sources lists them all.
- An entry pressed is shown on the map as its own entry in the list is.
- A feed with nothing in it says all is quiet, and the panel stays.
- The control at the panel's upper right says "Stays open" and, pressed,
  "Hides when quiet". Then a feed quiet and untouched for ten minutes is
  put away, the map takes the panel's room, and the chip stays lit,
  ringed with dashes. Something new in the feed brings the panel back,
  and so does the chip.
- The lit chip of an open panel, pressed, puts it away by hand; pressed
  again, brings it back.
- The choice of feed and of staying or hiding is kept by the display.
- ?feed= and ?feedhide= set a display from its address.
- On a screen too narrow for the panel, the line along the bottom
  follows the chosen feed and names it.

The events are made up, about Iowa towns that are nobody's.
"""

import json
import threading
import types

from _check import check, finish

import _browser
from sitrep import config, demo, server
from sitrep.events import Event, Store

NOW = 1_800_000_000.0
DSM = demo.STATION
SOURCES = [("usgs", "Quakes", ""), ("nws", "NWS", "weather"), ("nhc", "Hurricanes", "weather"),
           ("swpc", "Space wx", ""), ("kaaa", "KAAA 5", "news"), ("kbbb", "KBBB", "news")]


def source(name, label, group):
    return types.SimpleNamespace(name=name, label=label, group=group,
                                 status=lambda now: {"name": name, "label": label, "group": group or None,
                                                     "state": "live", "events": 0, "error": None})


store = Store(station=DSM, max_age_hours=48)
for name, _, _ in SOURCES:
    store.replace(name, [], NOW - 7200)             # a first, empty set: what follows is an arrival
OLD = NOW - 900                                     # arrived 15 minutes ago: quiet since


def ev(source, eid, title, age_min, pos=None, severity=1, kind="quake"):
    return Event(id=eid, source=source, kind=kind, title=title, time=NOW - 60 * age_min, severity=severity,
                 points=[pos] if pos else [], place="")


store.replace("usgs", [ev("usgs", "1", "M 3.1 - 5 km N of Ames, Iowa", 40, (42.08, -93.62)),
                       ev("usgs", "2", "M 4.4 - near Boone, Iowa", 20, (42.06, -93.88), severity=2)], OLD)
store.replace("nws", [ev("nws", "1", "Winter Storm Warning", 30, (41.60, -93.60), 3, "alert")], OLD)
# The hurricane is the newer and the farther: weather is listed nearest first.
store.replace("nhc", [ev("nhc", "1", "Hurricane Demo", 10, (25.0, -80.0), 3, "storm")], OLD)
store.replace("kaaa", [ev("kaaa", "1", "Semi rollover closes Interstate 35", 25, None, 0, "news")], OLD)
store.replace("kbbb", [ev("kbbb", "1", "Barn fire near Nevada, no one hurt", 50, None, 0, "news")], OLD)

port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [source(*s) for s in SOURCES], config.load(None),
                            clock=lambda: NOW, demo=True)
handler = httpd.RequestHandlerClass
plain_get = handler.do_GET


def do_GET(self):
    if self.path.endswith("test/quake"):
        store.replace("usgs", [ev("usgs", "1", "M 3.1 - 5 km N of Ames, Iowa", 40, (42.08, -93.62)),
                               ev("usgs", "2", "M 4.4 - near Boone, Iowa", 20, (42.06, -93.88), severity=2),
                               ev("usgs", "3", "M 2.9 - near Nevada, Iowa", 0, (42.02, -93.45))], NOW)
        return self._json({"ok": True})
    return plain_get(self)


handler.do_GET = do_GET
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d/" % port

LIB = """
  const until = async (what) => { for (let i = 0; i < 100 && !what(); i++) await new Promise(r => setTimeout(r, 50)); };
  const chip = (name) => [...document.querySelectorAll("#sources .src")].find(c => c.textContent.startsWith(name));
  const lit = () => [...document.querySelectorAll("#sources .src.on")].map(c => c.textContent);
  const col = document.getElementById("newscol");
  const panel = () => ({ open: !col.hidden, tag: col.querySelector(".nl-tag").textContent,
                         n: col.querySelector(".nc-n").textContent,
                         color: col.style.getPropertyValue("--feed"),
                         rows: [...document.querySelectorAll("#news-col li")].map(li => [
                           li.querySelector(".nc-src").firstChild.textContent, li.querySelector(".nc-title").textContent]) });
  const mapLeft = () => Math.round(document.getElementById("map").getBoundingClientRect().left);
  await until(() => typeof picture !== "undefined" && picture && document.querySelectorAll("#sources .src").length);
"""

PAGE = "(async () => {" + LIB + """
  const out = {};
  localStorage.removeItem("sitrep-feedpanel");
  await until(() => !col.hidden);
  out.start = [lit(), panel().tag, panel().n, document.getElementById("feed-auto").textContent, mapLeft()];
  chip("Quakes").click();
  out.quakes = [lit(), chip("Quakes").getAttribute("aria-pressed"), chip("Quakes").style.getPropertyValue("--feed"), panel()];
  document.querySelector("#news-col li").click();
  out.pressed = selected;
  chip("Weather").click();
  out.weather = [lit(), panel().tag, panel().rows.map(r => r[1])];
  chip("Space wx").click();
  out.empty = [panel().open, panel().tag, panel().n, document.getElementById("feed-say").textContent,
               document.getElementById("feed-say").hidden];
  chip("Quakes").click();
  const auto = document.getElementById("feed-auto");
  auto.click();
  out.auto = [auto.textContent, auto.getAttribute("aria-pressed"), panel().open];
  feedp.touched = Date.now() - 11 * 60 * 1000;      // ten minutes and more with no touch; the quakes arrived 15 ago
  drawNews();
  out.hidden = [panel().open, mapLeft(), lit(), chip("Quakes").classList.contains("quiet")];
  await fetch("test/quake");
  await poll();
  out.back = [panel().open, panel().rows.length, mapLeft(), chip("Quakes").classList.contains("quiet")];
  chip("Quakes").click();
  out.byHand = [panel().open, lit(), mapLeft()];
  chip("Quakes").click();
  out.byHandBack = panel().open;
  out.kept = JSON.parse(localStorage.getItem("sitrep-feedpanel"));
  auto.click();
  out.stays = [auto.textContent, JSON.parse(localStorage.getItem("sitrep-feedpanel")).auto];
  localStorage.removeItem("sitrep-feedpanel");
  return JSON.stringify(out);
})()"""

ADDRESS = "(async () => {" + LIB + """
  await until(() => !col.hidden || !RAIL.matches);
  const b = document.getElementById("news-now");
  const out = { lit: lit(), wide: RAIL.matches, panel: RAIL.matches ? [panel().tag, document.getElementById("feed-auto").textContent] : null,
                line: [document.getElementById("newsline").hidden, b.querySelector(".nl-tag").textContent,
                       b.querySelector(".nl-title").textContent, b.querySelector(".nl-n").textContent] };
  localStorage.removeItem("sitrep-feedpanel");
  return JSON.stringify(out);
})()"""

ORANGE, BLUE = "#fb923c", "#38bdf8"
if _browser.available():
    got = json.loads(_browser.evaluate(base, PAGE, width=1920, height=1080) or "{}")
    check("a display nobody has touched shows the news, its chip lit, the panel staying open beside the map",
          got.get("start"), [["News 2"], "NEWS", "2 headlines", "Stays open", 400])
    q = got.get("quakes") or [None] * 4
    check("Quakes pressed: its chip alone is lit, in the color of its kind", q[:3], [["Quakes"], "true", ORANGE])
    check("  the panel names the feed in that color, and lists its events newest first with how far",
          q[3], {"open": True, "tag": "QUAKES", "n": "2 events", "color": ORANGE,
                 "rows": [["35 mi NNW", "M 4.4 - near Boone, Iowa"], ["34 mi N", "M 3.1 - 5 km N of Ames, Iowa"]]})
    check("an entry pressed is shown on the map as its own entry in the list is", got.get("pressed"), "usgs:2")
    check("a chip for several sources lists them all, and weather nearest first, not newest", got.get("weather"),
          [["Weather 2"], "WEATHER", ["Winter Storm Warning", "Hurricane Demo"]])
    check("a feed with nothing in it says all is quiet, and the panel stays",
          got.get("empty"), [True, "SPACE WX", "0 events", "All quiet: nothing from Space wx right now.", False])
    check("the control, pressed, says the panel hides when quiet; it is still open while the feed was just touched",
          got.get("auto"), ["Hides when quiet", "true", True])
    check("quiet and untouched for ten minutes: the panel is put away, the map takes its room, the chip stays lit and ringed",
          got.get("hidden"), [False, 0, ["Quakes"], True])
    check("something new in the feed brings it back", got.get("back"), [True, 3, 400, False])
    check("the lit chip of an open panel, pressed, puts it away by hand", got.get("byHand"), [False, ["Quakes"], 0])
    check("  and pressed again, brings it back", got.get("byHandBack"), True)
    check("the display keeps the feed chosen and the choice to hide", got.get("kept"),
          {"sel": "usgs", "auto": True, "shut": False})
    check("the control pressed again: it stays open, and that is kept", got.get("stays"), ["Stays open", False])
    wide = json.loads(_browser.evaluate(base + "?feed=weather&feedhide=auto", ADDRESS, width=1920, height=1080) or "{}")
    check("a display set from its address opens on that feed, hiding when quiet",
          (wide.get("lit"), wide.get("panel")), (["Weather 2"], ["WEATHER", "Hides when quiet"]))
    narrow = json.loads(_browser.evaluate(base + "?feed=quakes", ADDRESS, width=1024, height=600) or "{}")
    check("too narrow for the panel, the line along the bottom follows the chosen feed and names it",
          (narrow.get("wide"), narrow.get("lit"), narrow.get("line")),
          (False, ["Quakes"], [False, "QUAKES", "M 2.9 - near Nevada, Iowa", "1 of 3"]))     # the third arrived above
else:
    check("a browser to try the page in (chromium or chrome on PATH)", False, True)
handler.do_GET = plain_get
httpd.shutdown()
finish()
