"""The news: one headline a story, and what several stations carry first.

A station's feed kept to its breaking news still passes stories that are
not happening here. What a second newsroom also reports far more often
is. The watchman's report joined headlines that say the same thing and
counted the outlets; the display showed each station's headline by
itself. Scott, 2026-12-30, on bringing the rule to the display: "rank,
don't hide". Proves:

- Two headlines with half their words the same are one story; two that
  word a story quite differently are not joined, and neither are two
  different stories that share a word or two.
- A story is one row, its newest report (it was its first, until the
  updates were filed under it: tests/test_storytree.py), naming the
  other outlets that carry it in the order they did. The same outlet
  twice is one outlet, and two feeds under one label are one outlet.
- Stories two or more outlets carry come first, newest first, then the
  ones one outlet carries, newest first. No headline's story is left out.
- A story is new when any report of it is.
- What is not news is not touched, and with no news feeds nothing is.
- The picture the page is sent holds the news that way.
- On the page, in the column, the dialog and the line: the story several
  stations carry is on top and says how many reports and outlets it
  has, and one station's alone is dimmed. On a unit with a single news feed nothing is dimmed.

The headlines are made up, about Iowa towns that are nobody's.
"""

import json
import threading
import types

from _check import check, finish

import _browser
from sitrep import config, demo, server, stories
from sitrep.events import Event, Store

NOW = 1_800_000_000.0
LABELS = {"kaaa": "KAAA 5", "kbbb": "KBBB", "kccc": "KCCC 9", "kccc2": "KCCC 9"}


def row(source, eid, title, age_min, new=False):
    return {"key": source + ":" + eid, "source": source, "title": title, "time": NOW - 60 * age_min, "new": new}


check("the same story in nearly the same words", stories.same(stories.words("Missing Ames teen found safe"),
                                                              stories.words("Missing Ames teenager found safe")), True)
check("the same story worded quite differently is not joined by this rule (the looser one: test_storytree.py)",
      stories.same(stories.words("Ten fire departments respond to blaze in Nevada"),
                   stories.words("Central Iowa shop fire drains water tower after 10 departments respond")), False)
check("two stories that share a town and a word are two",
      stories.same(stories.words("Ames man injured in crash on Highway 30"),
                   stories.words("Ames council votes on Highway 30 bridge plan")), False)
check("a headline with no words to go by joins nothing", stories.same(stories.words("It is"), stories.words("It is")), False)

held = [
    row("kaaa", "1", "Missing Ames teen found safe", 120),
    row("kbbb", "1", "Missing Ames teenager found safe", 100, new=True),
    row("kaaa", "2", "Missing Ames teen is found safe", 90),             # the first outlet again
    row("kccc", "1", "Singer's house fire in Massachusetts", 10),
    row("kbbb", "2", "Squad car involved in crash in Boone", 30),
    row("kccc", "2", "Semi rollover closes Interstate 35 near Story City", 200),
    row("kccc2", "1", "Semi rollover closes Interstate 35 at Story City", 190),     # the same newsroom's other feed
    row("kaaa", "3", "Rollover of semi closes Interstate 35 near Story City", 180),
    {"key": "nws:1", "source": "nws", "title": "Winter Storm Warning", "time": NOW, "new": False},
]
got = stories.rank(held, LABELS)
check("a row a story, those several outlets carry first, newest first in each",
      [(r["key"], r["outlets"]) for r in got],
      [("kaaa:2", 2), ("kaaa:3", 2), ("kccc:1", 1), ("kbbb:2", 1)])
check("the newest report is the row, and it names the others in the order they carried it",
      [(r["title"], r["also"]) for r in got[:2]],
      [("Missing Ames teen is found safe", ["KBBB"]),
       ("Rollover of semi closes Interstate 35 near Story City", ["KCCC 9"])])
check("and every report of a story is under it, oldest first",
      [[x["key"] for x in r["reports"]] for r in got[:2]],
      [["kaaa:1", "kbbb:1", "kaaa:2"], ["kccc:2", "kccc2:1", "kaaa:3"]])
check("a story is new when any report of it is", [r["new"] for r in got], [True, False, False, False])
check("the rows given are not changed", ("also" in held[0], held[0]["new"]), (False, False))
check("what is not news is not in it", [r["key"] for r in got if r["source"] == "nws"], [])
check("with no news there is nothing", stories.rank(held[-1:], LABELS), [])


# --- the picture ---
def source(name, label, group="news"):
    return types.SimpleNamespace(name=name, label=label, group=group,
                                 status=lambda now, n=name, lb=label, g=group: {"name": n, "label": lb, "group": g,
                                                                               "state": "live"})


