"""The talkgroup directory: names and details from OP25 and TowerWitch, so
SITREP calls a talkgroup what they call it.

Three places, read in this order, each filling what the one before left:

1. OP25's own tags files: the tgid_tags_file each OP25 config names
   (*.json in OP25's apps folder, and trunk.tsv). Tab-separated: tgid, tag,
   and sometimes a priority. These are the tags OP25 shows and logs, so they
   are the names SITREP shows, and an OP25 log and SITREP agree.
2. TowerWitch's data/talkgroups.json (talkgroup_store.py), imported from a
   RadioReference export: description, agency, category and whether
   RadioReference lists the talkgroup as encrypted. It fills the details,
   and the name where OP25 has none.
3. [[talkgroups]] in sitrep.toml: the operator's word, over both.

Neither OP25 nor TowerWitch says where a talkgroup serves. When
TowerWitch's agency or description names a county ("Crow Wing County
Fire"), SITREP puts the talkgroup at that county's internal point in the
station's own state, and says the place is inferred. A [[talkgroups]]
entry with lat and lon overrides it.

OP25's Smart Colors come along too: the smart_colors list in the
terminal section of an OP25 config, which colors a talkgroup on OP25's own
page by the first group with a keyword in its name, case ignored. SITREP
colors its P25 entries by the same list and the same rule, so a talkgroup
is the same color on both. The apps folder can hold several configs; the
one most recently changed that has a list is used, and the log names it.

Each file is read again when it changes, so a fresh import in TowerWitch
or a new tags file in OP25 reaches SITREP without a restart. A file that
is missing is skipped with one line in the log; one that cannot be read
leaves the last good directory in place.
"""

import csv
import json
import logging
import re
import threading
import time
from pathlib import Path

from . import geo

log = logging.getLogger("sitrep.talkgroups")

COUNTY = re.compile(r"\b([A-Z][A-Za-z.' ]{1,30}?)\s+(?:County|Co\.?)(?=\W|$)")


def read_tags_tsv(path):
    """OP25's tgid tags file: {tgid: {"tag", "priority"}}."""
    out = {}
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.reader(f, delimiter="\t"):
            if len(row) < 2 or not row[0].strip().isdigit():
                continue
            tgid = int(row[0])
            if tgid in out:
                continue        # OP25 keeps the first too
            ent = {"tag": row[1].strip()}
            if len(row) > 2 and row[2].strip().isdigit():
                ent["priority"] = int(row[2])
            out[tgid] = ent
    return out


def op25_tags_files(apps_dir):
    """The tags files OP25's configs in apps_dir name, as paths."""
    apps = Path(apps_dir).expanduser()
    names = []
    for cfg in sorted(apps.glob("*.json")):
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                v = node.get("tgid_tags_file")
                if isinstance(v, str) and v.strip():
                    names.append(v.strip())
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
    trunk = apps / "trunk.tsv"
    if trunk.exists():
        try:
            with trunk.open(encoding="utf-8", errors="replace", newline="") as f:
                for row in csv.DictReader(f, delimiter="\t"):
                    v = (row.get("TGID Tags File") or "").strip()
                    if v:
                        names.append(v)
        except (OSError, csv.Error):
            pass
    seen, out = set(), []
    for n in names:
        p = (apps / n) if not Path(n).is_absolute() else Path(n)
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def read_towerwitch(path, system=""):
    """TowerWitch's talkgroups.json: {tgid: {...}} for one system, or all."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for sid, entry in (data.get("systems") or {}).items():
        if system and str(sid) != str(system):
            continue
        for t in entry.get("talkgroups") or []:
            try:
                tgid = int(t["decimal"])
            except (KeyError, TypeError, ValueError):
                continue
            if tgid in out:
                out[tgid].setdefault("also", []).append(t.get("description") or t.get("alpha_tag") or "")
                continue        # RadioReference lists some twice; the first leads
            out[tgid] = {"alpha_tag": (t.get("alpha_tag") or "").strip(),
                         "description": (t.get("description") or "").strip(),
                         "agency": (t.get("agency") or "").strip(),
                         "category": (t.get("tag") or "").strip(),
                         "encrypted": bool(t.get("encrypted")),
                         "system": str(sid)}
    return out


def county_point(text, state):
    """The internal point of a county named in text, within state."""
    if not text or not state:
        return None
    table = geo.counties()
    for m in COUNTY.finditer(text):
        name = m.group(1).strip().rstrip(".").lower()
        for lat, lon, cname, st in table.values():
            if st == state and cname.lower() in (name + " county", name + " parish"):
                return (lat, lon, cname)
    return None


def station_state(station):
    """The state of the county nearest the station, e.g. "MN"."""
    if station is None:
        return ""
    best = min(geo.counties().values(), key=lambda c: geo.distance_km(station[0], station[1], c[0], c[1]))
    return best[3]


COLOR = re.compile(r"^#[0-9A-Fa-f]{3,8}$|^[a-zA-Z]{3,20}$")


def read_smart_colors(path):
    """An OP25 config's terminal.smart_colors as [(keywords, color)], or
    None if it has none. A color must be a #hex or a CSS color name, so
    nothing else reaches the page's style."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    groups = (data.get("terminal") or {}).get("smart_colors") if isinstance(data, dict) else None
    if not isinstance(groups, list) or not groups:
        return None
    out = []
    for g in groups:
        if not isinstance(g, dict):
            continue
        keys = [str(k).lower() for k in g.get("keywords") or [] if str(k).strip()]
        color = str(g.get("color") or "").strip()
        if keys and COLOR.match(color):
            out.append((keys, color))
    return out


