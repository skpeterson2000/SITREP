"""Field operations: the station is where TowerWitch says the unit is.

The station's position is a setting, and local is measured from it. A unit
out for the day is not there, and TowerWitch, which knows where it is,
already says so on the local network every 25 seconds. SITREP did not
listen: Scott set a place 44 miles off in TowerWitch on 2026-12-30 and
"my location dot is at home". Proves:

- A packet is read only if it is TowerWitch's and holds a usable place,
  or says why it holds none.
- While TowerWitch gives a place, the store's station is there, and an
  event's tier and distance are worked out from it: what was Local at the
  station's own position is not from the field, and what is near the
  field is.
- The picture the page is sent says so: the place's name, how far it is
  from the station's own position, and that it is away. A place within a
  kilometer of the station's own is the station said more exactly, and is
  not called away.
- A packet that says TowerWitch has no position at all puts the station
  back at its own at once. Silence changes nothing, and neither does a
  receiver that has lost its fix while TowerWitch stands on a borrowed
  position: a unit in a tunnel has not gone home.
- A unit with no station position set takes TowerWitch's, and has none
  again when TowerWitch has none.
- By default only a TowerWitch on this machine is believed; a packet from
  another address moves nothing, an address named in the settings is
  believed and no other, and "any" believes every sender.
- The packet is heard through a real socket, on a port another listener
  (ELMER's) can hold at the same time.
- A port that cannot be had stops nothing: the station stays put.
- The settings refuse a port or a sender that cannot work, and the
  example file's [position] table reads as the defaults.
- On the page the dot is at the field place, the bar names it in place of
  the station's name, and both go back when TowerWitch has no place.

The places are Iowa towns that are nobody's. Nothing leaves the machine:
the packets go to 127.0.0.1.
"""

import json
import logging
import os
import socket
import threading
import time
import tomllib
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import config, demo, geo, position, server
from sitrep.events import Event, Store

logging.disable(logging.CRITICAL)   # refused senders and a port that cannot be had are on purpose

NOW = 1_800_000_000.0
DSM = (41.5868, -93.6250)           # the station's own position
DAVENPORT = (41.5236, -90.5776)     # the field, about 254 km east
AMES = (42.0308, -93.6319)


def packet(pos=None, **more):
    d = {"timestamp": "2026-12-30T12:00:00", "source": "TowerWitch", "closest_armer_towers": [],
         "gps_lat": pos[0] if pos else None, "gps_lon": pos[1] if pos else None}
    d.update(more)
    return json.dumps(d).encode()


# --- reading a packet ---
check("TowerWitch's packet with a place set by hand",
      position.parse(packet(DAVENPORT, position_source="manual", position_name="Davenport")),
      {"lat": DAVENPORT[0], "lon": DAVENPORT[1], "kind": "manual", "name": "Davenport"})
check("one from an older TowerWitch, with no source or name, is still a place",
      position.parse(packet(DAVENPORT)), {"lat": DAVENPORT[0], "lon": DAVENPORT[1], "kind": "", "name": ""})
check("one with no place and no word why, from an older TowerWitch", position.parse(packet()),
      {"lat": None, "lon": None, "kind": "", "name": ""})
check("one with no place because TowerWitch has no position at all, and one because it has only borrowed one",
      [position.parse(packet(position_source=s))["kind"] for s in ("none", "elmer", "internet", "gps")],
      ["none", "elmer", "internet", ""])
check("not TowerWitch's, not JSON, not an object, a place off the earth, 0,0, true for a number: none is read",
      [position.parse(p) for p in (json.dumps({"source": "Somebody", "gps_lat": 41.5, "gps_lon": -90.5}).encode(),
                                   b"\xff\xfe not json", b"[1, 2]", packet((95.0, -90.0)), packet((0.0, 0.0)),
                                   packet((True, -90.0)))], [None] * 6)
check("a name is cut to one line of a sensible length",
      position.parse(packet(DAVENPORT, position_name="a\n b" + "x" * 200))["name"], ("a b" + "x" * 200)[:position.NAME_MAX])


# --- the station moves, and local with it ---
def ev(eid, pos):
    return Event(id=eid, source="t", kind="test", title=eid, time=NOW - 60, points=[pos])


def tiers(store):
    return {e["key"][2:]: (e["tier"], round(e["distance_km"])) for e in store.snapshot(NOW)}


store = Store(station=DSM, local_km=150, regional_km=1000, national_km=2500)
store.replace("t", [ev("ames", AMES), ev("moline", (41.5067, -90.5151))], NOW)
f = position.Follower(store, DSM, clock=lambda: NOW)
check("at the station's own position: Ames is local, Moline regional",
      tiers(store), {"ames": ("local", 49), "moline": ("regional", 259)})
