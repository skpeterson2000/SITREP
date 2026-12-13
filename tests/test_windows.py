"""SITREP on Windows: the launcher, the installer, the portable zip, and --open.

Scott, 2026-12-12: "We should build a launch icon to deploy with the
program, and probably an .exe file for Windows installers." Proves, on any
machine, with no network and no real browser (a stand-in, named by the
BROWSER variable Python's webbrowser honors, only writes down the address):

- --open opens the display's address once SITREP serves; started again
  while one runs on the port, it opens that one and exits, rather than
  stopping with "address in use". A restart after Settings saved leaves
  --open out, so the page already up is not given a second window.
- A browser that is missing or broken is said in the log, and the server
  goes on.
- sitrep.cmd starts the bundled Python first, then the py launcher, then
  python, each with --open, keeps the window open on an error, and has
  Windows line ends; SITREP.cs starts sitrep.cmd; install.ps1 builds
  SITREP.exe from that source with the icon, and wants Python 3.11.
- sitrep.ico holds every size Explorer asks for, 16 px to 256, drawn from
  the same picture as the PNGs.
- The portable zip (tools/build_windows_zip.py, with a stand-in for the
  embeddable Python) holds the program, sitrep.cmd, install.ps1, the
  launcher's source, BUILD.json, and the Python told to look in SITREP's
  folder; not the tests, nor the other tools, nor anything of this
  machine's (sitrep.toml, state).

Under Wine, 2026-12-12, the zip's own Python ran the demo, and a real
start saved a setting and came back with it: the restart Windows does by
starting a new process and waiting for it.
"""

import json
import logging
import os
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import desktop

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())

# --- the helpers ---

check("the local address: 0.0.0.0 is opened as localhost", desktop.local_url("0.0.0.0", 8095),
      "http://localhost:8095/")
check("  a host named is kept", desktop.local_url("192.0.2.7", 8000), "http://192.0.2.7:8000/")
check("a restart leaves --open out, and keeps the rest",
      desktop.restart_argv(["--open", "--port", "9000", "--receive-only"]), ["--port", "9000", "--receive-only"])
check("nothing on the port: not answering", desktop.answering("http://127.0.0.1:%d/" % _browser._free_port(), 1), False)


class Log(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


said = Log()
logging.getLogger("sitrep").addHandler(said)
got = []
desktop.open_page("http://localhost:1/", opener=lambda u: got.append(u) or True).join(5)
check("open_page hands the address to the browser", got, ["http://localhost:1/"])
desktop.open_page("http://localhost:2/", opener=lambda u: False).join(5)


def broken(u):
    raise OSError("no such program")


desktop.open_page("http://localhost:3/", opener=broken).join(5)
check("  no browser, or a broken one: said in the log, nothing raised",
      [line.split(";")[0] for line in said.lines],
      ["no browser to open http://localhost:2/ in", "could not open http://localhost:3/ in a browser (no such program)"])

# --- --open, in the program itself ---

record = TMP / "opened.txt"
fake = TMP / "fake_browser.py"
fake.write_text("import sys\nopen(%r, 'a').write(sys.argv[1] + '\\n')\n" % str(record))
env = dict(os.environ, BROWSER="%s %s %%s" % (sys.executable, fake))
toml = TMP / "sitrep.toml"
toml.write_text("")


def opened():
    return record.read_text().split() if record.exists() else []


port = _browser._free_port()
proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo", "--open", "--port", str(port),
                         "--config", str(toml)], cwd=str(ROOT), env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    url = "http://localhost:%d/" % port
    for _ in range(150):
        if opened():
            break
        time.sleep(0.2)
    check("--open: the display's address opened once it serves", opened(), [url])
    check("  and it answers there", desktop.answering(url), True)
    again = subprocess.run([sys.executable, str(ROOT / "sitrep.py"), "--open", "--port", str(port),
                            "--config", str(toml)], cwd=str(ROOT), env=env, capture_output=True, text=True,
                           timeout=60)
    check("started again while it runs: opens the one running, and exits cleanly",
          (again.returncode, opened(), "already running" in again.stderr), (0, [url, url], True))
    check("  the first is still serving", desktop.answering(url), True)
finally:
    proc.terminate()
    proc.wait(timeout=20)

# --- the Windows files ---

cmd = (ROOT / "sitrep.cmd").read_bytes()
text = cmd.decode("ascii")
check("sitrep.cmd has Windows line ends", (b"\r\n" in cmd, b"\n" not in cmd.replace(b"\r\n", b"")), (True, True))
check("  the bundled Python first, then py -3, then python, each with --open",
      [text.find(s) for s in ('"python\\python.exe" sitrep.py --open %*', "py -3 sitrep.py --open %*",
                              "python sitrep.py --open %*")] == sorted(
          text.find(s) for s in ('"python\\python.exe" sitrep.py --open %*', "py -3 sitrep.py --open %*",
                                 "python sitrep.py --open %*")) and "-1" not in str(
          [text.find(s) for s in ('"python\\python.exe" sitrep.py', "py -3 sitrep.py", "python sitrep.py")]), True)
