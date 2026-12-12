"""The scanner page, on a port of its own: anyone on the network watches and hears the P25 calls.

Scott, 2026-12-12: "It would also be nice if there were a port users could
use to view and/or hear the feed. If they can do both at one, that's most
ideal, but, work arounds may be required." And the site's name "in or
near the scanner window".

Proves, against a stand-in Switchboard and a stand-in OP25 on the Jenkins
site:

- [scanner] port is 8096 unless set; 0 turns it off; anything but a port,
  or the display's own port, is refused.
- start_scanner gives no port, with one line in the log, when it is 0,
  when there is no Switchboard to play from, and when the port is taken.
- On the scanner's port: the scanner page and its files, the settings it
  needs and no more, the feed, a call's audio, the encrypted calls with
  the site, the talk groups on the air. Everything else of SITREP is a
  404 there (the display, the map's data, the settings, the station, the
  meters), and so is every POST: a listener's play is not logged. The
  display's own port is as it was.
- In a real browser, watching with nothing pressed: the site by name in
  the header and in the now-playing line, the calls Switchboard holds,
  newest first, a new call in the list as it ends, the line saying when
  the last call was, and nothing playing.
- Pressing Listen plays each new call as it ends, its talk group in the
  line after the site; a call touched in the list plays next.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import array
import io
import json
import logging
import math
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from _check import check, finish

import _browser
from sitrep import config, op25, server, sites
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

    def add(self, tgid, tag, secs, ago=0.0):
        with self.cv:
            self.seq += 1
            end = time.time() - ago
            ident = "audio0-%.3f" % (end - secs)
            rec = {"seq": self.seq, "id": ident, "kind": "p25", "inst": "audio0", "channel": "A1",
                   "air": end - secs, "end": end, "secs": secs, "tgid": tgid,
                   "title": "[%s] %s" % (tgid, tag), "tag": tag, "clip": "api/clip/%s.wav" % ident,
                   "name": None, "name_quiet_s": 120.0, "gap": 0.2}
            self.clips.append(rec)
            self.wavs["clip/" + ident] = tone_wav(secs)
            self.cv.notify_all()
            return rec

    def feed(self, after, wait):
        deadline = time.monotonic() + wait
        with self.cv:
            if after > self.seq:
                after = 0
            while self.seq <= after and time.monotonic() < deadline:
                self.cv.wait(deadline - time.monotonic())
            return {"now": time.time(), "seq": self.seq, "boot": self.boot,
                    "clips": [c for c in self.clips if c["seq"] > after]}


fake = FakeSwitchboard()


class SB(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/api/feed":
            q = parse_qs(u.query)
            body, ctype = json.dumps(fake.feed(int(q["after"][0]), float(q["wait"][0]))).encode(), "application/json"
        elif u.path.startswith("/api/") and u.path.endswith(".wav") and u.path[5:-4] in fake.wavs:
            body, ctype = fake.wavs[u.path[5:-4]], "audio/wav"
        else:
            self.send_error(404)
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

# -- OP25 on the Jenkins site, named from the site export --
EXPORT = ("RFSS,Site Dec,Site Hex,Site NAC,Description,County Name,Lat,Lon,Range,Frequencies,,,,,,,,\n"
          "5,18,12,406,Jenkins,Crow Wing,46.614964,-94.305376,20,851.375,852.975000c,856.2625,857.2625,"
          "858.262500c,851.7,853.6875,,\n")
TRUNK = {"json_type": "trunk_update", "0": {"top_line": "P25 Site 5.18", "system": "MN ARMER", "rfid": 5, "stid": 18}}
mon = op25.Monitor("http://op25.test", Store(), interval=3,
                   getter=lambda url: [TRUNK, {"json_type": "channel_update", "channels": []}],
                   sites=sites.Sites(table=sites.parse(EXPORT)))
mon.poll()


def keep_polling():
    # A site goes unnamed when OP25 has not answered lately: this one answers.
    while True:
        time.sleep(2)
        mon.poll()


threading.Thread(target=keep_polling, daemon=True).start()


def display(switchboard="http://127.0.0.1:%d" % sb_port):
    cfg = config.load(None)
    cfg["sources"]["op25"]["enabled"] = True
    cfg["sources"]["op25"]["switchboard"] = switchboard
    port = _browser._free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), [mon], cfg)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % port


def get(url, method="GET", body=None):
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"Content-Type": "application/json"} if body is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()


# -- the setting --
check("[scanner] port: 8096 unless set", config.load(None)["scanner"]["port"], 8096)


def refused(port, server_port=8095):
    """The scanner's port as sitrep.toml would give it, or why it is refused."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "s.toml"
        p.write_text("[server]\nport = %d\n[scanner]\nport = %s\n" % (server_port, port))
        try:
            return config.load(p)["scanner"]["port"]
        except ValueError as e:
            return "refused: " + str(e)


