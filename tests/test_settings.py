"""The Settings dialog's writes to sitrep.toml.

Proves that a change rewrites only its own line and keeps every comment
the operator or the example file had; that a first save starts from
sitrep.example.toml; that the old file is kept as .bak; that the page can
never reach receive_only, [report], any allow_from or [server]; that a save
is all or nothing, so one bad field writes none of the others; that feeds
are added, switched off and removed by name, and a list that changed under
the dialog is refused; that a file written in a shape a line edit cannot
safely change is refused untouched; and that the server lets only
settings.allow_from displays in, refuses another site, and asks to restart
after a save that changed something; and that closing for that restart
waits for a request still being answered, but not forever on a client
that stalls.
"""

import json
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

from sitrep import awareness, catalog, config, geo, server, settings, tomledit
from sitrep.events import Store

HERE = Path(__file__).resolve().parent.parent
EXAMPLE = HERE / "sitrep.example.toml"
tmp = Path(tempfile.mkdtemp(prefix="sitrep-settings-"))


def comments(text):
    return [line.strip() for line in text.splitlines() if line.strip().startswith("#")]


def refused(ed, body):
    try:
        ed.save(body, "test")
    except settings.Invalid as e:
        return str(e)
    return None


# --- the text edits ---
ex = EXAMPLE.read_text()
t = tomledit.set_value(ex, "display.units", "km")
check("a value is changed in place, its comment kept",
      [line for line in t.splitlines() if line.startswith("units")],
      ['units = "km"              # "mi" or "km"'])
check("and nothing else changed", len(t.splitlines()), len(ex.splitlines()))
t = tomledit.set_value(ex, "station.lat", 46.5)
lines = t.splitlines()
i = lines.index("lat = 46.5")
check("a new key goes under its commented-out example", lines[i - 1].lstrip("# ").startswith("lat ="), True)
t = tomledit.set_value("[a]\nx = 1\n", "b.c", "it's \"q\" \\ ok")
check("a missing table goes on the end and a string round-trips",
      settings.tomllib.loads(t), {"a": {"x": 1}, "b": {"c": "it's \"q\" \\ ok"}})
try:
    tomledit.set_value('[report]\ngroups = [\n  "@GHOSTNET",\n]\n', "report.groups", ["x"])
    check("a multi-line array is not edited", "edited", "refused")
except tomledit.Unsupported:
    check("a multi-line array is not edited", "refused", "refused")

# --- a first save, from the example file ---
path = tmp / "sitrep.toml"
ed = settings.Editor(path, EXAMPLE)
changed = ed.save({"set": {"station.where": "EN31ap", "station.name": "Test \"Unit\""}}, "test")
check("first save names what changed", changed, ["station.lat", "station.lon", "station.name"])
text = path.read_text()
check("it starts from the example and keeps all its comments", comments(text), comments(ex))
cfg = config.load(path)
lat, lon = geo.maidenhead("EN31ap")
check("the grid square is the station", config.station(cfg), (round(lat, 5), round(lon, 5)))
check("the name is written", cfg["station"]["name"], 'Test "Unit"')
check("receive-only is still on", cfg["station"]["receive_only"], True)
check("no .bak when there was no file", path.with_name("sitrep.toml.bak").exists(), False)

# --- a second save keeps the old file ---
first = path.read_text()
ed.save({"set": {"display.units": "km", "sources.gvp.enabled": False,
                 "sources.ghost.enabled": True, "sources.ghost.url": "http://192.0.2.20:5200"}})
check(".bak holds the file before the save", path.with_name("sitrep.toml.bak").read_text(), first)
cfg = config.load(path)
check("display and sources changed",
      (cfg["display"]["units"], cfg["sources"]["gvp"]["enabled"], cfg["sources"]["ghost"]["url"]),
      ("km", False, "http://192.0.2.20:5200"))
check("an unchanged save writes nothing", ed.save({"set": {"display.units": "km"}}), [])
ed.save({"set": {"sources.op25.stream_url": "http://192.0.2.10:8000/op25_stream_0"}})
check("OP25's audio stream set", config.load(path)["sources"]["op25"]["stream_url"],
      "http://192.0.2.10:8000/op25_stream_0")
