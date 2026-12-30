"""The settings the page may change, and saving them to sitrep.toml.

The Settings dialog changes the station, the display, which public feeds
are on, the GhostNet, P25 and SongBird links, and the operator's own
[[feeds]]; the SongBird window's Tune writes the [listen] station's
frequency, mode and squelch. The dialog never reaches
station.receive_only, [report], any allow_from or [server]: a page that
could switch on transmitting, or widen who may change things, would undo
the hard switches above it. Those stay hand edits, and a field
not named in FIELDS below is refused, whatever a request asks.

A save is all or nothing. The new text is read back with tomllib, every
changed value must come back as asked, and the whole file must still load
and build its sources, before anything is written. Then the old file is
kept as sitrep.toml.bak and the new one swapped in whole. With no
sitrep.toml yet, the first save starts from sitrep.example.toml, so the
new file keeps every comment explaining the settings. After a save from
the dialog SITREP restarts itself to take the file up (sitrep.py); Tune's
has already taken effect.
"""

import logging
import os
import re
import shutil
import tempfile
import threading
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from . import catalog, config, incidents, listen, tomledit
from . import places
from .events import Store

log = logging.getLogger("sitrep.settings")

# A feed added as "Breaking news only" keeps its headlines this long: a
# crash or a road closed is news for a shift, and the stations' feeds hold
# items for one to two days.
BREAKING_HOURS = 12

# The public feeds, as the dialog names them.
PUBLIC = {
    "usgs": "Earthquakes (USGS)",
    "tsunami": "Tsunami bulletins (NOAA's warning centers)",
    "nws": "Weather alerts (NWS)",
    "nhc": "Tropical storms and hurricanes (NHC)",
    "jtwc": "Typhoons and cyclones of the western Pacific, Indian Ocean and South Pacific (JTWC)",
    "swpc": "Space weather (NOAA SWPC)",
    "eonet": "Natural events (NASA EONET)",
    "gdacs": "Disasters (GDACS)",
    "wmo": "The world's weather warnings (WMO; for personal, non-commercial use)",
    "landslides": "Deadly landslides, from the world's headlines (Google News; for personal, non-commercial use)",
    "volcano": "US volcanoes (USGS)",
    "gvp": "World volcanoes, weekly (Smithsonian)",
    "s2_wire": "The Wire, S2's news brief (S2 Underground)",
    "s2_cip": "Incidents from S2's GhostMaps (S2 Underground)",
    "s2_maps": "Keep a copy of every GhostMaps map, about 160 MB (S2 Underground)",
}
TIERS = ("local", "regional", "national", "global")


class Invalid(ValueError):
    pass


def _text(n, required=False):
    def clean(v, field):
        if not isinstance(v, str):
            raise Invalid("%s must be text" % field)
        v = " ".join(v.split())         # no line breaks or control characters
        if required and not v:
            raise Invalid("%s cannot be empty" % field)
        if len(v) > n:
            raise Invalid("%s is longer than %d characters" % (field, n))
        return v
    return clean


def _whole(lo, hi):
    def clean(v, field):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v):
            raise Invalid("%s must be a whole number" % field)
        if not lo <= v <= hi:
            raise Invalid("%s must be from %d to %d" % (field, lo, hi))
        return int(v)
    return clean


def _boolean(v, field):
    if not isinstance(v, bool):
        raise Invalid("%s must be on or off" % field)
    return v


def _choice(*options):
    def clean(v, field):
        if v not in options:
            raise Invalid("%s must be one of %s" % (field, ", ".join(options)))
        return v
    return clean


def _url(v, field):
    v = _text(300, required=True)(v, field)
    u = urlsplit(v)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise Invalid("%s must be an http:// or https:// address" % field)
    return v


def _mhz(v, field):
    try:
        return listen.tuning(v, "wfm")[0]
    except listen.Invalid as e:
        raise Invalid("%s: %s" % (field, e))


def _squelch(v, field):
    try:
        return listen.squelch_value(v)
    except listen.Invalid as e:
        raise Invalid("%s: %s" % (field, e))


def _url_or_empty(v, field):
    if isinstance(v, str) and not v.strip():
        return ""
    return _url(v, field)


def _auto_or_url(v, field):
    """ "auto", or empty, is the SongBird [songbird] chooses; else an address."""
    if isinstance(v, str) and v.strip() in ("", "auto"):
        return "auto"
    return _url(v, field)


