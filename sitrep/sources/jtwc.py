"""Tropical cyclones from the Joint Typhoon Warning Center: the typhoons
of the western North Pacific, and the cyclones of the Indian Ocean and
the South Pacific, each with its forecast track, its wind field now and
forecast, its danger swath, where it has been, and the newest satellite
fix of its center.

The National Hurricane Center's list (sources/nhc.py) stops at the date
line. West of it the storms are other centers', a different one for each
sea, each with its own files. The Joint Typhoon Warning Center, the US
Navy's and Air Force's at Pearl Harbor, writes warnings on all of them
in one form, so it is the one source read here:

https://www.metoc.navy.mil/jtwc/rss/jtwc.rss is its feed, 2 KB when the
seas are quiet. It is not a list of storms but three paragraphs of HTML,
one for the northwest Pacific and north Indian Ocean, one for the
central and eastern Pacific and one for the southern hemisphere, each
storm a heading, "Super Typhoon 30W (In-fa) Warning #20", over the
addresses of its products. Two of a storm's products are read, both at
www.metoc.navy.mil/jtwc/products/:

- its data file ("JMV 3.0 Data", wp3026.tcw, 10 KB): the warning as a
  table. A line for the warning itself, "2026102806 30W IN-FA 020 01 280
  10 SATL 030": its hour, the storm's number and name, the warning's
  number, and the way it moves, 280 degrees at 10 knots. Then a line for
  its position at that hour and for each forecast position, at 12, 24,
  36, 48, 72, 96 and 120 hours: "T012 155N 1563E 135 R064 040 NE QD ...",
  tenths of a degree, the highest sustained wind in knots (a one-minute
  average, as NHC's is), and how far the winds of 64, 50 and 34 knots
  reach in each quarter, in nautical miles. Under "AMP" it says where
  the storm is forecast to become extratropical or to dissipate, and the
  remarks give the lowest pressure. After the remarks, under "//", is
  where the storm has been: a line every six hours since JTWC first
  followed it, "3026102518 133N1639E  80", the storm's number and
  season, the hour, the position and the wind. A line is repeated for
  each wind its radii were given for, and is read once;
- its overlay (wp3026.kmz, 450 KB, most of it JTWC's emblem): read for
  one outline, the "34 knot Danger Swath". JTWC has no cone. The swath
  is what its warning graphic shades: where winds of 34 knots could be
  found, from the forecast track, the storm's forecast size and JTWC's
  past track errors. So it is wider than a cone, and unlike one it does
  speak of the wind.

A third is read more often, where the feed names it, as it does for
most storms:

- its satellite fix bulletin (wp3026fix.txt, under 1 KB): where one
  satellite's picture put the center, about every three hours, as
  lettered lines: "B. 28/0830Z", "C. 15.21N", "D. 158.38E", "E.
  ONE/GK2A", the hour, the position and the satellite. A warning's own
  position is three hours old when it is issued and stands six, so the
  fix is up to nine hours newer. It is a raw fix, one analyst's reading
  of one picture, and not the position JTWC warns on, and it is marked
  and worded as that. The feed does not say when the bulletin changes,
  so it is asked for every half hour.

JTWC's own "3 hour position update", its forecasters' composite, is
published only as a picture, the position printed in its title, and
for some storms only. It is not read. Where the feed has one, the card
says so and links to it.

The wind field is drawn from the table's numbers, a quarter circle for
each quarter, which is all JTWC's own outlines are.

The storms of the eastern and central Pacific are in the feed too. They
are the Hurricane Center's, which has more on each, and are left to it.
A formation alert, a storm not yet formed, has no warning and is not
read.

They are fetched once for each warning, not at every poll (with_files),
and only from metoc.navy.mil over https, whatever address the feed
names. A storm whose data file cannot be had is not shown; one whose
overlay cannot is shown without its swath.

A storm is one event, at its center, under the name of its data file
("wp3026": the basin, the storm's number in its season, the season).
Severity is by its wind, as NHC's storms: 64 knots and up extreme, 34
severe, less moderate. What it is called is JTWC's own heading for it;
JTWC gives no category.

JTWC is not the warning center for any country's coast: each country's
weather service is, and the storm's card says so.

Read on archived copies of the feed and of the files of four storms of
2026 (tests/data, tests/test_jtwc.py): nothing was active on 2026-12-20,
when this was written.
"""

