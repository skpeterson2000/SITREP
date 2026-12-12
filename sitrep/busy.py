"""Busy days on the P25 system: several talk groups well above their usual,
together (P25-SEQUENCING-PLAN.md, stage 4).

Scott, 2026-12-11, for a bad day: "imagine a school bus accident with
multiple vehicles and injuries involved on icy, wintery roads." Each talk
group's usual is its calls per 10 minutes at that hour of the day, from
the last DAYS days of OP25's recordings: op25_meta's index.json, one a
day, in the recordings folder OP25's Pi serves (`sources.op25.history`).
Only the counts are kept, in the state folder, so each day is fetched
once: at the first start, and after that while OP25 is quiet. The calls now come from Switchboard's feed,
asked once a minute: the same calls, one record each.

A talk group is busy when its last 10 minutes held at least MIN_CALLS
calls and at least RATIO times its usual. Two or more busy together for
SUSTAIN_S is an incident, named in the list; it is over when fewer than
two have been busy for CALM_S. On 2026-12-08 to 12-11, counted this way,
there were 0 to 6 a day; two busy in any one 10-minute window, the plan's
first reading, came 14 to 28 times a day, ordinary busy spells.

While an incident lasts, a display plays its talk groups first and holds
back the routine ones (app.js feedRank, feedDeferred). With fewer than
MIN_DAYS days of recordings, nothing is called busy, and the log says so.
"""

import json
import logging
import statistics
import threading
import time
from collections import Counter
from pathlib import Path

from . import fetch
from .events import Event

log = logging.getLogger(__name__)

WINDOW_S = 600      # the calls counted: the last 10 minutes
SUSTAIN_S = 600     # two or more talk groups busy together this long is an incident
CALM_S = 300        # fewer than two busy this long, and it is over
RATIO = 3.0         # busy: this many times its usual for the hour,
MIN_CALLS = 12      # and at least this many calls in the window
DAYS = 30           # the days the usual is taken from
MIN_DAYS = 3        # fewer full days than this, and nothing is called busy
SHORT_DAY = 0.25    # a day with fewer calls than this share of the median is left out (a receiver down)
STEP_S = 60         # how often Switchboard is asked and the counts looked at
QUIET_S = 120       # OP25 quiet this long: a good moment for the day's fetch
RETRY_S = 600       # a history fetch that failed is tried again after this
SHOWN_S = 1800      # an incident that is over stays in the list this long


def day_counts(records, hour=None):
    """{"tgid|hour": calls} for one day's index.json records."""
    hour = hour or (lambda t: time.localtime(t).tm_hour)
    out = Counter()
    for r in records:
        if isinstance(r, dict) and r.get("tgid") and r.get("air") is not None:
            out["%s|%d" % (r["tgid"], hour(float(r["air"])))] += 1
    return dict(out)


def usual_from(days):
    """{(tgid, hour): calls per 10 min}, averaged over the days given, each
    a day_counts() answer."""
    total = Counter()
    for counts in days:
        total.update(counts)
    n = len(days) * 6
    return {(k.rsplit("|", 1)[0], int(k.rsplit("|", 1)[1])): v / n for k, v in total.items()} if n else {}


