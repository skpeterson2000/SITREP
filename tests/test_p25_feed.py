"""A display plays the P25 calls from Switchboard, and its alerts take their turn between them.

Scott, 2026-12-10: "When an alert is playing, we need to hold (cue) OP25
transmissions." Through the Icecast stream a display heard the calls some
16 s behind the air and could only wait for a gap; from Switchboard's feed
it plays each call as it ends, itself, and so decides what plays when.

Proves, against a stand-in Switchboard:

- The unit relays Switchboard's feed, a call's audio and an agency's
  spoken name (/api/p25/feed, /api/p25/clip, /api/p25/name), and says
  so in /api/settings; without a Switchboard, a 404 with a reason; with
  one that does not answer, a 502 with a reason and one line in the log.
- In a real browser with the P25 audio on: a call already over when the
  switch goes on is not played; each new call plays, one after another,
  in order, its title in the now-playing line while it plays and "Quiet"
  after; its agency's spoken name first, and not again for the next call
  of that agency; the unit's gap before a call of another talkgroup.
- An alert ready while a call plays waits only for that call, and the
  calls that end meanwhile wait for the alert: the next call starts only
  once the alert's sound is over.
- A call that waited more than 30 s says how long in the line.
- The station is turned down while a call plays or waits to.
- A Switchboard that restarts: what it holds that the display had is not
  played again, what is new is.
- A Switchboard that stops answering: the now-playing line says so, and
  the display keeps asking.
- With ?p25=stream, where a stream is set, the display plays the stream
  as before.
- A conversation at a time (P25-SEQUENCING-PLAN.md, stage 2): the rules
  that choose the next call, each on its own; and in a real browser, a
  talk group's answer played before another's call that came between,
  that one played after with how long it was held, and a call held past
  the limit played between two calls of a conversation that runs on.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import array
import io
import json
import logging
import math
import tempfile
import threading
import time
import urllib.error
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from _check import check, finish

import _browser
from sitrep import config, playlog, server, voice
from sitrep.events import Store


def tone_wav(secs, hz=440, rate=8000):
    n = int(secs * rate)
    a = array.array("h", (int(8000 * math.sin(2 * math.pi * hz * i / rate)) for i in range(n)))
    out = io.BytesIO()
    w = wave.open(out, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(a.tobytes())
    w.close()
    return out.getvalue()


class FakeSwitchboard:
    """Switchboard's feed, as switchboard/server.py serves it."""

    def __init__(self):
        self.cv = threading.Condition()
        self.clips = []
        self.wavs = {}
        self.seq = 0
        self.boot = 1000
        self.asked = []

    def add(self, tgid, tag, secs, ago=0.0, name=None, gap=0.5):
        with self.cv:
            self.seq += 1
            end = time.time() - ago
            ident = "audio0-%.3f" % (end - secs)
            rec = {"seq": self.seq, "id": ident, "kind": "p25", "inst": "audio0", "channel": "A1",
                   "air": end - secs, "end": end, "secs": secs, "tgid": tgid,
                   "title": "[%s] %s" % (tgid, tag), "tag": tag, "clip": "api/clip/%s.wav" % ident,
                   "name": ("api/name/%s.wav" % name) if name else None, "name_quiet_s": 120.0, "gap": gap}
            self.clips.append(rec)
            self.wavs["clip/" + ident] = tone_wav(secs)
            if name:
                self.wavs["name/" + name] = tone_wav(0.4, 660)
            self.cv.notify_all()
            return rec

    def restart(self):
        with self.cv:
            self.boot += 1
            self.seq = 0
            for i, rec in enumerate(self.clips):
                rec["seq"] = 0
            kept = self.clips[-1:]
            self.clips = kept
            for rec in kept:
                self.seq += 1
                rec["seq"] = self.seq
            self.cv.notify_all()        # a real restart drops the connection at once

    def feed(self, after, wait):
        deadline = time.monotonic() + wait
        with self.cv:
            boot = self.boot
            if after > self.seq:
                after = 0
            while self.seq <= after and self.boot == boot and time.monotonic() < deadline:
                self.cv.wait(deadline - time.monotonic())
            return {"now": time.time(), "seq": self.seq, "boot": self.boot,
                    "clips": [c for c in self.clips if c["seq"] > after]}


fake = FakeSwitchboard()