def serve(feeds):
    store = Store(station=demo.STATION)
    for name in feeds:
        store.replace(name, [], NOW - 7200)        # a first, empty set: what follows is news
    for name in feeds:
        store.replace(name, [Event(id=r["key"].split(":")[1], source=name, kind="news", title=r["title"],
                                   time=r["time"]) for r in held if r["source"] == name], NOW - 30)
    store.replace("nws", [Event(id="1", source="nws", kind="alert", title="Winter Storm Warning", time=NOW,
                                points=[demo.STATION])], NOW)
    port = _browser._free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), store, [source(n, LABELS[n]) for n in feeds], config.load(None),
                                clock=lambda: NOW, demo=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % port


httpd, base = serve(["kaaa", "kbbb", "kccc", "kccc2"])
pic = httpd.picture()
news = [e for e in pic["events"] if e["source"] in LABELS]
check("the picture's news is a row a story, with the outlets named",
      [(e["key"], e["also"]) for e in news],
      [("kaaa:2", ["KBBB"]), ("kaaa:3", ["KCCC 9"]), ("kccc:1", []), ("kbbb:2", [])])
check("and the alert beside it is as it was", [(e["key"], "also" in e) for e in pic["events"] if e["source"] == "nws"],
      [("nws:1", False)])

PAGE = """(async () => {
  const until = async (what) => { for (let i = 0; i < 100 && !what(); i++) await new Promise(r => setTimeout(r, 50)); };
  await until(() => typeof news !== "undefined" && news.items.length);
  const out = { wide: RAIL.matches };
  await until(() => document.querySelectorAll("#news-col li").length || !RAIL.matches);
  out.column = [...document.querySelectorAll("#news-col li")].map(li => [
    li.querySelector(".nc-src").firstChild.textContent, li.querySelector(".nc-title").lastChild.textContent
      === (li.querySelector(".nc-also") || {}).textContent ? li.querySelector(".nc-also").textContent.replace(/ · since .*/, "") : "",
    li.classList.contains("alone")]);
  out.head = document.querySelector("#newscol .nc-n").textContent;
  openNews();
  out.dialog = [...document.querySelectorAll("#news-list > li")].map(li => [
    li.querySelector(".nmeta").textContent.replace(/ · [^·]* ago/, "").replace(/ · since .*/, ""), li.classList.contains("alone")]);
  document.getElementById("news").close();
  news.at = 0; showNews();
  const b = document.getElementById("news-now");
  out.line = [b.querySelector(".nl-src").textContent, b.title.replace(/ · since .*/, ""), b.classList.contains("alone")];
  news.at = 2; showNews();
  out.lineAlone = [b.querySelector(".nl-src").textContent, b.title, b.classList.contains("alone")];
  return JSON.stringify(out);
})()"""

if _browser.available():
    got = json.loads(_browser.evaluate(base, PAGE, width=1920, height=1080) or "{}")
    check("in the column the stories several stations carry are on top and say what is under them; one station's alone is dimmed",
          got.get("column"), [["KAAA 5", "3 reports · 2 outlets", False], ["KAAA 5", "3 reports · 2 outlets", False],
                              ["KCCC 9", "", True], ["KBBB", "", True]])
    check("  and its head counts stories, not headlines", got.get("head"), "4 headlines")
    check("the dialog says how much is under each", got.get("dialog"),
          [["Newest: KAAA 5 · 3 reports · 2 outlets", False], ["Newest: KAAA 5 · 3 reports · 2 outlets", False],
           ["KCCC 9", True], ["KBBB", True]])
    check("the line says how many more carry the story it shows", (got.get("line"), got.get("lineAlone")),
          (["KAAA 5 +1", "3 reports · 2 outlets", False], ["KCCC 9", "", True]))
    httpd.shutdown()
    httpd, base = serve(["kbbb"])
    ONE = """(async () => {
      for (let i = 0; i < 100 && !document.querySelectorAll("#news-col li").length; i++)
        await new Promise(r => setTimeout(r, 50));
      return JSON.stringify([...document.querySelectorAll("#news-col li")].map(li => li.classList.contains("alone")));
    })()"""
    check("on a unit with one news feed every story is alone, and none is dimmed",
          json.loads(_browser.evaluate(base, ONE, width=1920, height=1080) or "null"), [False, False])
else:
    check("a browser to try the page in (chromium or chrome on PATH)", False, True)
httpd.shutdown()
finish()
