"""The news collated: a story's updates filed under it, a tree a story.

Scott, 2026-12-30: "sort so that updates to a previous story are filed
and tracked under a tree that allows a reader to gain a full grasp on the
situation being viewed without perusing the headlines and hoping to not
miss something significant", and "we can add address matching or name of
the subject matching - those are both public and frequently used in
human thinking to associate facts." The half-the-words rule joined one
pair of the 19 headlines a unit held that day and left a shooting in
three headlines and a fire in two. Proves, with headlines worded as
those were:

- Word forms are one word and a rare word counts for more: the shooting's
  three headlines are one story and the fire's two are one, and a fire
  and an arson arrest elsewhere, which share "fire" and "respond", are
  not.
- An address in both joins two reports that words alone would not; so
  does a subject's name. A town both name does not, nor a highway two
  different stories happen on. A headline in Title Case names nobody.
- A story's row is its newest report, with every report under it oldest
  first, how many there are, how many outlets, and since when.
- A story stays open three days after its last report: an update the
  next day is filed under it though the feed dropped the first reports
  long before, and the tree shows them still. After three days with
  nothing, it is forgotten, and a like headline starts a new story.
- The stories are kept in stories.json and read back as they were, the
  state a unit is in after days of use.
- Not this story takes a report out for good: it is a story of its own
  at once, after a restart, and when the feed brings it again. The only
  report of a story cannot be taken out, nor one that is not held.
- On the page: the panel's row says "3 reports · 3 outlets · since ...",
  the news window shows the tree, each report with its station, its time
  and its own words, and Not this story, pressed, takes that report out
  and leaves the window open on what is left.

The headlines are made up, about Iowa towns that are nobody's.
"""

import json
import pathlib
import tempfile
import threading
import types

from _check import check, finish

import _browser
from sitrep import config, demo, server, stories
from sitrep.events import Event, Store

NOW = 1_800_000_000.0
H = 3600.0
LABELS = {"kaaa": "KAAA 5", "kbbb": "KBBB", "kccc": "KCCC 9"}


def row(source, eid, title, hours_ago, summary="", new=False):
    return {"key": source + ":" + eid, "source": source, "title": title, "summary": summary, "url": "",
            "time": NOW - H * hours_ago, "new": new, "first_seen": NOW - H * hours_ago}


SHOOTING = [
    row("kaaa", "s1", "Man dead, teenager in custody after Ames shooting inside a home", 7.5),
    row("kbbb", "s2", "Shooting at Ames home leaves man critically injured", 7.3),
    row("kccc", "s3", "Teen in custody after a man was shot and killed Wednesday in Ames", 1.0, new=True),
]
FIRE = [
    row("kaaa", "f1", "Central Iowa shop fire drains local water tower after 10 departments respond", 3.0),
    row("kccc", "f2", "Ten fire departments respond to blaze in Nevada, IA", 0.5),
]
OTHERS = [
    row("kbbb", "o1", "Man arrested on arson charges after crews respond to multiple fires around Boone", 4.0),
    row("kccc", "o2", "Squad car involved in crash in Huxley", 4.5),
    row("kaaa", "o3", "Pedestrian dies days after bus crash near Story City", 6.0),
    row("kbbb", "o4", "Scammers use AI photos in attempt to swindle owner of missing dog", 5.0),
    row("kccc", "o5", "Boone man has been missing for more than a month, police say", 8.0),
    row("kaaa", "o6", "Missing Altoona teenager found safe", 5.5),
]
DAY = SHOOTING + FIRE + OTHERS


def shape(rows):
    return sorted([x["key"] for x in r["reports"]] for r in rows if r["count"] > 1)


got = stories.rank(DAY, LABELS)
check("the shooting's three headlines are one story and the fire's two are one; nothing else is joined",
      shape(got), [["kaaa:f1", "kccc:f2"], ["kaaa:s1", "kbbb:s2", "kccc:s3"]])
