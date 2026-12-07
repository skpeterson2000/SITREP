"""The demo: real feed payloads saved on 2026-11-08, replayed with no
network, on a clock set back to when they were saved so the ages and
expiry times read as they did then.

The payloads under data/demo/ are trimmed copies of what each service
sent; the tests read the same files.
"""

import json
import logging
import time
from pathlib import Path

from .fetch import FetchError

log = logging.getLogger("sitrep.demo")

DIR = Path(__file__).resolve().parent / "data" / "demo"
SAVED_AT = 1794114057.0        # USGS's "generated" stamp on the saved feed
STATION = (41.5868, -93.6250)  # Des Moines: puts the Iowa flood warnings near
FILES = [
    ("earthquake.usgs.gov", "usgs.json"),
    ("api.weather.gov/alerts", "nws.json"),
    ("planetary-k-index", "kp.json"),
    ("products/alerts.json", "swpc_alerts.json"),
    ("eonet.gsfc.nasa.gov", "eonet.json"),
    ("gdacs.org", "gdacs.xml"),
    ("hans-public", "volcano.json"),
    ("volcano.si.edu", "gvp.xml"),
]


# Made-up GhostNet traffic, as GHOST's /api/js8/heard would show it. The
# callsigns are DEMO1 to DEMO5, which no station holds, and the flood is
# invented. Times are minutes from when the demo starts: some lines are
# there at once, the rest arrive while you watch, and DEMO4 relays DEMO3's
# FLASH, which the relay's dry run must not count twice.
GHOSTNET = [
    (-42, "DEMO1", "EN31", 7108500, -9, "@GHOSTNET CHECKING IN"),
    (-25, "DEMO2", "EN41", 7108700, -12, "@GNUSAIA RIVER RISING AT 2ND ST BRIDGE, SANDBAGS NEEDED"),
    (1, "DEMO3", "EN40", 7108900, -4, "@GSTFLASH LEVEE BREACH NORTH OF TOWN, LEAVE LOW GROUND"),
    (2, "DEMO4", "EN42", 7109100, -15, "@GSTFLASH LEVEE BREACH NORTH OF TOWN, LEAVE LOW GROUND"),
    (3, "DEMO5", "", 7109300, -18, "@GNUSAIA SHELTER OPEN AT THE HIGH SCHOOL GYM"),
]
GHOST_URL = "http://demo-ghost"


def ghost_heard(now, started=SAVED_AT):
    """What the demo's GHOST has heard by now: GHOST's own reply shape."""
    calls, band = {}, {}
    for minutes, call, grid, hz, snr, text in GHOSTNET:
        t = started + minutes * 60
        if t > now:
            continue
        if grid:
            calls[call] = {"SNR": snr, "GRID": grid, "UTC": int(t * 1000)}
        band[str(hz - 7107000)] = {"FREQ": hz, "OFFSET": hz - 7107000, "SNR": snr,
                                   "TEXT": "%s: %s \u2662" % (call, text), "UTC": int(t * 1000)}
    rows = [r for r in band.values() if "@G" in r["TEXT"]]
    return json.dumps({"calls": calls, "band": band, "ghostnet": rows}).encode()


# Made-up P25 traffic, as OP25's web terminal would answer: a clear fire
# dispatch talkgroup busy now and then, an encrypted sheriff talkgroup, and
# an emergency button press on a fire talkgroup two minutes in. Talkgroup
# numbers, tags and unit IDs are invented.
P25_TALKGROUPS = [
    {"tgid": 1001, "label": "Demo County Fire Dispatch", "area": "Demo County",
     "lat": 41.62, "lon": -93.30},
    {"tgid": 1005, "label": "Demo Fire Ops 2", "area": "Demo County east",
     "lat": 41.60, "lon": -93.05},
]


def p25_update(now, started=SAVED_AT):
    s = int(now - started)
    chans = {}
    if s % 90 < 25:
        chans["0"] = {"tgid": 1001, "tag": "Demo Co Fire Disp", "system": "Demo P25",
                      "srcaddr": 7001234, "srctag": "", "encrypted": 0, "emergency": 0}
    if s % 60 < 30:
        chans["1"] = {"tgid": 2001, "tag": "Demo Sheriff Main", "system": "Demo P25",
                      "srcaddr": 7005555, "srctag": "", "encrypted": 1, "emergency": 0}
    if 120 <= s < 150:
        chans["2"] = {"tgid": 1005, "tag": "Demo Fire Ops 2", "system": "Demo P25",
                      "srcaddr": 7004521, "srctag": "E-12", "encrypted": 0, "emergency": 1}
    upd = {"json_type": "channel_update", "channels": list(chans)}
    upd.update(chans)
    return [{"json_type": "trunk_update"}, upd]


def demo_incidents():
    return [{"type": "Road closed", "what": "Tree down across both lanes", "how": "witnessed",
             "place": "Demo Rd at 3rd Ave", "lat": 41.61, "lon": -93.55, "severity": 2,
             "seen": SAVED_AT - 1500}]


def make_getter(clock):
    def get(url, headers=None, **_):
        if url.startswith(GHOST_URL):
            return ghost_heard(clock())
        return getter(url, headers)
    return get


def getter(url, headers=None, **_):
    for needle, name in FILES:
        if needle in url:
            return (DIR / name).read_bytes()
    raise FetchError("the demo has no saved copy of %s" % url)


class Clock:
    """Wall time, moved back to when the demo payloads were saved."""

    def __init__(self, at=SAVED_AT):
        self.offset = time.time() - at

    def __call__(self):
        return time.time() - self.offset


def ghost_send(url, obj, **_):
    """GHOST's answer to a send, without GHOST or a radio."""
    log.warning("demo: would hand GHOST %r (nothing transmitted)", obj.get("text"))
    return {"sent": obj.get("text")}
