"""The world, measured: open data for the domains beyond the earthquakes.

  economy  Brent crude, the dollar, the market's fear gauge, US inflation and
           the 10-year Treasury yield (FRED, St. Louis Fed)
  food     world food and wheat prices (IMF via FRED), US land in drought
           (US Drought Monitor)
  heavens  NOAA space weather scales, geomagnetic Kp, solar flares, the
           sunspot cycle (NOAA Space Weather Prediction Center)
  weather  US tornado reports against the 1991-2020 record (Storm Prediction
           Center), active tropical cyclones (National Hurricane Center)

Every figure is stated with "compared with what": a value is ranked against
its own history ("higher than 85% of days in the past 10 years"), so the
reader can see whether it is ordinary or not, and the report cannot imply a
trend the numbers do not carry.

Each measure is fetched on its own schedule and cached in STATE/measures,
so a Pi offline shows the last known value and its age. One source failing
costs that measure only, and is logged once until it recovers.
"""

import csv
import io
import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from . import paths
from .logs import Once, log

UA = {"User-Agent": "SITREP/0.1 (measures)"}
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=%s"
FRED_PAGE = "https://fred.stlouisfed.org/series/%s"
_sources = Once("measure")


def _get(url, timeout=40):
    t0 = time.monotonic()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        data = r.read(20_000_000)
    log.debug("measure fetch %s: %d bytes in %.1f s", url[:90], len(data), time.monotonic() - t0)
    return data


def _rank(value, history):
    if not history:
        return None
    below = sum(1 for h in history if h < value)
    equal = sum(1 for h in history if h == value)
    return round(100.0 * (below + 0.5 * equal) / len(history))


def _reading(pct, unit, span):
    """'higher than 85% of days in the past 10 years', or the lower form."""
    if pct is None:
        return None
    if pct >= 100:
        return "the highest %s" % span
    if pct <= 0:
        return "the lowest %s" % span
    if pct >= 50:
        return "higher than %d%% of %s %s" % (pct, unit, span)
    return "lower than %d%% of %s %s" % (100 - pct, unit, span)


# ------------------------------------------------------------------ FRED

def _fred(series):
    rows = []
    for r in csv.reader(io.StringIO(_get(FRED % series).decode("utf-8"))):
        if len(r) != 2 or r[0].startswith("observation") or r[0] == "DATE":
            continue
        try:
            rows.append((date.fromisoformat(r[0]), float(r[1])))
        except ValueError:
            continue  # FRED marks missing days with "."; nothing to keep
    if not rows:
        raise ValueError("FRED %s returned no values" % series)
    return rows


def fred_level(series, label, fmt, source, years=10):
    def run():
        rows = _fred(series)
        d, v = rows[-1]
        back = [x for x in rows if x[0] <= d - timedelta(days=30)]
        change = (v / back[-1][1] - 1) * 100 if back and back[-1][1] else None
        hist = [x[1] for x in rows if x[0] >= d - timedelta(days=365 * years)]
        pct = _rank(v, hist)
        return {"label": label, "value": fmt % v, "as_of": d.isoformat(),
                "detail": "%+.1f%% in 30 days" % change if change is not None else None,
                "rank": pct, "reading": _reading(pct, "days" if len(hist) > 400 else "months",
                                                   "in the past %d years" % years),
                "source": source, "url": FRED_PAGE % series}
    return run


def fred_yoy(series, label, source, since=1990, level_fmt=None):
    """Year-on-year change of a monthly series, ranked since `since`."""
    def run():
        rows = _fred(series)
        by_month = {(d.year, d.month): v for d, v in rows}
        yoy = []
        for d, v in rows:
            prev = by_month.get((d.year - 1, d.month))
            if prev:
                yoy.append((d, (v / prev - 1) * 100))
        d, change = yoy[-1]
        hist = [y for x, y in yoy if x.year >= since]
        pct = _rank(change, hist)
        level = (", level " + level_fmt % rows[-1][1]) if level_fmt else ""
        return {"label": label, "value": "%+.1f%% over 12 months" % change, "as_of": d.isoformat(),
                "detail": level.lstrip(", ") or None, "rank": pct,
                "reading": _reading(pct, "12-month changes", "since %d" % since),
                "source": source, "url": FRED_PAGE % series}
    return run


# --------------------------------------------------------------- drought

