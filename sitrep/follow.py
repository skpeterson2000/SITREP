"""Events followed by hand, and the world's worst taken off the bar, kept
across a restart.

Scott, 2026-12-18, of a magnitude 7 east of Hokkaido that was in the list
and nowhere else: "significant enough to follow, to me. I see no
mechanism to add those or remove those." The bar under the map (the top
of the list on a narrow screen) held only what was in the Local or
Regional ring or near a followed place. Now it also holds:

- the world's worst, by themselves (events.world): beyond the Regional
  ring, an extreme earthquake, volcano or disaster, and a tsunami
  Warning, Advisory or Threat;
- any event somebody followed: Follow in its popup. It stays
  events.FOLLOW_DAYS, even after its feed has dropped it (a USGS day
  feed forgets an earthquake after 24 hours), shown from the copy last
  seen and marked as no longer in its feed.

The x on a card stops following, or takes one of the world's worst off
the bar; Follow puts it back. A warning for the station's own rings has
no x: it leaves when it ends. What is followed is the unit's, the same
on every display, and any display may change it: it is a choice of what
to keep in sight, and changes nothing else.

The Store holds the two lists (events.Store.follow, unfollow); this
keeps them in followed.json in the state folder, written at each
change. The demo keeps nothing.
"""

import dataclasses
import json
import logging
import os
import threading

from .events import Event

log = logging.getLogger("sitrep.follow")


def _event(d):
    names = {f.name for f in dataclasses.fields(Event)}
    d = {k: v for k, v in d.items() if k in names}
    d["points"] = [tuple(p) for p in d.get("points") or []]
    d["shape"] = [[tuple(p) for p in ring] for ring in d.get("shape") or []]
    return Event(**d)


class Book:
    def __init__(self, path, store):
        self.path = path            # followed.json, or None to keep nothing
        self.store = store
        self._lock = threading.Lock()
        self._load()

    def _load(self):
        if self.path is None or not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            followed = {}
            for key, f in (data.get("followed") or {}).items():
                try:
                    followed[str(key)] = {"at": float(f["at"]), "event": _event(f["event"])}
                except (KeyError, TypeError, ValueError):
                    log.warning("followed.json: %r could not be read, and is dropped", key)
            off = {str(k): float(t) for k, t in (data.get("off") or {}).items()}
        except (OSError, ValueError, TypeError, AttributeError) as e:
            log.warning("followed.json could not be read (%s): nothing is followed", e)
            return
        self.store.set_follows(followed, off)
        if followed:
            log.info("following %d event(s) from before", len(followed))

    def save(self):
        if self.path is None:
            return
        followed, off = self.store.follows()
        data = {"followed": {k: {"at": f["at"], "event": dataclasses.asdict(f["event"])}
                             for k, f in followed.items()},
                "off": off}
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
                os.replace(tmp, self.path)
            except OSError as e:
                log.warning("followed.json could not be written (%s): kept until SITREP stops", e)

    def set(self, key, on, now=None):
        """Follow or stop; False when the picture has no such event."""
        if on:
            if not self.store.follow(key, now):
                return False
        else:
            self.store.unfollow(key, now)
        self.save()
        return True
