"""The GhostMaps backup: a copy of every map in S2 Underground's GhostMaps,
kept on the unit (sitrep/ghostmaps.py).

GitHub's tree listing and the maps are stood in for here, in the shapes
GitHub really sends (checked against the live listing on 2026-12-13): a
"tree" of blobs, each with its path, git hash and size. No network is
touched, and none of S2's content is copied into the repository.

Proves that the first sync saves every map under its own folders and
nothing that is not a map; that a sync GitHub answers with 304 downloads
nothing; that a changed map is downloaded over its old copy and the
others are not; that a map S2 removes is kept; that a download which is
not the file GitHub listed never replaces the good copy, leaves no .part
file, and leaves the ETag at the last sync that finished, so the next sync gets the
list again; that copies
already on the disk are recognized by their hash when the manifest is
lost; that a full disk stops the sync; that a path which could escape the
folder, or that Windows cannot hold, is refused; and that the backup is
off by default and has its switch in Settings.
"""

import hashlib
import io
import json
import logging
import tempfile
from pathlib import Path
from urllib.parse import unquote

from _check import check, finish

from sitrep import config, fetch, ghostmaps, settings

logging.disable(logging.CRITICAL)


def sha(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class GitHub:
    """GitHub's tree listing and raw files, as the backup sees them."""

    def __init__(self, files):
        self.files = dict(files)
        self.etag = 1
        self.downloads = []
        self.tree_asks = []
        self.broken = set()         # paths whose download comes back wrong
        self.down = False

    def change(self, path, data):
        if data is None:
            self.files.pop(path, None)
        else:
            self.files[path] = data
        self.etag += 1

    def get(self, url, headers=None, max_bytes=None, validators=None):
        check("the tree is asked for at GitHub's API", url, ghostmaps.TREE_URL)
        self.tree_asks.append(dict(validators or {}))
        if self.down:
            raise fetch.FetchError("cannot reach api.github.com")
        tag = '"%d"' % self.etag
        if validators is not None and validators.get("etag") == tag:
            raise fetch.NotModified(url)
        if validators is not None:
            validators.clear()
            validators.update(etag=tag, last_modified="")
        tree = [{"path": p, "type": "blob", "sha": sha(d), "size": len(d)}
                for p, d in self.files.items()]
        tree.append({"path": "ArcGIS Data for ATAK (KMZs)", "type": "tree", "sha": "0" * 40})
        return json.dumps({"sha": "x", "tree": tree, "truncated": False}).encode()

    def open(self, url):
        path = unquote(url[len(ghostmaps.RAW_URL):])
        self.downloads.append(path)
        data = self.files[path]
        if path in self.broken:
            data = data[:-1] + b"X"
        return io.BytesIO(data)


CIP = "ArcGIS Data for ATAK (KMZs)/Common Intelligence Picture/30-Day Pulls/CIP_Last_30_Days.kmz"
MASTER = "ArcGIS Data for ATAK (KMZs)/Common Intelligence Picture/Master Database/CIP_Dec_12.kmz"
ARCHIVE = ("Incident Response Products for ATAK (KMZs and Documents)/0_Archive/"
           "Coeur d'Alene, Idaho Ambush - June 29, 2025/Ambush.kmz")
ICONS = "Incident Response Products for ATAK (KMZs and Documents)/Reference Material/S2U Map Icons.zip"
FILES = {
    CIP: b"PK cip one",
    MASTER: b"PK master export",
    ARCHIVE: b"PK an archived incident",
    ICONS: b"PK the icons",
    "README.md": b"# GhostMaps",
    ".github/scripts/cip_filter.py": b"print()",
}

# --- the pieces ---

empty = Path(tempfile.mkdtemp()) / "empty.kmz"
empty.write_bytes(b"")
check("git_sha is git's blob hash (the empty file)", ghostmaps.git_sha(empty),
      "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")
check("git_sha of a file on disk matches its bytes' hash",
      (empty.write_bytes(FILES[CIP]), ghostmaps.git_sha(empty))[1], sha(FILES[CIP]))
for bad in ("../escape.kmz", "/abs.kmz", "a/../../b.kmz", "a/b:c.kmz", "trailing /x.kmz",
            "dot./x.kmz", "a\\b.kmz", "a//b.kmz", ""):
    check("refuses the path %r" % bad, ghostmaps.safe_parts(bad), None)
check("takes S2's own names, parentheses and apostrophes too",
      ghostmaps.safe_parts(ARCHIVE) is not None, True)
listed = ghostmaps.maps({"tree": [
    {"path": "a.kmz", "type": "blob", "sha": "a" * 40, "size": 5},
    {"path": "b.KML", "type": "blob", "sha": "b" * 40, "size": 5},
    {"path": "c.pdf", "type": "blob", "sha": "c" * 40, "size": 5},
    {"path": "big.kmz", "type": "blob", "sha": "d" * 40, "size": ghostmaps.MAX_FILE + 1},
    {"path": "../x.kmz", "type": "blob", "sha": "e" * 40, "size": 5},
    {"path": "dir.kmz", "type": "tree", "sha": "f" * 40},
    {"path": "short.kmz", "type": "blob", "sha": "abc", "size": 5},
    "junk"]})
check("only maps of a sane size and safe name are listed",
      [p for p, _, _ in listed], ["a.kmz", "b.KML"])
check("a listing that is not a tree lists nothing", ghostmaps.maps(["x"]), [])

# --- syncing ---

root = Path(tempfile.mkdtemp()) / "ghostmaps"
gh = GitHub(FILES)
b = ghostmaps.Backup(root, getter=gh.get, opener=gh.open, pause=0, free=lambda p: 10**12)

check("first sync: all current", b.sync(), True)
check("first sync downloads the four maps, and nothing else",
      sorted(gh.downloads), sorted([CIP, MASTER, ARCHIVE, ICONS]))
check("each map is saved under its own folders",
      (root / ARCHIVE).read_bytes(), FILES[ARCHIVE])
check("the README and the script are not kept",
      [(root / "README.md").exists(), (root / ".github").exists()], [False, False])
check("no .part file is left", list(root.rglob("*.part")), [])
manifest = json.loads((root / ghostmaps.MANIFEST).read_text())
check("the manifest holds each map's hash", manifest.get(MASTER), sha(FILES[MASTER]))

gh.downloads.clear()
check("nothing changed: all current", b.sync(), True)
check("nothing changed: GitHub was asked with the ETag", gh.tree_asks[-1].get("etag"), '"1"')
check("nothing changed: nothing downloaded", gh.downloads, [])

gh.change(CIP, b"PK cip two, a day later")
gh.change(MASTER, None)                                  # S2 deletes an old export
check("a changed map: all current", b.sync(), True)
check("a changed map: only it is downloaded", gh.downloads, [CIP])
check("a changed map: the new copy is in the old one's place",
      (root / CIP).read_bytes(), b"PK cip two, a day later")
check("a map S2 removed is kept", (root / MASTER).read_bytes(), FILES[MASTER])

gh.downloads.clear()
gh.change(ARCHIVE, b"PK the archive, revised")
gh.broken.add(ARCHIVE)
check("a bad download: the sync says so", b.sync(), False)
check("a bad download: the good copy stays", (root / ARCHIVE).read_bytes(), FILES[ARCHIVE])
check("a bad download: no .part file is left", list(root.rglob("*.part")), [])
check("a bad download: the reason is kept", "not saved" in (b.last_error or ""), True)
gh.broken.clear()
gh.downloads.clear()
check("after a bad download: all current", b.sync(), True)
check("after a bad download: GitHub is asked with the last whole sync's ETag, so it sends the list",
      gh.tree_asks[-1].get("etag"), '"3"')
check("after a bad download: the map comes this time", gh.downloads, [ARCHIVE])
check("after a bad download: the revised copy is saved",
      (root / ARCHIVE).read_bytes(), b"PK the archive, revised")

# The manifest lost: the copies on disk are known by their hashes.
(root / ghostmaps.MANIFEST).unlink()
b2 = ghostmaps.Backup(root, getter=gh.get, opener=gh.open, pause=0, free=lambda p: 10**12)
gh.downloads.clear()
check("manifest lost: all current", b2.sync(), True)
check("manifest lost: nothing downloaded again", gh.downloads, [])
check("manifest lost: it is written again",
      json.loads((root / ghostmaps.MANIFEST).read_text()).get(CIP), sha(b"PK cip two, a day later"))

# A full disk stops the sync, and keeps every copy.
full = Path(tempfile.mkdtemp()) / "ghostmaps"
gh3 = GitHub(FILES)
b3 = ghostmaps.Backup(full, getter=gh3.get, opener=gh3.open, pause=0, free=lambda p: 1000)
check("a full disk: the sync says so", b3.sync(), False)
check("a full disk: nothing downloaded", gh3.downloads, [])

# GitHub unreachable.
gh3.down = True
check("GitHub unreachable: the sync says so", b3.sync(), False)
check("GitHub unreachable: the reason names the list",
      (b3.last_error or "").startswith("cannot get the list of maps"), True)

# --- the setting ---

cfg = config.parse({})
check("off by default", cfg["sources"]["s2_maps"]["enabled"], False)
check("every six hours by default", cfg["sources"]["s2_maps"]["interval"], 21600)
check("its switch is in Settings with the public feeds", "s2_maps" in settings.PUBLIC, True)
check("the switch says how big it is", "160 MB" in settings.PUBLIC["s2_maps"], True)

finish()
