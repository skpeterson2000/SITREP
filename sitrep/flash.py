"""The FLASH SITREP: a fresh, focused report on one sentinel event.

The schema's own report type for this ("initial | update | final | flash").
It shares the report numbering with the regular SITREPs, but not their
periods: the next regular SITREP still covers everything since the last
regular one.

It carries: the event as the official source measured it; for earthquakes,
where it stands against the record (how many of this size in a year, the arc
it struck, is that arc unusually active); what is confirmed and what is not
yet; any related news already collected; the watch point's Scripture and how
to stand. With Claude the summary is Claude's, held to the FLASH rules in
claude.py; without it, the FLASH states the official facts and says plainly
that the rest is not yet known.
"""

from datetime import datetime, timedelta, timezone

from . import claude, config, geology, pipeline, store
from .logs import log


def _quake_context(sentinel, f):
    lines = []
    try:
        geology.sync(force=True)
    except Exception:  # noqa: BLE001 - a FLASH must not wait on, or die with, the catalogue
        log.exception("catalogue sync before the FLASH failed; using the copy on hand")
    floor = float(sentinel.get("min_mag") or 7.0)
    ring = bool(sentinel.get("ring_of_fire"))
    n, typical = geology.count_since(floor, 365, ring)
    if n is not None:
        known = any(e["id"] == f["id"] for e in geology.load())
        n = n if known else n + 1
        lines.append("Earthquakes of magnitude %.1f+ %sin the past 365 days, including this one: %d. "
                     "Typical for a year since %s: %s." % (
                         floor, "on the Ring of Fire " if ring else "", n,
                         config.settings()["geology"]["baseline_start_year"], typical))
    st = geology.stats()
    if st and f.get("arc_key"):
        row = next((a for a in st["arcs"] if a["key"] == f["arc_key"]), None)
        if row:
            lines.append("%s arc: %d earthquakes of magnitude 6+ in the past 365 days (typical %s), %s. "
                         "Aftershocks are counted." % (row["arc"], row["m6"], row["typical"], row["label"]))
    if st:
        w = st["windows"][1]
        lines.append("Worldwide, the past 365 days: %d of magnitude 6+ (typical %s), %s." % (
            w["m6"], w["m6_typical"], w["m6_label"]))
    return lines


def _related(ev):
    f = ev["facts"]
    if ev["kind"] == "news":
        return store.items_by_id(f.get("item_ids", []))
    place = f.get("place") or f.get("region") or f.get("title") or ""
    words = [w.strip() for w in place.replace(" of ", ",").split(",")][-2:]
    words = [w for w in words if w and not w[0].isdigit()]
    # A place name alone pulls in every story from that country; the story
    # must also be about this kind of event.
    if ev["kind"] == "space":
        return store.items_mentioning(["solar", "geomagnetic", "aurora", "flare"], hours=24)
    about = {"quake": ("earthquake", "quake", "tremor", "aftershock", "tsunami"),
             "tsunami": ("tsunami", "earthquake", "quake", "wave"),
             "gdacs": tuple(w.lower() for w in (f.get("type") or "").split()) or ("disaster",)}[ev["kind"]]
    found = [i for i in store.items_mentioning(words, hours=24)
             if any(a in (i["title"] + " " + (i["summary"] or "")).lower() for a in about)]
    log.debug("FLASH related news: %d items name %s and the event", len(found), ", ".join(words) or "nothing")
    return found


def _facts_table(ev):
    f = ev["facts"]
    if ev["kind"] == "quake":
        return [("Magnitude", "%.1f %s" % (f["mag"], f.get("magtype") or "")),
                ("Where", f["place"]),
                ("When", f["time"].strftime("%d %b %Y %H:%M UTC") if isinstance(f["time"], datetime) else f["time"]),
                ("Depth", "%s km" % round(f["depth"]) if f.get("depth") is not None else "not given"),
                ("Ring of Fire arc", f.get("arc") or "outside the Ring of Fire"),
                ("USGS loss alert (PAGER)", f.get("pager") or "not yet issued"),
                ("Tsunami flag", "set: check the tsunami centres" if f.get("tsunami") else "not set"),
                ("Felt reports", f.get("felt") or "none yet"),
                ("Review status", f.get("status") or "automatic")]
    if ev["kind"] == "tsunami":
        return [("Bulletin", "%s (%s)" % (f["category"], f["center"])), ("Region", f["region"]),
                ("Issued", f["time"].strftime("%d %b %Y %H:%M UTC") if f.get("time") else "?"),
                ("Preliminary magnitude", f.get("mag") or "not given")]
    if ev["kind"] == "gdacs":
        return [("Alert", "%s %s" % (f["level"], f["type"])), ("Event", f["title"]), ("Summary", f["summary"])]
    if ev["kind"] == "space":
        return [("NOAA scales now", f["value"]), ("Detail", f["detail"]), ("As of", f["as_of"])]
    return [("Reported by", ", ".join(f.get("outlets", []))), ("Summary", f.get("summary", ""))]