check("eleven headlines, eight stories", len(got), 8)
top = got[0]
check("the row is the story's newest report, and says what is under it",
      (top["key"], top["title"][:28], top["count"], top["outlets"], top["also"], top["since"], top["new"]),
      ("kccc:f2", "Ten fire departments respond", 2, 2, ["KAAA 5"], NOW - 3 * H, False))
shoot = next(r for r in got if r["count"] == 3)
check("the reports under it are oldest first, each with its outlet, and it is new when any report is",
      ([(x["outlet"], x["time"]) for x in shoot["reports"]], shoot["new"], shoot["key"]),
      ([("KAAA 5", NOW - 7.5 * H), ("KBBB", NOW - 7.3 * H), ("KCCC 9", NOW - H)], True, "kccc:s3"))

# --- an address, a name ---
check("the streets, highways and neighborhoods a text names, each in one spelling",
      sorted(stories.addresses("Crash on Interstate 35 near U.S. Highway 30 and County Road 5, in the 1200 block of "
                               "East 7th Street, by Main St. and Ames's Old Town Neighborhood, on I-35")),
      ["cr5", "east 7th street", "i35", "main street", "old town neighborhood", "us30"])
check("St. as Saint is not a street", stories.addresses("Two hurt on Grand St. Paul police say"), set())
check("a subject's name, from the summary, with a middle initial or without",
      (stories.names("Suspect named in Ames shooting", "Police say John Q. Smith of Boone was arrested."),
       stories.names("Marian Vance, Iowa author, has died", "")), ({"john smith"}, {"marian vance"}))
check("a town, a sentence's first word, a newsroom's stock phrase and a Title Case headline name nobody",
      (stories.names("Missing Altoona teenager found safe", "Police in Story City, Iowa, say she is safe. "
                     "Story County Sheriff deputies found her Tuesday."),
       stories.names("Missing Altoona Teen Found Safe By Story City Police", "")), (set(), set()))


def one(a, b):
    return [r["count"] for r in stories.rank([a, b], LABELS)]


check("an address in both joins what the words alone would not",
      (one(row("kaaa", "1", "Police investigating after two hurt overnight", 5, "It happened on Duff Avenue, police say."),
           row("kbbb", "2", "Two people hurt in overnight stabbing on Duff Avenue", 4)),
       one(row("kaaa", "1", "Police investigating after two hurt overnight", 5, "It happened downtown, police say."),
           row("kbbb", "2", "Two people hurt in overnight stabbing downtown", 4, "Officers were called to Lincoln Way."))),
      ([2], [1, 1]))
check("a highway two different stories happen on does not join them, nor a town",
      (one(row("kaaa", "1", "Ames man injured in crash on Highway 30", 5),
           row("kbbb", "2", "Ames council votes on Highway 30 bridge plan", 4))), [1, 1])
check("a subject's name in both joins them, with a word more",
      (one(row("kaaa", "1", "Suspect charged in grocery store robbery", 30, "Police say Dale Hartwig, 41, was arrested."),
           row("kbbb", "2", "Judge sets bail in robbery case", 2, "Prosecutors say Dale Hartwig faces three counts."))),
      [2])
check("the name alone, in stories that share no other word, does not",
      (one(row("kaaa", "1", "Longtime coach honored at banquet", 30, "Friends say Dale Hartwig gave 30 years."),
           row("kbbb", "2", "Judge sets bail in robbery case", 2, "Prosecutors say Dale Hartwig faces three counts."))),
      [1, 1])

# --- a story stays open; the book is kept ---
tmp = pathlib.Path(tempfile.mkdtemp())
path = tmp / "stories.json"
book = stories.Book(path)
book.rows(DAY, LABELS, NOW)
check("the stories are written to stories.json, and nothing else is in it",
      (path.is_file(), sorted(json.loads(path.read_text(encoding="utf-8")))), (True, ["apart", "n", "reports"]))
LATER = NOW + 20 * H
update = {"key": "kbbb:s4", "source": "kbbb", "title": "Teen charged with murder in Ames shooting, man identified",
          "summary": "", "url": "", "time": LATER - H, "new": True, "first_seen": LATER - H}
