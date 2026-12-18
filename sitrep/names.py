"""The names the voices are heard saying, and what was made of each.

A voice made for English says some names wrong: Spanish ones ("Del
Norte" came out "Del Nort"), French ones, and the Ojibwe, Dakota and
Lakota names of the country the first units are in. No rule finds them.
Someone who knows how a name is said listens to it, and when it is wrong
tries respellings until one is right (Scott, 2026-12-17: "Ryan needs to
recognize and properly enunciate Spanish words that are used in English
and American names. There are also other names", "quite likely
Anishinabe", "possibly Lakota, as well").

This is that listening, for the Names page (static/names.html):

- The names to hear, sitrep/data/names-to-hear.csv: the county names of
  Minnesota, the Dakotas and Wisconsin and a few of their forecast zones,
  the Spanish county names of the country, and Louisiana's parishes,
  lakes and towns (Scott, 2026-12-18: "Ryan needs to know French to
  pronounce some or many of the town names in Louisiana"), in groups,
  the likeliest to be wrong first. The groups are a guess made by eye when the list
  was written, to put them in an order, and say nothing of how a name is
  said: that is for the listener.
- A name said in a line as an alert has it, "Frost Advisory. Mille Lacs,
  in Minnesota", since a name alone is said differently from a name in a
  sentence; as the table has it, or with a respelling being tried.
- What the listener made of it, kept on the unit: right, or wrong with
  the respelling that was right, which goes into the unit's own
  pronunciation table (state/pronounce.csv) and is used from then on.
  The ones that should go to every unit are copied from there into
  sitrep/data/pronounce.csv by hand.

Nothing here leaves the unit, and the demo keeps nothing.
"""
import csv
import json
import logging
import os
import threading
import time
from pathlib import Path

from . import voice

log = logging.getLogger("sitrep.names")

TO_HEAR = Path(__file__).parent / "data" / "names-to-hear.csv"
GROUPS = {      # in the order heard
    "native": "Ojibwe, Dakota and Lakota names, as far as could be guessed",
    "french": "French names, and others often said wrong",
    "louisiana": "Louisiana's French, Spanish and Choctaw names: parishes, lakes and towns",
    "spanish": "Spanish names",
    "other": "The other county names of Minnesota, the Dakotas and Wisconsin",
    "table": "Names in the pronunciation table that are not in the list",
}
MARKS = ("", "right", "wrong")
LINE = "Frost Advisory"


class Refused(Exception):
    """Why a mark or a respelling was not kept; the page shows it."""


class Names:
    def __init__(self, state_dir=None, clock=time.time):
        """state_dir is where the unit keeps its own things, or None to
        keep nothing (the demo)."""
        self.dir = Path(state_dir) if state_dir else None
        self.own = self.dir / "pronounce.csv" if self.dir else None
        self.heard = self.dir / "names-heard.json" if self.dir else None
        self.clock = clock
        self._lock = threading.Lock()
        voice.use_names(self.own)

    def _marks(self):
        try:
            got = json.loads(self.heard.read_text(encoding="utf-8")) if self.heard and self.heard.is_file() else {}
            return got if isinstance(got, dict) else {}
        except (OSError, ValueError):
            return {}

    def listing(self):
        """Every name to hear, in order, each with its group, what was
        made of it, and the respelling in effect and where that is from."""
        said = {}
        for row in voice.names():
            if not row["state"]:
                said[voice._key(row["name"])] = row
        marks, out, seen = self._marks(), [], set()
        with TO_HEAR.open(encoding="utf-8", newline="") as f:
            rows = [(r["name"], r["state"], r["group"]) for r in csv.DictReader(f)]
        rows += [(r["name"], "", "table") for r in said.values()]
        for name, state, group in rows:
            k = voice._key(name)
            if k in seen or group not in GROUPS:
                continue
            seen.add(k)
            row = said.get(k)
            out.append({"name": name, "state": state, "group": group, "mark": marks.get(k, ""),
                        "say": row["say"] if row else "", "where": row["where"] if row else ""})
        return {"groups": [{"key": k, "label": v} for k, v in GROUPS.items()], "names": out,
                "keeps": self.dir is not None}

    def line(self, name, state="", say=None):
        """What a voice is given to say for a name: the alert's line, with
        the name as the table has it, or as `say` when one is being tried
        (the name itself is the name as written, the table set aside)."""
        name = " ".join(str(name).split())
        if not voice.NAME_OK.match(name):
            raise Refused("not a name: letters, spaces, periods, apostrophes and hyphens, 60 at most")
        if say is not None:
            say = " ".join(str(say).split())
            if not voice.NAME_OK.match(say):
                raise Refused("a respelling is letters, spaces, periods, apostrophes and hyphens, 60 at most")
        ev = {"title": LINE, "place": name, "states": [state] if state in voice.WHERE else [], "source": "nws"}
        return voice.spoken(ev, trial=None if say is None else (name, say))

    def save(self, name, mark, say="", who=""):
        """Keep what was made of a name: right, wrong, or "" for not yet
        heard. With wrong, `say` is the respelling that was right; it goes
        into the unit's own table. Any other mark takes the unit's own
        respelling of the name away."""
        if self.dir is None:
            raise Refused("the demo keeps nothing")
        name, say = " ".join(str(name).split()), " ".join(str(say).split())
        if not voice.NAME_OK.match(name):
            raise Refused("not a name")
        if mark not in MARKS:
            raise Refused("a name is right, wrong, or not yet heard")
        if say and mark != "wrong":
            raise Refused("a respelling is kept for a name marked wrong")
        if say and not voice.NAME_OK.match(say):
            raise Refused("a respelling is letters, spaces, periods, apostrophes and hyphens, 60 at most")
        k = voice._key(name)
        with self._lock:
            try:
                self.dir.mkdir(parents=True, exist_ok=True)
                rows = [r for r in voice.read_names(self.own) if not (voice._key(r["name"]) == k and not r["state"])]
                if say:
                    rows.append({"name": name, "say": say, "state": "",
                                 "note": "heard and chosen on the Names page, %s%s"
                                         % (time.strftime("%Y-%m-%d", time.localtime(self.clock())),
                                            ", from " + who if who else "")})
                if rows or self.own.is_file():
                    self._write(self.own, lambda f: self._table(f, rows))
                marks = self._marks()
                if mark:
                    marks[k] = mark
                else:
                    marks.pop(k, None)
                self._write(self.heard, lambda f: json.dump(marks, f, indent=1, sort_keys=True, ensure_ascii=False))
            except OSError as e:
                log.error("names: cannot keep %r: %s", name, e)
                raise Refused("cannot write it: %s" % e) from None
            voice.use_names(self.own)
        log.info("names: %r is %s%s%s", name, mark or "not yet heard", ", said %r" % say if say else "",
                 " (from %s)" % who if who else "")

    @staticmethod
    def _table(f, rows):
        w = csv.writer(f)
        w.writerow(["name", "say", "state", "note"])
        for r in rows:
            w.writerow([r["name"], r["say"], r["state"], r["note"]])

    @staticmethod
    def _write(path, fill):
        """Whole or not at all: a power cut leaves the old file."""
        tmp = path.with_name(path.name + ".new")
        with tmp.open("w", encoding="utf-8", newline="") as f:
            fill(f)
        os.replace(tmp, path)
