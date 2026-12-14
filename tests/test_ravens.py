"""Which RAVEN SITREP uses: one heard on the network by default, or this unit's own.

Scott, 2026-12-13: "when a remote unit on the network is using RAVEN, that
should be the RAVEN feed employed by SITREP by default. There can be a
switch for local raven ... SITREP should serve the information more than
create it." And: "There MAY be times that the remote RAVEN is used for
signal sampling and intelligence tasks, so retaining a local option is
crucial."

Proves:

- A RAVEN's greeting (RAVEN's raven/suite.py shape) is read for its
  address and machine; another member's greeting, junk, and a RAVEN
  greeting without an http address are not RAVENs.
- The finder uses the first RAVEN heard, keeps using it while it is heard
  even after another arrives, moves to the other when it goes quiet
  (STALE_S), and says "no RAVEN heard" when none is; a machine named in
  [raven] machine is used and no other, case aside.
- It listens for real: a greeting sent to its UDP port on 127.0.0.1 is
  heard, and a second socket can share the port (HallPass on the same
  machine).
- "auto" with from = "network" is the finder; with from = "unit" this
  unit's RAVEN at 127.0.0.1:7283; an address written out is used as it is.
- The NOAA source fetches from the RAVEN in use and fails with the reason
  when none is heard; the station player and the receiver meter do the
  same, and the station starts RAVEN's service only for this unit's own.
  A station from a RAVEN found on the network is recorded only while a
  display plays it: another machine's radio, borrowed.
- Config: [raven] defaults to the network, a bad from or address is
  refused, and the Settings dialog may change [raven] from and machine and
  writes an empty address as "auto".
"""

import json
import socket
import sys
import tempfile
import time
from pathlib import Path

from _check import check, finish

from sitrep import catalog, config, listen, ravens, receiver, settings
from sitrep.events import Store


def hello(machine, url, member="raven", **more):
    body = {"hallpass": 1, "member": member, "name": member.upper(), "role": "receiver",
            "machine": machine, "url": url, "version": "1", "state": "idle", "sent": 0}
    body.update(more)
    return json.dumps(body).encode()


# --- greetings ---
g = ravens.greeting(hello("Duluth", "http://192.0.2.31:7283/"))
check("a RAVEN's greeting gives its address", g and g["url"], "http://192.0.2.31:7283")
check("and its machine", g and g["machine"], "Duluth")
check("another member is not a RAVEN", ravens.greeting(hello("Duluth", "http://192.0.2.31:8000/", member="switchboard")), None)
check("junk is not a RAVEN", ravens.greeting(b"\xff\x00 not json"), None)
check("a RAVEN with no http address is not used", ravens.greeting(hello("Duluth", "file:///etc/passwd")), None)
check("a greeting without a machine takes the sender's address",
      ravens.greeting(hello("", "http://192.0.2.9:7283/"), "192.0.2.9")["machine"], "192.0.2.9")
held = ravens.greeting(hello("Duluth", "http://192.0.2.31:7283/", holding={"what": "RTL", "by": "x"}))
check("a RAVEN holding its radio says so", bool(held["holding"]), True)

# --- choosing ---
now = [1000.0]
f = ravens.Finder(clock=lambda: now[0])
try:
    f.base()
    got = "no raise"
except ravens.NotHeard as e:
    got = str(e)
check("nothing heard: says so", got, "no RAVEN heard on the network")
f.hear(hello("Duluth", "http://192.0.2.31:7283/"))
check("the first RAVEN heard is used", f.base(), "http://192.0.2.31:7283")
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

named = ravens.Finder("duluth", clock=lambda: now[0])
named.hear(hello("RedwoodFalls", "http://192.0.2.39:7283/"))
try:
    named.base()
    got = "no raise"
except ravens.NotHeard as e:
    got = str(e)
check("a named machine not heard: says so, uses no other", got, "RAVEN on duluth is not heard on the network")
named.hear(hello("Duluth", "http://192.0.2.31:7283/"))
check("the named machine heard, case aside, is used", named.base(), "http://192.0.2.31:7283")

