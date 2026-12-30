"""The unit's voice: an alert's type and place, and the P25 audio's
opening line, read aloud.

Scott, 2026-12-10, of the remote monitor's visits: "One thing I think would
improve that is to have the alert type and location name read by the
system voice. Is it possible to add a bit of reverb to her voice?" The
voice is Piper's lessac, the one OP25's agency names use on the same Pi
(his choice, 2026-12-09).

The alerts can have a voice of their own, [voice] alert_model (Scott,
2026-12-16: "change the alert voices (the ones that are presently using
reverb) to a male announcer. This separates the OP25 announcements from
alerts one may wish to monitor acoustically as well as by what's
communicated."). An alert, and the calibration suggestion said at the
unit, are read in it; the P25 audio's opening line stays in `model`, with
the P25 announcements. No alert_model, or one that is not there, is one
voice for everything.

This unit makes the speech: Piper is a program here, run with the text on
its standard input, and nothing leaves the unit. The last CACHE_CLIPS
clips are kept in memory, so the displays showing one alert make it once.
The page plays it after the monitor's tone, through a small reverb of its
own (Web Audio), so the unit does no audio work beyond Piper.

p25_opening() is what a display says as its P25 audio comes on: how many
channels are listening and the last call heard, from Switchboard's status.

spoken() turns an event into what is said: its title, then its place,
written out for the ear. An earthquake's "M 5.1 - 121 km WNW of Hihifo,
Tonga" is said "Magnitude 5.1 earthquake. 121 kilometers west-northwest
of Hihifo, Tonga"; a state's two letters are its name; a long list of
forecast zones is its first three and how many more.
"""

import collections
import csv
import logging
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path

log = logging.getLogger("sitrep.voice")

CACHE_CLIPS = 40        # about 150 kB each
TIMEOUT_S = 60.0        # Piper makes a few seconds of speech in one or two on a Pi 5
MAX_CHARS = 240         # what is said, at most: a visit is 20 s
MAX_PLACES = 3

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "the District of Columbia", "PR": "Puerto Rico", "GU": "Guam", "VI": "the Virgin Islands",
    "AS": "American Samoa", "MP": "the Northern Mariana Islands",
}
# Said after an alert as a state is ("in Micronesia"), from its county or
# zone codes only: the island nations the Weather Service's Guam office
# warns for. Kept out of STATES, which also turns ", FM" in any text into
# a name, and FM is a Texas road.
ISLANDS = {"FM": "Micronesia", "MH": "the Marshall Islands", "PW": "Palau"}
WHERE = dict(STATES, **ISLANDS)
COMPASS = {
    "N": "north", "NNE": "north-northeast", "NE": "northeast", "ENE": "east-northeast",
    "E": "east", "ESE": "east-southeast", "SE": "southeast", "SSE": "south-southeast",
    "S": "south", "SSW": "south-southwest", "SW": "southwest", "WSW": "west-southwest",
    "W": "west", "WNW": "west-northwest", "NW": "northwest", "NNW": "north-northwest",
}
STREETS = {"Rd": "Road", "Ave": "Avenue", "Hwy": "Highway", "Blvd": "Boulevard", "Dr": "Drive",
           "Ln": "Lane", "Pkwy": "Parkway", "Twp": "Township", "Cty": "County"}
QUAKE = re.compile(r"^M\s*(\d+(?:\.\d+)?)\s*-\s*(.+)$")


class VoiceError(Exception):
    pass


# Names the voices say wrong, respelled for them alone: the screen shows
# them as written. The table is sitrep/data/pronounce.csv, which comes
# with SITREP, and a unit's own additions beside its other kept things
# (state/pronounce.csv), which win and which an update leaves alone. One
# name a line: the name as written, how to say it, a state's letters when
# the respelling is only for that state's, and a note of who heard it and
# when. A whole name only, as it is written: nothing is worked out from a
# spelling, so no rule for Spanish turns an English name. Each is judged
# by ear (the Names page, sitrep/names.py), since a spelling that reads
# right can still come out wrong: "Nortay" was "Nor-day", and "Nor-tay"
# had a stop at its hyphen (Scott, 2026-12-17).
PRONOUNCE = Path(__file__).parent / "data" / "pronounce.csv"
NAME_OK = re.compile(r"^[^\W\d_][\w .'\u2019-]{0,59}$")     # letters of any alphabet, spaces, . ' -
_own = None         # the unit's own additions, a Path, or None
_table = None       # (pattern, {name: {state or "": row}}), made when first wanted


def _key(name):
    return " ".join(str(name).lower().split())


