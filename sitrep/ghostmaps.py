"""A copy of every map in S2 Underground's GhostMaps, kept on this unit.

Scott, 2026-12-13: "We don't need to display all of those, BUT, we DO want
to keep them." SITREP shows only the dated incidents from the 30-day pull
(sources/s2.py). The rest of GhostMaps (the master exports, the 90-day
pull, the reference layers, the incident products and their archive) is
kept here, so a later feature can look back at where things happened. On
2026-12-13 that was 139 KMZ files and one zip, 157 MB.

Each sync asks GitHub for the repository's list of files: one request,
which carries every file's git hash and size. The request is conditional,
so when nothing has changed GitHub sends back 304 with no body. Only a map
whose hash differs from the copy here is downloaded. It is streamed to a
.part file beside the old copy, checked against its git hash, and then put
in the old copy's place. A copy is never half-written, and a bad download
never replaces a good one. A map S2 later removes from GhostMaps stays
here: keeping it is the reason this exists.

Downloads go one at a time, PAUSE_S apart, so a first sync of 157 MB over
a Pi's wifi doesn't crowd out the feeds. A sync that fails partway keeps
every map it finished. The next sync asks for the whole list again, so the
rest are picked up then.
"""

import hashlib
import json
import logging
import os
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

from . import fetch

log = logging.getLogger(__name__)

REPO = "s2underground/GhostMaps"
TREE_URL = "https://api.github.com/repos/%s/git/trees/main?recursive=1" % REPO
RAW_URL = "https://raw.githubusercontent.com/%s/main/" % REPO
KEPT = (".kmz", ".kml", ".zip")     # the maps, and S2's zip of map icons
MAX_FILE = 100 * 1024 * 1024        # GitHub takes no file bigger than this
TREE_MAX = 4 * 1024 * 1024
SPARE = 200 * 1024 * 1024           # free space a download must leave on the disk
PAUSE_S = 2.0                       # between downloads
FIRST_WAIT_S = 120.0                # after startup, once the feeds have had their turn
RETRY_S = 1800.0                    # after a sync that failed
CHUNK = 256 * 1024
MANIFEST = "manifest.json"
# Characters Windows refuses in a file name.
BAD_CHARS = set('<>:"|?*\\') | {chr(i) for i in range(32)}


def git_sha(path):
    """The git blob hash of a file on disk: sha1 of "blob <size>\\0" and its bytes."""
    p = Path(path)
    h = hashlib.sha1(b"blob %d\0" % p.stat().st_size)
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_parts(path):
    """The parts of a repository path, or None when it cannot be a file
    under the backup folder on every system SITREP runs on."""
    if not isinstance(path, str) or not path or path.startswith("/"):
        return None
    parts = tuple(path.split("/"))    # not PurePosixPath, which folds "a//b" into "a/b"
    for part in parts:
        if part in ("", ".", "..") or part != part.rstrip(" .") or set(part) & BAD_CHARS:
            return None
    return parts


def maps(tree):
    """[(path, sha, size)] for every map in GitHub's tree listing, leaving
    out anything that is not a map, too big, or has an unsafe path."""
    out = []
    for item in tree.get("tree", []) if isinstance(tree, dict) else []:
        if not isinstance(item, dict) or item.get("type") != "blob":
            continue
        path, sha, size = item.get("path"), item.get("sha"), item.get("size")
        if not isinstance(path, str) or not path.lower().endswith(KEPT):
            continue
        if not isinstance(sha, str) or len(sha) != 40 or not isinstance(size, int):
            continue
        if size > MAX_FILE:
            log.warning("GhostMaps backup: %s is %d bytes, more than %d; not kept", path, size, MAX_FILE)
            continue
        if safe_parts(path) is None:
            log.warning("GhostMaps backup: %r is not a safe file name here; not kept", path)
            continue
        out.append((path, sha, size))
    return out


def _open(url):
    req = urllib.request.Request(url, headers={"User-Agent": fetch.USER_AGENT})
    return urllib.request.urlopen(req, timeout=60)