ed.save({"set": {"sources.op25.stream_url": " "}})
check("and cleared, which offers no switch", config.load(path)["sources"]["op25"]["stream_url"], "")
ed.save({"set": {"display.cloud_relief": 150}})
check("the cloud relief set", config.load(path)["display"]["cloud_relief"], 150)

# --- what the page may never change ---
before = path.read_text()
for field, value in [("station.receive_only", False), ("report.enabled", True),
                     ("report.allow_from", ["0.0.0.0"]), ("settings.allow_from", ["192.0.2.5"]),
                     ("incidents.allow_from", ["192.0.2.5"]), ("server.port", 80),
                     ("station.lat", 10.0), ("map.tile_url", "https://evil.example/{z}")]:
    why = refused(ed, {"set": {field: value}})
    check("refuses " + field, why is not None and "may not change" in why, True)
check("and the file is untouched", path.read_text(), before)

# --- all or nothing ---
for label, body in [
    ("a bad URL", {"set": {"display.units": "mi", "sources.op25.url": "ftp://x"}}),
    ("a bad stream address", {"set": {"display.units": "mi", "sources.op25.stream_url": "ftp://x"}}),
    ("a non-number", {"set": {"display.units": "mi", "display.local_km": "far"}}),
    ("Regional inside Local", {"set": {"display.units": "mi", "display.local_km": 2000}}),
    ("National inside Regional", {"set": {"display.units": "mi", "display.regional_km": 3000}}),
    ("a place off the earth", {"set": {"display.units": "mi", "station.where": "95, 10"}}),
    ("text for a switch", {"set": {"display.units": "mi", "display.hints": "yes"}}),
    ("text for the wind's motion", {"set": {"display.units": "mi", "display.wind_motion": "fast"}}),
    ("a cloud relief past 200", {"set": {"display.units": "mi", "display.cloud_relief": 250}}),
]:
    check("refuses " + label, refused(ed, body) is not None, True)
check("none of the good fields went in either", path.read_text(), before)

# --- feeds ---
ed.save({"feeds": [{"op": "add", "label": "County EM", "url": "https://example.org/em.rss"},
                   {"op": "add", "label": "County EM", "url": "https://example.org/em2.rss",
                    "tier": "regional"},
                   {"op": "add", "label": "NWS!", "url": "https://example.org/x.rss"}]})
feeds = config.load(path)["feeds"]
check("feeds added with names of their own",
      [(f["name"], f["tier"]) for f in feeds],
      [("county-em", "local"), ("county-em-2", "regional"), ("nws-2", "local")])
check("they build as sources", len(catalog.build(config.load(path), Store())) > 0, True)
ed.save({"feeds": [{"op": "enabled", "index": 0, "name": "county-em", "value": False},
                   {"op": "remove", "index": 2, "name": "nws-2"}]})
feeds = config.load(path)["feeds"]
check("one switched off, one removed",
      [(f["name"], f["enabled"]) for f in feeds], [("county-em", False), ("county-em-2", True)])
check("a feed list that changed under the dialog is refused",
      "changed since" in (refused(ed, {"feeds": [{"op": "remove", "index": 1, "name": "nws-2"}]}) or ""),
      True)
check("a feed with a bad address is refused",
      refused(ed, {"feeds": [{"op": "add", "label": "x", "url": "file:///etc/passwd"}]}) is not None, True)
ed.save({"feeds": [{"op": "add", "label": "KX 7 News", "url": "https://example.org/kx7.rss",
                    "breaking": True}]})
f = config.load(path)["feeds"][-1]
check("a feed added as breaking news only keeps it 12 hours",
      (f["name"], f["breaking"], f["max_age_hours"], f["words"]), ("kx-7-news", True, 12, []))
check("and the dialog shows it so", {k: ed.view()["feeds"][-1][k] for k in ("breaking", "max_age_hours")},
      {"breaking": True, "max_age_hours": 12})
check("breaking must be on or off",
      "on or off" in (refused(ed, {"feeds": [{"op": "add", "label": "y", "url": "https://example.org/y",
                                              "breaking": "yes"}]}) or ""), True)