def read_names(path):
    """The rows of a pronunciation table that can be used, in order; a
    file that is not there has none, and a row that is no name is passed
    over, so one bad line does not silence the rest."""
    out = []
    if path is None or not Path(path).is_file():
        return out
    try:
        with Path(path).open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                name, say = " ".join((r.get("name") or "").split()), " ".join((r.get("say") or "").split())
                state = (r.get("state") or "").strip().upper()
                if NAME_OK.match(name) and NAME_OK.match(say) and (not state or state in WHERE):
                    out.append({"name": name, "say": say, "state": state, "note": (r.get("note") or "").strip()})
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        log.warning("voice: cannot read the names in %s: %s", path, e)
    return out


def use_names(own=None):
    """Read the tables again, the unit's own from `own` (None is none):
    at start, and after the Names page saves."""
    global _own, _table
    _own, _table = (Path(own) if own else None), None


def names():
    """Every respelling in effect, the unit's own over SITREP's for the
    same name and state, each with where it is from."""
    return [dict(row, where=where) for by in _names()[1].values() for where, row in by.values()]


def _names():
    global _table
    if _table is None:
        table = {}
        for where, path in (("sitrep", PRONOUNCE), ("unit", _own)):
            for row in read_names(path):
                table.setdefault(_key(row["name"]), {})[row["state"]] = (where, row)
        # The longest first, so "Lac qui Parle" is not taken for a "Lac".
        alts = "|".join(re.escape(k).replace("\\ ", r"\s+") for k in sorted(table, key=len, reverse=True))
        _table = (re.compile(r"(?<![^\W\d_])(?:%s)(?![^\W\d_])" % alts, re.I) if alts else None, table)
    return _table


def _respell(text, states=None, trial=None):
    """text with the table's names as they are to be said. states, an
    alert's own, choose a respelling kept for one state; trial, a (name,
    say) being tried on the Names page, is said in place of the table's."""
    if trial:
        name, say = trial
        hit = re.compile(r"(?<![^\W\d_])%s(?![^\W\d_])" % re.escape(name).replace("\\ ", r"\s+"), re.I)
        return hit.sub(lambda m: say, text)
    pattern, table = _names()
    if pattern is None:
        return text

    def said(m):
        by = table.get(_key(m.group(0))) or {}
        for st in states or []:
            if st in by:
                return by[st][1]["say"]
        return by[""][1]["say"] if "" in by else m.group(0)
    return pattern.sub(said, text)


def _for_the_ear(text, states=None, trial=None):
    """Abbreviations a voice would read letter by letter, written out, and
    the names in the pronunciation table respelled."""
    text = re.sub(r"\s*/\s*", ", ", text)
    text = re.sub(r"\s+-\s+", ", ", text)
    text = re.sub(r"(\d)\s*km\b", r"\1 kilometers", text)
    text = re.sub(r"(\d)\s*mi\b", r"\1 miles", text)
    # NM is New Mexico too (Scott, 2026-12-11): nautical miles only as the
    # marine zones say them, "out to 20 NM", "20 to 60 NM", "within 5 NM".
    text = re.sub(r"\b(to|beyond|within)\s+(\d+)\s*NM\b", r"\1 \2 nautical miles", text, flags=re.I)
    text = re.sub(r"(\d)\s*nm\b", r"\1 nautical miles", text)       # "out 10 nm", as the zones write it small
    text = re.sub(r"\b(%s) of\b" % "|".join(sorted(COMPASS, key=len, reverse=True)),
                  lambda m: COMPASS[m.group(1)] + " of", text)
    text = re.sub(r",\s*([A-Z]{2})\b(?![a-z])",
                  lambda m: ", " + STATES[m.group(1)] if m.group(1) in STATES else m.group(0), text)
    # A compass point before a word, as zone names have them ("NW Kenai
    # Peninsula"): Piper read "NW" letter by letter (Scott, 2026-12-11).
    # Two and three letters only, a single N or E being too often something
    # else; and after the states, so ", NE" is Nebraska.
    text = re.sub(r"\b(%s)\b(?=\s+[A-Za-z])" % "|".join(k for k in COMPASS if len(k) > 1),
                  lambda m: COMPASS[m.group(1)], text)
    text = re.sub(r"\b(%s)\b\.?(?=\s|$|,|;)" % "|".join(STREETS), lambda m: STREETS[m.group(1)], text)
    text = re.sub(r"\bCo\.(?=\s|$|,)", "County", text)
    text = re.sub(r"\bMt\.(?=\s)", "Mount", text)
    text = _respell(text, states, trial)
    return re.sub(r"\s{2,}", " ", text).strip()


def for_the_ear(text):
    """Abbreviations written out, for any text a voice is to read."""
    return _for_the_ear(text)


def ago(seconds):
    """How long ago, as said: "just now", "a minute ago", "12 minutes ago"."""
    s = max(0.0, float(seconds))
    if s < 45:
        return "just now"
    if s < 90:
        return "a minute ago"
    if s < 3600:
        return "%d minutes ago" % round(s / 60)
    return "over an hour ago"