class SB(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlsplit(self.path)
        fake.asked.append(self.path)
        if u.path == "/api/status":
            with fake.cv:
                last = fake.clips[-1] if fake.clips else None
            body = json.dumps({"now": time.time(), "sources": [{"listening": True}] * 4, "last": last,
                               "feed": {"keep_s": 1800}}).encode()
            ctype = "application/json"
        elif u.path == "/api/feed":
            q = parse_qs(u.query)
            body = json.dumps(fake.feed(int(q["after"][0]), float(q["wait"][0]))).encode()
            ctype = "application/json"
        elif u.path.startswith("/api/") and u.path.endswith(".wav") and u.path[5:-4] in fake.wavs:
            body, ctype = fake.wavs[u.path[5:-4]], "audio/wav"
        else:
            body = json.dumps({"error": "no such call held; it may be older than the feed keeps"}).encode()
            self.send_response(404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


sb_port = _browser._free_port()
sb = ThreadingHTTPServer(("127.0.0.1", sb_port), SB)
sb.daemon_threads = True
threading.Thread(target=sb.serve_forever, daemon=True).start()


class Catch(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, rec):
        self.lines.append(rec.getMessage())


caught = Catch()
logging.getLogger("sitrep.server").addHandler(caught)
logging.getLogger("sitrep.server").setLevel(logging.INFO)


said = []


def piper(p, m, text):
    """Piper, stood in for: the words noted, a second of tone."""
    said.append(text)
    return tone_wav(1.0, 330)


def serve(switchboard, stream="", speaks=False, tiers=None, p25busy=None):
    cfg = config.load(None)
    cfg["sources"]["op25"]["tiers"] = tiers or []
    cfg["sources"]["op25"]["enabled"] = True
    cfg["sources"]["op25"]["switchboard"] = switchboard
    cfg["sources"]["op25"]["stream_url"] = stream
    port = _browser._free_port()
    v = voice.Voice("piper", "model", runner=piper) if speaks else None
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [], cfg, voice=v, p25busy=p25busy)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % port


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), e.read()


# --- the unit's side
httpd, base = serve("")
code, _, body = get(base + "api/p25/feed")
check("without a Switchboard: no feed, and why", (code, json.loads(body)["reason"]), (404, "no Switchboard is set up"))
check("  and the page is not told of one", json.loads(get(base + "api/settings")[2])["p25_feed"], False)
httpd.shutdown()
httpd.server_close()

dead = _browser._free_port()
httpd, base = serve("http://127.0.0.1:%d" % dead)
code, _, body = get(base + "api/p25/feed?after=0&wait=0")
check("a Switchboard that does not answer: 502, with a reason", (code, "not answering" in json.loads(body)["reason"]),
      (502, True))
get(base + "api/p25/feed?after=0&wait=0")
check("  said once in the log, not at every ask", sum("Switchboard is not answering" in s for s in caught.lines), 1)
httpd.shutdown()
httpd.server_close()

httpd, base = serve("http://127.0.0.1:%d/" % sb_port)
old = fake.add("38696", "EMS Common", 0.5, ago=20)
check("/api/settings says this unit plays P25 from Switchboard", json.loads(get(base + "api/settings")[2])["p25_feed"], True)
code, ctype, body = get(base + "api/p25/feed?after=0&wait=0")
feed = json.loads(body)
check("/api/p25/feed relays Switchboard's feed", (code, [c["id"] for c in feed["clips"]], feed["boot"]),
      (200, [old["id"]], 1000))
check("  with no incident watched for, none said", feed.get("busy", "missing"), None)


class Incident:
    def state(self):
        return {"tgs": ["38601", "38696"], "since": 1796900000.0}


httpd.p25busy = Incident()
feed = json.loads(get(base + "api/p25/feed?after=0&wait=0")[2])
check("busy days: the incident under way goes to a display with the calls",
      (feed.get("busy"), [c["id"] for c in feed["clips"]]), ({"tgs": ["38601", "38696"], "since": 1796900000.0}, [old["id"]]))
httpd.p25busy = None


class Air:
    name = "op25"

    def on_air(self, now):
        return {"38601": now - 4}


onair = json.loads(get(base + "api/p25/air")[2])
check("on the air: without the OP25 monitor, none", (onair["tgs"], isinstance(onair["now"], float)), ({}, True))
httpd.sources.append(Air())
onair = json.loads(get(base + "api/p25/air")[2])
check("  with it, its last poll's talk groups, and the unit's clock", onair["tgs"], {"38601": onair["now"] - 4})
httpd.sources.pop()


def post(url, obj, origin=None):
    req = urllib.request.Request(url, data=json.dumps(obj).encode(), method="POST",
                                 headers=dict({"Content-Type": "application/json"}, **({"Origin": origin} if origin else {})))
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


t0 = time.time()
one = {"id": "c1", "tg": "38601", "tag": "Law Main 2", "air": t0 - 20, "end": t0 - 16, "start": t0 - 15, "secs": 4,
       "why": "next"}
check("the play log: none kept here, 404 with a reason",
      (post(base + "api/p25/played", {"display": "k", "calls": [one]})[0], get(base + "api/p25/played")[0]), (404, 404))
httpd.playlog = playlog.PlayLog(tempfile.mkdtemp())
check("  a display's calls kept", post(base + "api/p25/played", {"display": "kiosk", "calls": [one]}), (200, {"ok": True, "kept": 1}))
check("  not from another site", post(base + "api/p25/played", {"display": "k", "calls": [one]}, origin="http://evil.test")[0], 403)
today = time.strftime("%Y-%m-%d", time.localtime(t0 - 15))
check("  the days kept", json.loads(get(base + "api/p25/played")[2])["days"], [today])
got = json.loads(get(base + "api/p25/played?day=" + today + "&calls=1")[2])
check("  a day measured, each display by itself, with its calls when asked",
      (got["displays"]["kiosk"]["played"], got["displays"]["kiosk"]["behind"]["median"], [c["id"] for c in got["calls"]]),
      (1, 1.0, ["c1"]))