check("  the window kept open on an error", ("if errorlevel 1" in text, "pause" in text), (True, True))
attr = subprocess.run(["git", "-C", str(ROOT), "check-attr", "text", "sitrep.cmd"], capture_output=True, text=True).stdout
check("  and git keeps it byte for byte, so a checkout or the zip has CRLF too (.gitattributes)",
      attr.strip().endswith("text: unset"), True)
cs = (ROOT / "tools/launcher/SITREP.cs").read_text()
check("SITREP.cs starts sitrep.cmd beside it, and names no other program",
      ('"sitrep.cmd"' in cs, "elmer" in cs.lower()), (True, False))
ps1 = (ROOT / "install.ps1").read_text()
check("install.ps1 builds SITREP.exe from that source, with the icon",
      ("tools\\launcher\\SITREP.cs" in ps1, "sitrep\\static\\icons\\sitrep.ico" in ps1, "/win32icon:" in ps1),
      (True, True, True))
check("  wants Python 3.11 or newer", "-lt 11" in ps1, True)
check("  and offers the Start Menu and the desktop", ("'Programs'" in ps1, "'Desktop'" in ps1), (True, True))
ignored = (ROOT / ".gitignore").read_text().split()
check("SITREP.exe and the zips are never committed", ("SITREP.exe" in ignored, "dist/" in ignored), (True, True))

ico = (ROOT / "sitrep/static/icons/sitrep.ico").read_bytes()
reserved, kind, count = struct.unpack("<HHH", ico[:6])
sizes = sorted((ico[6 + 16 * i] or 256) for i in range(count))
check("sitrep.ico: an icon file, with every size from 16 px to 256", (reserved, kind, sizes),
      (0, 1, [16, 20, 24, 32, 40, 48, 64, 128, 256]))

# --- the portable zip ---

sys.path.insert(0, str(ROOT / "tools"))
import build_windows_zip  # noqa: E402

embed = TMP / "python-embed.zip"
with zipfile.ZipFile(embed, "w") as z:
    z.writestr("python.exe", b"MZ stand-in")
    z.writestr("python312.zip", b"")
    z.writestr("python312._pth", "python312.zip\n.\n# import site\n")
zpath, short = build_windows_zip.build(TMP / "dist", "3.12.10", embed=str(embed), working_tree=True)
names = set(zipfile.ZipFile(zpath).namelist())
check("the zip is named for the build", (zpath.name.startswith("SITREP-windows-"), short), (True, "python312"))
check("  the program, its launcher, the installer and the launcher's source",
      all(n in names for n in ("sitrep.py", "sitrep/server.py", "sitrep/desktop.py", "sitrep.cmd", "install.ps1",
                               "tools/launcher/SITREP.cs", "sitrep/static/icons/sitrep.ico", "BUILD.json",
                               "sitrep.example.toml", "python/python.exe")), True)
check("  the license and the notice with it (Scott, 2026-12-12: GPLv3, with the NOTICE)",
      ("LICENSE" in names, "NOTICE" in names,
       zipfile.ZipFile(zpath).read("LICENSE").decode("utf-8").split("\n")[:2] if "LICENSE" in names else None),
      (True, True, ["                    GNU GENERAL PUBLIC LICENSE", "                       Version 3, 29 June 2007"]))
check("  nor the planning notes, the program's own documents kept",
      ([build_windows_zip.wanted(n) for n in ("P25-SEQUENCING-PLAN.md", "BOOT-SETUP-PLAN.md", "planning",
                                               "SETUP-LOG-SAINTPAUL.md")],
       [build_windows_zip.wanted(n) for n in ("DESIGN.md", "install.ps1", "launch.sh")],
       [n for n in names if "/" not in n and build_windows_zip.NOTES.search(n)]),
      ([False] * 4, [True] * 3, []))
check("  not the suite's installers, which are for Debian and Raspberry Pi OS",
      any(n.startswith("suite/") for n in names), False)
check("  not the tests, nor the other tools", (any(n.startswith("tests/") for n in names),
                                               sorted(n for n in names if n.startswith("tools/"))),
      (False, ["tools/launcher/SITREP.cs"]))
check("  nothing of this machine's", any(n in names or n.startswith("state/") for n in
                                         ("sitrep.toml", "sitrep.toml.bak")), False)
pth = zipfile.ZipFile(zpath).read("python/python312._pth").decode("ascii").split()
check("  its Python told to look in SITREP's folder, and to import site", pth,
      ["python312.zip", ".", "..", "import", "site"])
build = json.loads(zipfile.ZipFile(zpath).read("BUILD.json"))
check("  BUILD.json names the commit and the Python", (build["python"], build["kind"], bool(build["commit"])),
      ("3.12.10", "portable-windows", True))

finish()
