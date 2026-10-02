"""KJV and WEB verse text, from the public-domain files at ebible.org.

The text is never written by a model: every verse a report shows is looked
up here, in the files `--setup` downloads into STATE/bible. Without them the
report still renders, with the reference and a note in place of the text.
"""

import io
import os
import re
import time
import urllib.request
import zipfile

from . import paths
from .logs import log

FILES = {
    "KJV": ("https://ebible.org/Scriptures/eng-kjv_vpl.zip", "eng-kjv_vpl.txt"),
    "WEB": ("https://ebible.org/Scriptures/engwebp_vpl.zip", "engwebp_vpl.txt"),
}

# ebible.org's VPL book codes, in canonical order, with the names readers know.
BOOKS = {
    "GEN": "Genesis", "EXO": "Exodus", "LEV": "Leviticus", "NUM": "Numbers", "DEU": "Deuteronomy",
    "JOS": "Joshua", "JDG": "Judges", "RUT": "Ruth", "1SA": "1 Samuel", "2SA": "2 Samuel",
    "1KI": "1 Kings", "2KI": "2 Kings", "1CH": "1 Chronicles", "2CH": "2 Chronicles", "EZR": "Ezra",
    "NEH": "Nehemiah", "EST": "Esther", "JOB": "Job", "PSA": "Psalm", "PRO": "Proverbs",
    "ECC": "Ecclesiastes", "SOL": "Song of Solomon", "ISA": "Isaiah", "JER": "Jeremiah",
    "LAM": "Lamentations", "EZE": "Ezekiel", "DAN": "Daniel", "HOS": "Hosea", "JOE": "Joel",
    "AMO": "Amos", "OBA": "Obadiah", "JON": "Jonah", "MIC": "Micah", "NAH": "Nahum",
    "HAB": "Habakkuk", "ZEP": "Zephaniah", "HAG": "Haggai", "ZEC": "Zechariah", "MAL": "Malachi",
    "MAT": "Matthew", "MAR": "Mark", "LUK": "Luke", "JOH": "John", "ACT": "Acts", "ROM": "Romans",
    "1CO": "1 Corinthians", "2CO": "2 Corinthians", "GAL": "Galatians", "EPH": "Ephesians",
    "PHI": "Philippians", "COL": "Colossians", "1TH": "1 Thessalonians", "2TH": "2 Thessalonians",
    "1TI": "1 Timothy", "2TI": "2 Timothy", "TIT": "Titus", "PHM": "Philemon", "HEB": "Hebrews",
    "JAM": "James", "1PE": "1 Peter", "2PE": "2 Peter", "1JO": "1 John", "2JO": "2 John",
    "3JO": "3 John", "JUD": "Jude", "REV": "Revelation",
}
ONE_CHAPTER = {"OBA", "PHM", "2JO", "3JO", "JUD"}
# The protestant canon has 31,102 verses (versifications differ by a few);
# a file with far fewer was cut short.
MIN_VERSES = 30_000

_REF = re.compile(r"^([1-3]?[A-Z]{2,3}) (\d+):(\d+)(?:-(\d+))?$")
_LINE = re.compile(r"^(\S+) (\d+):(\d+) (.*)$")
_texts = {}
_missing_reported = set()


def parse(ref):
    """'ACT 2:17-18' -> ('ACT', 2, 17, 18), or None if it is not a reference."""
    m = _REF.match(ref.strip())
    if not m or m[1] not in BOOKS:
        return None
    first = int(m[3])
    return m[1], int(m[2]), first, int(m[4] or first)


def label(ref):
    """'JUD 1:20-21' -> 'Jude 20-21'; 'ACT 2:17' -> 'Acts 2:17'."""
    p = parse(ref)
    if not p:
        return ref
    book, ch, a, z = p
    verses = "%d" % a if a == z else "%d-%d" % (a, z)
    if book in ONE_CHAPTER:
        return "%s %s" % (BOOKS[book], verses)
    return "%s %d:%s" % (BOOKS[book], ch, verses)


def _path(version):
    return paths.STATE / "bible" / FILES[version][1]


def _load(version):
    if version in _texts:
        return _texts[version]
    verses = {}
    try:
        with open(_path(version), encoding="utf-8") as f:
            for line in f:
                m = _LINE.match(line.rstrip("\r\n"))
                if m:
                    verses[(m[1], int(m[2]), int(m[3]))] = m[4]
    except OSError as exc:
        log.warning("no %s text (run --setup): %s", version, exc)
    _texts[version] = verses
    return verses


def text(ref, version="KJV"):
    """The passage as one string, or None if the text or reference is missing.
    The KJV's pilcrows are dropped; its [bracketed] supplied words are kept
    for the renderer to italicise, as the printed KJV does."""
    p = parse(ref)
    if not p:
        log.warning("not a Bible reference: %r", ref)
        return None
    book, ch, a, z = p
    verses = _load(version)
    found = [verses.get((book, ch, v)) for v in range(a, z + 1)]
    if not all(found):
        # Logged once per reference: a page view renders every verse, and a
        # missing one should not fill the log on each refresh.
        if verses and (version, ref) not in _missing_reported:
            _missing_reported.add((version, ref))
            log.warning("%s has no %s (%d of %d verses missing)", version, ref,
                        sum(1 for v in found if not v), len(found))
        return None
    return " ".join(s.replace("¶", "").strip() for s in found)


def available():
    return {v: _path(v).exists() for v in FILES}


def fetch():
    """Download both texts into STATE/bible. Returns a reason on failure.
    Each file is written beside its final name and moved into place only
    once complete, so a dropped connection leaves the old copy intact."""
    try:
        folder = paths.ensure("bible")
    except OSError as exc:
        log.error("cannot create the Bible folder: %s", exc)
        return "cannot create %s: %s" % (paths.STATE / "bible", exc)
    for version, (url, member) in FILES.items():
        log.info("fetching %s from %s", version, url)
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SITREP/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                blob = r.read()
            log.debug("%s: %d bytes in %.1f s", url, len(blob), time.monotonic() - t0)
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                data = z.read(member)
        except (OSError, zipfile.BadZipFile, KeyError) as exc:
            log.error("could not fetch %s from %s: %s", version, url, exc)
            return "could not fetch %s: %s" % (version, exc)
        count = sum(1 for line in data.decode("utf-8", "replace").splitlines() if _LINE.match(line))
        if count < MIN_VERSES:
            log.error("%s download has only %d verses; keeping the copy already here", version, count)
            return "%s download looks incomplete (%d verses)" % (version, count)
        final = folder / member
        part = final.with_suffix(".part")
        try:
            part.write_bytes(data)
            os.replace(part, final)
        except OSError as exc:
            log.error("could not save %s to %s: %s", version, final, exc)
            return "could not save %s: %s" % (version, exc)
        _texts.pop(version, None)
        log.info("%s saved: %d verses, %d bytes", version, count, len(data))
    return None
