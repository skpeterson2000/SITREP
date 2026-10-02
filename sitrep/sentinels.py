"""Sentinel events: watch for the few things that should not wait.

Measured sentinels are polled from official sources every few minutes:
  quake    USGS real-time feed (magnitude, PAGER loss alert, tsunami flag)
  tsunami  the Pacific and National Tsunami Warning Centers' bulletins
  gdacs    the Global Disaster Alert and Coordination System
News sentinels are judged by Claude from each collection's new items, and
fire only when enough independent outlets carry the story; the program
counts the outlets itself rather than taking Claude's word for it.

Each event alerts once: its key (sentinel + the source's own id) goes in the
database before the alert sounds, so a crash between the two cannot make it
sound again. An event older than [sentinel] fresh_hours when first seen is
recorded silently. Each poll is its own guarded step; one source being down
does not stop the others, and is logged once until it recovers.
"""

import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from . import alert, claude, config, feeds, geology, measures, store
from .logs import Once, log

USGS = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
TSUNAMI = {"PTWC": "https://www.tsunami.gov/events/xml/PHEBAtom.xml",
           "NTWC": "https://www.tsunami.gov/events/xml/PAAQAtom.xml"}
GDACS = "https://www.gdacs.org/xml/rss.xml"
GD = "{http://www.gdacs.org}"
ATOM = "{http://www.w3.org/2005/Atom}"
GEO = "{http://www.w3.org/2003/01/geo/wgs84_pos#}"
GDACS_TYPES = {"EQ": "Earthquake", "TS": "Tsunami", "TC": "Tropical cyclone", "FL": "Flood", "VO": "Volcano",
               "DR": "Drought", "WF": "Wildfire"}
# A GDACS alert is set under the watch point its hazard belongs to.
GDACS_WATCH = {"Earthquake": "earthquakes", "Tsunami": "earthquakes", "Volcano": "earthquakes",
               "Tropical cyclone": "weather", "Flood": "weather", "Wildfire": "weather", "Drought": "famine"}

_polls = Once("sentinel source")
_said = set()


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "SITREP/0.1 (sentinel)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(8_000_000)


def _fresh(when, hours):
    return when is not None and datetime.now(timezone.utc) - when <= timedelta(hours=hours)


# ------------------------------------------------------------ the sources

def poll_quakes():
    """[{id, mag, place, time, lat, lon, depth, pager, tsunami, url, felt, mmi}]"""
    data = json.loads(_get(USGS))
    out = []
    for f in data.get("features", []):
        p, g = f.get("properties", {}), f.get("geometry", {}).get("coordinates", [None, None, None])
        if p.get("mag") is None or p.get("type") != "earthquake":
            continue
        out.append({"id": f["id"], "mag": float(p["mag"]), "place": p.get("place") or "unknown location",
                    "time": datetime.fromtimestamp(p["time"] / 1000, timezone.utc), "lon": g[0], "lat": g[1],
                    "depth": g[2], "pager": p.get("alert"), "tsunami": bool(p.get("tsunami")), "url": p.get("url"),
                    "felt": p.get("felt"), "mmi": p.get("mmi"), "magtype": p.get("magType"),
                    "status": p.get("status")})
    log.debug("USGS: %d events M4.5+ in the last day", len(out))
    return out


_CAT = re.compile(r"Category:\s*([A-Za-z]+)", re.I)
_MAG = re.compile(r"Preliminary Magnitude:\s*([\d.]+)", re.I)


def poll_tsunami():
    """[{center, code, category, region, time, mag, url}] across both centres."""
    out = []
    for center, url in TSUNAMI.items():
        root = ET.fromstring(_get(url))
        for e in root.iter(ATOM + "entry"):
            node = e.find(ATOM + "summary")
            summary = " ".join("".join(node.itertext()).split()) if node is not None else ""
            cat = _CAT.search(summary)
            link = ""
            for ln in e.findall(ATOM + "link"):
                if ln.get("rel") == "alternate":
                    link = ln.get("href", "")
            parts = link.split("/events/")[-1].split("/")
            code = "/".join(parts[:5]) if len(parts) >= 5 else (e.findtext(ATOM + "id") or "")
            mag = _MAG.search(summary)
            out.append({"center": center, "code": code, "category": cat.group(1) if cat else "Unknown",
                        "region": (e.findtext(ATOM + "title") or "").strip(),
                        "time": feeds.when(e.findtext(ATOM + "updated")),
                        "mag": float(mag.group(1)) if mag else None, "url": link})
    log.debug("tsunami centres: %d bulletins (%s)", len(out), ", ".join(sorted({b["category"] for b in out})) or "none")
    return out


