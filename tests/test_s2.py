"""S2 Underground's two sources, the icons they bring, and fetching only
what has changed.

The payloads are made here, in the shapes S2 really sends (checked against
the live feed and KMZ on 2026-12-08): the Wire's RSS, whose precedence sits
in the text as //ROUTINE// or //PRIORITY//, and now and then only in the
title, and the
Common Intelligence Picture's KMZ, whose markers carry an ArcGIS attribute
table, with a script, in their descriptions. None of S2's own content is
copied into the repository.

Proves that each Wire of the last few days is read with its precedence and
BLUF and other episodes are not; that only dated incidents inside the
window are taken from the KMZ, never the undated places, nor anything in a
place layer or of a place type, whatever its date; that a marker's text
reaches the page as plain text with no script; that S2's PNG symbols are
served and anything else in the archive is not; and that a conditional
source keeps its picture on a 304 without reading the feed again.
"""

import http.server
import io
import json
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from datetime import datetime, timezone

from _check import check, finish

from sitrep import catalog, config, fetch, icons, server
from sitrep.events import Event, Store
from sitrep.sources import Source, s2

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc).timestamp()
DAY = 86400


def rfc822(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")


def mdY(t):
    d = datetime.fromtimestamp(t, timezone.utc)
    return "%d/%d/%d" % (d.month, d.day, d.year)


# --- The Wire ---

def wire_item(title, t, body, guid, audio=None):
    enc = ('<enclosure url="%s" length="1" type="audio/mpeg" />' % audio) if audio else ""
    return ("<item><itunes:title>%s</itunes:title><title>%s</title>"
            "<description><![CDATA[%s]]></description>%s"
            "<guid isPermaLink=\"false\">%s</guid><pubDate>%s</pubDate></item>"
            % (title, title, body, enc, guid, rfc822(t) if t else "not a date"))


def wire_text(prec, bluf):
    return ("<p>//The Wire//2100Z December 7, 2026//<br/>&nbsp;//%s//<br/>&nbsp;"
            "//BLUF: %s//<br/>-----BEGIN TEARLINE-----<br/>-International Events-</p>"
            % (prec, bluf)) if prec else "<p>//BLUF: %s//</p>" % bluf


def feed(items):
    return ('<?xml version="1.0" encoding="UTF-8" ?><rss version="2.0" '
            'xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
            "<title>S2 Underground</title>%s</channel></rss>" % "".join(items)).encode()


AUDIO = "https://www.buzzsprout.com/868255/episodes/20237859-the-wire-december-7-2026.mp3"
body = feed([
    wire_item("The Wire - December 7, 2026", NOW - 0.5 * DAY,
              wire_text("ROUTINE", "PROTESTS CONTINUE. STORM HITS COAST."), "Buzzsprout-3", AUDIO),
    wire_item("Intel Update - Dec. 5 - Something", NOW - 2 * DAY, "<p>Notes</p>", "Buzzsprout-2"),
    wire_item("The Wire - December 5, 2026", NOW - 3 * DAY,
              wire_text("PRIORITY", "GRID DOWN IN THREE STATES."), "Buzzsprout-1"),
    wire_item("The Wire - FLASH - December 4, 2026", NOW - 3.5 * DAY,
              wire_text("", "SOMETHING VERY BAD."), "Buzzsprout-0"),
    wire_item("The Wire - November 20, 2026", NOW - 18 * DAY,
              wire_text("ROUTINE", "OLD NEWS."), "Buzzsprout-old"),
    wire_item("The Wire - undated", None, wire_text("ROUTINE", "NO DATE."), "Buzzsprout-x"),
])
w = s2.parse_wire(body, NOW)
check("Wire: each Wire of the last four days, newest first, nothing else",
      [e.title for e in w],
      ["The Wire - December 7, 2026: ROUTINE", "The Wire - December 5, 2026: PRIORITY",
       "The Wire - FLASH - December 4, 2026: FLASH"])
check("Wire: ROUTINE is info, PRIORITY severe, FLASH extreme", [e.severity for e in w], [0, 3, 4])
check("Wire: the precedence is read from the text first", s2.precedence("The Wire - FLASH", "//ROUTINE//"),
      "ROUTINE")
check("Wire: the BLUF, with whose it is",
      w[0].summary, "BLUF: PROTESTS CONTINUE. STORM HITS COAST. (S2 Underground, CC BY-NC-SA 4.0)")
check("Wire: the episode's page, from the audio's address",
      w[0].url, "https://www.buzzsprout.com/868255/episodes/20237859-the-wire-december-7-2026")
check("Wire: no page made up when there is no audio", w[1].url, "")
check("Wire: no place, so never on the map, and Global", (w[0].points, w[0].tier_hint), ([], "global"))
check("Wire: shown for four days", w[0].expires - w[0].time, 4 * DAY)
check("Wire: a shorter window", len(s2.parse_wire(body, NOW, days=1)), 1)
long_feed = feed([wire_item("The Wire - %d" % i, NOW - DAY, wire_text("ROUTINE", "X"), "g%d" % i)
                  for i in range(60)])
check("Wire: the feed is read only as far as the newest twenty", len(s2.wire_items(long_feed)), 20)


# --- GhostMaps: the Common Intelligence Picture ---

def png(side=60):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\x00" + b"\xff\x00\x00\xff" * side for _ in range(side))
    return (icons.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def table(name, rows):
    cells = "".join("<tr><td>%s</td><td>%s</td></tr>" % (k, v) for k, v in rows)
    return ("<![CDATA[<html><body><table><tr><td>%s</td></tr><tr><td><table>"
            "<tr><td>%s\r\r\n\r\r\nSHAPE</td><td>Point</td></tr>%s</table></td></tr></table>"
            "</body><script type=\"text/javascript\">function changeImage(a, b) {}</script>"
            "</html>]]>" % (name, name, cells))


def placemark(pid, name, rows, lon, lat, style="#Good"):
    return ("<Placemark id=\"%s\"><name>%s</name><snippet></snippet><description>%s</description>"
            "<styleUrl>%s</styleUrl><Point><coordinates> %s,%s,0</coordinates></Point></Placemark>"
            % (pid, name, table(name, rows), style, lon, lat))


def style(sid, href):
    return "<Style id=\"%s\"><IconStyle><Icon><href>%s</href></Icon></IconStyle></Style>" % (sid, href)


def attack(kind, when, notes="&lt;Null&gt;", killed="0"):
    return [("AttackType", kind), ("Date", when), ("Notes", notes),
            ("Research", "https://example.com/report/1"), ("ReportCredit", "S2A1"),
            ("Enemy Killed", killed), ("Civilian Killed", "&lt;Null&gt;")]


kml = ('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2">'
       "<Document><name>S2U Common Intelligence Picture - Last 30 Days</name>"
       + style("Good", "sym_good.png") + style("Evil", "sym_evil.png") + style("Gone", "missing.png")
       + "<Folder><name>KineticEvents</name>"
       + placemark("ID_1", "Small Arms Attack", attack("Small Arms Attack", mdY(NOW - 3 * DAY),
                                                       "Shots fired at a depot", "2"), -93.3, 44.9)
       + placemark("ID_2", "UkraineWarStrike",
                   attack("UkraineWarStrike", mdY(NOW - 5 * DAY) + " 1:28:33 PM"), 30.5, 50.4,
                   style="#Evil")
       + placemark("ID_3", "ProtestDemonstrationSite",
                   attack("ProtestDemonstrationSite", mdY(NOW - DAY)), -96.8, 32.8)
       + placemark("ID_4", "IED", attack("IED", mdY(NOW - 40 * DAY)), -89.6, 40.7)
       + placemark("ID_5", "InsurgentPatrol", [("InstallationType", "InsurgentPatrol")], -84.3, 39.6)
       + placemark("ID_6", "IED", attack("IED", "11/32/2026"), -89.6, 40.7)
       + placemark("ID_7", "IED", attack("IED", mdY(NOW - DAY)), "west", "north")
       + placemark("ID_8", "DSASafehouse", [("InstallationType", "DSASafehouse"),
                                            ("Date", mdY(NOW - DAY)),
                                            ("FullStreetAddress", "1 Main St")], -122.6, 45.5)
       + placemark("ID_9", "IndustrialAccident",
                   [("Industry", "AErospace"), ("Date of Event", mdY(NOW - 2 * DAY)),
                    ("Notes", "Warehouse fire"), ("Research2", "https://example.com/fire")],
                   -97.8, 32.8, style="#Gone")
       + "</Folder><Folder><name>DomesticTerroristOrganizationTracker</name>"
       + placemark("ID_10", "Something", attack("Something", mdY(NOW - DAY)), -90.0, 40.0)
       + "</Folder></Document></kml>")

GOOD = png()


def kmz(doc, extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("doc.kml", doc)
        z.writestr("sym_good.png", GOOD)
        z.writestr("sym_evil.png", b"<html><script>alert(1)</script></html>")
        z.writestr("ABC.xsl", "<xsl/>")
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return buf.getvalue()


store_icons = icons.Icons()
c = s2.parse_cip(kmz(kml), NOW, icons=store_icons)
check("CIP: only dated incidents inside the window, newest first",
      [e.id for e in c], ["ID_9", "ID_1", "ID_2"])
check("CIP: never a place, whatever its date or layer",
      {"ID_3", "ID_5", "ID_8", "ID_10"} & {e.id for e in c}, set())
a = next(e for e in c if e.id == "ID_1")
check("CIP: the type as words", [e.title for e in c],
      ["Industrial accident: Aerospace", "Small Arms Attack", "Ukraine war strike"])
check("CIP: placed at lat, lon", a.points, [(44.9, -93.3)])
check("CIP: the date at noon UTC", a.time,
      datetime.fromtimestamp(NOW - 3 * DAY, timezone.utc).replace(hour=12).timestamp())
check("CIP: deaths make it severe, else moderate", [e.severity for e in c], [2, 3, 2])
check("CIP: notes, deaths and credit as plain text", a.summary,
      "Shots fired at a depot. 2 killed. Reported by S2A1 via S2 Underground, CC BY-NC-SA 4.0.")
check("CIP: no script or markup reaches the page",
      any("<" in e.summary or "changeImage" in e.summary for e in c), False)
check("CIP: the report's link", (a.url, c[0].url),
      ("https://example.com/report/1", "https://example.com/fire"))
check("CIP: shown for the window from its date", a.expires - a.time, 14 * DAY)
key = icons.Icons().put(GOOD)
check("CIP: S2's own symbol, as an address on this server", a.icon, "/api/icons/%s.png" % key)
check("CIP: the symbol is held", store_icons.get(key), GOOD)
check("CIP: something that is not a PNG gets no icon", next(e for e in c if e.id == "ID_2").icon, "")
check("CIP: a symbol missing from the archive gets no icon", c[0].icon, "")
check("CIP: only the PNG was kept", len(store_icons._by_key), 1)
check("CIP: a longer window reaches further back",
      "ID_4" in {e.id for e in s2.parse_cip(kmz(kml), NOW, days=45, icons=store_icons)}, True)
try:
    s2.parse_cip(b"not a zip", NOW, icons=store_icons)
    check("CIP: a broken KMZ raises, so the source keeps its last picture", "no error", "error")
except Exception:
    check("CIP: a broken KMZ raises, so the source keeps its last picture", True, True)
check("CIP: place words", [s2.is_place(k) for k in ("BLMSafehouse", "AntiIceObservationPost",
                                                  "UkraineWarStrike", "IED", "Small Arms Attack")],
      [True, True, False, False, False])


# --- icons ---

check("icons: a small PNG", icons.is_png(GOOD), True)
check("icons: not a PNG", icons.is_png(b"<svg onload=alert(1)>" + b" " * 40), False)
check("icons: too big a picture", icons.is_png(png(300)), False)
check("icons: too many bytes", icons.is_png(GOOD + b"\0" * icons.MAX_BYTES), False)
few = icons.Icons(kept=2)
k1, k2, k3 = few.put(png(10)), few.put(png(11)), few.put(png(12))
check("icons: the same picture, the same key", few.put(png(12)), k3)
check("icons: only so many kept, the oldest dropped",
      (few.get(k1), few.get(k2) is not None, few.get(k3) is not None), (None, True, True))


# --- the catalog ---

cfg = config.load(None)
check("catalog: both off by default", {"s2_wire", "s2_cip"} & {s.name for s in catalog.build(
    cfg, Store())}, set())
cfg["sources"]["s2_wire"]["enabled"] = cfg["sources"]["s2_cip"]["enabled"] = True
built = {s.name: s for s in catalog.build(cfg, Store())}
check("catalog: on when switched on, over https",
      (built["s2_wire"].url, built["s2_cip"].url.startswith("https://raw.githubusercontent.com/")),
      ("https://feeds.buzzsprout.com/868255.rss", True))
check("catalog: both ask whether anything changed",
      (built["s2_wire"].validators, built["s2_cip"].validators), ({}, {}))
check("catalog: no space in the KMZ's address", " " in built["s2_cip"].url, False)


# --- a conditional source ---

class Getter:
    def __init__(self):
        self.calls = []
        self.answer = body

    def __call__(self, url, headers=None, validators=None):
        self.calls.append(dict(validators or {}))
        if isinstance(self.answer, Exception):
            raise self.answer
        if validators is not None:
            validators.update(etag='"v1"')
        return self.answer


parsed = []
g = Getter()
st = Store()
src = Source("s2_wire", "S2 Wire", s2.WIRE_URL, lambda b, now: parsed.append(1) or s2.parse_wire(b, now),
             900, st, getter=g, clock=lambda: NOW, conditional=True)
src.poll()
g.answer = fetch.NotModified(s2.WIRE_URL)
src.poll(NOW + 900)
check("conditional: the second poll sends the first's ETag", g.calls[1], {"etag": '"v1"'})
check("conditional: an unchanged feed is not read again", len(parsed), 1)
check("conditional: and its picture stands", st.count("s2_wire", NOW + 900), 3)
check("conditional: and it is live, not stale", src.status(NOW + 900)["state"], "live")
g.answer = b"<rss><channel><item><title>The Wire"   # cut off
src.parse = s2.parse_wire
src.poll(NOW + 1800)
check("conditional: a feed that cannot be read is fetched whole next time",
      (src.validators, src.last_error is not None), ({}, True))


# --- fetch.get against a real HTTP server on this machine ---

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("If-None-Match") == '"abc"':
            self.send_response(304)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("ETag", '"abc"')
        self.send_header("Last-Modified", "Mon, 07 Dec 2026 20:25:45 GMT")
        self.send_header("Content-Length", "5")
        self.end_headers()
        self.wfile.write(b"hello")

    def log_message(self, *a):
        pass


def free_port():
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


port = free_port()
web = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
threading.Thread(target=web.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d/feed" % port
v = {}
check("fetch: a first conditional fetch gets the body", fetch.get(url, validators=v), b"hello")
check("fetch: and keeps the validators",
      v, {"etag": '"abc"', "last_modified": "Mon, 07 Dec 2026 20:25:45 GMT"})
try:
    fetch.get(url, validators=v)
    check("fetch: an unchanged one raises NotModified", "a body", "NotModified")
except fetch.NotModified:
    check("fetch: an unchanged one raises NotModified", True, True)
check("fetch: an ordinary fetch is never conditional", fetch.get(url), b"hello")
web.shutdown()


# --- the server hands out icons and nothing else ---

key = icons.STORE.put(GOOD)
port = free_port()
shown = Store()
shown.replace("s2_cip", [Event(id="x", source="s2_cip", kind="conflict", title="IED", time=time.time(),
                               points=[(40.0, -90.0)], icon="/api/icons/%s.png" % key)], time.time())
httpd = server.SitrepServer(("127.0.0.1", port), shown, [], config.load(None), demo=True)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % port


def get(path):
    try:
        with urllib.request.urlopen(base + path, timeout=5) as r:
            return r.status, r.headers.get("Content-Type"), r.headers.get("X-Content-Type-Options"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, None, None, b""


check("server: an icon, as a PNG and nothing else",
      get("/api/icons/%s.png" % key), (200, "image/png", "nosniff", GOOD))
check("server: an unknown icon", get("/api/icons/0123456789abcdef.png")[0], 404)
check("server: not an icon's address", get("/api/icons/../index.html")[0], 404)
pic = json.loads(get("/api/events")[3])
check("server: an event carries its icon to the page",
      [e["icon"] for e in pic["events"]], ["/api/icons/%s.png" % key])
httpd.shutdown()

finish()
