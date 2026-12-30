"""Build the portable SITREP for Windows: one zip, unzip anywhere, double-click.

What is in it: the program as committed (git archive, so nothing of this
machine's: no sitrep.toml, no state, no .git), the official embeddable
Python from python.org, and sitrep.cmd, which starts that Python and opens
SITREP in the browser once it is serving. SITREP needs only Python's
standard library, so the embeddable Python is the whole of what it needs:
no Python to install, no administrator rights, no execution policy to get
past. install.ps1 is in the zip too, for SITREP.exe with its icon and the
Start Menu and desktop shortcuts, which a zip cannot make by itself.

Why a zip and not a downloaded .exe: an unsigned .exe from the internet
gets Windows' "unrecognized app" screen, and the way past it is hidden on
purpose. The embeddable Python is signed by the Python Software
Foundation, and a zip is a zip. (ELMER's portable build, 2026, made the
same choice for the same reason.)

    python3 tools/build_windows_zip.py
    ... --out dist                 where the zip goes (default dist/)
    ... --python 3.12.10           which embeddable Python
    ... --embed FILE               an embeddable zip already here, not fetched
    ... --working-tree             this checkout's files as they are, committed
                                   or not (git's ignored files left out): to
                                   try a change on Windows before committing it

Runs on Linux or Windows, from the checkout, with git. The embeddable zip
is fetched once from python.org and kept in ~/.cache/sitrep-build/.
BUILD.json in the zip names the commit it was made from.
"""

import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "SITREP"
PYTHON = "3.12.10"          # the last 3.12 python.org built for Windows; SITREP needs 3.11 or newer
EMBED_URL = "https://www.python.org/ftp/python/{v}/python-{v}-embed-amd64.zip"
CACHE = Path.home() / ".cache" / "sitrep-build"
# The tests and the tooling are not the program; the launcher's source is,
# since install.ps1 builds SITREP.exe from it. suite/ installs SongBird and
# OP25 on Debian and Raspberry Pi OS, and does nothing on Windows.
DROP = ("tests", ".github", "suite")
KEEP_TOOLS = ("tools/launcher",)
# Notes for whoever works on it, not for whoever runs it (Scott,
# 2026-12-12: "leave the planning notes out of the zips"): a file at the
# top of the checkout whose name says plan, or a setup log.
NOTES = re.compile(r"plan|setup-log", re.IGNORECASE)


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def wanted(name):
    """Whether a file of the checkout goes in: not the tests, nor the
    planning notes, and of the tools only the launcher's source."""
    top = name.split("/")[0]
    if top in DROP or ("/" not in name and NOTES.search(name)):
        return False
    return top != "tools" or any(name.startswith(k + "/") for k in KEEP_TOOLS)


def committed(dest, working_tree=False):
    """The program as committed (or, with working_tree, as it is in this
    checkout), less the tests and the tools."""
    if working_tree:
        names = git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()
        for name in names:
            src = ROOT / name
            if wanted(name) and src.is_file():
                (dest / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest / name)
        return
    raw = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", "HEAD"], check=True,
                         capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for m in tar.getmembers():
            if m.isfile() and wanted(m.name):
                if sys.version_info >= (3, 12):
                    tar.extract(m, dest, filter="data")
                else:
                    tar.extract(m, dest)


def embeddable(version, given=None):
    """The embeddable Python's zip: the one given, the cached one, or fetched."""
    if given:
        return Path(given)
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / ("python-%s-embed-amd64.zip" % version)
    if not path.exists():
        url = EMBED_URL.format(v=version)
        print("  fetching", url)
        part = path.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as f:
            shutil.copyfileobj(r, f)
        part.replace(path)
    return path


def add_python(build, embed_zip):
    """The embeddable Python in python/, told where to look: its own zip of
    the standard library, its own folder, and SITREP's folder above it."""
    pydir = build / "python"
    with zipfile.ZipFile(embed_zip) as z:
        z.extractall(pydir)
    pths = list(pydir.glob("python3*._pth"))
    if len(pths) != 1 or not (pydir / "python.exe").exists():
        raise SystemExit("%s does not look like an embeddable Python (no python.exe, or not one ._pth)" % embed_zip)
    short = pths[0].stem                        # python312
    pths[0].write_text("%s.zip\n.\n..\nimport site\n" % short, encoding="ascii")
    return short


def build(out, version, embed=None, working_tree=False):
    commit = git("rev-parse", "--short", "HEAD") + ("-dirty" if working_tree else "")
    with tempfile.TemporaryDirectory() as tmp:
        b = Path(tmp) / NAME
        b.mkdir()
        committed(b, working_tree)
        short = add_python(b, embeddable(version, embed))
        (b / "BUILD.json").write_text(json.dumps({
            "commit": commit, "subject": git("log", "-1", "--format=%s"), "date": git("log", "-1", "--format=%cs"),
            "built": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
            "python": version, "kind": "portable-windows"}, indent=2) + "\n", encoding="utf-8")
        out.mkdir(parents=True, exist_ok=True)
        zpath = out / ("%s-windows-%s.zip" % (NAME, commit))
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for f in sorted(b.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(b).as_posix())
    return zpath, short


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--python", default=PYTHON)
    ap.add_argument("--embed", help="an embeddable Python zip already on this machine")
    ap.add_argument("--working-tree", action="store_true", help="this checkout's files, committed or not")
    args = ap.parse_args(argv)
    zpath, short = build(Path(args.out), args.python, args.embed, args.working_tree)
    print("  %s  (%.1f MB, %s)" % (zpath, zpath.stat().st_size / 1e6, short))
    print("  Unzip it anywhere and double-click sitrep.cmd; install.ps1 adds SITREP.exe and the shortcuts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