def poll_gdacs():
    """[{guid, level, type, title, time, url, current}]"""
    root = ET.fromstring(_get(GDACS))
    out = []
    for it in root.iter("item"):
        out.append({"guid": it.findtext("guid") or "", "level": it.findtext(GD + "alertlevel") or "",
                    "type": GDACS_TYPES.get(it.findtext(GD + "eventtype") or "", it.findtext(GD + "eventtype")),
                    "title": (it.findtext("title") or "").strip(), "time": feeds.when(it.findtext("pubDate")),
                    "url": (it.findtext("link") or "").strip(),
                    "current": (it.findtext(GD + "iscurrent") or "true").lower() == "true",
                    "summary": feeds.clean(it.findtext("description"), 400)})
    log.debug("GDACS: %d items, %d red, %d orange", len(out), sum(1 for x in out if x["level"] == "Red"),
              sum(1 for x in out if x["level"] == "Orange"))
    return out


# --------------------------------------------------------------- matching

def _quake_events(sentinel, quakes, arcs):
    for q in quakes:
        if sentinel.get("min_mag") and q["mag"] < float(sentinel["min_mag"]):
            continue
        if sentinel.get("pager") and (q["pager"] or "").lower() not in [p.lower() for p in sentinel["pager"]]:
            continue
        arc_key, arc_name = geology.arc_of(q["lat"], q["lon"], arcs)
        if sentinel.get("ring_of_fire") and not arc_key:
            continue
        yield {"key": "%s:%s" % (sentinel["key"], q["id"]), "time": q["time"],
               "headline": "M%.1f earthquake, %s" % (q["mag"], q["place"]),
               "facts": dict(q, arc=arc_name, arc_key=arc_key), "kind": "quake", "url": q["url"]}


def _tsunami_events(sentinel, bulletins):
    wanted = {c.lower() for c in sentinel["categories"]}
    for b in bulletins:
        if b["category"].lower() not in wanted:
            continue
        yield {"key": "%s:%s:%s" % (sentinel["key"], b["code"], b["category"].lower()), "time": b["time"],
               "headline": "Tsunami %s: %s" % (b["category"].lower(), b["region"]),
               "facts": b, "kind": "tsunami", "url": b["url"]}


def _gdacs_events(sentinel, items):
    wanted = {lv.lower() for lv in sentinel["levels"]}
    for x in items:
        if x["level"].lower() not in wanted or not x["current"]:
            continue
        yield {"key": "%s:%s:%s" % (sentinel["key"], x["guid"], x["level"].lower()), "time": x["time"],
               "headline": x["title"], "facts": x, "kind": "gdacs", "url": x["url"],
               "watch": GDACS_WATCH.get(x["type"])}


def _space_events(sentinel, scales):
    lv = scales["levels"]
    hit = sorted(k for k, need in sentinel["min_levels"].items() if lv.get(k, 0) >= int(need))
    if not hit:
        return
    words = {"G": "geomagnetic storm", "S": "solar radiation storm", "R": "radio blackout"}
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    for k in hit:
        yield {"key": "%s:%s%d:%s" % (sentinel["key"], k, lv[k], day), "time": datetime.now(timezone.utc),
               "headline": "%s%d %s (%s)" % (k, lv[k], words[k], measures.SCALE_WORDS[str(lv[k])]),
               "facts": dict(scales, scale=k, level=lv[k]), "kind": "space", "url": scales["url"]}