for label, extra, said in [
        ("breaking as text", {"breaking": "yes"}, "true or false"),
        ("words not a list", {"words": "fire"}, "must be a list"),
        ("a * in the middle", {"words": ["fi*re"]}, "only at the end"),
        ("a word of one letter", {"words": ["x"]}, "too short"),
        ("a negative age", {"max_age_hours": -1}, "number of hours"),
        ("an age as text", {"max_age_hours": "12"}, "number of hours")]:
    try:
        config.parse({"feeds": [dict({"url": "https://example.org/z"}, **extra)]})
        why = ""
    except ValueError as e:
        why = str(e)
    check("a feed's " + label + " is refused, and says why", said in why, True)
check("the P25 tiers: none by default", config.parse({})["sources"]["op25"]["tiers"], [])
check("  groups of words are taken",
      config.parse({"sources": {"op25": {"tiers": [["fire", "EMS"], ["sheriff"]]}}})["sources"]["op25"]["tiers"],
      [["fire", "EMS"], ["sheriff"]])
for label, tiers in [("a list of words, not of groups", ["fire", "ems"]), ("an empty group", [[]]),
                     ("a blank word", [["fire", " "]]), ("text", "fire")]:
    try:
        config.parse({"sources": {"op25": {"tiers": tiers}}})
        why = ""
    except ValueError as e:
        why = str(e)
    check("  " + label + " is refused, and says why", "groups of words" in why, True)
op = config.parse({})["sources"]["op25"]
check("busy days: off, 3 times the usual, 12 calls, by default",
      [op["history"], op["busy_ratio"], op["busy_calls"]], ["", 3.0, 12])
for label, key, value, said in [("a ratio of 1", "busy_ratio", 1, "above 1"),
                                ("a ratio in words", "busy_ratio", "three", "above 1"),
                                ("one call", "busy_calls", 1, "2 or more"),
                                ("calls in fractions", "busy_calls", 12.5, "2 or more"),
                                ("a history that is not an address", "history", 8000, "address")]:
    try:
        config.parse({"sources": {"op25": {key: value}}})
        why = ""
    except ValueError as e:
        why = str(e)
    check("  " + label + " is refused, and says why", said in why, True)
check("a feed's own words and breaking together build",
      len(catalog.build(config.parse({"feeds": [{"url": "https://example.org/z", "breaking": True,
                                                  "words": ["Pequot Lakes", "Hwy 371"],
                                                  "max_age_hours": 6.5}]}), Store())) > 0, True)
check("the comments are all still there", comments(path.read_text()), comments(ex))

# --- files a line edit should not touch ---
odd = tmp / "odd.toml"
odd.write_text("[sources]\nghost = { enabled = false }\n")
ed2 = settings.Editor(odd)
check("an inline table is refused", refused(ed2, {"set": {"sources.ghost.url": "http://h:1"}}) is not None,
      True)
check("and left as it was", odd.read_text(), "[sources]\nghost = { enabled = false }\n")
odd.write_text("[station\nlat = 1\n")
check("a file that does not parse is refused",
      "fix it by hand" in (refused(ed2, {"set": {"station.name": "x"}}) or ""), True)

# --- suggestions name the part of the dialog to open ---
hints = awareness.hints(config.load(None), [], None)
check("suggestions name their field", {h["id"]: h["field"] for h in hints},
      {"station": "station", "feeds": "feeds", "ghost": "ghost", "songbird": "songbird", "op25": "op25"})


# --- the server ---
def call(base, path, obj=None, headers=None):
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    data = None if obj is None else json.dumps(obj).encode()
    req = urllib.request.Request(base + path, data=data, headers=h,
                                 method="GET" if obj is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def serve(editor, restart=True, allow=None):
    cfg = config.load(None)
    if allow is not None:
        cfg["settings"]["allow_from"] = allow
    port = free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(), [], cfg, editor=editor, restart=restart)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    return httpd, th, "http://127.0.0.1:%d" % port


def free_port():
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


httpd, th, base = serve(ed)
code, ans = call(base, "/api/config")
check("this machine may change settings", (code, ans["can_edit"], ans["restart"]), (200, True, True))
check("the dialog sees the file's values", ans["values"]["display.units"], "km")
check("and never the transmit switches", "station.receive_only" in ans["values"], False)
code, ans = call(base, "/api/config", {"set": {"display.units": "mi"}},
                 headers={"Origin": "http://evil.example"})
