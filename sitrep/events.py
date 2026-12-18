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

from . import geo, places

SEVERITY = ["info", "minor", "moderate", "severe", "extreme"]
TIERS = ("local", "regional", "national", "global")
# The kinds that are a hazard to the people round the station: at moderate
# and up inside the Local ring they are pinned at the top of the list, as
# any event at severe and up is (Scott, 2026-12-08). A Special Weather
# Statement for the station's own county is moderate, and steady P25
# traffic, newer by the minute, had pushed one out of sight.
HAZARD_KINDS = ("weather", "alert", "quake", "tsunami", "volcano", "hazard", "disaster", "incident")
CRAWL_LENGTH = 25


def pinned(ev):
    """Whether an event from the snapshot is kept in sight (the bar under
    the map, or the top of the list): in the Local or Regional ring, and
    severe or extreme, or moderate and a hazard. Regional too since
    2026-12-12 (Scott: "move the Regional advisories to the flanks too"):
    the advisories and statements of the counties round the station
    belonged with the station's own, not in the list among the calls. And
    near a place the unit follows (sitrep/places.py), wherever that is:
    following it is asking to be shown."""
    return ((ev["tier"] in ("local", "regional") or bool(ev.get("near")))
            and (ev["severity"] >= 3 or (ev["severity"] >= 2 and ev["kind"] in HAZARD_KINDS)))


def crawl(events, min_severity=1, length=CRAWL_LENGTH):
    """The crawl's events, from the snapshot, in its order: the nearest
    ring first - Local, Regional, National, then Global - and within each
    the newest first, at min_severity and up, without the Kp index, which
    the bar shows. By time alone, the whole country's small craft
    advisories filled it and the station's own Special Weather Statement,
    198th, never came round (Scott, 2026-12-08)."""
    rank = {t: n for n, t in enumerate(TIERS)}
    evs = [e for e in events if e["severity"] >= min_severity and e["source"] != "swpc_kp"]
    evs.sort(key=lambda e: (rank.get(e["tier"], len(TIERS)), -e["time"]))
    return evs[:length]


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
    counties: list = field(default_factory=list)   # FIPS codes it was placed by, shaded on the map
    states: list = field(default_factory=list)     # the states it is in, postal abbreviations, for the voice
    shape: list = field(default_factory=list)      # its own polygon's rings of (lat, lon), drawn on the map
    figure: dict | None = None      # the number its map badge shows (sources/nws.py figure), or None
    country: str = ""       # a world weather warning's country (sources/wmo.py): placed there, not by distance


def clamp_severity(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        return 0
    return max(0, min(4, n))


class Store:
    def __init__(self, station=None, local_km=150.0, regional_km=1000.0, national_km=2500.0,
                 max_age_hours=24.0, new_seconds=600.0, places=()):
        self.station = station          # (lat, lon) or None
        self.places = list(places)      # the places followed besides (sitrep/places.py)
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

    @staticmethod
    def _mark(ev):
        """Where its marker goes: of its points, the one nearest their
        middle, so an alert for twenty counties is marked among them, in
        one of them, and not on whichever is nearest the station (Scott,
        2026-12-09). Its distance and tier are still the nearest one's."""
        if len(ev.points) < 2:
            return ev.points[0] if ev.points else None
        lat = sum(p[0] for p in ev.points) / len(ev.points)
        lon = sum(p[1] for p in ev.points) / len(ev.points)
        return min(ev.points, key=lambda p: geo.distance_km(lat, lon, *p))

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
            mark = self._mark(ev)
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
                "mark": None if mark is None else [round(mark[0], 4), round(mark[1], 4)],
                "figure": ev.figure,
                "areas": len(ev.points),
                "counties": list(ev.counties),
                "states": list(ev.states),
                "shape": [[list(p) for p in ring] for ring in ev.shape],
                "relayed_by": list(ev.relayed_by),
                "color": ev.color,
                "icon": ev.icon,
                "distance_km": None if d is None else round(d, 1),
                "bearing": None if b is None else round(b),
                "compass": None if b is None else geo.compass(b),
                "tier": tier,
                "country": ev.country,
                "near": places.near(ev, self.places) if self.places else [],
                "first_seen": seen,
                "new": seen is not None and now - seen <= self.new_seconds,
            })
            out[-1]["pinned"] = pinned(out[-1])
        out.sort(key=lambda e: e["time"], reverse=True)
        return out
