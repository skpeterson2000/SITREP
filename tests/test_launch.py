"""launch.sh: SITREP's menu entry, its icon, and the browser it opens.

Proves, in a scratch home so nothing of the machine's own is touched
(Scott, 2026-12-09: "a launch script and icon for SITREP that can make it
functional on touch screens"):

- --install writes a menu entry that runs launch.sh from where SITREP is,
  with its icon at every size the icon themes use, and a desktop shortcut
  when there is a Desktop folder; an address given to --install goes into
  the entry. --uninstall takes them all away again.
- The icons are what tools/make_icon.py drew: PNGs of their stated sizes.
- What it runs (--dry-run, with a stand-in Chromium on the PATH): full
  screen with kiosk=1 added to the address, the display's own profile,
  touch on, no swipe back, no pinch zoom of the page, sound without a tap
  first, no restore bubble, and under Wayland the on-screen keyboard; a
  Chromium from a snap gets its profile in ~/snap; --windowed opens an
  app window instead, without kiosk=1. For this machine's address it says
  it would start SITREP; for another unit's it does not.
- --autostart writes the entry the desktop runs at login, launch.sh --wait
  with the view given, keeping one typed by hand beside it;
  --no-autostart takes SITREP's away and leaves anyone else's.
- An address with its own settings (? and &) is quoted in an entry, its %
  doubled, as the desktop entry format needs.
- A bad address and a machine with no Chromium are refused with a reason.

Runs nothing but launch.sh itself, and touches no network.
"""

import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from _check import check, finish

ROOT = Path(__file__).resolve().parent.parent
LAUNCH = ROOT / "launch.sh"
SIZES = (48, 64, 128, 192, 256, 512)
BASH = shutil.which("bash")

home = Path(tempfile.mkdtemp())
(home / "Desktop").mkdir()
bin_dir = home / "bin"
bin_dir.mkdir()
fake = bin_dir / "chromium"
fake.write_text("#!/bin/sh\nexit 0\n")
fake.chmod(0o755)


def run(*args, path=None, wayland=False, wait=None, start=None, script=None):
    env = {"HOME": str(home), "PATH": path or (str(bin_dir) + os.pathsep + os.environ["PATH"]),
           "LANG": "C.UTF-8"}
    if wait is not None:
        env["SITREP_WAIT_SECONDS"] = str(wait)
    if start is not None:
        env["SITREP_START_SECONDS"] = str(start)
    if wayland:
        env["WAYLAND_DISPLAY"] = "wayland-0"
    p = subprocess.run([BASH, str(script or LAUNCH), *args], capture_output=True, text=True, env=env, timeout=30)
    return p.returncode, p.stdout + p.stderr


def png_size(path):
    data = path.read_bytes()[:24]
    return struct.unpack(">II", data[16:24]) if data[:8] == b"\x89PNG\r\n\x1a\n" else None


# --- the icons ---
check("the icons: a PNG of each size", [png_size(ROOT / "sitrep/static/icons" / f"sitrep-{s}.png") for s in SIZES],
      [(s, s) for s in SIZES])

# --- install ---
share = home / ".local/share"
code, said = run("--install")
entry = share / "applications/sitrep.desktop"
text = entry.read_text() if entry.exists() else ""
check("--install: done, and says so", (code, "SITREP is in the menu" in said), (0, True))
check("  and, with no keyboard to ask on, says how to add SongBird and OP25",
      "suite/setup.sh" in said, True)
check("  the menu entry runs launch.sh from where SITREP is, full screen",
      ('Exec="%s"\n' % LAUNCH in text, "Name=SITREP" in text, "Icon=sitrep" in text, "Path=%s" % ROOT in text),
      (True, True, True, True))
check("  and offers it in a window too", 'Exec="%s" --windowed' % LAUNCH in text, True)
check("  the icon at every size", [(share / f"icons/hicolor/{s}x{s}/apps/sitrep.png").exists() for s in SIZES],
      [True] * len(SIZES))
shortcut = home / "Desktop/sitrep.desktop"
check("  a desktop shortcut, a link to the menu entry",
      shortcut.exists() and "Type=Link" in shortcut.read_text() and "URL=%s" % entry in shortcut.read_text(), True)

code, said = run("--install", "--url", "http://192.0.2.10:8095/?radar=on")
text = entry.read_text()
check("--install --url: the address goes into the entry, quoted as a desktop entry needs",
      (code, 'Exec="%s" --url "http://192.0.2.10:8095/?radar=on"\n' % LAUNCH in text), (0, True))
code, said = run("--install", "--url", "http://192.0.2.10:8095/?tier=regional&radar=on&q=a%20b")
check("  an address with & and % in it: quoted, and its % doubled",
      '--url "http://192.0.2.10:8095/?tier=regional&radar=on&q=a%%20b"' in entry.read_text(), True)

code, said = run("--uninstall")
check("--uninstall: the entry, the icons and the shortcut gone",
      (code, entry.exists(), shortcut.exists(),
       any((share / f"icons/hicolor/{s}x{s}/apps/sitrep.png").exists() for s in SIZES)),
      (0, False, False, False))

