"""Road conditions for the Street map: the state DOTs' winter reports,
gathered by Iowa DOT (Scott, 2026-12-11: "add road conditions to the
street map ... the ability to click and see road conditions in an instant
would be a nice feature").

Two public ArcGIS layers of Iowa DOT's, CC BY 4.0, with no key:
- Winter Road Conditions - Midwest Region: Minnesota, Wisconsin, Illinois,
  North and South Dakota, Nebraska, Kansas and Missouri, each state's own
  report, a segment of highway at a time, with the state's own words for it
  ("Damp Pavement With Slick Spots") and, for Minnesota, the segment's page
  on 511mn.org.
- Iowa 511 Winter Road Conditions: Iowa, which the Midwest layer leaves out.
Both grade a segment in the same five classes, drawn in the publisher's
colors on the page: Seasonal (normal for the season), Partially Covered,
Completely Covered, Travel Not Advised, Impassable. They are kept from
October 15 to April 15, every 10 minutes; out of season a report can be old,
and the page says when each was made.

The whole of each layer is asked for, the same for everyone, never the
area around the station, which would say roughly where the station is. That
is about 8,000 segments and 480 KB on the wire, in pages of PAGE. Asked
for only while a display shows the Street map, at most every FRESH_S, on a
thread of its own, so the page that asked is answered at once with what is
held. A fetch that fails keeps the last reports, with their times, and a
line in the log, and is not tried again for RETRY_S. The reports are kept
in the state folder too, so a restart while ArcGIS is down still draws
them.

The page asks for the view it shows (view()), so a Pi's browser draws only
the segments there; zoomed out past FULL_ZOOM, only those not Seasonal.
Standard library only.
"""

import gzip
import json
import logging
import threading
import time
import urllib.parse
from pathlib import Path

from . import fetch

log = logging.getLogger("sitrep.roads")

SERVICES = "https://services.arcgis.com/8lRhdTsQyJpO52F1/arcgis/rest/services/"
MIDWEST = SERVICES + "Midwest_Winter_Road_Conditions_View/FeatureServer/0/query"
IOWA = SERVICES + "511_IA_Road_Conditions_View/FeatureServer/0/query"
MIDWEST_FIELDS = "ROUTE_NAME,SEGMENT_NAME,ROAD_CONDITION,HEADLINE,DESCRIPTION,REPORT_UPDATED,STATUS,SOURCE,SOURCE_LINK"
IOWA_FIELDS = "ROUTE_NAME,LONG_NAME,ROAD_CONDITION,HL_PAVEMENT_CONDITION,PH_PAVEMENT_CONDITION,CARS_MSG_UPDATE_DATE"
PAGE = 2000             # the layers' own limit on one answer
MAX_PAGES = 10
FRESH_S = 600           # the publisher updates every 10 minutes
RETRY_S = 300           # a failed fetch is not tried again before this
FULL_ZOOM = 7           # zoomed out past this, only the segments not Seasonal
SIMPLIFY_DEG = 0.001    # what a line may lose, about 100 m: the map is not a survey
CREDIT = "Road conditions: state DOTs, gathered by Iowa DOT (CC BY 4.0)"

CLASSES = {1: "Seasonal", 2: "Partially Covered", 3: "Completely Covered",
           4: "Travel Not Advised", 5: "Impassable"}
BY_NAME = {v.lower(): k for k, v in CLASSES.items()}


def page_url(base, fields, offset):
    """One page of a layer: every segment, the same for everyone."""
    q = {"where": "1=1", "outFields": fields, "outSR": "4326", "f": "geojson",
         "maxAllowableOffset": str(SIMPLIFY_DEG), "geometryPrecision": "4",
         "orderByFields": "OBJECTID", "resultOffset": str(offset), "resultRecordCount": str(PAGE)}
    return base + "?" + urllib.parse.urlencode(q)


def _lines(geom):
    """A GeoJSON line's parts as [[lat, lon], ...] lists, or []."""
    if not isinstance(geom, dict):
        return []
    kind, coords = geom.get("type"), geom.get("coordinates") or []
    parts = [coords] if kind == "LineString" else coords if kind == "MultiLineString" else []
    out = []
    for part in parts:
        try:
            pts = [[round(float(p[1]), 4), round(float(p[0]), 4)] for p in part]
        except (TypeError, ValueError, IndexError):
            continue
        if len(pts) >= 2:
            out.append(pts)
    return out


def _seconds(ms):
    return ms / 1000.0 if isinstance(ms, (int, float)) and ms > 0 else None


def _link(url):
    return url if isinstance(url, str) and url.startswith(("https://", "http://")) else None


def _text(s):
    return s.strip() if isinstance(s, str) else ""


def segment(props, geom, iowa=False):
    """A segment for the page, or None: one with no class (no report), an
    inactive one, or one with no line."""
    p = props or {}
    if iowa:
        c = BY_NAME.get(_text(p.get("ROAD_CONDITION")).lower())
        said = _text(p.get("PH_PAVEMENT_CONDITION")) or _text(p.get("HL_PAVEMENT_CONDITION"))
        out = {"route": _text(p.get("ROUTE_NAME")), "where": _text(p.get("LONG_NAME")),
               "t": _seconds(p.get("CARS_MSG_UPDATE_DATE")), "src": "Iowa DOT", "link": None,
               "stale": False}
    else:
        status = _text(p.get("STATUS")).upper()
        if status.startswith("INACTIVE"):
            return None
        c = p.get("ROAD_CONDITION")
        said = _text(p.get("DESCRIPTION")) or _text(p.get("HEADLINE"))
        out = {"route": _text(p.get("ROUTE_NAME")), "where": _text(p.get("SEGMENT_NAME")),
               "t": _seconds(p.get("REPORT_UPDATED")), "src": _text(p.get("SOURCE")),
               "link": _link(p.get("SOURCE_LINK")), "stale": "STALE" in status}
    if c not in CLASSES:
        return None
    line = _lines(geom)
    if not line:
        return None
    out.update(c=c, said=said if said.lower() != CLASSES[c].lower() else "", line=line)
    return out


