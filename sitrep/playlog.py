"""The P25 play log: what each display played, when, and why.

The sequencing (app.js feedNext) was measured by replaying a day's calls
through it (tools/replay_sequence.py), which says what the rules would do,
not what a display did. Scott, 2026-12-11: "add the play log so we can
measure it live." So a display playing Switchboard's calls tells its own
unit each call it played: when the sound started, by this unit's clock,
and why it was chosen (feedNext's reason), and each call it saved rather
than played, or could not play. They are sent a few at a time to
/api/p25/played and kept here, a file a day (YYYY-MM-DD.jsonl, one call to
a line), for KEEP_DAYS. Nothing leaves the unit.

measure() reads a day back the way the replay measures one: the calls of a
talk group within CONV_S of each other on the air clock are a
conversation, and one is broken when another conversation's call played
in its middle. Each break is put down to the reason the call that broke
in was chosen: "ahead" (a higher rank, on purpose), "emergency", "asked"
(touched in the saved list), "overdue" (waited the 90 s limit), "loose" (no
talk group), or "next" (the hold had run out).
"""
import json
import logging
import re
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

KEEP_DAYS = 30
CONV_S = 10.0               # a conversation, as tools/replay_sequence.py and tangle.py count one
MAX_CALLS = 100             # in one post
WHY = ("emergency", "asked", "overdue", "conversation", "loose", "ahead", "next")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
DISPLAY = re.compile(r"[A-Za-z0-9_-]{1,24}")


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) > 1e11:
        raise ValueError
    return float(v)


def clean(display, call):
    """One call as a display said it, kept to what the log holds, or None."""
    if not isinstance(call, dict):
        return None
    try:
        out = {"display": display,
               "id": str(call.get("id") or "")[:40],
               "tg": str(call.get("tg") or "")[:12],
               "tag": str(call.get("tag") or "")[:80],
               "air": _num(call.get("air")),
               "end": _num(call.get("end"))}
        if call.get("saved"):
            out["saved"] = True
            out["at"] = _num(call.get("at"))
        elif call.get("failed"):
            out["failed"] = str(call["failed"])[:120]
            out["at"] = _num(call.get("at"))
        else:
            out["start"] = _num(call.get("start"))
            out["secs"] = _num(call.get("secs"))
            why = call.get("why")
            out["why"] = why if why in WHY else "next"
        if call.get("emergency"):
            out["emergency"] = True
    except (ValueError, TypeError):
        return None
    return out


class PlayLog:
    def __init__(self, folder, clock=None, keep_days=KEEP_DAYS):
        self.folder = Path(folder)
        self.clock = clock or time.time
        self.keep_days = keep_days
        self._lock = threading.Lock()
        self._pruned = None

    def add(self, display, calls):
        """Keeps a display's calls; how many were taken. A display that
        says no name of its own is "display"."""
        display = display if isinstance(display, str) and DISPLAY.fullmatch(display) else "display"
        if not isinstance(calls, list):
            return 0
        kept = [c for c in (clean(display, x) for x in calls[:MAX_CALLS]) if c is not None]
        if not kept:
            return 0
        by_day = {}
        for c in kept:
            t = c.get("start", c.get("at", c["end"]))
            by_day.setdefault(time.strftime("%Y-%m-%d", time.localtime(t)), []).append(c)
        with self._lock:
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                for day, cs in by_day.items():
                    with open(self.folder / (day + ".jsonl"), "a", encoding="utf-8") as f:
                        for c in cs:
                            f.write(json.dumps(c, separators=(",", ":")) + "\n")
            except OSError as e:
                log.warning("cannot keep the P25 play log in %s: %s", self.folder, e)
                return 0
            self._prune()
        return len(kept)

    def _prune(self):
        today = time.strftime("%Y-%m-%d", time.localtime(self.clock()))
        if self._pruned == today:
            return
        self._pruned = today
        cutoff = time.strftime("%Y-%m-%d", time.localtime(self.clock() - self.keep_days * 86400))
        for p in self.folder.glob("*.jsonl"):
            if DAY.fullmatch(p.stem) and p.stem < cutoff:
                try:
                    p.unlink()
                except OSError as e:
                    log.warning("cannot remove the old play log %s: %s", p, e)

    def days(self):
        with self._lock:
            if not self.folder.is_dir():
                return []
            return sorted((p.stem for p in self.folder.glob("*.jsonl") if DAY.fullmatch(p.stem)), reverse=True)

    def day(self, day):
        """A day's calls, every display's, in the order they were kept."""
        if not DAY.fullmatch(day or ""):
            return []
        out = []
        with self._lock:
            try:
                lines = (self.folder / (day + ".jsonl")).read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
        for line in lines:
            try:
                c = json.loads(line)
            except ValueError:
                continue        # a line cut short by a power cut
            if isinstance(c, dict) and "air" in c and "end" in c:
                out.append(c)
        return out