# --- opened at login ---
# Found on SaintPaul, 2026-12-12: after a reboot the screen stayed on the
# desktop. The OP25 Pi opens its display from an autostart entry typed by
# hand; --autostart writes that entry.
autostart = home / ".config/autostart/sitrep-kiosk.desktop"
view = "http://localhost:8095/?tier=regional&radar=on&snow=on&audio=on&rotate=on"
code, said = run("--dry-run", "--autostart", "--url", view)
check("--dry-run --autostart: shows the entry and writes nothing",
      (code, 'Exec="%s" --wait --url "%s"' % (LAUNCH, view) in said, autostart.exists()), (0, True, False))
code, said = run("--autostart", "--url", view)
text = autostart.read_text() if autostart.exists() else ""
check("--autostart: the entry runs launch.sh --wait with the view given, from where SITREP is",
      (code, 'Exec="%s" --wait --url "%s"\n' % (LAUNCH, view) in text, "Path=%s" % ROOT in text,
       "Type=Application" in text), (0, True, True, True))
check("  and says so", "SITREP opens on this screen at login" in said, True)
code, said = run("--autostart", "--url", view)
check("  the same again keeps no backup", list(autostart.parent.glob("*.bak-*")), [])
autostart.write_text("[Desktop Entry]\nType=Application\nName=SITREP Kiosk\nExec=/home/pi/kiosk.sh\n")
code, said = run("--autostart")
baks = list(autostart.parent.glob("sitrep-kiosk.desktop.bak-*"))
check("  an entry typed by hand is kept beside it, out of the desktop's way (not .desktop), and the operator told",
      (len(baks), baks[0].read_text().count("kiosk.sh") if baks else 0,
       ("kept as " + baks[0].name) in said if baks else False), (1, 1, True))
check("  and the new one opens this machine's SITREP",
      'Exec="%s" --wait\n' % LAUNCH in autostart.read_text(), True)
code, said = run("--no-autostart")
check("--no-autostart: the entry gone, the backup left", (code, autostart.exists(), baks[0].exists()),
      (0, False, True))
autostart.write_text("[Desktop Entry]\nType=Application\nName=Something\nExec=/usr/bin/other\n")
code, said = run("--no-autostart")
check("  an entry that is not SITREP's is left alone, with the reason",
      (code, autostart.exists(), "does not run launch.sh" in said), (1, True, True))
autostart.unlink()
code, said = run("--no-autostart")
check("  with nothing there, says so", (code, "nothing to remove" in said), (0, True))
code, said = run("--dry-run", "--url", "http://192.0.2.10/$(id)")
check("an address holding a quote, $, ` or \\ is refused: it would break the entry", code, 2)

# --- what it runs ---
code, said = run("--dry-run")
check("--dry-run: this machine's SITREP, started if nothing answers",
      (code, "would start %s/sitrep.py --port 8095" % ROOT in said), (0, True))
check("  full screen, with kiosk=1 on the address",
      ("--kiosk" in said, "http://localhost:8095/\\?kiosk=1" in said or "http://localhost:8095/?kiosk=1" in said),
      (True, True))
check("  its own profile", "--user-data-dir=%s/sitrep/browser" % share in said, True)
# Found on the dev box, 2026-12-16: Ubuntu's Chromium is a snap, which may
# not touch a hidden folder of the home folder, and stopped at "cannot read
# and write to its data directory".
snap_bin = home / "snap/bin"
snap_bin.mkdir(parents=True)
shutil.copy(fake, snap_bin / "chromium")
code, said = run("--dry-run", path=str(snap_bin) + os.pathsep + os.environ["PATH"].replace("/snap/bin", "/nowhere"))
check("  a Chromium from a snap: its profile where a snap may write, not under a hidden folder",
      (code, "--user-data-dir=%s/snap/chromium/common/sitrep-browser " % home in said, ".local/share" in said),
      (0, True, False))
wrap = home / "wrap"
wrap.mkdir()
(wrap / "chromium-browser").write_text("#!/bin/sh\nexec /snap/bin/chromium \"$@\"\n")
(wrap / "chromium-browser").chmod(0o755)
tools = home / "tools"
tools.mkdir()
for tool in ("dirname", "sed", "cat", "python3", "head", "grep", "basename"):
    if shutil.which(tool):
        (tools / tool).symlink_to(shutil.which(tool))
code, said = run("--dry-run", path=str(wrap) + os.pathsep + str(tools))
check("  and Ubuntu's chromium-browser, a script that runs the snap: the same",
      (code, "--user-data-dir=%s/snap/chromium/common/sitrep-browser " % home in said), (0, True))
check("  no restore bubble after the power went, by the name Chromium 159 knows and the older one",
      ["--hide-crash-restore-bubble" in said, "--disable-session-crashed-bubble" in said], [True, True])