import calendar
import html
import json
import logging
import math
import re
import time
from urllib.parse import urlsplit

from .. import geo
from ..events import Event
from ..fetch import FetchError
from . import nhc

log = logging.getLogger("sitrep.sources.jtwc")

URL = "https://www.metoc.navy.mil/jtwc/rss/jtwc.rss"
HOST = "metoc.navy.mil"
CENTER = "Joint Typhoon Warning Center"
# The data file's name says whose the storm is: wp the northwest Pacific,
# io the north Indian Ocean, sh the southern hemisphere. ep and cp are
# the Hurricane Center's.
STEM = re.compile(r"/jtwc/products/((wp|io|sh)\d{4})\.tcw$", re.I)
# The letter after a storm's number is the sea it formed in.
BASINS = {"W": "Western North Pacific", "A": "Arabian Sea", "B": "Bay of Bengal",
          "S": "South Indian Ocean", "P": "South Pacific"}
STORMS = 12             # kept of one feed; the busiest day seen has six
MAX_TCW = 200 * 1024
SWATH_STEP_DEG = 0.05
SWATH_MAX = 400
SWATH_CAVEAT = ("JTWC's 34-knot danger swath: where winds of tropical-storm force could be found as the storm "
                "passes, from its forecast track, its forecast size and JTWC's past track errors.")
WIND_CAVEAT = ("Each is the farthest that wind reaches in each quarter of the storm, at the hour of the "
               "warning's position: not every place inside has it. JTWC gives its wind radii over open water only.")
WHOSE = ("%s, the US Navy's and Air Force's. The warnings for a country's own coast are its weather "
         "service's." % CENTER)

HEADING = re.compile(r"([A-Za-z][A-Za-z -]*?)\s+(\d\d[A-Z])\s+\(([^)]{1,40})\)\s+Warning\s+#\s*(\d+)")
LINK = re.compile(r"""href\s*=\s*['"]([^'"]+)['"]""", re.I)
ITEM = re.compile(r"<description>(.*?)</description>", re.S)
ISSUED = re.compile(r"^\s*WT[A-Z]{2}\d\d\s+[A-Z]{4}\s+(\d\d)(\d\d)(\d\d)", re.M)
WARNING = re.compile(r"^\s*(\d{4})(\d\d)(\d\d)(\d\d)\s+(\d\d[A-Z])\s+(\S+)\s+(\d{3})\s+\d\d\s+(\d{3})\s+(\d\d)\b", re.M)
POSITION = re.compile(r"^\s*T(\d{3})\s+(\d{2,3})([NS])\s+(\d{3,4})([EW])\s+(\d{3})\b(.*)$", re.M)
RADIUS = re.compile(r"R(\d{3})\s+(\d{3})\s+NE\s+QD\s+(\d{3})\s+SE\s+QD\s+(\d{3})\s+SW\s+QD\s+(\d{3})\s+NW\s+QD")
AMP = re.compile(r"^\s*(\d{3})HR\s+(\S.*?)\s*$", re.M)
SUBJ = re.compile(r"SUBJ:\s*(.*?)\s+\d\d[A-Z]\s+\(")
PAST = re.compile(r"^\s*\d\d(\d\d)(\d\d)(\d\d)(\d\d)\s+(\d{2,3})([NS])\s*(\d{3,4})([EW])\s+(\d{1,3})\s*$", re.M)
PAST_MAX = nhc.PAST_MAX
PAST_CAVEAT = "JTWC's working best track: its positions and winds are revised after the season."
FIX_EVERY_S = 1800      # how often a storm's fix bulletin is asked for
FIX_MAX = 8 * 1024
FIX_NEW_S = 12 * 3600   # a fix this much newer than the warning's position is some other warning's
FIX_FAR_KM = 700.0      # and one this far from it is some other storm's, or misread
FIX_NUM = re.compile(r"^\s*A\.\s.*?\b(\d\d[A-Z])\s*\(", re.M)
FIX_HOUR = re.compile(r"^\s*B\.\s*(\d\d)/(\d\d)(\d\d)Z", re.M)
FIX_LAT = re.compile(r"^\s*C\.\s*(\d{1,2}(?:\.\d+)?)\s*([NS])\b", re.M)
FIX_LON = re.compile(r"^\s*D\.\s*(\d{1,3}(?:\.\d+)?)\s*([EW])\b", re.M)
FIX_BY = re.compile(r"^\s*E\.\s*\w+\s*/\s*([A-Z0-9-]{2,12})\b", re.M)
FIX_CAVEAT = ("Where one satellite's picture put the center, newer than the warning's position. It is a raw fix, "
              "not the position JTWC warns on: the storm's marker, its wind field and its forecast are the warning's.")
