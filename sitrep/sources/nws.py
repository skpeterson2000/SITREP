"""National Weather Service alerts: warnings, watches and advisories.

https://www.weather.gov/documentation/services-web-alerts

Most alerts arrive with no polygon, only the counties they cover as SAME
codes; those are placed at each county's internal point from the shipped
Census table (geo.counties). An alert's tier is set by the county nearest
the station, so a warning covering twenty counties is local if one is.

The request names a state or two only if the operator set nws.area;
otherwise it asks for every active alert in the country and filters here,
so nothing about where the station is goes out.

An alert's summary is a line of the NWS's own words on what it is about
(gist), as ELMER's station clock writes it: the feed's `headline` is
boilerplate ("Special Weather Statement issued December 8 at 3:31PM CST by
NWS Grand Forks ND"), and a Special Weather Statement is otherwise only
its name (Scott, 2026-12-08). In order: the forecaster's NWSheadline unless
it only repeats the event, the "* WHAT..." bullet, a storm warning's
"HAZARD..." line, the description's first sentence; headlines in capitals
are put in sentence case, the proper names the NWS writes elsewhere in the
feed given their capitals back. The code is ELMER's (elmer/wxalerts.py),
copied: the two programs share no code.
"""

import json
import re
from urllib.parse import urlencode

from .. import geo, timeparse
from ..events import Event

API = "https://api.weather.gov/alerts/active"
HEADERS = {"Accept": "application/geo+json"}
SEVERITY = {"Extreme": 4, "Severe": 3, "Moderate": 2, "Minor": 1, "Unknown": 0}


GIST_CHARS = 160         # the most of the NWS's words a line carries (chosen)
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
# Kept in capitals: the hours, and the zones of time the NWS writes them in.
UPPER = {"AM", "PM", "NWS", "UTC", "EST", "EDT", "CST", "CDT", "MST", "MDT", "PST", "PDT", "AKST", "AKDT",
         "HST", "SST", "CHST"}


# Words that are in names - "the National Weather Service", "Estrella
# Mountain Park" - but are ordinary words in a headline: never given a capital.
GENERIC = {"national", "weather", "service", "county", "counties", "parish", "borough", "area", "areas", "valley",
           "mountain", "mountains", "river", "lake", "lakes", "park", "desert", "monument", "field", "station", "dam",
           "district", "village", "highway", "road", "route", "bay", "coast", "island", "islands", "north", "south",
           "east", "west", "northern", "southern", "eastern", "western", "central", "upper", "lower", "the", "and"}


def _proper(props_list):
    """The names the NWS writes with a capital in the middle of a sentence -
    "the Lewiston Area", "into northwest Minnesota", "Warning for... Maricopa
    County" - across the alerts given, by their lower case: what a headline
    in capitals put in sentence case should give its capitals back to. A
    word after a full stop, or first, is a sentence's, not a name, and the
    NWS's "..." leads into a list and is not a full stop. A word also
    written in lower case anywhere, or a GENERIC one, is not a name. The
    counties, parishes and boroughs an alert is for (`areaDesc`) are."""
    caps, lower, out = {}, set(), {}
    for props in props_list:
        start = True
        for token in (props.get("description") or "").split():
            core = token.strip("*.,;:!?()\"'")
            if re.fullmatch(r"[a-z]+", core):
                lower.add(core)
            elif not start and re.fullmatch(r"[A-Z][a-z]+", core):
                caps[core.lower()] = core
            # A bullet's first word starts a sentence too ("* Until 1100 PM MST.").
            start = token == "*" or bool(re.search(r"(?<!\.\.)[.!?][\"')]*$", token))
        for name in re.findall(r"([A-Z][a-z]+)\s+(?:County|Parish|Borough)\b", props.get("areaDesc") or ""):
            out[name.lower()] = name
    out.update({k: v for k, v in caps.items() if k not in lower and k not in GENERIC})
    return out


def sentence_case(text, proper=None):
    """Capitals as a sentence: the first word and each after a full stop
    capitalized, the rest in lower case, except the days, the months, the
    hours and zones of time (UPPER), a road's number ("I-94") and the names
    in `proper` (lower case -> as written)."""
    # "May" is a month only before a date: "MAY IMPACT" is the verb.
    names = {w.lower(): w for w in DAYS + MONTHS if w != "May"}
    names.update(proper or {})
    out, start = [], True
    for part in re.split(r"(\s+)", text.strip()):
        if not part or part.isspace():
            out.append(part)
            continue
        lead, core, tail = re.match(r"^(\W*)(.*?)(\W*)$", part).groups()
        low = core.lower()
        if core.upper() in UPPER or re.fullmatch(r"[A-Za-z]{1,3}-\d+[A-Za-z]?", core):
            word = core.upper()
        elif low in names:
            word = names[low]
        else:
            word = low
        if start and word:
            word = word[0].upper() + word[1:]
        out.append(lead + word + tail)
        if core:
            start = bool(re.search(r"[.!?]$", tail))
    return re.sub(r"\bmay(?=\s+\d)", "May", "".join(out))


