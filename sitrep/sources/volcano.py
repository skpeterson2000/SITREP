"""Volcanoes: USGS's elevated US volcanoes, and the Smithsonian/USGS
Weekly Volcanic Activity Report for the world.

USGS Volcano Hazards Program, HANS public API:
https://volcanoes.usgs.gov/hans-public/api/volcano/getCapElevated
lists every US volcano above normal, with its ground alert level
(NORMAL, ADVISORY, WATCH, WARNING) and its aviation color code (GREEN,
YELLOW, ORANGE, RED). Severity is the higher of the two. The event's id
carries the alert level, so a volcano raised from ADVISORY to WATCH is
new again.

The Smithsonian Global Volcanism Program's weekly report is RSS with a
georss point per volcano. It is a weekly summary, not a live feed, so an
item is shown for eight days after the report that carries it and then
dropped; when the report itself falls behind, SITREP shows none of it
rather than old eruptions as current, and says so in the log.
"""

import json
import logging
import time

from .. import timeparse
from ..events import Event
from . import rss

log = logging.getLogger("sitrep.sources.volcano")

HANS_URL = "https://volcanoes.usgs.gov/hans-public/api/volcano/getCapElevated"
GVP_URL = "https://volcano.si.edu/news/WeeklyVolcanoRSS.xml"
ALERT = {"NORMAL": 0, "ADVISORY": 1, "WATCH": 2, "WARNING": 4}
COLOR = {"GREEN": 0, "YELLOW": 1, "ORANGE": 2, "RED": 3}
WEEKLY_DAYS = 8


def parse_hans(body, now=None):
    out = []
    for v in json.loads(body) or []:
        try:
            level = str(v.get("alert_level") or "").upper()
            color = str(v.get("color_code") or "").upper()
            sev = max(ALERT.get(level, 0), COLOR.get(color, 0))
            if sev == 0:
                continue
            t = timeparse.iso(v.get("sent_date_cap")) or timeparse.any_time(v.get("pubDate"))
            if t is None:
                continue
            name = v.get("volcano_name_appended") or "Volcano"
            bits = [v.get("synopsis") or "", v.get("obs_fullname") or ""]
            out.append(Event(
                details=[d for d in (
                    {"label": "Alert level", "text": level.title() + ", for people on the ground"} if level else None,
                    {"label": "Aviation color", "text": color.title() + ", for aircraft"} if color else None,
                    {"label": "Observatory", "text": v["obs_fullname"]} if v.get("obs_fullname") else None,
                    {"label": "Notice issued", "time": t},
                    {"label": "Synopsis", "text": " ".join(str(v["synopsis"]).split())[:700]} if v.get("synopsis") else None,
                ) if d],
                id="%s-%s-%s" % (v["vnum"], level, color),
                source="usgs_volcano",
                kind="volcano",
                title="%s: %s / %s" % (name, level.title(), color.title()),
                time=t,
                severity=sev,
                points=[(float(v["latitude"]), float(v["longitude"]))],
                summary=". ".join(b.strip().rstrip(".") for b in bits if b.strip()),
                place=v.get("obs_fullname") or "",
                url=v.get("notice_url") or "",
                # Shown while USGS lists it as elevated; a day past this
                # fetch covers a missed fetch or two.
                expires=(now or t) + 86400,
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def parse_gvp(body, now=None):
    out = []
    newest = None
    for el, kids in rss.items(body):
        title = rss.plain(rss._text(kids.get("title")), 200)
        t = timeparse.any_time(rss._text(kids.get("pubDate")))
        points = rss._position(kids)
        if not title or t is None or not points:
            continue
        newest = t if newest is None else max(newest, t)
        name, _, rest = title.partition(" - ")
        activity = title.rsplit(" - ", 1)[-1] if " - " in title else ""
        out.append(Event(
            details=[d for d in (
                {"label": "Activity", "text": activity} if activity else None,
                {"label": "Report of", "time": t},
                {"label": "Report", "text": rss.plain(rss._text(kids.get("description")), 900)}
                if rss._text(kids.get("description")) else None,
                {"label": "From", "text": "the Smithsonian and USGS Weekly Volcanic Activity Report: a week's summary, not a live feed"},
            ) if d],
            id=rss._text(kids.get("guid")) or title,
            source="gvp",
            kind="volcano",
            title="%s: %s" % (name, activity) if activity else name,
            time=t,
            severity=2 if activity.lower().startswith("new") else 1,
            points=points,
            summary=rss.plain(rss._text(kids.get("description"))),
            url=rss._text(kids.get("link")),
            expires=t + WEEKLY_DAYS * 86400,
            tier_hint="global",
        ))
    if now is not None and newest is not None and now - newest > WEEKLY_DAYS * 86400:
        log.warning("the weekly volcano report is %d days old (last %s): showing none of it",
                    (now - newest) // 86400, time.strftime("%Y-%m-%d", time.gmtime(newest)))
    return out
