"""The suite's installers: suite/setup.sh, install-raven.sh, install-op25.sh.

Scott, 2026-12-12: "embed additional installation scripts so that all the
dependencies (RAVEN, OP25, etc) are offered on each unit setting up one of
the programs from the suite. The OP25 should give the option to use
Boatbod's fork, or this one." Proves, with no network, no root and nothing
of this machine's touched - a home folder of its own, stand-ins for apt,
dpkg, sudo, systemctl and loginctl that only write down what they were
asked, and local git repositories for RAVEN, Switchboard and boatbod's
OP25:

- RAVEN: the packages missing are installed, RAVEN is cloned, its doctor
  runs, and it is offered a boot service and a menu icon. Run again,
  nothing is installed twice and the checkout is brought up to date.
- A private repository the unit cannot read says how to sign in, and
  stops; git never asks for a password.
- With no keyboard and no --yes, nothing is installed. A dry run says
  every step and does none.
- OP25 from boatbod: his master, built with his install.sh, and nothing of
  the suite's added.
- OP25 from the suite: boatbod's at Switchboard's commit, its patch,
  its programs (not its tests) and its services made this user's. It is
  not started while the Icecast password is the placeholder; once the
  operator has set it, it is, with the unit's armer.json kept and no
  second build.
- A checkout with changes of its own is left as it is.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _check import check, finish

ROOT = Path(__file__).resolve().parent.parent
SUITE = ROOT / "suite"

if os.name == "nt" or not shutil.which("bash") or not shutil.which("git"):
    print("skipped: the suite's installers are bash scripts for Debian and Raspberry Pi OS; "
          "this machine has no bash or no git")
    finish()
    sys.exit(0)

TMP = Path(tempfile.mkdtemp())
LOG = TMP / "calls.log"
INSTALLED = TMP / "installed.txt"
INSTALLED.write_text("git\n")
REPOS = TMP / "repos"
BIN = TMP / "bin"
BIN.mkdir()

STUBS = {
    # sudo writes itself down and hands apt-get to its stand-in; nothing
    # else it is given runs, so /etc is never touched.
    "sudo": 'echo "sudo $*" >> "$STUB_LOG"\n[ "$1" = apt-get ] && exec apt-get "${@:2}"\nexit 0\n',
    "apt-get": 'echo "apt-get $*" >> "$STUB_LOG"\nfor p in "$@"; do case "$p" in -*|install) ;; *) echo "$p" >> "$STUB_INSTALLED" ;; esac; done\n',
    "dpkg": '[ "$1" = -s ] && grep -qx "$2" "$STUB_INSTALLED"\n',
    # systemctl remembers what it enabled, and says so when asked.
    "systemctl": ('echo "systemctl $*" >> "$STUB_LOG"\n'
                  'case "$*" in *"enable --now "*) echo "${@: -1}" >> "$STUB_INSTALLED.enabled" ;;\n'
                  '  *is-enabled*) grep -qx "${@: -1}" "$STUB_INSTALLED.enabled" 2>/dev/null; exit ;; esac\n'),
    "loginctl": 'echo "loginctl $*" >> "$STUB_LOG"\n[ "$1" = show-user ] && echo Linger=no\nexit 0\n',
}
for name, body in STUBS.items():
    p = BIN / name
    p.write_text("#!/bin/bash\n" + body)
    p.chmod(0o755)

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(cwd, *args):
    out = subprocess.run(["git", *args], cwd=cwd, env={**os.environ, **GIT_ENV},
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def repo(name, files):
    """A bare repository at REPOS/name holding files, one commit."""
    work = TMP / "work" / name
    for rel, text in files.items():
        p = work / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        if text.startswith("#!"):
            p.chmod(0o755)
    git(work, "init", "-q", "-b", "master")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "first")
    git(TMP, "clone", "-q", "--bare", str(work), str(REPOS / name))
    return work


# RAVEN: its doctor and --install only write down that they ran.
repo("RAVEN.git", {
    "raven.py": ("import os, sys\nopen(%r, 'a').write('raven ' + ' '.join(sys.argv[1:]) + '\\n')\n"
                 "if '--install' in sys.argv:\n"
                 "    d = os.path.expanduser('~/.config/systemd/user'); os.makedirs(d, exist_ok=True)\n"
                 "    open(os.path.join(d, 'raven.service'), 'w').write('[Service]\\n')\n") % str(LOG),
    "launch.sh": ('#!/bin/bash\necho "launch.sh $*" >> "$STUB_LOG"\n'
                  'mkdir -p ~/.local/share/applications && touch ~/.local/share/applications/raven.desktop\n'),
})

# boatbod's OP25: a first commit (Switchboard's base), then a later one.
APPS_REL = "op25/gr-op25_repeater/apps"
op25 = repo("op25.git", {
    APPS_REL + "/multi_rx.py": "# receiver\n",
    APPS_REL + "/op25.liq": "password = \"hackme\"\n",
    "install.sh": '#!/bin/bash\necho "install.sh $* in $(pwd)" >> "$STUB_LOG"\nmkdir -p build && touch build/CMakeCache.txt\n',
})
BASE = git(op25, "rev-parse", "HEAD")
(op25 / APPS_REL / "multi_rx.py").write_text("# receiver, newer\n")
git(op25, "commit", "-q", "-am", "newer")
git(op25, "push", "-q", str(REPOS / "op25.git"), "master")
NEWER = git(op25, "rev-parse", "HEAD")

# Switchboard: its patch is against BASE and puts the placeholder in op25.liq.
git(op25, "checkout", "-q", BASE)
(op25 / APPS_REL / "op25.liq").write_text("password = \"SET-ON-THE-UNIT\"\n")
PATCH = git(op25, "diff") + "\n"
git(op25, "checkout", "-q", "--", ".")
repo("Switchboard.git", {
    "op25/boatbod.patch": PATCH,
    "op25/boatbod.base.txt": BASE + "\n",
    "op25/armer.json": '{"icecastPass": "SET-ON-THE-UNIT"}\n',
    "op25/op25_meta.py": "# relay\n",
    "op25/test_op25_meta.py": "# a test\n",
    "systemd/user/op25-rx.service": "[Service]\nWorkingDirectory=/home/pi/op25/op25/gr-op25_repeater/apps\n",
    "systemd/user/op25.target": "[Unit]\n",
    "switchboard.py": "# switchboard\n",
})


def run(script, *args, home, base=None, stdin=subprocess.DEVNULL):
    env = {"PATH": "%s:%s" % (BIN, os.environ["PATH"]), "HOME": str(home),
           "STUB_LOG": str(LOG), "STUB_INSTALLED": str(INSTALLED),
           "SUITE_GIT_BASE": str(base or REPOS), "SUITE_BOATBOD_URL": str(REPOS / "op25.git"),
           "LANG": "C", **GIT_ENV}
    LOG.write_text("")
    out = subprocess.run(["bash", str(SUITE / script), *args], env=env, stdin=stdin,
                         capture_output=True, text=True, timeout=120)
    return out.returncode, out.stdout + out.stderr, LOG.read_text().splitlines()


# --- RAVEN ---

home = TMP / "home-raven"
home.mkdir()
code, said, calls = run("install-raven.sh", "--yes", home=home)
check("RAVEN: finishes", code, 0)
check("  installs the packages missing, through sudo and apt",
      [c for c in calls if c.startswith("apt-get")],
      ["apt-get install -y hackrf libhackrf0 python3-numpy python3-flask"])
check("  clones RAVEN into ~/RAVEN", (home / "RAVEN" / "raven.py").exists(), True)
check("  runs its doctor, then its boot service and menu icon",
      [c for c in calls if c.startswith(("raven", "launch.sh"))],
      ["raven --doctor", "raven --install", "launch.sh --install"])
check("  says where it answers", "http://localhost:7283/" in said, True)

code, said, calls = run("install-raven.sh", "--yes", "--rtl", home=home)
check("  run again: a boot service already there is kept, not written over",
      [c for c in calls if c.startswith(("raven --install", "launch.sh"))], [])
check("  and says so", "already starts at boot" in said, True)
check("run again with --rtl: only rtl-sdr is installed",
      [c for c in calls if c.startswith("apt-get")], ["apt-get install -y rtl-sdr"])
check("  the checkout is brought up to date, not cloned again", "git -C %s pull --ff-only" % (home / "RAVEN") in said, True)

INSTALLED.write_text("git\n")
home = TMP / "home-private"
home.mkdir()
code, said, calls = run("install-raven.sh", "--yes", home=home, base=TMP / "nowhere")
check("a repository the unit cannot read: stops", code, 1)
check("  says how to sign in", "gh auth login" in said and "gh auth setup-git" in said, True)
check("  clones nothing", (home / "RAVEN").exists(), False)

code, said, calls = run("install-raven.sh", home=home)
check("no keyboard and no --yes: stops", code, 1)
check("  installs nothing", calls, [])
check("  says why", "no keyboard here" in said, True)

INSTALLED.write_text("git\n")
code, said, calls = run("install-raven.sh", "--dry-run", home=home)
check("a dry run: finishes", code, 0)
check("  says each step", all(s in said for s in ("+  sudo apt-get install -y hackrf", "+  git clone",
                                                     "--doctor", "--install")), True)
check("  does none of them", (calls, (home / "RAVEN").exists()), ([], False))

# --- OP25 from boatbod ---

INSTALLED.write_text("git\n")
home = TMP / "home-boatbod"
home.mkdir()
code, said, calls = run("install-op25.sh", "--source", "boatbod", "--yes", home=home)
check("OP25, boatbod's: finishes", code, 0)
check("  his master", git(home / "op25", "rev-parse", "HEAD"), NEWER)
check("  built with his install.sh", [c for c in calls if c.startswith("install.sh")],
      ["install.sh -f in %s" % (home / "op25")])
check("  nothing of the suite's: no Switchboard, no services",
      ((home / "Switchboard").exists(), (home / ".config").exists()), (False, False))
check("  says the reboot the build needs", "Restart the unit once" in said, True)
code, said, calls = run("install-op25.sh", "--source", "boatbod", "--yes", home=home)
check("  run again: not built a second time", [c for c in calls if c.startswith("install.sh")], [])

# --- OP25, the suite's ---

home = TMP / "home-kc9sp"
home.mkdir()
apps = home / "op25" / APPS_REL
code, said, calls = run("install-op25.sh", "--source", "kc9sp", "--yes", home=home)
check("OP25, the suite's: finishes", code, 0)
check("  icecast2, ffmpeg and PulseAudio's pieces installed", [c for c in calls if c.startswith("apt-get")],
      ["apt-get install -y icecast2 ffmpeg pulseaudio-utils libpulse0"])
check("  boatbod's at Switchboard's commit", git(home / "op25", "rev-parse", "HEAD"), BASE)
check("  with its patch", (apps / "op25.liq").read_text(), "password = \"SET-ON-THE-UNIT\"\n")
check("  its programs beside OP25's, not its tests nor the patch",
      sorted(p.name for p in apps.iterdir()),
      ["armer.json", "multi_rx.py", "op25.liq", "op25_meta.py"])
units = home / ".config" / "systemd" / "user"
check("  its services, made this user's",
      (units / "op25-rx.service").read_text(),
      "[Service]\nWorkingDirectory=%s/op25/op25/gr-op25_repeater/apps\n" % home)
check("  built", [c for c in calls if c.startswith("install.sh")], ["install.sh -f in %s" % (home / "op25")])
check("  not started while the password is the placeholder",
      [c for c in calls if "enable" in c], [])
check("  says where the password goes", "/etc/icecast2/icecast.xml" in said and "SET-ON-THE-UNIT" in said, True)
check("  the archive left out unless asked", any("/etc/systemd/system" in c for c in calls), False)

(apps / "armer.json").write_text('{"icecastPass": "set"}\n')
(apps / "op25.liq").write_text((apps / "op25.liq").read_text().replace("SET-ON-THE-UNIT", "set"))
code, said, calls = run("install-op25.sh", "--source", "kc9sp", "--yes", home=home)
check("once set, run again: finishes", code, 0)
check("  the unit's armer.json kept", (apps / "armer.json").read_text(), '{"icecastPass": "set"}\n')
check("  OP25 started, now and at boot", "systemctl --user enable --now op25.target" in calls, True)
check("  and let run with no one logged in", any(c.startswith("sudo loginctl enable-linger") for c in calls), True)
check("  not built a second time", [c for c in calls if c.startswith("install.sh")], [])
code, said, calls = run("install-op25.sh", "--source", "kc9sp", "--yes", home=home)
check("  run once more: OP25 already starts at boot, not enabled again",
      ("starts at boot already" in said, [c for c in calls if "enable --now" in c]), (True, []))
check("  the services, Switchboard's already, not touched",
      ("are Switchboard's already" in said, sorted(p.name for p in units.iterdir())),
      (True, ["op25-rx.service", "op25.target"]))
check("  the programs, Switchboard's already, not copied again",
      "has Switchboard's programs already" in said, True)
(units / "op25-rx.service").write_text("[Service]\n# the unit's own edit\n")
(apps / "op25_meta.py").write_text("# the unit's own edit\n")
code, said, calls = run("install-op25.sh", "--source", "kc9sp", "--yes", home=home)
check("a service and a program the unit changed: put back to Switchboard's",
      ((units / "op25-rx.service").read_text().endswith("gr-op25_repeater/apps\n"),
       (apps / "op25_meta.py").read_text()), (True, "# relay\n"))
check("  the unit's own kept beside them",
      ((units / "op25-rx.service.bak-suite").read_text(), (apps / "op25_meta.py.bak-suite").read_text()),
      ("[Service]\n# the unit's own edit\n", "# the unit's own edit\n"))

# A dry run on a unit that is the suite's already (the OP25 Pi, 2026-12-13,
# where an unread base commit made it look foreign).
code, said, calls = run("install-op25.sh", "--source", "kc9sp", "--dry-run", home=home)
READS = ("is-enabled", "is-active", "show-user")
check("a dry run on a unit already the suite's: finishes, sees it patched, changes nothing",
      (code, "at Switchboard's commit with its patch" in said, [c for c in calls if not any(r in c for r in READS)]),
      (0, True, []))

home = TMP / "home-changed"
home.mkdir()
git(TMP, "clone", "-q", str(REPOS / "op25.git"), str(home / "op25"))
(home / "op25" / APPS_REL / "multi_rx.py").write_text("# the operator's own change\n")
code, said, calls = run("install-op25.sh", "--source", "kc9sp", "--yes", home=home)
check("a checkout with changes of its own: stops", code, 1)
check("  and is left as it is", (home / "op25" / APPS_REL / "multi_rx.py").read_text(), "# the operator's own change\n")
code, said, calls = run("install-op25.sh", "--source", "boatbod", "--yes", home=home)
check("  boatbod's too leaves it, and says how to go back", "checkout -- ." in said, True)
check("  still as it was", (home / "op25" / APPS_REL / "multi_rx.py").read_text(), "# the operator's own change\n")

code, said, calls = run("install-op25.sh", "--source", "boatbod", "--dry-run", home=home)
check("  a dry run sees the changes too", "has changes of its own" in said, True)

home = TMP / "home-dry-op25"
home.mkdir()
code, said, calls = run("install-op25.sh", "--source", "kc9sp", "--dry-run", home=home)
check("a dry run of the suite's OP25: finishes, runs nothing", (code, calls, sorted(home.iterdir())), (0, [], []))
check("  names the copies it would make", ("cp -p each of" in said, "with /home/pi/ made" in said), (True, True))
check("  and says OP25 would wait for the password, not start",
      ("SET-ON-THE-UNIT" in said, "enable --now" in said), (True, False))

code, said, calls = run("install-op25.sh", home=home)
check("no source given: refused", code, 2)
code, said, calls = run("install-op25.sh", "--source", "other", home=home)
check("an unknown source: refused", code, 2)

# --- setup.sh ---

home = TMP / "home-setup"
home.mkdir()
code, said, calls = run("setup.sh", home=home)
check("setup.sh with nothing chosen and no keyboard: says what is here, adds nothing",
      (code, "RAVEN is not here" in said, "OP25 is not here" in said, calls), (0, True, True, []))
check("  and how to choose", "--op25 boatbod|kc9sp" in said, True)
code, said, calls = run("setup.sh", "--raven", "--op25", "kc9sp", "--dry-run", home=home)
check("setup.sh --raven --op25 kc9sp --dry-run: both, steps only",
      (code, "RAVEN - the suite's receiver" in said, "boatbod's with Switchboard" in said, calls,
       sorted(p.name for p in home.iterdir())), (0, True, True, [], []))
code, said, calls = run("setup.sh", "--op25", "sideways", home=home)
check("setup.sh: an unknown OP25 refused", code, 2)

# --- shipped the same in both programs ---

for f in ("lib.sh", "setup.sh", "install-raven.sh", "install-op25.sh"):
    check("suite/%s is there" % f, (SUITE / f).is_file(), True)
for f in ("setup.sh", "install-raven.sh", "install-op25.sh"):
    check("suite/%s can be run" % f, os.access(SUITE / f, os.X_OK), True)
check("the suite's scripts keep Unix line ends", any(b"\r\n" in (SUITE / f).read_bytes() for f in
                                                     ("lib.sh", "setup.sh", "install-raven.sh", "install-op25.sh")), False)

shutil.rmtree(TMP, ignore_errors=True)
finish()
