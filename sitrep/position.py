"""Where the unit is now, when TowerWitch says: field operations.

The station's position is a setting, typed once (sitrep.toml, [station]),
and "local" is measured from it. A unit that goes out for a day is not
there. TowerWitch knows where it is, from its GPS receiver or from the
place its operator set by hand, and says so every 25 seconds in a small
packet broadcast on the local network (UDP port 12345, the same one ELMER
hears). This listens for it.

While TowerWitch gives a position of its own, that is where the station
is: the dot, the rings, the distances and what counts as Local, Regional
and National are all worked out from it, at once, with nothing restarted.
The settings file is never touched, so the station's own position is what
SITREP starts with again; and when TowerWitch says it has no position at
all (it was closed and opened again, or went back to its starting place),
SITREP goes back to the station's own at once. TowerWitch falling silent
changes nothing, and neither does a receiver that loses its fix, when
TowerWitch borrows a position from elsewhere for a while: the last place
of its own stands, as the last thing known, until SITREP starts again (Scott, 2026-12-30: "I anticipated the
unit believing it was out on field operations until it restarted").

Nothing is sent. The packet is heard, never answered, and the position
goes where the station's own goes: to this unit's displays and no
farther.

A packet on the network is anybody's to send, and one that moved the dot
would move what the operator is told is local. So by default only a
TowerWitch on this same machine is believed ([position] from = ""). A
unit whose TowerWitch is on another Pi names that Pi's address there;
"any" believes every sender, for a network that is the operator's alone.

The port is shared: ELMER, on the same unit, listens on it too, and both
hear every packet.
"""
import json
import logging
import socket
import threading
import time

from sitrep import geo

log = logging.getLogger("sitrep.position")

PORT = 12345
# Nearer the station's own position than this, the place TowerWitch gives
# is the station, said more exactly, and the display does not call it away.
AWAY_KM = 1.0
# A place moved less than this is not worth a line in the log: a receiver
# in a moving vehicle gives a new one every 25 seconds.
LOG_KM = 5.0
RETRY_S = 60.0
NAME_MAX = 60


def parse(payload):
    """What a packet says, or None when it is not TowerWitch's:
    {"lat", "lon", "kind", "name"}. With a place, kind is "gps", "manual"
    or "" (an older TowerWitch does not say). With none, lat and lon are
    None and kind is "none" when TowerWitch has no position at all,
    "elmer" or "internet" when it has only a borrowed one, "" unsaid."""
    try:
        data = json.loads(bytes(payload).decode("utf-8", "ignore"))
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("source") != "TowerWitch":
        return None
    lat, lon = data.get("gps_lat"), data.get("gps_lon")
    if isinstance(lat, bool) or isinstance(lon, bool):
        return None
    source = data.get("position_source")
    if lat is None or lon is None:
        # No place of its own: "none" is TowerWitch with no position at
        # all; "elmer" or "internet" is one it has only borrowed.
        return {"lat": None, "lon": None, "name": "",
                "kind": source if source in ("none", "elmer", "internet") else ""}
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not geo.valid_position(lat, lon):
        return None
    kind = source if source in ("gps", "manual") else ""
    name = data.get("position_name")
    name = " ".join(name.split())[:NAME_MAX] if isinstance(name, str) else ""
    return {"lat": lat, "lon": lon, "kind": kind, "name": name}


def this_machine(address):
    """True when an address is one of this machine's own: only such an
    address can be bound to."""
    if address.startswith("127.") or address == "::1":
        return True
    try:
        family = socket.AF_INET6 if ":" in address else socket.AF_INET
        with socket.socket(family, socket.SOCK_DGRAM) as s:
            s.bind((address, 0))
        return True
    except OSError:
        return False


