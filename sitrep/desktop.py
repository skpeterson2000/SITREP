"""What a double-click needs: the page opened in the browser, once.

The Windows launcher (sitrep.cmd, and SITREP.exe that starts it) runs
sitrep.py --open, so a double-click ends in a browser window on the display
and not in a console saying where to go. Double-clicked again while SITREP
runs, the port is taken: rather than stop with "address in use", it opens
the page of the SITREP already there and exits.

Standard library only, like the rest of SITREP.
"""

import json
import logging
import threading
import urllib.request
import webbrowser

log = logging.getLogger("sitrep")


def local_url(host, port):
    """The address a browser on this machine opens."""
    return "http://%s:%d/" % ("localhost" if host in ("0.0.0.0", "", "::") else host, port)


def answering(url, timeout=2.0):
    """True when a SITREP answers at url: its /api/settings is JSON."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/settings", timeout=timeout) as r:
            json.loads(r.read().decode("utf-8"))
        return True
    except (OSError, ValueError):
        return False


def open_page(url, opener=None):
    """Open url in this machine's browser, on a thread of its own, so a
    slow browser start never holds the server. The log says if it could not."""
    opener = opener or webbrowser.open

    def go():
        try:
            if not opener(url):
                log.warning("no browser to open %s in; open it by hand", url)
        except Exception as e:      # a broken browser setting must not stop the server
            log.warning("could not open %s in a browser (%s); open it by hand", url, e)
    t = threading.Thread(target=go, name="open-page", daemon=True)
    t.start()
    return t


def restart_argv(argv):
    """The arguments to start again with after Settings saved: the same,
    less --open, so the browser already showing the page is not given a
    second one."""
    return [a for a in argv if a != "--open"]
