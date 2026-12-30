"""The suite's installers: suite/setup.sh, install-songbird.sh, install-op25.sh.

Scott, 2026-12-12: "embed additional installation scripts so that all the
dependencies (RAVEN, OP25, etc) are offered on each unit setting up one of
the programs from the suite. The OP25 should give the option to use
Boatbod's fork, or this one." Proves, with no network, no root and nothing
of this machine's touched - a home folder of its own, stand-ins for apt,
dpkg, sudo, systemctl and loginctl that only write down what they were
asked, and local git repositories for SongBird, Switchboard and boatbod's
OP25:

- SongBird: the packages missing are installed, SongBird is cloned, its doctor
  runs, and it is offered a boot service and a menu icon. Run again,
  nothing is installed twice and the checkout is brought up to date.
- A unit that has it as RAVEN, its name until 2026-12-30 (~/RAVEN, run
  by raven.service): on one yes the folder moves to ~/SongBird with what
  it had saved, follows the repository's new name, is brought up to date,
  and songbird.py --install takes over from raven.service. Updating
  ~/RAVEN where it stood would take raven.py out from under its service.
  The new version is fetched before anything moves, so with no network
  the unit is left as it was; so is one whose ~/RAVEN has changes of its
  own. A dry run says each of those steps and does none.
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
    # What is piped to tee or debconf-set-selections is kept, to be read.
    "sudo": ('echo "sudo $*" >> "$STUB_LOG"\n'
             'while [[ "$1" == *=* ]]; do shift; done\n'
             '[ "$1" = apt-get ] && exec apt-get "${@:2}"\n'
             'case "$1" in tee|debconf-set-selections) cat >> "$STUB_LOG.in" ;; esac\n'
             'exit 0\n'),
    # A .deb installed is remembered with its version, for dpkg-query.
    "apt-get": ('echo "apt-get $*" >> "$STUB_LOG"\n'
                'for p in "$@"; do case "$p" in -*|install|Dpkg::*) ;;\n'
                '  *.deb) b=$(basename "$p" .deb); echo "${b%%_*}" >> "$STUB_INSTALLED";'
                ' v=${b#*_}; echo "${b%%_*} ${v%%_*}" >> "$STUB_INSTALLED.versions" ;;\n'
                '  *) echo "$p" >> "$STUB_INSTALLED" ;; esac; done\n'),
    "dpkg": ('[ "$1" = --print-architecture ] && { echo arm64; exit 0; }\n'
             '[ "$1" = -s ] && grep -qx "$2" "$STUB_INSTALLED"\n'),
    "dpkg-query": 'v=$(grep "^${@: -1} " "$STUB_INSTALLED.versions" 2>/dev/null | tail -1 | cut -d" " -f2)\n[ -n "$v" ] && printf %s "$v"\n',
    # bookworm's name for SoapySDR's RTL-SDR module, and not the other.
    "apt-cache": '[ "$1" = show ] && [ "$2" = soapysdr0.8-module-rtlsdr ]\n',
    "dpkg-buildpackage": ('echo "dpkg-buildpackage $* in $(pwd)" >> "$STUB_LOG"\n'
                          'v=$(git describe --tags); touch "../dump978-fa_${v#v}_arm64.deb"\n'),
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


# SongBird: its doctor and --install only write down that they ran.
repo("SongBird.git", {
    "songbird.py": ("import os, sys\nopen(%r, 'a').write('songbird ' + ' '.join(sys.argv[1:]) + '\\n')\n"
                 "if '--install' in sys.argv:\n"
                 "    d = os.path.expanduser('~/.config/systemd/user'); os.makedirs(d, exist_ok=True)\n"
                 "    open(os.path.join(d, 'songbird.service'), 'w').write('[Service]\\n')\n") % str(LOG),
    "launch.sh": ('#!/bin/bash\necho "launch.sh $*" >> "$STUB_LOG"\n'
                  'mkdir -p ~/.local/share/applications && touch ~/.local/share/applications/songbird.desktop\n'),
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


# dump978's source, at a release tag.
d978 = repo("dump978.git", {"Makefile": "all:\n", "debian/control": "Source: dump978-fa\n"})
git(d978, "tag", "v11.1")
git(d978, "push", "-q", "--tags", str(REPOS / "dump978.git"))

# The system's settings, and the USB devices: two dongles and a keyboard.
ETC = TMP / "etc"
(ETC / "default").mkdir(parents=True)
SYSFS = TMP / "usb"
for name, (vendor, product, serial) in {"1-1": ("0bda", "2838", "00001090"), "1-2": ("0bda", "2838", "00000978"),
                                        "1-3": ("046d", "c31c", "KEYBOARD")}.items():
    d = SYSFS / name
    d.mkdir(parents=True)
    (d / "idVendor").write_text(vendor + "\n")
    (d / "idProduct").write_text(product + "\n")
    (d / "serial").write_text(serial + "\n")


def run(script, *args, home, base=None, stdin=subprocess.DEVNULL):
    env = {"PATH": "%s:%s" % (BIN, os.environ["PATH"]), "HOME": str(home),
           "STUB_LOG": str(LOG), "STUB_INSTALLED": str(INSTALLED),
           "SUITE_GIT_BASE": str(base or REPOS), "SUITE_BOATBOD_URL": str(REPOS / "op25.git"),
           "SUITE_DUMP978_URL": str(REPOS / "dump978.git"), "SUITE_ETC": str(ETC), "SUITE_SYSFS": str(SYSFS),
           "LANG": "C", **GIT_ENV}
    LOG.write_text("")
    Path(str(LOG) + ".in").write_text("")
    out = subprocess.run(["bash", str(SUITE / script), *args], env=env, stdin=stdin,
                         capture_output=True, text=True, timeout=120)
    return out.returncode, out.stdout + out.stderr, LOG.read_text().splitlines()


# --- SongBird ---

home = TMP / "home-songbird"
home.mkdir()
code, said, calls = run("install-songbird.sh", "--yes", home=home)
check("SongBird: finishes", code, 0)
check("  installs the packages missing, through sudo and apt",
      [c for c in calls if c.startswith("apt-get")],
      ["apt-get install -y hackrf libhackrf0 python3-numpy python3-flask"])
check("  clones SongBird into ~/SongBird", (home / "SongBird" / "songbird.py").exists(), True)
check("  runs its doctor, then its boot service and menu icon",
      [c for c in calls if c.startswith(("songbird", "launch.sh"))],
      ["songbird --doctor", "songbird --install", "launch.sh --install"])
check("  says where it answers", "http://localhost:7283/" in said, True)

code, said, calls = run("install-songbird.sh", "--yes", "--rtl", home=home)
check("  run again: a boot service already there is kept, not written over",
      [c for c in calls if c.startswith(("songbird --install", "launch.sh"))], [])
check("  and says so", "already starts at boot" in said, True)
check("run again with --rtl: only rtl-sdr is installed",
      [c for c in calls if c.startswith("apt-get")], ["apt-get install -y rtl-sdr"])
check("  the checkout is brought up to date, not cloned again", "git -C %s pull --ff-only" % (home / "SongBird") in said, True)

# --- a unit that has it as RAVEN, its name until 2026-12-30 ---
# Its repository as it was, raven.py, and as it is now, songbird.py; the
# unit's ~/RAVEN is a clone of the first, and raven.service runs it.
REPOS_NOW = TMP / "repos-renamed"
REPOS_NOW.mkdir()
was = TMP / "work-raven"
was.mkdir()
(was / "raven.py").write_text("print('raven')\n")
git(was, "init", "-q", "-b", "master")
git(was, "add", "-A")
git(was, "commit", "-q", "-m", "as RAVEN")
git(TMP, "clone", "-q", "--bare", str(was), str(REPOS_NOW / "SongBird.git"))
OLD_COMMIT = git(was, "rev-parse", "HEAD")
git(was, "rm", "-q", "raven.py")
src = REPOS / "SongBird.git"
for name in ("songbird.py", "launch.sh"):
    (was / name).write_text(git(TMP, "--git-dir", str(src), "show", "HEAD:" + name) + "\n")
os.chmod(was / "launch.sh", 0o755)
git(was, "add", "-A")
git(was, "commit", "-q", "-m", "as SongBird")
git(was, "push", "-q", str(REPOS_NOW / "SongBird.git"), "master")


def old_unit_home(name, changed=False):
    home = TMP / name
    (home / ".config/systemd/user").mkdir(parents=True)
    (home / ".config/systemd/user/raven.service").write_text("[Service]\nEnvironment=RAVEN_RADIO=rtl:00000110\n")
    (home / ".local/share/applications").mkdir(parents=True)
    (home / ".local/share/applications/raven.desktop").write_text("[Desktop Entry]\nName=RAVEN\n")
    git(TMP, "clone", "-q", str(REPOS_NOW / "SongBird.git"), str(home / "RAVEN"))
    git(home / "RAVEN", "reset", "-q", "--hard", OLD_COMMIT)
    git(home / "RAVEN", "remote", "set-url", "origin", "https://example.invalid/RAVEN.git")
    (home / "RAVEN" / "data").mkdir()
    (home / "RAVEN" / "data" / "memories.json").write_text("[]")
    if changed:
        (home / "RAVEN" / "raven.py").write_text("print('mine')\n")
    return home


INSTALLED.write_text("git\nhackrf\nlibhackrf0\npython3-numpy\npython3-flask\n")
home = old_unit_home("home-raven-dry")
code, said, calls = run("install-songbird.sh", "--yes", "--dry-run", home=home, base=REPOS_NOW)
check("a unit that has it as RAVEN, --dry-run: says it found it under the old name",
      (code, "under the name it had until 2026-12-30, RAVEN" in said), (0, True))
check("  says the move, the update and the service's takeover, and does none of them",
      (all(s in said for s in ("+  mv %s %s" % (home / "RAVEN", home / "SongBird"), "merge --ff-only FETCH_HEAD",
                               "songbird.py --install", "launch.sh --install")),
       (home / "RAVEN" / "raven.py").exists(), (home / "SongBird").exists(), calls), (True, True, False, []))

home = old_unit_home("home-raven")
code, said, calls = run("install-songbird.sh", "--yes", home=home, base=REPOS_NOW)
check("for real: the folder is ~/SongBird, up to date, and ~/RAVEN is gone",
      (code, (home / "SongBird" / "songbird.py").exists(), (home / "SongBird" / "raven.py").exists(),
       (home / "RAVEN").exists()), (0, True, False, False))
check("  what the unit had saved came with it", (home / "SongBird" / "data" / "memories.json").read_text(), "[]")
check("  it now follows the repository under its new name",
      git(home / "SongBird", "remote", "get-url", "origin"), str(REPOS_NOW / "SongBird.git"))
check("  the service is taken over once, with no radio typed again, and the menu entry made anew",
      [c for c in calls if c.startswith(("songbird", "launch.sh"))],
      ["songbird --install", "launch.sh --install", "songbird --doctor"])

home = old_unit_home("home-raven-changed", changed=True)
code, said, calls = run("install-songbird.sh", "--yes", home=home, base=REPOS_NOW)
check("a ~/RAVEN with changes of its own: nothing on the unit is changed",
      (code, "has changes of its own" in said, (home / "RAVEN" / "raven.py").read_text(), (home / "SongBird").exists(), calls),
      (0, True, "print('mine')\n", False, []))

home = old_unit_home("home-raven-offline")
code, said, calls = run("install-songbird.sh", "--yes", home=home, base=TMP / "nowhere")
check("the new version cannot be fetched: ~/RAVEN is where it was, raven.py still under its service",
      (code, (home / "RAVEN" / "raven.py").exists(), (home / "SongBird").exists()), (1, True, False))

INSTALLED.write_text("git\n")
home = TMP / "home-private"
home.mkdir()
code, said, calls = run("install-songbird.sh", "--yes", home=home, base=TMP / "nowhere")
check("a repository the unit cannot read: stops", code, 1)
check("  says how to sign in", "gh auth login" in said and "gh auth setup-git" in said, True)
check("  clones nothing", (home / "SongBird").exists(), False)

code, said, calls = run("install-songbird.sh", home=home)
check("no keyboard and no --yes: stops", code, 1)
check("  installs nothing", calls, [])
check("  says why", "no keyboard here" in said, True)

INSTALLED.write_text("git\n")
code, said, calls = run("install-songbird.sh", "--dry-run", home=home)
check("a dry run: finishes", code, 0)
check("  says each step", all(s in said for s in ("+  sudo apt-get install -y hackrf", "+  git clone",
                                                     "--doctor", "--install")), True)
check("  does none of them", (calls, (home / "SongBird").exists()), ([], False))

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
      (code, "SongBird is not here" in said, "OP25 is not here" in said, calls), (0, True, True, []))
check("  and how to choose", "--op25 boatbod|kc9sp" in said, True)
code, said, calls = run("setup.sh", "--songbird", "--op25", "kc9sp", "--dry-run", home=home)
check("setup.sh --songbird --op25 kc9sp --dry-run: both, steps only",
      (code, "SongBird - the suite's receiver" in said, "boatbod's with Switchboard" in said, calls,
       sorted(p.name for p in home.iterdir())), (0, True, True, [], []))
code, said, calls = run("setup.sh", "--op25", "sideways", home=home)
check("setup.sh: an unknown OP25 refused", code, 2)

# --- dump1090 ---

FED = Path(str(LOG) + ".in")
CONF1090 = ETC / "default" / "dump1090-mutability"
INSTALLED.write_text("git\n")
home = TMP / "home-1090"
home.mkdir()
code, said, calls = run("install-dump1090.sh", "--yes", home=home)
fed = FED.read_text()
check("dump1090, fresh, no dongle given: finishes", code, 0)
check("  the package told not to start until it has a dongle, and to keep to this machine",
      ("auto-start boolean false" in fed, "net-bind-address string 127.0.0.1" in fed), (True, True))
check("  installed with its questions answered and without its web server",
      [c for c in calls if c.startswith("apt-get")],
      ["apt-get install -y --no-install-recommends dump1090-mutability rtl-sdr"])
check("  not started", [c for c in calls if "systemctl" in c and ("enable" in c or "restart" in c)], [])
check("  says why, and names the dongles plugged in, not the keyboard",
      ("will not start" in said, "00001090" in said and "00000978" in said, "KEYBOARD" in said), (True, True, False))

CONF1090.write_text('START_DUMP1090="no"\nDEVICE=""\nNET_BIND_ADDRESS="127.0.0.1"\n')
code, said, calls = run("install-dump1090.sh", "--yes", "--serial", "00001090", home=home)
check("given a dongle: its serial set, started and enabled; the address left as it was",
      [c for c in calls if c.startswith("sudo")],
      ['sudo sed -i s|^DEVICE=.*|DEVICE="00001090"| %s' % CONF1090,
       'sudo sed -i s|^START_DUMP1090=.*|START_DUMP1090="yes"| %s' % CONF1090,
       "sudo systemctl enable dump1090-mutability", "sudo systemctl restart dump1090-mutability"])

CONF1090.write_text('START_DUMP1090="yes"\nDEVICE="00001090"\nNET_BIND_ADDRESS="127.0.0.1"\n')
code, said, calls = run("install-dump1090.sh", "--yes", "--serial", "00001090", home=home)
check("run again, as it should be: nothing changed, nothing restarted",
      ([c for c in calls if c.startswith("sudo")], "decodes on dongle 00001090" in said), ([], True))
code, said, calls = run("install-dump1090.sh", "--yes", "--lan", home=home)
check("--lan: open to the network, and restarted for it",
      [c for c in calls if c.startswith("sudo")],
      ['sudo sed -i s|^NET_BIND_ADDRESS=.*|NET_BIND_ADDRESS=""| %s' % CONF1090,
       "sudo systemctl restart dump1090-mutability"])
(home / ".config/systemd/user").mkdir(parents=True)
(home / ".config/systemd/user/songbird.service").write_text("ExecStart=songbird.py --radio rtl:00001090\n")
code, said, calls = run("install-dump1090.sh", "--yes", home=home)
check("a dongle SongBird is set for too: said", "set for SongBird too" in said, True)
code, said, calls = run("install-dump1090.sh", "--dry-run", "--serial", "00000978", home=home)
check("a dry run: says the change, makes none",
      ("DEVICE=\"00000978\"" in said, [c for c in calls if c.startswith("sudo")]), (True, []))

# --- dump978 ---

CONF978 = ETC / "default" / "dump978-fa"
INSTALLED.write_text("git\n")
home = TMP / "home-978"
home.mkdir()
code, said, calls = run("install-dump978.sh", "--yes", "--serial", "00000978", home=home)
fed = FED.read_text()
check("dump978, fresh, given a dongle: finishes", code, 0)
check("  the build's packages, with bookworm's name for SoapySDR's RTL-SDR module",
      [c for c in calls if c.startswith("apt-get")][0],
      "apt-get install -y build-essential fakeroot debhelper libboost-program-options-dev libboost-regex-dev "
      "libboost-filesystem-dev libsoapysdr-dev soapysdr0.8-module-rtlsdr rtl-sdr")
check("  FlightAware's source at the release", git(home / "dump978" / "source", "describe", "--tags"), "v11.1")
check("  built as FlightAware's package", [c for c in calls if c.startswith("dpkg-buildpackage")],
      ["dpkg-buildpackage -b -uc -us in %s" % (home / "dump978" / "source")])
check("  its settings written first: the dongle by serial, this machine only, enabled",
      ("ENABLED=yes" in fed, 'RECEIVER_OPTIONS="--sdr driver=rtlsdr,serial=00000978 --format CS8"' in fed,
       'NET_OPTIONS="--raw-port 127.0.0.1:30978 --json-port 127.0.0.1:30979"' in fed), (True, True, True))
sudo = [c for c in calls if c.startswith("sudo") and "build-essential" not in c]
check("  then the package, keeping those settings, then started",
      (sudo[0] == "sudo tee %s" % CONF978, sudo[1:],),
      (True, ["sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "
              "-o Dpkg::Options::=--force-confold %s" % (home / "dump978" / "dump978-fa_11.1_arm64.deb"),
              "sudo systemctl enable dump978-fa", "sudo systemctl restart dump978-fa"]))

CONF978.write_text(fed)
code, said, calls = run("install-dump978.sh", "--yes", home=home)
check("run again, as it should be: no build, no install, no rewrite, no restart",
      ([c for c in calls if c.startswith(("sudo", "apt-get", "dpkg-buildpackage"))],
       "runs on dongle 00000978" in said), ([], True))

INSTALLED.write_text("git\n")
Path(str(INSTALLED) + ".versions").write_text("")
CONF978.unlink()
home = TMP / "home-978-none"
home.mkdir()
code, said, calls = run("install-dump978.sh", "--yes", "--lan", home=home)
fed = FED.read_text()
check("no dongle given: installed, not enabled, and says so",
      ("ENABLED=no" in fed, [c for c in calls if "systemctl" in c], "will not start" in said), (True, [], True))
check("  --lan: its ports open to the network", 'NET_OPTIONS="--raw-port 30978 --json-port 30979"' in fed, True)

# --- setup.sh, with the decoders ---

home = TMP / "home-setup-adsb"
home.mkdir()
code, said, calls = run("setup.sh", home=home)
check("setup.sh names the dongles plugged in, and the decoders",
      ("dongles plugged in: 2: 00001090 (dump1090), 00000978" in said, "dump978 is installed" in said), (True, True))
(home / ".config/systemd/user").mkdir(parents=True)
(home / ".config/systemd/user/songbird.service").write_text("ExecStart=songbird.py --radio rtl:00000978\n")
code, said, calls = run("setup.sh", home=home)
check("  with what each is set for (SaintPaul's SongBird, 2026-12-13)",
      "dongles plugged in: 2: 00001090 (dump1090), 00000978 (SongBird)" in said, True)
code, said, calls = run("install-dump978.sh", "--dry-run", home=home)
check("  and a decoder given no dongle says so too",
      "Plugged in now: 00001090 (dump1090), 00000978 (SongBird)" in said, True)
code, said, calls = run("setup.sh", "--dump1090", "--dump978", "--dry-run", home=home)
check("setup.sh --dump1090 --dump978 --dry-run: both, steps only",
      (code, "1090 MHz ADS-B, for DarkStar" in said, "978 MHz UAT, for DarkStar" in said,
       [c for c in calls if c.startswith(("sudo", "apt-get", "dpkg-buildpackage"))]), (0, True, True, []))

# --- shipped the same in both programs ---

SCRIPTS = ("setup.sh", "install-songbird.sh", "install-op25.sh", "install-dump1090.sh", "install-dump978.sh")
for f in ("lib.sh",) + SCRIPTS:
    check("suite/%s is there" % f, (SUITE / f).is_file(), True)
for f in SCRIPTS:
    check("suite/%s can be run" % f, os.access(SUITE / f, os.X_OK), True)
check("the suite's scripts keep Unix line ends", any(b"\r\n" in (SUITE / f).read_bytes() for f in
                                                     ("lib.sh",) + SCRIPTS), False)

shutil.rmtree(TMP, ignore_errors=True)
finish()
