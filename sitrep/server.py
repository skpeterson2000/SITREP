"""The web side: the page, its files, the picture as JSON, and what a
display asks of the unit's neighbors and of NOAA through it (Switchboard's
calls, SongBird's station, the radar and snow pictures, the road
conditions), so a page talks only to its own unit.

Standard library only. The page polls /api/events every few seconds;
polling recovers by itself when a display's Wi-Fi drops and returns.
"""

import http.client
import json
import logging
import mimetypes
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import __version__, awareness, follow, icons, incidents, listen, names, overlays, playlog, quakes, radar, report, settings, snowice, stories, surgemap, update, voice
from .events import crawl
from . import dongles as dongles_mod

log = logging.getLogger("sitrep.server")

STATIC = Path(__file__).resolve().parent / "static"

# A display's wait for the next call, through this unit to Switchboard:
# short enough that a restart's drain is not held long by one.
SWITCHBOARD_WAIT_MAX_S = 8.0
SWITCHBOARD_TIMEOUT_S = 10.0
SWITCHBOARD_PATH = re.compile(r"/api/p25/(clip|name)/([A-Za-z0-9._-]+)\.wav")

# How long closing waits for requests already being answered. Longer than
# a report's post to GHOST (10 s in report.py), so a report that went out
# is always written to the report log before SITREP exits or restarts.
DRAIN_SECONDS = 15.0
# The longest SITREP counts as cataloging its sources after it starts: a
# source whose first fetch hangs does not hold the monitor back past this.
CATALOG_MAX_S = 120.0


class _Server(ThreadingHTTPServer):
    """A screen that hangs up before its answer is written is ordinary: the
    page dropped a radar picture it no longer shows, or reloaded mid-call.
    That leaves one line at debug, not a traceback; any other failure in
    answering a request goes to the log with its traceback."""

    daemon_threads = True

    def handle_error(self, request, client_address):
        err = sys.exc_info()[1]
        who = client_address[0] if client_address else "?"
        if isinstance(err, ConnectionError):
            log.debug("%s hung up before its answer was written (%s)", who, type(err).__name__)
        else:
            log.error("answering %s failed", who, exc_info=True)