def check(fire_alerts=True):
    """One pass over the measured sentinels. Returns the events that fired."""
    sentinels = config.sentinels()
    s = config.settings()["sentinel"]
    kinds = {x["kind"] for x in sentinels}
    sources = {}
    for kind, poll in (("quake", poll_quakes), ("tsunami", poll_tsunami), ("gdacs", poll_gdacs),
                       ("space", measures.space_scales)):
        if kind not in kinds:
            continue
        try:
            sources[kind] = poll()
            _polls.ok(kind)
        except (urllib.error.URLError, OSError, ValueError, ET.ParseError, KeyError, TypeError) as exc:
            _polls.fail(kind, exc)
    arcs = config.arcs()
    fired = []
    for sen in sentinels:
        if sen["kind"] not in sources:
            continue
        events = {"quake": lambda: _quake_events(sen, sources["quake"], arcs),
                  "tsunami": lambda: _tsunami_events(sen, sources["tsunami"]),
                  "gdacs": lambda: _gdacs_events(sen, sources["gdacs"]),
                  "space": lambda: _space_events(sen, sources["space"])}[sen["kind"]]()
        for ev in events:
            if store.event_seen(ev["key"]):
                continue
            if not _fresh(ev["time"], float(s["fresh_hours"])):
                log.info("sentinel %s: %s is older than %s h; recorded without an alert", sen["key"],
                         ev["headline"], s["fresh_hours"])
                store.mark_event(ev["key"], sen["key"], False, ev["facts"])
                continue
            fired.append(fire(sen, ev, fire_alerts))
    return fired


def check_news(new_ids):
    """Judge recent news against the news sentinels: by Claude if it is
    configured, otherwise by each sentinel's phrase rules (the free path)."""
    sentinels = [x for x in config.sentinels() if x["kind"] == "news"]
    if not sentinels:
        return []
    if not claude.available():
        return _check_news_by_rules(sentinels)
    if not new_ids:
        return []
    s = config.settings()["sentinel"]
    items = store.items_by_id(new_ids)
    watch_keys = {x["watch"] for x in sentinels}
    items = [i for i in items if set(i["watch"]) & watch_keys]
    if not items:
        log.debug("no new items under the news sentinels' watch points")
        return []
    matches, reason = claude.sentinel_check(sentinels, items)
    if matches is None:
        log.warning("news sentinels not checked this pass: %s", reason)
        return []
    by_id = {i["id"]: i for i in items}
    fired = []
    for m in matches:
        sen = next((x for x in sentinels if x["key"] == m["key"]), None)
        ids = [i for i in m["item_ids"] if i in by_id]
        if sen is None or not ids:
            log.warning("Claude named sentinel %r with items %s it was not given; ignored", m.get("key"),
                        m.get("item_ids"))
            continue
        outlets = set()
        for i in ids:
            outlets.add(by_id[i]["source"])
            outlets.update(by_id[i]["also"])
        need = int(sen.get("min_sources", s["min_sources"]))
        if len(outlets) < need:
            log.info("sentinel %s: possible, but only %d outlet%s (%s); needs %d. Watching.", sen["key"],
                     len(outlets), "" if len(outlets) == 1 else "s", ", ".join(sorted(outlets)), need)
            continue
        last = store.last_fired(sen["key"])
        if last and store.now() - last < timedelta(hours=float(s["cooldown_hours"])):
            log.info("sentinel %s matched again within its %s h cooldown; not re-alerting", sen["key"],
                     s["cooldown_hours"])
            continue
        ev = {"key": "%s:%s:%d" % (sen["key"], store.now().strftime("%Y%m%d"), by_id[ids[0]]["cluster"]),
              "time": store.now(), "headline": sen["title"], "kind": "news",
              "facts": {"summary": m.get("summary", ""), "item_ids": ids, "outlets": sorted(outlets)},
              "url": by_id[ids[0]]["url"]}
        if not store.event_seen(ev["key"]):
            fired.append(fire(sen, ev, True))
    return fired


_watching = set()   # (sentinel, cluster) already logged as possible, this process