FIELDS = {
    "station.name": _text(40),
    "display.units": _choice("mi", "km"),
    "display.local_km": _whole(1, 20000),
    "display.regional_km": _whole(1, 20000),
    "display.national_km": _whole(1, 20000),
    "display.ticker_min_severity": _whole(0, 4),
    "display.hints": _boolean,
    "display.cloud_relief": _whole(*config.CLOUD_RELIEF),
    "display.wind_motion": _boolean,
    "rotation.seconds": _whole(*config.ROTATION_SECONDS),
    # Whether to ask GitHub; where it asks (updates.repo, the program this
    # unit would run next) stays a hand edit.
    "updates.check": _boolean,
    "sources.ghost.enabled": _boolean,
    "sources.ghost.url": _url,
    "sources.op25.enabled": _boolean,
    "sources.op25.url": _url,
    "sources.op25.stream_url": _url_or_empty,
    "sources.op25.switchboard": _url_or_empty,
    "sources.op25.meter": _boolean,
    "sources.songbird.enabled": _boolean,
    "sources.songbird.url": _auto_or_url,
    # Which SongBird "auto" means (sitrep/songbirds.py): one on the network, or this unit's.
    "songbird.from": _choice("network", "unit"),
    "songbird.machine": _text(64),
    "sources.songbird.meter": _boolean,
    # Written by the SongBird window's Tune, which retunes the station live.
    "listen.freq_mhz": _mhz,
    "listen.mode": _choice(*listen.MODES),
    "listen.squelch": _squelch,
}
FIELDS.update({"sources.%s.enabled" % k: _boolean for k in PUBLIC})
FIELDS.update({"rotation.%s" % k: _boolean for k in config.ROTATION_MAPS})
FIELDS.update({"sirens.%s" % k: _boolean for k in config.SIRENS})
# Not a key in the file: a grid square or "lat, lon", written as
# station.lat and station.lon.
WHERE = "station.where"


def _dig(d, path):
    for part in path.split("."):
        if not isinstance(d, dict) or part not in d:
            return None
        d = d[part]
    return d


def _feed_name(label, taken):
    base = re.sub(r"[^a-z0-9_-]+", "-", label.lower()).strip("-")[:28] or "feed"
    name, n = base, 1
    while name in taken or name in catalog.BUILTIN:
        n += 1
        name = "%s-%d" % (base, n)
    return name