def p25_opening(status=None, failed=None, stream=False):
    """What a display says as its P25 audio comes on: what is actually
    happening, in place of the recorded primer (Scott, 2026-12-10: "I would
    rather have Piper do all the voicing, and we can adapt the information
    to what's actually happening"). `status` is Switchboard's /api/status;
    `failed`, why it could not be had; `stream`, the display plays Icecast."""
    if stream:
        return "P25 audio on. Each call plays a few seconds after it ends."
    if failed or not status:
        return "P25 audio on, but the calls cannot be reached right now."
    out = ["P25 audio on."]
    srcs = status.get("sources") or []
    n = sum(1 for x in srcs if x.get("listening"))
    if srcs:
        out.append("Listening on %d channel%s." % (n, "" if n == 1 else "s") if n == len(srcs)
                   else "%d of %d channels listening." % (n, len(srcs)))
    last = status.get("last")
    if last:
        who = last.get("tag") or (("talkgroup %s" % last["tgid"]) if last.get("tgid") else "an unknown talkgroup")
        out.append("The last call was %s, %s." % (_for_the_ear(" ".join(str(who).split())),
                                                  ago((status.get("now") or 0) - (last.get("end") or 0))))
    else:
        keep = round(((status.get("feed") or {}).get("keep_s") or 1800) / 60)
        out.append("No calls in the last %d minutes." % keep)
    text = " ".join(out)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS].rsplit(" ", 1)[0] + "."


def _named(place, code):
    """Does an alert's own wording name this state, by its abbreviation
    standing alone ("Keokuk, IA", "Pt. Arena CA") or by its name? A list
    of counties may hold one named for another state (Washington, in
    Arkansas), which is why each state is looked for by itself."""
    if re.search(r"(?<![A-Za-z])%s(?![A-Za-z])" % code, place):
        return True
    name = WHERE[code][4:] if WHERE[code].startswith("the ") else WHERE[code]
    return re.search(r"\b%s\b" % re.escape(name), place, flags=re.I) is not None


def _spell_states(place):
    """A state's abbreviation standing alone in a zone's name, with no
    comma before it for _for_the_ear to know it by, said as its name:
    "Pt. Arena CA", "Saxon Harbor WI to Grand Portage MN". Only at the end
    of a name or before a small word, so "NE Kenai Peninsula" is still
    northeast, and never after a number, where NM is nautical miles."""
    return re.sub(r"(?<![\d,])(?<!\d\s)(?<!,\s)\b([A-Z]{2})\b(?=\s*(?:$|;|\s[a-z]))",
                  lambda m: STATES.get(m.group(1), m.group(1)), place)


def _in_states(codes):
    """ "in Arkansas", "in Arkansas and Missouri", "in Iowa, Illinois and
    Missouri"; past three, the first three and how many more."""
    names = [WHERE[c] for c in codes]
    if len(names) > MAX_PLACES:
        more = len(names) - MAX_PLACES
        names = names[:MAX_PLACES] + ["%d more state%s" % (more, "" if more == 1 else "s")]
    return "in " + (names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1])


def _nation(code):
    """A country's name as said, from the three letters a world weather
    warning carries; "" for none."""
    if not code:
        return ""
    from . import places
    name = (places.countries().get(code) or ("",))[0]
    name = re.sub(r"\s*\(.*?\)", "", name)
    return {"United Kingdom of Great Britain and Northern Ireland": "the United Kingdom",
            "Russian Federation": "Russia", "Republic of Korea": "South Korea",
            "Netherlands": "the Netherlands", "Philippines": "the Philippines",
            "Czechia": "the Czech Republic"}.get(name, name)


