"""Stopping SITREP: SIGTERM is taken as Ctrl-C is.

Found reading launch.sh, 2026-12-16: systemctl stop, launch.sh when its
window closes, and a plain kill all send SIGTERM, which ended Python at
once, skipping what sitrep.py does on the way out (the requests being
answered, the sources, the station's buffer). Proves, with the demo on a
spare port and no network:

- SIGTERM ends SITREP by its own hand: it says it was asked to stop, and
  exits 0, not killed by the signal.
- Ctrl-C (SIGINT) still ends it the same way.

Not on Windows, which has no SIGTERM to send.
"""

import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from _check import check, finish

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def stop_with(sig):
    port = free_port()
    p = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", "--port", str(port)],
                         cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    up = False
    for _ in range(80):
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/api/settings" % port, timeout=1).read()
            up = True
            break
        except OSError:
            time.sleep(0.25)
    p.send_signal(sig)
    try:
        said = p.communicate(timeout=30)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        said = p.communicate()[0]
    return up, p.returncode, said


if os.name == "nt":
    print("skipped: Windows has no SIGTERM to send")
else:
    up, code, said = stop_with(signal.SIGTERM)
    check("SIGTERM: SITREP was serving, says it was asked to stop, and exits by itself (0, not -15)",
          (up, code, "asked to stop: finishing up" in said), (True, 0, True))
    check("  with no traceback", "Traceback" in said, False)
    up, code, said = stop_with(signal.SIGINT)
    check("Ctrl-C still ends it the same way", (up, code, "Traceback" in said), (True, 0, False))

finish()