check("  0 for no scanner page", refused(0), 0)
check("  not a port: refused", refused('"8096"').startswith("refused"), True)
check("  out of range: refused", refused(70000).startswith("refused"), True)
check("  the display's own port: refused", refused(8095), "refused: scanner.port must differ from server.port (8095)")

# -- when there is no scanner port --
httpd, base = display()
check("start_scanner: port 0, none", server.start_scanner(httpd, "127.0.0.1", 0), None)
bare, bare_base = display(switchboard="")
caught.lines.clear()
check("  no Switchboard to play from: none", server.start_scanner(bare, "127.0.0.1", _browser._free_port()), None)
check("  and the log says why", [x for x in caught.lines if x.startswith("scanner:")],
      ["scanner: no Switchboard is set ([sources.op25] switchboard), so no scanner port"])
bare.shutdown()
bare.server_close()
with socket.socket() as taken:
    taken.bind(("127.0.0.1", 0))
    taken.listen(1)
    caught.lines.clear()
    check("  its port taken: none", server.start_scanner(httpd, "127.0.0.1", taken.getsockname()[1]), None)
    check("  and the log says why", any(x.startswith("scanner: port %d cannot be had" % taken.getsockname()[1])
                                        for x in caught.lines), True)

# -- the scanner's port --
fake.add(2001, "North EMS Dispatch", 1.0, ago=90)
fake.add(3005, "Law Main 1 Brainerd", 1.0, ago=60)
sport = _browser._free_port()
caught.lines.clear()
scan = server.start_scanner(httpd, "127.0.0.1", sport)
sbase = "http://127.0.0.1:%d/" % sport
check("start_scanner: serving, and the log says where", (scan is not None, caught.lines[-1:]),
      (True, ["scanner page at http://127.0.0.1:%d/" % sport]))

code, ctype, body = get(sbase)
check("/ is the scanner page", (code, ctype.split(";")[0], b'id="sc-listen"' in body, b"p25.js" in body),
      (200, "text/html", True, True))
check("  its files", [get(sbase + f)[0] for f in ("scanner.js", "scanner.css", "style.css", "p25.js")],
      [200, 200, 200, 200])
code, _, body = get(sbase + "api/settings")
st = json.loads(body)
check("  the settings it needs, no more: the feed on, no stream, no map, no station",
      (code, sorted(st), st["p25_feed"], st["op25_stream"]),
      (200, ["op25_stream", "p25_feed", "p25_tiers", "started", "station_name", "version"], True, ""))
code, _, body = get(sbase + "api/p25/feed?after=0&wait=0")
got = json.loads(body)
check("  the feed, relayed from Switchboard", (code, [c["tag"] for c in got["clips"]]),
      (200, ["North EMS Dispatch", "Law Main 1 Brainerd"]))
code, ctype, body = get(sbase + "api/p25/" + got["clips"][0]["clip"].replace("api/", ""))
check("  a call's audio", (code, ctype, body[:4]), (200, "audio/wav", b"RIFF"))
code, _, body = get(sbase + "api/p25/secure")
check("  the encrypted calls, with the site by name",
      (code, json.loads(body).get("site")),
      (200, {"id": "5.18", "system": "MN ARMER", "name": "Jenkins", "county": "Crow Wing"}))
check("  the talk groups on the air", get(sbase + "api/p25/air")[0], 200)
check("everything else of SITREP is a 404 there",
      {p: get(sbase + p)[0] for p in ("index.html", "app.js", "darkmap.js", "api/events", "api/config",
                                      "api/report", "api/receiver", "api/listen", "api/listen.wav",
                                      "api/incidents", "api/roads", "api/p25/played", "playlog.html",
                                      "../server.py", "%2e%2e/server.py")},
      {p: 404 for p in ("index.html", "app.js", "darkmap.js", "api/events", "api/config",
                        "api/report", "api/receiver", "api/listen", "api/listen.wav",
                        "api/incidents", "api/roads", "api/p25/played", "playlog.html",
                        "../server.py", "%2e%2e/server.py")})
check("  and every POST, the play log's among them",
      [get(sbase + p, "POST", b"{}")[0] for p in ("api/p25/played", "api/config", "api/incidents", "api/tune")],
      [404, 404, 404, 404])