def drought():
    start = "1/1/2000"
    end = date.today().strftime("%m/%d/%Y")
    url = ("https://usdmdataservices.unl.edu/api/USStatistics/GetDroughtSeverityStatisticsByAreaPercent"
           "?aoi=total&startdate=%s&enddate=%s&statisticsType=1" % (start, end))
    rows = list(csv.DictReader(io.StringIO(_get(url).decode("utf-8"))))
    weeks = []
    for r in rows:
        try:
            weeks.append((r["ValidStart"], float(r["D1"]), float(r["D3"])))
        except (KeyError, ValueError):
            continue
    if not weeks:
        raise ValueError("drought monitor returned no weeks")
    weeks.sort()
    when, d1, d3 = weeks[-1]
    pct = _rank(d1, [w[1] for w in weeks])
    return {"label": "US land in drought (D1-D4)", "value": "%.1f%%" % d1, "as_of": when,
            "detail": "%.1f%% in extreme or exceptional drought (D3-D4)" % d3, "rank": pct,
            "reading": _reading(pct, "weeks", "since 2000"),
            "source": "US Drought Monitor", "url": "https://droughtmonitor.unl.edu/"}


# ---------------------------------------------------------- space weather

SWPC = "https://services.swpc.noaa.gov/"
SCALE_WORDS = {"0": "none", "1": "minor", "2": "moderate", "3": "strong", "4": "severe", "5": "extreme"}


def space_scales():
    """Current NOAA R/S/G levels (also read by the space sentinel)."""
    data = json.loads(_get(SWPC + "products/noaa-scales.json"))
    now = data.get("0", {})
    day = data.get("-1", {})

    def lv(block, k):
        return str((block.get(k) or {}).get("Scale") or "0")

    cur = {k: int(lv(now, k)) for k in "RSG"}
    past = {k: int(lv(day, k)) for k in "RSG"} if day else {}
    worst = max(cur.values())
    return {"label": "Space weather now (NOAA scales)",
            "value": "R%d S%d G%d" % (cur["R"], cur["S"], cur["G"]),
            "as_of": "%s %s" % (now.get("DateStamp", ""), now.get("TimeStamp", "")),
            "detail": ("radio blackout %s, radiation storm %s, geomagnetic storm %s" % (
                SCALE_WORDS[str(cur["R"])], SCALE_WORDS[str(cur["S"])], SCALE_WORDS[str(cur["G"])]))
            + ("; past 24 h peak R%d S%d G%d" % (past["R"], past["S"], past["G"]) if past else ""),
            "rank": None, "reading": "quiet" if worst == 0 else "%s activity" % SCALE_WORDS[str(worst)],
            "levels": cur, "source": "NOAA SWPC", "url": "https://www.swpc.noaa.gov/"}


def kp():
    rows = json.loads(_get(SWPC + "products/noaa-planetary-k-index.json"))
    vals = []
    for r in rows:
        if isinstance(r, dict):
            vals.append((r.get("time_tag"), float(r.get("Kp", 0))))
        elif isinstance(r, list) and r and r[0] != "time_tag":
            vals.append((r[0], float(r[1])))
    last = vals[-8:]
    peak = max(last, key=lambda x: x[1])
    return {"label": "Geomagnetic activity (Kp, past 24 h peak)", "value": "%.1f" % peak[1], "as_of": peak[0],
            "detail": "Kp 5 is a minor storm (G1); 9 is the top of the scale", "rank": None,
            "reading": "storm level" if peak[1] >= 5 else "below storm level",
            "source": "NOAA SWPC", "url": "https://www.swpc.noaa.gov/products/planetary-k-index"}


def flares():
    rows = json.loads(_get(SWPC + "json/goes/primary/xray-flares-7-day.json"))
    classes = [r.get("max_class") or "" for r in rows]
    m = sum(1 for c in classes if c.startswith("M"))
    x = sum(1 for c in classes if c.startswith("X"))

    def strength(c):
        try:
            return {"A": 1e-8, "B": 1e-7, "C": 1e-6, "M": 1e-5, "X": 1e-4}[c[0]] * float(c[1:])
        except (KeyError, ValueError, IndexError):
            return 0

    biggest = max(classes, key=strength) if classes else None
    return {"label": "Solar flares, past 7 days", "value": "%d M-class, %d X-class" % (m, x),
            "as_of": rows[-1].get("time_tag") if rows else None,
            "detail": "largest %s" % biggest if biggest else None, "rank": None,
            "reading": "X-class flares present" if x else ("M-class flares only" if m else "minor flares only"),
            "source": "NOAA SWPC (GOES)", "url": "https://www.swpc.noaa.gov/products/goes-x-ray-flux"}