book = stories.Book(path)           # a restart: read back from the file
later = book.rows([update], LABELS, LATER)          # the feeds have dropped everything else by now
check("an update the next day is filed under its story, though the feeds dropped the rest, after a restart",
      [(r["key"], r["count"], r["outlets"], [(x["key"], x["held"]) for x in r["reports"]]) for r in later],
      [("kbbb:s4", 4, 3, [("kaaa:s1", False), ("kbbb:s2", False), ("kccc:s3", False), ("kbbb:s4", True)])])
check("a story no feed holds is not shown, and is still open", (len(later), len(book.reports)), (1, 12))
MUCH = LATER + 73 * H
again = {"key": "kccc:s5", "source": "kccc", "title": "Man dead, teenager in custody after Ames shooting inside a home",
         "summary": "", "url": "", "time": MUCH, "new": True, "first_seen": MUCH}
much = book.rows([again], LABELS, MUCH)
check("three days after its last report a story is forgotten, and the same words start a new one",
      ([(r["key"], r["count"]) for r in much], sorted(book.reports)), ([("kccc:s5", 1)], ["kccc:s5"]))

# --- not this story ---
book = stories.Book(path.with_name("b.json"))
book.rows(DAY, LABELS, NOW)
check("the only report of a story cannot be taken out, nor one not held",
      (book.take_out("kccc:o2"), book.take_out("kccc:none")), (False, False))
check("a report is taken out", book.take_out("kbbb:s2"), True)
after = book.rows(DAY, LABELS, NOW)
check("it is a story of its own, and the story it left keeps the rest",
      (shape(after), [r["count"] for r in after if r["key"] == "kbbb:s2"]),
      ([["kaaa:f1", "kccc:f2"], ["kaaa:s1", "kccc:s3"]], [1]))
book = stories.Book(path.with_name("b.json"))
more = DAY + [row("kaaa", "s6", "Ames shooting inside a home: man dead, teenager in custody, police say", 0.2)]
kept = book.rows(more, LABELS, NOW)
check("after a restart it is still out, and a later report of the story goes to the story, not to it",
      shape(kept), [["kaaa:f1", "kccc:f2"], ["kaaa:s1", "kccc:s3", "kaaa:s6"]])
bad = path.with_name("bad.json")
bad.write_text("{not json", encoding="utf-8")
check("a stories.json that cannot be read starts with no stories and files the news all the same",
      len(stories.Book(bad).rows(DAY, LABELS, NOW)), 8)


# --- the page ---
def source(name, label):
    return types.SimpleNamespace(name=name, label=label, group="news",
                                 status=lambda now, n=name, lb=label: {"name": n, "label": lb, "group": "news",
                                                                       "state": "live"})


store = Store(station=demo.STATION)
for name in LABELS:
    store.replace(name, [], NOW - 12 * H)
for name in LABELS:
    store.replace(name, [Event(id=r["key"].split(":")[1], source=name, kind="news", title=r["title"], time=r["time"],
                               summary="What %s said of it." % LABELS[name]) for r in DAY if r["source"] == name], NOW - 30)
port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [source(n, lb) for n, lb in LABELS.items()], config.load(None),
                            clock=lambda: NOW, demo=True)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

