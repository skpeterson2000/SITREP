"""Turning the settings into running sources: every feed URL the event
list fetches. The radar (radar.py), the snow and ice (snowice.py) and the
road conditions (roads.py) fetch their own; DESIGN.md's What leaves a unit
lists them all."""

import functools
import re
import time

from . import songbirds
from .fetch import FetchError
from .fetch import get as fetch_get
from .sources import Source, eonet, ghost, jtwc, landslides, nhc, nws, songbird, rss, s2, swpc, tsunami, usgs, volcano, wmo

NWS_LEVEL = {"unknown": 0, "minor": 1, "moderate": 2, "severe": 3, "extreme": 4}
GDACS_LEVEL = {"green": 1, "orange": 3, "red": 4}
# At startup the sources ask one after another, STAGGER_S apart, not all
# in the same second: a burst of twenty connections over a Pi's wifi got
# the largest download (S2's feed) reset more often than not.
STAGGER_S = 2.0
NAME = re.compile(r"^[a-z0-9_-]{1,32}$")
BUILTIN = {"usgs", "nws", "swpc", "swpc_kp", "eonet", "gdacs", "ghost", "songbird", "usgs_volcano", "gvp",
           "s2_wire", "s2_cip", "wmo", "ntwc", "ptwc", "landslides", "nhc", "jtwc"}


def songbird_url(where):
    """SongBird's alerts address, or a function that answers it at each fetch
    when the SongBird is the one heard on the network (sitrep/songbirds.py)."""
    if not callable(where):
        return songbird.url(where)

    def now():
        try:
            return songbird.url(songbirds.resolve(where))
        except songbirds.NotHeard as e:
            raise FetchError(str(e))
    return now