def sunspots():
    rows = json.loads(_get(SWPC + "json/solar-cycle/observed-solar-cycle-indices.json"))
    rows = [r for r in rows if r.get("ssn", -1) >= 0]
    latest = rows[-1]
    cycle = [r for r in rows if r["time-tag"] >= "2019-12" and r.get("smoothed_ssn", -1) > 0]
    peak = max(cycle, key=lambda r: r["smoothed_ssn"]) if cycle else None
    hist = [r["ssn"] for r in rows if r["time-tag"] >= "1950-01"]
    pct = _rank(latest["ssn"], hist)
    return {"label": "Sunspot number (monthly)", "value": "%.0f" % latest["ssn"], "as_of": latest["time-tag"],
            "detail": ("Solar Cycle 25 smoothed peak so far: %.0f in %s" % (peak["smoothed_ssn"], peak["time-tag"])
                       if peak else None),
            "rank": pct, "reading": _reading(pct, "months", "since 1950"),
            "source": "NOAA SWPC / SILSO", "url": "https://www.swpc.noaa.gov/products/solar-cycle-progression"}


# ------------------------------------------------------------- tornadoes

SPC_ACTUAL = "https://www.spc.noaa.gov/wcm/data/1950-2023_actual_tornadoes.csv"
SPC_DAY = "https://www.spc.noaa.gov/climo/reports/%s_rpts_torn.csv"


def _tornado_baseline():
    """Average confirmed tornadoes by day of year, 1991-2020; built once from
    the SPC record (7 MB) and kept as a small file."""
    path = paths.ensure("measures") / "tornado_baseline.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("tornado baseline unreadable, rebuilding: %s", exc)
    seen = set()
    counts = {}
    for r in csv.DictReader(io.StringIO(_get(SPC_ACTUAL, timeout=120).decode("utf-8", "replace"))):
        try:
            yr = int(r["yr"])
            if not 1991 <= yr <= 2020 or (yr, r["om"]) in seen:
                continue
            seen.add((yr, r["om"]))
            doy = date(yr, int(r["mo"]), int(r["dy"])).timetuple().tm_yday
        except (KeyError, ValueError):
            continue
        counts.setdefault(yr, [0] * 367)[doy] += 1
    cum = [0.0] * 367
    for yr, days in counts.items():
        run = 0
        for d in range(1, 367):
            run += days[d]
            cum[d] += run
    base = {"years": "1991-2020", "mean_by_doy": [round(c / max(1, len(counts)), 1) for c in cum]}
    path.write_text(json.dumps(base), encoding="utf-8")
    log.info("tornado baseline built from %d tornadoes, %d years", len(seen), len(counts))
    return base


def tornadoes():
    base = _tornado_baseline()
    folder = paths.ensure("measures/spc")
    today = date.today()
    days = [date(today.year, 1, 1) + timedelta(days=i) for i in range((today - date(today.year, 1, 1)).days)]
    missing = [d for d in days if not (folder / (d.strftime("%y%m%d") + ".csv")).exists()]

    def fetch(d):
        try:
            data = _get(SPC_DAY % d.strftime("%y%m%d"), timeout=20)
            (folder / (d.strftime("%y%m%d") + ".csv")).write_bytes(data)
            return None
        except (urllib.error.URLError, OSError) as exc:
            return "%s: %s" % (d, exc)

    if missing:
        log.info("fetching %d days of SPC tornado reports", len(missing))
        with ThreadPoolExecutor(6, thread_name_prefix="spc") as pool:
            errors = [e for e in pool.map(fetch, missing) if e]
        if errors:
            log.warning("%d days of tornado reports not fetched (first: %s)", len(errors), errors[0])
    total, have = 0, 0
    for d in days:
        f = folder / (d.strftime("%y%m%d") + ".csv")
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        except OSError:
            continue
        have += 1
        total += max(0, len(lines) - 1)
    doy = (today - timedelta(days=1)).timetuple().tm_yday
    typical = base["mean_by_doy"][doy]
    gap = len(days) - have
    return {"label": "US tornado reports, year to date (preliminary)", "value": "%d" % total,
            "as_of": (today - timedelta(days=1)).isoformat(),
            "detail": "1991-2020 average of confirmed tornadoes by this date: %.0f.%s" % (
                typical, " %d days missing." % gap if gap else ""),
            "rank": None,
            "reading": ("%.0f%% of the average; preliminary reports include duplicates and run above the final "
                        "count" % (100 * total / typical)) if typical else None,
            "source": "NOAA Storm Prediction Center", "url": "https://www.spc.noaa.gov/climo/online/monthly/"}


