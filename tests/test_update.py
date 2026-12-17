"""Knowing when there is a newer SITREP, and taking it (sitrep/update.py).

Scott, 2026-12-16: "we need to embed an update utility so if someone
other than myself is using this, it knows when an update is available."
An update is any commit on main this unit does not have; a unit says so
and offers Update now.

Proves, with made-up answers in place of GitHub and scratch repositories
in place of this one, so nothing of the machine's is touched and no
network is used:

- What a unit runs: the commit checked out (a git checkout), the one in
  BUILD.json (the Windows zip), or that it cannot tell.
- The check: this unit's commit found among main's newest gives the
  changes above it, newest first, each by its first line; at the top it is
  up to date. Not among them, GitHub is asked to compare: a long way
  behind, changes of its own, or a commit GitHub has never seen. A check
  that fails keeps the last answer and says why. Switched off, it asks
  nothing.
- Update now on a checkout: a fast-forward to main's newest, the old
  commit remembered, and Go back returns to it. Refused, untouched, with a
  reason an operator can act on: a file SITREP came with changed here,
  another branch checked out, commits of its own, already current. A new
  SITREP that cannot start is taken back out.
- Update now on the zip: the archive's files over the program's, the old
  ones kept, BUILD.json naming the new commit, sitrep.toml and python/
  untouched; an archive that is not SITREP, or reaches outside its folder,
  changes nothing; Go back puts the old files back.
- The server: every display may ask what there is; only one that may
  change settings may check, update or go back; another site may do
  nothing; an update asks SITREP to start again.
- The page (when Chromium is here): the bar's button says how many
  changes, its window lists them, and Update now updates.
"""

import io
import json
import shutil
import socket
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from _check import check, finish

from sitrep import config, fetch, server, settings, update
from sitrep.events import Store

HERE = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp(prefix="sitrep-update-"))
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "HOME": str(tmp), "PATH": __import__("os").environ["PATH"]}


def git(where, *args):
    r = subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, env=GIT_ENV)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()


def commit(where, subject, name="sitrep.py", text=None):
    (Path(where) / name).write_text(text if text is not None else "import sys\n# %s\nsys.exit(0)\n" % subject)
    git(where, "add", "-A")
    git(where, "commit", "-q", "-m", subject + "\n\nMore about it, never shown.")
    return git(where, "rev-parse", "HEAD")


def listing(shas, subjects=None):
    """GitHub's answer for main's commits, newest first."""
    return [{"sha": s, "commit": {"message": (subjects or {}).get(s, "Change %s.\n\nBody." % s[:4]),
                                  "committer": {"date": "2026-12-%02dT10:00:00Z" % (16 - i)}}}
            for i, s in enumerate(shas)]


class GitHub:
    """A made-up GitHub: main's commits, the compare, the archive."""

    def __init__(self, commits=(), compare=None, archive=None, down=None):
        self.commits, self.compare, self.archive, self.down, self.asked = list(commits), compare, archive, down, []

    def __call__(self, url, headers=None, timeout=30.0, max_bytes=None, validators=None):
        self.asked.append(url)
        if self.down:
            raise fetch.FetchError(self.down)
        if "/compare/" in url:
            if self.compare is None:
                raise fetch.FetchError("HTTP 404 from %s" % url)
            return json.dumps(self.compare).encode()
        if "/archive/" in url:
            return self.archive
        return json.dumps(self.commits).encode()


# --- what a unit runs ---
plain = tmp / "plain"
plain.mkdir()
check("neither a checkout nor the zip: it cannot tell, and says why",
      (update.installed(plain)["kind"], "does not know" in update.installed(plain)["why"]), ("unknown", True))
zipped = tmp / "zipped"
zipped.mkdir()
(zipped / "BUILD.json").write_text(json.dumps({"commit": "abc1234", "date": "2026-12-13", "subject": "Built."}))
check("the zip: the commit BUILD.json names",
      [update.installed(zipped)[k] for k in ("kind", "commit", "date")], ["zip", "abc1234", "2026-12-13"])