def spoken(ev, trial=None):
    """What the monitor says for an event: its type, then its place, then
    the state or states it is in when its own wording does not name them.

    A weather alert names its counties or zones and usually no state:
    those in its area know which. Someone farther off, or less sure of
    the map, does not, so the voice says it, from the alert's own county
    codes (Scott, 2026-12-17). Every alert that has them, the unit's own
    state's too. One that names its state already is left as it is, its
    abbreviation said as the name. Said only: the page shows the alert as
    it was written. trial is a (name, say) the Names page is trying."""
    title = str(ev.get("title") or "").strip()
    place = str(ev.get("place") or "").strip()
    m = QUAKE.match(title)
    if m:
        title = "Magnitude %s earthquake" % m.group(1)
        place = place or m.group(2)
    # A territory is said as a state is: "in the Northern Mariana Islands".
    # A world weather warning (sources/wmo.py) is in its service's own
    # language, which an English voice cannot read: its severity and
    # country are said, and the screen has the words.
    nation = _nation(ev.get("country"))
    if nation:
        sev = {3: "Severe", 4: "Extreme", 2: "Moderate", 1: "Minor"}.get(ev.get("severity"), "")
        title = (sev + " weather warning").strip().capitalize()
        place = ""
    codes = [c for c in ev.get("states") or [] if c in WHERE]
    parts = [p.strip() for p in place.split(";") if p.strip()]
    if len(parts) > MAX_PLACES:
        more = len(parts) - MAX_PLACES
        parts = parts[:MAX_PLACES] + ["and %d more area%s" % (more, "" if more == 1 else "s")]
    place = "; ".join(parts)
    if place and place.lower() in title.lower():
        place = ""
    # Named in what is said, not in what was written: the area that names
    # the state may be among the "more areas" nobody hears.
    missing = [c for c in codes if not _named(place + " " + title, c)]
    if codes or ev.get("source") in ("nws", "songbird"):
        place = _spell_states(place)        # a marine zone has no county codes, and "Pt. Arena CA"
    where = _in_states(missing) if missing else ""
    if nation:
        where = "in " + nation
    text = _for_the_ear(title, codes, trial) + (". " + _for_the_ear(place, codes, trial) if place else "")
    room = MAX_CHARS - (len(where) + 2 if where else 0)
    if len(text) > room:
        text = text[:room].rsplit(" ", 1)[0]
    if where:
        text += (", " + where) if place else (". " + where[0].upper() + where[1:])
    # Near a place the unit follows: its name first, so the listener knows
    # why something far off is being read (sitrep/places.py).
    near = ev.get("near") or []
    if near:
        text = "For %s. %s" % (_for_the_ear(str(near[0].get("place") or "")), text)
    return text


def _piper(piper, model, text):
    """Piper's speech for text, as WAV bytes; raises VoiceError."""
    def lower():
        if hasattr(os, "nice"):
            os.nice(10)     # the receivers and the decoders on this unit come first
    with tempfile.TemporaryDirectory(prefix="sitrep-voice-") as tmp:
        out = Path(tmp) / "say.wav"
        try:
            run = subprocess.run([str(piper), "--model", str(model), "--output_file", str(out)],
                                 input=text.encode(), capture_output=True, timeout=TIMEOUT_S,
                                 preexec_fn=lower if os.name == "posix" else None)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise VoiceError("Piper did not run: %s" % e) from None
        if run.returncode != 0 or not out.is_file():
            tail = run.stderr.decode(errors="replace").strip().splitlines()[-1:] or ["no output"]
            raise VoiceError("Piper could not say it: %s" % tail[0][:200])
        return out.read_bytes()


class Voice:
    """Piper and its voice models, and the clips made lately."""

    def __init__(self, piper, model, runner=None, alert=None):
        self.piper = Path(os.path.expanduser(str(piper)))
        self.model = Path(os.path.expanduser(str(model)))
        # The alerts' own voice model, when one is named: the P25 line
        # keeps `model`. None is one voice for both.
        self.alert = Path(os.path.expanduser(str(alert))) if alert else None
        self.runner = runner or _piper
        self._clips = collections.OrderedDict()
        self._lock = threading.Lock()
        self._said = None
        self._alert_said = None

    def problem(self):
        """Why this voice cannot speak, or "" when it can."""
        if not self.piper.is_file():
            return "no Piper at %s" % self.piper
        if not self.model.is_file():
            return "no voice model at %s" % self.model
        return ""

    def alert_problem(self):
        """Why the alerts cannot have their own voice, or "" when they can
        or none is named. With a problem the alerts are read in `model`."""
        if self.alert is not None and not self.alert.is_file():
            return "no voice model at %s" % self.alert
        return ""

    def wav(self, text, alert=False):
        """The clip for text, made now or kept from before; raises
        VoiceError. alert=True is the alerts' voice, when there is one."""
        model = self.alert if alert and self.alert is not None and self.alert.is_file() else self.model
        kept = (str(model), text)
        with self._lock:        # one Piper at a time; a second display asking waits for the first
            clip = self._clips.get(kept)
            if clip is not None:
                self._clips.move_to_end(kept)
                return clip
            try:
                try:
                    clip = self.runner(self.piper, model, text)
                except VoiceError as e:
                    # The alerts' model is there but Piper cannot use it (a
                    # model made for a newer Piper stops an older one): the
                    # alert is still read, in the first voice, never silent.
                    if model == self.model:
                        raise
                    if self._alert_said != str(e):
                        self._alert_said = str(e)
                        log.warning("voice: %s with %s: the alerts are read with %s instead",
                                    e, model.name, self.model.name)
                    clip = self.runner(self.piper, self.model, text)
            except VoiceError as e:
                if self._said != str(e):
                    self._said = str(e)
                    log.warning("voice: %s", e)
                raise
            if self._said is not None:
                self._said = None
                log.info("voice: Piper speaks again")
            self._clips[kept] = clip
            while len(self._clips) > CACHE_CLIPS:
                self._clips.popitem(last=False)
            return clip
