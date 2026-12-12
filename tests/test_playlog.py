"""The P25 play log: what each display played, when and why, kept on its unit.

Proves that a display's calls are kept to the fields the log holds, a
reason it does not know becoming "next" and a call it describes badly
left out; that a display with no proper name is "display"; that each call
goes in the file of the day it played, by the unit's clock; that a line
cut short is passed over; that days past KEEP_DAYS are let go; and that a
day is measured the way tools/replay_sequence.py measures a replay: the
conversations on the air clock, which were broken and by what reason, and
how far behind the air the calls played. Then the page that draws it
(playlog.html): the day in figures, 24 hours of columns, one hour talk
group by talk group with each break in its cause's color, the breaks as a
table that takes you to them; and the main page's link to it, which a
kiosk does not show.
"""

import json
import tempfile
import threading
import time
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import config, playlog, server
from sitrep.events import Store

tmp = Path(tempfile.mkdtemp())
T = time.mktime((2026, 12, 11, 12, 0, 0, 0, 0, -1))
now = {"t": T}
pl = playlog.PlayLog(tmp / "p25-played", clock=lambda: now["t"])

check("nothing kept yet: no days", pl.days(), [])


def played(tg, air, end, start, why="next", **kw):
    return dict({"id": "c%d" % int(air), "tg": tg, "tag": "TG " + tg, "air": air, "end": end, "start": start,
                 "secs": end - air, "why": why}, **kw)


# A's conversation (two calls 2 s apart on the air), broken by Fire cutting
# in; C's played whole; one call saved, one that could not be played.
calls = [played("A", T, T + 4, T + 4.6),
         played("F", T + 3, T + 6, T + 9, why="ahead"),
         played("A", T + 6, T + 9, T + 12.5, why="conversation"),
         played("C", T + 20, T + 22, T + 22.6),
         played("C", T + 24, T + 27, T + 27.6, why="conversation"),
         {"id": "s1", "tg": "D", "tag": "DOT", "air": T - 700, "end": T - 690, "saved": True, "at": T + 30},
         {"id": "f1", "tg": "E", "tag": "EMS", "air": T + 30, "end": T + 31, "failed": "HTTP 404", "at": T + 32}]
odd = [played("B", T, T + 1, T + 2, why="because"), {"tg": "X", "air": "soon", "end": T}, "not a call",
       dict(played("Z", T, T + 1, T + 2), start=float("nan"))]
check("a display's calls kept, the badly described left out", pl.add("kiosk-1", calls + odd), 8)
check("  a display with no proper name is \"display\"", pl.add("../etc", [played("Q", T + 40, T + 41, T + 41.6)]), 1)
check("  not a list: nothing", pl.add("kiosk-1", {"calls": 1}), 0)
check("the day's file", pl.days(), ["2026-12-11"])
day = pl.day("2026-12-11")
check("  a reason the log does not know is \"next\"", [c["why"] for c in day if c["tg"] == "B"], ["next"])
check("  and each call says which display", sorted({c["display"] for c in day}), ["display", "kiosk-1"])
check("  a saved call keeps when it was saved, and plays nothing",
      [(c["at"], "start" in c) for c in day if c.get("saved")], [(T + 30, False)])
check("  not a day: nothing", (pl.day("../../x"), pl.day("2026-01-01")), ([], []))

# A call played past midnight goes in the next day's file.
pl.add("kiosk-1", [played("A", T + 43195, T + 43199, T + 43201)])
check("a call goes in the day it played", pl.days(), ["2026-12-12", "2026-12-11"])

# A line cut short by a power cut is passed over.
with open(tmp / "p25-played" / "2026-12-11.jsonl", "a") as f:
    f.write('{"display":"kiosk-1","tg":"A","air":')
check("a line cut short is passed over", len(pl.day("2026-12-11")), 9)

m = playlog.measure([c for c in pl.day("2026-12-11") if c["tg"] in ("A", "F", "C", "D", "E")])["kiosk-1"]
check("measured: played, saved, failed", (m["played"], m["saved"], m["failed"]), (5, 1, 1))
check("  conversations of two calls or more, one broken, by a higher rank cutting in",
      (m["conversations"], m["broken"], m["broken_by"]), (2, 1, {"ahead": 1}))
check("  why each was played", m["why"], {"next": 2, "ahead": 1, "conversation": 2})
check("  behind the air: median, 95th percentile, most", m["behind"], {"median": 0.6, "p95": 3.5, "most": 3.5})
check("  by the hour it played: calls, conversations, broken by what, 95th percentile behind",
      {k: m["hours"][12][k] for k in ("played", "conversations", "broken_by", "p95")},
      {"played": 5, "conversations": 2, "broken_by": {"ahead": 1}, "p95": 3.5})
