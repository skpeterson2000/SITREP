"""The editable TOML files: sources, watch points and passage positions.

Each is packaged beside the code, and a copy under STATE with the same name
wins, so the operator can change sources on the Pi without the next update
overwriting them. A broken override is reported and the packaged copy used,
and an entry with a missing field or a bad Bible reference is reported and
left out, so a typo in the field costs one watch point, not the SITREP.

Each problem is logged once per file version, not on every page view.
"""

import tomllib

from . import bible, paths
from .logs import log

SOURCE_FIELDS = ("key", "name", "url")
WATCH_FIELDS = ("key", "title", "group", "anchor", "respond_ref", "respond", "prayer")
GROUPS = ("doing", "watch")
PASSAGE_KINDS = ("archaism", "translation", "text")
_reported = set()


def _once(level, msg, *args):
    key = msg % args
    if key not in _reported:
        _reported.add(key)
        log.log(level, msg, *args)


def _load(name):
    override = paths.STATE / name
    if override.exists():
        try:
            with open(override, "rb") as f:
                data = tomllib.load(f)
            _once(20, "using %s", override)
            return data
        except (OSError, tomllib.TOMLDecodeError) as exc:
            _once(30, "%s unreadable, using the packaged copy: %s", override, exc)
    packaged = paths.PACKAGE / name
    try:
        with open(packaged, "rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        # The packaged copy is part of the program; without it there is
        # nothing to fall back to, so this is an error the caller must see.
        log.error("packaged %s is unreadable: %s", packaged, exc)
        raise


def _missing(entry, fields):
    return [f for f in fields if not entry.get(f)]


def sources():
    good, seen = [], set()
    for i, s in enumerate(_load("sources.toml").get("source", [])):
        gone = _missing(s, SOURCE_FIELDS)
        if gone:
            _once(30, "sources.toml entry %d left out: missing %s", i + 1, ", ".join(gone))
            continue
        if s["key"] in seen:
            _once(30, "sources.toml: duplicate key %r left out", s["key"])
            continue
        if s.get("kind", "wire") not in ("wire", "data", "ministry"):
            _once(30, "sources.toml: %s has unknown kind %r, treated as wire", s["key"], s.get("kind"))
            s["kind"] = "wire"
        seen.add(s["key"])
        good.append(s)
    log.debug("%d sources configured", len(good))
    return good


def watch():
    """(list of watch points in display order, the closing word)"""
    data = _load("watch.toml")
    good, seen = [], set()
    for i, w in enumerate(data.get("watch", [])):
        name = w.get("key") or "#%d" % (i + 1)
        gone = _missing(w, WATCH_FIELDS)
        if gone:
            _once(30, "watch.toml: watch point %s left out: missing %s", name, ", ".join(gone))
            continue
        if w["key"] in seen:
            _once(30, "watch.toml: duplicate key %r left out", w["key"])
            continue
        if w["group"] not in GROUPS:
            _once(30, "watch.toml: %s has group %r (not doing/watch); left out", name, w["group"])
            continue
        bad = [r for r in [w["anchor"], w["respond_ref"]] + list(w.get("passages", [])) if not bible.parse(r)]
        if bad:
            _once(30, "watch.toml: %s has references that do not parse: %s; left out", name, ", ".join(bad))
            continue
        seen.add(w["key"])
        good.append(w)
    close = data.get("close", {})
    bad = [r for r in close.get("refs", []) if not bible.parse(r)]
    if bad:
        _once(30, "watch.toml [close]: references that do not parse are skipped: %s", ", ".join(bad))
        close = dict(close, refs=[r for r in close.get("refs", []) if bible.parse(r)])
    log.debug("%d watch points configured", len(good))
    return good, close


def _merge(base, over):
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def settings():
    """Packaged settings with data/settings.toml merged over them key by key,
    so an override need only name what it changes."""
    packaged = paths.PACKAGE / "settings.toml"
    with open(packaged, "rb") as f:
        data = tomllib.load(f)
    override = paths.STATE / "settings.toml"
    if override.exists():
        try:
            with open(override, "rb") as f:
                data = _merge(data, tomllib.load(f))
            _once(20, "settings from %s merged over the defaults", override)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            _once(30, "%s unreadable, using default settings: %s", override, exc)
    known = {"buzzer", "push", "speaker", "page"}
    chans = [c for c in data["alert"].get("channels", []) if c in known]
    for c in data["alert"].get("channels", []):
        if c not in known:
            _once(30, "settings: unknown alert channel %r ignored (known: %s)", c, ", ".join(sorted(known)))
    data["alert"]["channels"] = chans
    return data


def arcs():
    """Ring of Fire arcs: [{key, name, boxes}] with each box checked."""
    good = []
    for i, a in enumerate(_load("geology.toml").get("arc", [])):
        name = a.get("key") or "#%d" % (i + 1)
        boxes = a.get("boxes", [])
        ok = bool(a.get("key") and a.get("name") and boxes) and all(
            isinstance(b, list) and len(b) == 4 and -90 <= b[0] < b[1] <= 90 and -180 <= b[2] < b[3] <= 180
            for b in boxes)
        if not ok:
            _once(30, "geology.toml: arc %s left out: needs key, name and boxes of "
                      "[lat_min, lat_max, lon_min, lon_max] in range", name)
            continue
        good.append(a)
    return good


SENTINEL_KINDS = {"quake": (), "tsunami": ("categories",), "gdacs": ("levels",), "news": ("describe",),
                  "space": ("min_levels",)}


def sentinels():
    """Enabled sentinels, each checked for the fields its kind needs."""
    watch_keys = {w["key"] for w in watch()[0]}
    good, seen = [], set()
    for i, s in enumerate(_load("sentinels.toml").get("sentinel", [])):
        name = s.get("key") or "#%d" % (i + 1)
        kind = s.get("kind")
        if kind not in SENTINEL_KINDS:
            _once(30, "sentinels.toml: %s has kind %r; left out", name, kind)
            continue
        gone = _missing(s, ("key", "title", "watch") + SENTINEL_KINDS[kind])
        if kind == "quake" and not (s.get("min_mag") or s.get("pager")):
            gone.append("min_mag or pager")
        if kind == "news" and "rules" in s:
            from .triage import parse_rule
            bad = [r for r in s["rules"] if not isinstance(r, str) or not parse_rule(r)]
            if bad or not isinstance(s["rules"], list):
                gone.append("rules as strings like 'hormuz + closed|halted' (bad: %s)" % bad)
        if kind == "space" and not (isinstance(s.get("min_levels"), dict)
                                    and set(s["min_levels"]) <= {"R", "S", "G"}):
            gone.append("min_levels as { G = 4, S = 4, R = 4 }")
        if gone:
            _once(30, "sentinels.toml: %s left out: missing %s", name, ", ".join(gone))
            continue
        if s["key"] in seen:
            _once(30, "sentinels.toml: duplicate key %r left out", s["key"])
            continue
        if s["watch"] not in watch_keys:
            _once(30, "sentinels.toml: %s names watch point %r, not in watch.toml; left out", name, s["watch"])
            continue
        seen.add(s["key"])
        if s.get("enabled", True):
            good.append(s)
        else:
            _once(10, "sentinel %s is disabled", name)
    return good


def sorting():
    """The [sorting] table of watch.toml: the keyword path's exclusions."""
    s = _load("watch.toml").get("sorting", {})
    if not isinstance(s.get("exclude", []), list):
        _once(30, "watch.toml [sorting] exclude is not a list; ignored")
        return {}
    return s


def passages():
    """{ref: entry} for every passage where the KJV and WEB part ways."""
    good = {}
    for p in _load("passages.toml").get("passage", []):
        ref = p.get("ref", "")
        if not bible.parse(ref):
            _once(30, "passages.toml: %r is not a reference; left out", ref)
            continue
        kind = p.get("kind")
        if kind not in PASSAGE_KINDS:
            _once(30, "passages.toml: %s has kind %r; left out", ref, kind)
            continue
        need = ("gloss",) if kind == "archaism" else ("differs", "position")
        gone = _missing(p, need)
        if gone:
            _once(30, "passages.toml: %s left out: missing %s", ref, ", ".join(gone))
            continue
        if kind != "archaism" and p.get("status", "draft") not in ("draft", "approved", "research"):
            _once(30, "passages.toml: %s has status %r, shown as draft", ref, p.get("status"))
            p["status"] = "draft"
        good[ref] = p
    return good