class Editor:
    def __init__(self, path, example=None):
        self.path = Path(path)
        self.example = Path(example) if example else None
        self.lock = threading.Lock()

    def _text(self):
        if self.path.exists():
            return self.path.read_text(encoding="utf-8")
        if self.example is not None and self.example.exists():
            return self.example.read_text(encoding="utf-8")
        return ""

    def view(self):
        """What the dialog shows: the file as it is now, hand edits and all."""
        cfg = config.load(self.path)
        values = {f: _dig(cfg, f) for f in FIELDS}
        st = cfg["station"]
        values[WHERE] = ("" if st.get("lat") is None or st.get("lon") is None
                         else "%s, %s" % (st["lat"], st["lon"]))
        return {
            "file": str(self.path),
            "values": values,
            "public": [{"key": k, "label": v} for k, v in PUBLIC.items()],
            "feeds": [{k: f.get(k) for k in ("name", "label", "url", "kind", "tier", "enabled",
                                             "breaking", "words", "max_age_hours")}
                      for f in cfg["feeds"]],
            "places": [dict(p) for p in cfg["places"]],
            "countries": sorted(name for name, _, _ in places.countries().values()),
        }

    def save(self, body, client=""):
        """Make the changes the dialog sent, all of them or none. Returns
        the names of what changed; an empty list writes nothing."""
        with self.lock:
            return self._save(body, client)

    def _save(self, body, client):
        changes = body.get("set") or {}
        ops = body.get("feeds") or []
        place_ops = body.get("places") or []
        if not isinstance(changes, dict) or not isinstance(ops, list) or not isinstance(place_ops, list):
            raise Invalid("send {\"set\": {...}, \"feeds\": [...], \"places\": [...]}")
        text = self._text()
        try:
            before = tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            raise Invalid("%s does not read as TOML now (%s); fix it by hand first"
                          % (self.path.name, e))

        want = {}
        for field, value in changes.items():
            if field == WHERE:
                try:
                    pos = incidents.where(value if isinstance(value, str) else "")
                except incidents.Invalid as e:
                    raise Invalid("station position: %s" % e)
                if pos is None:
                    raise Invalid("station position: give a grid square or lat, lon")
                want["station.lat"] = round(pos[0], 5)
                want["station.lon"] = round(pos[1], 5)
            elif field in FIELDS:
                want[field] = FIELDS[field](value, field)
            else:
                raise Invalid("the page may not change %s; edit %s by hand"
                              % (field, self.path.name))

        try:
            for field, value in want.items():
                text = tomledit.set_value(text, field, value)
            text, feeds_want = self._feeds(text, before, ops)
            text, places_want = self._places(text, before, place_ops)
        except tomledit.Unsupported as e:
            raise Invalid("%s says this in a way the page cannot change (%s);"
                          " edit it by hand" % (self.path.name, e))

        try:
            after = tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            raise Invalid("that change would not read back cleanly from %s (%s);"
                          " nothing was written" % (self.path.name, e))
        for field, value in want.items():
            if _dig(after, field) != value:
                raise Invalid("%s did not read back as asked; nothing was written" % field)
        got = [(f.get("name"), f.get("url"), f.get("enabled", True))
               for f in after.get("feeds") or []]
        if got != feeds_want:
            raise Invalid("the feeds did not read back as asked; nothing was written")
        if [p.get("name") for p in after.get("places") or []] != places_want:
            raise Invalid("the places did not read back as asked; nothing was written")
        try:
            cfg = config.parse(after, self.path)
            catalog.build(cfg, Store())
        except ValueError as e:
            raise Invalid(str(e))
        d = cfg["display"]
        if d["regional_km"] <= d["local_km"]:
            raise Invalid("Regional must reach farther than Local")
        if d["national_km"] <= d["regional_km"]:
            raise Invalid("National must reach farther than Regional")

        changed = sorted(want) + (["feeds"] if ops else []) + (["places"] if place_ops else [])
        if after == before:
            return []
        self._write(text)
        log.info("settings changed from %s: %s", client or "?", ", ".join(changed))
        return changed

    def _feeds(self, text, before, ops):
        """Apply the dialog's feed changes: switches, then removals, then
        additions. Each names the feed it means, so a feed list that changed
        on disk since the dialog opened is refused, not guessed at."""
        feeds = before.get("feeds") or []
        state = [[f.get("name"), f.get("url"), f.get("enabled", True)] for f in feeds]
        if not ops:
            return text, [tuple(s) for s in state]
        if tomledit.feed_count(text) != len(feeds):
            raise tomledit.Unsupported("its [[feeds]] are not one block each")
        names = [f.get("name") or "feed%d" % (i + 1) for i, f in enumerate(feeds)]
        removing, adding = [], []
        for op in ops:
            if not isinstance(op, dict):
                raise Invalid("bad feed change")
            kind = op.get("op")
            if kind in ("enabled", "remove"):
                i = op.get("index")
                if not isinstance(i, int) or not 0 <= i < len(feeds) or op.get("name") != names[i]:
                    raise Invalid("the feed list changed since the dialog opened; open it again")
                if kind == "remove":
                    removing.append(i)
                else:
                    on = _boolean(op.get("value"), "feed %s" % names[i])
                    text = tomledit.set_feed(text, i, "enabled", on)
                    state[i][2] = on
            elif kind == "add":
                adding.append(op)
            else:
                raise Invalid("bad feed change %r" % kind)
        for i in sorted(set(removing), reverse=True):
            text = tomledit.remove_feed(text, i)
            del state[i]
        taken = set(names)
        for op in adding:
            label = _text(40, required=True)(op.get("label"), "feed label")
            url = _url(op.get("url"), "feed address")
            tier = _choice(*TIERS)(op.get("tier", "local"), "feed tier")
            kind = _text(20)(op.get("kind") or "news", "feed kind") or "news"
            breaking = _boolean(op.get("breaking", False), "feed breaking news only")
            name = _feed_name(label, taken)
            taken.add(name)
            feed = {"name": name, "label": label, "url": url, "kind": kind, "tier": tier}
            if breaking:
                feed.update(breaking=True, max_age_hours=BREAKING_HOURS)
            text = tomledit.add_feed(text, feed)
            state.append([name, url, True])
        return text, [tuple(s) for s in state]

    def _places(self, text, before, ops):
        """Apply the dialog's changes to the places followed: removals,
        then additions. As with the feeds, each removal names the place it
        means, so a list changed on disk since the dialog opened is refused."""
        have = before.get("places") or []
        names = [p.get("name") for p in have] if isinstance(have, list) else []
        if not ops:
            return text, names
        if tomledit.block_count(text, "places") != len(names):
            raise tomledit.Unsupported("its [[places]] are not one block each")
        removing, adding = [], []
        for op in ops:
            if not isinstance(op, dict):
                raise Invalid("bad place change")
            if op.get("op") == "remove":
                i = op.get("index")
                if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(names) or op.get("name") != names[i]:
                    raise Invalid("the places changed since the dialog opened; open it again")
                removing.append(i)
            elif op.get("op") == "add":
                adding.append(op)
            else:
                raise Invalid("bad place change %r" % op.get("op"))
        for i in sorted(set(removing), reverse=True):
            text = tomledit.remove_block(text, "places", i)
            del names[i]
        for op in adding:
            name = _text(40, required=True)(op.get("name"), "place name")
            try:
                lat, lon = places.position(op.get("where"))
                code = places.country(op.get("country"))
            except places.Invalid as e:
                raise Invalid("place %s: %s" % (name, e))
            reach = op.get("radius_km", places.REACH_KM)
            if isinstance(reach, bool) or not isinstance(reach, (int, float)):
                raise Invalid("place %s: how far round it is a number" % name)
            areas = op.get("areas") or []
            if not isinstance(areas, list) or not all(isinstance(w, str) for w in areas):
                raise Invalid("place %s: areas are words" % name)
            table = {"name": name, "lat": lat, "lon": lon, "radius_km": round(float(reach), 1)}
            if code:
                table["country"] = code
            areas = [" ".join(w.split()) for w in areas if w.strip()]
            if areas:
                table["areas"] = areas
            text = tomledit.add_block(text, "places", table)
            names.append(name)
        return text, names

    def _write(self, text):
        p = self.path
        if p.exists():
            shutil.copy2(p, p.with_name(p.name + ".bak"))
        fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".new", dir=p.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            if p.exists():
                shutil.copymode(p, tmp)
            os.replace(tmp, p)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
