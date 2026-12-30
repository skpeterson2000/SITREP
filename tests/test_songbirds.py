"""Which SongBird SITREP uses: one heard on the network by default, or this unit's own.

Scott, 2026-12-13: "when a remote unit on the network is using RAVEN, that
should be the RAVEN feed employed by SITREP by default. There can be a
switch for local raven ... SITREP should serve the information more than
create it." And: "There MAY be times that the remote RAVEN is used for
signal sampling and intelligence tasks, so retaining a local option is
crucial."

Proves:

- A SongBird's greeting (SongBird's songbird/suite.py shape) is read for its
  address and machine; another member's greeting, junk, and a SongBird
  greeting without an http address are not SongBirds.
- The finder uses the first SongBird heard, keeps using it while it is heard
  even after another arrives, moves to the other when it goes quiet
  (STALE_S), and says "no SongBird heard" when none is; a machine named in
  [songbird] machine is used and no other, case aside.
- It listens for real: a greeting sent to its UDP port on 127.0.0.1 is
  heard, and a second socket can share the port (HallPass on the same
  machine).
- "auto" with from = "network" is the finder; with from = "unit" this
  unit's SongBird at 127.0.0.1:7283; an address written out is used as it is.
- The NOAA source fetches from the SongBird in use and fails with the reason
  when none is heard; the station player and the receiver meter do the
  same, and the station starts SongBird's service only for this unit's own.
  A station from a SongBird found on the network is recorded only while a
  display plays it: another machine's radio, borrowed.
- Config: [songbird] defaults to the network, a bad from or address is
  refused, and the Settings dialog may change [songbird] from and machine and
  writes an empty address as "auto".
"""

import json
import socket
import sys
import tempfile
import time
from pathlib import Path

from _check import check, finish

from sitrep import catalog, config, listen, songbirds, receiver, settings
from sitrep.events import Store


def hello(machine, url, member="songbird", **more):
    body = {"hallpass": 1, "member": member, "name": member.upper(), "role": "receiver",
            "machine": machine, "url": url, "version": "1", "state": "idle", "sent": 0}
    body.update(more)
    return json.dumps(body).encode()


# --- greetings ---
g = songbirds.greeting(hello("Duluth", "http://192.0.2.31:7283/"))
check("a SongBird's greeting gives its address", g and g["url"], "http://192.0.2.31:7283")
check("and its machine", g and g["machine"], "Duluth")
check("another member is not a SongBird", songbirds.greeting(hello("Duluth", "http://192.0.2.31:8000/", member="switchboard")), None)
check("junk is not a SongBird", songbirds.greeting(b"\xff\x00 not json"), None)
check("a SongBird with no http address is not used", songbirds.greeting(hello("Duluth", "file:///etc/passwd")), None)
check("a greeting without a machine takes the sender's address",
      songbirds.greeting(hello("", "http://192.0.2.9:7283/"), "192.0.2.9")["machine"], "192.0.2.9")
held = songbirds.greeting(hello("Duluth", "http://192.0.2.31:7283/", holding={"what": "RTL", "by": "x"}))
check("a SongBird holding its radio says so", bool(held["holding"]), True)

# --- choosing ---
now = [1000.0]
f = songbirds.Finder(clock=lambda: now[0])
try:
    f.base()
    got = "no raise"
except songbirds.NotHeard as e:
    got = str(e)
check("nothing heard: says so", got, "no SongBird heard on the network")
f.hear(hello("Duluth", "http://192.0.2.31:7283/"))
check("the first SongBird heard is used", f.base(), "http://192.0.2.31:7283")
now[0] += 2
f.hear(hello("RedwoodFalls", "http://192.0.2.39:7283/"))
check("a second heard does not take over", f.base(), "http://192.0.2.31:7283")
check("both are listed, first heard first", [h["machine"] for h in f.status()["heard"]], ["Duluth", "RedwoodFalls"])
for _ in range(5):              # RedwoodFalls keeps greeting; Duluth has gone quiet
    now[0] += 5
    f.hear(hello("RedwoodFalls", "http://192.0.2.39:7283/"))
check("the one in use gone quiet: the other is used", f.base(), "http://192.0.2.39:7283")
f.hear(hello("Duluth", "http://192.0.2.31:7283/"))
check("and kept when the first comes back", f.base(), "http://192.0.2.39:7283")
check("status names the one in use", f.status()["using"], "http://192.0.2.39:7283")

named = songbirds.Finder("duluth", clock=lambda: now[0])
named.hear(hello("RedwoodFalls", "http://192.0.2.39:7283/"))
try:
    named.base()
    got = "no raise"
except songbirds.NotHeard as e:
    got = str(e)
check("a named machine not heard: says so, uses no other", got, "SongBird on duluth is not heard on the network")
named.hear(hello("Duluth", "http://192.0.2.31:7283/"))
check("the named machine heard, case aside, is used", named.base(), "http://192.0.2.31:7283")

