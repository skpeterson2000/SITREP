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
import _browser  # noqa: E402

CONV_S = 10.0       # the conversations counted, as tangle.py counts them


def page_code():
    """FEED, feedNext and feedRank, as the display has them."""
    src = (ROOT / "sitrep" / "static" / "app.js").read_text()
    parts = [re.search(r"^const FEED = \{.*?\};$", src, re.S | re.M),
             re.search(r"^function feedNext\(.*?^\}$", src, re.S | re.M),
             re.search(r"^function feedRank\(.*?^\}$", src, re.S | re.M)]
    if not all(parts):
        raise SystemExit("cannot find FEED, feedNext and feedRank in app.js")
    return "\n".join(p.group(0) for p in parts)


SIM = r"""
function sim(calls, mode) {
  const ARRIVE = 0.6, GAP = 1.5, CATCH = 0.3, CATCH_AT = 3;
  let i = 0, t = calls.length ? calls[0].end + ARRIVE : 0, conv = null, lastEnd = -1e9, lastTg = null;
  const q = [], played = [];
  let idle = 0;
  while (i < calls.length || q.length) {
    while (i < calls.length && calls[i].end + ARRIVE <= t) q.push({ rec: calls[i++], ready: true });
    if (!q.length) { t = calls[i].end + ARRIVE; continue; }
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
  return { played, idle };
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("index", help="a day's index.json")
    ap.add_argument("--window", help="local HH:MM-HH:MM, the calls that started then")
    ap.add_argument("--stress", type=int, default=1, help="lay the calls over themselves this many times")
    ap.add_argument("--tiers", default="", help='e.g. "fire,ems;sheriff,police,law,patrol"')
    a = ap.parse_args(argv)
    tiers = [[w.strip().lower() for w in g.split(",") if w.strip()] for g in a.tiers.split(";") if g.strip()]
    window = tuple(a.window.split("-")) if a.window else None
    calls = load(a.index, window, a.stress)
    if not calls:
        raise SystemExit("no calls")
    if not _browser.available():
        raise SystemExit("needs Chromium, as the tests do")
    js = ("new Promise(r => { " + page_code() + SIM + "\nconst calls = " + json.dumps(calls) + ";\n"
          "FEED.tiers = " + json.dumps(tiers) + ";\n"
          "r(JSON.stringify({ hold: [FEED.holdS, FEED.maxHoldS], ends: sim(calls, 'ends'), "
          "seq: sim(calls, 'seq'), ranks: calls.map((c) => feedRank(c)) })); })")
    got = json.loads(_browser.evaluate("about:blank", js, settle=0.1))
    hold, max_hold = got["hold"]
    span = time.strftime("%Y-%m-%d %H:%M", time.localtime(calls[0]["air"])) + " to " + \
        time.strftime("%H:%M", time.localtime(calls[-1]["end"]))
    print("%s: %d calls, %s%s; holding %g s, at most %g s" % (
        Path(a.index).name, len(calls), span, ", laid over itself %d times" % a.stress if a.stress > 1 else "",
        hold, max_hold))
    print("%-12s %13s %8s %8s %8s %10s %10s" % ("", "broken convs", "median", "p95", "most",
                                               ">= %gs" % max_hold, "held quiet"))
    for name, key in (("as it ends", "ends"), ("sequenced", "seq")):
        m = measure(calls, got[key], max_hold)
        print("%-12s %5d of %-5d %7.1fs %7.1fs %7.1fs %10d %9.0fs" % (
            name, m["broken"], m["convs"], m["median"], m["p95"], m["most"], m["long"], m["idle"]))
    if tiers:
        names = [", ".join(g) for g in tiers] + ["the rest"]
        print("\nbehind the air by rank, median / p95 / most:")
        for r, label in enumerate(names):
            ns = {c["n"] for c, k in zip(calls, got["ranks"]) if k == r}
            if not ns:
                continue
            row = []
            for key in ("ends", "seq"):
                start = dict(got[key]["played"])
                lag = sorted(start[n] - calls[n]["end"] for n in ns)
                row.append("%5.1f / %5.1f / %5.1f s" % (lag[len(lag) // 2], lag[min(len(lag) - 1, int(0.95 * len(lag)))],
                                                       lag[-1]))
            print("  %-28s %4d calls   as it ends %s   sequenced %s" % (label[:28], len(ns), row[0], row[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
