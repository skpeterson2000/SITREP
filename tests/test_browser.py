"""tests/_browser.py: the headless Chromium the page tests share is stopped
when a test is done with it, and its throwaway profile removed.

Found 2026-12-16: after a day's test runs from a confined shell, 22
headless Chromiums were still running and 23 profiles were still in
~/snap/chromium/common. The browser is a snap there, a signal to it from
a confined process is refused, and that PermissionError ended close()
before the profile was removed. Proves:

- close() ends the browser and removes its profile;
- it does so when the browser may not be signalled at all (terminate and
  kill made to refuse, as they do there): it is asked to close over its
  own devtools socket, which needs no permission;
- a browser that never came up is closed without an error, and its
  profile removed, when it may not be signalled either.

Skipped where there is no Chromium.
"""

import os

from _check import check, finish

import _browser

chromium = _browser.available()
if not chromium:
    print("skipped: no Chromium here")
else:
    b = _browser._Browser(chromium, _browser._free_port(), 800, 600)
    profile = b.profile
    check("a browser came up, with a profile of its own", (b.alive(), os.path.isdir(profile)), (True, True))
    b.close()
    check("close(): the browser has ended and its profile is gone", (b.stopped(), os.path.exists(profile)),
          (True, False))

    def refuse(*a, **k):
        raise PermissionError(13, "Permission denied")

    b = _browser._Browser(chromium, _browser._free_port(), 800, 600)
    profile = b.profile
    b.proc.terminate = b.proc.kill = b.proc.send_signal = refuse
    try:
        b.close()
        said = None
    except Exception as e:      # the failure this test is for
        said = repr(e)
    check("a browser that may not be signalled: close() raises nothing", said, None)
    check("  it was asked to close, and did; its profile is gone", (b.stopped(), os.path.exists(profile)),
          (True, False))

    b = _browser._Browser(chromium, _browser._free_port(), 800, 600)
    profile = b.profile
    b.sock.close()
    b.sock = None               # as when it never answered on its port
    real = b.proc.terminate
    b.proc.terminate = refuse
    try:
        b.close()
        said = None
    except Exception as e:
        said = repr(e)
    check("one that cannot be asked or signalled: still no error, and its profile is removed",
          (said, os.path.exists(profile)), (None, False))
    # This one is still running, by design. Ended the way that needs no
    # permission, on a fresh socket, so the test leaves nothing behind.
    import json, shutil, urllib.request
    try:
        ws = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/version" % b.port))["webSocketDebuggerUrl"]
        s = _browser._Socket(b.port, ws.split(":%d" % b.port, 1)[1])
        s._send({"id": 1, "method": "Browser.close"})
        s.close()
        b.proc.wait(timeout=10)
    except Exception:
        try:
            real()
        except Exception:
            pass
    shutil.rmtree(profile, ignore_errors=True)
    check("  (and the test's own last browser is ended too)", b.stopped(), True)

finish()