check("  set for a finger: touch on, no swipe back, no pinch zoom of the page, sound without a tap",
      [f in said for f in ("--touch-events=enabled", "--overscroll-history-navigation=0", "--disable-pinch",
                            "--autoplay-policy=no-user-gesture-required", "--password-store=basic")],
      [True] * 5)
check("  none of the browser's own pages after an update: no first run, sync, search engine choice, "
      "what's new or privacy notice",
      ["--no-first-run" in said, "--disable-sync" in said, "--disable-search-engine-choice-screen" in said,
       "ChromeWhatsNewUI" in said, "PrivacySandboxSettings4" in said], [True] * 5)
check("  no on-screen keyboard flags off Wayland", "--enable-wayland-ime" in said, False)
code, said = run("--dry-run", "--wait", "--url", "http://localhost:8095/?radar=on&audio=on")
check("--wait: this machine's SITREP waited for, none started (a unit where SITREP is a service)",
      (code, "would wait up to 3 minutes" in said, "would start" in said, "--kiosk" in said),
      (0, True, False, True))
# Found reading launch.sh, 2026-12-16: the wait was 90 tries, and at an
# address that takes the connection and says nothing each try lasts 2
# seconds itself, so "3 minutes" was 6. Here the wait is 4 seconds, at a
# port that is listened on and never answered; counted the old way it
# would be 8 or more.
deaf = socket.socket()
deaf.bind(("127.0.0.1", 0))
deaf.listen(8)
began = time.monotonic()
code, said = run("--wait", "--url", "http://127.0.0.1:%d/" % deaf.getsockname()[1], wait=4)
took = time.monotonic() - began
deaf.close()
check("--wait at an address that never answers: gives up by the clock, says so, and opens it anyway",
      (code, "did not answer" in said and "in 4 seconds; opening it anyway" in said, 4 <= took < 10),
      (0, True, True))
# Found reading launch.sh, 2026-12-16: a SITREP it started that had not
# answered in half a minute was passed over in silence, and the browser
# opened on nothing. Here launch.sh is copied beside a stand-in sitrep.py
# that starts, writes its process id, and never serves.
app = home / "app"
app.mkdir()
shutil.copy(LAUNCH, app / "launch.sh")
(app / "sitrep.py").write_text("import os, time\nopen('pid', 'w').write(str(os.getpid()))\ntime.sleep(120)\n")
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    spare = s.getsockname()[1]
code, said = run("--url", "http://127.0.0.1:%d/" % spare, start=3, script=app / "launch.sh")
check("a SITREP it started that does not answer in time: said, with where its log is, and opened anyway",
      (code, "has not answered" in said and "after 3 seconds; opening it anyway" in said, "launch.log" in said),
      (0, True, True))
pid = int((app / "pid").read_text()) if (app / "pid").exists() else 0
try:
    os.kill(pid, 0) if pid else None
    alive = bool(pid)
except OSError:
    alive = False
check("  and the SITREP it started is stopped when the browser closes", (bool(pid), alive), (True, False))
(app / "sitrep.py").write_text("raise SystemExit(3)\n")
code, said = run("--url", "http://127.0.0.1:%d/" % spare, start=3, script=app / "launch.sh")
check("  one that stops as it starts: refused, with where its log is", (code, "stopped as it started" in said),
      (1, True))
code, said = run("--dry-run", wayland=True)
check("  under Wayland, the on-screen keyboard", ("--enable-wayland-ime" in said, "--ozone-platform=wayland" in said),
      (True, True))

code, said = run("--dry-run", "--url", "http://192.0.2.10:8095/?radar=on&snow=on")
check("another unit's address: nothing started here, kiosk=1 added after its own settings",
      (code, "would start" in said, "radar=on\\&snow=on\\&kiosk=1" in said or "radar=on&snow=on&kiosk=1" in said),
      (0, False, True))
for given, want in (("http://192.0.2.10:8095/?radar=on#map", "http://192.0.2.10:8095/?radar=on&kiosk=1#map"),
                    ("http://192.0.2.10:8095/#map", "http://192.0.2.10:8095/?kiosk=1#map")):
    code, said = run("--dry-run", "--url", given)
    check("an address ending in a #fragment: kiosk=1 goes before it, where the page reads it (%s)" % given,
          (code, want in said.replace("\\", "")), (0, True))
code, said = run("--dry-run", "--windowed")
check("--windowed: an app window, without kiosk=1",
      ("--app=http://localhost:8095/" in said, "--kiosk" in said, "kiosk=1" in said), (True, False, False))

# --- refused ---
code, said = run("--url", "192.0.2.10:8095")
check("an address without http:// is refused, with the reason", (code, "wants an http://" in said), (2, True))
bare = home / "bare"
bare.mkdir()
for tool in ("dirname", "sed", "cat", "python3"):
    found = shutil.which(tool)
    if found:
        (bare / tool).symlink_to(found)
code, said = run("--dry-run", path=str(bare))
check("no Chromium on the machine: refused, and told how to get it", (code, "apt install chromium" in said), (1, True))

shutil.rmtree(home, ignore_errors=True)
finish()