# --- listening for real ---
probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
probe.bind(("127.0.0.1", 0))
port = probe.getsockname()[1]
probe.close()
live = ravens.Finder(port=port).start()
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
check("auto on the network is the finder", ravens.address("auto", "network", f) == f.base, True)
check("auto on this unit is its own RAVEN", ravens.address("auto", "unit", f), "http://127.0.0.1:7283")
check("an address written out is used as it is", ravens.address("http://192.0.2.5:7283", "network", f),
      "http://192.0.2.5:7283")

# --- the consumers ---
cfg = config.parse({"sources": {"raven": {"enabled": True}}})
check("[raven] is the network by default", (cfg["raven"]["from"], cfg["raven"]["machine"]), ("network", ""))
check("the RAVEN addresses are auto by default", (cfg["sources"]["raven"]["url"], cfg["listen"]["url"]), ("auto", "auto"))
asked = []


def getter(url, headers=None, **kw):
    asked.append(url)
    return b'{"alerts": []}'


src = [s for s in catalog.build(cfg, Store(), getter=getter, finder=f) if s.name == "raven"][0]
src.poll()
check("the NOAA source fetches from the RAVEN in use", asked[-1:], ["http://192.0.2.39:7283/api/alerts?active=1"])
quiet = ravens.Finder(clock=lambda: now[0])
src2 = [s for s in catalog.build(cfg, Store(), getter=getter, finder=quiet) if s.name == "raven"][0]
check("none heard: the source fails with the reason", (src2.poll(), src2.last_error),
      (False, "no RAVEN heard on the network"))

with tempfile.TemporaryDirectory() as tmp:
    opened = []

    def opener(url):
        opened.append(url)
        raise OSError("refused")

    st = listen.Station(quiet.base, 97.1, "wfm", folder=Path(tmp) / "a", opener=opener)
    check("the station with none heard says so", st.record_once(), "no RAVEN heard on the network")
    st2 = listen.Station(f.base, 97.1, "wfm", folder=Path(tmp) / "b", opener=opener)
    st2.record_once()
    check("the station asks the RAVEN in use", opened[-1].startswith("http://192.0.2.39:7283/api/audio?freq=97.1"), True)

    st3 = listen.Station(f.base, 97.1, "wfm", folder=Path(tmp) / "c", opener=opener, on_demand=True)
    check("a network RAVEN is borrowed only while a display plays", (st3.wanted(), st3.status()["resting"]), (False, True))
    st3.listening(+1)
    check("and is while one does", st3.wanted(), True)
    check("with no service started or stopped", st3._wake(), False)
    check("this unit's RAVEN with no service still records all the time",
          listen.Station("http://127.0.0.1:7283", 97.1, "wfm",
                         folder=Path(tmp) / "d", opener=opener).wanted(), True)

meter = receiver.Receiver(quiet.base, getter=getter)
check("the meter with none heard gives the reason", meter.reading(),
      {"ok": False, "reason": "no RAVEN heard on the network"})

for bad, why in (({"raven": {"from": "elsewhere"}}, "raven.from"),
                 ({"listen": {"url": "192.0.2.5"}}, "listen.url"),
                 ({"sources": {"raven": {"url": "ftp://x"}}}, "sources.raven.url")):
    try:
        config.parse(bad)
        got = "taken"
    except ValueError as e:
        got = why in str(e)
    check("refused: " + why, got, True)

check("Settings may change raven.from", settings.FIELDS["raven.from"]("unit", "raven.from"), "unit")
check("and raven.machine", settings.FIELDS["raven.machine"]("Duluth", "raven.machine"), "Duluth")
check("an empty address from the dialog is auto", settings.FIELDS["sources.raven.url"]("", "x"), "auto")
try:
    settings.FIELDS["raven.from"]("anywhere", "raven.from")
    got = "taken"
except settings.Invalid:
    got = "refused"
check("and not to anything else", got, "refused")

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "sitrep.toml"
    path.write_text('[sources.raven]\nenabled = true\nurl = "http://127.0.0.1:7283"\n', encoding="utf-8")
    ed = settings.Editor(path)
    ed.save({"set": {"raven.from": "unit", "raven.machine": "Duluth", "sources.raven.url": ""}})
    back = config.load(path)
    check("a save writes [raven] and auto", (back["raven"]["from"], back["raven"]["machine"],
                                              back["sources"]["raven"]["url"]), ("unit", "Duluth", "auto"))

sys.exit(finish())
