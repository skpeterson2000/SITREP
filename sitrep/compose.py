"""Assemble one SITREP record from the sorted items.

The record is data, after the repository's own principle ("content as data,
format as render"): render.py turns it into the phone page and Markdown, and
it is stored whole in the database so any past SITREP can be re-rendered.
Its outer fields follow the universal core of 01_schema (identification,
timing, a one-line summary); the watch points are this domain's extension.

With Claude, the summary is Claude's, held to the rules in claude.py. Without
it, the record is a digest: headlines as published, no summary at all.
"""

from datetime import datetime, timedelta

from . import claude, config, geology, measures, seasons, store
from .logs import log

FIRST_PERIOD = timedelta(hours=48)   # a first SITREP looks back this far
NEXT_DUE = timedelta(hours=12)
PER_WATCH = 12                        # items considered per watch point
MIN_WEIGHT = {"claude": 2, "keywords": 2}   # keyword weight 1 = article text only; kept, not shown


def _rank(items):
    """Corroborated and weighty first, then newest; one item per story."""
    seen, out = set(), []
    for i in sorted(items, key=lambda i: (i["weight"], len(i["also"]), i["published"] or ""), reverse=True):
        if i["cluster"] in seen:
            continue
        seen.add(i["cluster"])
        out.append(i)
    return out


def build(use_claude=True):
    """(record, None) or (None, reason)."""
    watch, _ = config.watch()
    sources = config.sources()
    names = {s["key"]: s["name"] for s in sources}
    kinds = {s["key"]: s.get("kind", "wire") for s in sources}

    t = store.now()
    previous = store.last_report()
    start = datetime.fromisoformat(previous["timing"]["period_end"]) if previous else t - FIRST_PERIOD
    number = store.next_number()
    items = store.items_since(start)
    log.debug("SITREP %d: period %s to %s, %d sorted items in it", number, store.iso(start), store.iso(t),
              len(items))
    if not watch:
        return None, "no usable watch points in watch.toml"

    # "What God is doing" looks further back than the period (settings.toml
    # [report]); an item counts if it was published, or failing a date
    # fetched, within the lookback.
    try:
        lookback = max(0, int(config.settings().get("report", {}).get("doing_lookback_days", 7)))
    except (TypeError, ValueError):
        log.warning("settings [report] doing_lookback_days is not a number; using 7")
        lookback = 7
    doing_start = min(start, t - timedelta(days=lookback)) if lookback else start
    doing_items = store.items_since(doing_start, grace=timedelta(0)) if doing_start < start else items
    if doing_start < start:
        log.debug("What God is doing looks back to %s: %d items", store.iso(doing_start), len(doing_items))

    groups = {}
    for w in watch:
        pool = doing_items if w["group"] == "doing" else items
        mine = [i for i in pool if w["key"] in i["watch"] and i["weight"] >= MIN_WEIGHT.get(i["sorted_by"], 1)]
        if mine:
            groups[w["key"]] = _rank(mine)[:PER_WATCH]
            log.debug("watch %s: %d items, %d distinct stories offered", w["key"], len(mine),
                      len(groups[w["key"]]))

    try:
        measured = measures.snapshot()
    except Exception:  # noqa: BLE001 - figures are an addition; the SITREP goes out without them
        log.exception("measures could not be read for this SITREP")
        measured = {}
    try:
        season = seasons.snapshot(t.astimezone().date())
    except Exception:  # noqa: BLE001 - as above
        log.exception("calendar could not be read for this SITREP")
        season = None
    measured_lines = ["%s: %s%s%s" % (m["label"], m["value"], " (%s)" % m["detail"] if m.get("detail") else "",
                                      "; %s" % m["reading"] if m.get("reading") else "")
                      for ms in measured.values() for m in ms]
    summary, mode, why = None, "digest", None
    if use_claude and groups:
        shown_watch = [dict(w, title="%s (past %d days)" % (w["title"], lookback))
                       if w["group"] == "doing" and doing_start < start else w for w in watch]
        summary, why = claude.compose(groups, shown_watch, sources, previous and previous.get("bottom_line"),
                                      measured_lines)
        if summary is not None:
            mode = "claude"
    elif use_claude:
        why = "nothing moved"
    if summary is None:
        summary = _digest(groups, watch, items, start, lookback if doing_start < start else 0)
        if why:
            log.info("digest instead of Claude summary: %s", why)

    cited = {iid for w in summary["watch"] for b in w["bullets"] for iid in b["item_ids"]}
    by_id = {i["id"]: i for i in items}
    by_id.update({i["id"]: i for i in doing_items})
    used = {}
    for key, group in groups.items():
        for i in group:
            used[i["id"]] = i
    for iid in cited:
        if iid in by_id:
            used[iid] = by_id[iid]
        else:
            log.warning("summary cited item %d, which is not in this period", iid)

    try:
        geo = geology.stats(t)
    except Exception:  # noqa: BLE001 - figures are an addition; the SITREP goes out without them
        log.exception("geology figures could not be worked out for this SITREP")
        geo = None
    by_key = {w["key"]: w for w in summary["watch"]}
    lc = store.last_collection()
    record = {
        "identification": {
            "incident_name": "SITREP for the remnant",
            "report_number": number,
            "report_type": "update" if previous else "initial",
        },
        "timing": {
            "period_start": store.iso(start),
            "period_end": store.iso(t),
            "report_issued_at": store.iso(t),
            "issued_at": store.iso(t),
            "next_report_due": store.iso(t + NEXT_DUE),
        },
        "mode": mode,
        "mode_note": why,
        "bottom_line": summary["bottom_line"],
        "watch": [{
            "key": w["key"],
            "status": "moved" if w["key"] in by_key and by_key[w["key"]]["bullets"] else "quiet",
            "bullets": [{"text": b["text"], "item_ids": [x for x in b["item_ids"] if x in used]}
                        for b in by_key.get(w["key"], {}).get("bullets", [])],
            "items": [i["id"] for i in groups.get(w["key"], [])],
            "lookback_days": lookback if w["group"] == "doing" and doing_start < start else None,
        } for w in watch],
        "prayer": summary["prayer"],
        "geology": geo,
        "measures": measured,
        "seasons": season,
        "items": {str(i["id"]): {
            "title": i["title"], "url": i["url"], "source": names.get(i["source"], i["source"]),
            "kind": kinds.get(i["source"], "wire"), "published": i["published"],
            "also": [names.get(a, a) for a in i["also"]],
        } for i in used.values()},
        "collection": {
            "last_ok": lc and lc["last_ok"],
            "failures": lc["failures"] if lc else [],
            "items_in_period": len(items),
        },
    }
    store.save_report(record)
    log.info("SITREP %d issued (%s): %d watch points moved, %d items cited", number, mode,
             sum(1 for w in record["watch"] if w["status"] == "moved"), len(used))
    return record, None