def build(sentinel, ev, simulated=False):
    """(record, None) or (None, reason). Stored and written like any SITREP."""
    try:
        points = {w["key"]: w for w in config.watch()[0]}
        watch_key = ev.get("watch") or sentinel["watch"]
        point = points.get(watch_key)
        context = _quake_context(sentinel, ev["facts"]) if ev["kind"] == "quake" else []
        related = _related(ev)
        log.debug("FLASH %s: %d context lines, %d related items", sentinel["key"], len(context), len(related))
        facts = _facts_table(ev)
        summary, why = claude.flash_compose(ev["headline"], dict(facts), context, related)
        if summary is None:
            summary = {
                "bottom_line": "%s. %s" % (ev["headline"], "The details below are from %s; casualty and damage "
                                           "reports are not yet in hand." % _source_name(ev)),
                # The facts table already states what the official source
                # measured; repeating it as bullets adds length, not light.
                "confirmed": [],
                "unconfirmed": [{"text": "Casualties, damage and aftershocks: not yet reported in the news "
                                         "SITREP has collected.", "item_ids": []}],
                "related": [{"text": i["title"], "item_ids": [i["id"]]} for i in related[:6]],
                "prayer": [point["prayer"]] if point else [],
            }
            mode = "flash-facts"
        else:
            mode = "flash-claude"
        names = {s["key"]: s["name"] for s in config.sources()}
        kinds = {s["key"]: s.get("kind", "wire") for s in config.sources()}
        t = store.now()
        number = store.next_number()
        record = {
            "identification": {"incident_name": sentinel["title"] + (" (SIMULATED)" if simulated else ""),
                               "report_number": number, "report_type": "flash", "sentinel": sentinel["key"],
                               "simulated": simulated},
            "timing": {"period_start": store.iso(ev["time"]) if isinstance(ev["time"], datetime) else store.iso(t),
                       "period_end": store.iso(t), "issued_at": store.iso(t), "report_issued_at": store.iso(t),
                       "next_report_due": store.iso(t + timedelta(hours=6))},
            "mode": mode, "mode_note": why if mode == "flash-facts" else None,
            "headline": ev["headline"], "event_kind": ev["kind"], "event_url": ev.get("url"),
            "facts": [[k, str(v)] for k, v in facts], "context": context,
            "bottom_line": summary["bottom_line"],
            "confirmed": summary["confirmed"], "unconfirmed": summary["unconfirmed"],
            "related": summary.get("related", []),
            "prayer": summary["prayer"], "watch_key": watch_key,
            "watch": [], "items": {str(i["id"]): {
                "title": i["title"], "url": i["url"], "source": names.get(i["source"], i["source"]),
                "kind": kinds.get(i["source"], "wire"), "published": i["published"],
                "also": [names.get(a, a) for a in i["also"]]} for i in related},
            "collection": {"last_ok": None, "failures": []},
        }
        store.save_report(record)
        pipeline.write_files(record)
        log.info("FLASH SITREP %d issued (%s): %s", number, mode, ev["headline"])
        return record, None
    except Exception as exc:  # noqa: BLE001 - the alert has already sounded; report, do not crash the poller
        log.exception("could not build the FLASH SITREP for %s", sentinel.get("key"))
        return None, "%s: %s" % (exc.__class__.__name__, exc)


def _source_name(ev):
    return {"quake": "the USGS", "tsunami": "the tsunami warning centres", "gdacs": "GDACS",
            "space": "NOAA's Space Weather Prediction Center",
            "news": "the collected news"}.get(ev["kind"], "the official source")


def simulate(sentinel_key=None, sound=True):
    """Build a FLASH from the largest Ring of Fire earthquake of the past year,
    marked SIMULATED, to see the format and test the alert. Nothing is
    recorded as a real sentinel event."""
    from . import alert
    sen = next((s for s in config.sentinels() if s["key"] == (sentinel_key or "quake_ring_75")), None) or {
        "key": "simulated", "title": "Major earthquake on the Ring of Fire", "kind": "quake", "min_mag": 7.5,
        "ring_of_fire": True, "watch": "earthquakes"}
    geology.sync()
    arcs = config.arcs()
    since = datetime.now(timezone.utc) - timedelta(days=365)
    ring = [e for e in geology.load() if e["time"] >= since and geology.arc_of(e["lat"], e["lon"], arcs)[0]]
    if not ring:
        return None, "no Ring of Fire earthquake in the catalogue to simulate with (run --geology first)"
    q = max(ring, key=lambda e: e["mag"])
    arc_key, arc_name = geology.arc_of(q["lat"], q["lon"], arcs)
    ev = {"key": "simulated:" + q["id"], "time": q["time"], "kind": "quake",
          "headline": "M%.1f earthquake, %s" % (q["mag"], q["place"]),
          "url": "https://earthquake.usgs.gov/earthquakes/eventpage/%s" % q["id"],
          "facts": {"id": q["id"], "mag": q["mag"], "place": q["place"], "time": q["time"], "lat": q["lat"],
                    "lon": q["lon"], "depth": q["depth"], "pager": None, "tsunami": False, "felt": None,
                    "magtype": "", "status": "reviewed (from the catalogue)", "arc": arc_name, "arc_key": arc_key}}
    if sound:
        alert.sound("SITREP TEST: " + ev["headline"], "This is a test of the SITREP alert. " + ev["headline"], None)
    return build(sen, ev, simulated=True)