def _check_news_by_rules(sentinels):
    """Phrase rules over the headlines of the last few hours. A sentinel fires
    when its rule matches stories from at least min_sources independent
    outlets (a story's other outlets count, found by title clustering)."""
    from .triage import _pattern, parse_rule, rule_matches
    s = config.settings()["sentinel"]
    usable = [x for x in sentinels if x.get("rules")]
    idle = [x["key"] for x in sentinels if not x.get("rules")]
    if idle and "rules" not in _said:
        _said.add("rules")
        log.info("news sentinels without phrase rules are idle: %s", ", ".join(idle))
    if not usable:
        return []
    hours = max(float(x.get("window_hours", 6)) for x in usable)
    items = store.recent_items(hours)
    log.debug("news rules: %d sentinels over %d headlines from the last %.0f h", len(usable), len(items), hours)
    fired = []
    for sen in usable:
        rules = [g for g in (parse_rule(r) for r in sen["rules"]) if g]
        ex = _pattern(sen.get("exclude", []))
        limit = store.now() - timedelta(hours=float(sen.get("window_hours", 6)))
        hits = []
        for it in items:
            title = it["title"].lower()
            if datetime.fromisoformat(it["fetched"]) < limit:
                continue
            if not any(rule_matches(g, title) for g in rules):
                continue
            if ex and ex.search(title):
                log.debug("sentinel %s: %r matched but is ruled out (%s)", sen["key"], it["title"][:70],
                          ex.search(title).group(0))
                continue
            hits.append(it)
        if not hits:
            continue
        outlets = set()
        for it in hits:
            outlets.add(it["source"])
            outlets.update(it["also"])
        need = int(sen.get("min_sources", s["min_sources"]))
        cluster = min(it["cluster"] for it in hits)
        if len(outlets) < need:
            if (sen["key"], cluster) not in _watching:
                _watching.add((sen["key"], cluster))
                log.info("sentinel %s: possible (%r), but only %d outlet%s; needs %d. Watching.", sen["key"],
                         hits[0]["title"][:80], len(outlets), "" if len(outlets) == 1 else "s", need)
            continue
        last = store.last_fired(sen["key"])
        if last and store.now() - last < timedelta(hours=float(s["cooldown_hours"])):
            log.debug("sentinel %s matched within its cooldown; not re-alerting", sen["key"])
            continue
        names = {x["key"]: x["name"] for x in config.sources()}
        ev = {"key": "%s:%s:%d" % (sen["key"], store.now().strftime("%Y%m%d"), cluster),
              "time": store.now(), "headline": sen["title"], "kind": "news",
              "facts": {"summary": "Headlines: " + " | ".join(h["title"] for h in hits[:3]),
                        "item_ids": [h["id"] for h in hits], "outlets": sorted(names.get(o, o) for o in outlets)},
              "url": hits[0]["url"]}
        if not store.event_seen(ev["key"]):
            fired.append(fire(sen, ev, True))
    return fired


def fire(sentinel, ev, sound=True):
    """Record, alert, then write the FLASH SITREP. Returns the event."""
    from . import flash  # flash imports compose, which imports this module's peers
    store.mark_event(ev["key"], sentinel["key"], True, ev["facts"])
    log.warning("SENTINEL %s: %s", sentinel["key"], ev["headline"])
    ev["alert"] = alert.sound("SITREP FLASH: " + ev["headline"], _push_body(sentinel, ev), ev.get("url")) \
        if sound else {}
    record, reason = flash.build(sentinel, ev)
    if record:
        ev["flash"] = record["identification"]["report_number"]
        store.mark_event(ev["key"], sentinel["key"], True, ev["facts"], ev["flash"])
    else:
        log.error("FLASH SITREP for %s not written: %s", sentinel["key"], reason)
    return ev


def _push_body(sentinel, ev):
    f = ev["facts"]
    if ev["kind"] == "quake":
        bits = ["Depth %s km" % round(f["depth"]) if f.get("depth") is not None else None,
                f.get("arc") and "on the %s arc" % f["arc"],
                "USGS loss alert: %s" % f["pager"] if f.get("pager") else None,
                "tsunami flag set" if f.get("tsunami") else None]
        return "%s. %s. A FLASH SITREP follows." % (ev["headline"], "; ".join(b for b in bits if b))
    if ev["kind"] == "news":
        return "%s. Reported by %s. A FLASH SITREP follows." % (sentinel["title"], ", ".join(f["outlets"][:4]))
    return "%s. A FLASH SITREP follows." % ev["headline"]
