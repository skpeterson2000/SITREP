"""Times and seasons: the Hebrew calendar and the feasts of the LORD.

Observation, not prediction. The feasts are "a shadow of things to come"
(Col 2:17), and the earlier SITREPs noted when events fell near them without
building anything on it; this module does the same. It names today's Hebrew
date and the feasts in the coming weeks, with the Leviticus 23 name for each
appointed feast.

The calendar comes from Hebcal, thirteen months at a time, with a Hebrew
date for every day, and is kept in STATE/seasons; a Pi offline still knows
the date and the feasts until the cache runs out. A Hebrew day begins at
sunset; the dates here are for the daylight hours of the civil date.
"""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

from . import paths
from .logs import Once, log

URL = ("https://www.hebcal.com/hebcal?v=1&cfg=json&maj=on&min=on&mod=off&nx=on&ss=off&mf=on&c=off&d=on&i=off"
       "&start=%s&end=%s")
REFRESH_DAYS = 14
_fetch_state = Once("calendar")

# The appointed feasts of Leviticus 23, and the two later feasts the New
# Testament or Esther names, by the start of Hebcal's title.
FEASTS = [
    ("Pesach", "Passover and Unleavened Bread", "LEV 23:5-6"),
    ("Shavuot", "Feast of Weeks (Pentecost)", "LEV 23:15-16"),
    ("Rosh Hashana", "Feast of Trumpets", "LEV 23:24"),
    ("Yom Kippur", "Day of Atonement", "LEV 23:27"),
    ("Sukkot", "Feast of Tabernacles", "LEV 23:34"),
    ("Shmini Atzeret", "The eighth day, a holy convocation", "LEV 23:36"),
    ("Chanukah", "Feast of Dedication", "JOH 10:22"),
    ("Purim", "Purim", "EST 9:26"),
]


def _path():
    return paths.ensure("seasons") / "hebcal.json"


def refresh(force=False):
    """Fetch the next thirteen months if the cache is old. Returns a reason on failure."""
    p = _path()
    try:
        age_days = (time.time() - p.stat().st_mtime) / 86400
    except OSError:
        age_days = None
    if not force and age_days is not None and age_days < REFRESH_DAYS:
        return None
    start = date.today() - timedelta(days=7)
    end = start + timedelta(days=400)
    try:
        req = urllib.request.Request(URL % (start.isoformat(), end.isoformat()),
                                     headers={"User-Agent": "SITREP/0.1"})
        with urllib.request.urlopen(req, timeout=40) as r:
            data = json.loads(r.read())
        items = data["items"]
    except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
        _fetch_state.fail("hebcal", exc)
        return "calendar not updated: %s" % exc
    part = p.with_suffix(".part")
    try:
        part.write_text(json.dumps({"start": start.isoformat(), "end": end.isoformat(), "items": items}),
                        encoding="utf-8")
        os.replace(part, p)
    except OSError as exc:
        log.error("could not save the calendar: %s", exc)
        return "could not save: %s" % exc
    _fetch_state.ok("hebcal")
    log.info("calendar cached: %d entries, %s to %s", len(items), start, end)
    return None


def _feast(title):
    for prefix, name, ref in FEASTS:
        if title.startswith(prefix):
            return name, ref
    return None, None


def snapshot(today=None, days=45):
    """{today: {hebrew, feast}, upcoming: [{name, english, ref, first, last}],
    new_moons: [...], cache_end} or None without a cache."""
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("calendar cache unreadable: %s", exc)
        return None
    today = today or date.today()
    horizon = today + timedelta(days=days)
    hebrew, today_feasts = None, []
    groups = {}
    new_moons = []
    for it in data["items"]:
        try:
            d = date.fromisoformat(it["date"][:10])
        except (KeyError, ValueError):
            continue
        cat = it.get("category")
        if d == today and cat == "hebdate":
            hebrew = it.get("hdate") or it.get("title")
        if cat == "holiday":
            english, ref = _feast(it["title"])
            if d == today and not it["title"].startswith("Erev"):
                title = it["title"]
                middle = "(CH\u2019\u2019M)" in title or "(CH''M)" in title
                title = title.replace("(CH\u2019\u2019M)", "").replace("(CH''M)", "").strip()
                if english:
                    title = "%s: %s%s" % (title, english, ", intermediate day" if middle else "")
                today_feasts.append(title)
            if english and today <= d <= horizon and not it["title"].startswith("Erev"):
                g = groups.setdefault(english, {"english": english, "ref": ref, "first": d, "last": d,
                                                "names": []})
                g["first"], g["last"] = min(g["first"], d), max(g["last"], d)
                g["names"].append(it["title"])
        if cat == "roshchodesh" and today <= d <= horizon:
            month = it["title"].replace("Rosh Chodesh ", "")
            if not new_moons or new_moons[-1]["month"] != month:
                new_moons.append({"month": month, "date": d.isoformat()})
    if hebrew is None and data.get("end", "") < today.isoformat():
        log.warning("calendar cache ended %s; today's Hebrew date unknown until it refreshes", data.get("end"))
    upcoming = sorted(groups.values(), key=lambda g: g["first"])
    for g in upcoming:
        g["first"], g["last"] = g["first"].isoformat(), g["last"].isoformat()
        g["now"] = g["first"] <= today.isoformat() <= g["last"]
    return {"today": {"date": today.isoformat(), "hebrew": hebrew, "feasts": today_feasts},
            "upcoming": upcoming, "new_moons": new_moons, "cache_end": data.get("end")}