code, _, body = get(base)
check("the display's own port as it was: its page, with the shared player",
      (code, b'src="p25.js"' in body and b'src="app.js"' in body, get(base + "api/events")[0]), (200, True, 200))

# -- in a real browser --
stop = threading.Event()


def new_calls(prefix, every=2.5):
    n = 0
    while not stop.is_set():
        time.sleep(every)
        n += 1
        fake.add(4000 + n, "%s %d" % (prefix, n), 1.0)


WATCH = """
new Promise(async resolve => {
  const nap = (ms = 100) => new Promise(r => setTimeout(r, ms));
  const out = {};
  const rows = () => [...document.querySelectorAll("#sc-calls .c-tag")].map(e => e.textContent);
  const bar = document.getElementById("nowplaying");
  for (let i = 0; i < 100 && !(rows().length && document.getElementById("sc-site").textContent); i++) await nap();
  out.head = [document.getElementById("sc-site").textContent, document.getElementById("sc-where").textContent,
              document.title];
  out.first = rows();
  for (let i = 0; i < 150 && !rows().some(t => /^Watch /.test(t)); i++) await nap();
  out.later = rows().slice(0, 1);
  await nap(400);
  out.line = [bar.hidden, bar.querySelector(".np-state").textContent, bar.querySelector(".np-tag").textContent,
              /^Jenkins · last call /.test(bar.querySelector(".np-meta").textContent)];
  out.playing = [feed.on, audio.on, document.getElementById("sc-listen").textContent];
  resolve(JSON.stringify(out));
})
"""

HEAR = """
new Promise(async resolve => {
  const nap = (ms = 100) => new Promise(r => setTimeout(r, ms));
  const out = { tags: [] };
  const bar = document.getElementById("nowplaying");
  for (let i = 0; i < 100 && !document.querySelectorAll("#sc-calls li").length; i++) await nap();
  document.getElementById("sc-listen").click();
  for (let i = 0; i < 50 && !(feed.on && audio.on); i++) await nap();
  out.on = [feed.on, document.getElementById("sc-listen").textContent];
  const tag = () => bar.querySelector(".np-tag").textContent;
  for (let i = 0; i < 150 && !/^Hear /.test(tag()); i++) await nap();
  out.air = [bar.querySelector(".np-state").textContent, tag(),
             /^Jenkins · TG 40\\d\\d · /.test(bar.querySelector(".np-meta").textContent)];
  await nap(300);
  out.marked = [...document.querySelectorAll("#sc-calls li.playing .c-tag")].map(e => e.textContent);
  const old = [...document.querySelectorAll("#sc-calls li")].find(li => /North EMS/.test(li.textContent));
  old.querySelector("button").click();
  for (let i = 0; i < 150 && tag() !== "North EMS Dispatch"; i++) { out.tags.push(tag()); await nap(); }
  out.asked = tag();
  out.tags = [...new Set(out.tags)];
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    t = threading.Thread(target=new_calls, args=("Watch",), daemon=True)
    t.start()
    try:
        got = json.loads(_browser.evaluate(sbase, WATCH, width=412, height=900, settle=0.5) or "{}")
    finally:
        stop.set()
        t.join(5)
    check("watching: the site by name in the header, its system, number and county beneath, and in the tab",
          got.get("head"), ["Jenkins", "MN ARMER site 5.18 · Crow Wing County", "Scanner · Jenkins"])
    check("  the calls Switchboard holds, newest first", got.get("first"),
          ["Law Main 1 Brainerd", "North EMS Dispatch"])
    check("  a new call in the list as it ends", got.get("later"), ["Watch 1"])
    check("  the line shown, quiet, the site and when the last call was", got.get("line"),
          [False, "Audio", "Quiet", True])
    check("  and nothing playing, with nothing pressed", got.get("playing"), [False, False, "Listen"])

    stop.clear()
    t = threading.Thread(target=new_calls, args=("Hear",), daemon=True)
    t.start()
    try:
        got = json.loads(_browser.evaluate(sbase, HEAR, width=412, height=900, settle=0.5, gesture=True) or "{}")
    finally:
        stop.set()
        t.join(5)
    check("Listen pressed: the calls play", got.get("on"), [True, "Stop"])
    check("  a new call plays as it ends, the site before its talk group", (got.get("air") or [None] * 3)[0::2],
          ["On air", True])
    check("  and it is marked in the list", bool(got.get("marked")) and got["marked"][0].startswith("Hear "), True)
    check("  a call touched in the list plays next", got.get("asked"), "North EMS Dispatch")

scan.shutdown()
scan.server_close()
httpd.shutdown()
httpd.server_close()
finish()
