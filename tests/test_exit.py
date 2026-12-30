"""The kiosk's Exit shuts SITREP down, at the unit's own screen only.

Scott, 2026-12-19: "the EXIT button should shut down the program and all
background monitoring and services, not just close the webpage." Until
then Exit closed the window, and a SITREP run as a service, with the
SongBird it starts, went on behind a dark screen. Proves, with the demo on a
spare port and no network:

- The page is told whether it is the unit's own screen (at_unit), and a
  screen asked to be shown as remote is not.
- POST /api/exit from a remote screen is refused, and SITREP serves on:
  nobody on the network can switch a unit's monitoring off.
- From the unit's own screen it is answered, and SITREP then ends by its
  own hand: exit 0, so its service is left stopped, and the log says why.
- This unit's SongBird is stopped with it when SITREP uses it (at a loopback
  address, or "auto" with [songbird] from = "unit"), whoever started it,
  and a note kept; a SongBird on another machine is never touched. The next
  start reads the note, starts the unit again and removes the note. A
  unit not running is passed over, a stop that failed is not noted, and
  a name that is no unit is never handed to systemctl.
"""

import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

from sitrep import listen

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


port = free_port()
base = "http://127.0.0.1:%d/" % port


def get(path):
    return json.loads(urllib.request.urlopen(base + path, timeout=5).read())


def post(path):
    req = urllib.request.Request(base + path, data=b"{}", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


p = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", "--port", str(port)],
                     cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    up = False
    for _ in range(80):
        try:
            get("api/settings")
            up = True
            break
        except OSError:
            time.sleep(0.25)
    check("SITREP is serving", up, True)
    check("the unit's own screen is told it is one; one shown as remote is not",
          (get("api/settings")["at_unit"], get("api/settings?view=remote")["at_unit"]), (True, False))
    code, out = post("api/exit?view=remote")
    check("Exit from a remote screen: refused, with where it is done", (code, "at the unit" in out.get("error", "")),
          (403, True))
    time.sleep(1.2)
    check("  and SITREP serves on", (p.poll(), get("api/settings")["demo"]), (None, True))
    check("Exit at the unit: answered", post("api/exit"), (200, {"stopping": True}))
    try:
        said = p.communicate(timeout=30)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        said = p.communicate()[0]
    check("  SITREP ends by its own hand: exit 0, which leaves its service stopped", p.returncode, 0)
    check("  the log says who pressed it and that it is shut down, with no traceback",
          ("Exit pressed at the unit (127.0.0.1)" in said, "exit: SITREP is shut down" in said, "Traceback" in said),
          (True, True, False))
    check("  and it was not taken for a restart", "starting again" in said, False)
finally:
    if p.poll() is None:
        p.kill()
        p.communicate()

# --- SongBird's unit: stopped with it, and brought back at the next start ---
home = Path(tempfile.mkdtemp())
note = home / "state" / "stopped-at-exit.json"
calls = []


def runner(action, unit):
    calls.append((action, unit))
    if action == "is-active":
        return unit != "resting.service", ""
    return unit != "broken.service", "" if unit != "broken.service" else "no such unit"


def cfg(listen_url="auto", listen_on=False, songbird_url="auto", songbird_on=False, meter=False, use="network", service=""):
    return {"listen": {"enabled": listen_on, "url": listen_url, "service": service},
            "sources": {"songbird": {"enabled": songbird_on, "url": songbird_url, "meter": meter}}, "songbird": {"from": use}}


check("which units Exit stops: SongBird's own, on a unit whose alerts come from the SongBird on it (SaintPaul's settings)",
      listen.exit_units(cfg(songbird_url="http://127.0.0.1:7283", songbird_on=True)), ["songbird.service"])
check("  the same for a station played from it, by the name [listen] service gives",
      listen.exit_units(cfg(listen_url="http://localhost:7283", listen_on=True, service="songbird-hf.service")),
      ["songbird-hf.service"])
check("  and for \"auto\" with [songbird] from = \"unit\", the meters alone",
      listen.exit_units(cfg(meter=True, use="unit")), ["songbird.service"])
check("  a SongBird found on the network, or at another machine's address, is that machine's: none",
      (listen.exit_units(cfg(songbird_on=True, listen_on=True)),
       listen.exit_units(cfg(songbird_url="http://192.168.1.50:7283", songbird_on=True))), ([], []))
check("  and none when SongBird is not used at all, whatever address is written",
      listen.exit_units(cfg(songbird_url="http://127.0.0.1:7283")), [])

out = listen.stop_at_exit(["songbird.service", "resting.service", "broken.service", "", "rm -rf.service"], note,
                          runner=runner)
check("Exit stops SongBird's unit; one not running is passed over; a name that is no unit is never handed to systemctl",
      [c for c in calls if c[0] == "stop"], [("stop", "songbird.service"), ("stop", "broken.service")])
check("  each asked first whether it is running", [c[1] for c in calls if c[0] == "is-active"],
      ["songbird.service", "resting.service", "broken.service"])
check("  and says what came of each", out, [("songbird.service", True, ""), ("broken.service", False, "no such unit")])
check("  the note names only what did stop", json.loads(note.read_text())["stopped"], ["songbird.service"])
del calls[:]
check("the next start: the unit started again", listen.start_after_exit(note, runner=runner),
      [("songbird.service", True, "")])
check("  by systemctl start, and the note removed", (calls, note.exists()), ([("start", "songbird.service")], False))
del calls[:]
check("a start after any other stop: nothing started", (listen.start_after_exit(note, runner=runner), calls), ([], []))
check("no unit to stop: no note written", (listen.stop_at_exit([], note, runner=runner), note.exists()), ([], False))
note.write_text(json.dumps({"stopped": ["songbird.service; reboot", 7, "ok.service"]}))
check("a note holding what is no unit name: only the unit is started",
      listen.start_after_exit(note, runner=runner), [("ok.service", True, "")])
note.write_text("not json")
check("a note that cannot be read: nothing started, and it is removed",
      (listen.start_after_exit(note, runner=runner), note.exists()), ([], False))

finish()