def names_said(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class Busy:
    """Watches the P25 calls for an incident: talk groups busy together."""

    def __init__(self, history, switchboard, state_path=None, directory=None, clock=None, getter=None,
                 quiet=None, ratio=RATIO, min_calls=MIN_CALLS, usual_key=None):
        self.history = (history or "").rstrip("/")
        self.switchboard = (switchboard or "").rstrip("/")
        self.state_path = Path(state_path) if state_path else None
        self.directory = directory
        self.clock = clock or time.time
        self.getter = getter or (lambda url: fetch.get(url, timeout=20))
        self.quiet = quiet or (lambda now: True)
        self.ratio = float(ratio)
        self.min_calls = int(min_calls)
        self.usual_key = usual_key or (lambda tg: tg)
        self.days = {}              # "YYYY-MM-DD" -> {"count": n, "by": day_counts()}
        self.usual = None           # usual_from(), or None while there is not enough history
        self.used = 0               # the days it was taken from
        self.loaded_on = None       # the local date the history was last brought up to
        self.next_try = 0.0
        self.said = None            # the last thing logged about the history, said once
        self.live = {}              # (tgid, air) -> tag: the calls of the last WINDOW_S
        self.sb_seq, self.sb_boot = 0, None
        self.run_start = None       # when two or more first stood busy, this run
        self.run_since = None       # the first call of those talk groups then
        self.run_tgs = set()
        self.calm_since = None
        self.incident = None        # {"tgs", "since", "names", "calls", "usual", "ended"}
        self.last = None            # the one before, while it is still shown
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._read_state()

    # --- the history: each talk group's usual ---

    def _read_state(self):
        if not self.state_path or not self.state_path.exists():
            return
        try:
            data = json.loads(self.state_path.read_text())
            self.days = {d: v for d, v in data.get("days", {}).items()
                         if isinstance(v, dict) and isinstance(v.get("by"), dict)}
        except (OSError, ValueError) as e:
            log.warning("P25 busy days: cannot read %s (%s); fetching the history again", self.state_path, e)
            self.days = {}
        self._take_usual()

    def _write_state(self):
        if not self.state_path:
            return
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"days": self.days}))
            tmp.replace(self.state_path)
        except OSError as e:
            log.warning("P25 busy days: cannot write %s: %s", self.state_path, e)

    def _say(self, level, text):
        if text != self.said:
            self.said = text
            log.log(level, "P25 busy days: %s", text)

    def _take_usual(self, today=None):
        """The usual from the newest DAYS full days held, a short day left out."""
        today = today or time.strftime("%Y-%m-%d", time.localtime(self.clock()))
        held = sorted((d for d in self.days if d < today), reverse=True)[:DAYS]
        counts = [self.days[d]["count"] for d in held]
        floor = SHORT_DAY * statistics.median(counts) if counts else 0
        use = [d for d in held if self.days[d]["count"] >= floor]
        self.used = len(use)
        self.usual = usual_from([self.days[d]["by"] for d in use]) if len(use) >= MIN_DAYS else None
        return use

    def load_history(self, now):
        """Brings the history up to yesterday: the days OP25's recordings
        hold that are not counted yet. False when the folder cannot be read."""
        today = time.strftime("%Y-%m-%d", time.localtime(now))
        try:
            listed = json.loads(self.getter(self.history + "/days.json"))
            have = {x["day"]: int(x.get("count") or 0) for x in listed if isinstance(x, dict) and x.get("day")}
        except (fetch.FetchError, ValueError, TypeError, KeyError) as e:
            self._say(logging.WARNING, "cannot read the list of OP25's recordings at %s: %s (asking again in %d min)"
                      % (self.history, e, RETRY_S // 60))
            self.next_try = now + RETRY_S
            return False
        want = sorted((d for d in have if d < today), reverse=True)[:DAYS]
        got = 0
        for d in want:
            if d in self.days:
                continue
            try:
                records = json.loads(self.getter("%s/%s/index.json" % (self.history, d)))
            except (fetch.FetchError, ValueError) as e:
                self._say(logging.WARNING, "cannot read %s's calls: %s (asking again in %d min)" % (d, e, RETRY_S // 60))
                self.next_try = now + RETRY_S
                break
            self.days[d] = {"count": len(records), "by": day_counts(records)}
            got += 1
        else:
            self.loaded_on = today
        self.days = {d: v for d, v in self.days.items() if d in want or d >= today}
        if got:
            self._write_state()
        with self._lock:
            use = self._take_usual(today)
        if self.usual is None:
            self._say(logging.INFO, "%d full day%s of OP25's recordings, %d needed; nothing is called busy yet"
                      % (len(use), "" if len(use) == 1 else "s", MIN_DAYS))
        else:
            self._say(logging.INFO, "each talk group's usual from %d days of OP25's recordings, %s to %s"
                      % (len(use), min(use), max(use)))
        return True

    def _history_due(self, now):
        if not self.history or now < self.next_try:
            return False
        if self.loaded_on is None and not self.days:
            return True             # nothing at all yet: now
        return self.loaded_on != time.strftime("%Y-%m-%d", time.localtime(now)) and self.quiet(now)

    # --- the calls now ---

    def take(self, records):
        """Calls from Switchboard's feed (or the replay): each counted once."""
        with self._lock:
            for r in records:
                if r.get("tgid") and r.get("air") is not None:
                    self.live[(str(r["tgid"]), round(float(r["air"]), 2))] = r.get("tag") or ""

    def poll_switchboard(self):
        """Switchboard's calls since the last asked. One that started again
        numbers from 1, so it is asked again for all it holds."""
        for _ in range(2):
            try:
                got = json.loads(self.getter("%s/api/feed?after=%d&wait=0" % (self.switchboard, self.sb_seq)))
            except (fetch.FetchError, ValueError) as e:
                self._say(logging.WARNING, "cannot reach Switchboard's feed: %s" % e)
                return False
            restarted = self.sb_boot is not None and got.get("boot") != self.sb_boot
            self.sb_boot = got.get("boot")
            if restarted and self.sb_seq:
                self.sb_seq = 0
                continue
            self.take(got.get("clips") or [])
            self.sb_seq = int(got.get("seq") or 0)
            return True
        return False

    def step(self, now):
        """Look at the last WINDOW_S: who is busy, and whether that is an incident."""
        with self._lock:
            self.live = {k: v for k, v in self.live.items() if k[1] >= now - WINDOW_S - STEP_S}
            calls = [(tg, air, tag) for (tg, air), tag in self.live.items() if now - WINDOW_S <= air < now]
            counts = Counter(tg for tg, _, _ in calls)
            tags = {tg: tag for tg, _, tag in sorted(calls, key=lambda c: c[1])}
            if self.usual is None:
                hot = set()
            else:
                hour = time.localtime(now).tm_hour
                hot = {tg for tg, n in counts.items()
                       if n >= self.min_calls and n >= self.ratio * self.usual.get((self.usual_key(tg), hour), 0.0)}
            if len(hot) >= 2:
                if self.run_start is None:
                    self.run_start, self.run_tgs = now, set()
                    self.run_since = min(air for tg, air, _ in calls if tg in hot)
                self.run_tgs |= hot
                self.calm_since = None
                if self.incident is None and now - self.run_start >= SUSTAIN_S:
                    self.incident = {"tgs": set(self.run_tgs), "since": self.run_since, "names": {},
                                     "calls": 0, "usual": 0.0, "ended": None}
                    log.info("P25 busy days: %s busy together since %s", self._named(tags),
                             time.strftime("%H:%M", time.localtime(self.run_since)))
                elif self.incident is not None:
                    self.incident["tgs"] |= hot
            else:
                self.run_start = None
                if self.incident is not None:
                    if self.calm_since is None:
                        self.calm_since = now
                    elif now - self.calm_since >= CALM_S:
                        self.incident["ended"] = self.calm_since
                        log.info("P25 busy days: over, %s to %s",
                                 time.strftime("%H:%M", time.localtime(self.incident["since"])),
                                 time.strftime("%H:%M", time.localtime(self.calm_since)))
                        self.last, self.incident = self.incident, None
                        self.calm_since = None
            if self.incident is not None:
                inc = self.incident
                for tg in inc["tgs"]:
                    if tags.get(tg):
                        inc["names"][tg] = tags[tg]
                inc["calls"] = sum(counts.get(tg, 0) for tg in inc["tgs"])
                hour = time.localtime(now).tm_hour
                inc["usual"] = sum((self.usual or {}).get((self.usual_key(tg), hour), 0.0) for tg in inc["tgs"])
            return hot

    def _named(self, tags, tgs=None):
        tgs = sorted(tgs if tgs is not None else self.run_tgs)
        return names_said(self._label(tg, tags.get(tg, "")) for tg in tgs)

    def _label(self, tg, tag):
        if self.directory is not None:
            try:
                return self.directory.label(int(tg), tag)
            except (ValueError, TypeError):
                pass
        return tag or "talk group %s" % tg

    # --- what the page and the list are told ---

    def state(self):
        """For a display's player: the talk groups to play first, or None."""
        with self._lock:
            inc = self.incident
            return {"tgs": sorted(inc["tgs"]), "since": inc["since"]} if inc else None

    def events(self, now):
        with self._lock:
            shown = [(i, True) for i in [self.incident] if i] + \
                    [(i, False) for i in [self.last] if i and now - i["ended"] < SHOWN_S]
            out = []
            for inc, going in shown:
                names = self._named(inc["names"], inc["tgs"])
                since = time.strftime("%H:%M", time.localtime(inc["since"]))
                if going:
                    title = "%s busy together since %s" % (names, since)
                    summary = ("%d calls on these talk groups in the last 10 min, against a usual %.0f at this hour, "
                               "from %d days of OP25's recordings. While it lasts, a display plays them first and "
                               "holds back the routine talk groups." % (inc["calls"], inc["usual"], self.used))
                else:
                    title = "%s were busy together, %s to %s" % (
                        names, since, time.strftime("%H:%M", time.localtime(inc["ended"])))
                    summary = "Over: fewer than two of them have been busy for %d min." % (CALM_S // 60)
                out.append(Event(id="busy-%d" % int(inc["since"]), source="op25", kind="radio", title=title,
                                 time=inc["since"], severity=2 if going else 0, summary=summary,
                                 expires=None if going else inc["ended"] + SHOWN_S, tier_hint="local"))
            return out

    # --- running ---

    def tick(self, now=None):
        now = self.clock() if now is None else now
        if self._history_due(now):
            self.load_history(now)
        if self.switchboard:
            self.poll_switchboard()
        self.step(now)

    def _run(self):
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                log.exception("P25 busy days: the minute's look failed")
            self._stop.wait(STEP_S)

    def start(self):
        threading.Thread(target=self._run, name="p25-busy", daemon=True).start()

    def stop(self):
        self._stop.set()
