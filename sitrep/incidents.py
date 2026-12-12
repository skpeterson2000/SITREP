"""Incidents entered by hand: what the operator saw, or was told.

Not every incident arrives as a feed. Some are witnessed, some come by
phone or by a neighbor at the door. An incident has a type, what happened,
where (a point picked on the map, a grid square, or latitude and longitude),
when it was seen, a severity, and how it is known: witnessed, or received
from someone. It stays on the map until the operator closes it, or for
OPEN_DAYS after it was last changed, and every change is kept in
incidents.json in the state folder, so a restart loses nothing.

Entering an incident sends nothing anywhere. Passing it on to the net is
the Report dialog, a separate press, with all its rules.
"""

import json
import logging
import re
import secrets
import threading
import time

from . import geo
from .events import Event, clamp_severity

log = logging.getLogger("sitrep.incidents")

TYPES = ["Fire", "Medical", "Crash", "Flooding", "Power outage", "Road closed",
         "Hazardous materials", "Storm damage", "Police activity", "Missing person",
         "Shelter", "Supplies needed", "Other"]
HOW = ("witnessed", "received")
OPEN_DAYS = 14          # an open incident not touched in this long leaves the map
LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*$")


class Invalid(Exception):
    pass


def where(text):
    """A grid square or 'lat, lon' typed by the operator, as (lat, lon)."""
    text = (text or "").strip()
    if not text:
        return None
    m = LATLON.match(text)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if geo.valid_position(lat, lon):
            return (lat, lon)
        raise Invalid("%s is not a position on the earth" % text)
    pos = geo.maidenhead(text)
    if pos is None:
        raise Invalid("%r is neither a grid square nor latitude, longitude" % text)
    return pos


class Incidents:
    def __init__(self, path, store, clock=None, seed=()):
        self.path = path            # incidents.json, or None for a demo that writes nothing
        self.store = store
        self.clock = clock or time.time
        self._lock = threading.Lock()
        self.items = {}
        self._load()
        # Seeded incidents (the demo's) are part of the starting picture,
        # like a saved record, so they are in place before the first publish
        # and are not shown as new.
        now = self.clock()
        for body in seed:
            it = self._clean(body)
            it.update({"id": secrets.token_hex(4), "created": now, "updated": now,
                       "status": "open", "by": "seed", "history": []})
            self.items[it["id"]] = it
        self._publish()

    def _load(self):
        if self.path is None or not self.path.exists():
            return
        try:
            for it in json.loads(self.path.read_text(encoding="utf-8")):
                self.items[it["id"]] = it
        except (OSError, ValueError, KeyError, TypeError) as e:
            # Kept aside, never overwritten: the operator's record matters.
            bad = self.path.with_suffix(".unreadable-%d.json" % int(time.time()))
            log.error("cannot read %s (%s); moved it to %s and started empty", self.path, e, bad)
            try:
                self.path.rename(bad)
            except OSError:
                pass

    def _save(self):
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(sorted(self.items.values(), key=lambda i: i["created"]),
                                  indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def _clean(self, body, old=None):
        it = dict(old or {})
        kind = str(body.get("type", it.get("type", ""))).strip()
        if kind not in TYPES:
            raise Invalid("type must be one of: " + ", ".join(TYPES))
        what = str(body.get("what", it.get("what", ""))).strip()[:500]
        if not what:
            raise Invalid("say what happened")
        how = str(body.get("how", it.get("how", "witnessed"))).strip().lower()
        if how not in HOW:
            raise Invalid("how must be witnessed or received")
        heard_from = str(body.get("from", it.get("from", ""))).strip()[:80]
        if how == "received" and not heard_from:
            raise Invalid("say who or what it was received from")
        if "lat" in body and body.get("lat") is not None:
            try:
                pos = (float(body["lat"]), float(body["lon"]))
            except (TypeError, ValueError, KeyError):
                raise Invalid("lat and lon must be numbers") from None
            if not geo.valid_position(*pos):
                raise Invalid("that is not a position on the earth")
        elif "where" in body:
            pos = where(body.get("where"))
        else:
            pos = (it["lat"], it["lon"]) if it.get("lat") is not None else None
        seen = body.get("seen", it.get("seen"))
        try:
            seen = float(seen) if seen not in (None, "") else self.clock()
        except (TypeError, ValueError):
            raise Invalid("seen must be a time") from None
        it.update({
            "type": kind, "what": what, "how": how,
            "from": heard_from if how == "received" else "",
            "place": str(body.get("place", it.get("place", ""))).strip()[:120],
            "lat": None if pos is None else round(pos[0], 5),
            "lon": None if pos is None else round(pos[1], 5),
            "seen": seen,
            "severity": clamp_severity(body.get("severity", it.get("severity", 2))),
        })
        return it

    def add(self, body, client):
        now = self.clock()
        with self._lock:
            it = self._clean(body)
            it.update({"id": secrets.token_hex(4), "created": now, "updated": now,
                       "status": "open", "by": client, "history": []})
            self.items[it["id"]] = it
            self._save()
        log.info("incident %s entered from %s: %s, %s", it["id"], client, it["type"], it["what"])
        self._publish()
        return it

    def update(self, iid, body, client):
        now = self.clock()
        with self._lock:
            old = self.items.get(iid)
            if old is None:
                raise Invalid("no incident %s" % iid)
            if body.get("status") in ("open", "closed"):
                it = dict(old, status=body["status"])
            else:
                it = self._clean(body, old)
            changed = {k: old.get(k) for k in ("type", "what", "how", "from", "place", "lat", "lon",
                                                "seen", "severity", "status")
                       if old.get(k) != it.get(k)}
            if changed:
                it["history"] = old.get("history", []) + [{"time": now, "by": client, "was": changed}]
                it["updated"] = now
            self.items[iid] = it
            self._save()
        log.info("incident %s %s from %s", iid, "closed" if it["status"] == "closed" else "updated", client)
        self._publish()
        return it

    def listing(self):
        with self._lock:
            return sorted(self.items.values(), key=lambda i: i["updated"], reverse=True)

    def events(self):
        out = []
        for it in self.listing():
            if it["status"] != "open":
                continue
            known = "witnessed" if it["how"] == "witnessed" else "received from " + it["from"]
            out.append(Event(
                id=it["id"],
                source="manual",
                kind="incident",
                title="%s: %s" % (it["type"], it["what"]),
                time=it["seen"],
                severity=it["severity"],
                points=[] if it["lat"] is None else [(it["lat"], it["lon"])],
                summary="Entered here, %s." % known,
                place=it["place"],
                expires=it["updated"] + OPEN_DAYS * 86400,
                tier_hint="local",
            ))
        return out

    def _publish(self):
        self.store.replace("manual", self.events(), self.clock())
