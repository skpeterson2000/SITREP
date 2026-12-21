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


# The world's worst, kept in sight wherever they are (Scott, 2026-12-18,
# of a magnitude 7 east of Hokkaido that was in the list and nowhere else:
# "significant enough to follow, to me. I see no mechanism to add those or
# remove those"). Beyond the Regional ring, an extreme earthquake (magnitude
# 7, or PAGER red), volcano or disaster (GDACS red), and a tsunami Warning,
# Advisory or Threat. Not the weather: the country has an extreme warning
# somewhere most days, and the world's are two hundred an hour.
WORLD_KINDS = ("quake", "volcano", "disaster")
# An event followed by hand is kept this long, in or out of its feed.
FOLLOW_DAYS = 7


def world(ev):
    """Whether an event from the snapshot is one of the world's worst."""
    if ev["tier"] in ("local", "regional") or ev.get("near"):
        return False
    if ev["kind"] == "tsunami":
        return ev["severity"] >= 3
    return ev["severity"] >= 4 and ev["kind"] in WORLD_KINDS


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
    # A tropical cyclone's forecast (sources/nhc.py), drawn on the map:
    # {"points": [{"lat", "lon", "h", "t", "kt", "post", and "radii":
    # [{"kt", "nm": [NE, SE, SW, NW]}] where forecast}], "cone": rings
    # of (lat, lon), "wind": [{"kt", "ring", "nm"}], its wind field now,
    # "surge": [{"name", "ft", "line" or "rings"}], its peak storm surge,
    # "warn": [{"what", "line"}], the watches and warnings on the coast,
    # "flood": [{"what", "rings"}], the storm surge watch and warning areas,
    # "floodmap": {"bin", "adv", "issued"} where NHC has a flooding map,
    # "past": [{"lat", "lon", "t", "kt", "says", "post"}], where it has
    # been, the oldest first},
    # or None. One of JTWC's (sources/jtwc.py) has the points, each with
    # its "letter" and "says", the wind, and "swath": its danger swath's
    # rings, in the cone's place, its "past" the same, and "fix":
    # {"lat", "lon", "t", "by"}, its newest satellite fix.
    track: dict | None = None
    country: str = ""       # a world weather warning's country (sources/wmo.py): placed there, not by distance
    # The particulars for the detail card, by the kind of event: rows of
    # {"label", "text"} or {"label", "time"} (epoch seconds, written in
    # the display's own time). Not in the picture every display polls:
    # asked for one event at a time (Store.detail, /api/detail).
    details: list = field(default_factory=list)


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
        # Followed by hand: key -> {"at": when, "event": the Event as last
        # seen}, kept FOLLOW_DAYS whether or not its feed still has it.
        self._follows = {}
        # One of the world's worst taken off the bar by hand: key -> when.
        self._off = {}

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
            for eid, ev in fresh.items():       # a followed event's latest copy
                f = self._follows.get(source + ":" + eid)
                if f is not None:
                    f["event"] = ev

    def follow(self, key, now=None):
        """Keep an event in sight, for FOLLOW_DAYS or until unfollow. False
        when the picture has no such event."""
        now = time.time() if now is None else now
        source, _, eid = str(key).partition(":")
        with self._lock:
            ev = self._by_source.get(source, {}).get(eid)
            if ev is None and key in self._follows:
                return True
            if ev is None:
                return False
            self._follows[key] = {"at": now, "event": ev}
            self._off.pop(key, None)
        return True

    def unfollow(self, key, now=None):
        """Stop following an event; or, for one of the world's worst that
        was on the bar by itself, take it off."""
        now = time.time() if now is None else now
        with self._lock:
            if self._follows.pop(key, None) is None:
                self._off[key] = now

    def flood_maps(self):
        """{NHC bin: which advisory's} for the storms that have a
        potential storm surge flooding map now (surgemap.py)."""
        with self._lock:
            out = {}
            for ev in self._by_source.get("nhc", {}).values():
                fm = (ev.track or {}).get("floodmap")
                if fm and fm.get("bin"):
                    out[fm["bin"]] = "%s-%s" % (fm.get("adv") or "", int(fm.get("issued") or 0))
            return out

    def detail(self, key):
        """An event's particulars for its detail card, or None when the
        picture has no such event: one it holds, or a followed one's copy."""
        source, _, eid = str(key).partition(":")
        with self._lock:
            ev = self._by_source.get(source, {}).get(eid)
            if ev is None and key in self._follows:
                ev = self._follows[key]["event"]
            return None if ev is None else [dict(d) for d in ev.details]

    def follows(self):
        """What is followed and what was taken off, for sitrep/follow.py
        to keep: ({key: {"at", "event"}}, {key: when})."""
        with self._lock:
            return ({k: dict(v) for k, v in self._follows.items()}, dict(self._off))

    def set_follows(self, followed, off=None):
        with self._lock:
            self._follows = {k: dict(v) for k, v in followed.items()}
            self._off = dict(off or {})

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
        # A storm whose cone or wind field takes in the station is the
        # station's own, however far off its center still is: the
        # distance stays the center's.
        if d <= self.local_km or geo.inside(*self.station, places.storm_rings(ev.track)):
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
        limit = FOLLOW_DAYS * 86400.0
        with self._lock:
            self._follows = {k: f for k, f in self._follows.items() if now - f["at"] <= limit}
            self._off = {k: t for k, t in self._off.items() if now - t <= 2 * limit}
            evs = [ev for src in self._by_source.values() for ev in src.values()]
            have = {ev.source + ":" + ev.id for ev in evs}
            # A followed event its feed has dropped: the copy last seen.
            held = [f["event"] for k, f in self._follows.items() if k not in have]
            followed, off = set(self._follows), set(self._off)
            first = dict(self._first_seen)
        held_keys = {ev.source + ":" + ev.id for ev in held}
        out = []
        for ev in evs + held:
            if ev.source + ":" + ev.id not in followed and not self.live(ev, now):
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
                "track": ev.track,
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
            row = out[-1]
            # Why it is kept in sight: "near" the station or a followed
            # place, "followed" by hand, or one of the "world"'s worst.
            row["followed"] = row["key"] in followed
            row["held"] = row["key"] in held_keys
            row["pin"] = ("near" if pinned(row) else "followed" if row["followed"]
                          else "world" if world(row) and row["key"] not in off else None)
            row["pinned"] = row["pin"] is not None
        out.sort(key=lambda e: e["time"], reverse=True)
        return out
