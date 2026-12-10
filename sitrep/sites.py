"""The trunked radio sites a unit may hear, by name: from a RadioReference
site export, the trs_sites_<system>.csv that TowerWitch keeps.

OP25 says which site it is on only as numbers - RFSS 5, site 18 - since a
P25 control channel carries no names. The export carries the rest: the
site's name as the system's operators call it (Jenkins), its county, where
the tower stands, its range, and every frequency at the site, with the
control channels marked "c". Scott, 2026-12-10: the ARMER meters should
say "ARMER" or "Jenkins", the tower site, and a mobile rig's should follow
the tower it is on; "we may need to collate the data with TowerWitch,
which lists tower locations with noun names". So the meters look the site
up by the numbers OP25 gives, and a unit that moves is named for whatever
site OP25 has reached.

The export is the operator's own, made under their RadioReference account,
and never shipped. It is read where it lies: [talkgroup_sources]
towerwitch_sites, TowerWitch's ~/TowerWitch/trs_sites_*.csv unless set (a
pattern takes the first file it matches). It is read again when it
changes. A missing or unreadable file leaves the sites unnamed, and the
log says so once; "" leaves the sites unnamed and says nothing.
"""

import csv
import glob
import io
import logging
import os
import re
from pathlib import Path

log = logging.getLogger("sitrep.sites")

FREQ = re.compile(r"^\s*(\d{2,4}\.\d+)\s*(c?)\s*$", re.I)


def parse(text):
    """{(rfss, site): {...}} from the export's text. A row without whole
    numbers for its RFSS and site is passed over; so is a frequency that is
    not one."""
    out = {}
    rows = csv.reader(io.StringIO(text))
    header = next(rows, None)
    if not header:
        return out
    cols = {h.strip().lower(): i for i, h in enumerate(header) if h.strip()}

    def col(row, name, default=""):
        i = cols.get(name)
        return row[i].strip() if i is not None and i < len(row) else default

    first_freq = cols.get("frequencies")
    for row in rows:
        try:
            key = (int(col(row, "rfss")), int(col(row, "site dec")))
        except ValueError:
            continue
        freqs = []
        for cell in row[first_freq:] if first_freq is not None else []:
            m = FREQ.match(cell)
            if m:
                freqs.append((round(float(m.group(1)), 5), bool(m.group(2))))

        def num(name):
            try:
                return float(col(row, name))
            except ValueError:
                return None

        out.setdefault(key, {"rfss": key[0], "site": key[1], "name": col(row, "description"),
                             "county": col(row, "county name"), "lat": num("lat"), "lon": num("lon"),
                             "range_mi": num("range"), "freqs": freqs})
    return out


class Sites:
    """The sites from one export (a path, or a pattern for one); or, for
    the demo, a table given whole."""

    def __init__(self, path="", table=None):
        self.path = str(path or "")
        self.table = table
        self._read = None           # (file, mtime) of what self._sites came from
        self._sites = {}
        self._said = None

    def _file(self):
        if not self.path:
            return None
        pattern = os.path.expanduser(self.path)
        if not glob.has_magic(pattern):
            return Path(pattern)
        found = sorted(glob.glob(pattern))
        if not found:
            self._say("no site export matches %s: the meters name sites by number" % self.path)
        return Path(found[0]) if found else None

    def _say(self, why):
        if why != self._said:
            (log.info if why is None else log.warning)(
                "sites: %s" % (why or "named from %s" % self._read[0]))
            self._said = why

    def get(self, rfss, site):
        """The site with these numbers, or None."""
        if self.table is not None:
            return self.table.get((rfss, site))
        f = self._file()
        if f is None:
            return None
        try:
            mtime = f.stat().st_mtime
            if self._read != (str(f), mtime):
                self._sites = parse(f.read_text(encoding="utf-8", errors="replace"))
                self._read = (str(f), mtime)
                self._say(None)
        except OSError as e:
            self._say("cannot read %s (%s): the meters name sites by number" % (f, e.strerror or e))
            return None
        return self._sites.get((rfss, site))