class SitrepServer(_Server):
    # Handler threads are daemons, so Python does not wait for them at
    # exit; server_close() below waits instead, for a time.
    daemon_threads = True
    drain_seconds = DRAIN_SECONDS

    def __init__(self, address, store, sources, cfg, clock=None, demo=False, reporter=None,
                 relay=None, incidents=None, editor=None, restart=False, radar=None, snow=None,
                 receiver=None, station=None, voice=None, p25busy=None, playlog=None, roads=None,
                 dongles=None, overlays=None, songbirds=None, updater=None, names=None, shaking=None, position=None,
                 follows=None, surgemap=None, storybook=None):
        super().__init__(address, Handler)
        # The news' stories, a stories.Book; one that keeps nothing on
        # disk when none is given (the demo, the tests).
        self.stories = storybook or stories.Book()
        # The events followed by hand, a follow.Book; one that keeps
        # nothing when none is given (the demo, the tests).
        self.follows = follows or follow.Book(None, store)
        # The SongBirds heard greeting on this network, a songbirds.Finder, or
        # None (the demo). Settings lists them by machine name.
        self.songbirds = songbirds
        # The dongle scheduler's calibration suggestions, a dongles.Dongles,
        # or None. Answered only from the unit's own screen (dongles.local).
        self.dongles = dongles
        self.at_unit = dongles_mod.local
        # The weather radar, a radar.Radar, or None (the demo, which fetches
        # nothing). It asks outside only when a page asks it.
        self.radar = radar
        # Snow cover and sea ice, a snowice.SnowIce, or None: asked for
        # outside only when a page with Snow/ice on asks for it.
        self.snow = snow
        # Road conditions for the Street map, a roads.Roads, or None (map.roads
        # off): asked for outside only while a page shows Street.
        self.roads = roads
        # Clouds, temperature and wind, an overlays.Overlays, or
        # None: asked for outside only while a page shows one (the demo's
        # from a saved copy).
        self.overlays = overlays
        # NHC's potential storm surge flooding map, a surgemap.SurgeMap, or
        # None: its tiles are asked of NOAA only when a page zoomed in on a
        # coast whose storm has one asks for them.
        self.surgemap = surgemap
        # The SongBird meters: a receiver.Receiver, a list of them (the station's
        # SongBird and the NOAA watch's), or None when they are off. Each asks
        # its SongBird only when a page showing the meters asks it.
        if receiver is None:
            receiver = []
        self.receivers = list(receiver) if isinstance(receiver, (list, tuple)) else [receiver]
        # The station to listen to, a listen.Station, or None when it is off.
        self.station = station
        # Where the unit is now when TowerWitch says, a position.Follower, or None.
        self.position = position
        # The monitor's voice, a voice.Voice, or None when there is none.
        self.voice = voice
        # The P25 busy-day watch, a busy.Busy, or None: an incident's talk
        # groups go to each display with the feed, to be played first.
        self.p25busy = p25busy
        # The P25 play log, a playlog.PlayLog, or None: what each display
        # played of Switchboard's calls, when and why.
        self.playlog = playlog
        # Whether main has a newer SITREP, an update.Updater, or None (the demo).
        self.updater = updater
        # An earthquake's shaking, a quakes.Shaking, or None (the demo):
        # asked of the USGS only when a display shows an earthquake.
        self.shaking = shaking
        # The names the voices are heard saying, a names.Names, or None:
        # the Names page, for the displays that may change settings.
        self.names = names
        # Set as the server closes, so a station being played to a display
        # ends at once instead of holding the close for drain_seconds.
        self.stopping = threading.Event()
        self._busy = threading.Condition()
        self._in_flight = 0
        # The Settings dialog: an Editor for sitrep.toml, or None (the demo).
        # restart says whether sitrep.py will start SITREP again after a
        # save; restart_requested tells it to.
        self.editor = editor
        self.edit_from = set(cfg.get("settings", {}).get("allow_from", ["127.0.0.1", "::1"]))
        self.restart = restart
        self.restart_requested = False
        self.restart_why = ""
        # The kiosk's Exit, pressed at the unit: sitrep.py stops what SITREP
        # runs on this unit and does not start again.
        self.exit_requested = False
        self.incidents = incidents
        self.enter_from = set(cfg.get("incidents", {}).get("allow_from", ["127.0.0.1", "::1"]))
        self.reporter = reporter
        self.relay = relay
        self.store = store
        self.sources = sources
        self.cfg = cfg
        self.clock = clock or time.time
        self.demo = demo
        # When this server started, on the real clock: a page that sees it
        # change knows SITREP started again and reloads for its settings.
        self.started = time.time()
        # And on the events' clock (the demo's runs on a saved day), for the
        # monitor's scan-back: what it takes in while SITREP catalogs its
        # sources is not news, unless its own time is after this.
        self.started_at = self.clock()

    def cataloging(self, statuses):
        """Whether SITREP is still taking in what its sources hold, after a
        start or a reboot: until every source has answered once, or failed,
        and never longer than CATALOG_MAX_S. What arrives meanwhile is what
        was already there, not news for the monitor (Scott, 2026-12-10)."""
        if time.time() - self.started > CATALOG_MAX_S:
            return False
        return any(s.get("state") == "waiting" for s in statuses)

    def picture(self):
        now = self.clock()
        st = self.store.station
        statuses = [s.status(now) for s in self.sources]
        events = self.store.snapshot(now)
        # The news, a row a story: its reports from every station and its
        # updates filed under it, and the stories several stations carry
        # first (sitrep/stories.py).
        outlets = {s.name: s.label or s.name for s in self.sources if getattr(s, "group", "") == "news"}
        if outlets:
            events = [e for e in events if e["source"] not in outlets] + self.stories.rows(events, outlets, now)
        return {
            "time": now,
            "station": None if st is None else {"lat": st[0], "lon": st[1]},
            # Set while the station is where TowerWitch says and not at its
            # own position: the place's name and how far from its own.
            "field": self.position.brief() if self.position is not None else None,
            # The places followed besides, for their markers. Like the
            # station's, a position goes only to this unit's own displays.
            "places": [{"name": p["name"], "lat": p["lat"], "lon": p["lon"], "radius_km": p["radius_km"]}
                       for p in self.store.places],
            "events": events,
            # The crawl's order, nearest ring first (events.crawl), by key.
            "crawl": [e["key"] for e in crawl(events, self.cfg["display"]["ticker_min_severity"])],
            "sources": statuses,
            # Every display shows the emergency banner, not only the sender's.
            "emergency": bool(self.reporter and self.reporter.emergency(now)),
            "awareness": awareness.picture(self.cfg, statuses, st),
            "started": self.started,
            "cataloging": self.cataloging(statuses),
            "started_at": self.started_at,
            # A newer SITREP on main, and how many changes: None when not.
            "update": self.updater.brief() if self.updater is not None else None,
        }

    def process_request(self, request, client_address):
        # Counted here, on the serving thread, before its thread starts, so
        # once serve_forever() has returned no request can be missed.
        with self._busy:
            self._in_flight += 1
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._done()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._done()

    def _done(self):
        with self._busy:
            self._in_flight -= 1
            self._busy.notify_all()

    def server_close(self):
        """Stop listening, then wait for the requests already being
        answered (an incident being saved, a report going to GHOST and into
        its log) before SITREP exits or starts again. A client that stalls
        is not waited on past drain_seconds; the log says so."""
        self.stopping.set()
        super().server_close()
        deadline = time.monotonic() + self.drain_seconds
        with self._busy:
            while self._in_flight:
                left = deadline - time.monotonic()
                if left <= 0:
                    log.warning("closing with %d request(s) still running after %g s",
                                self._in_flight, self.drain_seconds)
                    return
                self._busy.wait(left)

    def request_restart(self, why="settings saved"):
        """Stop serving so sitrep.py can start SITREP again. Called on its
        own thread, a moment after the save was answered. why is for the
        log: a save in Settings, or an update."""
        self.restart_why = why
        self.restart_requested = True
        self.shutdown()

    def request_exit(self):
        """Stop serving, for good: the kiosk's Exit, pressed at the unit.
        Called on its own thread, a moment after the press was answered.
        sitrep.py then stops SongBird's unit too, if SITREP runs one."""
        self.exit_requested = True
        self.shutdown()

    def p25_secure(self):
        """The OP25 monitor's encrypted calls lately, and this unit's clock,
        so a display can place them on its own; and the site OP25 is on,
        which the now-playing line names. None without OP25."""
        mon = next((s for s in self.sources if getattr(s, "name", "") == "op25" and hasattr(s, "secure")), None)
        if mon is None:
            return None
        now = self.clock()
        return {"now": now, "calls": mon.secure(),
                "site": mon.site_now(now) if hasattr(mon, "site_now") else None}

    def p25_air(self):
        """The talk groups on the air now, from the OP25 monitor's last poll,
        and this unit's clock: a display asks while it holds a conversation
        open, to keep holding while the reply is still being said. Read from
        memory; OP25 is not asked for it."""
        mon = next((s for s in self.sources if getattr(s, "name", "") == "op25" and hasattr(s, "on_air")), None)
        now = self.clock()
        return {"now": now, "tgs": mon.on_air(now) if mon is not None else {}}

    def switchboard_url(self):
        """Switchboard's address, when OP25 is on and one is set; "" otherwise."""
        op = self.cfg["sources"]["op25"]
        return (op.get("switchboard") or "").rstrip("/") if op["enabled"] else ""

    def switchboard_said(self, why):
        """One line in the log each time Switchboard stops or starts answering."""
        if why == getattr(self, "_switchboard_why", None):
            return
        self._switchboard_why = why
        if why:
            log.warning("Switchboard is not answering (%s); displays playing P25 keep asking", why)
        else:
            log.info("Switchboard is answering")

    def _alert_level(self):
        """[voice] alert_level, a percent, as the page's factor: 10 to 150."""
        try:
            pct = float(self.cfg["voice"].get("alert_level", 100))
        except (TypeError, ValueError):
            pct = 100.0
        return max(10.0, min(150.0, pct)) / 100

    def p25_opening(self, stream=False):
        """The line a display's P25 audio opens with, from Switchboard's status now."""
        base = self.switchboard_url()
        if stream or not base:
            return voice.p25_opening(stream=True)
        try:
            with urllib.request.urlopen(base + "/api/status", timeout=SWITCHBOARD_TIMEOUT_S / 2) as r:
                st = json.loads(r.read())
        except (OSError, ValueError, http.client.HTTPException) as e:
            why = str(getattr(e, "reason", None) or e)
            self.switchboard_said(why)
            return voice.p25_opening(failed=why)
        self.switchboard_said(None)
        return voice.p25_opening(st)

    def _op25_meter(self):
        """The OP25 monitor, when its meters are on; None otherwise."""
        if not self.cfg["sources"]["op25"].get("meter"):
            return None
        return next((s for s in self.sources if getattr(s, "name", "") == "op25" and hasattr(s, "meter")), None)

    def meters(self):
        """The receiver meters: each SongBird's channel above the noise (asked
        of SongBird now, at most every 1.5 s), a list in the order given, and
        the P25 site's frequencies, a needle each with the MER of the OP25
        channel on it (op25.Monitor.meter)."""
        out = {"on": False}
        if self.receivers:
            out["songbird"] = [r.reading() for r in self.receivers]
            out["on"] = True
        mon = self._op25_meter()
        if mon is not None:
            out["op25"] = mon.meter(self.clock())
            out["on"] = True
        return out

    def event(self, key):
        for ev in self.store.snapshot(self.clock()):
            if ev["key"] == key:
                return ev
        return None

    def settings(self):
        m, d = self.cfg["map"], self.cfg["display"]
        return {
            "version": __version__,
            "started": self.started,
            "demo": self.demo,
            "station_name": self.cfg["station"].get("name") or "",
            "receive_only": bool(self.reporter is None or self.reporter.receive_only),
            "units": d["units"],
            "local_km": d["local_km"],
            "regional_km": d["regional_km"],
            "national_km": d["national_km"],
            "ticker_min_severity": d["ticker_min_severity"],
            # OP25's audio stream, for the P25 audio switch; "" offers none.
            "op25_stream": (self.cfg["sources"]["op25"].get("stream_url") or ""
                            if self.cfg["sources"]["op25"]["enabled"] else ""),
            # Switchboard's feed of whole calls, relayed by this unit
            # (/api/p25/feed): the P25 audio switch plays from it instead.
            "p25_feed": bool(self.switchboard_url()),
            # The order a display plays waiting calls in: groups of words.
            "p25_tiers": [[w.strip().lower() for w in g] for g in self.cfg["sources"]["op25"].get("tiers") or []],
            # The receiver meters in the panel, at /api/receiver: each
            # SongBird's channel, and each of the P25 site's frequencies.
            "receiver_meter": bool(self.receivers),
            "op25_meter": self._op25_meter() is not None,
            # The monitor reads each alert it shows aloud (/api/say).
            "voice": self.voice is not None,
            # How loud the alerts are read, against the page's other sound.
            "alert_level": self._alert_level(),
            # The station a display can listen to, turned down under P25.
            "listen": ({"freq_mhz": self.station.freq_mhz, "mode": self.station.mode}
                       if self.station is not None else None),
            "tile_url": m["tile_url"],
            "tile_attribution": m["tile_attribution"],
            "tile_max_zoom": m["tile_max_zoom"],
            # Road conditions on the Street map (/api/roads).
            "roads": self.roads is not None,
            # Clouds and temperature on the Dark map (/api/overlays).
            "overlays": self.overlays is not None,
            # The maps a display set to rotate shows in turn, and for how long.
            "rotation": dict(self.cfg["rotation"]),
            # Which alerts open with a siren of their own (app.js, alertSound).
            "sirens": dict(self.cfg["sirens"]),
            # How strongly the clouds are lit and shaded: 0 flat, 1 as first drawn.
            "cloud_relief": self.cfg["display"]["cloud_relief"] / 100,
            # The wind map's streaks, moving with the wind.
            "wind_motion": self.cfg["display"]["wind_motion"],
        }


