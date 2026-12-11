"""The P25 busy-day watch: an incident is several talk groups well above their usual, together.

P25-SEQUENCING-PLAN.md, stage 4. Scott, 2026-12-11: "imagine a school bus
accident with multiple vehicles and injuries involved on icy, wintery
roads." sitrep/busy.py learns each talk group's usual calls per 10 minutes
for each hour of the day from OP25's recordings (op25_meta's index.json,
one a day), counts the calls now from Switchboard's feed, and calls it an
incident when two or more talk groups have each been at three times their
usual, with at least 12 calls in 10 minutes, together for 10 minutes.

Proves, with a stand-in for the OP25 Pi's web folder and Switchboard:

- The usual: calls per 10 minutes, by talk group and hour, averaged over
  the full days before today. Today is not used, a day far short of the
  others (a receiver down) is left out, and fewer than 3 days is not
  enough: nothing is called busy, and the log says so once.
- Only the counts are kept, in the state file, and a day counted is not
  fetched again, after a restart either. The list it cannot read ends in a
  line in the log and another try 10 minutes on, not at every minute.
- An incident: two talk groups busy together for 10 minutes, not sooner;
  one busy alone is not one; a talk group with 12 calls whose usual is 5
  is not busy. Its talk groups go to a display, and the list names them
  and the first call's time. It is over when fewer than two have been busy
  for 5 minutes, and the list says when it ran for half an hour more.
- Switchboard's calls are each counted once, though asked again from the
  start after Switchboard restarts.
"""

import json
import logging
import tempfile
import time
from pathlib import Path

from _check import check, finish

from sitrep import busy, fetch


def at(day, hh, mm, ss=0.0):
    """Epoch seconds for a local time on day YYYY-MM-DD."""
    y, m, d = (int(x) for x in day.split("-"))
    return time.mktime((y, m, d, hh, mm, 0, 0, 0, -1)) + ss


DAYS = ["2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"]
TODAY = "2026-12-10"


def a_day(day, short=False):
    """A day's index.json: A twice and B once every 10 min at 08:00-09:00, C five times."""
    recs = []
    for k in range(6):
        t0 = at(day, 8, k * 10)
        recs += [{"tgid": "100", "tag": "County Fire Main", "air": t0 + 30 + 200 * i} for i in range(2)]
        recs += [{"tgid": "200", "tag": "North EMS Dispatch", "air": t0 + 60}]
        recs += [{"tgid": "300", "tag": "Law Main", "air": t0 + 10 + 100 * i} for i in range(5)]
    # the rest of the day, so a day's count is a day's
    recs += [{"tgid": "900", "tag": "DOT", "air": at(day, 12, 0) + 60 * i} for i in range(5 if short else 200)]
    return recs


class Folder:
    """The OP25 Pi's recordings folder and Switchboard's feed."""

    def __init__(self, days, short=()):
        self.index = {d: a_day(d, d in short) for d in days}
        self.asked = []
        self.down = False
        self.feed = {"now": 0, "seq": 0, "boot": 1, "clips": []}

    def get(self, url):
        self.asked.append(url)
        if self.down:
            raise fetch.FetchError("cannot reach %s: refused" % url)
        if url.endswith("/days.json"):
            listed = [{"day": d, "count": len(r)} for d, r in self.index.items()]
            return json.dumps(listed + [{"day": TODAY, "count": 10}]).encode()
        if "/api/feed" in url:
            after = int(url.split("after=")[1].split("&")[0])
            f = dict(self.feed, clips=[c for c in self.feed["clips"] if c["seq"] > after])
            return json.dumps(f).encode()
        day = url.rsplit("/", 2)[-2]
        return json.dumps(self.index[day]).encode()

    def add(self, tgid, tag, air):
        self.feed["seq"] += 1
        self.feed["clips"].append({"seq": self.feed["seq"], "tgid": tgid, "tag": tag, "air": air, "end": air + 2})


