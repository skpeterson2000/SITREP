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


# --- the figure a map badge shows ---
#
# The number an alert is about, for its badge on the map (Scott,
# 2026-12-09: a dot over shading that already shows the counties says
# nothing; "60 mph" inside it would). The feed carries it as a field only
# for thunderstorms (maxWindGust, maxHailSize); the rest is in the
# forecaster's words, so it is read from them - "gusts up to 60 mph",
# "total snow accumulations of 5 to 10 inches", "temperatures as low as
# 33", "wind chills as low as 35 below zero" - and an alert whose words do
# not match has no figure rather than a guessed one. The highest gust and
# snowfall are the figure, and the coldest temperature.

WORDS = {w: n for n, w in enumerate(("zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
                                     "nine", "ten", "eleven", "twelve"))}
NUM = r"\b(\d+|" + "|".join(WORDS) + r")\b"
GUST = re.compile(r"\bgust\w*\b[^.\d]{0,30}?" + NUM + r"(?:\s*(?:to|-)\s*" + NUM + r")?\s*mph", re.I)
SNOW = re.compile(r"(?:" + NUM + r"\s*(?:to|-|and)\s*)?" + NUM + r"\s*inches", re.I)
CHILL = re.compile(r"\bwind chills?\b[^.\d-]{0,30}?(-?\d+)(?!\d|s\b|%)(\s*(?:degrees\s*)?below\b)?", re.I)
TEMP = re.compile(r"\btemperatures?\b[^.\d-]{0,30}?(-?\d+)(?!\d|s\b|%)(\s*(?:degrees\s*)?below\b)?", re.I)
HEAT = re.compile(r"\bheat index (?:values? )?[^.\d]{0,20}?(\d+)(?!\d|s\b|%)", re.I)
WINTER = ("snow", "winter", "blizzard", "lake effect")
COLD = ("cold", "wind chill", "freeze", "frost")


def _n(text):
    return int(text) if text.isdigit() else WORDS[text.lower()]


def _sentences(text, word):
    """The sentences of an alert's words that hold `word`."""
    return [s for s in re.split(r"(?<=[.!?])\s+", " ".join(text.split())) if word in s.lower()]


def _gust(text):
    best = None
    for m in GUST.finditer(" ".join(text.split())):
        hi = max(_n(g) for g in m.groups() if g)
        if best is None or hi > best:
            best = hi
    return None if best is None else {"what": "gust", "value": best, "low": None}


def _snow(text):
    best = None
    for s in _sentences(text, "snow"):
        for m in SNOW.finditer(s):
            low, high = (_n(m.group(1)) if m.group(1) else None), _n(m.group(2))
            if low is not None and low >= high:
                low = None
            if best is None or high > best[1]:
                best = (low, high)
    return None if best is None else {"what": "snow", "value": best[1], "low": best[0]}


def _cold(text):
    for what, rx in (("chill", CHILL), ("low", TEMP)):
        found = []
        for m in rx.finditer(" ".join(text.split())):
            v = int(m.group(1))
            found.append(-abs(v) if m.group(2) else v)
        if found:
            return {"what": what, "value": min(found), "low": None}
    return None


def figure(props):
    """The number an alert's badge shows, as {"what": gust (mph) | snow
    (inches, with "low" for a range) | hail (inches) | chill | low | heat
    (degrees F), "value", "low"}; None when its words give none."""
    params = props.get("parameters") or {}
    for v in params.get("maxWindGust") or []:
        m = re.match(r"\s*(\d+)\s*MPH", str(v), re.I)
        if m:
            return {"what": "gust", "value": int(m.group(1)), "low": None}
    for v in params.get("maxHailSize") or []:
        try:
            size = float(v)
        except (TypeError, ValueError):
            continue
        if size > 0:
            return {"what": "hail", "value": size, "low": None}
    event = (props.get("event") or "").lower()
    text = props.get("description") or ""
    if any(w in event for w in COLD):
        return _cold(text)
    if "heat" in event:
        m = HEAT.search(" ".join(text.split()))
        return {"what": "heat", "value": int(m.group(1)), "low": None} if m else None
    if any(w in event for w in WINTER):
        return _snow(text) or _gust(text)
    return _gust(text) or _snow(text)


