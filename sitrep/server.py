"""The phone page: the latest SITREP over HTTP, plus a collector thread.

Standard library only (http.server), so a Pi Zero carries no web framework.
On the Pi's own hotspot a phone opens http://<pi>:8080/ and reads the last
SITREP whether or not the Pi has had internet since; the page always says
how old it is.

  GET  /            the Brief
  GET  /full        the Full report
  GET  /flash       the latest FLASH SITREP
  GET  /report/N    any SITREP by number
  GET  /sitrep.json the record
  GET  /api/alert   {"latest": newest FLASH number}, for the page's alert tone
  GET  /api/health  "ok"
  POST /refresh     collect and issue a new SITREP in the background

A third thread runs the measured sentinels every few minutes and sends any
push notifications that were waiting for a network.
"""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import alert, config, pipeline, render, sentinels, store
from .logs import log

_notice = {"text": None}


def _set_notice(text):
    _notice["text"] = text


class Handler(BaseHTTPRequestHandler):
    server_version = "SITREP"

    def log_message(self, fmt, *args):
        log.debug("http %s " + fmt, self.address_string(), *args)

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            path = self.path.split("?")[0]
            if path == "/api/health":
                return self._send(200, "ok", "text/plain")
            if path == "/api/alert":
                latest = store.last_report(flash=True)
                return self._send(200, json.dumps({"latest": latest and latest["identification"]["report_number"]}),
                                  "application/json")
            if path.startswith("/report/"):
                try:
                    record = store.report(int(path.rsplit("/", 1)[1]))
                except ValueError:
                    record = None
                if record is None:
                    return self._send(404, "no such SITREP", "text/plain")
            elif path == "/flash":
                record = store.last_report(flash=True)
                if record is None:
                    return self._send(404, "no FLASH SITREP has been issued", "text/plain")
            else:
                record = store.last_report()
            if path == "/sitrep.json":
                return self._send(200 if record else 404, json.dumps(record), "application/json")
            if path not in ("/", "/full", "/flash") and not path.startswith("/report/"):
                return self._send(404, "not here", "text/plain")
            notice = "A new SITREP is being prepared; reload in a minute." if pipeline.busy() else _notice["text"]
            if record is None:
                return self._send(200, _empty_page(notice))
            page_alert = "page" in config.settings()["alert"]["channels"]
            self._send(200, render.html_page(record, full=(path == "/full"), notice=notice,
                                             collection=_collection(), flashes=store.recent_flashes(24),
                                             page_alert=page_alert))
        except Exception:  # noqa: BLE001 - one bad request must not take the server down
            log.exception("error serving %s", self.path)
            self._send(500, "SITREP could not render this page; the log has the details.", "text/plain")

    def do_POST(self):
        if self.path.split("?")[0] != "/refresh":
            return self._send(404, "not here", "text/plain")
        if not pipeline.busy():
            threading.Thread(target=_refresh, daemon=True, name="refresh").start()
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()


def _collection():
    lc = store.last_collection()
    return {"last_ok": lc and lc["last_ok"], "failures": lc["failures"] if lc else []}


def _refresh():
    log.info("refresh requested from the page")
    t0 = time.monotonic()
    try:
        pipeline.collect()
        record, reason = pipeline.issue()
        _set_notice(None if record else "No new SITREP: %s." % reason)
        if record:
            log.info("refresh done in %.0f s: SITREP %d", time.monotonic() - t0,
                     record["identification"]["report_number"])
    except Exception:  # noqa: BLE001 - a refresh failing leaves the last SITREP standing
        log.exception("refresh failed after %.0f s", time.monotonic() - t0)
        _set_notice("The refresh failed; the SITREP below is the last good one.")


def _collector(every_min, issue_hours):
    """Collect every `every_min` minutes; issue a SITREP every `issue_hours`.
    Logs a failure once, not once per pass, until a pass succeeds again."""
    failing = 0
    last_issue = time.monotonic()
    passes = 0
    while True:
        passes += 1
        t0 = time.monotonic()
        try:
            pipeline.collect()
            if issue_hours and time.monotonic() - last_issue >= issue_hours * 3600:
                log.info("%.0f hours since the last scheduled SITREP; issuing", issue_hours)
                pipeline.issue()
                last_issue = time.monotonic()
            if failing:
                log.info("collector recovered after %d failed pass%s", failing, "" if failing == 1 else "es")
            failing = 0
        except Exception:  # noqa: BLE001 - the collector must outlive a bad pass
            failing += 1
            if failing == 1:
                log.exception("collection pass %d failed; will keep trying every %d min", passes, every_min)
            else:
                log.debug("collection pass %d failed again (%d in a row)", passes, failing)
        log.debug("collector pass %d took %.1f s; next in %d min", passes, time.monotonic() - t0, every_min)
        time.sleep(every_min * 60)


def _sentinel_loop():
    """Poll the measured sentinels and flush waiting pushes, every few minutes.
    A failing pass is logged once, then quietly retried until it recovers."""
    failing = 0
    while True:
        minutes = 5.0
        try:
            minutes = float(config.settings()["sentinel"]["every_minutes"])
            fired = sentinels.check()
            sent = alert.flush()
            if sent:
                log.info("%d waiting push notification%s delivered", sent, "" if sent == 1 else "s")
            if fired:
                log.warning("%d sentinel event%s fired", len(fired), "" if len(fired) == 1 else "s")
            if failing:
                log.info("sentinel loop recovered after %d failed pass%s", failing, "" if failing == 1 else "es")
            failing = 0
        except Exception:  # noqa: BLE001 - the sentinel watch must outlive any one bad pass
            failing += 1
            if failing == 1:
                log.exception("sentinel pass failed; retrying every %.0f min", minutes)
            else:
                log.debug("sentinel pass failed again (%d in a row)", failing)
        time.sleep(max(1.0, minutes) * 60)


def _empty_page(notice):
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>SITREP</title><body style="font:17px system-ui;max-width:640px;margin:auto;padding:16px">'
            '<h1>SITREP</h1><p>No SITREP has been issued yet.</p>%s'
            '<form method="post" action="/refresh"><button>Prepare the first SITREP</button></form>'
            % ("<p><i>%s</i></p>" % notice if notice else ""))


def _addresses(host):
    """Where a phone can reach this server, for the startup log line."""
    if host not in ("0.0.0.0", ""):
        return [host]
    found = ["127.0.0.1"]
    try:
        # A UDP "connect" sends nothing; it only asks the OS which address
        # would be used, which is the LAN or hotspot address a phone needs.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            found.append(s.getsockname()[0])
    except OSError as exc:
        log.debug("could not work out the LAN address: %s", exc)
    return found


def serve(host, port, every_min=60, issue_hours=12):
    """Run until interrupted. Returns a reason if the server could not start."""
    try:
        httpd = ThreadingHTTPServer((host, port), Handler)
    except OSError as exc:
        log.error("cannot serve on %s:%d: %s", host, port, exc)
        return "port %d: %s" % (port, exc)
    threading.Thread(target=_collector, args=(every_min, issue_hours), daemon=True, name="collector").start()
    threading.Thread(target=_sentinel_loop, daemon=True, name="sentinels").start()
    log.info("SITREP serving on port %d (collect every %d min, issue every %s h); open %s", port, every_min,
             issue_hours or "-", ", ".join("http://%s:%d/" % (a, port) for a in _addresses(host)))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log.info("stopping")
    finally:
        httpd.server_close()
    return None