PAGE = """(async () => {
  const until = async (what) => { for (let i = 0; i < 100 && !what(); i++) await new Promise(r => setTimeout(r, 50)); };
  localStorage.removeItem("sitrep-feedpanel");
  await until(() => typeof news !== "undefined" && news.items.length && document.querySelectorAll("#news-col li").length);
  const out = {};
  const rows = () => [...document.querySelectorAll("#news-col li")].map(li => [
    li.querySelector(".nc-src").firstChild.textContent, (li.querySelector(".nc-also") || { textContent: "" }).textContent]);
  out.column = rows().slice(0, 3).map(r => [r[0], r[1].replace(/ · since .*/, ""), / · since \\S/.test(r[1])]);
  const row = [...document.querySelectorAll("#news-col li")].find(li => li.textContent.includes("3 reports"));
  row.click();
  const dlg = document.getElementById("news");
  const tree = () => { const li = [...document.querySelectorAll("#news-list > li.tree")].find(x => x.textContent.includes("Ames"));
    return li ? { head: li.querySelector(":scope > .ntitle").textContent.slice(0, 15),
                  meta: li.querySelector(":scope > .nmeta").textContent.replace(/ · [^·]* ago/, "").replace(/ · since .*/, ""),
                  reports: [...li.querySelectorAll(".ntree > li")].map(x => [x.querySelector(".nmeta").textContent.replace(/^.* · /, ""),
                    x.querySelector(".nrep").textContent.slice(0, 12), x.querySelector(".nsum").textContent,
                    !!x.querySelector("button.nout")]) } : null; };
  out.open = dlg.open;
  out.tree = tree();
  out.trees = document.querySelectorAll("#news-list > li.tree").length;
  out.plain = [...document.querySelectorAll("#news-list > li:not(.tree)")].map(li => li.querySelectorAll("button").length);
  const b = [...document.querySelectorAll("#news-list .ntree > li")].find(x => x.textContent.includes("critically")).querySelector("button.nout");
  out.button = [b.textContent, Math.round(b.getBoundingClientRect().height) >= 32];
  b.click();
  await until(() => (tree() || { reports: [] }).reports.length === 2);
  out.after = { open: dlg.open, tree: tree(), alone: [...document.querySelectorAll("#news-list > li:not(.tree) .ntitle")]
                .filter(x => x.textContent.includes("critically")).length };
  dlg.close();
  out.columnAfter = rows().filter(r => r[1].includes("reports")).map(r => r[1].replace(/ · since .*/, "")).sort();
  localStorage.removeItem("sitrep-feedpanel");
  return JSON.stringify(out);
})()"""

if _browser.available():
    raw = _browser.evaluate("http://127.0.0.1:%d/" % port, PAGE, width=1920, height=1080)
    try:
        got = json.loads(raw or "{}")
    except ValueError:
        print("the page answered:", str(raw)[:600])
        got = {}
    check("the panel: a story's row is its newest station, with how many reports and outlets and since when",
          got.get("column"), [["KCCC 9", "2 reports · 2 outlets", True], ["KCCC 9", "3 reports · 3 outlets", True],
                              ["KBBB", "", False]])
    check("pressed, the news window opens with a tree for each story of several reports, and none for the rest",
          (got.get("open"), got.get("trees"), set(got.get("plain") or [1])), (True, 2, {0}))
    t = got.get("tree") or {}
    check("the tree's head is the newest headline and says what is under it",
          (t.get("head"), t.get("meta")), ("Teen in custody", "Newest: KCCC 9 · 3 reports · 3 outlets"))
    check("under it every report, oldest first: its station, its headline, its own words, and Not this story",
          t.get("reports"), [["KAAA 5", "Man dead, te", "What KAAA 5 said of it.", True],
                             ["KBBB", "Shooting at ", "What KBBB said of it.", True],
                             ["KCCC 9", "Teen in cust", "What KCCC 9 said of it.", True]])
    check("the control says what it does and is finger-sized", got.get("button"), ["Not this story", True])
    a = got.get("after") or {}
    check("pressed, that report is out, the window stays open on what is left, and the report is a story of its own",
          (a.get("open"), [r[0] for r in (a.get("tree") or {}).get("reports", [])], a.get("alone")),
          (True, ["KAAA 5", "KCCC 9"], 1))
    check("and the panel counts what is left", got.get("columnAfter"), ["2 reports · 2 outlets", "2 reports · 2 outlets"])
    check("the unit remembers it, as taken out of one story", len(httpd.stories.apart.get("kbbb:s2") or []), 1)
else:
    check("a browser to try the page in (chromium or chrome on PATH)", False, True)
httpd.shutdown()
finish()
