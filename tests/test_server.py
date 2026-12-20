"""End to end on the demo payloads: settings into sources into the store
and out of the web server, with no network.

Proves that the saved feeds reach /api/events with tiers set from the
station, that every source reports its state, that SITREP says when it
is still cataloging its sources after starting (until each has answered
once, or failed, for CATALOG_MAX_S at most), that the page and its files
are served, that a path outside the static folder is refused, and that a
config naming a bad feed is refused at start rather than failing later.
"""

import io
import json
import logging
import socket
import sys
import threading
import urllib.error
import urllib.request

from _check import check, finish

from sitrep import catalog, config, demo, server
from sitrep.events import Store


def free_port():
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def get(base, path):
    try:
        with urllib.request.urlopen(base + path, timeout=5) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, None, b""


cfg = config.load(None)
clock = demo.Clock()
store = Store(station=demo.STATION)
sources = catalog.build(cfg, store, getter=demo.getter, clock=clock)
check("every built-in source", [s.name for s in sources],
      ["usgs", "ntwc", "ptwc", "nws", "nhc", "jtwc", "swpc_kp", "swpc", "eonet", "gdacs", "usgs_volcano", "gvp"])
check("no source fetches anything but https",
      all(s.url.startswith("https://") for s in sources), True)
for s in sources:
    s.poll()

port = free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, sources, cfg, clock=clock, demo=True)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % port

code, ctype, body = get(base, "/api/events")
pic = json.loads(body)
check("events served as JSON", (code, ctype), (200, "application/json"))
check("every source live", {s["name"]: s["state"] for s in pic["sources"]},
      {n: "live" for n in ("usgs", "ntwc", "ptwc", "nws", "nhc", "jtwc", "swpc_kp", "swpc", "eonet", "gdacs",
                              "usgs_volcano", "gvp")})
check("  so SITREP is done cataloging them, and says when it started on the events' clock",
      (pic["cataloging"], abs(pic["started_at"] - httpd.started_at) < 1e-6, pic["started_at"] <= pic["time"]),
      (False, True, True))
waiting = [{"state": "live"}, {"state": "waiting"}]
check("  still cataloging while a source has not answered once; an answer or a failure ends it",
      [httpd.cataloging(waiting), httpd.cataloging([{"state": "live"}, {"state": "down"}])], [True, False])
saved_started = httpd.started
httpd.started -= server.CATALOG_MAX_S + 1
check("  never longer than CATALOG_MAX_S, whatever a source's first fetch is doing",
      httpd.cataloging(waiting), False)
httpd.started = saved_started
tiers = {e["tier"] for e in pic["events"]}
check("all four tiers present", tiers, {"local", "regional", "national", "global"})
local = [e["title"] for e in pic["events"] if e["tier"] == "local"]
keyed = {e["key"]: e for e in pic["events"]}
check("the crawl's order is sent, nearest ring first, every key an event's",
      ([keyed[k]["tier"] for k in pic["crawl"][:2]], all(k in keyed for k in pic["crawl"])), (["local", "local"], True))
check("every event says whether it is pinned", all(isinstance(e["pinned"], bool) for e in pic["events"]), True)
check("the Iowa flood warnings are local to Des Moines", local, ["Flood Warning", "Flood Warning"])
check("station sent to the page", pic["station"], {"lat": demo.STATION[0], "lon": demo.STATION[1]})
frost = [e for e in pic["events"] if e["title"] == "Frost Advisory"]
check("an alert placed by county sends its counties; one with a polygon sends none",
      (bool(frost) and all(len(e["counties"]) == e["areas"] for e in frost),
       {len(e["counties"]) for e in pic["events"] if e["title"] == "Flood Warning" and e["source"] == "nws"}),
      (True, {0}))
floods = [e for e in pic["events"] if e["title"] == "Flood Warning" and e["source"] == "nws"]
check("a storm-based warning sends its polygon, as [lat, lon] rings",
      all(e["shape"] and len(e["shape"][0]) >= 3 and len(e["shape"][0][0]) == 2 for e in floods) and bool(floods), True)
check("  and a county alert none", {len(e["shape"]) for e in frost}, {0})