# --- listening for real ---
probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
probe.bind(("127.0.0.1", 0))
port = probe.getsockname()[1]
probe.close()
live = songbirds.Finder(port=port).start()
share = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
share.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
if hasattr(socket, "SO_REUSEPORT"):
    share.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
try:
    share.bind(("", port))
    shared = True
except OSError:
    shared = False
share.close()
check("another program can share the port (HallPass)", shared, True)
out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
for _ in range(20):
    out.sendto(hello("Duluth", "http://192.0.2.31:7283/"), ("127.0.0.1", port))
    time.sleep(0.1)
    if live.current():
        break
out.close()
check("a greeting sent to the port is heard", [h["machine"] for h in live.current()], ["Duluth"])
live.stop()

# --- what "auto" means ---
check("auto on the network is the finder", songbirds.address("auto", "network", f) == f.base, True)
check("auto on this unit is its own SongBird", songbirds.address("auto", "unit", f), "http://127.0.0.1:7283")
check("an address written out is used as it is", songbirds.address("http://192.0.2.5:7283", "network", f),
      "http://192.0.2.5:7283")

# --- the consumers ---
cfg = config.parse({"sources": {"songbird": {"enabled": True}}})
check("[songbird] is the network by default", (cfg["songbird"]["from"], cfg["songbird"]["machine"]), ("network", ""))
check("the SongBird addresses are auto by default", (cfg["sources"]["songbird"]["url"], cfg["listen"]["url"]), ("auto", "auto"))
asked = []


def getter(url, headers=None, **kw):
    asked.append(url)
    return b'{"alerts": []}'


src = [s for s in catalog.build(cfg, Store(), getter=getter, finder=f) if s.name == "songbird"][0]
src.poll()
check("the NOAA source fetches from the SongBird in use", asked[-1:], ["http://192.0.2.39:7283/api/alerts?active=1"])
quiet = songbirds.Finder(clock=lambda: now[0])
src2 = [s for s in catalog.build(cfg, Store(), getter=getter, finder=quiet) if s.name == "songbird"][0]
check("none heard: the source fails with the reason", (src2.poll(), src2.last_error),
      (False, "no SongBird heard on the network"))

with tempfile.TemporaryDirectory() as tmp:
    opened = []

    def opener(url):
        opened.append(url)
        raise OSError("refused")

    st = listen.Station(quiet.base, 97.1, "wfm", folder=Path(tmp) / "a", opener=opener)
    check("the station with none heard says so", st.record_once(), "no SongBird heard on the network")
    st2 = listen.Station(f.base, 97.1, "wfm", folder=Path(tmp) / "b", opener=opener)
    st2.record_once()
    check("the station asks the SongBird in use", opened[-1].startswith("http://192.0.2.39:7283/api/audio?freq=97.1"), True)

    st3 = listen.Station(f.base, 97.1, "wfm", folder=Path(tmp) / "c", opener=opener, on_demand=True)
    check("a network SongBird is borrowed only while a display plays", (st3.wanted(), st3.status()["resting"]), (False, True))
    st3.listening(+1)
    check("and is while one does", st3.wanted(), True)
    check("with no service started or stopped", st3._wake(), False)
    check("this unit's SongBird with no service still records all the time",
          listen.Station("http://127.0.0.1:7283", 97.1, "wfm",
                         folder=Path(tmp) / "d", opener=opener).wanted(), True)

meter = receiver.Receiver(quiet.base, getter=getter)
check("the meter with none heard gives the reason", meter.reading(),
      {"ok": False, "reason": "no SongBird heard on the network"})

for bad, why in (({"songbird": {"from": "elsewhere"}}, "songbird.from"),
                 ({"listen": {"url": "192.0.2.5"}}, "listen.url"),
                 ({"sources": {"songbird": {"url": "ftp://x"}}}, "sources.songbird.url")):
    try:
        config.parse(bad)
        got = "taken"
    except ValueError as e:
        got = why in str(e)
    check("refused: " + why, got, True)

check("Settings may change songbird.from", settings.FIELDS["songbird.from"]("unit", "songbird.from"), "unit")
check("and songbird.machine", settings.FIELDS["songbird.machine"]("Duluth", "songbird.machine"), "Duluth")
check("an empty address from the dialog is auto", settings.FIELDS["sources.songbird.url"]("", "x"), "auto")
try:
    settings.FIELDS["songbird.from"]("anywhere", "songbird.from")
    got = "taken"
except settings.Invalid:
    got = "refused"
check("and not to anything else", got, "refused")

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "sitrep.toml"
    path.write_text('[sources.songbird]\nenabled = true\nurl = "http://127.0.0.1:7283"\n', encoding="utf-8")
    ed = settings.Editor(path)
    ed.save({"set": {"songbird.from": "unit", "songbird.machine": "Duluth", "sources.songbird.url": ""}})
    back = config.load(path)
    check("a save writes [songbird] and auto", (back["songbird"]["from"], back["songbird"]["machine"],
                                              back["sources"]["songbird"]["url"]), ("unit", "Duluth", "auto"))

sys.exit(finish())
