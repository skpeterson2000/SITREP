"""One headline a story, and the stories several stations carry first.

A station's feed, kept to its breaking news, still passes a singer's
house fire three states away and a recall over a fire risk (DESIGN.md,
"Breaking news from the stations"). What a second newsroom also reports
is far more often something that happened. The watchman's report already
worked that way: headlines that say the same thing in other words are one
story, and it counts the outlets that carry it, not the headlines. This
is that rule, for the display's news (Scott, 2026-12-30).

- Two headlines are one story when half or more of their words are the
  same (the words of three letters or more, less a few that say nothing:
  Jaccard overlap of 0.5, the watchman's figure). "Missing Maplewood teen
  found safe" and "Missing Maplewood teenager found safe" are one. Two
  newsrooms that word a story quite differently are not joined, and stay
  two headlines; that is a miss, never a wrong join.
- A story is shown once, as the headline that reported it first, with the
  other outlets that carry it named: "also WCCO". The same outlet twice is
  one outlet.
- A story two or more outlets carry goes above those only one does,
  newest first within each. Nothing is hidden: tried on the 19 headlines
  a unit held on 2026-12-30, hiding what one station alone reported left
  one headline, and took a squad car's crash and a missing man with the
  noise (Scott: "rank, don't hide").

Outlets are told apart by the feed's label, so one newsroom's two feeds
under one label are one outlet.

Collated, a tree a story (Scott, 2026-12-30): "sort so that updates to a
previous story are filed and tracked under a tree that allows a reader
to gain a full grasp on the situation being viewed without perusing the
headlines and hoping to not miss something significant". The half-the-
words rule above joined one pair of the 19 headlines a unit held that
day and left a shooting in three headlines and a fire in two. So:

- **Word forms are one word** (shot and shooting, blaze and fire, teen
  and teenager, ten and 10), and **a rare word counts for more** than a
  common one: "custody" says more than "man". Two headlines are one
  story when the rare-weighted share of the shorter one's words that the
  other also has is LINK or more, and they share two words at least. On
  that day's headlines the three right joins scored 0.66, 0.49 and 0.48
  and the best wrong one 0.28.
- **An address or a subject's name** in both, from the headline or the
  feed's summary: "those are both public and frequently used in human
  thinking to associate facts" (Scott). A street, a highway or a
  neighborhood in both lowers the bar to LINK_ADDRESS over the words
  that are not the address's own. A person's or a subject's name in
  both, two capitalized words or three that are not a town or a
  newsroom's stock phrase, joins them when one more word is shared.
- **A story stays open for OPEN_S after its last report**, though each
  feed drops a headline after its own hours, so tomorrow's follow-up has
  yesterday's story to be filed under. It is shown while a feed still
  holds one of its reports, and then with all of them, oldest first.
- **This rule can be wrong, as the first could not**: two shootings in
  one town in one week share most of their words. So a report can be
  taken out of a story at the screen, "not this story", and that is
  remembered: it is not filed there again.

Everything is worked out on the unit from headlines the feeds published.
Nothing is sent anywhere, and stories.json holds nothing else.
"""
import json
import logging
import math
import os
import re
import threading

from . import gazetteer

log = logging.getLogger(__name__)

SAME_STORY = 0.5
_WORD = re.compile(r"[a-z0-9']{3,}")
_STOP = set("the and for with from that this after over into says said amid will has have are was were its their "
            "than more new not but who how what why when where about".split())


def words(title):
    return {w for w in _WORD.findall((title or "").lower()) if w not in _STOP}


def same(a, b):
    """Whether two sets of headline words tell one story."""
    return bool(a and b) and len(a & b) / len(a | b) >= SAME_STORY


# --- one story from several headlines, and its updates ---

LINK = 0.4                  # the rare-weighted share of words two headlines of a story share
LINK_ADDRESS = 0.25         # the same, when both give one address
OPEN_S = 72 * 3600.0        # a story takes updates this long after its last report

# Words that are one word to a reader. Kept short on purpose: each pair
# here is a way for two different stories to look alike.
_ONE = {"shot": "shoot", "shooting": "shoot", "shoots": "shoot", "gunfire": "shoot",
        "killed": "dead", "kills": "dead", "dies": "dead", "died": "dead", "death": "dead", "fatal": "dead",
        "blaze": "fire", "fires": "fire", "burns": "fire", "teenager": "teen", "teenage": "teen",
        "arrested": "custody", "arrest": "custody", "arrests": "custody", "jailed": "custody",
        "crashes": "crash", "collision": "crash", "wreck": "crash", "injured": "hurt", "injures": "hurt",
        "injuries": "hurt", "wounded": "hurt", "found": "find", "one": "1", "two": "2", "three": "3", "four": "4",
        "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10"}