def tropical():
    data = json.loads(_get("https://www.nhc.noaa.gov/CurrentStorms.json"))
    storms = data.get("activeStorms", [])
    kinds = {"HU": "hurricane", "TS": "tropical storm", "TD": "tropical depression", "STS": "subtropical storm",
             "PTC": "potential tropical cyclone", "PC": "post-tropical"}
    names = ["%s %s (%s kt)" % (kinds.get(s.get("classification"), s.get("classification", "")).capitalize(),
                                s.get("name", "?"), s.get("intensity", "?")) for s in storms]
    return {"label": "Active tropical cyclones (Atlantic and East/Central Pacific)", "value": str(len(storms)),
            "as_of": datetime.now(timezone.utc).date().isoformat(), "detail": "; ".join(names) or None,
            "rank": None, "reading": None, "source": "NOAA National Hurricane Center",
            "url": "https://www.nhc.noaa.gov/"}


# ----------------------------------------------------------------- registry

MEASURES = [
    ("economy", "brent", fred_level("DCOILBRENTEU", "Brent crude oil", "$%.2f a barrel", "U.S. EIA via FRED"), 12),
    ("economy", "dollar", fred_level("DTWEXBGS", "US dollar, broad index", "%.1f", "Federal Reserve via FRED"), 12),
    ("economy", "vix", fred_level("VIXCLS", "Market fear gauge (VIX)", "%.1f", "Cboe via FRED"), 12),
    ("economy", "inflation", fred_yoy("CPIAUCSL", "US inflation (consumer prices)", "BLS via FRED"), 24),
    ("economy", "yield10", fred_level("DGS10", "US 10-year Treasury yield", "%.2f%%", "U.S. Treasury via FRED"), 12),
    ("food", "food_prices", fred_yoy("PFOODINDEXM", "World food commodity prices", "IMF via FRED", 1993,
                                     "%.1f (2016 = 100)"), 24),
    ("food", "wheat", fred_level("PWHEAMTUSDM", "Wheat price", "$%.0f a tonne", "IMF via FRED"), 24),
    ("food", "drought", drought, 24),
    ("heavens", "scales", space_scales, 0.25),
    ("heavens", "kp", kp, 1),
    ("heavens", "flares", flares, 1),
    ("heavens", "sunspots", sunspots, 72),
    ("weather", "tornadoes", tornadoes, 12),
    ("weather", "tropical", tropical, 1),
]
DOMAINS = {"economy": "Trade and money", "food": "Food and water", "heavens": "The heavens",
           "weather": "Storms and weather"}


def _cache_path(key):
    return paths.ensure("measures") / ("%s.json" % key)


def refresh(force=False):
    """Fetch every measure whose cache is older than its interval. Returns
    (refreshed, failed). Each runs on its own; one failing costs only itself."""
    todo = []
    for domain, key, run, hours in MEASURES:
        p = _cache_path(key)
        try:
            age = (time.time() - p.stat().st_mtime) / 3600
        except OSError:
            age = None
        if force or age is None or age >= hours:
            todo.append((key, run))

    def one(job):
        key, run = job
        try:
            result = run()
            result["fetched"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            p = _cache_path(key)
            part = p.with_suffix(".part")
            part.write_text(json.dumps(result), encoding="utf-8")
            os.replace(part, p)
            _sources.ok(key)
            return key, None
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError,
                json.JSONDecodeError, csv.Error) as exc:
            _sources.fail(key, "%s: %s" % (exc.__class__.__name__, exc))
            return key, str(exc)

    if not todo:
        return 0, 0
    with ThreadPoolExecutor(4, thread_name_prefix="measure") as pool:
        results = list(pool.map(one, todo))
    failed = sum(1 for _, err in results if err)
    log.info("measures refreshed: %d of %d due%s", len(todo) - failed, len(todo),
             ", %d failed (last values kept)" % failed if failed else "")
    return len(todo) - failed, failed


def snapshot():
    """{domain: [measure dicts]} from the cache, each with its fetch time."""
    out = {}
    for domain, key, _, _ in MEASURES:
        p = _cache_path(key)
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("measure %s cache unreadable: %s", key, exc)
            continue
        m["key"] = key
        out.setdefault(domain, []).append(m)
    return out


def current(key):
    try:
        return json.loads(_cache_path(key).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
