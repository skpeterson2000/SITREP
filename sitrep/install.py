"""sitrep.py --install: SITREP as a service of this user, started at login or boot.

Found on SaintPaul, 2026-12-12: after a reboot SongBird came back by itself
(songbird.py --install) but SITREP did not; it had been started by hand. A
unit that boots to its screen needs SITREP running before the screen
opens, with nobody there to start it.

The unit is a systemd user unit, ~/.config/systemd/user/sitrep.service,
the same kind as SongBird's: no root, and SITREP's [listen] service already
starts and stops SongBird's unit with systemctl --user. (The OP25 Pi runs
SITREP from a system unit typed by hand; that is left as it is.)

What it writes is the unit someone would have typed by hand: the Python
that ran --install (the apt one on a Pi, a virtual environment's
elsewhere), sitrep.py from where it is, and the --config and --port given
with --install, so the service runs as that command line would. It names
no dependency on SongBird's unit: SITREP already copes with a SongBird that is
not up yet, and a SITREP with no radio must start all the same.

A unit already there that says something else is kept beside it as
sitrep.service.bak-<time>, and the operator is told. A SITREP already
serving on the port (one started by hand, or a system unit) is named, not
stopped: stopping it is the operator's choice.

A user unit starts when the user logs in. It starts at boot as well when
the desktop logs that user in by itself (lightdm's autologin, as on a Pi
that boots to its screen) or when systemd keeps the user's services
running without a login (linger). --install says which is true here, and
prints the one root command that adds linger when neither is; it never
runs sudo itself. SongBird's --install says the same sentence the same way.

On Windows there is no systemd: --install says to put SITREP's shortcut
in the Startup folder.

Pure where it can be: unit_text() and boot_note() take everything they
use as arguments, and install() and uninstall() take the runner that
calls systemctl, so the tests run them in a temporary home.
"""

import getpass
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import desktop

UNIT = "sitrep.service"
LIGHTDM = ("/etc/lightdm/lightdm.conf", "/etc/lightdm/lightdm.conf.d")
HEADER = "# Written by sitrep.py --install"
ROOT = Path(__file__).resolve().parent.parent


def unit_dir(env=None):
    env = os.environ if env is None else env
    base = env.get("XDG_CONFIG_HOME") or str(Path(env.get("HOME") or Path.home()) / ".config")
    return Path(base) / "systemd" / "user"


def unit_text(root, python, config=None, port=None):
    """The unit, as text. root is SITREP's folder, python the interpreter;
    config is a settings file other than root/sitrep.toml, port one other
    than the settings' own."""
    root, python = Path(root), str(python)
    cmd = '"%s" "%s"' % (python, (root / "sitrep.py").as_posix())
    if config is not None and Path(config) != root / "sitrep.toml":
        cmd += ' --config "%s"' % Path(config).as_posix()
    if port:
        cmd += " --port %d" % int(port)
    return "\n".join([
        "%s on %s. sitrep.py --uninstall removes it." % (HEADER, time.strftime("%Y-%m-%d %H:%M")),
        "[Unit]",
        "Description=SITREP",
        "After=network-online.target",
        "",
        "[Service]",
        "WorkingDirectory=%s" % root.as_posix(),
        "ExecStart=%s" % cmd,
        "Environment=PYTHONUNBUFFERED=1",
        "Restart=on-failure",
        "RestartSec=10",
        "",
        "[Install]",
        "WantedBy=default.target",
        "",
    ])


def _same(a, b):
    """Two units say the same thing, whatever their first comment's date."""
    strip = lambda t: [ln for ln in t.splitlines() if not ln.startswith(HEADER)]
    return strip(a) == strip(b)


def autologin_user(files=LIGHTDM):
    """The user the desktop logs in by itself (lightdm), or ""."""
    found = ""
    for f in files:
        p = Path(f)
        for conf in (sorted(p.glob("*.conf")) if p.is_dir() else [p]):
            try:
                for line in conf.read_text(encoding="utf-8", errors="replace").splitlines():
                    m = re.match(r"\s*autologin-user\s*=\s*(\S+)", line)
                    if m:
                        found = m.group(1)
            except OSError:
                continue
    return found