def url(area=""):
    q = {"status": "actual"}
    area = ",".join(a.strip().upper() for a in str(area or "").split(",") if a.strip())
    if area:
        q["area"] = area
    return API + "?" + urlencode(q)


BULLETS = (("WHAT", "What"), ("WHERE", "Where"), ("WHEN", "When"), ("IMPACTS", "Impacts"),
           ("ADDITIONAL DETAILS", "More"), ("HAZARD", "Hazard"), ("SOURCE", "Seen by"), ("IMPACT", "Impact"))
DETAIL_CHARS = 700


def _long(text, proper):
    text = _plain(" ".join(str(text).split()), proper)
    return text if len(text) <= DETAIL_CHARS else text[:DETAIL_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:.-") + "\u2026"


def details(props, names=None):
    """An alert's particulars for its detail card, in the NWS's own words:
    when it starts and ends, its "* WHAT... * WHERE... * WHEN... *
    IMPACTS..." points or a storm warning's HAZARD, SOURCE and IMPACT,
    the gust, hail and tornado it names, what to do, and who issued it."""
    proper = names if names is not None else _proper([props])
    out = []
    for label, key in (("Starts", "onset"), ("Ends", "ends"), ("Expires", "expires")):
        t = timeparse.iso(props.get(key))
        if t is not None and not (key == "expires" and props.get("ends")):
            out.append({"label": label, "time": t})
    description = props.get("description") or ""
    found = False
    for word, label in BULLETS:
        m = re.search(r"(?:^|\n)\s*\*?\s*%s\.\.\.(.+?)(?=\n\s*\n|\n\s*\*|\n[A-Z ]+\.\.\.|$)" % re.escape(word),
                      description, re.S)
        if m and m.group(1).strip():
            out.append({"label": label, "text": _long(m.group(1), proper)})
            found = True
    if not found and description.strip():
        out.append({"label": "Details", "text": _long(description, proper)})
    par = props.get("parameters") or {}

    def first(name):
        v = par.get(name) or []
        return str(v[0]).strip() if v and str(v[0]).strip() else ""
    if first("maxWindGust"):
        out.append({"label": "Wind gusts", "text": first("maxWindGust").lower().replace("mph", "mph")
                    + (" (%s)" % first("windThreat").lower() if first("windThreat") else "")})
    if first("maxHailSize"):
        out.append({"label": "Hail", "text": "up to %s in" % first("maxHailSize")
                    + (" (%s)" % first("hailThreat").lower() if first("hailThreat") else "")})
    if first("tornadoDetection"):
        out.append({"label": "Tornado", "text": first("tornadoDetection").lower()})
    for name in ("tornadoDamageThreat", "thunderstormDamageThreat", "flashFloodDamageThreat"):
        if first(name):
            out.append({"label": "Damage threat", "text": first(name).lower()})
    if first("flashFloodDetection"):
        out.append({"label": "Flooding", "text": first("flashFloodDetection").lower()})
    if (props.get("instruction") or "").strip():
        out.append({"label": "What to do", "text": _long(props["instruction"], proper)})
    bits = [b for b in (props.get("urgency"), props.get("certainty")) if b and b != "Unknown"]
    if bits:
        out.append({"label": "Urgency", "text": ", ".join(bits).lower()})
    if props.get("senderName"):
        out.append({"label": "Issued by", "text": str(props["senderName"])})
    return out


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
            same = (p.get("geocode") or {}).get("SAME")
            if not points:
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
                states=geo.same_states(same, (p.get("geocode") or {}).get("UGC")),
                shape=shape,
                figure=figure(p),
                details=details(p, names),
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return out