def smart_color(groups, text):
    """OP25's rule: the first group with a keyword in the text, case
    ignored; "" when none has."""
    t = (text or "").lower()
    for keys, color in groups or []:
        if any(k in t for k in keys):
            return color
    return ""


class Directory:
    def __init__(self, op25_apps="", towerwitch="", system="", manual=None, station=None):
        self.op25_apps = op25_apps
        self.towerwitch = towerwitch
        self.system = str(system or "")
        self.manual = {int(t["tgid"]): t for t in (manual or []) if "tgid" in t}
        self.state = station_state(station)
        self._mtimes = None
        self._lock = threading.Lock()
        self.entries = {}
        self.sources = {}
        self._warned = set()
        self.colors = []            # OP25's Smart Colors, [(keywords, color)]
        self.colors_from = None
        self._colors_key = None
        self._colors_checked = 0.0
        self.refresh()

    def _files(self):
        files = []
        if self.op25_apps:
            apps = Path(self.op25_apps).expanduser()
            if apps.is_dir():
                files += [("op25", p) for p in op25_tags_files(apps)]
            else:
                self._once("op25-dir", "no OP25 apps folder at %s: OP25's tags not used" % apps)
        if self.towerwitch:
            files.append(("towerwitch", Path(self.towerwitch).expanduser()))
        return files

    def _once(self, key, msg):
        if key not in self._warned:
            self._warned.add(key)
            log.info(msg)

    def refresh(self):
        """Read the files again if any has changed. Cheap when none has."""
        files = self._files()
        mtimes = []
        for _, p in files:
            try:
                mtimes.append((str(p), p.stat().st_mtime))
            except OSError:
                mtimes.append((str(p), None))
        if mtimes == self._mtimes:
            return False
        entries, sources = {}, {}
        for kind, p in files:
            if not p.exists():
                self._once("missing-" + str(p), "no %s talkgroups at %s yet" % (kind, p))
                continue
            try:
                got = read_tags_tsv(p) if kind == "op25" else read_towerwitch(p, self.system)
            except (OSError, ValueError, csv.Error) as e:
                log.warning("cannot read %s talkgroups at %s (%s): keeping the last directory", kind, p, e)
                return False
            sources[str(p)] = {"kind": kind, "count": len(got)}
            for tgid, ent in got.items():
                cur = entries.setdefault(tgid, {"tgid": tgid})
                if kind == "op25":
                    cur.setdefault("tag", ent["tag"])
                    if "priority" in ent:
                        cur.setdefault("priority", ent["priority"])
                else:
                    for k, v in ent.items():
                        cur.setdefault(k, v)
        for tgid, ent in entries.items():
            words = " ".join(x for x in (ent.get("agency"), ent.get("description")) if x)
            hit = county_point(words, self.state)
            if hit:
                ent["lat"], ent["lon"] = hit[0], hit[1]
                ent["area"] = "%s, %s (inferred from TowerWitch)" % (hit[2], self.state)
        for tgid, m in self.manual.items():
            cur = entries.setdefault(tgid, {"tgid": tgid})
            cur.update({k: v for k, v in m.items() if v not in (None, "")})
            if m.get("label"):
                cur["tag"] = cur["manual_label"] = m["label"]
        with self._lock:
            self.entries, self.sources, self._mtimes = entries, sources, mtimes
        log.info("talkgroups: %d known (%s)", len(entries),
                 ", ".join("%s %d" % (v["kind"], v["count"]) for v in sources.values()) or "none from files")
        return True

    def _refresh_colors(self):
        """Look for OP25's Smart Colors again, at most every ten seconds,
        reading a config only when one has changed."""
        now = time.monotonic()
        if now - self._colors_checked < 10:
            return
        self._colors_checked = now
        apps = Path(self.op25_apps).expanduser() if self.op25_apps else None
        if apps is None or not apps.is_dir():
            return
        try:
            configs = sorted(((p.stat().st_mtime, p) for p in apps.glob("*.json")), reverse=True)
        except OSError:
            return
        key = [(str(p), m) for m, p in configs]
        if key == self._colors_key:
            return
        self._colors_key = key
        for _, p in configs:
            try:
                groups = read_smart_colors(p)
            except (OSError, ValueError):
                continue
            if groups is not None:
                if (groups, p) != (self.colors, self.colors_from):
                    log.info("talkgroups: %d Smart Colors groups from %s", len(groups), p)
                self.colors, self.colors_from = groups, p
                return
        self.colors, self.colors_from = [], None

    def color(self, text):
        """A talkgroup's Smart Color from OP25's config, or ""."""
        self._refresh_colors()
        return smart_color(self.colors, text)

    def get(self, tgid):
        with self._lock:
            return self.entries.get(int(tgid), {})

    def label(self, tgid, live_tag=""):
        """What to call a talkgroup: the operator's own label; then OP25's
        live tag, as OP25's logs do; then the directory; then its number."""
        e = self.get(tgid)
        return (e.get("manual_label") or live_tag or e.get("tag") or e.get("alpha_tag")
                or "Talkgroup %d" % int(tgid))

    def details(self, tgid):
        """One line of what TowerWitch knows: description, agency, category."""
        e = self.get(tgid)
        bits = [e.get("description"), e.get("agency"), e.get("category")]
        seen, out = set(), []
        for b in bits:
            if b and b.lower() not in seen:
                seen.add(b.lower())
                out.append(b)
        return "; ".join(out)
