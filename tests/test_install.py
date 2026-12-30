"""sitrep.py --install writes the user unit a person would have typed, and says when it starts.

Found on SaintPaul, 2026-12-12: after a reboot SongBird came back by itself
(songbird.py --install) but SITREP did not, having been started by hand, so
the screen had nothing to show. --install writes a systemd user unit with
the Python that ran it and the --config and --port given, enables and
starts it, and says whether it will start at boot, the same way SongBird's
does. These run in a temporary home with a pretend systemctl: nothing
here touches a real service.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from _check import check, finish

from sitrep import install

ROOT = Path(__file__).resolve().parent.parent


class Systemctl:
    """Records each command and answers as systemctl and loginctl would."""

    def __init__(self, active=False, linger=False, fail=None):
        self.calls, self.active, self.lingers, self.fail = [], active, linger, fail

    def __call__(self, cmd):
        self.calls.append(cmd)
        out, code = "", 0
        if self.fail and self.fail in cmd:
            return subprocess.CompletedProcess(cmd, 1, "", "Failed to connect to bus")
        if cmd[:3] == ["systemctl", "--user", "is-active"]:
            out, code = ("active", 0) if self.active else ("inactive", 3)
        if cmd[0] == "loginctl":
            out = "Linger=%s\n" % ("yes" if self.lingers else "no")
        return subprocess.CompletedProcess(cmd, code, out, "")


def home():
    return {"HOME": tempfile.mkdtemp(prefix="sitrep-install-")}


def run_install(env, sc, **kw):
    opts = dict(port=8095, run=sc, env=env, platform="linux", python="/usr/bin/python3",
                root="/home/pt8/SITREP", user="pt8", port_in_use=lambda port: False,
                answers=lambda port: True, autologin="pt8")
    opts.update(kw)
    return install.install(**opts)


# --- the unit ---
text = install.unit_text("/home/pt8/SITREP", "/usr/bin/python3")
check("runs the Python that installed it, on sitrep.py where it is",
      'ExecStart="/usr/bin/python3" "/home/pt8/SITREP/sitrep.py"\n' in text, True)
check("from SITREP's folder", "WorkingDirectory=/home/pt8/SITREP\n" in text, True)
check("starts with the user's services, and again after a failure",
      ("WantedBy=default.target" in text, "Restart=on-failure" in text), (True, True))
check("waits on no SongBird: a unit with no radio must start all the same", "songbird" in text.lower(), False)
check("the default settings file and port are left out", ("--config" in text, "--port" in text), (False, False))
check("so is the settings file beside sitrep.py, named outright",
      "--config" in install.unit_text("/home/pt8/SITREP", "/p", Path("/home/pt8/SITREP/sitrep.toml")), False)
other = install.unit_text("/r", "/p", Path("/etc/sitrep/unit.toml"), 8099)
check("a settings file and port given are passed on",
      ('--config "/etc/sitrep/unit.toml"' in other, "--port 8099" in other), (True, True))

# --- install ---
env, sc = home(), Systemctl()
code, lines = run_install(env, sc)
path = Path(env["HOME"]) / ".config/systemd/user/sitrep.service"
check("installs: exit 0 and the unit written in the user's systemd folder", (code, path.exists()), (0, True))
check("the unit written is the unit_text", install._same(path.read_text(), text), True)
check("reloads, enables and starts it, in that order",
      [c[2] for c in sc.calls if c[0] == "systemctl" and c[2] != "is-active"], ["daemon-reload", "enable", "start"])
check("says it answers", any("answering on http://127.0.0.1:8095/" in ln for ln in lines), True)
check("and that it starts at boot, because the desktop logs pt8 in",
      lines[-1], "It starts at boot: the desktop logs pt8 in by itself.")

code, lines = run_install(env, Systemctl(active=True))
check("installing the same again keeps no backup", list(path.parent.glob("sitrep.service.bak-*")), [])
check("and says so", any("already says this" in ln for ln in lines), True)

sc = Systemctl(active=True)
code, lines = run_install(env, sc, port=8099, port_given=8099)
check("a running service is restarted on the new unit",
      ["systemctl", "--user", "restart", "sitrep.service"] in sc.calls, True)
baks = list(path.parent.glob("sitrep.service.bak-*"))
check("a unit that said something else is kept beside it, and the operator told",
      (len(baks), any("kept as " + baks[0].name in ln for ln in lines) if baks else False), (1, True))
check("the kept one is the old unit", "--port" in baks[0].read_text(), False)
check("the new one serves on the port given, and is checked there",
      ("--port 8099" in path.read_text(), any("127.0.0.1:8099" in ln for ln in lines)), (True, True))

sc = Systemctl()
code, lines = run_install(home(), sc, port_in_use=lambda port: True)
check("a SITREP started by hand or by a system unit on the port is named, not stopped or fought",
      (code, any("already serving on port 8095" in ln for ln in lines),
       any(c[2] in ("start", "restart") for c in sc.calls if c[0] == "systemctl")), (0, True, False))

code, lines = run_install(home(), Systemctl(), autologin="")
check("no autologin and no linger: it starts at login, and the one root command is printed",
      lines[-1], "It starts when pt8 logs in. To start it at boot with nobody logged in, run once: "
                 "sudo loginctl enable-linger pt8")
code, lines = run_install(home(), Systemctl(linger=True), autologin="")
check("with linger: at boot", lines[-1].startswith("It starts at boot: systemd keeps pt8's services running"), True)
check("it never runs sudo itself", any("sudo" in c for c in sc.calls), False)

code, lines = run_install(home(), Systemctl(fail="enable"))
check("a systemctl that refuses is reported, and the exit says so",
      (code, any("enable" in ln and "Failed to connect to bus" in ln for ln in lines)), (1, True))

code, lines = run_install(home(), Systemctl(), answers=lambda port: False)
check("started but not answering points at the journal",
      any("journalctl --user -u sitrep.service" in ln for ln in lines), True)

sc = Systemctl()
code, lines = run_install(home(), sc, platform="win32")
check("on Windows: no systemd, the Startup folder instead, and nothing run",
      (code, any("shell:startup" in ln for ln in lines), sc.calls), (1, True, []))

# --- autologin ---
conf = Path(tempfile.mkdtemp(prefix="lightdm-"))
(conf / "lightdm.conf").write_text("[Seat:*]\n#autologin-user=nobody\nautologin-user=pt8\n")
(conf / "conf.d").mkdir()
check("lightdm's autologin user is read; a commented line is not",
      install.autologin_user([conf / "lightdm.conf", conf / "conf.d"]), "pt8")
(conf / "conf.d" / "50-kiosk.conf").write_text("[Seat:*]\nautologin-user=kiosk\n")
check("a later drop-in file wins", install.autologin_user([conf / "lightdm.conf", conf / "conf.d"]), "kiosk")
check("no lightdm: nobody", install.autologin_user([conf / "missing.conf"]), "")

# --- uninstall ---
sc = Systemctl()
code, lines = install.uninstall(run=sc, env=env, platform="linux")
check("uninstall stops, disables and removes it", (code, path.exists(),
      ["systemctl", "--user", "disable", "--now", "sitrep.service"] in sc.calls), (0, False, True))
code, lines = install.uninstall(run=Systemctl(), env=env, platform="linux")
check("and with nothing there, says so", (code, "nothing to remove" in lines[0]), (0, True))

# --- the command line ---
p = subprocess.run([sys.executable, str(ROOT / "sitrep.py"), "--demo", "--install"],
                   capture_output=True, text=True, timeout=60, cwd=ROOT)
check("sitrep.py --demo --install is refused: the service is the live display",
      (p.returncode, "not the demo" in p.stderr), (2, True))
p = subprocess.run([sys.executable, str(ROOT / "sitrep.py"), "--help"], capture_output=True, text=True, timeout=60)
check("--install and --uninstall are in --help", ("--install" in p.stdout, "--uninstall" in p.stdout), (True, True))

finish()
