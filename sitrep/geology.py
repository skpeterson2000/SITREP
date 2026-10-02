"""Earthquake frequency and intensity, measured against the record.

A local copy of the USGS catalogue (magnitude 6 and up since 2000, about a
megabyte) lives in STATE/geology. Everything here is worked out from it, so
the figures are there on a Pi with no network; sync() tops it up when there
is one.

The question is always "compared with what?". For each window (the last 30
days, the last 365, the year so far) the current count and energy are set
beside every earlier window of the same length since the baseline year, and
reported as a rank among them: within the normal range, above it, below it.
That is an honest answer to "is it increasing?", and it can come out either
way. Aftershocks are counted as earthquakes (the catalogue is not
declustered), which the report says.

Energy uses the Gutenberg-Richter relation, E = 10^(1.5 M + 4.8) joules. It
is dominated by the largest event: one M8 releases about as much as thirty
M7s.
"""

import csv
import io
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from . import config, paths
from .logs import log

QUERY = ("https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&eventtype=earthquake"
         "&minmagnitude={mag}&starttime={start}&endtime={end}&orderby=time-asc")
CATALOG = "catalog.csv"
FIELDS = ("id", "time", "lat", "lon", "depth", "mag", "place")
REVISE_DAYS = 30   # re-fetch this far back on each sync: magnitudes get revised

_cache = {"mtime": None, "events": []}


def energy(mag):
    return 10 ** (1.5 * mag + 4.8)


def _path():
    return paths.STATE / "geology" / CATALOG


