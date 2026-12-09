"""Incidents entered by hand: saved, shown, edited, closed, and kept.

Proves that an incident is checked before it is kept (a type from the
list, what happened, who it was received from when it was not witnessed,
a real position); that a grid square, "lat, lon" or a map click all place
it; that it shows on the map as Local-or-nearer by distance and stays until
closed; that every change is kept with what it was before; that the record
survives a restart and an unreadable record is moved aside, never
overwritten; and that over HTTP only allowed displays may enter, and
another site's page may not.
"""

import json
import socket
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

from sitrep import config, geo, incidents, report, server
from sitrep.events import Store

T = 1_800_000_000.0
now = {"t": T}
state = Path(tempfile.mkdtemp())
path = state / "incidents.json"
store = Store(station=(41.5868, -93.6250))
book = incidents.Incidents(path, store, clock=lambda: now["t"])


def bad(body, iid=None):
    try:
        (book.update(iid, body, "127.0.0.1") if iid else book.add(body, "127.0.0.1"))
    except incidents.Invalid as e:
        return str(e)
    return "accepted"


check("type must be from the list", bad({"type": "Alien", "what": "x"}).startswith("type must be"), True)
check("what happened is required", bad({"type": "Fire", "what": " "}), "say what happened")
check("received needs a from", bad({"type": "Fire", "what": "x", "how": "received"}),
      "say who or what it was received from")
check("a place that is not on earth", bad({"type": "Fire", "what": "x", "where": "95, 10"}),
      "95, 10 is not a position on the earth")
check("neither grid nor lat, lon", "neither a grid" in bad({"type": "Fire", "what": "x", "where": "behind the barn"}), True)
check("nothing kept from refusals", book.listing(), [])

check("where: lat, lon", incidents.where("41.6, -93.5"), (41.6, -93.5))
check("where: grid square", incidents.where("EN31ap"), geo.maidenhead("EN31ap"))
check("where: blank is unplaced", incidents.where(""), None)

a = book.add({"type": "Road closed", "what": "Tree down across both lanes", "where": "41.61, -93.55",
              "place": "Demo Rd at 3rd Ave", "severity": 2}, "127.0.0.1")
b = book.add({"type": "Shelter", "what": "Open, 40 cots", "how": "received",
              "from": "county EM by phone", "lat": 42.5, "lon": -96.0, "severity": 1}, "127.0.0.1")
c = book.add({"type": "Other", "what": "Smoke to the north, no location"}, "127.0.0.1")
snap = {e["key"]: e for e in store.snapshot(T)}
check("all three shown", len(snap), 3)
check("tier by distance: near is local", snap["manual:" + a["id"]]["tier"], "local")
check("farther is regional", snap["manual:" + b["id"]]["tier"], "regional")
check("unplaced is local, not on the map",
      (snap["manual:" + c["id"]]["tier"], snap["manual:" + c["id"]]["lat"]), ("local", None))
check("how it is known, on the event", snap["manual:" + b["id"]]["summary"],
      "Entered here, received from county EM by phone.")
check("seen defaults to now", a["seen"], T)

now["t"] = T + 600
u = book.update(a["id"], {"what": "Tree down, one lane open", "severity": 1}, "127.0.0.1")
check("edited", (u["what"], u["severity"]), ("Tree down, one lane open", 1))
check("the change kept with what it was",
      u["history"][-1]["was"], {"what": "Tree down across both lanes", "severity": 2})
check("the place survives an edit that does not name it", (u["lat"], u["lon"]), (41.61, -93.55))
book.update(c["id"], {"status": "closed"}, "127.0.0.1")
check("closed leaves the map", "manual:" + c["id"] in {e["key"] for e in store.snapshot(now["t"])}, False)
check("but stays in the record", [i["status"] for i in book.listing() if i["id"] == c["id"]], ["closed"])

check("the report suggestion says it was witnessed",
      report.compose({e["key"]: e for e in store.snapshot(now["t"])}["manual:" + a["id"]]),
      "ROAD CLOSED: TREE DOWN, ONE LANE OPEN, DEMO RD AT 3RD AVE WITNESSED")

# --- a restart ---
store2 = Store(station=(41.5868, -93.6250))
again = incidents.Incidents(path, store2, clock=lambda: now["t"])
check("the record survives a restart", sorted(i["id"] for i in again.listing()),
      sorted([a["id"], b["id"], c["id"]]))
check("and the open ones are back on the map", len(store2.snapshot(now["t"])), 2)
now["t"] = T + 15 * 86400
check("an open incident untouched for two weeks leaves the map",
      [e["title"] for e in store2.snapshot(now["t"])], [])
path.write_text("{not json")
incidents.Incidents(path, Store(), clock=lambda: now["t"])
check("an unreadable record is moved aside, not overwritten",
      [p.name.startswith("incidents.unreadable-") for p in state.glob("incidents.unreadable-*")], [True])

# --- over HTTP ---


def free_port():
    s = socket.create_server(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def post(base, path, obj, headers=None):
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(base + path, data=json.dumps(obj).encode(), headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


now["t"] = T
web = incidents.Incidents(None, Store(), clock=lambda: now["t"])
cfg = config.load(None)
port = free_port()
httpd = server.SitrepServer(("127.0.0.1", port), web.store, [], cfg, clock=lambda: now["t"],
                            incidents=web)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % port
with urllib.request.urlopen(base + "/api/incidents", timeout=5) as r:
    info = json.loads(r.read())
check("this machine may enter, and gets the types", (info["can_enter"], info["types"][0]), (True, "Fire"))
code, it = post(base, "/api/incidents", {"type": "Fire", "what": "Barn fire", "where": "EN31ap"},
                headers={"Origin": base})
check("entered over HTTP", (code, it["type"], it["how"]), (200, "Fire", "witnessed"))
code, it2 = post(base, "/api/incidents/" + it["id"], {"status": "closed"})
check("closed over HTTP", (code, it2["status"]), (200, "closed"))
code, ans = post(base, "/api/incidents", {"type": "Fire", "what": "x"}, headers={"Origin": "http://evil.example"})
check("another site's page is refused", code, 403)
code, ans = post(base, "/api/incidents", {"type": "Nope", "what": "x"})
check("a bad incident is a 400 with the reason", (code, ans["error"].startswith("type must be")), (400, True))
httpd.enter_from = {"192.0.2.9"}
code, ans = post(base, "/api/incidents", {"type": "Fire", "what": "x"})
check("a display not allowed may not enter", code, 403)
httpd.shutdown()
check("a demo book writes nothing", web.path, None)
seeded = Store()
incidents.Incidents(None, seeded, clock=lambda: T,
                    seed=[{"type": "Road closed", "what": "Tree down", "where": "41.6, -93.5"}])
check("a seeded incident is part of the starting picture, not new",
      [(e["title"], e["new"]) for e in seeded.snapshot(T)], [("Road closed: Tree down", False)])
fresh = incidents.Incidents(None, Store(), clock=lambda: T)
fresh.add({"type": "Fire", "what": "Barn fire"}, "127.0.0.1")
check("one entered while running is new", [e["new"] for e in fresh.store.snapshot(T)], [True])

finish()