check("  and without them unless asked", "calls" in json.loads(get(base + "api/p25/played?day=" + today)[2]), False)
httpd.playlog = None
code, ctype, body = get(base + "api/p25/" + old["clip"][4:])
check("/api/p25/clip relays a call's audio", (code, ctype, body[:4]), (200, "audio/wav", b"RIFF"))
code, _, body = get(base + "api/p25/clip/audio9-1.000.wav")
check("  and Switchboard's 404 with its reason", (code, json.loads(body)["error"][:16]), (404, "no such call hel"))
check("  a path that is not a call's or a name's is not asked of Switchboard",
      (get(base + "api/p25/clip/..%2Fetc.wav")[0], sum("etc" in a for a in fake.asked)), (404, 0))
t0 = time.monotonic()
get(base + "api/p25/feed?after=%d&wait=60" % fake.seq)
check("  a display's wait is cut to %g s" % server.SWITCHBOARD_WAIT_MAX_S,
      time.monotonic() - t0 < server.SWITCHBOARD_WAIT_MAX_S + 2, True)

# --- the opening line, from what Switchboard says now
httpd.shutdown()
httpd.server_close()
httpd, base = serve("http://127.0.0.1:%d/" % sb_port, speaks=True)
code, ctype, body = get(base + "api/say?what=p25")
check("the P25 audio's opening line: Piper's WAV", (code, ctype, body[:4]), (200, "audio/wav", b"RIFF"))
check("  saying what is happening: the channels, the last call and how long ago",
      said[-1] if said else None,
      "P25 audio on. Listening on 4 channels. The last call was EMS Common, just now.")
get(base + "api/say?what=p25&via=stream")
check("  and for a display playing the stream", said[-1], "P25 audio on. Each call plays a few seconds after it ends.")
dead_httpd, dead_base = serve("http://127.0.0.1:%d" % dead, speaks=True)
get(dead_base + "api/say?what=p25")
check("  and when Switchboard does not answer, that", said[-1], "P25 audio on, but the calls cannot be reached right now.")
dead_httpd.shutdown()
dead_httpd.server_close()

# --- in a real browser
script = {"stop": threading.Event()}


def traffic():
    """The calls, timed against what the page is doing (it says, through window.feedLog)."""
    fake.asked.clear()
    end = time.monotonic() + 60
    while time.monotonic() < end and not any(a.startswith("/api/feed") and "wait=8" in a for a in fake.asked):
        time.sleep(0.1)                                      # until the page is on and waiting for calls
    time.sleep(0.3)
    fake.add("38401", "Cass Co. Law Dispatch 1", 0.6, name="cass")
    time.sleep(0.15)
    fake.add("38401", "Cass Co. Law Dispatch 1", 0.5, name="cass")
    fake.add("38603", "Law Main 2", 0.5, gap=0.8)
    time.sleep(6.0)                                          # the line, then these three, are over
    fake.add("38696", "EMS Common", 2.0)                     # the alert comes during this one
    time.sleep(0.3)
    fake.add("38696", "EMS Common", 0.5)                     # this one waits for the alert
    time.sleep(6)
    fake.add("38401", "Cass Co. Law Dispatch 1", 0.5, ago=42)   # one that waited at Switchboard
    time.sleep(2.5)
    fake.restart()                                           # keeps the last: already played
    time.sleep(0.5)
    fake.add("38603", "Law Main 2", 0.5)                     # new since the restart
    time.sleep(3)
    sb.shutdown()                                            # and Switchboard goes away
    sb.server_close()