_NUMBER = re.compile(r"\b\d+\b")


def stem(word):
    word = _ONE.get(word, word)
    for end in ("'s", "ing", "ed", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 4:
            word = word[:-len(end)]
            break
    return _ONE.get(word, word)


def stems(title):
    """A headline's words as they are compared: words(), each in its one
    form, and the numbers too short to be words ("10 departments")."""
    title = title or ""
    return {stem(w) for w in words(title)} | set(_NUMBER.findall(title))


_CAP = r"[A-Z][a-z]+(?:[-'’][A-Za-z]+)*"
_ORD = r"\d+(?:st|nd|rd|th)"
_WAYS = ("Street|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Lane|Parkway|Pkwy|Court|Place|Trail|Way|Circle|Terrace|"
         "Bridge|Neighborhood|St(?!\\. [A-Z])")
_STREET = re.compile(r"\b((?:%s|%s)(?: (?:%s|%s))*) (%s)\b" % (_CAP, _ORD, _CAP, _ORD, _WAYS))
_HIGHWAY = re.compile(r"\b(Interstate|I|Highway|Hwy|U\.?S\.?(?: Highway| Route)?|County Road|County Highway|"
                      r"State Highway|State Route|Route)[ .-]{0,2}(\d+[A-Z]?)\b")
_HIGHWAY_SAYS = {"interstate": "i", "i": "i", "highway": "hwy", "hwy": "hwy", "route": "hwy", "state highway": "hwy",
                 "state route": "hwy", "county road": "cr", "county highway": "cr"}
_SHORT_WAY = {"ave": "avenue", "rd": "road", "blvd": "boulevard", "pkwy": "parkway", "st": "street"}
_NAME = re.compile(r"\b%s(?: [A-Z]\.)?(?: %s){1,2}\b" % (_CAP, _CAP))
_SAID_OF = re.compile(r"(?:,|['’]s\b| (?:was|is|has|had|who|whose|said|says|told|died|will|pleaded|faces)\b)")
# Capitalized, and nobody's name: the calendar, the compass, and what a
# newsroom capitalizes of its own.
_NOT_NAME = set("""january february march april may june july august september october november december monday
tuesday wednesday thursday friday saturday sunday christmas eve day year new thanksgiving easter north south east
west northern southern eastern western central upper lower police department sheriff sheriff's office county city
council state patrol fire rescue news school schools district university college hospital clinic court attorney
general governor mayor senator president chief officer deputy judge national guard highway interstate street
avenue road lake river park mount fort saint the a an in on at after before during while when man woman teen boy
girl officials authorities according crews investigators prosecutors deputies officers troopers firefighters
neighbors residents family twin cities metro minnesota united states america american oscar news eyewitness
breaking update live watch read more here""".split())


def addresses(text):
    """The streets, highways and neighborhoods a text names, each in one
    spelling: {"hiawatha avenue", "i35", "hwy30"}."""
    text = text or ""
    out = set()
    for m in _STREET.finditer(text):
        # A possessive before it is whose, not where: "St. Paul's Payne-Phalen Neighborhood".
        name = [w for w in m.group(1).lower().split() if not re.search(r"['’]s$", w)][-3:]
        way = m.group(2).lower()
        if name and name != ["county"] and name != ["state"]:       # "County Road 5" is a highway, below
            out.add(" ".join(name) + " " + _SHORT_WAY.get(way, way))
    for m in _HIGHWAY.finditer(text):
        kind = re.sub(r"[.]", "", m.group(1).lower())
        out.add(("us" if kind.startswith("us") else _HIGHWAY_SAYS.get(kind, "hwy")) + m.group(2).lower())
    return out


def names(title, summary=""):
    """The people and subjects a report names: two capitalized words or
    three, running, that are not a town, a street or a newsroom's stock
    phrase. A headline in Title Case names nobody, since every word of it
    is capitalized; its summary still may. A name that opens a sentence
    is taken where it comes again inside one."""
    title = title or ""
    big = [w for w in re.findall(r"[A-Za-z]{4,}", title)]
    capped = sum(1 for w in big if w[0].isupper())
    texts = [summary or ""] + ([title] if big and capped * 4 <= len(big) * 3 else [])
    out = set()
    for text in texts:
        for m in _NAME.finditer(text):
            phrase = m.group(0)
            # The first word of a sentence is capitalized whatever it is:
            # "Missing Maplewood teenager" names nobody. A name that opens
            # a sentence counts whole when what follows is said of a person
            # ("Philomena Lee, the mother ...", "John Smith was arrested"),
            # and otherwise by its other words, when two are left.
            before = text[:m.start()].rstrip()
            if not before or before[-1] in ".!?:;\"“‘'":
                if not _SAID_OF.match(text[m.end():]):
                    phrase = phrase.split(" ", 1)[1]
                    if " " not in phrase.replace(". ", "."):
                        continue
            parts = [w.lower() for w in re.split(r"[ ]", phrase) if not re.fullmatch(r"[A-Z]\.", w)]
            if len(parts) < 2:
                continue
            if any(re.sub(r"['’]s$", "", w) in _NOT_NAME for w in parts) or gazetteer.state(phrase):
                continue
            if _STREET.search(text[m.start():m.end() + 14]):       # a street's name, not a person's
                continue
            try:
                if gazetteer.find("towns", phrase):
                    continue
            except (OSError, ValueError, KeyError):
                pass
            out.add(" ".join(parts))
    return out


class Book:
    """The stories: every report filed under its story, kept across
    restarts in stories.json (path None keeps nothing on disk)."""

    def __init__(self, path=None, open_s=OPEN_S):
        self.path = path
        self.open_s = open_s
        self.reports = {}       # report key -> {key, source, title, summary, url, time, story}
        self.apart = {}         # report key -> [story ids it was taken out of]
        self.n = 0              # stories numbered so far
        self._marks = {}        # report key -> (words, stems, addresses, names), worked out once a wording
        self._df = None         # stem -> how many reports have it
        self._lock = threading.Lock()
        self._load()

    # --- kept ---
    def _load(self):
        if self.path is None or not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            for r in data.get("reports") or []:
                try:
                    key = str(r["key"])
                    self.reports[key] = {"key": key, "source": str(r["source"]), "title": str(r["title"]),
                                         "summary": str(r.get("summary") or ""), "url": str(r.get("url") or ""),
                                         "time": float(r["time"]), "story": str(r["story"])}
                except (KeyError, TypeError, ValueError):
                    log.warning("stories.json: a report could not be read, and is dropped")
            self.apart = {str(k): [str(x) for x in v] for k, v in (data.get("apart") or {}).items()
                          if isinstance(v, list)}
            self.n = int(data.get("n") or 0)
        except (OSError, ValueError, TypeError, AttributeError) as e:
            log.warning("stories.json could not be read (%s): the news starts with no stories", e)
            self.reports, self.apart, self.n = {}, {}, 0

    def _save(self):
        if self.path is None:
            return
        data = {"n": self.n, "reports": sorted(self.reports.values(), key=lambda r: (r["time"], r["key"])),
                "apart": self.apart}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            log.warning("stories.json could not be written (%s): the stories are kept until SITREP stops", e)

    # --- told apart ---
    def _mark(self, r):
        m = self._marks.get(r["key"])
        if m is None or m[0] != (r["title"], r["summary"]):
            both = r["title"] + ". " + r["summary"]
            where = addresses(both)
            # An address's own words are not the story's: "Highway 30" in
            # a crash and in a council's bridge vote is one road, not one
            # story. The address counts once, as itself (link()).
            own = {stem(w) for p in addresses(r["title"]) for w in words(p)} | \
                  {x for m in _STREET.finditer(r["title"]) for x in _NUMBER.findall(m.group(0))} | \
                  {m.group(2) for m in _HIGHWAY.finditer(r["title"])} | \
                  {stem(w) for m in _HIGHWAY.finditer(r["title"]) for w in words(m.group(1))}
            m = ((r["title"], r["summary"]), words(r["title"]), stems(r["title"]) - own, where,
                 names(r["title"], r["summary"]))
            self._marks[r["key"]] = m
        return m

    def _weight(self, word):
        if self._df is None:
            self._df = {}
            for r in self.reports.values():
                for w in self._mark(r)[2]:
                    self._df[w] = self._df.get(w, 0) + 1
        return math.log((len(self.reports) + 1) / max(1, self._df.get(word, 1)))

    def link(self, a, b):
        """How surely two reports are one story: 0 when they are not, and
        more for a name in both than an address, and for an address than
        for words alone."""
        _, wa, sa, aa, na = self._mark(a)
        _, wb, sb, ab, nb = self._mark(b)
        if same(wa, wb):
            return 1.0
        shared = sa & sb
        if not shared:
            return 0.0
        least = min(sum(self._weight(w) for w in sa), sum(self._weight(w) for w in sb))
        share = (lambda ws: sum(self._weight(w) for w in ws) / least) if least > 0 else (lambda ws: 0.0)
        named = na & nb
        if named:
            own = {stem(w) for n in named for w in words(n)}
            if shared - own:
                return 3.0 + share(shared)
        if aa & ab and len(shared) >= 2 and share(shared) >= LINK_ADDRESS:
            return 2.0 + share(shared)
        if len(shared) >= 2 and share(shared) >= LINK:
            return share(shared)
        return 0.0

    def _stories(self):
        out = {}
        for r in self.reports.values():
            if r["story"]:
                out.setdefault(r["story"], []).append(r)
        return out

    def _file(self, r):
        """Put a new report under the story it best belongs to, among those
        still open when it was written, or under one of its own."""
        best, to = 0.0, None
        barred = set(self.apart.get(r["key"], ()))
        for sid, rs in self._stories().items():
            if sid in barred or abs(r["time"] - max(x["time"] for x in rs)) > self.open_s:
                continue
            score = max(self.link(r, x) for x in rs)
            if score > best:
                best, to = score, sid
        if to is None:
            self.n += 1
            to = "s%d" % self.n
        r["story"] = to

    # --- used ---
    def rows(self, events, labels, now):
        """The news among a picture's events, a row a story, best first.

        events are the picture's rows (dicts with key, source, title,
        summary, url, time, new, first_seen); labels is {source name:
        outlet label} for the news feeds. Each row returned is the story's
        newest report still held, with more keys: "story", its id;
        "reports", every report filed under it, oldest first, each {key,
        source, outlet, title, summary, url, time, held}; "count", how
        many; "since", when the first was written; "also", the other
        outlets that carry it, in the order they did; "outlets", how many
        carry it; "new", true when any held report of it is; and
        "first_seen", when the newest came in."""
        held = {e["key"]: e for e in events if e["source"] in labels}
        with self._lock:
            changed = False
            fresh = []
            for e in sorted(held.values(), key=lambda e: (e["time"], e["key"])):
                r = self.reports.get(e["key"])
                title, summary = e.get("title") or "", e.get("summary") or ""
                if r is None:
                    r = {"key": e["key"], "source": e["source"], "title": title, "summary": summary,
                         "url": e.get("url") or "", "time": float(e["time"]), "story": ""}
                    self.reports[r["key"]] = r
                    fresh.append(r)
                    self._df = None
                    changed = True
                elif (r["title"], r["summary"]) != (title, summary):
                    r["title"], r["summary"] = title, summary       # the newsroom reworded it: still that report
                    self._df = None
                    changed = True
            # Filed once all that came in are counted, oldest first: how
            # rare a word is depends on every headline held, and a unit
            # just started has them all at once.
            for r in fresh:
                self._file(r)
            # A story no feed holds any more, and whose last report is
            # older than a story stays open, is closed and forgotten.
            for sid, rs in self._stories().items():
                if max(x["time"] for x in rs) < now - self.open_s and not any(x["key"] in held for x in rs):
                    for x in rs:
                        del self.reports[x["key"]]
                        self._marks.pop(x["key"], None)
                        self.apart.pop(x["key"], None)
                    self._df = None
                    changed = True
            if changed:
                self._save()
            out = []
            for sid, rs in self._stories().items():
                rs = sorted(rs, key=lambda x: (x["time"], x["key"]))
                mine = [x for x in rs if x["key"] in held]
                if not mine:
                    continue        # open, and shown again when a feed brings an update
                head = dict(held[mine[-1]["key"]])
                own = labels.get(head["source"], head["source"])
                also = []
                for x in rs:
                    who = labels.get(x["source"], x["source"])
                    if who != own and who not in also:
                        also.append(who)
                head.update(
                    story=sid, count=len(rs), since=rs[0]["time"], also=also, outlets=1 + len(also),
                    new=any(held[x["key"]].get("new") for x in mine),
                    first_seen=max((held[x["key"]].get("first_seen") or 0) for x in mine) or head.get("first_seen"),
                    reports=[{"key": x["key"], "source": x["source"], "outlet": labels.get(x["source"], x["source"]),
                              "title": x["title"], "summary": x["summary"], "url": x["url"], "time": x["time"],
                              "held": x["key"] in held} for x in rs])
                out.append(head)
        out.sort(key=lambda r: (r["outlets"] >= 2, r["time"]), reverse=True)
        return out

    def take_out(self, key):
        """Not this story: the report leaves its story for one of its own,
        and is not filed there again. False when there is no such report,
        or it is its story's only one."""
        with self._lock:
            r = self.reports.get(str(key))
            if r is None or sum(1 for x in self.reports.values() if x["story"] == r["story"]) < 2:
                return False
            self.apart.setdefault(r["key"], []).append(r["story"])
            self.n += 1
            r["story"] = "s%d" % self.n
            self._save()
            return True


def rank(events, labels):
    """The stories among these events, with no memory of any others: what
    Book.rows() answers from a book begun now."""
    now = max((e["time"] for e in events), default=0.0)
    return Book().rows(events, labels, now)