origin = tmp / "origin"
origin.mkdir()
git(origin, "init", "-q", "-b", "main")
c1 = commit(origin, "The first.")
unit = tmp / "unit"
git(tmp, "clone", "-q", str(origin), str(unit))
inst = update.installed(unit)
check("a checkout: the commit checked out, its branch, nothing changed",
      [inst["kind"], inst["commit"], inst["branch"], inst["changed"], inst["subject"]],
      ["git", c1, "main", [], "The first."])

# --- the check ---
c2 = commit(origin, "The second: a thing is fixed.")
c3 = commit(origin, "The third: a thing is added.")
state = tmp / "state"
hub = GitHub(listing([c3, c2, c1], {c3: "The third: a thing is added.\n\nBody.", c2: "The second: a thing is fixed."}))
up = update.Updater(unit, state, getter=hub, clock=lambda: 1000.0, attempt=lambda root, python=None: (True, ""),
                    clone_url=str(origin))
check("before any check: nothing to show on the bar", up.brief(), None)
st = up.check()
check("main has two changes this unit does not: counted, newest first, each by its first line",
      (st["available"], [c["subject"] for c in st["changes"]], st["changes"][0]["date"], st["latest"]),
      (2, ["The third: a thing is added.", "The second: a thing is fixed."], "2026-12-16", c3[:7]))
check("  the bar is told how many", up.brief(), {"available": 2})
check("  it can be taken, and one request was enough", (st["can_update"], len(hub.asked)), (True, 1))
check("  the request names main's commits and nothing else", hub.asked[0],
      "https://api.github.com/repos/skpeterson2000/SITREP/commits?sha=main&per_page=100")
hub.down = "cannot reach api.github.com: no route"
st = up.check()
check("a check that fails keeps the last answer and says why",
      (st["available"], st["error"]), (2, "cannot reach api.github.com: no route"))
hub.down = None

top = update.Updater(unit, state, getter=GitHub(listing([c1])), clock=lambda: 1000.0)
st = top.check()
check("this unit's commit at the top: up to date, nothing on the bar", (st["available"], top.brief(), st["checked"]),
      (0, None, 1000.0))
far = update.Updater(unit, state, getter=GitHub(listing(["%040x" % i for i in range(100, 0, -1)]),
                                               compare={"ahead_by": 140, "behind_by": 0}), clock=lambda: 1.0)
st = far.check()
check("a long way behind (not among main's newest 100): GitHub's count, the newest listed, more said",
      (st["available"], st["more"], len(st["changes"]), st["can_update"]), (140, True, update.SHOWN, True))
own = update.Updater(unit, state, getter=GitHub(listing([c3, c2]), compare={"ahead_by": 2, "behind_by": 1}),
                     clock=lambda: 1.0)
st = own.check()
check("changes of its own that main does not have: told, and not offered a one-press update",
      (st["available"], st["own"], st["can_update"], "git pull --rebase" in st["why"]), (2, 1, False, True))
never = update.Updater(unit, state, getter=GitHub(listing([c3, c2])), clock=lambda: 1.0)
st = never.check()
check("a commit GitHub has never seen: no update claimed", (st["available"], never.brief(), st["own"]), (0, None, -1))
off = update.Updater(unit, state, check=False, getter=hub)
off.start()
check("switched off: no thread, and the bar is told nothing", (off._thread, off.brief()), (None, None))

# --- Update now, on a checkout ---
(unit / "sitrep.toml").write_text("# the operator's own\n")     # not SITREP's: never in the way
done = up.apply("test")
check("Update now: fast-forwarded to main's newest, and said", (git(unit, "rev-parse", "HEAD"), done),
      (c3, "updated from %s to %s" % (c1[:7], c3[:7])))
check("  the operator's own file is where it was", (unit / "sitrep.toml").read_text(), "# the operator's own\n")
check("  nothing left to take, and the old commit remembered",
      (up.brief(), up.status()["previous"], json.loads((state / "update.json").read_text())["previous"]),
      (None, c1[:7], c1))
try:
    up.apply("test")
    said = ""
except update.Refused as e:
    said = str(e)
check("  again: refused, already current", "already runs" in said, True)
done = up.back("test")
check("Go back: at the old commit again, with nothing further back to go to (forward is Update now)",
      (git(unit, "rev-parse", "HEAD"), done, up.status()["previous"]),
      (c1, "went back to %s from %s" % (c1[:7], c3[:7]), ""))