# The scanner's own port ([scanner] port): the scanner page and the P25
# calls it plays, for anyone on the network with a phone or a laptop, and
# nothing else of SITREP: no map, no settings, no reports, no play log.
SCANNER_FILES = {"/": "scanner.html", "/scanner.html": "scanner.html", "/scanner.js": "scanner.js",
                 "/scanner.css": "scanner.css", "/style.css": "style.css", "/p25.js": "p25.js"}
SCANNER_API = ("/api/p25/feed", "/api/p25/secure", "/api/p25/air")
SCANNER_SETTINGS = ("version", "started", "station_name", "p25_feed", "p25_tiers")


class ScannerServer(_Server):
    """The scanner page on a port of its own (Scott, 2026-12-12: "a port
    users could use to view and/or hear the feed"). It answers from the
    display's server (`main`), and only for what the scanner needs: the
    feed relayed from Switchboard, a call's audio, the encrypted calls and
    the site, and which talk groups are on the air."""

    daemon_threads = True
    SHARED = frozenset({"cfg", "clock", "p25busy", "switchboard_url", "switchboard_said", "p25_secure",
                        "p25_air", "stopping"})

    def __init__(self, address, main):
        self.main = main
        super().__init__(address, ScannerHandler)

    def __getattr__(self, name):
        if name in ScannerServer.SHARED:
            return getattr(self.__dict__["main"], name)
        raise AttributeError(name)

    def settings(self):
        """What the scanner page needs of the display's settings, and no more."""
        full = self.main.settings()
        out = {k: full[k] for k in SCANNER_SETTINGS}
        out["op25_stream"] = ""     # the page plays the calls, never the stream
        return out