check("  and the picture says nothing of the field", f.brief(), None)
check("a packet from TowerWitch on this machine is taken",
      f.take(packet(DAVENPORT, position_source="manual", position_name="Davenport"), "127.0.0.1", NOW), True)
check("  the station is in the field", store.station, DAVENPORT)
check("  and local is measured from there: Moline is local, Ames regional",
      tiers(store), {"ames": ("regional", 260), "moline": ("local", 6)})
check("  the picture names the place, how far from the station's own, and that it is away",
      f.brief(), {"name": "Davenport", "kind": "manual", "since": NOW, "home_km": round(geo.distance_km(*DSM, *DAVENPORT), 1),
                  "away": True})
f.take(packet((41.60, -90.40), position_source="gps"), "127.0.0.1", NOW + 25)
check("a later place moves it again, and the field is as old as its first",
      (store.station, f.brief()["since"], f.brief()["kind"], f.brief()["name"]), ((41.60, -90.40), NOW, "gps", ""))
check("silence changes nothing", (store.station, f.brief() is not None), ((41.60, -90.40), True))
f.take(b"not a packet", "127.0.0.1", NOW + 50)
check("nor does something that is not TowerWitch's", store.station, (41.60, -90.40))
f.take(packet(position_source="elmer"), "127.0.0.1", NOW + 60)
f.take(packet(), "127.0.0.1", NOW + 65)
check("a receiver that lost its fix, with TowerWitch on a borrowed position, has not gone home: the place stands",
      (store.station, f.brief() is not None), ((41.60, -90.40), True))
f.take(packet(position_source="none"), "127.0.0.1", NOW + 75)
check("TowerWitch with no position at all: the station is at its own position at once",
      (store.station, f.brief(), tiers(store)["ames"]), (DSM, None, ("local", 49)))
f.take(packet((41.5900, -93.6250), position_source="gps"), "127.0.0.1", NOW + 100)
check("a place within a kilometer of the station's own is the station, said more exactly: followed, not called away",
      (store.station, f.brief()["away"], f.brief()["home_km"]), ((41.5900, -93.6250), False, 0.4))

bare = Store(station=None)
g = position.Follower(bare, None, clock=lambda: NOW)
g.take(packet(DAVENPORT, position_source="gps"))
check("a unit with no station position takes TowerWitch's", (bare.station, g.brief()["away"], g.brief()["home_km"]),
      (DAVENPORT, True, None))
g.take(packet(position_source="none"))
check("  and has none again when TowerWitch has none", (bare.station, g.brief()), (None, None))

# --- whose word is taken ---
mine = lambda a: a in ("127.0.0.1", "192.168.7.20")      # this machine's addresses, for the test
s2 = Store(station=DSM)
h = position.Follower(s2, DSM, local=mine)
check("by default a packet from another machine is not believed, and moves nothing",
      (h.take(packet(DAVENPORT), "192.168.7.99"), s2.station), (False, DSM))
check("  one from this machine's own address on the network is", (h.take(packet(DAVENPORT), "192.168.7.20"), s2.station),
      (True, DAVENPORT))
s3 = Store(station=DSM)
h = position.Follower(s3, DSM, sender="192.168.7.99", local=mine)
check("an address named in the settings is believed, and then this machine is not",
      (h.take(packet(AMES), "127.0.0.1"), s3.station, h.take(packet(DAVENPORT), "192.168.7.99"), s3.station),
      (False, DSM, True, DAVENPORT))
s4 = Store(station=DSM)
check('"any" believes every sender', (position.Follower(s4, DSM, sender="any", local=mine).take(packet(AMES), "10.9.9.9"),
                                       s4.station), (True, AMES))
check("this machine's own addresses are told from others", (position.this_machine("127.0.0.1"),
                                                            position.this_machine("192.0.2.77")), (True, False))


# --- through a real socket, on a shared port ---
def udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait(what, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


port = udp_port()
s5 = Store(station=DSM)
live = position.Follower(s5, DSM, port=port).start()
check("the listening starts", wait(lambda: live.sock is not None), True)
other = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    other.bind(("", port))
    shared = True
except OSError:
    shared = False
check("another listener can hold the same port, as ELMER does", shared, True)
other.close()
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as out:
    out.sendto(b"\xff junk", ("127.0.0.1", port))
    out.sendto(packet(DAVENPORT, position_source="manual", position_name="Davenport"), ("127.0.0.1", port))
check("a packet sent to it moves the station, and junk before it did not stop the listening",
      (wait(lambda: s5.station == DAVENPORT), live.brief()["name"]), (True, "Davenport"))
live.stop()

taken = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)     # held without sharing
taken.bind(("", 0))
s6 = Store(station=DSM)
stuck = position.Follower(s6, DSM, port=taken.getsockname()[1])
try:
    stuck.open().close()
    opened = True