UPDATE = re.compile(r"/jtwc/products/(?:wp|io|sh)\d{4}(\d\d)(\d\d)\.gif$", re.I)
PRESSURE = re.compile(r"MINIMUM\s+CENTRAL\s+PRESSURE\s+AT\s+\d+Z\s+IS\s+(\d{3,4})\s+MB")
SWATH = re.compile(r"<name>[^<]*Danger\s+Swath[^<]*</name>", re.I)


def _ours(link):
    """The address, where it is JTWC's own over https; "" otherwise."""
    u = urlsplit(link)
    host = (u.hostname or "").lower()
    return link if u.scheme == "https" and (host == HOST or host.endswith("." + HOST)) else ""


def listed(body):
    """The storms the feed has warnings on, west of the date line and
    south of the equator: [{"id", "kind", "num", "name", "warning",
    "final", "tcw", "kmz", "url", "fixes", "update"}]. Raises ValueError for anything that
    is not the feed."""
    text = body.decode("utf-8", "replace") if isinstance(body, bytes) else body
    if "<rss" not in text or "<channel" not in text:
        raise ValueError("not JTWC's feed")
    out, seen = [], set()
    for item in ITEM.findall(text):
        item = html.unescape(item.replace("<![CDATA[", "").replace("]]>", ""))
        heads = list(HEADING.finditer(re.sub(r"<(?!a\b)[^>]*>", " ", item)))
        plain = re.sub(r"<(?!a\b)[^>]*>", " ", item)
        for i, m in enumerate(heads):
            part = plain[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(plain)]
            links = [_ours(x) for x in LINK.findall(part)]
            tcw = [x for x in links if STEM.search(urlsplit(x).path)]
            if not tcw or len(out) >= STORMS:
                continue
            stem = STEM.search(urlsplit(tcw[0]).path)[1].lower()
            if stem in seen:
                continue
            seen.add(stem)
            out.append({
                "id": stem, "kind": " ".join(m[1].split()), "num": m[2], "name": " ".join(m[3].split()),
                "warning": m[4].lstrip("0") or "0", "final": "final warning" in part.lower(),
                "tcw": tcw[0],
                "kmz": next((x for x in links if urlsplit(x).path.lower().endswith("/%s.kmz" % stem)), ""),
                "url": next((x for x in links if urlsplit(x).path.lower().endswith("/%sweb.txt" % stem)), ""),
                "fixes": next((x for x in links if urlsplit(x).path.lower().endswith("/%sfix.txt" % stem)), ""),
                # The 3-hour position update, a picture: its address says its day and hour.
                "update": next((x for x in links if UPDATE.search(urlsplit(x).path)
                                and "/%s" % stem in urlsplit(x).path.lower()), ""),
            })
    return out


