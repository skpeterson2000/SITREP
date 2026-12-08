"""Events, and the store that holds the current picture.

Every source turns what it fetched into Events of one shape. Each fetch
returns that source's whole current set, so the store replaces a source's
events wholesale on a good fetch and keeps the last good set on a bad one:
a feed that goes down leaves its last picture up, marked stale, rather than
an empty map that looks like a quiet day.
"""

import threading
import time
from dataclasses import dataclass, field

from . import geo

SEVERITY = ["info", "minor", "moderate", "severe", "extreme"]
TIERS = ("local", "regional", "national", "global")


@dataclass
class Event:
    id: str                 # unique within the source
    source: str             # the source's name, e.g. "usgs"
    kind: str               # quake, weather, space, hazard, disaster, news, logistics...
    title: str
    time: float             # when it happened or was issued, epoch seconds
    severity: int = 0       # 0 info .. 4 extreme, see SEVERITY
    points: list = field(default_factory=list)   # [(lat, lon), ...], may be empty
    summary: str = ""
    place: str = ""
    url: str = ""
    expires: float | None = None   # epoch seconds, or None to use the age limit
    tier_hint: str | None = None   # the tier for an event with no points
    relayed_by: list = field(default_factory=list)   # GhostNet: stations heard relaying it
    color: str = ""         # a talkgroup's color from OP25's Smart Colors, "" for none
    icon: str = ""          # the source's own map symbol, /api/icons/<key>.png; "" for a dot


def clamp_severity(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        return 0
    return max(0, min(4, n))


class Store:
    def __init__(self, station=None, local_km=150.0, regional_km=1000.0, national_km=2500.0,
                 max_age_hours=24.0, new_seconds=600.0):
        self.station = station          # (lat, lon) or None
        self.local_km = float(local_km)
        self.regional_km = float(regional_km)
        self.national_km = float(national_km)
        self.max_age = float(max_age_hours) * 3600.0
        self.new_seconds = float(new_seconds)
        self._lock = threading.Lock()
        self._by_source = {}            # source -> {id: Event}
        self._first_seen = {}           # (source, id) -> epoch seconds

    def replace(self, source, events, now=None):
        """Take a source's whole current set from one good fetch."""
        now = time.time() if now is None else now
        fresh = {}
        for ev in events:
            ev.severity = clamp_severity(ev.severity)
            ev.points = [p for p in ev.points if geo.valid_position(*p)]
            fresh[ev.id] = ev
        with self._lock:
            # A source's first set is the picture as SITREP found it, not
            # news: None marks those, so only later arrivals are "new".
            baseline = source not in self._by_source
            self._by_source[source] = fresh
            for eid in fresh:
                self._first_seen.setdefault((source, eid), None if baseline else now)
            keep = {(source, eid) for eid in fresh}
            self._first_seen = {k: v for k, v in self._first_seen.items()
                                if k[0] != source or k in keep}

    def count(self, source, now=None):
        """How many of a source's events are shown now: expired and aged-out
        ones are held but not counted, so a chip never claims what the
        page does not show."""
        now = time.time() if now is None else now
        with self._lock:
            return sum(1 for ev in self._by_source.get(source, {}).values() if self.live(ev, now))

    def _place(self, ev):
        """Where an event goes on the map, its distance from the station and
        its tier. The nearest of its points decides: a warning that covers
        twenty counties is local if one of them is."""
        if not ev.points:
            return None, None, None, ev.tier_hint or "global"
        if self.station is None:
            lat, lon = ev.points[0]
            return (lat, lon), None, None, "global"
        best = min(ev.points, key=lambda p: geo.distance_km(*self.station, *p))
        d = geo.distance_km(*self.station, *best)
        b = geo.bearing_deg(*self.station, *best)
        if d <= self.local_km:
            tier = "local"
        elif d <= self.regional_km:
            tier = "regional"
        elif d <= self.national_km:
            tier = "national"
        else:
            tier = "global"
        return best, d, b, tier

    def live(self, ev, now):
        if ev.expires is not None:
            return ev.expires > now
        return now - ev.time <= self.max_age

    def snapshot(self, now=None):
        """The current picture, newest first, as plain dicts for the page."""
        now = time.time() if now is None else now
        with self._lock:
            evs = [ev for src in self._by_source.values() for ev in src.values()]
            first = dict(self._first_seen)
        out = []
        for ev in evs:
            if not self.live(ev, now):
                continue
            pos, d, b, tier = self._place(ev)
            seen = first.get((ev.source, ev.id))
            out.append({
                "key": ev.source + ":" + ev.id,
                "source": ev.source,
                "kind": ev.kind,
                "title": ev.title,
                "summary": ev.summary,
                "place": ev.place,
                "url": ev.url,
                "time": ev.time,
                "expires": ev.expires,
                "severity": ev.severity,
                "severity_name": SEVERITY[ev.severity],
                "lat": None if pos is None else round(pos[0], 4),
                "lon": None if pos is None else round(pos[1], 4),
                "areas": len(ev.points),
                "relayed_by": list(ev.relayed_by),
                "color": ev.color,
                "icon": ev.icon,
                "distance_km": None if d is None else round(d, 1),
                "bearing": None if b is None else round(b),
                "compass": None if b is None else geo.compass(b),
                "tier": tier,
                "first_seen": seen,
                "new": seen is not None and now - seen <= self.new_seconds,
            })
        out.sort(key=lambda e: e["time"], reverse=True)
        return out