class Backup:
    """Keeps folder in step with GhostMaps, every interval seconds."""

    def __init__(self, folder, interval=21600, getter=None, opener=None, clock=None,
                 pause=PAUSE_S, free=None):
        self.folder = Path(folder)
        self.interval = max(3600.0, float(interval))
        self.getter = getter or fetch.get
        self.opener = opener or _open
        self.clock = clock or time.time
        self.pause = pause
        self.free = free or (lambda p: shutil.disk_usage(p).free)
        self.validators = {}        # the tree's ETag, kept only after a whole sync
        self.last_ok = None
        self.last_error = None
        self._stop = threading.Event()
        self._thread = None

    # --- the manifest: each path's hash, as last checked ---

    def _manifest(self):
        try:
            got = json.loads((self.folder / MANIFEST).read_text(encoding="utf-8"))
            return got if isinstance(got, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            log.warning("GhostMaps backup: cannot read %s (%s); checking each copy again",
                        self.folder / MANIFEST, e)
            return {}

    def _save_manifest(self, manifest):
        tmp = self.folder / (MANIFEST + ".part")
        tmp.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.folder / MANIFEST)

    # --- one sync ---

    def sync(self):
        """One pass. True when every map is current; False when something
        failed, with the reason in last_error and the log."""
        validators = dict(self.validators)
        try:
            body = self.getter(TREE_URL, headers={"Accept": "application/vnd.github+json"},
                               max_bytes=TREE_MAX, validators=validators)
        except fetch.NotModified:
            log.debug("GhostMaps backup: unchanged")
            return self._ok()
        except fetch.FetchError as e:
            return self._failed("cannot get the list of maps: %s" % e)
        try:
            tree = json.loads(body)
        except ValueError as e:
            return self._failed("GitHub's list of maps is not JSON: %s" % e)
        if isinstance(tree, dict) and tree.get("truncated"):
            log.warning("GhostMaps backup: GitHub cut its list short; keeping what it listed")
        wanted = maps(tree)
        if not wanted:
            return self._failed("GitHub's list held no maps")
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return self._failed("cannot make %s: %s" % (self.folder, e))
        manifest = self._manifest()
        fetched, failed = [], []
        for path, sha, size in wanted:
            if self._stop.is_set():
                return False
            if manifest.get(path) == sha:
                continue
            dest = self.folder.joinpath(*safe_parts(path))
            try:
                if dest.is_file() and git_sha(dest) == sha:
                    manifest[path] = sha        # a copy already here, from a lost manifest
                    continue
            except OSError:
                pass
            try:
                if self.free(self.folder) < size + SPARE:
                    failed.append(path)
                    log.error("GhostMaps backup: not enough free space in %s for %s (%d MB);"
                              " stopping until there is", self.folder, path, size // 2**20)
                    break
                self._download(path, sha, size, dest)
            except (fetch.FetchError, OSError) as e:
                failed.append(path)
                log.warning("GhostMaps backup: %s: %s (the old copy, if any, is kept)", path, e)
                continue
            manifest[path] = sha
            fetched.append(path)
            try:
                self._save_manifest(manifest)
            except OSError as e:
                log.warning("GhostMaps backup: cannot write the manifest: %s", e)
            if self._stop.wait(self.pause):
                return False
        listed = {p for p, _, _ in wanted}
        gone = sorted(p for p in manifest if p not in listed)
        try:
            self._save_manifest(manifest)
        except OSError as e:
            return self._failed("cannot write the manifest: %s" % e)
        if fetched or failed:
            log.info("GhostMaps backup: %d map(s) saved, %d failed, %d current, %d kept that"
                     " S2 has since removed, in %s", len(fetched), len(failed),
                     len(wanted) - len(fetched) - len(failed), len(gone), self.folder)
        if failed:
            return self._failed("%d map(s) not saved; tried again next sync" % len(failed))
        self.validators = validators    # every map is current: 304 can be trusted now
        return self._ok()

    def _download(self, path, sha, size, dest):
        """Stream one map to dest.part, check its git hash, then replace dest."""
        url = RAW_URL + quote(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        h = hashlib.sha1(b"blob %d\0" % size)
        got = 0
        try:
            try:
                resp = self.opener(url)
            except urllib.error.HTTPError as e:
                raise fetch.FetchError("HTTP %d from %s" % (e.code, url)) from None
            except (urllib.error.URLError, OSError) as e:
                raise fetch.FetchError("cannot reach %s: %s" % (url, getattr(e, "reason", e))) from None
            with resp, part.open("wb") as f:
                while True:
                    try:
                        chunk = resp.read(CHUNK)
                    except OSError as e:
                        raise fetch.FetchError("download cut off: %s" % e) from None
                    if not chunk:
                        break
                    got += len(chunk)
                    if got > size:
                        raise fetch.FetchError("more than the %d bytes GitHub listed" % size)
                    h.update(chunk)
                    f.write(chunk)
            if got != size or h.hexdigest() != sha:
                raise fetch.FetchError("got %d of %d bytes, or not the file GitHub listed" % (got, size))
            os.replace(part, dest)
        finally:
            try:
                part.unlink()
            except FileNotFoundError:
                pass

    def _ok(self):
        self.last_ok = self.clock()
        self.last_error = None
        return True

    def _failed(self, why):
        self.last_error = why
        log.warning("GhostMaps backup: %s", why)
        return False

    # --- the thread ---

    def _run(self):
        if self._stop.wait(FIRST_WAIT_S):
            return
        while not self._stop.is_set():
            try:
                ok = self.sync()
            except Exception as e:      # a bug here must not end the backups
                log.exception("GhostMaps backup failed")
                self.last_error = str(e)
                ok = False
            self._stop.wait(self.interval if ok else min(self.interval, RETRY_S))

    def start(self):
        self._thread = threading.Thread(target=self._run, name="ghostmaps-backup", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
