"""Knowing when there is a newer SITREP, and taking it.

Scott, 2026-12-16: "we need to embed an update utility so if someone
other than myself is using this, it knows when an update is available."
His answers the same day: an update is any commit on main that this unit
does not have, and a unit both says so and offers to update itself.

What a unit runs is a commit: the one checked out, where SITREP is a git
checkout (a Pi, a Linux unit), or the one named in BUILD.json, where it
is the portable zip (Windows). A unit that is neither cannot tell, and
says so.

The check asks GitHub for main's newest commits, a few times a day, and
finds this unit's commit among them: the ones above it are what is new,
and their first lines, which say what each changed, are shown. A unit
whose commit is not among them asks GitHub to compare the two, which
tells a unit a long way behind from one running changes of its own. The
requests carry the commit this unit runs, which is public, and nothing of
the station. [updates] check = false, or the switch in Settings, stops
them. The demo asks nothing.

Update now is pressed at a display that may change settings
(settings.allow_from: the unit's own screen, unless sitrep.toml names
others), never anywhere else, and SITREP never updates itself unasked.

    a git checkout   git fetch, then a fast-forward of main. Refused, with
                     the reason and what to do by hand, when files SITREP
                     came with have been changed here, when another branch
                     is checked out, or when this unit has commits of its
                     own: nothing of the operator's is ever overwritten.
    the zip          GitHub's archive of the commit, unpacked over the
                     program's files, which are first copied to
                     state/update-previous. sitrep.toml, state/ and the
                     bundled Python are not in the archive and are not
                     touched. Written 2026-12-16 and proved on Linux with
                     made-up archives; not yet run on a Windows unit.

Either way the new program is started once with --help before SITREP
starts again with it; one that cannot even do that is taken back out and
the unit stays as it was. The commit left behind is remembered
(state/update.json), and Go back returns to it.

Pure where it can be: everything that reaches the network or runs git is
passed in, so the tests run it against made-up answers and a scratch
repository.
"""

import io
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from . import fetch

log = logging.getLogger("sitrep.update")

REPO = "skpeterson2000/SITREP"
BRANCH = "main"
LIST_URL = "https://api.github.com/repos/%s/commits?sha=%s&per_page=100"
COMPARE_URL = "https://api.github.com/repos/%s/compare/%s...%s?per_page=1"
ARCHIVE_URL = "https://github.com/%s/archive/%s.zip"
CLONE_URL = "https://github.com/%s.git"
ARCHIVE_MAX = 64 * 1024 * 1024
FIRST_CHECK_S = 45              # after SITREP starts, once its feeds are under way
SHOWN = 30                      # the changes listed, newest first
GIT_TIMEOUT_S = 180
TRY_TIMEOUT_S = 90
# Never overwritten by an archive, whatever it holds.
KEPT = ("sitrep.toml", "state", "python", "BUILD.json", ".git")


class Refused(Exception):
    """An update that was not made, with the reason an operator can act on."""