PAGE = """
new Promise(async resolve => { try {
  const nap = (ms = 50) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 100 && !(settings && document.getElementById("nowplaying")); i++) await nap(100);
  // These calls test the order they end in, the gaps and the alert; no
  // conversation is held for here (that is the run below).
  FEED.holdS = 0;
  const log = window.feedLog = [];
  const t0 = Date.now();
  const at = () => Date.now() - t0;
  const when = at;
  const realPlay = feedPlay, realChime = chime, realOut = voiceOut;
  voiceOut = (ctx, buf, t) => { log.push(["line", when(), buf.duration]); return realOut(ctx, buf, t); };
  feedPlay = (item) => { realPlay(item); log.push(["play", item.rec.tag, at(), feed.named, np.held]); };
  chime = () => { log.push(["chime", at()]); realChime(); };
  const bar = document.getElementById("nowplaying");
  const line = () => bar.querySelector(".np-tag").textContent;
  const out = { mode: feedMode() };
  audioSet(true);
  // the first call: its title while it plays, the station down under it
  for (let i = 0; i < 200 && !feed.playing; i++) await nap();
  out.first = [line(), bar.classList.contains("on"), stationBusy()];
  const w = feed.wake;
  out.wake = w ? [w.loop, w.buffer.getChannelData(0)[0], w.buffer.getChannelData(0)[w.buffer.length - 1]] : null;
  for (let i = 0; i < 200 && (feed.playing || feed.queue.length); i++) await nap();
  await nap(300);
  out.after3 = [line(), feed.played, stationBusy()];
  // the alert, as the monitor makes one, while the 2 s call plays
  for (let i = 0; i < 200 && !(feed.playing && feed.playing.rec.secs === 2); i++) await nap();
  await nap(400);
  monitor.visiting = "t:alert";
  monitor.voice = null;
  out.holds = p25Holds(1000);
  chimeWhenClear("t:alert");
  out.want = seqWant;
  for (let i = 0; i < 200 && feed.played < 5; i++) await nap();
  out.seqUntil = seqUntil - t0;
  monitor.visiting = null;
  clearTimeout(monitor.timer);
  // the call that waited at Switchboard
  for (let i = 0; i < 200 && !np.held; i++) await nap();
  out.held = [np.held, bar.querySelector(".np-meta").textContent];
  for (let i = 0; i < 300 && feed.played < 7; i++) await nap();
  out.played = feed.played;
  // Switchboard gone
  for (let i = 0; i < 300 && !feed.failing; i++) await nap();
  out.gone = [line(), bar.querySelector(".np-meta").textContent];
  out.log = log;
  out.skipped = feed.skipped;
  audioSet(false);
  out.wakeAfter = feed.wake;
  resolve(JSON.stringify(out));
} catch (e) { resolve(JSON.stringify({ error: String(e && e.stack || e) })); } })
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    t = threading.Thread(target=traffic, daemon=True)
    t.start()
    try:
        got = json.loads(_browser.evaluate(base, PAGE, settle=0.5, gesture=True) or "{}")
    finally:
        t.join(30)
    check("the page's script ran to its end", got.get("error"), None)
    log = got.get("log") or []
    plays = [e for e in log if e[0] == "play"]
    check("the page plays from the feed", got.get("mode"), True)
    lvl = 1 / 8192
    check("while the calls are on, the sound is kept awake: a steady level, looped, about 78 dB down",
          got.get("wake"), [True, lvl, lvl])
    check("  and let go when the sound goes off", got.get("wakeAfter"), None)
    lines = [e for e in log if e[0] == "line"]
    check("the opening line is said once, as the audio comes on", len(lines), 1)
    if lines and plays:
        check("  and the first call, which ended while it was said, waits for it (%d ms after it began)"
              % (plays[0][2] - lines[0][1]), plays[0][2] >= lines[0][1] + 1000, True)
    check("the call already over when the switch went on is not played",
          any(e[1] == "EMS Common" and e[2] < 1500 for e in plays), False)
    check("each new call, in order, once",
          [e[1] for e in plays], ["Cass Co. Law Dispatch 1", "Cass Co. Law Dispatch 1", "Law Main 2",
                                  "EMS Common", "EMS Common", "Cass Co. Law Dispatch 1", "Law Main 2"])
    check("  its title in the line while it plays, the station turned down", got.get("first"),
          ["Cass Co. Law Dispatch 1", True, True])
    check("  Quiet after, the station back", (got.get("after3") or [None])[0::2], ["Quiet", False])
    names = [e[3] for e in plays[:3]]
    check("  the agency's name before its first call, not its second", names, [1, 1, 1])
    if len(plays) >= 3:
        gap = plays[2][2] - plays[1][2]
        check("  the unit's gap before another talkgroup: after the 0.5 s call, 0.8 s more (%d ms)" % gap,
              1250 <= gap <= 2000, True)
    chimes = [e for e in log if e[0] == "chime"]
    check("the alert waits for the call playing", got.get("holds"), "a call is playing")
    check("  and the next call waits for the alert", got.get("want"), "t:alert")
    if chimes and len(plays) >= 5:
        long_end = plays[3][2] + 2000
        check("  the tone sounds once the call is over, after the second's gap (%d ms after)" % (chimes[0][1] - long_end),
              900 <= chimes[0][1] - long_end <= 1800, True)
        check("  the waiting call starts only once the tone is over and a second more (%d ms after the tone)"
              % (plays[4][2] - chimes[0][1]), plays[4][2] >= got.get("seqUntil", 0) + 900, True)
    else:
        check("  the tone sounded and the waiting call played", (len(chimes), len(plays)), (1, 7))
    held = got.get("held") or [0, ""]
    check("a call that waited at Switchboard says how long", (held[0] >= 40, "held" in held[1]), (True, True))
    check("a restarted Switchboard: the call already played is not played again, the new one is",
          (got.get("played"), [e[1] for e in plays][-1:]), (7, ["Law Main 2"]))
    gone = got.get("gone") or ["", ""]
    check("a Switchboard gone: the now-playing line says so, and that it is asking again",
          (gone[0], "not answering" in gone[1], gone[1].endswith("asking again")), ("Not reaching the calls", True, True))
    check("nothing skipped", got.get("skipped"), 0)
httpd.shutdown()
httpd.server_close()

# ?p25=stream plays the stream where one is set
httpd, base = serve("http://127.0.0.1:%d/" % sb_port, stream="http://127.0.0.1:9/op25_stream_0")
if _browser.available():
    got = _browser.evaluate(base + "?p25=stream", "new Promise(async r => { for (let i = 0; i < 100 && !settings; i++) "
                            "await new Promise(z => setTimeout(z, 100)); r(JSON.stringify([feedMode(), settings.p25_feed])); })")
    check("?p25=stream plays the stream instead, where one is set", json.loads(got or "[]"), [False, True])
httpd.shutdown()
httpd.server_close()

# --- a conversation at a time (P25-SEQUENCING-PLAN.md, stage 2)
RULES = """
new Promise(async resolve => { try {
  for (let i = 0; i < 100 && !settings; i++) await new Promise(r => setTimeout(r, 100));
  const call = (tgid, air, end, extra) => Object.assign({ rec: { tgid, air, end }, ready: true }, extra || {});
  const pick = (q, conv, now) => { const p = feedNext(q, conv, now); return [p.i, p.until]; };
  const out = { hold: [FEED.holdS, FEED.maxHoldS] };
  out.empty = pick([], null, 100);
  // none open: the talk group whose waiting call started first
  out.none = pick([call("B", 50, 52), call("A", 48, 53)], null, 60);
  // A open (its last call ended at 100): A's reply plays ahead of B's older call
  out.mine = pick([call("B", 95, 99), call("A", 101, 103)], { tg: "A", end: 100 }, 104);
  // A open, nothing of A's waiting: wait for A, until 10 s after its last call
  out.wait = pick([call("B", 101, 102)], { tg: "A", end: 100 }, 104);
  // ... and once it has been quiet that long, B plays
  out.closed = pick([call("B", 101, 102)], { tg: "A", end: 100 }, 110.5);
  // a call of A's that starts more than 10 s on is a new conversation: B, older, first
  out.newConv = pick([call("B", 101, 102), call("A", 111, 112)], { tg: "A", end: 100 }, 113);
  // B has waited 90 s: it plays, though A has its reply waiting
  out.overdue = pick([call("B", 20, 22), call("A", 101, 103)], { tg: "A", end: 100 }, 112);
  // a call whose audio is not in yet is still the one chosen
  out.loading = pick([call("A", 101, 103, { ready: false }), call("B", 90, 99)], { tg: "A", end: 100 }, 104);
  // a call with no talk group does not hold anything, and is not held for A
  out.untitled = pick([call(null, 101, 102)], { tg: "A", end: 100 }, 104);
  // A's reply still on the air, begun 2 s after: held past the 10 s, a second at a time
  out.airConst = [FEED.airMs, FEED.airStaleMs];
  FEED.onAir = { A: 102 };
  out.airHolds = pick([call("B", 101, 102)], { tg: "A", end: 100 }, 111);
  // ... but not past 90 s from A's last call
  out.airMax = pick([call("B", 101, 102)], { tg: "A", end: 100 }, 190.5);
  // A on the air again, begun 11 s on: a new conversation, not held for
  FEED.onAir = { A: 111 };
  out.airNew = pick([call("B", 101, 102)], { tg: "A", end: 100 }, 112);
  // another talk group on the air holds nothing
  FEED.onAir = { C: 102 };
  out.airOther = pick([call("B", 101, 102)], { tg: "A", end: 100 }, 111);
  FEED.onAir = {};
  // the play log: sent to the unit in a batch, with this display's name; a unit that keeps none stops it
  const posts = [], realFetch2 = window.fetch;
  let answer = 200;
  window.fetch = async (u, o) => { posts.push([String(u), o && o.method, JSON.parse(o.body)]); return { ok: answer === 200, status: answer }; };
  playLogAdd({ id: "x1", tgid: 38601, tag: "Law Main 2", air: 10, end: 14 }, { start: 15, secs: 4, why: "next" });
  playLogAdd({ id: "x2", tgid: 38696, tag: "Fire", air: 11, end: 13 }, { saved: true, at: 700 });
  await playLogFlush();
  out.logSent = [posts.length, posts[0] && posts[0][0], posts[0] && posts[0][1], posts[0] && posts[0][2].display === playlogDisplay(),
                 posts[0] && posts[0][2].calls.map((c) => [c.id, c.tg, c.why || null, !!c.saved]), playlog.calls.length];
  answer = 500;
  playLogAdd({ id: "x3", tgid: 1, tag: "T", air: 1, end: 2 }, { start: 3, secs: 1, why: "next" });
  await playLogFlush();
  out.logKept = playlog.calls.length;
  answer = 404;
  await playLogFlush();
  playLogAdd({ id: "x4", tgid: 1, tag: "T", air: 1, end: 2 }, { start: 3, secs: 1, why: "next" });
  out.logOff = [playlog.off, playlog.calls.length, posts.length];
  clearTimeout(playlog.timer);
  playlog.timer = null;
  window.fetch = realFetch2;
  // why each was chosen, for the play log
  const why = (q, conv, now) => feedNext(q, conv, now).why;
  out.why = [why([call("B", 50, 52)], null, 60), why([call("B", 95, 99), call("A", 101, 103)], { tg: "A", end: 100 }, 104),
             why([call("B", 20, 22), call("A", 101, 103)], { tg: "A", end: 100 }, 112),
             why([call(null, 101, 102)], { tg: "A", end: 100 }, 104),
             why([call("B", 101, 102)], { tg: "A", end: 100 }, 110.5),
             why([call("B", 101, 102, { rec: { tgid: "B", air: 101, end: 102, emergency: true } })], { tg: "A", end: 100 }, 104),
             why([call("A", 101, 103), call("Z", 0, 3, { asked: true })], { tg: "A", end: 100 }, 104)];
  // the page asks its unit while a conversation is open and another's call waits, and only then
  const realFetch = window.fetch, asks = [];
  window.fetch = async (u) => { asks.push(String(u)); return { ok: true, json: async () => ({ now: 0, tgs: { A: 5 } }) }; };
  const t0 = (Date.now() - feed.offset) / 1000;
  Object.assign(feed, { on: true, gen: feed.gen + 1, conv: null, queue: [call("B", t0 - 2, t0 - 1)] });
  feedAirLoop(feed.gen);
  await new Promise(r => setTimeout(r, 1300));
  out.airIdle = asks.length;
  feed.conv = { tg: "A", end: t0 - 1 };
  await new Promise(r => setTimeout(r, 1300));
  out.airAsked = [asks.length >= 1, asks[0], FEED.onAir];
  Object.assign(feed, { on: false, gen: feed.gen + 1, conv: null, queue: [] });
  clearTimeout(feed.timer);
  window.fetch = realFetch;
  FEED.onAir = {};
  // stage 3: in order of importance
  out.tiersFromUnit = FEED.tiers;
  FEED.tiers = [["fire", "ems"], ["sheriff", "police"]];
  const named = (tgid, tag, air, end, extra) => Object.assign({ rec: { tgid, tag, air, end }, ready: true }, extra || {});
  out.rank = ["North EMS Dispatch", "Crow Wing County FIRE Main 1", "Law Main 2 Crow Wing Sheriff and all other Police",
              "DOT Brainerd St Cloud Dispatch", ""].map((t) => feedRank({ tag: t }));
  // an emergency plays next, though A's reply waits and A is open
  out.emergency = pick([named("A", "Cass Law", 101, 103), named("B", "DOT", 102, 104, { rec: { tgid: "B", tag: "DOT",
                        air: 102, end: 104, emergency: true } })], { tg: "A", end: 100, rank: 2 }, 105);
  // none open: Fire, newer, before DOT, older
  out.ranked = pick([named("D", "DOT Dispatch", 90, 92), named("F", "Fire Main 1", 95, 97)], null, 100);
  // within a rank, oldest first
  out.sameRank = pick([named("S", "Sheriff Main", 96, 97), named("P", "Police Main", 92, 93)], null, 100);
  // DOT open, nothing of DOT's waiting, Fire waiting: Fire now, no holding for DOT's reply
  out.noHold = pick([named("F", "Fire Main 1", 101, 102)], { tg: "D", end: 100, rank: 2 }, 103);
  out.noHoldWhy = feedNext([named("F", "Fire Main 1", 101, 102)], { tg: "D", end: 100, rank: 2 }, 103).why;
  // Fire open, DOT waiting: hold for Fire's reply
  out.holdHigher = pick([named("D", "DOT Dispatch", 101, 102)], { tg: "F", end: 100, rank: 0 }, 103);
  // DOT has waited 90 s: it plays before Fire, which has just come
  out.overdueLow = pick([named("F", "Fire Main 1", 101, 102), named("D", "DOT Dispatch", 10, 12)], null, 103);
  // stage 4: busy days
  out.limits = [FEED.behindS, FEED.savedS];
  FEED.incident = { tgs: ["D"], since: 0 };
  out.incidentRank = [feedRank({ tgid: "D", tag: "DOT Dispatch" }), feedRank({ tgid: "F", tag: "Fire Main 1" })];
  // DOT in the incident: its call before Fire's, older
  out.incidentFirst = pick([named("F", "Fire Main 1", 90, 92), named("D", "DOT Dispatch", 95, 97)], null, 100);
  FEED.incident = { tgs: ["F"], since: 0 };
  out.deferred = ["DOT Dispatch", "Fire Main 1", "Sheriff Main"].map((t, k) => feedDeferred({ tgid: "X" + k, tag: t }));
  // Fire's incident: DOT has waited 100 s, a Sheriff call has just come: the Sheriff's first
  out.deferredWaits = pick([named("D", "DOT Dispatch", 0, 2), named("S", "Sheriff Main", 101, 102)], null, 103);
  // ... and with nothing else waiting, DOT plays
  out.deferredPlays = pick([named("D", "DOT Dispatch", 0, 2)], null, 103);
  // no tiers: no routine rank, nothing deferred
  FEED.tiers = [];
  out.noTiers = feedDeferred({ tgid: "D", tag: "DOT Dispatch" });
  FEED.incident = null;
  out.noIncident = feedRank({ tgid: "F", tag: "Fire Main 1" });
  // 10 min behind: saved, not played; an emergency and a call touched to play never are
  out.late = feedLate([call("A", 0, 10), call("B", 500, 600), call("E", 0, 5, { rec: { tgid: "E", air: 0, end: 5, emergency: true } }),
                       call("T", 0, 8, { asked: true }), call("C", 0, 3)], 611);
  // a call touched plays next, ahead of the open conversation's reply
  out.asked = pick([call("A", 101, 103), call("Z", 0, 3, { asked: true })], { tg: "A", end: 100 }, 104);
  // the saved calls under the now-playing line, newest first; one past 30 min is let go
  feed.saved = [{ id: "a", tgid: "1", tag: "DOT Dispatch", air: 1000, end: 1004, secs: 4 },
                { id: "b", tgid: "2", tag: "Breezy Point Public Works", air: 1200, end: 1206, secs: 6 },
                { id: "c", tgid: "3", tag: "Old", air: 10, end: 12, secs: 2 }];
  savedDraw(1900);
  const box = document.getElementById("p25saved");
  out.savedList = [box.hidden, box.querySelector(".ps-head").textContent,
                   [...box.querySelectorAll("li button")].map((b) => b.textContent.split("  ")[1])];
  box.querySelector(".ps-head").click();
  out.savedOpen = getComputedStyle(box.querySelector("ol")).display;
  feed.saved = [];
  savedDraw(1900);
  out.savedGone = box.hidden;
  resolve(JSON.stringify(out));
} catch (e) { resolve(JSON.stringify({ error: String(e && e.stack || e) })); } })
"""
# with a Switchboard set (one that is not there): the page as a unit with P25 audio has it
httpd, base = serve("http://127.0.0.1:%d" % _browser._free_port())
if _browser.available():
    r = json.loads(_browser.evaluate(base, RULES) or "{}")
    check("conversations: the page's rules ran", r.get("error"), None)
    check("  held 10 s on the air clock, and never more than 90 s", r.get("hold"), [10, 90])
    check("  nothing waiting, nothing to play", r.get("empty"), [-1, None])
    check("  none open: the call that started first", r.get("none"), [1, None])
    check("  one open: its talk group's next call ahead of an older one", r.get("mine"), [1, None])
    check("  one open and nothing of it waiting: wait for it until it has been quiet 10 s", r.get("wait"), [-1, 110])
    check("  quiet 10 s: closed, the waiting call plays", r.get("closed"), [0, None])
    check("  its talk group 11 s later is a new conversation, after the older one", r.get("newConv"), [0, None])
    check("on the air: the unit asked every second, an answer 3 s old saying nothing", r.get("airConst"), [1000, 3000])
    check("  its reply still being said: held past 10 s, looked at again in a second", r.get("airHolds"), [-1, 112])
    check("  but never past 90 s from its last call", r.get("airMax"), [0, None])
    check("  its talk group on the air again 11 s on: a new conversation, not held for", r.get("airNew"), [0, None])
    check("  another talk group on the air holds nothing", r.get("airOther"), [0, None])
    check("  not asked with no conversation open", r.get("airIdle"), 0)
    check("the reasons for the play log: next, conversation, overdue, loose, next once held, emergency, asked",
          r.get("why"), ["next", "conversation", "overdue", "loose", "next", "emergency", "asked"])
    check("  a higher rank cutting in on a held conversation: ahead", r.get("noHoldWhy"), "ahead")
    check("the play log: sent to the unit in one batch, named for this display, played and saved",
          r.get("logSent"), [1, "api/p25/played", "POST", True, [["x1", "38601", "next", False], ["x2", "38696", None, True]], 0])
    check("  kept for another try when the unit cannot take it", r.get("logKept"), 1)
    check("  and a unit that keeps no log stops it: nothing more kept or sent", r.get("logOff"), [True, 0, 3])
    check("  asked of this unit while one is open and another call waits", r.get("airAsked"),
          [True, "api/p25/air", {"A": 5}])
    check("  a call held 90 s plays next, whatever is open", r.get("overdue"), [0, None])
    check("  a call still downloading is chosen all the same, and waited for", r.get("loading"), [0, None])
    check("  a call with no talk group is not held for one", r.get("untitled"), [0, None])
    check("importance: the unit's tiers reach the page, none set here", r.get("tiersFromUnit"), [])
    check("  each talk group's rank: Fire and EMS first, case ignored, then Sheriff and Police, then the rest",
          r.get("rank"), [0, 0, 1, 2, 2])
    check("  an emergency plays next, ahead of the open conversation's reply", r.get("emergency"), [1, None])
    check("  none open: the first rank first, though another waited longer", r.get("ranked"), [1, None])
    check("  within a rank, oldest first", r.get("sameRank"), [1, None])
    check("  no holding the floor for a lower rank's reply while a higher rank's call waits",
          r.get("noHold"), [0, None])
    check("  but for a higher rank's reply, a lower one waits", r.get("holdHigher"), [-1, 110])
    check("  a call held 90 s plays first, whatever its rank", r.get("overdueLow"), [1, None])
    check("busy days: 10 min behind the air at most; a saved call kept 30 min", r.get("limits"), [600, 1800])
    check("  an incident's talk group ranks above every tier", r.get("incidentRank"), [-1, 0])
    check("  its call plays before the first tier's, older", r.get("incidentFirst"), [1, None])
    check("  the last rank outside it is deferred, the tiers are not", r.get("deferred"), [True, False, False])
    check("  a deferred call waits behind the others, past the 90 s limit too", r.get("deferredWaits"), [1, None])
    check("  and plays when nothing else waits", r.get("deferredPlays"), [0, None])
    check("  with no tiers set, nothing is deferred", r.get("noTiers"), False)
    check("  the incident over, the rank is the tier's again", r.get("noIncident"), 0)
    check("  calls 10 min behind are saved, last first; never an emergency or a call touched",
          r.get("late"), [4, 0])
    check("  a saved call touched plays next, ahead of the open conversation's reply", r.get("asked"), [1, None])
    check("  the saved calls listed under the now-playing line, newest first, one past 30 min let go",
          r.get("savedList"), [False, "2 calls saved, not played: more than 10 min behind the air",
                               ["Breezy Point Public Works · 6 s", "DOT Dispatch · 4 s"]])
    check("  touching the line opens the list", r.get("savedOpen"), "block")
    check("  none saved: no line", r.get("savedGone"), True)
httpd.shutdown()
httpd.server_close()
httpd, base = serve("", tiers=[["Fire", " EMS "], ["sheriff"]])
if _browser.available():
    got = json.loads(_browser.evaluate(base, "new Promise(async r => { for (let i = 0; i < 100 && !settings; i++) "
                                             "await new Promise(z => setTimeout(z, 100)); "
                                             "r(JSON.stringify([settings.p25_tiers, FEED.tiers])); })") or "[]")
    check("  the unit's tiers, as sitrep.toml has them, reach the page, in small letters",
          got, [[["fire", "ems"], ["sheriff"]]] * 2)
httpd.shutdown()
httpd.server_close()

fake = FakeSwitchboard()
sb = ThreadingHTTPServer(("127.0.0.1", sb_port), SB)
sb.daemon_threads = True
threading.Thread(target=sb.serve_forever, daemon=True).start()


def talk():
    """Two talk groups at once, then one that runs long while another waits."""
    fake.asked.clear()
    end = time.monotonic() + 60
    while time.monotonic() < end and not any(a.startswith("/api/feed") and "wait=8" in a for a in fake.asked):
        time.sleep(0.1)
    time.sleep(0.3)
    fake.add("38401", "Cass Co. Law Dispatch 1", 0.5)     # Cass asks
    time.sleep(0.1)
    fake.add("38603", "Law Main 2", 0.5)                  # Law Main 2, meanwhile
    time.sleep(1.0)
    fake.add("38401", "Cass Co. Law Dispatch 1", 0.5)     # Cass's answer: before Law Main 2
    time.sleep(7.0)                                       # all three over, Cass's 3 s hold too
    fake.add("38696", "EMS Common", 0.5)                  # EMS starts a long one
    time.sleep(0.2)
    fake.add("38615", "Fire Main 1", 0.5)                 # Fire waits...
    for _ in range(6):
        time.sleep(1.5)
        fake.add("38696", "EMS Common", 0.5)              # ... while EMS goes on, 1.5 s apart
    time.sleep(3)
    sb.shutdown()
    sb.server_close()


TALK = """
new Promise(async resolve => { try {
  const nap = (ms = 50) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 100 && !(settings && document.getElementById("nowplaying")); i++) await nap(100);
  FEED.holdS = 3;           // short, for the test: 10 on a unit
  FEED.maxHoldS = 4;
  FEED.passedS = 2;
  const log = [];
  const realPlay = feedPlay;
  feedPlay = (item) => { realPlay(item); log.push([item.rec.tag, np.held]); };
  audioSet(true);
  for (let i = 0; i < 600 && feed.played < 11; i++) await nap();
  for (let i = 0; i < 100 && (feed.playing || feed.queue.length); i++) await nap();
  audioSet(false);
  resolve(JSON.stringify({ log, skipped: feed.skipped }));
} catch (e) { resolve(JSON.stringify({ error: String(e && e.stack || e) })); } })
"""
httpd, base = serve("http://127.0.0.1:%d/" % sb_port)
if _browser.available():
    t = threading.Thread(target=talk, daemon=True)
    t.start()
    try:
        got = json.loads(_browser.evaluate(base, TALK, settle=0.5, gesture=True) or "{}")
    finally:
        t.join(40)
    check("conversations in a real browser: the script ran", got.get("error"), None)
    tags = [e[0] for e in got.get("log") or []]
    check("  Cass's answer plays before the call that came between, Law Main 2 after both",
          tags[:3], ["Cass Co. Law Dispatch 1", "Cass Co. Law Dispatch 1", "Law Main 2"])
    held = (got.get("log") or [[None, 0]] * 3)[2][1]
    check("  and Law Main 2, held for the conversation, says so (%s s)" % held, held >= 2, True)
    rest = tags[3:]
    fire = rest.index("Fire Main 1") if "Fire Main 1" in rest else -1
    check("  a call held past the limit plays between two calls of the one going on, not after it ends",
          (len(rest), 1 < fire < len(rest) - 1), (8, True))
    check("  every call played, none skipped", (len(tags), got.get("skipped")), (11, 0))
httpd.shutdown()
httpd.server_close()

finish()