def linger(user, run):
    """Does systemd keep this user's services running without a login?"""
    r = run(["loginctl", "show-user", user, "-p", "Linger"])
    return r.returncode == 0 and r.stdout.strip() == "Linger=yes"


def boot_note(user, lingers, autologin):
    """One sentence on when the service starts, and the command if it is only at login."""
    if lingers:
        return "It starts at boot: systemd keeps %s's services running without a login (linger)." % user
    if autologin == user:
        return "It starts at boot: the desktop logs %s in by itself." % user
    return ("It starts when %s logs in. To start it at boot with nobody logged in, run once: "
            "sudo loginctl enable-linger %s" % (user, user))


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=30)


def port_in_use(port):
    """Is anything listening on this port on this machine?"""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def answering(port, tries=40, every=0.5):
    """Is a SITREP answering on this port? Waits for one starting up: a
    Pi's first start reads its saved state and can take some seconds."""
    url = "http://127.0.0.1:%d/" % port
    for _ in range(tries):
        if desktop.answering(url, timeout=1):
            return True
        time.sleep(every)
    return False


def install(port, config=None, port_given=None, run=_run, env=None, platform=None, python=None, root=None,
            user=None, port_in_use=port_in_use, answers=answering, autologin=None):
    """Write, enable and start the unit. port is the one it will serve on;
    port_given the --port passed with --install, if any, to go in the unit.
    Returns (exit code, lines to print)."""
    platform = platform or sys.platform
    root = Path(root or ROOT)
    if not platform.startswith("linux"):
        return 1, ["There is no systemd here. To start SITREP with Windows, copy SITREP's",
                   "Start Menu shortcut into the Startup folder (Win+R, shell:startup)."]
    out = []
    text = unit_text(root, python or sys.executable, config, port_given)
    d = unit_dir(env)
    path = d / UNIT
    d.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old = path.read_text(encoding="utf-8", errors="replace")
        if _same(old, text):
            out.append("%s already says this; written again." % path)
        else:
            bak = path.with_name(UNIT + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
            bak.write_text(old, encoding="utf-8")
            out.append("%s said something else: kept as %s" % (path, bak.name))
    path.write_text(text, encoding="utf-8")
    out.append("wrote %s" % path)

    for cmd in (["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", UNIT]):
        r = run(cmd)
        if r.returncode != 0:
            out.append("%s failed: %s" % (" ".join(cmd), (r.stderr or r.stdout).strip()))
            return 1, out
    out.append("enabled: it starts with this user's services")

    active = run(["systemctl", "--user", "is-active", UNIT]).stdout.strip() == "active"
    if port_in_use(port) and not active:
        out.append("A SITREP not started by this service is already serving on port %d (one started by "
                   "hand, or a system unit?). The service will start when it stops: stop it, then run "
                   "systemctl --user start %s" % (port, UNIT))
    else:
        r = run(["systemctl", "--user", "restart" if active else "start", UNIT])
        if r.returncode != 0:
            out.append("could not start it: %s" % (r.stderr or r.stdout).strip())
            return 1, out
        if answers(port):
            out.append("started, and answering on http://127.0.0.1:%d/" % port)
        else:
            out.append("started, but not answering on port %d yet: journalctl --user -u %s says why"
                       % (port, UNIT))
    user = user or getpass.getuser()
    out.append(boot_note(user, linger(user, run), autologin_user() if autologin is None else autologin))
    return 0, out


def uninstall(run=_run, env=None, platform=None):
    """Stop, disable and remove the unit. Returns (exit code, lines to print)."""
    platform = platform or sys.platform
    if not platform.startswith("linux"):
        return 1, ["There is no systemd here: remove SITREP's shortcut from the Startup folder (shell:startup)."]
    path = unit_dir(env) / UNIT
    if not path.exists():
        return 0, ["no %s here; nothing to remove" % path]
    run(["systemctl", "--user", "disable", "--now", UNIT])
    path.unlink()
    run(["systemctl", "--user", "daemon-reload"])
    return 0, ["stopped and removed %s" % path]
