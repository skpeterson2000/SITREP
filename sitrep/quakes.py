"""An earthquake's shaking, for the map shown when the Monitor visits one.

Scott, 2026-12-17, asked which maps would best be shown for an
earthquake, as a weather alert has its radar and wind: the quake with how
far its shaking reached, the quakes round it, and whether a tsunami is
flagged. The last two SITREP has already. The first is the USGS's
ShakeMap: for a significant quake it publishes lines of equal shaking
(Modified Mercalli intensity), a few kilobytes.

Asked for only when a display visits or opens an earthquake, never by the
clock: two requests to earthquake.usgs.gov, the quake's detail and then
the lines it names, kept an hour (a ShakeMap is revised as reports come
in). A quake with no ShakeMap, most small ones, says so and is not asked
about again for the hour. The demo asks nothing.
"""
import json
import logging
import re
import threading
import time
from collections import OrderedDict
from urllib.parse import urlsplit

from . import fetch, geo

log = logging.getLogger("sitrep.quakes")

DETAIL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/detail/%s.geojson"
HOST = "earthquake.usgs.gov"
ID_OK = re.compile(r"^[a-z0-9]{4,24}$")
KEEP_S = 3600.0
KEPT = 24
NEARBY_KM = 300.0
MOST_POINTS = 6000
# Modified Mercalli intensity, as the USGS words it.
FELT = {1: "not felt", 2: "weak", 3: "weak", 4: "light", 5: "moderate", 6: "strong", 7: "very strong",
        8: "severe", 9: "violent", 10: "extreme"}


def lines(body):
    """The ShakeMap's lines of equal intensity: [{mmi, color, lines}], each
    line a list of [lat, lon], the weakest first. Raises ValueError on what
    is not such a file; a feature that is not a line is passed over."""
    data = json.loads(body)
    feats = data.get("features") if isinstance(data, dict) else None
    if not isinstance(feats, list):
        raise ValueError("not a ShakeMap's lines")
    out, points = [], 0
    for f in feats:
        try:
            p, g = f["properties"], f["geometry"]
            mmi = float(p["value"])
            color = str(p.get("color") or "")
            if not re.match(r"^#[0-9a-fA-F]{6}$", color):
                color = "#ffffff"
            parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]] \
                if g["type"] == "LineString" else []
            kept = []
            for part in parts:
                line = [[round(float(lat), 3), round(float(lon), 3)] for lon, lat in (c[:2] for c in part)
                        if geo.valid_position(float(lat), float(lon))]
                if len(line) > 1 and points + len(line) <= MOST_POINTS:
                    points += len(line)
                    kept.append(line)
            if kept and 1 <= mmi <= 12:
                out.append({"mmi": mmi, "color": color, "lines": kept})
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    out.sort(key=lambda c: c["mmi"])
    return out


class Shaking:
    def __init__(self, getter=None, clock=None):
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        self._lock = threading.Lock()
        self._kept = OrderedDict()      # quake id -> (when, answer)

    def get(self, quake_id):
        """{"available", "max", "felt", "contours"} or {"available": False,
        "why"} for the quake with this USGS id."""
        quake_id = str(quake_id)
        if not ID_OK.match(quake_id):
            return {"available": False, "why": "not a USGS earthquake"}
        with self._lock:        # one asking at a time; a second display waits and gets the kept answer
            had = self._kept.get(quake_id)
            if had and self.clock() - had[0] < KEEP_S:
                return had[1]
            try:
                ans = self._ask(quake_id)
            except (fetch.FetchError, ValueError, KeyError, TypeError) as e:
                log.info("no shaking map for %s: %s", quake_id, e)
                if had and had[1].get("available"):
                    return had[1]       # the last good one, while the USGS cannot be reached
                ans = {"available": False, "why": "the USGS could not be asked"}
            self._kept[quake_id] = (self.clock(), ans)
            self._kept.move_to_end(quake_id)
            while len(self._kept) > KEPT:
                self._kept.popitem(last=False)
            return ans

    def _ask(self, quake_id):
        detail = json.loads(self.getter(DETAIL % quake_id))
        maps = ((detail.get("properties") or {}).get("products") or {}).get("shakemap") or []
        if not maps:
            return {"available": False, "why": "the USGS has drawn no shaking map for this one"}
        url = ((maps[0].get("contents") or {}).get("download/cont_mmi.json") or {}).get("url") or ""
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname != HOST:
            raise ValueError("its lines are not at the USGS")
        contours = lines(self.getter(url))
        if not contours:
            return {"available": False, "why": "its shaking map has no lines"}
        top = contours[-1]["mmi"]
        try:
            top = max(top, float(maps[0]["properties"]["maxmmi"]))
        except (KeyError, TypeError, ValueError):
            pass
        return {"available": True, "max": round(top, 1), "felt": FELT.get(min(10, int(round(top))), ""),
                "contours": contours}


def nearby(ev, events, km=NEARBY_KM):
    """How many other earthquakes the snapshot holds within km of this one."""
    if ev.get("lat") is None:
        return 0
    return sum(1 for e in events if e.get("kind") == "quake" and e["key"] != ev["key"] and e.get("lat") is not None
               and geo.distance_km(ev["lat"], ev["lon"], e["lat"], e["lon"]) <= km)