def _cut(text):
    """At most GIST_CHARS, ending at a whole word."""
    text = " ".join(text.split())
    if len(text) <= GIST_CHARS:
        return text
    return text[:GIST_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:.-") + "\u2026"


def _plain(text, proper):
    """The NWS's words, in sentence case if they came in capitals alone."""
    return sentence_case(text, proper) if not re.search(r"[a-z]", text) else text


def gist(props, names=None):
    """A line of the NWS's own words on what an alert is about: its
    headline unless that only repeats the event, else the "* WHAT..."
    bullet, else a storm warning's "HAZARD..." line, else the description's
    first sentence; "" when it has none. `names` are the proper names of
    the whole feed (_proper), the alert's own when not given."""
    event = (props.get("event") or "").upper()
    description = props.get("description") or ""
    proper = names if names is not None else _proper([props])
    for head in (props.get("parameters") or {}).get("NWSheadline") or []:
        head = (head or "").strip(" .")
        if head and event not in head.upper():
            return _cut(_plain(head, proper))
    what = re.search(r"\*\s*WHAT\.\.\.(.+?)(?:\n\s*\n|\n\s*\*|$)", description, re.S)
    if what:
        return _cut(_plain(" ".join(what.group(1).split()), proper))
    hazard = re.search(r"^HAZARD\.\.\.(.+?)(?:\n\s*\n|$)", description, re.S | re.M)
    if hazard:
        return _cut(_plain(" ".join(hazard.group(1).split()), proper))
    for para in re.split(r"\n\s*\n", description):
        text = " ".join(para.split())
        # "...HEAVY SNOW WEDNESDAY..." repeats a headline; ".A low pressure..." opens a synopsis;
        # "SVRPSR" is the product's code, and "...has issued a" leads into a bullet: no sentence.
        if not text or (text.startswith("...") and text.endswith("...")) or not re.search(r"[.!?]", text.strip(".")):
            continue
        text = _plain(text.lstrip(".* "), proper)
        first = re.match(r"(.+?[.!?])(?=\s+[A-Z]|$)", text)
        return _cut(first.group(1) if first else text)
    return ""


def url(area=""):
    q = {"status": "actual"}
    area = ",".join(a.strip().upper() for a in str(area or "").split(",") if a.strip())
    if area:
        q["area"] = area
    return API + "?" + urlencode(q)


def parse(body, now=None, min_severity=0, unplaced_tier="global"):
    """unplaced_tier is for alerts with no polygon and no county: today,
    marine zones. Regional when the request was for the station's own
    states, Global when it was for the whole country."""
    data = json.loads(body)
    out = []
    features = data.get("features") or []
    names = _proper([f.get("properties") or {} for f in features if isinstance(f, dict)])
    for f in features:
        try:
            p = f["properties"]
            if p.get("messageType") == "Cancel" or p.get("status", "Actual") != "Actual":
                continue
            sev = SEVERITY.get(p.get("severity") or "Unknown", 0)
            if sev < min_severity:
                continue
            points = geo.geometry_points(f.get("geometry"))
            shape = geo.geometry_rings(f.get("geometry"))
            fips = []
            if not points:
                same = (p.get("geocode") or {}).get("SAME")
                points = geo.same_points(same)
                fips = geo.same_fips(same)
            issued = timeparse.iso(p.get("sent")) or timeparse.iso(p.get("effective"))
            ends = timeparse.iso(p.get("ends")) or timeparse.iso(p.get("expires"))
            if issued is None:
                continue
            event = p.get("event") or "Alert"
            bits = [b for b in (p.get("urgency"), p.get("certainty")) if b and b != "Unknown"]
            out.append(Event(
                id=str(p.get("id") or f.get("id")),
                source="nws",
                kind="weather",
                title=event,
                time=issued,
                severity=sev,
                points=points,
                summary=(gist(p, names) or p.get("headline") or "") + (" (" + ", ".join(bits) + ")" if bits else ""),
                place=p.get("areaDesc") or "",
                url=p.get("@id") or f.get("id") or "",
                expires=ends,
                tier_hint=unplaced_tier,
                counties=fips,
                shape=shape,
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return out