up.apply("test")
git(unit, "reset", "-q", "--hard", c2)
check("  a unit moved by hand since its update is offered no Go back", up.status()["previous"], "")
git(unit, "reset", "-q", "--hard", c1)


def refused(u, what="apply"):
    try:
        getattr(u, what)("test")
    except update.Refused as e:
        return str(e)
    return None


(unit / "sitrep.py").write_text("# changed here\n")
why = refused(up)
check("a file SITREP came with, changed on this unit: refused, with what to do, nothing moved",
      ("1 file SITREP came with has been changed" in why and "git stash" in why, git(unit, "rev-parse", "HEAD")),
      (True, c1))
check("  and the window says so before it is pressed", up.status(True)["can_update"], False)
git(unit, "checkout", "-q", "--", "sitrep.py")
git(unit, "switch", "-q", "-c", "mine")
why = refused(up)
check("another branch checked out: refused, with what to do", "has mine checked out, not main" in why, True)
git(unit, "switch", "-q", "main")
mine = commit(unit, "The operator's own change.", name="own.txt", text="x\n")
why = refused(up)
check("commits of its own: refused, nothing moved",
      ("changes of its own" in why, git(unit, "rev-parse", "HEAD")), (True, mine))
git(unit, "reset", "-q", "--hard", c1)
broken = update.Updater(unit, state, getter=hub, attempt=lambda root, python=None: (False, "SyntaxError: bad"),
                        clone_url=str(origin))
why = refused(broken)
check("a new SITREP that does not start: taken back out, and the reason given",
      ("does not start on this unit (SyntaxError: bad)" in why, git(unit, "rev-parse", "HEAD")), (True, c1))
ok, said = update._try(unit)
check("the trial run is the program itself, with --help", ok, True)
(unit / "sitrep.py").write_text("raise SystemExit('cannot import')\n")
ok, said = update._try(unit)
check("  and one that fails says its last line", (ok, said), (False, "cannot import"))
git(unit, "checkout", "-q", "--", "sitrep.py")

# --- Update now, on the zip ---


def archive(files, top="SITREP-" + "f" * 40):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        for name, text in files.items():
            z.writestr((top + "/" if top else "") + name, text)
    return raw.getvalue()


win = tmp / "win"
(win / "sitrep").mkdir(parents=True)
(win / "python").mkdir()
(win / "python" / "keep.txt").write_text("the bundled Python")
(win / "sitrep.py").write_text("old program\n")
(win / "sitrep" / "old.py").write_text("old module\n")
(win / "sitrep.toml").write_text("# the operator's settings\n")
(win / "BUILD.json").write_text(json.dumps({"commit": c1[:7], "date": "2026-12-13", "python": "3.12.10",
                                           "kind": "portable-windows"}))
wstate = win / "state"
new = {"sitrep.py": "new program\n", "sitrep/old.py": "new module\n", "sitrep/added.py": "added\n",
       "sitrep.toml": "# never from an archive\n", "python/keep.txt": "never from an archive"}
whub = GitHub(listing([c3, c2, c1]), archive=archive(new))
wup = update.Updater(win, wstate, getter=whub, clock=lambda: 1797400000.0, attempt=lambda root, python=None: (True, ""))
check("the zip, two changes behind: counted the same way", wup.check()["available"], 2)
done = wup.apply("test")
build = json.loads((win / "BUILD.json").read_text())
check("Update now on the zip: the archive of main's newest commit is fetched",
      whub.asked[-1], "https://github.com/skpeterson2000/SITREP/archive/%s.zip" % c3)
check("  the program's files are the new ones, a new file added",
      [(win / n).read_text() for n in ("sitrep.py", "sitrep/old.py", "sitrep/added.py")],
      ["new program\n", "new module\n", "added\n"])
check("  the settings and the bundled Python are not touched, whatever the archive holds",
      ((win / "sitrep.toml").read_text(), (win / "python" / "keep.txt").read_text()),
      ("# the operator's settings\n", "the bundled Python"))
check("  BUILD.json names the new commit and keeps what it knew",
      (build["commit"], build["python"], build["date"], done), (c3[:7], "3.12.10", "2026-12-16",
                                                                "updated from %s to %s" % (c1[:7], c3[:7])))