check("another site is refused", code, 403)
code, ans = call(base, "/api/config", {"set": {"report.enabled": True}})
check("a field the page may not change is a 400", code, 400)
code, ans = call(base, "/api/config", {"set": {"display.units": "mi"}}, headers={"Origin": base})
check("a save answers what changed and that it restarts", (code, ans), (200, {"changed": ["display.units"],
                                                                         "restarting": True}))
th.join(5)
check("and the server stops for sitrep.py to start it again",
      (th.is_alive(), httpd.restart_requested), (False, True))
httpd.server_close()

httpd, th, base = serve(ed, allow=["192.0.2.9"])
code, ans = call(base, "/api/config")
check("a display not in settings.allow_from cannot", (code, ans["can_edit"]), (200, False))
code, ans = call(base, "/api/config", {"set": {"display.units": "km"}})
check("and its save is refused", code, 403)
httpd.shutdown()
httpd.server_close()

httpd, th, base = serve(None, restart=False)
code, ans = call(base, "/api/config")
check("the demo has no settings to change", ans["can_edit"], False)
code, ans = call(base, "/api/settings")
check("the page is told when the server started", isinstance(ans["started"], float), True)
httpd.shutdown()
httpd.server_close()


# --- a restart waits for what is still being answered ---
class SlowEditor:
    """Stands in for the Editor: a save that takes as long as it is told,
    like a report waiting on GHOST."""
    def __init__(self):
        self.done = []

    def view(self):
        return {"values": {}}

    def save(self, body, client=""):
        time.sleep(body.get("sleep", 0))
        self.done.append(body["tag"])
        return [] if body["tag"] == "slow" else [body["tag"]]


slow = SlowEditor()
httpd, th, base = serve(slow)
answers = {}
caller = threading.Thread(target=lambda: answers.update(
    slow=call(base, "/api/config", {"tag": "slow", "sleep": 1.5})))
caller.start()
time.sleep(0.2)
code, ans = call(base, "/api/config", {"tag": "fast"})
check("a save asks for a restart while another request runs", ans["restarting"], True)
th.join(5)
check("serving has stopped before the slow request is done", "slow" in slow.done, False)
httpd.server_close()
check("closing waited for it to finish", "slow" in slow.done, True)
caller.join(5)
check("and its answer reached the display", answers.get("slow"), (200, {"changed": [], "restarting": False}))

httpd, th, base = serve(SlowEditor())
httpd.drain_seconds = 0.3
stalled = socket.create_connection(("127.0.0.1", httpd.server_address[1]))
time.sleep(0.2)
httpd.shutdown()
t0 = time.monotonic()
httpd.server_close()
check("a client that sends nothing does not hold the restart",
      time.monotonic() - t0 < 2.0, True)
stalled.close()

# --- the sirens: on unless switched off (Scott, 2026-12-18) ---
check("the four sirens are on to start with", config.load(None)["sirens"],
      {"tsunami": True, "tornado": True, "quake": True, "civil": True})
old_unit = tmp / "older.toml"            # a unit's file from before there were sirens
old_unit.write_text('[station]\nname = "Older"\n\n[display]\nunits = "mi"\n')
check("  and on a unit whose file has never heard of them", config.load(old_unit)["sirens"],
      {"tsunami": True, "tornado": True, "quake": True, "civil": True})
older = settings.Editor(old_unit)
check("Settings shows each, to switch off",
      {k: v for k, v in older.view()["values"].items() if k.startswith("sirens.")},
      {"sirens.tsunami": True, "sirens.tornado": True, "sirens.quake": True, "sirens.civil": True})
older.save({"set": {"sirens.tornado": False}})
check("  one switched off is written, the others left on, the rest of the file kept",
      (config.load(old_unit)["sirens"], config.load(old_unit)["station"]["name"]),
      ({"tsunami": True, "tornado": False, "quake": True, "civil": True}, "Older"))
try:
    older.save({"set": {"sirens.quake": "loud"}})
    refused = False
except settings.Invalid:
    refused = True
check("  anything but on or off is refused", refused, True)

finish()
