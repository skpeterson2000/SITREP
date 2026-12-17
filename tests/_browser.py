"""The smallest devtools client that will load a page and run a script in it,
for the tests of SITREP's page.

Copied from ELMER's tests/_browser.py (the two programs share no code), with
ELMER's own parts left out: its accounts and cookies and its test runner's
blocks of ports. The screenshots came back for USER-GUIDE.md's figures
(tools/guideshots.py), 2026-12-12. A page's script either
runs or it does not, and nothing short of a JavaScript engine can say
which. Pure Python - the websocket handshake, masked client frames, and a
handful of devtools calls - so the tests need nothing installed beyond the
Chromium a SITREP kiosk already runs.

    from _browser import evaluate
    value = evaluate("http://127.0.0.1:8095/", "picture.events.length")

Nothing here waits for ever: a page that stops answering fails the test
after ANSWER_S with a line that says so.
"""
import atexit, base64, functools, json, os, shutil, socket, struct, subprocess
import tempfile, threading, time, urllib.request
from pathlib import Path

ANSWER_S = 60.0             # the longest the browser may be silent before the test fails


class PageSilent(RuntimeError):
    """The browser stopped answering: the test fails rather than hangs."""


@functools.lru_cache(maxsize=None)
def available():
    """A Chromium-family browser that actually runs, or None. Asked once per
    script: the answer does not change, and on Linux asking runs the browser.

    Raspberry Pi OS has `chromium`. GitHub's Ubuntu runners have Google Chrome
    under its own name, and an Ubuntu `chromium-browser` that is a stub
    printing "install the snap" and exiting non-zero - so each candidate is
    asked for its version before it is trusted.
    """
    for name in ("chromium", "google-chrome-stable", "google-chrome", "chrome",
                 "chromium-browser"):
        path = shutil.which(name)
        if not path:
            continue
        try:
            ok = subprocess.run([path, "--version"], capture_output=True,
                                timeout=20).returncode == 0
        except Exception:
            ok = False
        if ok:
            return path
    # Windows: Edge is Chromium and is on every machine; Chrome may be. Both
    # sit at known paths, and neither is asked for its version - on Windows
    # that opens a tab in the browser the person is using, not a probe.
    if os.name == "nt":
        for env, tail in (("ProgramFiles(x86)", r"Microsoft\Edge\Application\msedge.exe"),
                          ("ProgramFiles", r"Microsoft\Edge\Application\msedge.exe"),
                          ("ProgramFiles", r"Google\Chrome\Application\chrome.exe"),
                          ("LocalAppData", r"Google\Chrome\Application\chrome.exe")):
            base = os.environ.get(env)
            if base and os.path.isfile(os.path.join(base, tail)):
                return os.path.join(base, tail)
    return None