check("  the other hours empty", [h["played"] for h in m["hours"][:12] + m["hours"][13:]], [0] * 23)
check("  the broken conversation: its calls and the one that broke in",
      [(b["tg"], b["calls"], b["cut"], b["cut_tag"], b["why"]) for b in m["breaks"]],
      [("A", ["c%d" % int(T), "c%d" % int(T + 6)], "c%d" % int(T + 3), "TG F", "ahead")])
check("  each display measured by itself", sorted(playlog.measure(pl.day("2026-12-11"))), ["display", "kiosk-1"])
check("an empty day measures to nothing", playlog.measure([]), {})

# 31 days on, the first day is let go at the first call kept that day.
(tmp / "p25-played" / "2026-11-01.jsonl").write_text(json.dumps(played("A", T, T + 1, T + 2)) + "\n")
(tmp / "p25-played" / "notes.jsonl").write_text("")
now["t"] = T + 31 * 86400
pl.add("kiosk-1", [played("A", now["t"], now["t"] + 1, now["t"] + 2)])
check("days past KEEP_DAYS let go, the rest kept", pl.days(), ["2027-01-11", "2026-12-12"])
check("  a file not named for a day is left alone", (tmp / "p25-played" / "notes.jsonl").exists(), True)

# --- the page, in a real browser
cfg = config.load(None)
cfg["sources"]["op25"]["enabled"] = True
cfg["sources"]["op25"]["switchboard"] = "http://127.0.0.1:%d" % _browser._free_port()     # set, not there
shown = playlog.PlayLog(tmp / "shown")
shown.add("kiosk-1", calls)
day = time.strftime("%Y-%m-%d", time.localtime(T))
port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [], cfg, playlog=shown)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d/" % port
PAGE = """
new Promise(async resolve => { try {
  const nap = (ms = 50) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 100 && !document.querySelector("#breaks tr"); i++) await nap(100);
  const out = {};
  out.tiles = [...document.querySelectorAll("#tiles .tile")].map((t) => [t.querySelector(".k").textContent, t.querySelector(".v").textContent]);
  out.columns = document.querySelectorAll("#hourbars .col").length;
  out.hour = document.getElementById("lanes-title").textContent;
  out.lanes = [...document.querySelectorAll("#lane-labels .n")].map((d) => d.textContent);
  const fill = (id) => { const g = document.querySelector('#lanes g[data-id="' + id + '"] > rect:nth-of-type(2)'); return g && g.getAttribute("fill"); };
  out.fills = [fill("c%(a)d"), fill("c%(f)d"), fill("c%(c)d")];
  out.ringed = document.querySelector('#lanes g[data-id="c%(f)d"] > rect:nth-of-type(2)').getAttribute("stroke");
  out.saved = document.querySelector('#lanes g[data-id="s1"] > rect:nth-of-type(2)').getAttribute("stroke-dasharray");
  out.table = [...document.querySelectorAll("#breaks tr")].map((tr) => [...tr.children].map((td) => td.textContent));
  const scroll = document.getElementById("lane-scroll");
  scroll.scrollLeft = scroll.scrollWidth;
  document.getElementById("next-break").click();
  out.scrolledBack = scroll.scrollLeft < scroll.scrollWidth / 2;
  resolve(JSON.stringify(out));
} catch (e) { resolve(JSON.stringify({ error: String(e && e.stack || e) })); } })
""" % {"a": int(T), "f": int(T + 3), "c": int(T + 20)}
check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    r = json.loads(_browser.evaluate(base + "playlog.html?day=" + day + "&hour=12", PAGE, width=1400, height=900) or "{}")
    check("the play log page ran", r.get("error"), None)
    check("  the day in figures", r.get("tiles"), [["Calls played", "5"], ["Conversations kept whole", "50%"],
                                                   ["Broken", "1"], ["Behind the air", "0.6 s"], ["Not played live", "2"]])
    check("  a column for each hour", r.get("columns"), 24)
    check("  the hour asked for, its talk groups the busiest first", (r.get("hour"), r.get("lanes")),
          ("12:00 to 13:00", ["TG A", "TG C", "TG F", "DOT", "EMS"]))
    check("  the broken conversation in its cause's color, the one whole in the plain one",
          r.get("fills"), ["var(--ahead)", "var(--ahead)", "var(--whole)"])
    check("  the call that broke in, ringed", r.get("ringed"), "var(--fg)")
    check("  a call saved, not played, an outline only", r.get("saved"), "3 2")
    check("  the breaks as a table, in words", r.get("table"),
          [["12:00:04", "TG A", "2", "TG F", "a higher tier cut in"]])
    check("  Next break takes you to it", r.get("scrolledBack"), True)
    LINK = """new Promise(async r => { for (let i = 0; i < 100 && !settings; i++) await new Promise(s => setTimeout(s, 100));
      await new Promise(s => setTimeout(s, 200)); r(String(document.getElementById("open-playlog").hidden)); })"""
    check("the main page links to it", _browser.evaluate(base, LINK), "false")
    check("  but not on the kiosk, which has no way back", _browser.evaluate(base + "?kiosk=1", LINK), "true")
httpd.shutdown()

finish()