def _git(root, *args, timeout=GIT_TIMEOUT_S):
    """git in root: (exit code, what it said). Never asks for a password."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="ssh -oBatchMode=yes", LC_ALL="C")
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                           timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return r.returncode, (r.stdout if r.returncode == 0 else (r.stderr or r.stdout)).strip()


def _try(root, python=None, timeout=TRY_TIMEOUT_S):
    """Can the program in root start at all? It is run once with --help,
    which reads every module: (ok, the last line it said). root is put
    first on the path by hand: the zip's bundled Python looks only where
    its own ._pth file says, which is the old program's folder, and would
    try the new sitrep.py against the old modules."""
    root = Path(root)
    code = ("import runpy, sys; sys.path.insert(0, %r); sys.argv = ['sitrep.py', '--help']; "
            "runpy.run_path(%r, run_name='__main__')" % (str(root), str(root / "sitrep.py")))
    try:
        r = subprocess.run([python or sys.executable, "-c", code], capture_output=True, text=True,
                           timeout=timeout, cwd=str(root))
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    said = (r.stderr or r.stdout).strip().splitlines()
    return r.returncode == 0, said[-1] if said else ""


def installed(root, git=_git):
    """What this unit runs: {"kind": "git" | "zip" | "unknown", "commit",
    "date", "subject", and for git "branch", "changed" (files SITREP came
    with, changed here) and "origin"}."""
    root = Path(root)
    if (root / ".git").exists():
        code, out = git(root, "log", "-1", "--format=%H%n%cs%n%s")
        if code == 0 and out:
            sha, date, subject = (out.split("\n", 2) + ["", ""])[:3]
            _, branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
            code, dirty = git(root, "status", "--porcelain", "--untracked-files=no")
            _, origin = git(root, "config", "--get", "remote.origin.url")
            return {"kind": "git", "commit": sha, "date": date, "subject": subject, "branch": branch,
                    "changed": [ln[3:] for ln in dirty.splitlines()] if code == 0 else [], "origin": origin}
        return {"kind": "unknown", "commit": "", "date": "", "subject": "",
                "why": "git could not read this checkout: %s" % (out or "no answer")}
    try:
        b = json.loads((root / "BUILD.json").read_text(encoding="utf-8"))
        commit = str(b.get("commit") or "")
        if commit:
            return {"kind": "zip", "commit": commit.replace("-dirty", ""), "date": str(b.get("date") or ""),
                    "subject": str(b.get("subject") or ""), "changed": ["a working-tree build"] * commit.endswith("-dirty")}
    except (OSError, ValueError):
        pass
    return {"kind": "unknown", "commit": "", "date": "", "subject": "",
            "why": "this copy of SITREP is neither a git checkout nor the portable zip, so it does not know "
                   "which version it is"}


def _first_line(message):
    return (message or "").strip().split("\n", 1)[0]


def summary(commits):
    """GitHub's commits as the page lists them: short name, day, first line."""
    return [{"sha": str(x.get("sha", ""))[:7],
             "date": str(((x.get("commit") or {}).get("committer") or {}).get("date") or "")[:10],
             "subject": _first_line((x.get("commit") or {}).get("message"))} for x in commits]


def find(commits, sha):
    """Where this unit's commit is in GitHub's list of main's, newest
    first: the changes above it, or None when it is not there. sha may be
    a short one (BUILD.json's)."""
    if not sha:
        return None
    for i, c in enumerate(commits):
        if str(c.get("sha", "")).startswith(sha):
            return summary(commits[:i])
    return None


def how(inst, repo=REPO, branch=BRANCH):
    """Whether Update now can take this unit to the newest commit: (True,
    "") or (False, the reason, with what to do by hand)."""
    if inst["kind"] == "unknown":
        return False, inst.get("why", "")
    if inst["kind"] == "zip":
        if inst.get("changed"):
            return False, ("This SITREP was built from files that were never committed, so there is nothing to "
                           "update from. Download the current zip from github.com/%s." % repo)
        return True, ""
    if inst.get("branch") != branch:
        return False, ("This unit has %s checked out, not %s. Update it by hand: git switch %s, then git pull."
                       % (inst.get("branch") or "no branch", branch, branch))
    if inst.get("changed"):
        n = len(inst["changed"])
        return False, ("%d file%s SITREP came with %s been changed on this unit (%s%s). Update by hand, so nothing "
                       "of yours is lost: git stash, git pull, git stash pop."
                       % (n, "" if n == 1 else "s", "has" if n == 1 else "have", ", ".join(inst["changed"][:3]),
                          ", ..." if n > 3 else ""))
    return True, ""


