"""Reporting on GhostNet: only by a person pressing send, only from allowed
displays, within the limits unless emergency operation is on.

Proves that a report goes to GHOST's send endpoint with the group in
front; that a display not in report.allow_from cannot transmit or switch
emergency operation; that @GSTFLASH needs its own confirmation; that the
severity floor, the once-per-event rule and the hourly cap hold, and that
the emergency switch lifts them and turns itself off; that a send GHOST
refuses does not count; that every send and refusal is logged with its
text; and that over HTTP another site's page cannot make the station
transmit. Nothing here is on a timer: there is no code path that sends
without a request.
"""

import json
import logging
import socket
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

from sitrep import config, report, server
from sitrep.events import Event, Store

logging.disable(logging.CRITICAL)

T0 = 1_800_000_000.0
now = {"t": T0}
handed = []
ghost_says = {"error": None}


def poster(url, obj, **_):
    handed.append((url, obj["text"]))
    if ghost_says["error"]:
        return {"error": ghost_says["error"]}
    return {"sent": obj["text"]}


def refused(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except report.Refused as e:
        return str(e)
    return "SENT"


state = Path(tempfile.mkdtemp())
cfg = dict(config.DEFAULTS["report"], enabled=True, groups=["@GHOSTNET", "@GNUSAIA"],
           max_per_hour=2, emergency_minutes=30)
r = report.Reporter(cfg, "http://127.0.0.1:5200/", state, clock=lambda: now["t"], poster=poster)
EV = {"key": "nws:1", "title": "Flood Warning", "place": "Keokuk, IA; Lee, IA",
      "source": "nws", "severity": 3}
MINOR = dict(EV, key="nws:2", severity=1)

check("suggested line", report.compose(EV), "FLOOD WARNING KEOKUK, IA PER NWS")
HEARD = {"key": "ghost:1", "source": "ghost", "place": "DEMO3", "severity": 4,
         "title": "DEMO3 @GSTFLASH LEVEE BREACH NORTH OF TOWN, LEAVE LOW GROUND"}
check("a heard GhostNet line: what was said, and from whom", report.compose(HEARD),
      "LEVEE BREACH NORTH OF TOWN, LEAVE LOW GROUND, HEARD FROM DEMO3")
check("and it fits with a group in front", len("@GHOSTNET " + report.compose(HEARD)) <= 80, True)
check("only what JS8 carries", report.clean("Fire @ 5th & Main — évacuate!"), "FIRE 5TH MAIN EVACUATE!")

check("a wall display may not transmit",
      refused(r.send, "192.168.1.50", "@GHOSTNET", "TEST", event=EV).startswith("this display may not"), True)
check("nor switch emergency operation",
      refused(r.set_emergency, True, "192.168.1.50").startswith("this display may not"), True)
check("a group not listed is refused",
      refused(r.send, "127.0.0.1", "@GNUSATX", "TEST", event=EV).endswith("report.groups"), True)
check("FLASH needs its confirmation",
      "confirm it as FLASH" in refused(r.send, "127.0.0.1", "@GSTFLASH", "BRIDGE OUT"), True)
check("too long for the band",
      "max_chars" in refused(r.send, "127.0.0.1", "@GHOSTNET", "X" * 80), True)
check("below the severity floor",
      refused(r.send, "127.0.0.1", "@GHOSTNET", "FROST", event=MINOR), "this event is below report.min_severity")
check("nothing reached GHOST yet", handed, [])

ans = r.send("127.0.0.1", "@gnusaia", "flood warning keokuk", event=EV)
check("sent, group in front, upper case", ans, {"sent": "@GNUSAIA FLOOD WARNING KEOKUK", "emergency": False})
check("handed to GHOST's send endpoint", handed[-1],
      ("http://127.0.0.1:5200/api/js8/send", "@GNUSAIA FLOOD WARNING KEOKUK"))
check("an event goes out once",
      refused(r.send, "127.0.0.1", "@GHOSTNET", "AGAIN", event=EV), "this event has already been reported")

ghost_says["error"] = "JS8Call is not running"
check("GHOST's refusal is the operator's answer",
      refused(r.send, "127.0.0.1", "@GHOSTNET", "ROADS CLOSED"), "GHOST did not take it: JS8Call is not running")
ghost_says["error"] = None
check("and does not count against the hour", r.status("127.0.0.1")["sent_this_hour"], 1)

r.send("127.0.0.1", "@GHOSTNET", "ROADS CLOSED")
check("the hourly cap holds",
      "max_per_hour" in refused(r.send, "127.0.0.1", "@GHOSTNET", "THIRD"), True)

# --- emergency operation ---
r.set_emergency(True, "127.0.0.1")
check("emergency is on", r.status("127.0.0.1")["emergency"], True)
check("lifts the cap", r.send("127.0.0.1", "@GHOSTNET", "THIRD")["emergency"], True)
check("lifts once-per-event", "sent" in r.send("127.0.0.1", "@GHOSTNET", "UPDATE", event=EV), True)
check("lifts the severity floor", "sent" in r.send("127.0.0.1", "@GHOSTNET", "FROST", event=MINOR), True)
check("still not from a wall display",
      refused(r.send, "192.168.1.50", "@GHOSTNET", "X").startswith("this display may not"), True)
check("FLASH still needs its confirmation",
      "confirm it as FLASH" in refused(r.send, "127.0.0.1", "@GSTFLASH", "X"), True)
check("FLASH sent when confirmed",
      r.send("127.0.0.1", "@GSTFLASH", "BRIDGE OUT HWY 7", flash_confirmed=True)["sent"],
      "@GSTFLASH BRIDGE OUT HWY 7")
now["t"] += 31 * 60
check("turns itself off", r.emergency(), False)
check("and the cap is back", "max_per_hour" in refused(r.send, "127.0.0.1", "@GHOSTNET", "X"), True)

rows = [json.loads(x) for x in (state / "reports.jsonl").read_text().splitlines()]
check("every send logged with its text",
      [x["text"] for x in rows if x.get("sent")][:2], ["@GNUSAIA FLOOD WARNING KEOKUK", "@GHOSTNET ROADS CLOSED"])
check("refusals and the switch logged too",
      (any("refused" in x for x in rows), [x["emergency"] for x in rows if x.get("emergency") in ("on",)]),
      (True, ["on"]))

try:
    report.Reporter(dict(cfg, groups=["@GSTFLASH"]), "http://x", None)
    check("FLASH may not be a standing group", "accepted", "refused")
except ValueError:
    check("FLASH may not be a standing group", True, True)

# --- over HTTP ---


def free_port():
    s = socket.create_server(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def post(base, path, obj, headers=None, raw=None):
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(base + path, data=raw or json.dumps(obj).encode(), headers=h,
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


handed.clear()
store = Store(station=(41.6, -93.6))
store.replace("nws", [Event(id="1", source="nws", kind="weather", title="Flood Warning",
                            time=T0 + 1800, severity=3, points=[(41.5, -91.4)], place="Keokuk, IA")],
              T0 + 1800)
now["t"] = T0 + 2 * 3600       # an hour past every earlier send
r2 = report.Reporter(cfg, "http://127.0.0.1:5200", None, clock=lambda: now["t"], poster=poster)
c = config.load(None)
port = free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [], c, clock=lambda: now["t"], reporter=r2)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % port

with urllib.request.urlopen(base + "/api/report?key=nws:1", timeout=5) as resp:
    st = json.loads(resp.read())
check("this machine may send, and gets a suggestion", (st["can_send"], st["suggest"]),
      (True, "FLOOD WARNING KEOKUK, IA PER NWS"))
code, ans = post(base, "/api/report", {"key": "nws:1", "group": "@GHOSTNET", "text": "flood warning keokuk"},
                 headers={"Origin": base})
check("sent from SITREP's own page", (code, ans.get("sent")), (200, "@GHOSTNET FLOOD WARNING KEOKUK"))
code, ans = post(base, "/api/report", {"group": "@GHOSTNET", "text": "X"},
                 headers={"Origin": "http://evil.example"})
check("another site's page is refused", code, 403)
code, ans = post(base, "/api/report", None, headers={"Content-Type": "text/plain"}, raw=b"group=@GHOSTNET")
check("a form post is refused", code, 415)
code, ans = post(base, "/api/report", {"key": "nws:gone", "group": "@GHOSTNET", "text": "X"})
check("an event no longer shown is refused", (code, ans["error"]), (409, "that event is no longer in the picture"))
check("one transmission, from the one good request", handed, [("http://127.0.0.1:5200/api/js8/send",
                                                                 "@GHOSTNET FLOOD WARNING KEOKUK")])
r2.allow_from = {"10.0.0.9"}
code, ans = post(base, "/api/report", {"group": "@GHOSTNET", "text": "X"})
check("a display not allowed gets 403", code, 403)
r2.enabled = False
code, ans = post(base, "/api/report", {"group": "@GHOSTNET", "text": "X"})
check("reporting off: 403", (code, ans["error"]), (403, "reporting is off (report.enabled)"))
with urllib.request.urlopen(base + "/api/events", timeout=5) as resp:
    check("the picture carries the emergency flag", json.loads(resp.read())["emergency"], False)
httpd.shutdown()

check("off by default", config.load(None)["report"]["enabled"], False)

# --- receive-only: a hard switch above everything else ---
handed.clear()
rx = report.Reporter(dict(cfg, enabled=True), "http://127.0.0.1:5200", None,
                     clock=lambda: now["t"], poster=poster, receive_only=True)
check("receive-only refuses to send, even with reporting on",
      refused(rx.send, "127.0.0.1", "@GHOSTNET", "TEST"), report.RX_ONLY)
check("and FLASH", refused(rx.send, "127.0.0.1", "@GSTFLASH", "X", flash_confirmed=True), report.RX_ONLY)
check("and the emergency switch", refused(rx.set_emergency, True, "127.0.0.1"), report.RX_ONLY)
st = rx.status("127.0.0.1")
check("the page is told: no button", (st["receive_only"], st["can_send"], st["enabled"]), (True, False, False))
rx.emergency_until = now["t"] + 3600
check("no emergency, even if the state were set", rx.emergency(), False)
port = free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [], c, clock=lambda: now["t"], reporter=rx)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % port
code, ans = post(base, "/api/report", {"group": "@GHOSTNET", "text": "X"})
check("over HTTP: 403, saying why", (code, ans["error"]), (403, report.RX_ONLY))
code, ans = post(base, "/api/emergency", {"on": True})
check("emergency over HTTP: 403", code, 403)
with urllib.request.urlopen(base + "/api/settings", timeout=5) as resp:
    check("settings say RX ONLY", json.loads(resp.read())["receive_only"], True)
httpd.shutdown()
check("nothing reached GHOST from a receive-only unit", handed, [])
check("receive-only is the default", config.load(None)["station"]["receive_only"], True)

finish()

