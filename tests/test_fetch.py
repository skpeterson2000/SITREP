"""Fetching from a server that hangs when gzip is offered.

KARE 11's server, on 2026-12-09, answered an HTTP/1.1 request in 0.3 s
without Accept-Encoding: gzip and never with it, from the Pi and the dev
box alike, so its feed stayed down. Proves that fetch.get tries once more
without gzip after a timeout; that the host is then asked plainly at once,
without waiting out another timeout; that the log says so once; that a
server that hangs either way is still a FetchError naming the timeout;
that a caller's own Accept-Encoding is never taken away; and that a gzip
answer is still unpacked. The server is on this machine, with a short
timeout; nothing touches the network.
"""

import gzip
import http.server
import logging
import threading
import time

from _check import check, finish

from sitrep import fetch


class Handler(http.server.BaseHTTPRequestHandler):
    seen = []           # (path, Accept-Encoding) per request

    def do_GET(self):
        enc = self.headers.get("Accept-Encoding")
        Handler.seen.append((self.path, enc))
        hang = self.path == "/hangs" or (self.path == "/kare" and "gzip" in (enc or ""))
        if hang:
            time.sleep(1.5)     # past the test's timeout
            return
        body = b"<rss>plain</rss>"
        self.send_response(200)
        if self.path == "/gz" and enc and "gzip" in enc:
            body = gzip.compress(body)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


lines = Lines()
logging.getLogger("sitrep.fetch").addHandler(lines)

web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
web.daemon_threads = True
threading.Thread(target=web.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % web.server_address[1]
T = 0.5

check("an ordinary server: gzip offered and unpacked", (fetch.get(base + "/gz", timeout=T),
      Handler.seen[-1]), (b"<rss>plain</rss>", ("/gz", "gzip")))

Handler.seen.clear()
check("a server that hangs on gzip: the feed comes in", fetch.get(base + "/kare", timeout=T),
      b"<rss>plain</rss>")
check("  asked with gzip, then once without", Handler.seen, [("/kare", "gzip"), ("/kare", "identity")])
check("  and the log says so", [x for x in lines.lines if "gzip" in x],
      ["127.0.0.1 answers only when gzip is not offered; asking it plainly from now on"])
Handler.seen.clear()
fetch.get(base + "/kare", timeout=T)
check("the next fetch from that host asks plainly at once", Handler.seen, [("/kare", "identity")])
check("  and the log does not say it again", len([x for x in lines.lines if "gzip" in x]), 1)

fetch._plain.clear()
Handler.seen.clear()
try:
    fetch.get(base + "/hangs", timeout=T)
    why = ""
except fetch.FetchError as e:
    why = str(e)
check("a server that hangs either way is down, and says it timed out",
      ("cannot reach" in why and "timed out" in why, len(Handler.seen)), (True, 2))
check("  and is not marked as plain", fetch._plain, set())

Handler.seen.clear()
try:
    fetch.get(base + "/kare", headers={"Accept-Encoding": "gzip, br"}, timeout=T)
except fetch.FetchError:
    pass
check("a caller's own Accept-Encoding is never taken away", Handler.seen, [("/kare", "gzip, br")])

web.shutdown()
finish()