class Follower:
    """Hears TowerWitch and moves the store's station. `home` is the
    station's own position, (lat, lon) or None, and what it goes back to."""

    def __init__(self, store, home, port=PORT, sender="", clock=time.time, local=this_machine):
        self.store = store
        self.home = home
        self.port = int(port)
        self.sender = str(sender or "").strip()
        self.clock = clock
        self.local = local
        self._lock = threading.Lock()
        self._field = None          # {"lat", "lon", "kind", "name", "since", "logged": (lat, lon)}
        self._known = {}            # address -> whether it is believed
        self._stop = threading.Event()
        self._thread = None
        self.sock = None

    # --- who is believed ---

    def believed(self, address):
        if self.sender.lower() == "any":
            return True
        with self._lock:
            if address in self._known:
                return self._known[address]
        ok = self.local(address) if not self.sender else address == self.sender
        with self._lock:
            self._known[address] = ok
        if not ok:
            log.info("position: a TowerWitch at %s gives a position and is not believed: %s",
                     address, "only one on this machine is ([position] from)" if not self.sender
                     else "only the one at %s is ([position] from)" % self.sender)
        return ok

    # --- what a packet does ---

    def take(self, payload, address="127.0.0.1", now=None):
        """One packet. True when it was TowerWitch's and from a sender that
        is believed."""
        p = parse(payload)
        if p is None or not self.believed(address):
            return False
        now = self.clock() if now is None else now
        with self._lock:
            was = self._field
            if p["lat"] is None:
                # Only TowerWitch with no position at all sends the
                # station home. One that has lost its fix and borrowed a
                # position (a tunnel, a parking ramp) has not gone home.
                if p["kind"] == "none" and was is not None:
                    self._field = None
                    self.store.station = self.home
                    log.info("position: TowerWitch has no position at all now; the station is at %s again",
                             "its own position" if self.home is not None else "no position")
                return True
            pos = (p["lat"], p["lon"])
            field = {"lat": pos[0], "lon": pos[1], "kind": p["kind"], "name": p["name"],
                     "since": was["since"] if was else now, "logged": was["logged"] if was else None}
            self._field = field
            self.store.station = pos
            moved = field["logged"] is None or geo.distance_km(*field["logged"], *pos) >= LOG_KM
            if moved or (was and was["name"] != field["name"]):
                field["logged"] = pos
                away = self._home_km(pos)
                log.info("position: the station is where TowerWitch says%s%s%s; local is measured from there",
                         ": %s" % field["name"] if field["name"] else "",
                         {"gps": ", from its receiver", "manual": ", set by hand there"}.get(field["kind"], ""),
                         "" if away is None else ", %.0f km from the station's own position" % away)
        return True

    def _home_km(self, pos):
        return None if self.home is None else geo.distance_km(*self.home, *pos)

    def brief(self):
        """For the display: None while the station is at its own position,
        else where TowerWitch has it and how far that is from its own."""
        with self._lock:
            f = self._field
            if f is None:
                return None
            km = self._home_km((f["lat"], f["lon"]))
            return {"name": f["name"], "kind": f["kind"], "since": f["since"],
                    "home_km": None if km is None else round(km, 1),
                    "away": km is None or km >= AWAY_KM}

    # --- the listening ---

    def open(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # Shared with ELMER, which hears the same packets on this port.
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", self.port))
            s.settimeout(1.0)
        except OSError:
            s.close()
            raise
        return s

    def start(self):
        self._thread = threading.Thread(target=self.run, name="position", daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()

    def run(self):
        said = False
        while not self._stop.is_set():
            if self.sock is None:
                try:
                    self.sock = self.open()
                    log.info("position: listening for TowerWitch on UDP port %d%s", self.port,
                             ", from this machine only" if not self.sender
                             else ", from any sender" if self.sender.lower() == "any" else ", from %s" % self.sender)
                    said = False
                except OSError as e:
                    if not said:
                        log.warning("position: cannot listen for TowerWitch on UDP port %d (%s); the station stays "
                                    "at its own position, and this is tried again every minute", self.port, e)
                        said = True
                    self._stop.wait(RETRY_S)
                    continue
            try:
                payload, addr = self.sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError as e:
                log.warning("position: the listening stopped (%s); starting it again", e)
                try:
                    self.sock.close()
                except OSError:
                    pass
                self.sock = None
                self._stop.wait(1.0)
                continue
            try:
                self.take(payload, addr[0])
            except Exception:       # a bad packet must not end the listening
                log.exception("position: a packet from %s could not be read", addr[0])
        if self.sock is not None:
            self.sock.close()
            self.sock = None