def start_scanner(main, host, port):
    """The scanner's port, serving on a thread of its own, or None: when
    port is 0, when there is no Switchboard to play from, or when the port
    is taken. Each reason is one line in the log."""
    if not port:
        return None
    if not main.switchboard_url():
        log.info("scanner: no Switchboard is set ([sources.op25] switchboard), so no scanner port")
        return None
    try:
        scan = ScannerServer((host, port), main)
    except OSError as e:
        log.warning("scanner: port %d cannot be had (%s), so no scanner page", port, e)
        return None
    threading.Thread(target=scan.serve_forever, daemon=True, name="scanner").start()
    log.info("scanner page at http://%s:%d/", "localhost" if host == "0.0.0.0" else host, port)
    return scan


class Handler(BaseHTTPRequestHandler):
    server_version = "SITREP/" + __version__

    def log_message(self, fmt, *args):
        log.debug("%s %s", self.address_string(), fmt % args)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/events":
            return self._json(self.server.picture())
        if path == "/api/settings":
            # at_unit: this is the unit's own screen, where Exit shuts
            # SITREP down; on any other it only closes the window.
            return self._json(dict(self.server.settings(), at_unit=self._at_unit()))
        if path == "/api/report":
            out = self._reporter_status()
            key = parse_qs(urlsplit(self.path).query).get("key", [""])[0]
            ev = self.server.event(key) if key and out.get("can_send") else None
            if ev is not None:
                out["suggest"] = report.compose(ev, self.server.cfg["display"]["units"])
            if self.server.relay is not None:
                out["relay"] = self.server.relay.status()
            return self._json(out)
        if path == "/api/incidents":
            inc = self.server.incidents
            return self._json({"types": incidents.TYPES, "can_enter": self._can_enter(),
                               "items": inc.listing() if inc is not None else []})
        if path == "/api/config":
            return self._config_get()
        if path == "/api/update":
            return self._update_get()
        if path == "/api/radar" or path.startswith("/api/radar/"):
            return self._radar(path)
        if path in ("/api/snowice", "/api/snowice.png"):
            return self._snowice(path)
        if path == "/api/roads":
            return self._roads()
        if path == "/api/surgemap" or path.startswith("/api/surgemap/"):
            return self._surgemap(path)
        if path == "/api/overlays" or path.startswith("/api/overlays/"):
            return self._overlays(path)
        if path == "/api/receiver":
            out = self.server.meters()
            if self.server.dongles is not None and out.get("op25") is not None:
                out["calibrate"] = self.server.dongles.view(self._at_unit())
            return self._json(out)
        if path == "/api/p25/secure":
            got = self.server.p25_secure()
            return self._json(got) if got is not None else self.send_error(404)
        if path == "/api/p25/air":
            return self._json(self.server.p25_air())
        if path == "/api/p25/played":
            return self._played_get()
        if path == "/api/p25/feed" or SWITCHBOARD_PATH.fullmatch(path):
            return self._switchboard(path)
        if path == "/api/listen":
            st = self.server.station
            if st is None:
                return self._json({"ok": False, "reason": "no station is set up"})
            return self._json(dict(st.status(), can_tune=self._can_edit()))
        if path == "/api/listen/about":
            st = self.server.station
            return self._json(st.about()) if st is not None else self.send_error(404)
        if path == "/api/listen.wav":
            return self._listen()
        if path == "/api/say":
            return self._say()
        if path == "/api/quake":
            return self._quake()
        if path == "/api/detail":
            return self._detail()
        if path == "/api/names":
            return self._names_get()
        if path == "/api/names/say":
            return self._names_say()
        if path.startswith("/api/icons/"):
            return self._icon(path)
        if path == "/":
            path = "/index.html"
        return self._static(path)

    def _radar(self, path):
        r = self.server.radar
        if r is None:
            if path != "/api/radar":
                return self.send_error(404)
            return self._json({"available": False, "why": "the demo fetches no radar"})
        if path == "/api/radar":
            return self._json(r.status())
        m = re.fullmatch(r"/api/radar/noaa/([a-z]+)\.png", path)
        t = re.fullmatch(r"/api/radar/type/([a-z]+)\.png", path)
        w = re.fullmatch(r"/api/radar/world/(\d{1,2})/(\d{1,4})/(\d{1,4})\.png", path)
        try:
            if m:
                png = r.noaa_png(m.group(1))
            elif t:
                png = r.noaa_type_png(t.group(1))
            elif w:
                png = r.world_tile(*(int(g) for g in w.groups()))
            else:
                return self.send_error(404)
        except radar.Refused:
            return self.send_error(404)
        except radar.Unavailable as e:
            return self._json({"error": str(e)}, 503)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        # The page names the picture's time in the address, so an address
        # is one picture and a browser may keep it.
        self.send_header("Cache-Control", "max-age=600")
        self.send_header("Content-Length", str(len(png)))
        self.end_headers()
        self.wfile.write(png)

    def _surgemap(self, path):
        sm = self.server.surgemap
        if sm is None:
            if path != "/api/surgemap":
                return self.send_error(404)
            return self._json({"available": False})
        if path == "/api/surgemap":
            return self._json(sm.status())
        m = re.fullmatch(r"/api/surgemap/([A-Za-z]{2}\d)/(\d{1,2})/(\d{1,5})/(\d{1,5})\.png", path)
        if not m:
            return self.send_error(404)
        try:
            png = sm.tile(m.group(1), *(int(g) for g in m.groups()[1:]))
        except surgemap.Refused:
            return self.send_error(404)
        except surgemap.Unavailable as e:
            return self._json({"error": str(e)}, 503)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        # The page names the advisory in the address, so an address is
        # one picture and a browser may keep it.
        self.send_header("Cache-Control", "max-age=1800")
        self.send_header("Content-Length", str(len(png)))
        self.end_headers()
        self.wfile.write(png)

    def _overlays(self, path):
        o = self.server.overlays
        if o is None:
            if path != "/api/overlays":
                return self.send_error(404)
            return self._json({"available": False, "why": "not on this unit"})
        if path == "/api/overlays":
            return self._json(o.status())
        m = re.fullmatch(r"/api/overlays/([a-z]+)\.(?:jpg|png|json)", path)
        if not m:
            return self.send_error(404)
        try:
            data, kind = o.picture(m.group(1))
        except overlays.Refused:
            return self.send_error(404)
        except overlays.Unavailable as e:
            return self._json({"error": str(e)}, 503)
        self.send_response(200)
        self.send_header("Content-Type", kind)
        # The page names the picture's time in the address, so an address
        # is one picture and a browser may keep it.
        self.send_header("Cache-Control", "max-age=600")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _roads(self):
        """The road segments in the view the page shows: ?s=&w=&n=&e=&z=."""
        r = self.server.roads
        if r is None:
            return self._json({"available": False, "why": "not on this unit"})
        q = parse_qs(urlsplit(self.path).query)
        try:
            s, w, n, e, z = (float(q[k][0]) for k in ("s", "w", "n", "e", "z"))
        except (KeyError, ValueError):
            return self._json({"error": "s, w, n, e and z are needed, as numbers"}, 400)
        return self._json(r.view(s, w, n, e, z))

    def _snowice(self, path):
        s = self.server.snow
        if s is None:
            if path != "/api/snowice":
                return self.send_error(404)
            return self._json({"available": False, "why": "not on this unit"})
        if path == "/api/snowice":
            return self._json(s.picture())
        try:
            png = s.fill()
        except snowice.Unavailable as e:
            return self._json({"error": str(e)}, 503)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        # The page names the day in the address, so an address is one day.
        self.send_header("Cache-Control", "max-age=3600")
        self.send_header("Content-Length", str(len(png)))
        self.end_headers()
        self.wfile.write(png)

    def _icon(self, path):
        """A map symbol a source brought (sitrep/icons.py): only a PNG that
        passed its checks is ever here, and it goes out as nothing else."""
        m = re.fullmatch(r"/api/icons/([0-9a-f]{16})\.png", path)
        png = icons.STORE.get(m.group(1)) if m else None
        if png is None:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("X-Content-Type-Options", "nosniff")
        # The address is a hash of the picture, so it never changes.
        self.send_header("Cache-Control", "max-age=86400, immutable")
        self.send_header("Content-Length", str(len(png)))
        self.end_headers()
        self.wfile.write(png)

    def _reporter_status(self):
        r = self.server.reporter
        if r is None:
            return {"enabled": False, "can_send": False}
        return r.status(self.client_address[0])

    def _body(self):
        """The JSON body of a POST from SITREP's own page, or None after
        answering the refusal. A cross-site page cannot send a JSON body
        without asking first, and SITREP never answers that asking; the
        Origin check is the backstop. This keeps another site open in the
        operator's browser from transmitting, entering incidents, changing
        settings or tuning the station."""
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + (self.headers.get("Host") or ""):
            self._json({"error": "refused: request from another site"}, 403)
            return None
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            self._json({"error": "send JSON"}, 415)
            return None
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(n, 16384)) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            self._json({"error": "bad JSON"}, 400)
            return None
        return body

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/config":
            return self._config_post()
        if path == "/api/update":
            return self._update_post()
        if path == "/api/names":
            return self._names_post()
        if path == "/api/listen":
            return self._tune()
        if path == "/api/incidents" or path.startswith("/api/incidents/"):
            return self._incident_post(path)
        if path == "/api/p25/played":
            return self._played_post()
        if path == "/api/follow":
            return self._follow_post()
        if path == "/api/stories":
            return self._stories_post()
        if path == "/api/dongles":
            return self._dongles_post()
        if path == "/api/exit":
            return self._exit_post()
        if path not in ("/api/report", "/api/emergency"):
            return self.send_error(404)
        r = self.server.reporter
        if r is None or r.receive_only:
            return self._json({"error": report.RX_ONLY}, 403)
        if not r.enabled:
            return self._json({"error": "reporting is off (report.enabled)"}, 403)
        body = self._body()
        if body is None:
            return None
        client = self.client_address[0]
        try:
            if path == "/api/emergency":
                r.set_emergency(bool(body.get("on")), client)
                return self._json(r.status(client))
            event = None
            if body.get("key"):
                event = self.server.event(str(body["key"]))
                if event is None:
                    raise report.Refused("that event is no longer in the picture")
            ans = r.send(client, body.get("group"), body.get("text"), event=event,
                         flash_confirmed=body.get("flash") is True)
            return self._json(ans)
        except report.Refused as e:
            return self._json({"error": str(e)}, 403 if "may not" in str(e) else 409)

    def _follow_post(self):
        """Follow an event or stop, from any display (sitrep/follow.py)."""
        body = self._body()
        if body is None:
            return None
        key = str(body.get("key") or "")
        if not self.server.follows.set(key, body.get("on") is True, self.server.clock()):
            return self._json({"error": "that event is no longer in the picture"}, 409)
        log.info("%s %s by %s", "followed" if body.get("on") is True else "off the bar:", key,
                 self.client_address[0])
        return self._json({"ok": True})

    def _stories_post(self):
        """Not this story: a report taken out of the story it was filed
        under, from any display (sitrep/stories.py)."""
        body = self._body()
        if body is None:
            return None
        key = str(body.get("apart") or "")
        if not self.server.stories.take_out(key):
            return self._json({"error": "that report is not filed under a story with others"}, 409)
        log.info("news: %s taken out of its story by %s", key, self.client_address[0])
        return self._json({"ok": True})

    def _at_unit(self):
        """Whether this request comes from a browser on this machine, the
        unit's own screen; and not asked to be shown as remote, which takes
        away and never gives."""
        if parse_qs(urlsplit(self.path).query).get("view", [""])[0] == "remote":
            return False
        return self.server.at_unit(self.client_address[0])

    def _exit_post(self):
        """The kiosk's Exit: SITREP shut down, from the unit's own screen
        only. Another screen's Exit closes its own window and no more, so
        nobody on the network can switch a unit's monitoring off."""
        if not self._at_unit():
            return self._json({"error": "SITREP is shut down at the unit: on its own screen, or over ssh."
                                        " From here, Exit closes this window only."}, 403)
        log.info("Exit pressed at the unit (%s): shutting down", self.client_address[0])
        # Answered first, so the page can close its window knowing it took.
        threading.Timer(0.5, self.server.request_exit).start()
        return self._json({"stopping": True})

    def _dongles_post(self):
        """An answer to a calibration suggestion, from the unit's screen
        only; or, from any screen, telling the unit about one."""
        dg = self.server.dongles
        if dg is None:
            return self._json({"error": "no dongle scheduler is set up (sources.op25.dongles)"}, 404)
        body = self._body()
        if body is None:
            return None
        serial, how = str(body.get("serial") or ""), str(body.get("answer") or "")
        if how == "alert":
            out = dg.alert(serial, self.client_address[0])
            return self._json(out, 200 if out.get("ok") else 409)
        if not self._at_unit():
            return self._json({"error": "a calibration is made at the unit: on its own screen, or over ssh"
                                        " with dongle_scheduler.py. From here, tell the unit."}, 403)
        out = dg.answer(serial, how, self.client_address[0])
        return self._json(out, 200 if out.get("ok") else 409)

    def _can_enter(self):
        inc = self.server.incidents
        return inc is not None and self.client_address[0] in self.server.enter_from

    def _incident_post(self, path):
        if not self._can_enter():
            return self._json({"error": "this display may not enter incidents;"
                                        " incidents.allow_from names the ones that may"}, 403)
        body = self._body()
        if body is None:
            return None
        inc, client = self.server.incidents, self.client_address[0]
        try:
            if path == "/api/incidents":
                return self._json(inc.add(body, client))
            return self._json(inc.update(path.rsplit("/", 1)[1], body, client))
        except incidents.Invalid as e:
            return self._json({"error": str(e)}, 400)

    def _can_edit(self):
        return (self.server.editor is not None
                and self.client_address[0] in self.server.edit_from)

    def _config_get(self):
        if self.server.editor is None:
            return self._json({"can_edit": False, "why": "the demo does not change sitrep.toml"})
        if not self._can_edit():
            return self._json({"can_edit": False, "why": "settings.allow_from names the"
                                                         " displays that may change settings"})
        try:
            view = self.server.editor.view()
        except (ValueError, OSError) as e:
            return self._json({"can_edit": False, "why": "cannot read the settings: %s" % e})
        heard = self.server.songbirds.status() if self.server.songbirds is not None else {"heard": [], "error": None}
        return self._json(dict(view, can_edit=True, restart=self.server.restart, songbirds=heard))

    def _config_post(self):
        if not self._can_edit():
            return self._json({"error": "this display may not change settings;"
                                        " settings.allow_from names the ones that may"}, 403)
        body = self._body()
        if body is None:
            return None
        try:
            changed = self.server.editor.save(body, self.client_address[0])
        except settings.Invalid as e:
            return self._json({"error": str(e)}, 400)
        except OSError as e:
            log.error("cannot write the settings: %s", e)
            return self._json({"error": "cannot write the settings: %s" % e}, 500)
        restarting = bool(changed) and self.server.restart
        if restarting:
            # After this answer has gone, so the page hears that it saved.
            threading.Timer(0.5, self.server.request_restart).start()
        return self._json({"changed": changed, "restarting": restarting})

    def _may_update(self):
        """Update now is for the displays that may change settings: it
        changes the program this unit runs."""
        return self.server.updater is not None and self.client_address[0] in self.server.edit_from

    def _update_get(self):
        up = self.server.updater
        if up is None:
            return self._json({"enabled": False, "available": 0, "may": False,
                               "why": "the demo asks nothing about updates"})
        return self._json(up.status(self._may_update()))

    def _update_post(self):
        """Check again, Update now or Go back, from a display that may
        change settings. After an update SITREP starts again with the new
        program, as it does after a save in Settings."""
        if not self._may_update():
            return self._json({"error": "this display may not update SITREP;"
                                        " settings.allow_from names the ones that may"}, 403)
        body = self._body()
        if body is None:
            return None
        up, what, client = self.server.updater, str(body.get("action") or ""), self.client_address[0]
        if what == "check":
            return self._json(up.check() | {"may": True})
        if what not in ("apply", "back"):
            return self._json({"error": "action must be check, apply or back"}, 400)
        try:
            done = up.apply(client) if what == "apply" else up.back(client)
        except update.Refused as e:
            return self._json(dict(up.status(True), error=str(e)), 409)
        restarting = self.server.restart
        if restarting:
            # After this answer has gone, so the page hears what was done.
            threading.Timer(0.5, self.server.request_restart, args=(done,)).start()
        return self._json(dict(up.status(True), done=done, restarting=restarting))

    def _tune(self):
        """The SongBird window's Tune: the station to another frequency, mode
        or squelch, at once, and written to [listen] so it stays after a restart.
        The displays that may change settings may tune it."""
        st = self.server.station
        if st is None:
            return self._json({"error": "no station is set up"}, 404)
        if not self._can_edit():
            return self._json({"error": "this display may not tune the station;"
                                        " settings.allow_from names the ones that may"}, 403)
        body = self._body()
        if body is None:
            return None
        try:
            freq, mode = listen.tuning(body.get("freq_mhz"), body.get("mode"))
            squelch = listen.squelch_value(body["squelch"]) if "squelch" in body else st.squelch
        except listen.Invalid as e:
            return self._json({"error": str(e)}, 400)
        st.tune(freq, mode, squelch)
        saved, why = True, ""
        try:
            self.server.editor.save({"set": {"listen.freq_mhz": freq, "listen.mode": mode,
                                             "listen.squelch": squelch}},
                                    self.client_address[0])
        except settings.Invalid as e:
            saved, why = False, str(e)
        except OSError as e:
            saved, why = False, "cannot write the settings: %s" % e
        if not saved:
            log.warning("listen: tuned to %s MHz %s, but not saved: %s", freq, mode.upper(), why)
        return self._json(dict(st.status(), saved=saved, why=why))

    def _listen(self):
        """The station, from the buffer, for as long as the display plays it."""
        st = self.server.station
        if st is None:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        def write(data):
            self.wfile.write(data)
            self.wfile.flush()
        st.listening(+1)            # on demand, SongBird plays while a display does
        try:
            st.play(write, self.server.stopping)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass        # the display stopped listening
        finally:
            st.listening(-1)

    def _switchboard(self, path):
        """Switchboard's feed, a call's audio or an agency's spoken name,
        asked of Switchboard for this display: the page talks only to its
        own unit, as HallPass's wall reaches the members through /peek."""
        base = self.server.switchboard_url()
        if not base:
            return self._json({"ok": False, "reason": "no Switchboard is set up"}, 404)
        if path == "/api/p25/feed":
            q = parse_qs(urlsplit(self.path).query)
            try:
                after = int(q.get("after", ["0"])[0])
                wait = min(max(float(q.get("wait", ["0"])[0]), 0.0), SWITCHBOARD_WAIT_MAX_S)
            except ValueError:
                return self._json({"ok": False, "reason": "after is a whole number and wait is seconds"}, 400)
            url, timeout = "%s/api/feed?after=%d&wait=%g" % (base, after, wait), wait + SWITCHBOARD_TIMEOUT_S
        else:
            m = SWITCHBOARD_PATH.fullmatch(path)
            url, timeout = "%s/api/%s/%s.wav" % (base, m.group(1), m.group(2)), SWITCHBOARD_TIMEOUT_S
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                code, ctype, body = r.status, r.headers.get("Content-Type", "application/octet-stream"), r.read()
        except urllib.error.HTTPError as e:
            # Switchboard answered, with a reason: a call older than it keeps.
            code, ctype, body = e.code, "application/json", e.read()
        except (OSError, http.client.HTTPException) as e:
            why = str(getattr(e, "reason", None) or e)
            self.server.switchboard_said(why)
            return self._json({"ok": False, "reason": "Switchboard is not answering: %s" % why}, 502)
        self.server.switchboard_said(None)
        busy = self.server.p25busy
        if path == "/api/p25/feed" and code == 200:
            # With the calls, the incident under way, if any: its talk groups
            # play first (P25-SEQUENCING-PLAN.md, stage 4).
            try:
                got = json.loads(body)
                got["busy"] = busy.state() if busy is not None else None
                body = json.dumps(got).encode()
            except (ValueError, AttributeError):
                pass
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _played_post(self):
        """A display's calls played, saved or failed, for the play log."""
        body = self._body()         # read first, so the connection is left clean for the next ask
        if body is None:
            return None
        pl = self.server.playlog
        if pl is None:
            return self._json({"ok": False, "reason": "no play log is kept here"}, 404)
        return self._json({"ok": True, "kept": pl.add(body.get("display"), body.get("calls"))})

    def _played_get(self):
        """The play log: the days kept, or a day's measure (?day=), with
        its calls too when asked (&calls=1)."""
        pl = self.server.playlog
        if pl is None:
            return self._json({"ok": False, "reason": "no play log is kept here"}, 404)
        q = parse_qs(urlsplit(self.path).query)
        day = q.get("day", [""])[0]
        if not day:
            return self._json({"ok": True, "days": pl.days()})
        calls = pl.day(day)
        out = {"ok": True, "day": day, "displays": playlog.measure(calls)}
        if q.get("calls", ["0"])[0] == "1":
            out["calls"] = calls
        return self._json(out)

    def _say(self):
        """An event's type and place, or the P25 audio's opening line
        (what=p25), spoken: a WAV from Piper on this unit."""
        v = self.server.voice
        if v is None:
            return self._json({"ok": False, "reason": "no voice is set up"}, 404)
        q = parse_qs(urlsplit(self.path).query)
        what = q.get("what", [""])[0]
        # An alert is read in the alerts' voice, when [voice] names one;
        # the P25 line in the voice the P25 announcements have.
        alert = what != "p25"
        if what == "calibrate":
            # Said on the unit's screen when a display has told it of a
            # calibration suggestion; nobody else's to have.
            if self.server.dongles is None or not self._at_unit():
                return self._json({"ok": False, "reason": "said only at the unit"}, 403)
            text = self.server.dongles.spoken()
        elif what == "p25":
            # The P25 audio's opening line: what is happening now.
            text = self.server.p25_opening(stream=q.get("via", [""])[0] == "stream")
        else:
            key = q.get("key", [""])[0]
            ev = self.server.event(key) if key else None
            if ev is None:
                return self._json({"ok": False, "reason": "no such event"}, 404)
            text = voice.spoken(ev)
        try:
            body = v.wav(text, alert=alert)
        except voice.VoiceError as e:
            return self._json({"ok": False, "reason": str(e)}, 503)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _detail(self):
        """An event's particulars for its detail card (Event.details):
        asked for one event at a time, since the picture every display
        polls would be several times its size with them in it."""
        key = parse_qs(urlsplit(self.path).query).get("key", [""])[0]
        rows = self.server.store.detail(key)
        if rows is None:
            return self._json({"ok": False, "reason": "that event is no longer in the picture"}, 404)
        return self._json({"ok": True, "key": key, "details": rows})

    def _quake(self):
        """What the map shows for an earthquake the unit holds: its
        shaking, the quakes round it, its tsunami flag."""
        key = parse_qs(urlsplit(self.path).query).get("key", [""])[0]
        events = self.server.store.snapshot(self.server.clock())
        ev = next((e for e in events if e["key"] == key and e["source"] == "usgs"), None)
        if ev is None:
            return self._json({"ok": False, "reason": "no such earthquake"}, 404)
        sh = self.server.shaking
        shake = sh.get(key.split(":", 1)[1]) if sh is not None else \
            {"available": False, "why": "the demo asks the USGS nothing"}
        return self._json({"ok": True, "key": key, "shaking": shake,
                           "nearby": quakes.nearby(ev, events), "nearby_km": quakes.NEARBY_KM,
                           "tsunami": "tsunami flag set" in (ev.get("summary") or "")})

    def _names_why(self):
        """Why this display cannot hear the names, or "" when it can. The
        page changes how the unit speaks, and has it speak whatever is
        typed: for the displays that may change settings."""
        if self.server.names is None:
            return "this SITREP keeps no list of names"
        if self.client_address[0] not in self.server.edit_from:
            return "settings.allow_from names the displays that may hear and change how names are said"
        return ""

    def _names_get(self):
        why = self._names_why()
        if why:
            return self._json({"may": False, "why": why})
        v = self.server.voice
        return self._json(dict(self.server.names.listing(), may=True,
                               voice=v is not None,
                               voices=[] if v is None else
                               ["alert", "first"] if v.alert is not None and not v.alert_problem() else ["first"],
                               why="" if v is not None else "no voice is set up on this unit: [voice] in sitrep.toml"))

    def _names_say(self):
        """A name in an alert's line, spoken: as the table has it, or as
        the respelling being tried (say=)."""
        why = self._names_why()
        if why:
            return self._json({"ok": False, "reason": why}, 403)
        v = self.server.voice
        if v is None:
            return self._json({"ok": False, "reason": "no voice is set up"}, 404)
        q = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        try:
            text = self.server.names.line(q.get("name", [""])[0], q.get("state", [""])[0],
                                          q["say"][0] if "say" in q else None)
            body = v.wav(text, alert=q.get("voice", ["alert"])[0] != "first")
        except names.Refused as e:
            return self._json({"ok": False, "reason": str(e)}, 400)
        except voice.VoiceError as e:
            return self._json({"ok": False, "reason": str(e)}, 503)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _names_post(self):
        why = self._names_why()
        if why:
            return self._json({"error": why}, 403)
        body = self._body()
        if body is None:
            return None
        try:
            self.server.names.save(body.get("name") or "", str(body.get("mark") or ""),
                                   body.get("say") or "", self.client_address[0])
        except names.Refused as e:
            return self._json({"error": str(e)}, 400)
        return self._names_get()

    def _json(self, obj, code=200):
        body = json.dumps(obj, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _static(self, path):
        target = (STATIC / path.lstrip("/")).resolve()
        if not target.is_relative_to(STATIC) or not target.is_file():
            self.send_error(404)
            return
        body = target.read_bytes()
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ScannerHandler(Handler):
    """The scanner's port: its page, its files and the P25 calls; a 404 for
    everything else, and for every POST (a listener's play is not logged)."""

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/settings":
            return self._json(self.server.settings())
        if path in SCANNER_API or SWITCHBOARD_PATH.fullmatch(path):
            return super().do_GET()
        if path in SCANNER_FILES:
            return self._static("/" + SCANNER_FILES[path])
        self.send_error(404)

    def do_POST(self):
        try:                        # read, so the connection is left clean
            self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20))
        except ValueError:
            pass
        self.send_error(404)