def _digest(groups, watch, items, start, lookback=0):
    """The summary a digest carries: counts and headlines, nothing invented.
    The doing group's count is stated apart when it looks back further."""
    titles = {w["key"]: w["title"] for w in watch}
    doing = {w["key"] for w in watch if w["group"] == "doing"}
    moved = sorted(groups, key=lambda k: -len(groups[k]))
    period = [k for k in moved if not (lookback and k in doing)]
    if period:
        top = ", ".join("%s (%d)" % (titles[k], len(groups[k])) for k in period[:4])
        line = ("%d reports bearing on %d of %d watch points since %s. Most activity: %s."
                % (len({i["cluster"] for k in period for i in groups[k]}), len(period), len(watch),
                   start.strftime("%d %b %H:%M UTC"), top))
    else:
        line = "Nothing new bearing on the watch points since %s." % start.strftime("%d %b %H:%M UTC")
    good = [k for k in moved if lookback and k in doing]
    if good:
        line += " What God is doing, past %d days: %d report%s." % (
            lookback, sum(len(groups[k]) for k in good), "" if sum(len(groups[k]) for k in good) == 1 else "s")
    line += " This is an offline digest: headlines are shown as their sources published them, filed by keyword, not summarized."
    return {
        "bottom_line": line,
        "watch": [{"key": k, "bullets": [{"text": i["title"], "item_ids": [i["id"]]} for i in groups[k][:4]]}
                  for k in moved],
        # The standing prayers of the watch points with the most news behind
        # them; all of them at once is a list, not a prayer.
        "prayer": [next(w["prayer"] for w in watch if w["key"] == k) for k in moved[:6]],
    }