class Said(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


said = Said()
logging.getLogger("sitrep.busy").addHandler(said)
logging.getLogger("sitrep.busy").setLevel(logging.INFO)
tmp = Path(tempfile.mkdtemp(prefix="sitrep-busy-"))

# --- the usual
check("a day's counts, by talk group and hour",
      busy.day_counts([{"tgid": "1", "air": at(TODAY, 8, 1)}, {"tgid": "1", "air": at(TODAY, 8, 50)},
                       {"tgid": "1", "air": at(TODAY, 9, 0)}, {"tgid": None, "air": at(TODAY, 8, 2)}]),
      {"1|8": 2, "1|9": 1})
check("  calls per 10 min, over the days", busy.usual_from([{"1|8": 12}, {"1|8": 24}]), {("1", 8): 3.0})

now = at(TODAY, 3, 0)
f = Folder(DAYS, short=["2026-12-05"])
w = busy.Busy("http://op25/rec", "http://sb", tmp / "history.json", clock=lambda: now, getter=f.get)
check("nothing held yet: the history is due at once", w._history_due(now), True)
check("the history is read", w.load_history(now), True)
check("  each day before today asked for, today not",
      sorted(u.rsplit("/", 2)[-2] for u in f.asked if u.endswith("index.json")), DAYS)
check("  the short day is left out: 4 days used", w.used, 4)
check("  Fire's usual at 08: 2 calls per 10 min", round(w.usual[("100", 8)], 2), 2.0)
check("  Law's at 08: 5", round(w.usual[("300", 8)], 2), 5.0)
check("  the log says which days", any("from 4 days of OP25's recordings, 2026-12-06 to 2026-12-09" in x
                                       for x in said.lines), True)
check("  not due again today", w._history_due(now + 3600), False)
check("  due tomorrow, when OP25 is quiet", w._history_due(at("2026-12-11", 3, 0)), True)
w.quiet = lambda t: False
check("  but not while it is busy", w._history_due(at("2026-12-11", 3, 0)), False)
check("only the counts are kept", sorted(json.loads((tmp / "history.json").read_text())["days"]), DAYS)

f2 = Folder(DAYS, short=["2026-12-05"])
w2 = busy.Busy("http://op25/rec", "http://sb", tmp / "history.json", clock=lambda: now, getter=f2.get)
check("after a restart, the usual is there before anything is fetched", w2.used, 4)
w2.load_history(now)
check("  and a day counted is not fetched again", [u for u in f2.asked if u.endswith("index.json")], [])

said.lines.clear()
f3 = Folder(DAYS[-2:])
w3 = busy.Busy("http://op25/rec", "", None, clock=lambda: now, getter=f3.get)
w3.load_history(now)
check("2 days are not enough: no usual", w3.usual, None)
check("  and the log says so", any("2 full days of OP25's recordings, 3 needed" in x for x in said.lines), True)
f3.add("100", "Fire", now - 60)
check("  and nothing is called busy", w3.step(now), set())

said.lines.clear()
f4 = Folder(DAYS)
f4.down = True
w4 = busy.Busy("http://op25/rec", "", None, clock=lambda: now, getter=f4.get)
check("the folder cannot be read", w4.load_history(now), False)
check("  a line in the log", sum("cannot read the list of OP25's recordings" in x for x in said.lines), 1)
check("  not asked again at the next minute", w4._history_due(now + 60), False)
check("  asked again 10 min on", w4._history_due(now + 601), True)

# --- an incident
f.feed = {"now": 0, "seq": 0, "boot": 1, "clips": []}
t0 = at(TODAY, 8, 0)
w = busy.Busy("http://op25/rec", "http://sb", tmp / "history.json", clock=lambda: now, getter=f.get)
check("the usual, from the state file", w.used, 4)


def traffic(start, end, every, tgid, tag):
    t = start
    while t < end:
        f.add(tgid, tag, t)
        t += every


# Fire and EMS at a call every 40 s (15 in 10 min, against 2 and 1); Law at
# 12 in 10 min against its usual 5; DOT has no usual at 08 but 1 call a min.
traffic(t0, t0 + 1800, 40, "100", "County Fire Main")
traffic(t0 + 300, t0 + 1800, 40, "200", "North EMS Dispatch")
traffic(t0, t0 + 3600, 50, "300", "Law Main")
traffic(t0, t0 + 3600, 60, "900", "DOT")
hot_at, opened, closed = {}, None, None
for m in range(0, 60):        # inside 08: the usual is for 08
    now = t0 + m * 60
    f.feed["now"] = now
    shown = [c for c in f.feed["clips"] if c["air"] < now]
    w.take(shown)
    hot_at[m] = w.step(now)
    if opened is None and w.state():
        opened = m
    if opened is not None and closed is None and w.state() is None:
        closed = m
check("at 08:10 Fire alone is busy: not an incident", (sorted(hot_at[10]), w.incident is None or opened > 10),
      (["100"], True))
check("  at 08:15 Fire and EMS are both busy", sorted(hot_at[15]), ["100", "200"])
check("  Law, 12 calls against a usual 5, is not busy", "300" in set().union(*hot_at.values()), False)
check("  DOT, 10 calls against none, is not: fewer than 12", "900" in set().union(*hot_at.values()), False)
check("  an incident 10 min after both were busy (EMS's 12th call in 10 min came at 08:13), not sooner",
      opened, 23)
check("  it ends 5 min after fewer than two were busy", closed is not None and closed > 30, True)

# again, stopping where it is under way
f.feed = {"now": 0, "seq": 0, "boot": 1, "clips": []}
traffic(t0, t0 + 1800, 40, "100", "County Fire Main")
traffic(t0 + 300, t0 + 1800, 40, "200", "North EMS Dispatch")
w = busy.Busy("http://op25/rec", "http://sb", tmp / "history.json", clock=lambda: now, getter=f.get)
for m in range(0, 26):
    now = t0 + m * 60
    f.feed["now"] = now
    w.take([c for c in f.feed["clips"] if c["air"] < now])
    w.step(now)
st = w.state()
check("its talk groups go to a display", st and st["tgs"], ["100", "200"])
check("  since the first call of theirs in the 10 min before both were busy", st and st["since"], t0 + 200)
ev = w.events(now)
check("the list names it", [e.title for e in ev],
      ["County Fire Main and North EMS Dispatch busy together since %s" % time.strftime("%H:%M", time.localtime(t0 + 200))])
check("  with the count against the usual, and the days it is from",
      "against a usual 3 at this hour, from 4 days" in ev[0].summary, True)
for m in range(26, 41):
    now = t0 + m * 60
    w.step(now)
check("over: no talk groups for a display", w.state(), None)
ev = w.events(now)
check("  the list says when it ran", len(ev) == 1 and " were busy together, " in ev[0].title, True)
check("  for half an hour more", w.events(w.last["ended"] + busy.SHOWN_S + 1), [])

# --- Switchboard's calls, each once
f.feed = {"now": 0, "seq": 0, "boot": 1, "clips": []}
w = busy.Busy("", "http://sb", None, clock=lambda: now, getter=f.get)
for k in range(5):
    f.add("100", "Fire", now - 100 + k)
w.poll_switchboard()
w.poll_switchboard()
check("Switchboard asked twice: each call once", len(w.live), 5)
check("  the second time, only after the last it gave", [u for u in f.asked if "/api/feed" in u][-1].split("?")[1],
      "after=5&wait=0")
f.feed["boot"] = 2
f.feed["seq"] = 0
for c in f.feed["clips"]:
    f.feed["seq"] += 1
    c["seq"] = f.feed["seq"]
f.add("100", "Fire", now - 10)
w.sb_seq = 99
w.poll_switchboard()
w.poll_switchboard()
check("  restarted: asked from the start, and still each call once", len(w.live), 6)

finish()