except OSError:
    opened = False
# Windows hands a held port to any socket that asks to share it, so only
# elsewhere can the port be refused.
if os.name != "nt":
    check("a port held by something that does not share it cannot be had", opened, False)
stuck.start()
time.sleep(0.3)
check("  and that stops nothing: the listening goes on trying, the station where it was",
      (stuck._thread.is_alive(), s6.station), (True, DSM))
stuck.stop()
taken.close()

# --- the settings ---
check("on unless switched off, on TowerWitch's port, believing this machine only",
      config.load(None)["position"], {"towerwitch": True, "port": 12345, "from": ""})


def refused(table):
    try:
        config.parse({"position": table})
    except ValueError as e:
        return str(e)
    return None


check("a port that is not one is refused", refused({"port": 0}), "position.port must be a port number, e.g. 12345")
check("a switch that is not true or false is refused", refused({"towerwitch": "yes"}),
      "position.towerwitch must be true or false")
check("a sender that is not text is refused", refused({"from": 7}),
      'position.from must be "", an address such as "192.168.1.50", or "any"')
example = tomllib.loads((Path(__file__).resolve().parent.parent / "sitrep.example.toml").read_text(encoding="utf-8"))
check("the example file's [position] table reads as the defaults",
      config.parse(example)["position"], config.load(None)["position"])

# --- the picture, and the page ---
cfg = config.load(None)
cfg["station"]["name"] = "Des Moines"
s7 = Store(station=DSM)
fol = position.Follower(s7, DSM)
web = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", web), s7, [], cfg, clock=demo.Clock(), demo=True, position=fol)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d/" % web
check("the picture has no field while the station is at its own position", httpd.picture()["field"], None)
fol.take(packet(DAVENPORT, position_source="manual", position_name="Davenport"))
pic = httpd.picture()
check("in the field the picture's station is the field place, and it says so",
      (pic["station"], pic["field"]["name"], pic["field"]["away"]),
      ({"lat": DAVENPORT[0], "lon": DAVENPORT[1]}, "Davenport", True))
check("a server with no listener says nothing of the field",
      server.SitrepServer(("127.0.0.1", _browser._free_port()), Store(station=DSM), [], cfg,
                          clock=demo.Clock(), demo=True).picture()["field"], None)

PAGE = """(async () => {
  const until = async (what) => { for (let i = 0; i < 100 && !what(); i++) await new Promise(r => setTimeout(r, 50)); };
  const el = document.getElementById("station");
  await until(() => stationMarker && el.textContent.startsWith("Field"));
  const at = stationMarker.getLatLng();
  const out = { name: el.textContent, amber: el.classList.contains("field"), title: el.title,
                dot: [at.lat, at.lng], tip: stationMarker.getTooltip().getContent() };
  await fetch("test/home");
  await poll();
  await until(() => !el.textContent.startsWith("Field"));
  const back = stationMarker.getLatLng();
  out.home = { name: el.textContent, amber: el.classList.contains("field"), dot: [back.lat, back.lng] };
  return JSON.stringify(out);
})()"""

# The page is told to go home by a request the test's server answers.
handler = httpd.RequestHandlerClass
plain_get = handler.do_GET


def do_GET(self):
    if self.path.endswith("test/home"):
        fol.take(packet(position_source="none"))
        return self._json({"ok": True})
    return plain_get(self)


handler.do_GET = do_GET
if _browser.available():
    got = json.loads(_browser.evaluate(base, PAGE, width=1280, height=800) or "{}")
    check("the page's dot is at the field place", got.get("dot"), [DAVENPORT[0], DAVENPORT[1]])
    check("  the bar names the place where the station's name stands, in the caution color",
          (got.get("name"), got.get("amber")), ("Field: Davenport", True))
    check("  and says how far from the station's own, on the bar's name and on the dot",
          (got.get("title"), got.get("tip")),
          ("Field: Davenport, 158 mi from Des Moines. Local is measured from here, by TowerWitch's word.",
           "Field: Davenport, 158 mi from Des Moines"))
    check("when TowerWitch has no place the dot and the name go back",
          got.get("home"), {"name": "Des Moines", "amber": False, "dot": [DSM[0], DSM[1]]})
else:
    check("a browser to try the page in (chromium or chrome on PATH)", False, True)
handler.do_GET = plain_get
httpd.shutdown()

finish()