def parse(body, iowa=False):
    """A page of a layer as fetched: (segments, how many features it held).
    Raises ValueError on a page that is not GeoJSON."""
    try:
        doc = json.loads(body)
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError("not JSON: %s" % e) from None
    if not isinstance(doc, dict) or not isinstance(doc.get("features"), list):
        err = doc.get("error") if isinstance(doc, dict) else None
        raise ValueError("ArcGIS said %s" % (err.get("message") if isinstance(err, dict) else "no features"))
    feats = doc["features"]
    segs = []
    for f in feats:
        if isinstance(f, dict):
            s = segment(f.get("properties"), f.get("geometry"), iowa)
            if s:
                segs.append(s)
    return segs, len(feats)


def box(seg):
    """A segment's extent, (south, west, north, east)."""
    lats = [p[0] for part in seg["line"] for p in part]
    lons = [p[1] for part in seg["line"] for p in part]
    return min(lats), min(lons), max(lats), max(lons)


class Roads:
    def __init__(self, getter=None, clock=None, keep=None):
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        self.keep = Path(keep) if keep else None
        self._lock = threading.Lock()
        self._segs = None           # [(box, segment)], or None until something is held
        self.fetched = None         # when the held reports were fetched
        self.error = None
        self.tried = float("-inf")
        self._busy = False
        self._looked = False

    # --- kept on the unit ---

    def _kept(self):
        """What the last start fetched, read once, if nothing newer is held."""
        if self._looked or not self.keep:
            return
        self._looked = True
        path = self.keep / "roads.json.gz"
        try:
            doc = json.loads(gzip.decompress(path.read_bytes()))
            segs, fetched = doc["segments"], float(doc["fetched"])
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.warning("roads: cannot use the kept %s (%s); asking again", path.name, e)
            return
        self._segs = [(box(s), s) for s in segs]
        self.fetched = fetched
        log.info("roads: %d segments kept from before this start, fetched %s",
                 len(segs), time.strftime("%Y-%m-%d %H:%M", time.localtime(fetched)))

    def _store(self, segs, fetched):
        if not self.keep:
            return
        try:
            self.keep.mkdir(parents=True, exist_ok=True)
            tmp = self.keep / "roads.json.gz.tmp"
            tmp.write_bytes(gzip.compress(json.dumps({"fetched": fetched, "segments": segs}).encode()))
            tmp.replace(self.keep / "roads.json.gz")
        except OSError as e:
            log.warning("roads: cannot keep the reports in %s: %s", self.keep, e)

    # --- the fetch ---

    def _layer(self, base, fields, iowa):
        segs = []
        for n in range(MAX_PAGES):
            try:
                got, count = parse(self.getter(page_url(base, fields, n * PAGE)), iowa)
            except ValueError as e:
                raise fetch.FetchError(str(e)) from None
            segs += got
            if count < PAGE:
                break
        return segs

    def fetch_now(self):
        """Ask both layers, and hold what comes back. Any failure keeps what
        was held before."""
        t0 = time.monotonic()
        try:
            segs = self._layer(MIDWEST, MIDWEST_FIELDS, False) + self._layer(IOWA, IOWA_FIELDS, True)
        except fetch.FetchError as e:
            with self._lock:
                self.error = str(e)
                held = self.fetched
            log.warning("roads: %s; %s", e, "keeping the reports fetched %s"
                        % time.strftime("%H:%M", time.localtime(held)) if held else "nothing to show yet")
            return False
        now = self.clock()
        with self._lock:
            self._segs = [(box(s), s) for s in segs]
            self.fetched, self.error = now, None
        self._store(segs, now)
        bad = sum(1 for s in segs if s["c"] > 1)
        log.info("roads: %d segments, %d not Seasonal, in %.1f s", len(segs), bad, time.monotonic() - t0)
        return True

    def _due(self, now):
        """Start a fetch on a thread of its own if one is due. Lock held."""
        if self._busy or now - self.tried < RETRY_S:
            return
        if self.fetched is not None and now - self.fetched < FRESH_S:
            return
        self._busy, self.tried = True, now

        def run():
            try:
                self.fetch_now()
            finally:
                with self._lock:
                    self._busy = False
        threading.Thread(target=run, name="roads", daemon=True).start()

    # --- for the page ---

    def view(self, south, west, north, east, zoom):
        """The segments within a view, what the page draws. Asking starts a
        fetch when the reports held are old; the answer is what is held now."""
        now = self.clock()
        with self._lock:
            self._kept()
            self._due(now)
            if self._segs is None:
                return {"available": False, "now": now, "credit": CREDIT,
                        "why": self.error or "asking the state DOTs", "busy": self._busy}
            only_bad = zoom < FULL_ZOOM
            segs = [s for (s0, w0, n0, e0), s in self._segs
                    if n0 >= south and s0 <= north and e0 >= west and w0 <= east
                    and not (only_bad and s["c"] == 1)]
            return {"available": True, "now": now, "fetched": self.fetched, "error": self.error,
                    "busy": self._busy, "only_bad": only_bad, "credit": CREDIT, "segments": segs}