def build(cfg, store, getter=None, clock=None, watchers=None, finder=None):
    watchers = watchers or {}
    s = cfg["sources"]
    out = []

    def add(name, label, url, parse, interval, headers=None, conditional=False, group="", get=None):
        out.append(Source(name, label, url, parse, interval, store,
                          headers=headers, getter=get or getter, clock=clock,
                          on_events=watchers.get(name), conditional=conditional, group=group))

    if s["usgs"]["enabled"]:
        feed = s["usgs"]["feed"]
        if feed not in {"%s_%s" % (m, p) for m in ("significant", "4.5", "2.5", "1.0", "all")
                        for p in ("hour", "day", "week", "month")}:
            raise ValueError("sources.usgs.feed %r is not a USGS summary feed" % feed)
        add("usgs", "Quakes", usgs.FEED % feed, usgs.parse, s["usgs"]["interval"], group="quakes",
            # An hour or day feed forgets a great earthquake while the world
            # is still reading of it: the week's strong ones are added.
            get=usgs.with_week(getter or fetch_get) if feed.endswith(("_hour", "_day")) else None)
    if s["tsunami"]["enabled"]:
        # One switch, the two warning centers' feeds (sources/tsunami.py).
        # They share the earthquakes' chip on the bar, "Quakes 3": a chip
        # of their own took the bar to a third row on a 1024 by 600 screen.
        for name, label in (("ntwc", "Tsunami US"), ("ptwc", "Tsunami Pacific")):
            add(name, label, tsunami.URLS[name], functools.partial(tsunami.parse, source=name),
                s["tsunami"]["interval"], group="quakes",
                # A message with no entry in the feed: its text is fetched too.
                get=tsunami.with_bulletin(getter or fetch_get))
    if s["nws"]["enabled"]:
        n = s["nws"]
        floor = NWS_LEVEL.get(str(n["min_severity"]).lower(), 1)
        area = str(n.get("area") or "")
        add("nws", "NWS", nws.url(area),
            functools.partial(nws.parse, min_severity=floor,
                              unplaced_tier="regional" if area.strip() else "global"),
            n["interval"], headers=nws.HEADERS, group="weather")
    if s["nhc"]["enabled"]:
        # The Hurricane Center's storms share the Weather Service's chip on
        # the bar, "Weather 2" ("Weather 3" with the typhoons'). Each storm's track, cone, wind field,
        # warnings, surge and surge warnings are fetched with the list, once an advisory (sources/nhc.py).
        add("nhc", "Hurricanes", nhc.URL, nhc.parse, s["nhc"]["interval"], group="weather",
            get=nhc.with_graphics(getter or fetch_get))
    if s["jtwc"]["enabled"]:
        # The typhoons and cyclones of the rest of the world's seas, on the
        # same chip. A storm's data file and overlay are fetched with the
        # feed, once a warning (sources/jtwc.py).
        add("jtwc", "Typhoons", jtwc.URL, jtwc.parse, s["jtwc"]["interval"], group="weather",
            get=jtwc.with_files(getter or fetch_get, clock or time.time))
    if s["swpc"]["enabled"]:
        add("swpc_kp", "Kp", swpc.KP_URL, swpc.parse_kp, s["swpc"]["interval"])
        add("swpc", "Space wx", swpc.ALERTS_URL, swpc.parse_alerts, s["swpc"]["interval"])
    if s["eonet"]["enabled"]:
        add("eonet", "EONET", eonet.URL % int(s["eonet"]["days"]), eonet.parse,
            s["eonet"]["interval"])
    if s["wmo"]["enabled"]:
        w = s["wmo"]
        add("wmo", "World wx", wmo.URL,
            functools.partial(wmo.parse, min_severity=wmo.LEVEL[str(w["min_severity"]).lower()],
                              countries=tuple(sorted({p["country"] for p in cfg.get("places") or []
                                                      if p["country"]}))),
            w["interval"], conditional=True)
    if s["gdacs"]["enabled"]:
        g = s["gdacs"]
        add("gdacs", "GDACS", rss.GDACS_URL,
            functools.partial(rss.parse_gdacs,
                              min_level=GDACS_LEVEL.get(str(g["min_alert"]).lower(), 1),
                              wildfire_min_level=GDACS_LEVEL.get(
                                  str(g["wildfire_min_alert"]).lower(), 3)),
            g["interval"], group="disasters")
    if s["landslides"]["enabled"]:
        # With GDACS on too, the two share a chip on the bar, "Disasters 2".
        add("landslides", "Landslides", landslides.URL, landslides.parse, s["landslides"]["interval"],
            group="disasters",
            # The search sometimes answers with nothing: it is asked again.
            get=landslides.steady(getter or fetch_get))
    if s["volcano"]["enabled"]:
        add("usgs_volcano", "Volcanoes", volcano.HANS_URL, volcano.parse_hans,
            s["volcano"]["interval"])
    if s["gvp"]["enabled"]:
        add("gvp", "GVP weekly", volcano.GVP_URL, volcano.parse_gvp, s["gvp"]["interval"])
    # S2's feed is 8.5 MB and its KMZ is rebuilt once a day: both are
    # fetched only when they have changed.
    if s["s2_wire"]["enabled"]:
        w = s["s2_wire"]
        add("s2_wire", "S2 Wire", s2.WIRE_URL,
            functools.partial(s2.parse_wire, days=float(w["days"])), w["interval"],
            conditional=True)
    if s["s2_cip"]["enabled"]:
        c = s["s2_cip"]
        add("s2_cip", "S2 incidents", s2.CIP_URL,
            functools.partial(s2.parse_cip, days=float(c["days"])), c["interval"],
            conditional=True)
    if s["ghost"]["enabled"]:
        base = str(s["ghost"]["url"])
        if not base.startswith(("http://", "https://")):
            raise ValueError("sources.ghost.url must start with http:// or https://")
        add("ghost", "GhostNet", ghost.url(base), ghost.parse, s["ghost"]["interval"])
    if s["songbird"]["enabled"]:
        base = str(s["songbird"]["url"])
        if base.strip() != songbirds.AUTO and not base.startswith(("http://", "https://")):
            raise ValueError("sources.songbird.url must be \"auto\" or start with http:// or https://")
        add("songbird", "NOAA radio", songbird_url(songbirds.address(base, cfg["songbird"]["from"], finder)),
            songbird.parse, s["songbird"]["interval"])
    for f in cfg["feeds"]:
        if not f["enabled"]:
            continue
        name = f["name"]
        if not NAME.match(name) or name in BUILTIN:
            raise ValueError("feed name %r: use lower-case letters, digits, - or _,"
                             " and not a built-in source's name" % name)
        if not str(f["url"]).startswith(("https://", "http://")):
            raise ValueError("feed %r: url must start with https:// or http://" % name)
        words = list(f["words"]) + (list(rss.BREAKING) if f["breaking"] else [])
        add(name, f["label"] or name, f["url"],
            functools.partial(rss.parse_feed, name=name, kind=f["kind"], tier=f["tier"],
                              severity=int(f["severity"]), keep=rss.matcher(words),
                              max_age=float(f["max_age_hours"]) * 3600.0),
            f["interval"], group=str(f["kind"]))
    names = [x.name for x in out]
    if len(names) != len(set(names)):
        raise ValueError("two sources share a name: %s" % names)
    if getter is None:          # the network's own getter: a demo's starts at once
        for i, src in enumerate(out):
            src.first_wait = i * STAGGER_S
    return out