def load():
    """[{id, time (datetime), lat, lon, depth, mag, place}] oldest first;
    cached until the file changes."""
    p = _path()
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return []
    if _cache["mtime"] == mtime:
        return _cache["events"]
    events, bad = [], 0
    try:
        with open(p, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                try:
                    events.append({"id": row["id"], "time": datetime.fromisoformat(row["time"]),
                                   "lat": float(row["lat"]), "lon": float(row["lon"]),
                                   "depth": float(row["depth"] or 0), "mag": float(row["mag"]),
                                   "place": row["place"]})
                except (KeyError, ValueError):
                    bad += 1
    except OSError as exc:
        log.warning("cannot read the earthquake catalogue %s: %s", p, exc)
        return []
    if bad:
        log.warning("earthquake catalogue: %d unreadable rows skipped", bad)
    events.sort(key=lambda e: e["time"])
    _cache.update(mtime=mtime, events=events)
    log.debug("earthquake catalogue loaded: %d events", len(events))
    return events


def _fetch(start, end, mag):
    url = QUERY.format(mag=mag, start=start.strftime("%Y-%m-%dT%H:%M:%S"), end=end.strftime("%Y-%m-%dT%H:%M:%S"))
    t0 = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": "SITREP/0.1"})
    with urllib.request.urlopen(req, timeout=90) as r:
        text = r.read().decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    log.debug("USGS catalogue %s to %s: %d events in %.1f s", start.date(), end.date(), len(rows),
              time.monotonic() - t0)
    return [{"id": r["id"], "time": r["time"], "lat": r["latitude"], "lon": r["longitude"],
             "depth": r["depth"], "mag": r["mag"], "place": r["place"]} for r in rows if r.get("mag")]


def sync(force=False):
    """Bring the catalogue up to date. Returns (count, reason). Fetches the
    whole record the first time (in five-year pieces, kind to the server),
    then only the recent weeks, replacing revised events by id."""
    s = config.settings()["geology"]
    mag, first = float(s["catalog_min_mag"]), int(s["baseline_start_year"])
    p = _path()
    now = datetime.now(timezone.utc)
    try:
        age_h = (time.time() - p.stat().st_mtime) / 3600
    except OSError:
        age_h = None
    if not force and age_h is not None and age_h < float(s["sync_every_hours"]):
        log.debug("earthquake catalogue is %.1f h old; no sync needed", age_h)
        return len(load()), None
    known = {e["id"]: e for e in load()}
    try:
        if not known:
            log.info("building the earthquake catalogue (M%.1f+ since %d) from USGS", mag, first)
            rows, year = [], first
            while year <= now.year:
                a = datetime(year, 1, 1, tzinfo=timezone.utc)
                b = min(datetime(year + 5, 1, 1, tzinfo=timezone.utc), now)
                rows += _fetch(a, b, mag)
                year += 5
        else:
            rows = _fetch(now - timedelta(days=REVISE_DAYS), now, mag)
    except (urllib.error.URLError, OSError, ValueError, csv.Error) as exc:
        log.warning("earthquake catalogue not updated (%s); using the copy from %s", exc,
                    "%.0f h ago" % age_h if age_h is not None else "never")
        return len(known), "USGS unreachable: %s" % exc
    merged = {k: dict(v, time=v["time"].isoformat()) for k, v in known.items()}
    added = sum(1 for r in rows if r["id"] not in merged)
    for r in rows:
        merged[r["id"]] = r
    try:
        folder = paths.ensure("geology")
        part = folder / (CATALOG + ".part")
        with open(part, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            for r in sorted(merged.values(), key=lambda r: r["time"]):
                w.writerow({f: r[f] for f in FIELDS})
        os.replace(part, p)
    except OSError as exc:
        log.error("could not save the earthquake catalogue: %s", exc)
        return len(known), "could not save: %s" % exc
    log.info("earthquake catalogue synced: %d events, %d new", len(merged), added)
    return len(merged), None


# ------------------------------------------------------------------- arcs

def arc_of(lat, lon, arcs=None):
    """(key, name) of the Ring of Fire arc holding this point, or (None, None)."""
    for a in arcs if arcs is not None else config.arcs():
        for la0, la1, lo0, lo1 in a["boxes"]:
            if la0 <= lat <= la1 and lo0 <= lon <= lo1:
                return a["key"], a["name"]
    return None, None


# ------------------------------------------------------------------ stats

def _label(pct):
    if pct is None:
        return "no baseline"
    if pct >= 95:
        return "well above the normal range"
    if pct >= 80:
        return "above the normal range"
    if pct <= 5:
        return "well below the normal range"
    if pct <= 20:
        return "below the normal range"
    return "within the normal range"


def _rank(value, samples):
    """Mid-rank percentile of value among samples (0-100), or None."""
    if not samples:
        return None
    below = sum(1 for s in samples if s < value)
    equal = sum(1 for s in samples if s == value)
    return round(100.0 * (below + 0.5 * equal) / len(samples))


def _windows(events, start, end, length, step, base_start):
    """Earlier windows of `length`, stepping back by `step` from `start`
    until base_start; each returns (count6, count7, energy)."""
    out = []
    b = start
    while b - length >= base_start:
        a = b - length
        sel = [e for e in events if a <= e["time"] < b]
        out.append((len(sel), sum(1 for e in sel if e["mag"] >= 7), sum(energy(e["mag"]) for e in sel)))
        b -= step
    return out


def stats(now=None):
    """Frequency and intensity now, against the record. None without a catalogue."""
    events = load()
    if not events:
        return None
    s = config.settings()["geology"]
    now = now or datetime.now(timezone.utc)
    base_start = datetime(int(s["baseline_start_year"]), 1, 1, tzinfo=timezone.utc)
    arcs = config.arcs()
    for e in events:
        if "arc" not in e:
            e["arc"] = arc_of(e["lat"], e["lon"], arcs)[0]
    year_start = datetime(now.year, 1, 1, tzinfo=timezone.utc)
    specs = [("30 days", timedelta(days=30), timedelta(days=30)),
             ("365 days", timedelta(days=365), timedelta(days=365)),
             ("year to date", now - year_start, timedelta(days=365))]
    t0 = time.monotonic()
    windows = []
    for name, length, step in specs:
        a = now - length
        sel = [e for e in events if a <= e["time"] < now]
        n6, n7 = len(sel), sum(1 for e in sel if e["mag"] >= 7)
        en = sum(energy(e["mag"]) for e in sel)
        base = _windows(events, a, now, length, step, base_start) if name != "year to date" else [
            (len(x), sum(1 for e in x if e["mag"] >= 7), sum(energy(e["mag"]) for e in x))
            for x in ([e for e in events if datetime(y, 1, 1, tzinfo=timezone.utc) <= e["time"] <
                       datetime(y, 1, 1, tzinfo=timezone.utc) + length] for y in range(base_start.year, now.year))]
        mean6 = sum(b[0] for b in base) / len(base) if base else None
        mean7 = sum(b[1] for b in base) / len(base) if base else None
        energies = sorted(b[2] for b in base)
        median_e = energies[len(energies) // 2] if energies else None
        largest = max(sel, key=lambda e: e["mag"]) if sel else None
        windows.append({
            "window": name, "samples": len(base),
            "m6": n6, "m6_typical": round(mean6, 1) if mean6 is not None else None,
            "m6_rank": _rank(n6, [b[0] for b in base]), "m6_label": _label(_rank(n6, [b[0] for b in base])),
            "m7": n7, "m7_typical": round(mean7, 1) if mean7 is not None else None,
            "m7_rank": _rank(n7, [b[1] for b in base]), "m7_label": _label(_rank(n7, [b[1] for b in base])),
            "energy_ratio": round(en / median_e, 2) if median_e else None,
            "energy_rank": _rank(en, energies), "energy_label": _label(_rank(en, energies)),
            "largest": {"mag": largest["mag"], "place": largest["place"], "time": largest["time"].isoformat(),
                        "id": largest["id"]} if largest else None,
        })
    # Arcs over the last 365 days, against each arc's own yearly record.
    a = now - timedelta(days=365)
    arc_rows = []
    for arc in arcs + [{"key": None, "name": "Outside the Ring of Fire"}]:
        mine = [e for e in events if e["arc"] == arc["key"]]
        n = sum(1 for e in mine if a <= e["time"] < now)
        base = [sum(1 for e in mine if b - timedelta(days=365) <= e["time"] < b)
                for b in [a - timedelta(days=365 * k) for k in range(0, 40)]
                if b - timedelta(days=365) >= base_start]
        r = _rank(n, base)
        arc_rows.append({"arc": arc["name"], "key": arc["key"], "m6": n,
                         "typical": round(sum(base) / len(base), 1) if base else None,
                         "rank": r, "label": _label(r)})
    ring = [e for e in events if e["arc"] and a <= e["time"] < now]
    log.debug("geology stats from %d events in %.2f s", len(events), time.monotonic() - t0)
    return {
        "as_of": now.isoformat(timespec="seconds"),
        "catalog_from": base_start.year,
        "catalog_events": len(events),
        "catalog_newest": events[-1]["time"].isoformat(timespec="seconds"),
        "windows": windows,
        "arcs": arc_rows,
        "ring_share_365": round(100 * len(ring) / max(1, windows[1]["m6"])),
    }


def count_since(min_mag, days, ring_only=False, now=None):
    """(count now, typical) of M>=min_mag events over `days`, for a FLASH line."""
    events = load()
    if not events:
        return None, None
    s = config.settings()["geology"]
    now = now or datetime.now(timezone.utc)
    base_start = datetime(int(s["baseline_start_year"]), 1, 1, tzinfo=timezone.utc)
    arcs = config.arcs()
    sel = [e for e in events if e["mag"] >= min_mag and (not ring_only or arc_of(e["lat"], e["lon"], arcs)[0])]
    length = timedelta(days=days)
    n = sum(1 for e in sel if now - length <= e["time"] < now)
    base, b = [], now - length
    while b - length >= base_start:
        base.append(sum(1 for e in sel if b - length <= e["time"] < b))
        b -= length
    return n, (round(sum(base) / len(base), 1) if base else None)


def summary_line(st):
    """One plain sentence for the Brief."""
    if not st:
        return None
    w = st["windows"][0]
    y = st["windows"][1]
    return ("Last 30 days: %d earthquakes of magnitude 6+ (typical %.0f), %s. Last 365 days: %d (typical %.0f), %s; "
            "%d of magnitude 7+ (typical %.0f)." % (
                w["m6"], w["m6_typical"] or 0, w["m6_label"], y["m6"], y["m6_typical"] or 0, y["m6_label"],
                y["m7"], y["m7_typical"] or 0))
