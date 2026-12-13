"""Calibration suggestions from Switchboard's dongle scheduler, on the
receiver meters (sitrep/dongles.py).

Proves who may do what, as Scott set it (2026-12-12): a remote screen
"should not be able to independently trigger a calibration"; one at the
unit may; and "a remote user can alert an inattentive agent, however.
Human or otherwise."

- Which screen is at the unit is the server's call: loopback and this
  machine's own addresses are; another machine's is not; ?view=remote
  makes the unit's own screen remote, and nothing makes a remote one local.
- The scheduler is asked at most every ASK_EVERY_S, and a scheduler that
  stops answering is said once in the log, and the meters show nothing.
- At the unit: the suggestion with now, at its next start, and no, each
  passed to the scheduler as it asks; from a remote screen those are
  refused, and telling the unit is the one thing it can do, once per
  ALERT_AGAIN_S, with a warning in the log naming the screen.
- In a real browser, on the radio demo: the unit's screen shows the card
  and its three answers; a remote one shows it read-only, with Tell the
  unit; once told, the unit's card is lit and its screen chimes, once;
  an answer at the unit takes the card away.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import json
import logging
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import dongles

ROOT = Path(__file__).resolve().parent.parent

# -- which screen is at the unit --
check("loopback is at the unit, v4, v6 and v4 in v6",
      [dongles.local(a) for a in ("127.0.0.1", "::1", "::ffff:127.0.0.1")], [True, True, True])
check("another machine's address is not", [dongles.local(a) for a in ("203.0.113.9", "192.0.2.1", "2001:db8::1")],
      [False, False, False])
check("  nor is something that is not an address", [dongles.local(a) for a in ("", "localhost.evil", "x")],
      [False, False, False])
check("the scheduler's port must be on this machine", dongles.check_address("127.0.0.1:12000"), ("127.0.0.1", 12000))
for bad in ("192.168.1.139:12000", "127.0.0.1", "127.0.0.1:port", "127.0.0.1:0"):
    try:
        dongles.check_address(bad)
        check("refused: " + bad, "accepted", "ValueError")
    except ValueError:
        check("refused: " + bad, "ValueError", "ValueError")


# -- the scheduler, asked --
class Sched:
    def __init__(self):
        self.asked = []
        self.down = False
        self.sug = {"ppm": 2, "from_ppm": 0, "offset_hz": -1512, "expected_hz": 205, "tuned_to": "857.2125 MHz"}

    def __call__(self, req):
        self.asked.append(req)
        if self.down:
            raise OSError("connection refused")
        if req["cmd"] == "status":
            return {"ok": True, "dongles": [{"serial": "A1", "job": "control", "antenna": "915 whip",
                                             "suggest": self.sug}, {"serial": "B2", "job": "wide", "suggest": None}]}
        self.sug = None
        return {"ok": True}


class Logged(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelname, record.getMessage()))


said = Logged()
logging.getLogger("sitrep.dongles").addHandler(said)
logging.getLogger("sitrep.dongles").setLevel(logging.INFO)
sched = Sched()
now = [1000.0]
dg = dongles.Dongles("t", clock=lambda: now[0], asker=sched)
v = dg.view(True)
check("the suggestion, with the dongle's job and antenna", [(s["serial"], s["ppm"], s["job"], s["antenna"])
                                                             for s in v["suggestions"]], [("A1", 2, "control", "915 whip")])
dg.view(True)
dg.view(False)
check("  asked once for three screens", len(sched.asked), 1)

a = dg.alert("A1", "192.0.2.7")
check("telling the unit: accepted", (a["ok"], a["again"]), (True, True))
check("  a warning in the log naming the screen and the dongle",
      [lvl for lvl, m in said.lines if "192.0.2.7" in m and "A1" in m and "ppm +2" in m], ["WARNING"])
check("  the unit's screen sees who told it; a remote one only when",
      ((dg.view(True)["suggestions"][0]["alerted"], dg.view(True)["suggestions"][0]["alerted_from"]),
       "alerted_from" in dg.view(False)["suggestions"][0]), ((1000.0, "192.0.2.7"), False))
now[0] += 60
check("told again within 5 min: not again", dg.alert("A1", "192.0.2.8")["again"], False)
now[0] += dongles.ALERT_AGAIN_S
check("  after: again", dg.alert("A1", "192.0.2.8")["again"], True)
check("nothing suggested for B2: nothing to tell", dg.alert("B2", "192.0.2.7")["ok"], False)

check("an answer must be now, later or dismiss", dg.answer("A1", "sometime", "127.0.0.1")["ok"], False)
before = len(sched.asked)
out = dg.answer("A1", "later", "127.0.0.1")
check("later: retune at its next start, to the scheduler", (out["ok"], sched.asked[before]),
      (True, {"cmd": "retune", "serial": "A1", "later": True}))
check("  and the suggestion, asked again at once, is gone", dg.view(True)["suggestions"], [])
sched.sug = {"ppm": 2, "from_ppm": 0, "offset_hz": -1512, "expected_hz": 205}
dg.status(fresh=True)
before = len(sched.asked)
dg.answer("A1", "now", "127.0.0.1")
dg.status(fresh=True)
sched.sug = {"ppm": 2, "from_ppm": 0, "offset_hz": -1512, "expected_hz": 205}
dg.answer("A1", "dismiss", "127.0.0.1")
check("now and dismiss, as the scheduler's commands", [r for r in sched.asked[before:] if r["cmd"] != "status"],
      [{"cmd": "retune", "serial": "A1", "later": False}, {"cmd": "dismiss", "serial": "A1"}])

sched.down = True
said.lines.clear()
for _ in range(3):
    dg.status(fresh=True)
check("a scheduler that stops answering: no suggestions, said once",
      (dg.view(True)["suggestions"], [lvl for lvl, m in said.lines]), ([], ["WARNING"]))
sched.down = False
dg.status(fresh=True)
check("  and once when it answers again", [lvl for lvl, m in said.lines], ["WARNING", "INFO"])

# -- the server, on the radio demo --
empty = Path(tempfile.mkdtemp()) / "sitrep.toml"
empty.write_text("")
port = _browser._free_port()
errlog = empty.with_name("sitrep.log")
proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=radio", "--demo-town", "Des Moines, IA", "--port", str(port),
                         "--config", str(empty)], cwd=str(ROOT), stdout=subprocess.DEVNULL,
                        stderr=errlog.open("w"))
base = "http://127.0.0.1:%d/" % port


def get(path):
    return json.loads(urllib.request.urlopen(base + path, timeout=5).read())


def post(path, body, origin=None):
    req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    if origin:
        req.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


try:
    for _ in range(100):
        try:
            get("api/events")
            break
        except OSError:
            time.sleep(0.2)
    unit, remote = get("api/receiver")["calibrate"], get("api/receiver?view=remote")["calibrate"]
    check("/api/receiver: the demo's suggestion, and the unit's screen knows it is",
          (unit["at_unit"], [s["serial"] for s in unit["suggestions"]]), (True, ["00000200"]))
    check("  ?view=remote: the same suggestion, shown as remote", (remote["at_unit"], len(remote["suggestions"])),
          (False, 1))
    code, out = post("api/dongles?view=remote", {"serial": "00000200", "answer": "now"})
    check("a remote screen may not calibrate", (code, out["error"].startswith("a calibration is made at the unit")),
          (403, True))
    check("  nor set it for later, nor dismiss it",
          [post("api/dongles?view=remote", {"serial": "00000200", "answer": a})[0] for a in ("later", "dismiss")],
          [403, 403])
    check("another site's page may do nothing", post("api/dongles", {"serial": "00000200", "answer": "alert"},
                                                    origin="http://elsewhere.example")[0], 403)
    browser = _browser.available()
    check("chromium is on this machine", bool(browser), True)
    if browser:
        LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const box = () => document.querySelector("#rxmeter .rx-cal");
  for (let i = 0; i < 60 && (!box() || box().hidden); i++) await nap();
  const card = box().querySelector(".cal");
  resolve(JSON.stringify({
    shown: !box().hidden, title: card.querySelector("b").textContent,
    text: card.querySelector("p").textContent,
    buttons: [...card.querySelectorAll("button")].map(b => b.textContent),
    told: card.classList.contains("told"), inRail: box().closest("#rail") !== null}));
})
"""
        unit = json.loads(_browser.evaluate(base, LOOK, 1920, 1080) or "{}")
        check("the unit's screen: the card, in the bar under the map",
              (unit.get("shown"), unit.get("title"), unit.get("inRail")),
              (True, "Calibrate dongle 00000200 (control)?", True))
        check("  how far off, in words, and what the change should do", unit.get("text"),
              "It hears the control channel 1,512 Hz low. Setting ppm +2 in place of +0 should bring it to "
              "about 205 Hz high.")
        check("  its three answers", unit.get("buttons"), ["Now", "At its next start", "No"])
        remote = json.loads(_browser.evaluate(base + "?view=remote", LOOK, 1920, 1080) or "{}")
        check("a remote screen: read-only, and one thing to do",
              (remote.get("title"), remote.get("buttons")),
              ("A calibration is suggested for dongle 00000200 (control)", ["Tell the unit"]))
        TELL = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const box = () => document.querySelector("#rxmeter .rx-cal");
  for (let i = 0; i < 60 && (!box() || box().hidden); i++) await nap();
  const chimes = monitor.chimes;
  // A remote screen tells the unit, as its Tell the unit button does.
  await fetch("api/dongles?view=remote", {method: "POST", headers: {"Content-Type": "application/json"},
                                          body: JSON.stringify({serial: "00000200", answer: "alert"})});
  for (let i = 0; i < 40 && !box().querySelector(".cal.told"); i++) await nap();
  const card = box().querySelector(".cal");
  const out = {told: card.classList.contains("told"), note: (card.querySelector(".cal-told") || {}).textContent,
               chimed: monitor.chimes - chimes};
  await nap(2500);                // another poll: no second chime
  out.chimedOnce = monitor.chimes - chimes;
  box().querySelector("button.cal-later").click();
  for (let i = 0; i < 40 && !box().hidden; i++) await nap();
  out.answered = box().hidden;
  resolve(JSON.stringify(out));
})
"""
        told = json.loads(_browser.evaluate(base, TELL, 1920, 1080) or "{}")
        check("told by a remote screen: the unit's card lit, saying who and when",
              (told.get("told"), (told.get("note") or "").startswith("A display at 127.0.0.1 asked for this at ")),
              (True, True))
        check("  and the unit's screen chimes, once", (told.get("chimed"), told.get("chimedOnce")), (1, 1))
        check("  answered at the unit (at its next start): the card goes", told.get("answered"), True)
finally:
    proc.terminate()
    proc.wait(timeout=10)
log = errlog.read_text(errors="replace")
check("the demo's log has the screen's warning",
      "a display at 127.0.0.1 asks the unit's operator to look at dongle 00000200" in log, True)
finish()