code, _, body = get(base, "/api/settings")
st = json.loads(body)
check("settings", (code, st["demo"], st["units"]), (200, True, "mi"))
check("the page gets every ring", (st["local_km"], st["regional_km"], st["national_km"]), (150, 1000, 2500))
check("no P25 audio switch without OP25 and a stream", st["op25_stream"], "")
cfg["sources"]["op25"].update(enabled=True, stream_url="http://192.0.2.10:8000/op25_stream_0")
check("the page gets OP25's stream when both are set", httpd.settings()["op25_stream"],
      "http://192.0.2.10:8000/op25_stream_0")
cfg["sources"]["op25"].update(enabled=False, stream_url="")
for path in ("/", "/app.js", "/p25.js", "/darkmap.js", "/style.css", "/vendor/leaflet/leaflet.js",
             "/maps/land.json", "/maps/relief.jpg", "/maps/county-areas.json"):
    check("serves " + path, get(base, path)[0], 200)
page = get(base, "/")[2].decode()
# The P25 audio's player and its now-playing line are in p25.js, which the
# scanner page shares; the rest of the page's script in app.js.
script = get(base, "/p25.js")[2].decode() + get(base, "/app.js")[2].decode()
check("the P25 audio's now-playing line is on the page, hidden until the switch is on",
      '<button type="button" id="nowplaying" hidden' in page, True)
check("and the script finds each part it fills in",
      all(c in page and c in script for c in ("nowplaying", "np-state", "np-tag", "np-meta")), True)
check("refuses a path outside static", get(base, "/../sitrep.py")[0], 404)
check("refuses a missing file", get(base, "/nope.js")[0], 404)

# --- a screen that hangs up mid-answer leaves no traceback ---
# The page drops radar pictures it no longer shows and reloads mid-call;
# each left a traceback in the log (399 in three days on the OP25 Pi).
caught = []


class Catch(logging.Handler):
    def emit(self, record):
        caught.append((record.levelname, record.getMessage(), bool(record.exc_info)))


logging.getLogger("sitrep.server").addHandler(Catch())
logging.getLogger("sitrep.server").setLevel(logging.DEBUG)
stderr, sys.stderr = sys.stderr, io.StringIO()
try:
    for err in (BrokenPipeError(32, "Broken pipe"), ConnectionResetError(104, "reset")):
        try:
            raise err
        except ConnectionError:
            httpd.handle_error(None, ("192.0.2.7", 51038))
    try:
        raise ValueError("a real fault")
    except ValueError:
        httpd.handle_error(None, ("192.0.2.7", 51038))
    printed = sys.stderr.getvalue()
finally:
    sys.stderr = stderr
check("nothing is printed for any of them, the hang-ups or the fault", printed, "")
check("a hang-up is one line at debug, with no traceback",
      caught[:2], [("DEBUG", "192.0.2.7 hung up before its answer was written (BrokenPipeError)", False),
                   ("DEBUG", "192.0.2.7 hung up before its answer was written (ConnectionResetError)", False)])
check("a real fault goes to the log as an error, with its traceback",
      caught[2:], [("ERROR", "answering 192.0.2.7 failed", True)])
check("the scanner's port answers hang-ups the same way",
      server.ScannerServer.handle_error is server.SitrepServer.handle_error, True)
httpd.shutdown()

# --- settings that cannot work are refused at start ---
bad = [
    {"feeds": [{"name": "Bad Name", "url": "https://x/"}]},
    {"feeds": [{"name": "nws", "url": "https://x/"}]},
    {"feeds": [{"name": "f", "url": "file:///etc/passwd"}]},
    {"sources": dict(config.DEFAULTS["sources"], usgs={"enabled": True, "feed": "huge",
                                                       "interval": 60})},
]
for b in bad:
    c = config.load(None)
    c["feeds"] = [dict(config.FEED_DEFAULTS, **f) for f in b.get("feeds", [])]
    if "sources" in b:
        c["sources"] = b["sources"]
    try:
        catalog.build(c, Store())
        check("refused: %s" % b, "built", "refused")
    except ValueError:
        check("refused: %s" % str(b)[:60], True, True)

finish()
