"""P25 activity from OP25, and the display that follows what a unit hears.

The channel_update shape is the one tk_p25.py's get_status() builds, the
same in boatbod's OP25 and in KC9SP's fork. Proves that busy channels are
read and idle receivers and the control channel are not; that polls join
into calls; that a talkgroup is placed only where the operator has said it
serves; that the emergency flag makes a severe event; that the monitor
says when some, or all, of what it hears is encrypted; that it asks only
for "update", never the call log OP25 empties for its reader; and that a
down OP25 keeps the last picture; that OP25's own receiver is read from
the same answer, so a deaf receiver (control channel count stuck while
OP25 still answers) is told from a quiet hour. Then the awareness picture: web-only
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

# encrypted calls, for the now-playing line
sec = op25.Monitor("http://x", Store(), clock=lambda: now["t"], getter=getter,
                   talkgroups=[{"tgid": 2001, "label": "Sheriff Dispatch"}])
for dt, ans in [(0, answer(ch(2001, "Sheriff", enc=1, src=4401))),
                (3, answer(ch(2001, "Sheriff", enc=1, src=4402), ch(1001, "Fire Disp"))),
                (6, answer(ch(1001, "Fire Disp")))]:
    script.append(ans)
    now["t"] = T + 500 + dt
    sec.poll()
check("encrypted calls for the now-playing line: named as the list names them, with the radios",
      sec.secure(), [{"tgid": 2001, "name": "Sheriff Dispatch", "units": ["4401", "4402"],
                      "start": T + 500, "end": T + 503, "going": True}])
check("  over once quiet past the call gap", sec.secure(now=T + 503 + op25.CALL_GAP_S + 1)[0]["going"], False)
check("  and gone after SECURE_WITHIN_S", sec.secure(now=T + 503 + op25.SECURE_WITHIN_S + 1), [])

# on the air now, for a display holding a conversation open
air = op25.Monitor("http://x", Store(), interval=3, clock=lambda: now["t"], getter=getter)
seen = []
for dt, ans in [(0, answer(ch(1001, "Fire Disp"))), (3, answer(ch(1001, "Fire Disp"), ch(2001, "Sheriff"))),
                (6, answer(ch(2001, "Sheriff"))), (9, answer(IDLE))]:
    script.append(ans)
    now["t"] = T + 700 + dt
    air.poll()
    seen.append(air.on_air())
check("on the air: each talk group with the earliest it can have started (the poll before)", seen[:3],
      [{"1001": T + 700}, {"1001": T + 700, "2001": T + 700}, {"2001": T + 700}])
check("  none once quiet", seen[3], {})
script.append(answer(ch(1001, "Fire Disp")))
now["t"] = T + 712
air.poll()
check("  a talk group back on the air: since the poll before", air.on_air(), {"1001": T + 709})
check("  nothing said from an answer two polls old", air.on_air(now=T + 712 + 7.5), {})
script.append(OSError("connection refused"))
now["t"] = T + 715
air.poll()
check("  a failed poll keeps the last answer, until it is too old", (air.on_air(), air.on_air(now=T + 720)),
      ({"1001": T + 709}, {}))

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


# --- OP25's own receiver: decoding, or deaf while still answering ---
def trunk(n, **kw):
    t = {"system": "MN ARMER", "rfid": 5, "stid": 18, "nac": 0x406, "rxchan": 858262500,
         "top_line": "P25  System BEE07.40F  Site 5.18  NAC 406  CC 858.262500  tsbks %d" % n}
    t.update(kw)
    cc = {"name": "Voice_ch2", "freq": 858262500, "tgid": None, "tag": "Control Channel",
          "error": -1840, "encrypted": 0, "emergency": 0}
    upd = {"json_type": "channel_update", "channels": ["1"], "1": cc}
    return [{"json_type": "trunk_update", "0": t, "nac": 0}, upd]


info = op25.receiver(trunk(50297))
check("receiver read from the answer",
      (info["tsbks"], info["site"], info["nac"], info["cc_mhz"], info["receivers"][0]["error_hz"]),
      (50297, "5.18", "406", 858.2625, -1840))
check("an answer without a top line says nothing about the receiver",
      op25.receiver([{"json_type": "trunk_update", "1": {}}]), {})

clock = {"t": T}
rxs = []
m2 = op25.Monitor("http://op25.test:8080", Store(station=(46.6, -94.3)), interval=3,
                  clock=lambda: clock["t"], getter=lambda url: rxs.pop(0))
m2.directory.refresh = lambda: None
for i, n in enumerate([1000, 1135, 1270]):
    rxs.append(trunk(n))
    m2.poll(T + 3 * i)
clock["t"] = T + 6
r = m2.receiver_status()
check("a rising count: decoding, at the rate measured here",
      (m2.status()["state"], r["control"], r["rate"], r["site"], r["tuning_hz"], r["tuning_warn"]),
      ("live", "decoding", 45.0, "5.18", -1840, False))
check("a quiet hour is not trouble: no calls, still decoding",
      (r["last_call"], m2.status()["note"]), (None, None))
for i in range(8):                                   # the count stops for 24 s
    rxs.append(trunk(1270))
    m2.poll(T + 9 + 3 * i)
clock["t"] = T + 30
st = m2.status()
check("the count stuck past %d s while OP25 answers: no control channel" % op25.NO_CONTROL_S,
      (st["state"], st["receiver"]["control"], st["receiver"]["silent_s"], st["receiver"]["rate"]),
      ("no-control", "lost", 24, None))
check("and the note says what to check", ("drifted off frequency" in st["note"], "858.2625" in st["note"],
                                           "-1.8 kHz" in st["note"]), (True, True, True))
a = awareness.picture({"feeds": [{"name": "x"}], "display": {"hints": True},
                       "sources": {"ghost": {"enabled": True}, "songbird": {"enabled": True},
                                   "op25": {"enabled": True}}},
                      [st], (46.6, -94.3))
check("a deaf receiver is not a working radio, and is named",
      (a["radio_working"], [h["id"] for h in a["hints"] if h["id"].startswith("op25")]),
      ([], ["op25-nocontrol"]))
rxs.append(trunk(12))                                # OP25 started again: counts from zero
m2.poll(T + 33)
clock["t"] = T + 33
check("OP25 restarted: a fresh count is taken as decoding", m2.receiver_status()["control"], "decoding")
rxs.append(trunk(4000, rxchan=852975000))
rxs[-1][1]["1"]["error"] = -4167
rxs[-1][1]["1"]["freq"] = 852975000
m2.poll(T + 36)
clock["t"] = T + 36
r = m2.receiver_status()
check("a receiver far off frequency is flagged", (r["cc_mhz"], r["tuning_warn"]), (852.975, True))


def status(name, state, label=None, **kw):
    return dict({"name": name, "label": label or name, "state": state, "events": 0, "error": None}, **kw)


web = [status("usgs", "live"), status("nws", "live")]
a = awareness.picture(cfg, web, None)
check("no radio source: web-only", (a["mode"], a["radio"]), ("web-only", []))
check("suggestions from what is missing",
      [h["id"] for h in a["hints"]], ["station", "feeds", "ghost", "songbird", "op25"])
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
check("  but no radio source to add is offered to a unit already hearing one",
      [h["id"] for h in a["hints"] if h["id"] in ("ghost", "songbird", "op25")], [])
a = awareness.picture(dict(cfg, feeds=[{"name": "local"}]), web + [status("op25", "live")], (46.6, -94.3))
check("the P25 kiosk, SongBird switched off and no GhostNet: no suggestions to add either", a["hints"], [])
a = awareness.picture(cfg, web + [status("op25", "live"), status("songbird", "down", error="no answer"),
                                  status("usgs", "down", label="Quakes")], (46.6, -94.3))
check("  what is wrong is still said: a source down, the internet unreachable",
      [h["id"] for h in a["hints"]], ["feeds", "songbird-down", "web-down"])
cfg["feeds"] = [{"name": "local"}]
check("a unit with everything set up shows no suggestions",
      awareness.picture(cfg, web + [status("ghost", "live"), status("songbird", "live"),
                              status("op25", "live")], (41.6, -93.6))["hints"], [])
cfg["display"]["hints"] = False
check("and display.hints = false turns them off",
      awareness.picture(cfg, web, None)["hints"], [])

finish()