def parse_tcw(text):
    """A warning's data file: {"issued", "at": the hour its position is
    of, "num", "name", "warning", "heading", "knots": how it moves,
    "kind": JTWC's heading for it, "mb", "points": [{"h", "lat", "lon",
    "kt", "radii": [{"kt", "nm": [NE, SE, SW, NW]}] widest first,
    "note": what JTWC says becomes of it there}], "past": where it has
    been, [[epoch seconds, lat, lon, knots, ""]], the oldest first}, the
    first point the position itself. Raises ValueError where there is no warning in it."""
    text = text.decode("ascii", "replace") if isinstance(text, bytes) else text
    w = WARNING.search(text)
    if not w:
        raise ValueError("no warning in it")
    at = calendar.timegm((int(w[1]), int(w[2]), int(w[3]), int(w[4]), 0, 0))
    issued = at
    m = ISSUED.search(text)
    if m:
        # Its day and hour only; the month is the position's, or the next.
        year, month = int(w[1]), int(w[2])
        if int(m[1]) < int(w[3]):
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        issued = calendar.timegm((year, month, int(m[1]), int(m[2]), int(m[3]), 0))
    notes = {int(h): " ".join(says.split()) for h, says in AMP.findall(text.split("SUBJ:")[0])}
    points = []
    for h, la, ns, lo, ew, kt, rest in POSITION.findall(text):
        lat = int(la) / 10.0 * (-1 if ns == "S" else 1)
        lon = int(lo) / 10.0 * (-1 if ew == "W" else 1)
        if not geo.valid_position(lat, lon):
            continue
        radii = [{"kt": int(r[0]), "nm": [int(x) for x in r[1:]]} for r in RADIUS.findall(rest)]
        radii = sorted((r for r in radii if r["kt"] in nhc.WIND_FIELDS and any(r["nm"])), key=lambda r: r["kt"])
        points.append({"h": int(h), "lat": lat, "lon": lon, "kt": int(kt), "radii": radii,
                       "note": notes.get(int(h), "")})
    points.sort(key=lambda p: p["h"])
    if not points or points[0]["h"] != 0:
        raise ValueError("no position in it")
    # Where it has been: the lines under "//", before the warning's hour.
    past = {}
    for yy, mo, dd, hh, la, ns, lo, ew, kt in PAST.findall(text.split("\n//", 1)[1] if "\n//" in text else ""):
        try:
            t = float(calendar.timegm((int(w[1]) // 100 * 100 + int(yy), int(mo), int(dd), int(hh), 0, 0)))
        except ValueError:
            continue
        plat = int(la) / 10.0 * (-1 if ns == "S" else 1)
        plon = int(lo) / 10.0 * (-1 if ew == "W" else 1)
        if t < at and geo.valid_position(plat, plon):
            past[t] = [t, plat, plon, int(kt), ""]
    past = [past[t] for t in sorted(past)][-PAST_MAX:]
    kind, mb = SUBJ.search(text), PRESSURE.search(text)
    return {"issued": float(issued), "at": float(at), "num": w[5], "name": w[6], "warning": w[7].lstrip("0") or "0",
            "heading": int(w[8]) % 360, "knots": int(w[9]), "kind": " ".join(kind[1].split()) if kind else "",
            "mb": int(mb[1]) if mb else None, "points": points[:12], "past": past}


def parse_fix(text):
    """A satellite fix bulletin: {"num": the storm's number, "day",
    "hour", "minute": when the picture was taken, of no month, "lat",
    "lon", "by": the satellite}. Raises ValueError where it is not one."""
    text = text.decode("ascii", "replace") if isinstance(text, bytes) else text
    num, at, la, lo, by = (r.search(text) for r in (FIX_NUM, FIX_HOUR, FIX_LAT, FIX_LON, FIX_BY))
    if not (num and at and la and lo):
        raise ValueError("no fix in it")
    lat = float(la[1]) * (-1 if la[2] == "S" else 1)
    lon = float(lo[1]) * (-1 if lo[2] == "W" else 1)
    day, hour, minute = int(at[1]), int(at[2]), int(at[3])
    if not (geo.valid_position(lat, lon) and 1 <= day <= 31 and hour < 24 and minute < 60):
        raise ValueError("not a position and an hour")
    return {"num": num[1], "day": day, "hour": hour, "minute": minute, "lat": lat, "lon": lon,
            "by": by[1] if by else ""}


def _near(t, day, hour, minute=0):
    """The time nearest to t that is that day of a month at that hour:
    the bulletins give a day and no month."""
    y, m = time.gmtime(t)[:2]
    best = None
    for dm in (-1, 0, 1):
        yy, mm = (y - 1, 12) if m + dm < 1 else (y + 1, 1) if m + dm > 12 else (y, m + dm)
        if day > calendar.monthrange(yy, mm)[1]:
            continue
        c = float(calendar.timegm((yy, mm, day, hour, minute, 0)))
        if best is None or abs(c - t) < abs(best - t):
            best = c
    return best


def parse_swath(kml):
    """The danger swath's outline in a storm's overlay, [(lat, lon)],
    thinned; [] where it has none."""
    for block in nhc.PLACEMARK.findall(kml or ""):
        if not SWATH.search(block):
            continue
        m = nhc.OUTER.search(block)
        ring = nhc._lonlat(m[1]) if m else []
        if len(ring) >= 4:
            return [[round(a, 3), round(b, 3)] for a, b in nhc.thin(nhc._unwrap(ring), SWATH_STEP_DEG, SWATH_MAX)]
    return []


def arc_ring(lat, lon, nm):
    """The outline of a wind that reaches nm = [NE, SE, SW, NW] nautical
    miles from (lat, lon): a quarter circle in each, and the center
    itself where the wind does not reach that way."""
    R, out = 3440.065, []
    la = math.radians(lat)
    for q in range(4):
        if not nm[q]:
            out.append((round(lat, 3), round(lon, 3)))
            continue
        d = nm[q] / R
        for b in range(q * 90, q * 90 + 91, 6):
            br = math.radians(b)
            lat2 = math.asin(math.sin(la) * math.cos(d) + math.cos(la) * math.sin(d) * math.cos(br))
            lon2 = math.radians(lon) + math.atan2(math.sin(br) * math.sin(d) * math.cos(la),
                                                  math.cos(d) - math.sin(la) * math.sin(lat2))
            out.append((round(math.degrees(lat2), 3), round(math.degrees(lon2), 3)))
    return out


def with_files(getter, clock=time.time):
    """A getter that reads the feed and, for each storm in it, fetches
    its data file, its overlay and its fix bulletin, and answers with
    the lot as JSON for parse: {"storms": [the feed's entry, with
    "data": the data file's text, "swath": the overlay's outline and
    "fix": the bulletin's text]}. The fix bulletin is asked for again
    every FIX_EVERY_S, and one that cannot be had leaves the storm with
    its last. A storm's files are kept
    until the feed names a newer warning, so they are fetched once a
    warning and not every ten minutes. A data file that cannot be had
    leaves the storm with its last, or out; an overlay that cannot,
    with its last swath or none; each with a line in the log, and asked
    for again at the next fetch."""
    kept = {}       # storm id -> {"data"|"swath": (which warning's, what was read)}

    def get(url, headers=None, **kw):
        body = getter(url, headers=headers, **kw)
        try:
            storms = listed(body)
        except ValueError:
            return body         # parse will say what is wrong with it
        for s in storms:
            have = kept.setdefault(s["id"], {})
            for part, link in (("data", s["tcw"]), ("swath", s["kmz"])):
                if not link:
                    have.pop(part, None)
                    continue
                if have.get(part, ("",))[0] != s["warning"]:
                    try:
                        raw = getter(link, headers=headers)
                        if part == "data":
                            if len(raw) > MAX_TCW:
                                raise ValueError("it is %d bytes" % len(raw))
                            read = raw.decode("ascii", "replace")
                            parse_tcw(read)
                        else:
                            read = parse_swath(nhc.kml_of(raw))
                        have[part] = (s["warning"], read)
                        log.info("jtwc: read %s", link)
                    except (FetchError, ValueError) as e:
                        log.warning("jtwc: %s's %s could not be read: %s (keeping %s)", s["name"], link, e,
                                    "the last warning's" if part in have else "none")
                if part in have:
                    s[part] = have[part][1]
            if not s["fixes"]:
                have.pop("fix", None)
            elif have.get("fix", ("", 0.0))[0] != s["warning"] or clock() - have["fix"][1] >= FIX_EVERY_S:
                last = have["fix"][2] if "fix" in have else None
                try:
                    raw = getter(s["fixes"], headers=headers)
                    if len(raw) > FIX_MAX:
                        raise ValueError("it is %d bytes" % len(raw))
                    last = raw.decode("ascii", "replace")
                    parse_fix(last)
                except (FetchError, ValueError) as e:
                    log.warning("jtwc: %s's %s could not be read: %s (keeping %s)", s["name"], s["fixes"], e,
                                "the last fix" if "fix" in have else "none")
                    last = have["fix"][2] if "fix" in have else None
                have["fix"] = (s["warning"], clock(), last)
            if have.get("fix", (0, 0, None))[2]:
                s["fix"] = have["fix"][2]
        live = {s["id"] for s in storms}
        for sid in [k for k in kept if k not in live]:
            del kept[sid]
        return json.dumps({"storms": storms}).encode("utf-8")
    return get


def _typhoons(sid):
    return sid.startswith("wp")


def strength(sid, kt, note=""):
    """(letter, words) for a wind in a storm's basin, as JTWC names
    them: a typhoon in the northwest Pacific, a tropical cyclone
    elsewhere. The note, where JTWC has one for the point, comes first."""
    if _typhoons(sid):
        letter, what = (("T", "super typhoon") if kt >= 130 else ("T", "typhoon") if kt >= 64
                        else ("S", "tropical storm") if kt >= 34 else ("D", "tropical depression"))
    else:
        letter, what = ("C", "tropical cyclone") if kt >= 34 else ("D", "tropical depression")
    note = note.lower()
    if note.startswith("extratropical"):
        what = "extratropical"
    elif note.startswith("dissipated"):
        what = "dissipated"
    elif note:
        what += ", " + note.split(" as a ")[0]
    return letter, what


def _title(name):
    """A name as the feed writes it, "In-fa"; the data file's is capitals."""
    return name.capitalize() if name.isupper() else name


def _reach(wind):
    """The wind field in words, the strongest first."""
    says = ["%s winds out to %s from the center" % (nhc.WIND_NAMES[w["kt"]], nhc.reach_text(w["nm"]))
            for w in reversed(wind) if w["kt"] in nhc.WIND_NAMES]
    if not says:
        return ""
    text = ", ".join(says)
    return text[0].upper() + text[1:] + ". " + WIND_CAVEAT


def parse(body, now=None):
    data = json.loads(body)
    out = []
    for s in data.get("storms") or []:
        try:
            sid = str(s["id"]).strip().lower()
            if not re.match(r"^(wp|io|sh)\d{4}$", sid) or not s.get("data"):
                continue
            w = parse_tcw(s["data"])
            here, ahead = w["points"][0], [p for p in w["points"] if p["h"] > 0]
            lat, lon, kt = here["lat"], here["lon"], here["kt"]
            line = nhc._unwrap([(lat, lon)] + [(p["lat"], p["lon"]) for p in ahead])
            points = []
            for p, (plat, plon) in zip(ahead, line[1:]):
                letter, says = strength(sid, p["kt"], p["note"])
                q = {"lat": round(plat, 3), "lon": round(plon, 3), "h": p["h"], "t": w["at"] + p["h"] * 3600.0,
                     "kt": p["kt"], "post": says in ("extratropical", "dissipated"), "letter": letter, "says": says}
                if p["radii"]:
                    q["radii"] = p["radii"]
                points.append(q)
            wind = [{"kt": r["kt"], "ring": arc_ring(lat, lon, r["nm"]), "nm": max(r["nm"])} for r in here["radii"]]
            swath = s.get("swath") if isinstance(s.get("swath"), list) else []
            swath = nhc._unwrap([(float(a), float(b)) for a, b in swath], lon)
            swath = [[(round(a, 3), round(b, 3)) for a, b in swath]] if len(swath) >= 4 else []
            past = nhc.past_track(w["past"], lat, lon, w["at"], lambda k, _: strength(sid, k)[1])
            for q in past:
                q["post"] = False
            # The newest satellite fix, where it is this storm's and newer
            # than the warning's position.
            fix = None
            try:
                f = parse_fix(s["fix"]) if s.get("fix") else None
            except ValueError:
                f = None
            if f and f["num"] == w["num"]:
                ft = _near(w["at"], f["day"], f["hour"], f["minute"])
                if (ft is not None and w["at"] < ft <= w["at"] + FIX_NEW_S
                        and geo.distance_km(lat, lon, f["lat"], f["lon"]) <= FIX_FAR_KM):
                    fix = {"lat": round(f["lat"], 2), "lon": round(nhc._unwrap([(f["lat"], f["lon"])], lon)[0][1], 2),
                           "t": ft, "by": f["by"]}
            track = {"points": points, "cone": [], "wind": wind, "surge": [], "warn": [], "flood": [],
                     "swath": swath, "past": past}
            if fix:
                track["fix"] = fix

            name = _title(" ".join(str(s.get("name") or w["name"]).split()))
            kind = " ".join(str(w["kind"] or s.get("kind") or "Tropical Cyclone").split()).title()
            toward = nhc.COMPASS[int(w["heading"] / 22.5 + 0.5) % 16]
            bits = ["Maximum sustained winds %d mph (%d km/h)" % (nhc.mph(kt), nhc.kmh(kt)), "moving %s" % toward]
            if w["mb"]:
                bits.append("minimum pressure %d mb" % w["mb"])
            summary = ", ".join(bits) + "."
            if s.get("final"):
                summary += " JTWC's final warning on it."
            det = [d for d in (
                {"label": "Kind", "text": kind},
                {"label": "Winds", "text": "Highest sustained, " + nhc._winds(kt)},
                {"label": "Wind field", "text": _reach(wind)} if _reach(wind) else None,
                {"label": "Pressure", "text": "%d mb at the center" % w["mb"]} if w["mb"] else None,
                {"label": "Moving", "text": "Toward the %s, %d degrees, at %d knots (%d mph, %d km/h)" % (
                    toward, w["heading"], w["knots"], round(w["knots"] * 1.15078), round(w["knots"] * 1.852))},
                {"label": "Center", "text": nhc._where(lat, lon)},
                {"label": "Position as of", "time": w["at"]},
                {"label": "Satellite fix", "text": "%s%s. %s" % (
                    nhc._where(f["lat"], f["lon"]), ", from " + fix["by"] if fix["by"] else "", FIX_CAVEAT)} if fix else None,
                {"label": "Fix as of", "time": fix["t"]} if fix else None,
                {"label": "Basin", "text": BASINS.get(w["num"][-1], "")} if w["num"][-1] in BASINS else None,
                {"label": "Warning", "text": w["warning"] + (", JTWC's final on this storm" if s.get("final") else "")},
                {"label": "Issued", "time": w["issued"]},
            ) if d]
            for p in points:
                far = {r["kt"]: max(r["nm"]) for r in p.get("radii") or []}
                says = ["%s winds out to %s" % (nhc.WIND_NAMES[k], nhc.reach_text(far[k])) for k in (64, 34)
                        if far.get(k)]
                det.append({"label": "In %d hours" % p["h"],
                            "text": "%s: %s, %s%s" % (nhc._where(p["lat"], ((p["lon"] + 180.0) % 360.0) - 180.0),
                                                      p["says"], nhc._winds(p["kt"]),
                                                      "; " + ", ".join(says) if says else "")})
            if not points:
                det.append({"label": "Forecast", "text": "No forecast track with this warning"})
            if swath:
                det.append({"label": "Danger swath", "text": SWATH_CAVEAT})
            if past:
                det.append({"label": "Followed since", "time": past[0]["t"]})
                det.append({"label": "Past track", "text": PAST_CAVEAT})
            # JTWC's own 3-hour update, a picture: said and linked, not read.
            up = UPDATE.search(urlsplit(_ours(str(s.get("update") or ""))).path)
            ut = _near(w["at"], int(up[1]), int(up[2])) if up and 1 <= int(up[1]) <= 31 and int(up[2]) < 24 else None
            if ut is not None and w["at"] < ut <= w["at"] + FIX_NEW_S:
                det.append({"label": "Position update", "text": "JTWC's 3-hour position update, a picture",
                            "url": _ours(str(s["update"]))})
                det.append({"label": "Update as of", "time": ut})
            det.append({"label": "From", "text": WHOSE})
            out.append(Event(
                details=det,
                id=sid,
                source="jtwc",
                kind="weather",
                title="%s %s" % (kind, name),
                time=w["issued"],
                severity=4 if kt >= 64 else 3 if kt >= 34 else 2,
                points=[(lat, lon)],
                summary=summary,
                url=_ours(str(s.get("url") or "")),
                figure={"what": "wind", "value": nhc.mph(kt), "kt": kt} if kt else None,
                track=track,
                expires=(now or w["issued"]) + nhc.KEEP_S,
            ))
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            continue
    return out