def _free_port():
    """A port nothing is listening on, for a server or a browser to take."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def screenshot(url, out, js=None, width=1280, height=800, settle=1.0, clip=None, pad=0, gesture=False):
    """Load `url` as evaluate() does, run `js` to set the scene (a promise
    is awaited), and write a PNG of the page to `out`. With `clip`, a CSS
    selector, only that element and `pad` pixels round it, wherever the
    page put it; with clip="@rect", the box `js` returned, {x, y, width,
    height} in the page's pixels, for a figure that spans several
    elements. Returns what `js` returned."""
    return _run(url, js, width, height, settle, gesture, {"out": str(out), "clip": clip, "pad": pad})


def evaluate(url, js, width=1280, height=800, settle=1.0, gesture=False):
    """Load `url` in a headless Chromium, wait for it to load and `settle`
    seconds more, and return `js` evaluated in it (a promise is awaited).
    With `gesture`, `js` runs as if a person had just pressed something,
    so a page may start playing audio.

    One browser per test script, started by the first call and stopped when
    the script ends; each call gets a browser context of its own, closed
    after it. A launch that does not take - a cold Chromium now and then
    dies before it answers - is tried again on a fresh browser; a real
    failure fails the same way every time, and fails the test."""
    return _run(url, js, width, height, settle, gesture)


def _run(url, js, width, height, settle, gesture, shot=None):
    chromium = available()
    if not chromium:
        raise RuntimeError("no chromium on this machine")
    last = None
    with _lock:
        for attempt in range(3):
            browser = None
            try:
                browser = _shared(chromium, width, height)
                return browser.drive(url, width, height, js, settle, gesture, shot)
            except _LaunchFlake as exc:
                last = exc
                if browser is not None:
                    _forget(browser)
                time.sleep(0.5)
            except (PageSilent, OSError):
                if browser is not None:
                    _forget(browser)
                raise
    raise SystemExit(str(last) if last else "chromium never launched")


class _LaunchFlake(Exception):
    """Chromium did not come up this time; the launch is worth retrying."""


_lock = threading.RLock()
_browsers = {}                  # the one browser this script shares, under ""


def _shared(chromium, w, h):
    browser = _browsers.get("")
    if browser is not None and browser.alive():
        return browser
    if browser is not None:
        _forget(browser)
    browser = _Browser(chromium, _free_port(), w, h)
    _browsers[""] = browser
    return browser


def _forget(browser):
    for key, held in list(_browsers.items()):
        if held is browser:
            del _browsers[key]
    browser.close()


@atexit.register
def _close_all():
    for browser in list(_browsers.values()):
        browser.close()
    _browsers.clear()


class _Socket:
    """One devtools websocket: the browser's own, or one page's."""

    def __init__(self, port, path, url=""):
        self.url = url
        self.s = socket.create_connection(("127.0.0.1", port))
        self.s.settimeout(ANSWER_S)
        self.s.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
                        f"Connection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\n"
                        f"Sec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            try:
                chunk = self.s.recv(4096)
            except socket.timeout:
                raise PageSilent(f"the browser did not open its devtools socket in {ANSWER_S:.0f} s") from None
            if not chunk:
                raise PageSilent("the browser closed its devtools socket before the handshake")
            buf += chunk
        self.buf = buf.split(b"\r\n\r\n", 1)[1]
        self.next_id = 1
        # A native dialog - alert(), confirm(), prompt() - with nobody to
        # answer it takes headless Chromium's renderer down, and the test
        # would hang. Answered here with Cancel, the answer that changes
        # nothing, the moment it opens.
        self.dialogs = 0

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass

    def _send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        head = bytes([0x81])
        n = len(data)
        if n < 126: head += bytes([0x80 | n])
        elif n < 65536: head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else: head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _fill(self):
        try:
            chunk = self.s.recv(65536)
        except socket.timeout:
            raise PageSilent(f"the browser said nothing for {ANSWER_S:.0f} s: a script that "
                             f"never finished, or a page that never loaded ({self.url})") from None
        if not chunk:
            raise PageSilent(f"the browser closed the connection ({self.url})")
        self.buf += chunk

    def _recv(self):
        while len(self.buf) < 2:
            self._fill()
        n = self.buf[1] & 0x7F; off = 2
        if n == 126:
            while len(self.buf) < 4: self._fill()
            n = struct.unpack(">H", self.buf[2:4])[0]; off = 4
        elif n == 127:
            while len(self.buf) < 10: self._fill()
            n = struct.unpack(">Q", self.buf[2:10])[0]; off = 10
        while len(self.buf) < off + n:
            self._fill()
        payload, self.buf = self.buf[off:off + n], self.buf[off + n:]
        return json.loads(payload)

    def call(self, method, **params):
        ident = self.next_id
        self.next_id += 1
        self._send({"id": ident, "method": method, "params": params})
        while True:
            msg = self._recv()
            if msg.get("method") == "Page.javascriptDialogOpening":
                self.dialogs += 1
                self._send({"id": 900000 + self.dialogs, "method": "Page.handleJavaScriptDialog",
                            "params": {"accept": False}})
                continue
            if msg.get("method") == "Inspector.targetCrashed":
                raise RuntimeError("the page crashed under the test")
            if msg.get("id") == ident:
                if "error" in msg and method.startswith("Target."):
                    raise _LaunchFlake(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", msg)


def _profile_base(chromium):
    """Where a throwaway profile goes: the system's temporary folder, except
    for a browser that is a snap (Ubuntu's chromium is), which has a /tmp of
    its own, private, under /tmp/snap-private-tmp. A profile made in our /tmp
    was written into the snap's: ours stayed empty, our rmtree removed the
    empty folder, and the profile - about 280 files - stayed in the snap's
    until a reboot. A suite run left some 20,000 there, and the runs of a
    few weeks filled /tmp's million inodes on 2026-12-02, so that nothing
    could be made in /tmp at all. A snap can write in ~/snap/<name>/common,
    and so can we, so the profile goes there and is thrown away whole."""
    if chromium and (str(chromium).startswith("/snap/") or os.path.realpath(chromium) == "/usr/lib/snapd/snapd"):
        base = Path.home() / "snap" / Path(chromium).name / "common"
        try:
            base.mkdir(parents=True, exist_ok=True)
            return str(base)
        except OSError:
            pass
    return None


class _Browser:
    """A headless Chromium, and the pages it is asked to drive."""

    def __init__(self, chromium, port, w, h):
        self.port = port
        # A profile of its own, thrown away after: a headless browser sharing
        # the profile of the one the person is using would be a tab in their
        # face on Windows, and a locked profile elsewhere. Made where we can
        # see it to throw it away (_profile_base). Its passwords are kept in
        # the profile (--password-store=basic), never the desktop's keyring:
        # on a Pi with no keyring yet, each test's browser put a "choose a
        # password for the new keyring" box on the kiosk's screen (2026-12-10).
        self.profile = tempfile.mkdtemp(prefix="sitrep-browser-", dir=_profile_base(chromium))
        self.proc = subprocess.Popen(
            [chromium, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--disable-dev-shm-usage", f"--remote-debugging-port={port}",
             f"--user-data-dir={self.profile}", "--no-first-run", "--password-store=basic",
             f"--window-size={w},{h}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.sock = None
        # Unset until it answers. A Chromium that quits before answering
        # leaves the loop by its break, not its end, and that was an
        # UnboundLocalError, which the caller does not retry, rather than a
        # launch flake, which it does.
        version = None
        for _ in range(200):          # a cold Chromium on a Pi can take 30 s to answer
            try:
                version = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version"))
                break
            except Exception:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.2)
        if not version:
            quit_early = self.proc.poll() is not None
            self.close()
            raise _LaunchFlake("chromium quit before it answered on the debugging port" if quit_early
                               else "chromium never answered on the debugging port")
        self.sock = _Socket(port, version["webSocketDebuggerUrl"].split(f":{port}", 1)[1])

    def alive(self):
        return self.proc.poll() is None and self.sock is not None

    def stopped(self):
        """Has the browser's process ended? For the test of close()."""
        return self.proc.poll() is not None

    def close(self):
        # Asked to close over its own devtools socket first, and only then
        # signalled. A signal is not always ours to send: a snap's Chromium
        # is confined, and from a confined shell (a sandbox, another snap)
        # terminate() is refused with PermissionError. That error used to
        # end close() there, at exit, so the browser ran on and its profile
        # stayed: 22 browsers and 23 profiles after a day's test runs,
        # 2026-12-16. Asking needs no permission, and whatever a signal
        # says, the profile is still thrown away below.
        asked = False
        if self.sock is not None:
            try:
                self.sock._send({"id": 999999, "method": "Browser.close"})
                asked = True
            except OSError:
                pass
            self.sock.close()
            self.sock = None
        if asked:
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        if self.proc.poll() is None:
            try:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass                # not ours to signal, or deaf to it: said by stopped()
        # On Windows the browser's own children hold files in the profile
        # for a moment after it has gone, and a file in use cannot be
        # removed there, so one try left the profile in %TEMP% - which
        # test_browser_profile caught on CI's Windows runner. Tried again
        # for a few seconds, until it is gone.
        for _ in range(40):
            shutil.rmtree(self.profile, ignore_errors=True)
            if not os.path.exists(self.profile):
                break
            time.sleep(0.25)

    def drive(self, url, w, h, js, settle, gesture=False, shot=None):
        # A context of its own for this call - cookies, storage and cache as
        # separate as a fresh profile - and a page in it, both closed after.
        context = self.sock.call("Target.createBrowserContext", disposeOnDetach=False)["browserContextId"]
        target = None
        page = None
        try:
            target = self.sock.call("Target.createTarget", url="about:blank", browserContextId=context,
                                    width=w, height=h)["targetId"]
            # A page that closes as it is opened, before anything has been
            # asked of it, is the browser not bringing it up - under a busy
            # machine, now and then - and is worth a fresh browser and another
            # go, as a launch that never answered is. Nothing has happened on
            # the page yet, so trying again cannot do anything twice.
            try:
                page = _Socket(self.port, f"/devtools/page/{target}", url)
                page.call("Page.enable")
            except (PageSilent, OSError) as exc:
                raise _LaunchFlake(f"the page did not open: {exc}") from None
            return _drive(page, url, w, h, js, settle, gesture, shot)
        finally:
            if page is not None:
                page.close()
            try:
                if target:
                    self.sock.call("Target.closeTarget", targetId=target)
                self.sock.call("Target.disposeBrowserContext", browserContextId=context)
            except (PageSilent, OSError, _LaunchFlake, RuntimeError):
                pass


def _drive(page, url, w, h, js, settle, gesture=False, shot=None):
    # Up to the page being loaded, a broken connection is the browser, not
    # the test - Chromium under a busy machine now and then resets a page as
    # it loads - and loading it again is what a reload does, with the test's
    # own script not yet run. So it is a launch that did not take, and is
    # tried again on a fresh browser. After this, a failure is the test's.
    try:
        _load(page, url, w, h)
    except (PageSilent, OSError) as exc:
        raise _LaunchFlake(f"the page did not load: {exc}") from None
    return _after_load(page, js, settle, gesture, shot)


def _load(page, url, w, h):
    page.call("Page.enable")
    page.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
    page.call("Page.navigate", url=url)
    # The page is loaded before it is settled. `settle` was a plain sleep,
    # so it was buying two things at once - waiting for the scripts to
    # arrive, and waiting for whatever the page does afterwards - and on a
    # machine busy running the rest of the suite the first of those ate the
    # whole budget. A test would then call a function the page had not
    # finished defining and report the page as broken: "antennaFields is
    # not defined", twelve dead calculators, one slow load. Loading is
    # waited for now, up to fifteen seconds, and `settle` is spent on what
    # it was meant for. Tests that wait for their own function as well lose
    # nothing by it.
    waited = 0.0
    while waited < 15.0:
        ready = page.call("Runtime.evaluate", returnByValue=True, expression="document.readyState")
        if (ready.get("result") or {}).get("value") == "complete":
            break
        time.sleep(0.1)
        waited += 0.1


def _after_load(page, js, settle, gesture=False, shot=None):
    time.sleep(settle)
    value = None
    if js:
        got = page.call("Runtime.evaluate", expression=js, returnByValue=True, awaitPromise=True,
                        userGesture=bool(gesture))
        if got.get("exceptionDetails"):
            value = "EXCEPTION " + str(got["exceptionDetails"].get("text"))
        else:
            value = (got.get("result") or {}).get("value")
    if shot:
        _capture(page, shot, value)
    return value


def _capture(page, shot, value=None):
    """The page, or the element shot["clip"] names, as a PNG in shot["out"].
    Where the element sits is asked of the page rather than guessed at."""
    args = {"format": "png"}
    if shot.get("clip") == "@rect":
        r = value if isinstance(value, dict) else None
        if not r or r.get("width", 0) < 2 or r.get("height", 0) < 2:
            raise RuntimeError("the scene gave no box to crop to: %r" % (value,))
        pad = shot.get("pad") or 0
        args["clip"] = {"x": max(0, r["x"] - pad), "y": max(0, r["y"] - pad),
                        "width": r["width"] + 2 * pad, "height": r["height"] + 2 * pad, "scale": 1}
        args["captureBeyondViewport"] = False     # a clip lies in the window; True re-lays the page out and moves a dialog
    elif shot.get("clip"):
        box = page.call("Runtime.evaluate", returnByValue=True, expression=(
            "(() => { const el = document.querySelector(" + json.dumps(shot["clip"]) + ");"
            " if (!el) return null; const r = el.getBoundingClientRect();"
            " return {x: r.x + window.scrollX, y: r.y + window.scrollY,"
            " width: r.width, height: r.height}; })()"))
        r = (box.get("result") or {}).get("value")
        if not r or r["width"] < 2 or r["height"] < 2:
            raise RuntimeError("nothing on the page to crop to: %s" % shot["clip"])
        pad = shot.get("pad") or 0
        args["clip"] = {"x": max(0, r["x"] - pad), "y": max(0, r["y"] - pad),
                        "width": r["width"] + 2 * pad, "height": r["height"] + 2 * pad, "scale": 1}
        args["captureBeyondViewport"] = False     # a clip lies in the window; True re-lays the page out and moves a dialog
    got = page.call("Page.captureScreenshot", **args)
    Path(shot["out"]).write_bytes(base64.b64decode(got["data"]))
