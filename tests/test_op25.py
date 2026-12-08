"""P25 activity from OP25, and the display that follows what a unit hears.

The channel_update shape is the one tk_p25.py's get_status() builds, the
same in boatbod's OP25 and in KC9SP's fork. Proves that busy channels are
read and idle receivers and the control channel are not; that polls join
into calls; that a talkgroup is placed only where the operator has said it
serves; that the emergency flag makes a severe event; that the monitor
says when some, or all, of what it hears is encrypted; that it asks only
for "update", never the call log OP25 empties for its reader; and that a
down OP25 keeps the last picture. Then the awareness picture: web-only
when no radio source works, a Radio tab when one is configured, and
suggestions drawn only from what is missing.
"""

import json
import logging

from _check import check, finish

from sitrep import awareness, config, op25, report
from sitrep.events import Store

logging.disable(logging.CRITICAL)
T = 1_800_000_000.0


def ch(tgid, tag, enc=0, emer=0, src=0, srctag=""):
    return {"freq": 851012500, "tdma": None, "tgid": tgid, "system": "Demo P25", "tag": tag,
            "srcaddr": src, "svcopts": 0x80 if emer else 0, "srctag": srctag, "encrypted": enc,
            "emergency": emer, "hold_tgid": 0, "mode": None, "stream": "", "msgqid": 0}


def answer(*chans):
    upd = {"json_type": "channel_update", "channels": [str(i) for i in range(len(chans))]}
    for i, c in enumerate(chans):
        upd[str(i)] = c
    return [{"json_type": "trunk_update", "1": {}}, upd]


IDLE = {"freq": 851000000, "tgid": None, "tag": "Control Channel", "system": "Demo P25",
        "srcaddr": 0, "encrypted": 0, "emergency": 0}
check("busy channels read, idle and control channel left out",
      [c["tgid"] for c in op25.channels(answer(ch(1001, "Fire Disp"), IDLE))], [1001])
check("not a channel_update: nothing", op25.channels([{"json_type": "rx_update"}]), [])
check("garbage: nothing", op25.channels({"oops": 1}), [])

asked = []
script = []


def getter(url):
    asked.append(url)
    item = script.pop(0)
    if isinstance(item, Exception):
        raise item
    return item


now = {"t": T}
store = Store(station=(41.5868, -93.6250))
mon = op25.Monitor("http://127.0.0.1:8080", store, interval=3, window_min=30, clock=lambda: now["t"],
                   getter=getter,
                   talkgroups=[{"tgid": 1001, "label": "Fire Dispatch", "area": "Demo County",
                                "lat": 41.62, "lon": -93.30}])
check("the request is OP25's own update, never the call log", op25.UPDATE,
      [{"command": "update", "arg1": 0, "arg2": 0}])

for dt, ans in [(0, answer(ch(1001, "Fire Disp", src=7001))),
                (3, answer(ch(1001, "Fire Disp", src=7002), ch(2001, "Sheriff", enc=1))),
                (30, answer(ch(1001, "Fire Disp", src=7001))),
                (40, answer(ch(1005, "Fire Ops 2", emer=1, src=7004521, srctag="E-12")))]:
    script.append(ans)
    now["t"] = T + dt
    mon.poll()
check("asked OP25 at its root", asked[0], "http://127.0.0.1:8080/")
ev = {e["key"]: e for e in store.snapshot(now["t"])}
check("polls join into calls; a gap starts a new one", ev["op25:tg-1001"]["title"],
      "Fire Dispatch: 2 calls in 30 min")
check("placed where the operator said it serves", (ev["op25:tg-1001"]["lat"], ev["op25:tg-1001"]["tier"]),
      (41.62, "local"))
check("not placed when unknown, still local", (ev["op25:tg-2001"]["lat"], ev["op25:tg-2001"]["tier"]),
      (None, "local"))
check("the encrypted talkgroup says so", "1 of them encrypted" in ev["op25:tg-2001"]["summary"], True)
em = [e for e in ev.values() if e["title"].startswith("Emergency")]
check("an emergency button press is a severe event", [(e["title"], e["severity"]) for e in em],
      [("Emergency button on Fire Ops 2", 3)])
check("naming the unit, and saying it is the flag only",
      "E-12" in em[0]["summary"] and "flag only" in em[0]["summary"], True)
st = mon.status()
check("some encrypted: live, with a note", (st["state"], st["note"]),
      ("live", "1 of 4 calls in the last 30 min were encrypted."))
check("the report suggestion for P25 is blank: the operator writes it",
      report.compose(ev["op25:tg-1001"]), "")

# everything encrypted
enc = op25.Monitor("http://x", Store(), clock=lambda: now["t"], getter=getter)
for i in range(6):
    script.append(answer(ch(3000 + i, "Sheriff %d" % i, enc=1)))
    now["t"] = T + 100 + i * 20
    enc.poll()
st = enc.status()
check("all encrypted: the chip says so", st["state"], "encrypted")
check("and the note says what it means", st["note"].startswith("All 6 calls heard in the last 30 min were encrypted"), True)

# OP25 down
script.append(OSError("connection refused"))
before = store.count("op25", now["t"])
check("a failed poll is reported", mon.poll(), False)
check("the last picture is kept", store.count("op25", now["t"]), before)
check("and the chip is stale with the reason", (mon.status()["state"], "connection refused" in mon.status()["error"]),
      ("stale", True))
now["t"] += 31 * 60
check("calls age out after the window", store.count("op25", now["t"]), 0)

# --- awareness: the display follows what the unit hears ---
cfg = config.load(None)


def status(name, state, label=None, **kw):
    return dict({"name": name, "label": label or name, "state": state, "events": 0, "error": None}, **kw)


web = [status("usgs", "live"), status("nws", "live")]
a = awareness.picture(cfg, web, None)
check("no radio source: web-only", (a["mode"], a["radio"]), ("web-only", []))
check("suggestions from what is missing",
      [h["id"] for h in a["hints"]], ["station", "feeds", "ghost", "raven", "op25"])
check("each says why", all(h["why"] for h in a["hints"]), True)
a = awareness.picture(cfg, web + [status("ghost", "down", error="JS8Call is not running")], (41.6, -93.6))
check("GhostNet configured but down: still web-only, Radio tab offered",
      (a["mode"], a["radio"]), ("web-only", ["ghost"]))
check("and the suggestion says why it is down",
      [h["text"] for h in a["hints"] if h["id"] == "ghost-down"],
      ["GhostNet is not coming through: JS8Call is not running."])
a = awareness.picture(cfg, web + [status("ghost", "live"), status("op25", "encrypted", note="All 6...")],
                      (41.6, -93.6))
check("a working radio source: not web-only", (a["mode"], a["radio_working"]), ("radio", ["ghost", "op25"]))
check("all-encrypted P25 is named", [h["id"] for h in a["hints"] if h["id"].startswith("op25")],
      ["op25-encrypted"])
cfg["feeds"] = [{"name": "local"}]
check("a unit with everything set up shows no suggestions",
      awareness.picture(cfg, web + [status("ghost", "live"), status("raven", "live"),
                              status("op25", "live")], (41.6, -93.6))["hints"], [])
cfg["display"]["hints"] = False
check("and display.hints = false turns them off",
      awareness.picture(cfg, web, None)["hints"], [])

finish()