def _q(xs, f):
    return round(xs[min(len(xs) - 1, int(f * len(xs)))], 1) if xs else None


def _hour(t):
    return time.localtime(t).tm_hour


def measure(calls):
    """Each display's day: calls played, saved and failed; how far behind
    the air (end to start), median, 95th percentile and most; the reasons
    calls were chosen; and the conversations, how many broken and by what."""
    out = {}
    for display in sorted({c.get("display", "display") for c in calls}):
        mine = [c for c in calls if c.get("display", "display") == display]
        played = sorted((c for c in mine if "start" in c), key=lambda c: c["start"])
        # Conversations on the air clock, of every call the display had.
        conv, last, n = {}, {}, 0
        for c in sorted(mine, key=lambda c: c["air"]):
            tg = c.get("tg")
            if tg and tg in last and c["air"] - last[tg]["end"] <= CONV_S:
                conv[id(c)] = conv[id(last[tg])]
            else:
                n += 1
                conv[id(c)] = n
            if tg:
                last[tg] = c
        pos = {id(c): i for i, c in enumerate(played)}
        members = {}
        for c in played:
            members.setdefault(conv[id(c)], []).append(c)
        multi = [m for m in members.values() if len(m) >= 2]
        broken, by, breaks = 0, {}, []
        hours = [{"played": 0, "conversations": 0, "broken_by": {}, "p95": None} for _ in range(24)]
        for m in multi:
            h = hours[_hour(m[0]["start"])]
            h["conversations"] += 1
            lo, hi = min(pos[id(c)] for c in m), max(pos[id(c)] for c in m)
            cut = next((played[i] for i in range(lo, hi + 1) if conv[id(played[i])] != conv[id(m[0])]), None)
            if cut is not None:
                broken += 1
                why = cut.get("why", "next")
                by[why] = by.get(why, 0) + 1
                h["broken_by"][why] = h["broken_by"].get(why, 0) + 1
                breaks.append({"tg": m[0].get("tg"), "tag": m[0].get("tag"), "at": m[0]["start"],
                               "calls": [c.get("id") for c in m], "cut": cut.get("id"), "cut_tag": cut.get("tag"),
                               "why": why})
        per_hour = [[] for _ in range(24)]
        for c in played:
            per_hour[_hour(c["start"])].append(c["start"] - c["end"])
        for h, xs in zip(hours, per_hour):
            h["played"] = len(xs)
            h["p95"] = _q(sorted(xs), 0.95)
        lags = sorted(c["start"] - c["end"] for c in played)
        why = {}
        for c in played:
            why[c.get("why", "next")] = why.get(c.get("why", "next"), 0) + 1
        out[display] = {
            "played": len(played),
            "saved": sum(1 for c in mine if c.get("saved")),
            "failed": sum(1 for c in mine if c.get("failed")),
            "from": played[0]["start"] if played else None,
            "to": played[-1]["start"] if played else None,
            "behind": {"median": _q(lags, 0.5), "p95": _q(lags, 0.95), "most": round(lags[-1], 1) if lags else None},
            "why": why,
            "conversations": len(multi),
            "broken": broken,
            "broken_by": by,
            "hours": hours,         # by the local hour each conversation, and each call, began to play
            "breaks": breaks,       # each broken conversation: its calls, and the call that broke in
        }
    return out