check("  the old files are kept", (wstate / "update-previous" / "sitrep.py").read_text(), "old program\n")
done = wup.back("test")
check("Go back on the zip: the old files and the old commit again",
      ((win / "sitrep.py").read_text(), json.loads((win / "BUILD.json").read_text())["commit"], wup.status()["previous"]),
      ("old program\n", c1[:7], ""))
for label, bad in (("is not SITREP", archive({"readme.txt": "hello"})),
                   ("reaches outside its folder", archive({"sitrep.py": "x", "../../evil.py": "x"})),
                   ("is not a zip", b"<html>rate limited</html>")):
    wbad = update.Updater(win, wstate, getter=GitHub(listing([c3, c1]), archive=bad),
                          attempt=lambda root, python=None: (True, ""))
    why = refused(wbad)
    check("an archive that %s: refused, nothing changed" % label,
          ("could not unpack" in (why or ""), (win / "sitrep.py").read_text(), (tmp / "evil.py").exists()),
          (True, "old program\n", False))
wbroke = update.Updater(win, wstate, getter=whub, attempt=lambda root, python=None: (False, "ImportError: x"))
why = refused(wbroke)
check("a new SITREP that does not start, on the zip: nothing changed",
      ("does not start" in why, (win / "sitrep.py").read_text()), (True, "old program\n"))

# --- the settings ---
check("by default a unit asks, of SITREP's own repository's main",
      config.parse({})["updates"], {"check": True, "interval_hours": 6, "repo": "skpeterson2000/SITREP",
                                    "branch": "main"})
for bad in ({"check": "yes"}, {"interval_hours": 0}, {"repo": "https://github.com/x/y"}, {"branch": ""}):
    try:
        config.parse({"updates": bad})
        got = "taken"
    except ValueError:
        got = "refused"
    check("a setting that cannot work is refused: %r" % bad, got, "refused")
check("the Settings dialog may switch the check, and never choose where the program comes from",
      ("updates.check" in settings.FIELDS, "updates.repo" in settings.FIELDS, "updates.branch" in settings.FIELDS),
      (True, False, False))
toml = tmp / "sitrep.toml"
ed = settings.Editor(toml, HERE / "sitrep.example.toml")
ed.save({"set": {"updates.check": False}}, "test")
check("  switched off there, the file says so", config.load(toml)["updates"]["check"], False)
old = tmp / "old.toml"
old.write_text("[display]\nunits = \"km\"\n")
settings.Editor(old, HERE / "sitrep.example.toml").save({"set": {"updates.check": False}}, "test")
check("  and in a sitrep.toml from before there was an [updates]", config.load(old)["updates"]["check"], False)

# --- the server ---


