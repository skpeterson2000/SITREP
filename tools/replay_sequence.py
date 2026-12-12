#!/usr/bin/env python3
"""Replay a day of P25 calls through the display's sequencing, before it plays.

P25-SEQUENCING-PLAN.md, "Proving it before it plays". Reads a day's
index.json from the OP25 Pi (op25_meta writes one a day, in
/usr/share/icecast2/web/op25/rec/YYYY-MM-DD/), and plays it through the
display's own choice of the next call, feedNext and FEED taken from
sitrep/static/app.js and run in headless Chromium, so what is measured is
the code that plays. Each call arrives 0.6 s after it ends, as Switchboard
files it, and plays for its length, with the player's gap when the talk
group changes (1.5 s, 0.3 s while more than three wait). Agencies' spoken
names are left out.

Two ways, side by side:
  as it ends   the player before stage 2: each call in the order it ended
  sequenced    a conversation at a time (FEED.holdS, FEED.maxHoldS), and in order
               of importance with --tiers

and for each: how many conversations had another talk group's call played
in their middle, how far behind the air each call started (median, 95th
percentile, most), how many waited FEED.maxHoldS or more, and how long the
player sat quiet with a call waiting (holding for a conversation's reply).

    tools/replay_sequence.py 2026-12-10.json
    tools/replay_sequence.py 2026-12-10.json --window 08:10-08:40 --stress 4

--tiers gives the order of importance as sitrep.toml's [sources.op25]
tiers would, groups split by ";" and words by ",": "fire,ems;sheriff,police"
(none: all one rank); then each rank's delay is shown too.
--window keeps the calls that started in those local hours; --stress N
lays the calls over themselves N times, each copy a few seconds on and its
talk groups counted apart, for a busier day than any yet heard. Times are
the machine's local time (TZ=America/Chicago for the Pi's).

Needs Chromium, as the tests do. Nothing leaves the machine.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT))
import _browser  # noqa: E402
from sitrep import busy  # noqa: E402

CONV_S = 10.0       # a conversation: a talk group's calls within this of each other on the air


def page_code():
    """FEED and the functions that choose the next call, as the display has them."""
    src = (ROOT / "sitrep" / "static" / "app.js").read_text()
    parts = [re.search(r"^const FEED = \{.*?\};$", src, re.S | re.M)] + \
        [re.search(r"^function %s\(.*?^\}$" % f, src, re.S | re.M)
         for f in ("feedNext", "feedRank", "feedDeferred", "feedLate")]
    if not all(parts):
        raise SystemExit("cannot find FEED, feedNext, feedRank, feedDeferred and feedLate in app.js")
    return "\n".join(p.group(0) for p in parts)


SIM = r"""
function sim(calls, mode, incidents) {
  const ARRIVE = 0.6, GAP = 1.5, CATCH = 0.3, CATCH_AT = 3, AIR_LAG = 2.0;
  let i = 0, t = calls.length ? calls[0].end + ARRIVE : 0, conv = null, lastEnd = -1e9, lastTg = null, k = 0;
  const q = [], played = [], saved = [], deferred = new Set();
  let idle = 0;
  FEED.incident = null;
  while (i < calls.length || q.length) {
    while (i < calls.length && calls[i].end + ARRIVE <= t) q.push({ rec: calls[i++], ready: true });
    if (mode !== "ends") {
      while (k < (incidents || []).length && incidents[k][0] <= t) {
        FEED.incident = incidents[k][1] ? { tgs: incidents[k][1], since: 0 } : null;
        k++;
      }
      for (const j of feedLate(q, t)) saved.push(q.splice(j, 1)[0].rec.n);
      for (const it of q) if (feedDeferred(it.rec)) deferred.add(it.rec.n);
    }
    if (!q.length) { if (i < calls.length) t = calls[i].end + ARRIVE; continue; }
    // On the air, as the page hears it from its unit: the OP25 monitor's
    // poll, every 3 s, and the page's ask, every 1 s, about AIR_LAG late.
    FEED.onAir = {};
    for (const c of calls) {
      if (c.tgid && c.air + AIR_LAG <= t && t < c.end + ARRIVE && !(c.tgid in FEED.onAir)) FEED.onAir[c.tgid] = c.air;
    }
    const pick = mode === "ends" ? { i: 0, until: null } : feedNext(q, conv, t);
    const nextIn = i < calls.length ? calls[i].end + ARRIVE : Infinity;
    if (pick.i < 0) {
      const to = Math.min(pick.until === null ? Infinity : pick.until, nextIn);
      idle += to - t;
      t = to;
      continue;
    }
    const it = q[pick.i];
    let gap = 0;
    if (it.rec.tgid && lastTg && it.rec.tgid !== lastTg) gap = q.length > CATCH_AT ? CATCH : GAP;
    const start = Math.max(t, lastEnd + gap);
    if (start > t && nextIn <= start && mode !== "ends") { t = nextIn; continue; }  // choose again with it in
    q.splice(pick.i, 1);
    if (mode !== "ends" && it.rec.tgid) {
      conv = { tg: it.rec.tgid, end: conv && conv.tg === it.rec.tgid ? Math.max(conv.end, it.rec.end) : it.rec.end,
               rank: feedRank(it.rec) };
    }
    played.push([it.rec.n, start]);
    t = start + it.rec.secs;
    lastEnd = t;
    if (it.rec.tgid) lastTg = it.rec.tgid;
  }
  FEED.incident = null;
  FEED.onAir = {};
  return { played, idle, saved, deferred: [...deferred] };
}
"""


def load(path, window, stress):
    calls = []
    for c in json.loads(Path(path).read_text()):
        if not isinstance(c, dict) or c.get("air") is None:
            continue
        end = c.get("end") or c["air"] + (c.get("secs") or 0)
        calls.append({"tgid": str(c.get("tgid") or "") or None, "tag": c.get("tag") or "",
                      "air": float(c["air"]), "end": float(end), "secs": float(c.get("secs") or end - c["air"])})
    if window:
        lo, hi = window
        calls = [c for c in calls if lo <= time.strftime("%H:%M", time.localtime(c["air"])) < hi]
    if stress > 1:
        more = []
        for k in range(1, stress):
            shift = 7.0 * k
            more += [dict(c, tgid=(c["tgid"] + "/%d" % k) if c["tgid"] else None,
                          air=c["air"] + shift, end=c["end"] + shift) for c in calls]
        calls += more
    calls.sort(key=lambda c: c["end"])
    for n, c in enumerate(calls):
        c["n"] = n
    return calls


def conversations(calls):
    """Each call's conversation: a talk group's calls within CONV_S of each other on the air clock."""
    conv, last, cid = {}, {}, 0
    for c in sorted(calls, key=lambda c: c["air"]):
        tg = c["tgid"]
        if tg and tg in last and c["air"] - last[tg]["end"] <= CONV_S:
            conv[c["n"]] = conv[last[tg]["n"]]
        else:
            cid += 1
            conv[c["n"]] = cid
        if tg:
            last[tg] = c
    return conv


def measure(calls, run, max_hold):
    by_n = {c["n"]: c for c in calls}
    order = [n for n, _ in run["played"]]
    start = dict(run["played"])
    conv = conversations(calls)
    pos = {n: p for p, n in enumerate(order)}
    members = {}
    for n in order:
        members.setdefault(conv[n], []).append(n)
    multi = [m for m in members.values() if len(m) >= 2]
    broken = sum(1 for m in multi if any(conv[order[p]] != conv[m[0]]
                                         for p in range(min(pos[x] for x in m), max(pos[x] for x in m) + 1)))
    lags = sorted(start[n] - by_n[n]["end"] for n in order)

    def q(f):
        return lags[min(len(lags) - 1, int(f * len(lags)))] if lags else 0.0
    return {"calls": len(order), "convs": len(multi), "broken": broken,
            "median": q(0.5), "p95": q(0.95), "most": lags[-1] if lags else 0.0,
            "long": sum(1 for x in lags if x >= max_hold), "idle": run["idle"]}


def incident_timeline(calls, history, day, ratio, min_calls):
    """[(when, the incident's talk groups or None)], as sitrep/busy.py would
    have said it minute by minute through these calls, each talk group's
    usual from the other days in the folder `history` (YYYY-MM-DD.json),
    and the incidents themselves for the report."""
    w = busy.Busy("", "", None, ratio=ratio, min_calls=min_calls, usual_key=lambda tg: tg.split("/")[0])
    files = sorted(Path(history).glob("????-??-??.json"))
    for f in files:
        recs = json.loads(f.read_text())
        w.days[f.stem] = {"count": len(recs), "by": busy.day_counts(recs)}
    own = w.days.pop(day, None)
    w._take_usual("9999-12-31")
    itself = False
    if w.usual is None and own is not None:
        # Too few other days: the day's own calls in its usual too, which
        # makes it harder, not easier, to call that day busy.
        w.days[day] = own
        w._take_usual("9999-12-31")
        itself = True
    if w.usual is None:
        raise SystemExit("--history: %d full days, %d needed" % (w.used, busy.MIN_DAYS))
    t, end, i, out, said, episodes = calls[0]["air"], calls[-1]["end"] + 600, 0, [], None, []
    by_end = sorted(calls, key=lambda c: c["end"])
    while t <= end:
        took = []
        while i < len(by_end) and by_end[i]["end"] + 0.6 <= t:
            took.append(by_end[i])
            i += 1
        w.take(took)
        w.step(t)
        st = w.state()
        tgs = st["tgs"] if st else None
        if tgs != said:
            out.append((t, tgs))
            said = tgs
            if tgs:
                if not episodes or episodes[-1]["end"] is not None:
                    episodes.append({"since": st["since"], "at": t, "end": None, "tgs": set()})
                episodes[-1]["tgs"] |= set(tgs)
            elif episodes:
                episodes[-1]["end"] = t
        t += busy.STEP_S
    names = {c["tgid"]: c["tag"] for c in calls if c["tgid"]}
    for e in episodes:
        e["names"] = sorted({names.get(tg, tg)[:24] + ("" if "/" not in tg else " /" + tg.split("/")[1])
                             for tg in e["tgs"]})
    return out, episodes, "%d days%s" % (w.used, ", the day itself among them" if itself else " besides it")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("index", help="a day's index.json")
    ap.add_argument("--window", help="local HH:MM-HH:MM, the calls that started then")
    ap.add_argument("--stress", type=int, default=1, help="lay the calls over themselves this many times")
    ap.add_argument("--tiers", default="", help='e.g. "fire,ems;sheriff,police,law,patrol"')
    ap.add_argument("--history", help="a folder of other days' index.json, as YYYY-MM-DD.json: busy days")
    ap.add_argument("--ratio", type=float, default=busy.RATIO, help="busy: this many times the usual")
    ap.add_argument("--calls", type=int, default=busy.MIN_CALLS, help="busy: at least this many calls in 10 min")
    ap.add_argument("--emergency", help="local HH:MM: the emergency flag on the first call of the first tier then")
    a = ap.parse_args(argv)
    tiers = [[w.strip().lower() for w in g.split(",") if w.strip()] for g in a.tiers.split(";") if g.strip()]
    window = tuple(a.window.split("-")) if a.window else None
    calls = load(a.index, window, a.stress)
    if not calls:
        raise SystemExit("no calls")
    if not _browser.available():
        raise SystemExit("needs Chromium, as the tests do")
    flagged = None
    if a.emergency:
        first = [c for c in sorted(calls, key=lambda c: c["air"])
                 if time.strftime("%H:%M", time.localtime(c["air"])) >= a.emergency
                 and (not tiers or any(w in c["tag"].lower() for w in tiers[0]))]
        if not first:
            raise SystemExit("--emergency: no call then")
        flagged = first[0]
        flagged["emergency"] = True
    timeline, episodes, days = [], [], 0
    if a.history:
        timeline, episodes, days = incident_timeline(calls, a.history, Path(a.index).stem, a.ratio, a.calls)
    js = ("new Promise(r => { " + page_code() + SIM + "\nconst calls = " + json.dumps(calls) + ";\n"
          "FEED.tiers = " + json.dumps(tiers) + ";\n"
          "r(JSON.stringify({ hold: [FEED.holdS, FEED.maxHoldS, FEED.behindS], ends: sim(calls, 'ends'), "
          "seq: sim(calls, 'seq', " + json.dumps(timeline) + "), ranks: calls.map((c) => feedRank(c)) })); })")
    got = json.loads(_browser.evaluate("about:blank", js, settle=0.1))
    hold, max_hold, behind = got["hold"]
    span = time.strftime("%Y-%m-%d %H:%M", time.localtime(calls[0]["air"])) + " to " + \
        time.strftime("%H:%M", time.localtime(calls[-1]["end"]))
    print("%s: %d calls, %s%s; holding %g s, at most %g s" % (
        Path(a.index).name, len(calls), span, ", laid over itself %d times" % a.stress if a.stress > 1 else "",
        hold, max_hold))
    if a.history:
        print("busy days: the usual from %s; busy at %g times it and %d calls in 10 min; %d incident%s" % (
            days, a.ratio, a.calls, len(episodes), "" if len(episodes) == 1 else "s"))
        for e in episodes:
            print("  %s, named %s, to %s: %s" % (
                time.strftime("%H:%M", time.localtime(e["since"])), time.strftime("%H:%M", time.localtime(e["at"])),
                time.strftime("%H:%M", time.localtime(e["end"])) if e["end"] else "the end", "; ".join(e["names"])))
    print("%-12s %13s %8s %8s %8s %10s %10s %9s" % ("", "broken convs", "median", "p95", "most",
                                                    ">= %gs" % max_hold, "held quiet", "saved"))
    for name, key in (("as it ends", "ends"), ("sequenced", "seq")):
        m = measure(calls, got[key], max_hold)
        print("%-12s %5d of %-5d %7.1fs %7.1fs %7.1fs %10d %9.0fs %9d" % (
            name, m["broken"], m["convs"], m["median"], m["p95"], m["most"], m["long"], m["idle"],
            len(got[key].get("saved", []))))
    if got["seq"].get("deferred"):
        print("deferred during an incident: %d calls" % len(got["seq"]["deferred"]))

    def row(ns):
        out = []
        for key in ("ends", "seq"):
            start = dict(got[key]["played"])
            lag = sorted(start[n] - calls[n]["end"] for n in ns if n in start)
            gone = sum(1 for n in ns if n not in start)
            out.append(("%5.1f / %5.1f / %5.1f s" % (lag[len(lag) // 2], lag[min(len(lag) - 1, int(0.95 * len(lag)))],
                                                     lag[-1]) if lag else "%23s" % "none played")
                       + (", %d saved" % gone if gone else ""))
        return out
    groups = []
    if timeline:
        inside = set()
        for c in calls:
            at = c["end"] + 0.6
            now = None
            for t, tgs in timeline:
                if t > at:
                    break
                now = tgs
            if now and c["tgid"] in now:
                inside.add(c["n"])
        groups.append(("in an incident, its talk groups", inside))
    if tiers:
        names = [", ".join(g) for g in tiers] + ["the rest"]
        groups += [(label, {c["n"] for c, k in zip(calls, got["ranks"]) if k == r}) for r, label in enumerate(names)]
    if flagged:
        groups.append(("the emergency, " + flagged["tag"][:16], {flagged["n"]}))
    if groups:
        print("\nbehind the air, median / p95 / most:")
        for label, ns in groups:
            if ns:
                r = row(ns)
                print("  %-32s %5d calls   as it ends %s   sequenced %s" % (label[:32], len(ns), r[0], r[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