class Updater:
    """The check, on a thread of its own, and the update, when asked."""

    def __init__(self, root, state, repo=REPO, branch=BRANCH, interval_s=6 * 3600, check=True,
                 getter=None, clock=None, git=None, attempt=None, clone_url=None, first_s=FIRST_CHECK_S):
        self.root, self.state = Path(root), Path(state)
        self.repo, self.branch = repo, branch
        self.interval_s = max(900, int(interval_s))
        self.enabled = bool(check)
        self.getter = getter or fetch.get
        self.clock = clock or time.time
        self.git = git or _git
        self.attempt = attempt or _try
        self.clone_url = clone_url or CLONE_URL % repo
        self.first_s = first_s
        self.lock = threading.Lock()            # the answers below
        self.working = threading.Lock()         # one update at a time
        self.inst = installed(self.root, self.git)
        self.changes = []                       # newest first, up to SHOWN
        self.available = 0
        self.more = False                       # more than the list could count
        self.own = 0                            # commits here that main does not have
        self.latest = ""
        self.checked = None
        self.error = None
        self._validators = {}
        self._stop = threading.Event()
        self._thread = None

    # --- the check ---

    def start(self):
        if self.enabled and self._thread is None:
            self._thread = threading.Thread(target=self._run, name="update", daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._stop.set()

    def _run(self):
        wait = self.first_s
        while not self._stop.wait(wait):
            self.check()
            wait = self.interval_s

    def _json(self, url, validators=None):
        return json.loads(self.getter(url, headers={"Accept": "application/vnd.github+json"},
                                      validators=validators).decode("utf-8"))

    def check(self):
        """Ask GitHub once. Returns the status; a failure keeps the last
        answer and says why in "error"."""
        inst = installed(self.root, self.git)
        with self.lock:
            moved = inst["commit"] != self.inst["commit"]
            self.inst = inst
            if moved:
                self._validators = {}
        if not inst["commit"]:
            return self.status()
        try:
            try:
                commits = self._json(LIST_URL % (self.repo, self.branch), self._validators)
            except fetch.NotModified:
                with self.lock:
                    self.checked, self.error = self.clock(), None
                return self.status()
            if not isinstance(commits, list):
                raise ValueError("GitHub's answer is not a list of commits")
            newer = find(commits, inst["commit"])
            own, more = 0, False
            latest = str(commits[0].get("sha", ""))[:7] if commits else ""
            if newer is None:
                # Not among main's newest: a long way behind, or commits of its own.
                try:
                    cmp_ = self._json(COMPARE_URL % (self.repo, inst["commit"], self.branch))
                    count, own = int(cmp_.get("ahead_by") or 0), int(cmp_.get("behind_by") or 0)
                except fetch.FetchError as e:
                    if "HTTP 404" not in str(e):
                        raise
                    count, own = 0, -1          # a commit GitHub has never seen
                newer = summary(commits[:count])
                more = count > len(commits)
            else:
                count = len(newer)
        except (fetch.FetchError, ValueError, KeyError, TypeError) as e:
            with self.lock:
                first = self.error is None
                self.error = str(e)
            (log.warning if first else log.debug)("update check: %s", e)
            return self.status()
        with self.lock:
            was = self.available
            self.available, self.changes, self.more = count, newer[:SHOWN], more or count > SHOWN
            self.own, self.latest = own, latest
            self.checked, self.error = self.clock(), None
        if count and count != was:
            log.info("update: %s has %d change%s this unit does not (%s is here, %s is there)", self.branch, count,
                     "" if count == 1 else "s", inst["commit"][:7], latest)
        return self.status()

    # --- what the page shows ---

    def brief(self):
        """For every poll of the display: is there one, and how many."""
        with self.lock:
            return {"available": self.available} if self.enabled and self.available else None

    def status(self, may=False):
        """Everything the update window shows. may: this display may press
        Update now (settings.allow_from)."""
        fresh = installed(self.root, self.git)       # a file changed here since, another branch
        with self.lock:
            self.inst = fresh
            inst = dict(fresh)
            out = {
                "enabled": self.enabled, "kind": inst["kind"], "commit": inst["commit"][:7], "date": inst["date"],
                "subject": inst["subject"], "branch": self.branch, "repo": self.repo,
                "available": self.available, "more": self.more, "changes": list(self.changes),
                "latest": self.latest, "own": self.own, "checked": self.checked, "error": self.error,
                "now": self.clock(), "previous": self._previous()[:7], "may": bool(may),
            }
        ok, why = how(inst, self.repo, self.branch)
        if ok and out["own"]:
            ok, why = False, ("This unit runs a commit GitHub's %s does not have." % self.branch if out["own"] < 0 else
                              "This unit has %d change%s of its own that %s does not, so it cannot simply move "
                              "forward. Update by hand: git pull --rebase." % (out["own"], "" if out["own"] == 1 else "s",
                                                                              self.branch))
        out["can_update"], out["why"] = ok, why
        return out

    # --- the update ---

    def _memory(self):
        try:
            return json.loads((self.state / "update.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _previous(self):
        """The commit Go back returns to: the one the last update left,
        while this unit still runs what that update brought. Moved since by
        hand, it is nobody's to go back from."""
        m, here = self._memory(), self.inst["commit"]
        new = str(m.get("updated") or "")
        if m.get("kind") != self.inst["kind"] or not here or not new or not (here.startswith(new) or new.startswith(here)):
            return ""
        return str(m.get("previous") or "")

    def _remember(self, previous, now):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "update.json").write_text(json.dumps({
            "kind": self.inst["kind"], "previous": previous, "updated": now,
            "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.clock()))}, indent=2) + "\n", encoding="utf-8")

    def apply(self, who=""):
        """Take this unit to main's newest commit. Returns a line saying
        what was done; raises Refused with the reason when nothing was."""
        if not self.working.acquire(blocking=False):
            raise Refused("an update is already under way")
        try:
            inst = installed(self.root, self.git)
            ok, why = how(inst, self.repo, self.branch)
            if not ok:
                raise Refused(why)
            done = self._apply_git(inst) if inst["kind"] == "git" else self._apply_zip(inst)
            log.info("update: %s (asked from %s)", done, who or "?")
            with self.lock:
                self.inst = installed(self.root, self.git)
                self.available, self.changes, self.more, self._validators = 0, [], False, {}
            return done
        finally:
            self.working.release()

    def back(self, who=""):
        """Return to the commit the last update left. Raises Refused."""
        if not self.working.acquire(blocking=False):
            raise Refused("an update is already under way")
        try:
            inst = installed(self.root, self.git)
            prev = self._previous()
            if not prev:
                raise Refused("no earlier version is kept on this unit")
            if inst["kind"] == "git":
                ok, why = how(inst, self.repo, self.branch)
                if not ok:
                    raise Refused(why)
                code, said = self.git(self.root, "reset", "--keep", prev)
                if code != 0:
                    raise Refused("git could not go back to %s: %s" % (prev[:7], said))
            else:
                keep = self.state / "update-previous"
                if not keep.is_dir():
                    raise Refused("the earlier version's files are no longer in %s" % keep)
                _copy_over(keep, self.root, kept=("sitrep.toml", "state", "python", ".git"))
            # Forward again is Update now; there is nothing more to go back to.
            self._remember("", prev)
            done = "went back to %s from %s" % (prev[:7], inst["commit"][:7])
            log.info("update: %s (asked from %s)", done, who or "?")
            with self.lock:
                self.inst = installed(self.root, self.git)
                self._validators = {}
            return done
        finally:
            self.working.release()

    def _apply_git(self, inst):
        named = self.repo.lower() in (inst.get("origin") or "").lower().replace(".git", "")
        code, said = self.git(self.root, "fetch", "origin" if named else self.clone_url, self.branch)
        if code != 0:
            raise Refused("git could not fetch %s: %s" % (self.branch, said.splitlines()[-1] if said else "no answer"))
        code, new = self.git(self.root, "rev-parse", "FETCH_HEAD")
        if code != 0:
            raise Refused("git fetched nothing it can name: %s" % new)
        if new == inst["commit"]:
            raise Refused("this unit already runs %s's newest commit, %s" % (self.branch, new[:7]))
        if self.git(self.root, "merge-base", "--is-ancestor", "HEAD", new)[0] != 0:
            raise Refused("This unit has changes of its own that %s does not, so it cannot simply move forward. "
                          "Update by hand: git pull --rebase." % self.branch)
        code, said = self.git(self.root, "merge", "--ff-only", new)
        if code != 0:
            raise Refused("git could not move to %s: %s" % (new[:7], said.splitlines()[-1] if said else "no answer"))
        ok, said = self.attempt(self.root)
        if not ok:
            self.git(self.root, "reset", "--keep", inst["commit"])
            raise Refused("The new SITREP (%s) does not start on this unit (%s), so this unit stays on %s."
                          % (new[:7], said or "no reason given", inst["commit"][:7]))
        self._remember(inst["commit"], new)
        return "updated from %s to %s" % (inst["commit"][:7], new[:7])

    def _apply_zip(self, inst):
        commits = self._json(LIST_URL % (self.repo, self.branch))
        if not commits:
            raise Refused("GitHub names no commit on %s" % self.branch)
        new, head = str(commits[0]["sha"]), commits[0].get("commit") or {}
        if new.startswith(inst["commit"]):
            raise Refused("this unit already runs %s's newest commit, %s" % (self.branch, new[:7]))
        try:
            raw = self.getter(ARCHIVE_URL % (self.repo, new), timeout=120.0, max_bytes=ARCHIVE_MAX)
        except fetch.FetchError as e:
            raise Refused("could not fetch the new SITREP: %s" % e) from None
        fresh, keep = self.state / "update-new", self.state / "update-previous"
        shutil.rmtree(fresh, ignore_errors=True)
        try:
            names = _unpack(raw, fresh)
            # The Python it will run under is beside the old program, not in the archive.
            py = self.root / "python" / "python.exe"
            ok, said = self.attempt(fresh, python=str(py) if py.exists() else None)
            if not ok:
                raise Refused("The new SITREP (%s) does not start on this unit (%s), so this unit stays on %s."
                              % (new[:7], said or "no reason given", inst["commit"][:7]))
            shutil.rmtree(keep, ignore_errors=True)
            for name in names + ["BUILD.json"]:
                src = self.root / name
                if src.is_file():
                    (keep / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, keep / name)
            _copy_over(fresh, self.root)
            try:
                build = json.loads((self.root / "BUILD.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                build = {"kind": "portable-windows"}
            build.update(commit=new[:7], subject=_first_line(head.get("message")),
                         date=str((head.get("committer") or {}).get("date") or "")[:10],
                         updated=time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(self.clock())))
            (self.root / "BUILD.json").write_text(json.dumps(build, indent=2) + "\n", encoding="utf-8")
        except (OSError, zipfile.BadZipFile) as e:
            raise Refused("could not unpack the new SITREP: %s" % e) from None
        finally:
            shutil.rmtree(fresh, ignore_errors=True)
        self._remember(inst["commit"], new[:7])
        return "updated from %s to %s" % (inst["commit"][:7], new[:7])


def _unpack(raw, dest):
    """GitHub's archive of a commit, a zip with one folder at its top,
    unpacked into dest without that folder: the names of its files. A name
    that would land outside dest is refused."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    names = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            parts = Path(info.filename.replace("\\", "/")).parts[1:]
            if not parts or parts[0] in KEPT:
                continue
            if any(p == ".." or ":" in p for p in parts):
                raise zipfile.BadZipFile("a name in the archive cannot be used: %r" % info.filename)
            out = dest.joinpath(*parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, out.open("wb") as f:
                shutil.copyfileobj(src, f)
            names.append("/".join(parts))
    if "sitrep.py" not in names:
        raise zipfile.BadZipFile("the archive is not SITREP: it has no sitrep.py")
    return names


def _copy_over(src, dest, kept=KEPT):
    """Every file under src, over the same name under dest; nothing in
    dest is removed, and nothing in kept, at its top, is written."""
    src, dest = Path(src), Path(dest)
    for f in sorted(src.rglob("*")):
        rel = f.relative_to(src)
        if f.is_file() and rel.parts[0] not in kept:
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest / rel)