def free_port():
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def call(base, path, body=None, headers=None):
    req = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(),
                                 dict({"Content-Type": "application/json"} if body is not None else {}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def serve(updater, allow=None, editor=None, restart=False):
    cfg = config.load(None)
    if allow is not None:
        cfg["settings"]["allow_from"] = allow
    httpd = server.SitrepServer(("127.0.0.1", free_port()), Store(), [], cfg, updater=updater, editor=editor,
                                restart=restart)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_address[1]


up.check()
httpd, base = serve(None)
code, ans = call(base, "/api/update")
check("the demo (no updater): asks nothing, offers nothing", (code, ans["enabled"], ans["available"]), (200, False, 0))
check("  and the display's picture has no update", call(base, "/api/events")[1]["update"], None)
httpd.shutdown()
httpd.server_close()

httpd, base = serve(up, allow=[])
code, ans = call(base, "/api/update")
check("a display that may not change settings: sees what there is, and may not take it",
      (code, ans["available"], ans["may"], ans["commit"]), (200, 2, False, c1[:7]))
check("  its picture says how many, for the bar", call(base, "/api/events")[1]["update"], {"available": 2})
check("  Update now, Check again and Go back are refused there",
      [call(base, "/api/update", {"action": a})[0] for a in ("apply", "check", "back")], [403, 403, 403])
check("  and nothing moved", git(unit, "rev-parse", "HEAD"), c1)
httpd.shutdown()
httpd.server_close()

httpd, base = serve(up, restart=True)
check("another site's page may do nothing",
      call(base, "/api/update", {"action": "apply"}, {"Origin": "http://elsewhere.example"})[0], 403)
check("an action that is not one is a 400", call(base, "/api/update", {"action": "format"})[0], 400)
code, ans = call(base, "/api/update", {"action": "check"})
check("the unit's own screen: Check again asks GitHub and answers", (code, ans["available"], ans["may"]), (200, 2, True))
code, ans = call(base, "/api/update", {"action": "apply"})
check("  Update now updates, says what it did, and SITREP starts again",
      (code, ans.get("done"), ans.get("restarting"), ans["available"], git(unit, "rev-parse", "HEAD")),
      (200, "updated from %s to %s" % (c1[:7], c3[:7]), True, 0, c3))
threading.Event().wait(1.0)
check("  the server was asked to restart, and why, for the log: the update, not a save in Settings",
      (httpd.restart_requested, httpd.restart_why), (True, "updated from %s to %s" % (c1[:7], c3[:7])))
httpd.server_close()
httpd, base = serve(up)
code, ans = call(base, "/api/update", {"action": "apply"})
check("  pressed again: a 409 with the reason, and the window's facts", (code, "already runs" in ans["error"], ans["commit"]),
      (409, True, c3[:7]))
git(unit, "reset", "-q", "--hard", c1)
httpd.shutdown()
httpd.server_close()

# --- the page ---
import _browser  # noqa: E402

browser = _browser.available()
if not browser:
    print("skipped: no Chromium here, so the page's button and window are not looked at")
else:
    up.check()
    httpd, base = serve(up, editor=ed)
    LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 200));
  const btn = document.getElementById("open-update");
  for (let i = 0; i < 60 && btn.hidden; i++) await nap();
  const out = { bar: btn.hidden ? null : btn.textContent };
  btn.click();
  const d = document.getElementById("update");
  for (let i = 0; i < 40 && !d.open; i++) await nap();
  const shown = id => { const e = document.getElementById(id); return e.hidden ? null : e.textContent; };
  out.runs = shown("u-runs"); out.say = shown("u-say");
  out.list = [...document.querySelectorAll("#u-list .u-what")].map(e => e.textContent);
  out.buttons = ["u-check", "u-back", "u-apply"].filter(id => !document.getElementById(id).hidden);
  out.links = d.querySelectorAll("a").length;
  if (PRESS) {
    document.getElementById("u-apply").click();
    for (let i = 0; i < 100 && !/Updated from/.test(shown("u-status") || ""); i++) await nap();
    out.status = shown("u-status");
    out.after = ["u-check", "u-back", "u-apply"].filter(id => !document.getElementById(id).hidden);
    out.say2 = shown("u-say");
  }
  resolve(JSON.stringify(out));
})
"""
    seen = json.loads(_browser.evaluate(base + "/", LOOK.replace("PRESS", "false"), 1280, 800) or "{}")
    check("the page: the bar's button says how many changes", seen.get("bar"), "Update: 2 changes")
    check("  its window says what this unit runs and what main has",
          (seen.get("runs"), (seen.get("say") or "").startswith("main has 2 newer changes. Asked ")),
          ("This unit runs %s of %s: The first." % (c1[:7], update.installed(unit)["date"]),
           True))
    check("  and lists them, newest first, with no link out of the kiosk",
          (seen.get("list"), seen.get("links")), (["The third: a thing is added.", "The second: a thing is fixed."], 0))
    check("  at the unit's own screen: Check again and Update now", seen.get("buttons"), ["u-check", "u-apply"])
    seen = json.loads(_browser.evaluate(base + "/", LOOK.replace("PRESS", "true"), 1280, 800) or "{}")
    check("  Update now: says what was done, and the unit has moved",
          (seen.get("status"), git(unit, "rev-parse", "HEAD")),
          ("Updated from %s to %s. It takes effect when SITREP next starts." % (c1[:7], c3[:7]), c3))
    check("  after it: up to date, and Go back is offered",
          ((seen.get("say2") or "").startswith("This unit is up to date with main."), seen.get("after")), (True, ["u-check", "u-back"]))
    httpd.shutdown()
    httpd.server_close()

shutil.rmtree(tmp, ignore_errors=True)
finish()
