"""Settings, from sitrep.toml beside sitrep.py (or the file named with
--config). Anything left out takes the default below, so an empty file, or
none at all, gives a working display: every keyless public feed on, and
the whole world as Global until a station position is set."""

import copy
import logging
import os
import re
import shutil
import tomllib
from pathlib import Path

from .sources import rss

log = logging.getLogger("sitrep.config")

DEFAULTS = {
    "station": {
        # Where "local" is. Never sent anywhere: distances are worked out
        # here, after the feeds arrive.
        "lat": None,
        "lon": None,
        "name": "",
        # A receive-only unit never transmits: no Report button, no
        # emergency switch, nothing handed to GHOST to send. The default,
        # so a new install listens until someone decides otherwise.
        "receive_only": True,
    },
    # Where the unit is now, heard from TowerWitch on the local network
    # (sitrep/position.py): while TowerWitch gives a position of its own,
    # the station is there and local is measured from there. Nothing is
    # sent, and sitrep.toml is never changed by it.
    "position": {
        "towerwitch": True,
        "port": 12345,          # TowerWitch's, and ELMER's
        # Whose word is taken: "" is a TowerWitch on this machine only, an
        # address is the Pi it runs on, "any" is every sender.
        "from": "",
    },
    "display": {
        "units": "mi",          # "mi" or "km" for distances
        "local_km": 150,        # within this is Local
        "regional_km": 1000,    # within this is Regional
        "national_km": 2500,    # within this is National; beyond, Global
        "max_age_hours": 24,    # events with no end time drop off after this
        "new_minutes": 10,      # how long an arrival is marked new
        "ticker_min_severity": 1,   # the bottom crawl skips "info" items
        "hints": True,              # now and then, one suggestion for hearing more
        # How strongly the clouds are lit and shaded, percent: 0 is flat,
        # 100 as it was first drawn (overlays.js, RELIEF).
        "cloud_relief": 100,
        # The wind map's streaks, drifting as fast as the wind blows.
        # false leaves the arrows alone, still.
        "wind_motion": True,
    },
    "sources": {
        "usgs": {"enabled": True, "feed": "2.5_day", "interval": 120},
        # The two US tsunami warning centers' latest bulletins, from
        # tsunami.gov (sources/tsunami.py).
        "tsunami": {"enabled": True, "interval": 120},
        "nws": {"enabled": True, "area": "", "min_severity": "Minor", "interval": 180},
        # The National Hurricane Center's storms, each with its forecast
        # track and cone and its wind field (sources/nhc.py).
        "nhc": {"enabled": True, "interval": 600},
        # The Joint Typhoon Warning Center's: the typhoons of the western
        # Pacific and the cyclones of the Indian Ocean and South Pacific
        # (sources/jtwc.py).
        "jtwc": {"enabled": True, "interval": 600},
        "swpc": {"enabled": True, "interval": 300},
        "eonet": {"enabled": True, "days": 10, "interval": 1800},
        "gdacs": {"enabled": True, "min_alert": "green", "wildfire_min_alert": "orange",
                  "interval": 900},
        "volcano": {"enabled": True, "interval": 900},       # USGS, elevated US volcanoes
        "gvp": {"enabled": True, "interval": 21600},         # Smithsonian weekly, world
        # The world's official weather warnings, one file from the WMO
        # (sources/wmo.py). Off until switched on: its terms are personal,
        # non-commercial use. min_severity is for the world at large; a
        # followed place's country is kept whole.
        "wmo": {"enabled": False, "min_severity": "Severe", "interval": 900},
        # Deadly landslides from the last three days' headlines, one event a
        # country (sources/landslides.py). Off until switched on: Google
        # offers its news feeds for personal, non-commercial use.
        "landslides": {"enabled": False, "interval": 1800},
        # S2 Underground: The Wire, its news brief with a precedence, and the
        # dated incidents from its GhostMaps Common Intelligence Picture. Off
        # until switched on: one group's reading of events, not an agency's.
        "s2_wire": {"enabled": False, "days": 4, "interval": 900},
        "s2_cip": {"enabled": False, "days": 14, "interval": 10800},
        # A copy of every GhostMaps map on this unit (sitrep/ghostmaps.py),
        # each overwritten when S2 changes it, none deleted when S2 does.
        # About 160 MB to start. "" for folder is state/ghostmaps.
        "s2_maps": {"enabled": False, "interval": 21600, "folder": ""},
        # OP25's web terminal (terminal_type "http:<host>:<port>"), for P25
        # activity. Off until set: it needs OP25 running, usually on its own Pi.
        "op25": {"enabled": False, "url": "http://127.0.0.1:8080", "interval": 3,
                 "window_minutes": 30,
                 # OP25's audio as an Icecast stream, for a display's P25 audio
                 # switch; "" offers no switch. An address every display can
                 # reach, not 127.0.0.1, since each display plays it itself.
                 "stream_url": "",
                 # Switchboard (the suite's traffic relay) on the OP25 Pi,
                 # e.g. "http://127.0.0.1:7290": when set, a display plays
                 # each call from it as it ends, its alerts taking their
                 # turn between calls, instead of the stream above. Asked by
                 # this unit for a display, so 127.0.0.1 is right on the Pi.
                 "switchboard": "",
                 # A receiver meter for each of the site's frequencies: the
                 # MER of the symbols OP25 decodes there. Needs OP25's
                 # multi_rx.py with docs/op25-mer.patch (KC9SP's fork has
                 # it); asks OP25 nothing more than the poll does.
                 "meter": False,
                 # Switchboard's dongle scheduler on this machine, e.g.
                 # "127.0.0.1:12000": its calibration suggestions on the
                 # meters, answered on the unit's own screen, and flagged to
                 # it from a remote one (sitrep/dongles.py). "" shows none.
                 "dongles": "",
                 # The order a display plays waiting P25 calls in, after an
                 # emergency: groups of words, the first group with a word
                 # in the talk group's name ranking first, as OP25's Smart
                 # Colors are matched; talk groups in none come last. Empty
                 # is all one rank: a conversation at a time, oldest first.
                 "tiers": [],
                 # OP25's recordings folder as its Pi serves it, e.g.
                 # "http://127.0.0.1:8000/op25/rec": with Switchboard, each
                 # talk group's usual calls per 10 minutes at each hour of
                 # the day, from op25_meta's index.json for each day, so a
                 # display knows a busy day (two or more talk groups at
                 # busy_ratio times their usual and
                 # busy_calls calls in 10 min, together, for 10 min) and
                 # plays those talk groups first. "" is off.
                 "history": "",
                 "busy_ratio": 3.0,
                 "busy_calls": 12},
        # GHOST, on this network, for GhostNet traffic heard over JS8Call.
        # Off until set: it needs GHOST and JS8Call running.
        "ghost": {"enabled": False, "url": "http://127.0.0.1:5200", "interval": 60},
        # SongBird, on this network, for NOAA Weather Radio alerts heard over the
        # air. Off until set: it needs SongBird running with --watch noaa.
        # meter gives a needle for each SongBird this unit uses: how far what it
        # is listening to stands above the noise (sitrep/receiver.py), the
        # [listen] station's SongBird too when it is another. It reads SongBird at
        # url whether or not the alerts are on.
        # url "auto" is the SongBird [songbird] chooses (sitrep/songbirds.py); an
        # address is used as it is.
        "songbird": {"enabled": False, "url": "auto", "interval": 60, "meter": False},
    },
    # Which SongBird "auto" means (sitrep/songbirds.py): from "network", one heard
    # greeting on this network, the one on machine when that is named; from
    # "unit", SongBird on this machine, which [listen] service may start.
    "songbird": {"from": "network", "machine": ""},
    # The monitor's voice: each alert it shows, its type and place, read
    # aloud by Piper (a program on this unit) with a voice model; the page
    # adds a little reverb. Both paths empty is no voice. alert_model is
    # the alerts' own voice, a second model, so an alert is told from a
    # P25 announcement by ear; empty is one voice for both. alert_level is
    # how loud the alerts are read, a percent of the page's own level.
    "voice": {"piper": "", "model": "", "alert_model": "", "alert_level": 100},
    # A station to listen to, through SongBird: recorded into a rolling buffer
    # on the unit (sitrep/listen.py) and played by any display that switches
    # it on, turned down under the P25 audio. Off until set; freq_mhz 0 is
    # none. It holds SongBird's radio while it is on.
    "listen": {"enabled": False, "url": "auto", "freq_mhz": 0.0, "mode": "wfm",
               "volume": 0.5, "buffer_s": 120, "folder": "", "squelch": "off", "service": ""},
    # Reporting an event on GhostNet through GHOST. Always a person pressing
    # send; see sitrep/report.py. Off until set.
    "report": {
        "enabled": False,
        "groups": ["@GHOSTNET"],    # add your @GN region, e.g. "@GNUSAIA"
        "min_severity": 2,          # moderate and above, outside emergency operation
        "max_per_hour": 4,
        "max_chars": 80,
        "allow_from": ["127.0.0.1", "::1"],   # the displays that may transmit
        "emergency_minutes": 60,    # the emergency switch turns itself off after this
    },
    # Entering incidents by hand: the displays that may.
    "incidents": {"allow_from": ["127.0.0.1", "::1"]},
    # Changing settings from the page's Settings dialog: the displays that
    # may. The dialog never reaches receive_only, [report], any allow_from
    # or [server]; those are changed in this file by hand (sitrep/settings.py).
    "settings": {"allow_from": ["127.0.0.1", "::1"]},
    # Where talkgroup names and details come from, when they are there: OP25's
    # own tags files (found through the configs in its apps folder) and
    # TowerWitch's RadioReference import. "" leaves one out.
    "talkgroup_sources": {
        "op25_apps": "~/op25/op25/gr-op25_repeater/apps",
        "towerwitch": "~/TowerWitch/data/talkgroups.json",
        # The radio sites by name, for the P25 meters: TowerWitch's
        # RadioReference site export (sitrep/sites.py). "" leaves them unnamed.
        "towerwitch_sites": "~/TowerWitch/trs_sites_*.csv",
        "system": "",               # a TowerWitch system id, e.g. "3508"; "" is all
    },
    # [[talkgroups]] tables: the operator's word, over OP25 and TowerWitch.
    # tgid, label, area (words), lat, lon.
    "talkgroups": [],
    # [[feeds]] tables in sitrep.toml: RSS or Atom of the operator's choosing.
    "feeds": [],
    # [[places]] tables: the places followed besides the station's own
    # (sitrep/places.py): name, lat, lon, radius_km, country, areas.
    "places": [],
    "map": {
        "tile_url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        "tile_attribution": "&copy; OpenStreetMap contributors",
        "tile_max_zoom": 19,
        # Road conditions on the Street map, from the state DOTs through
        # Iowa DOT (sitrep/roads.py), asked for only while a display shows
        # Street. false asks for nothing.
        "roads": True,
    },
    # A display with Rotate on shows these maps in turn, each for seconds,
    # on the Dark map: the radar, the clouds, the temperature. A touch, a
    # key or an alert holds it for a minute (app.js).
    "rotation": {"seconds": 20, "radar": True, "clouds": True, "temperature": True, "wind": True, "roads": True,
                 # The world's map, in the turn only while something great is happening on it.
                 "world": True},
    # The Monitor's sirens: a sound of its own, in place of the two notes,
    # for a tsunami alert, a Tornado Warning nearby, a strong
    # earthquake and a civil order to act now (app.js, alertSound). On unless switched off here or in
    # Settings (Scott, 2026-12-18); one switched off gets the two notes.
    "sirens": {"tsunami": True, "tornado": True, "quake": True, "civil": True},
    "server": {"host": "0.0.0.0", "port": 8095,
               "state_dir": ""},    # "" is state/ beside sitrep.py
    # The scanner page on a port of its own, for anyone on the network to
    # watch and hear the P25 calls: only with a Switchboard; 0 for none.
    "scanner": {"port": 8096},
    # Knowing when main has a newer SITREP than this unit runs, and taking
    # it when asked (sitrep/update.py). check = false asks GitHub nothing.
    # repo and branch are where it looks: another's fork, by hand, here.
    "updates": {"check": True, "interval_hours": 6, "repo": "skpeterson2000/SITREP", "branch": "main"},
}

ROTATION_MAPS = ("radar", "clouds", "temperature", "wind", "roads", "world")
SIRENS = ("tsunami", "tornado", "quake", "civil")
ROTATION_SECONDS = (5, 600)
CLOUD_RELIEF = (0, 200)

FEED_DEFAULTS = {"kind": "news", "tier": "global", "severity": 0, "interval": 900,
                 "enabled": True, "label": "",
                 # Keep only headlines holding one of SITREP's breaking-news
                 # words (rss.BREAKING), or one of the feed's own words, or
                 # either when both are given. Neither keeps everything.
                 "breaking": False, "words": [],
                 # Keep only items younger than this; 0 is no limit beyond
                 # display.max_age_hours.
                 "max_age_hours": 0}


def _merge(base, extra):
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


# --- the receiver program's old name ---
# SongBird was called RAVEN until 2026-12-30, and a sitrep.toml written
# before then has [sources.raven], [raven] and, where SITREP starts the
# receiver itself, [listen] service = "raven.service". Such a file must go
# on working after the unit updates, with nobody editing it.
OLD_TABLES = (("sources.raven", "sources.songbird"), ("raven", "songbird"))
OLD_UNIT, NEW_UNIT = "raven.service", "songbird.service"
RENAMED_BAK = ".bak-raven-names"


def _header(name):
    return re.compile(r"(?m)^([ \t]*)\[%s\]([ \t]*(?:#.*)?)$" % re.escape(name))


def old_names(text):
    """A settings file's text with the tables named for RAVEN under
    SongBird's name: (text, how many headers changed). Only the header
    lines change; every comment and value stays. A file that already has
    the new table as well is left as it is, since two tables of one name
    would not load."""
    n = 0
    for old, new in OLD_TABLES:
        if _header(new).search(text):
            continue
        text, k = _header(old).subn(lambda m: "%s[%s]%s" % (m.group(1), new, m.group(2)), text)
        n += k
    return text, n


def _old_keys(data):
    """The same for settings already read: [raven] as [songbird], where
    there is no [songbird]. For a file that could not be rewritten."""
    data = dict(data)
    if "raven" in data and "songbird" not in data:
        data["songbird"] = data.pop("raven")
    if isinstance(data.get("sources"), dict) and "raven" in data["sources"] and "songbird" not in data["sources"]:
        data["sources"] = dict(data["sources"])
        data["sources"]["songbird"] = data["sources"].pop("raven")
    return data


def unit_now(name, env=None):
    """[listen] service as it is on this unit now. raven.service is the
    receiver's unit until songbird.py --install takes over from it, which
    removes that file and writes songbird.service; from then the old name
    in sitrep.toml means the new unit."""
    if name != OLD_UNIT:
        return name
    env = os.environ if env is None else env
    base = env.get("XDG_CONFIG_HOME") or str(Path(env.get("HOME") or Path.home()) / ".config")
    units = Path(base) / "systemd" / "user"
    if not (units / OLD_UNIT).exists() and (units / NEW_UNIT).exists():
        return NEW_UNIT
    return name


def load(path=None):
    data = {}
    if path is not None:
        path = Path(path)
        if path.exists():
            text = path.read_text(encoding="utf-8")
            renamed, n = old_names(text)
            if n:
                # Written back, so that Settings, which edits the file in
                # place, finds the tables it looks for. The file as it was
                # is kept beside it.
                try:
                    bak = path.with_name(path.name + RENAMED_BAK)
                    # A copy, so it is as private as the file: both hold
                    # the station's position.
                    shutil.copy2(path, bak)
                    path.write_text(renamed, encoding="utf-8")
                    log.info("settings: %s named its receiver tables for RAVEN, SongBird's name until 2026-12-30; "
                             "they are renamed, and the file as it was is kept as %s", path, bak.name)
                except OSError as e:
                    log.warning("settings: %s names its receiver tables for RAVEN and cannot be rewritten (%s); "
                                "read as SongBird's, and Settings cannot save them until it can", path, e)
            data = tomllib.loads(renamed)
    return parse(data, path)


def parse(data, path=None):
    """The settings from what tomllib read, over the defaults; raises
    ValueError on a setting that cannot work. path is only for messages."""
    cfg = _merge(copy.deepcopy(DEFAULTS), _old_keys(data))
    was = cfg["listen"].get("service")
    cfg["listen"]["service"] = unit_now(was)
    if cfg["listen"]["service"] != was:
        log.info("settings: [listen] service = \"%s\" is %s on this unit now", was, cfg["listen"]["service"])
    feeds = []
    for i, f in enumerate(cfg.get("feeds") or []):
        f = dict(FEED_DEFAULTS, **f)
        if not f.get("url"):
            raise ValueError("feed %d in %s has no url" % (i + 1, path))
        f.setdefault("name", "feed%d" % (i + 1))
        if f["tier"] not in ("local", "regional", "national", "global"):
            raise ValueError("feed %r: tier must be local, regional, national or global" % f["name"])
        if not isinstance(f["breaking"], bool):
            raise ValueError("feed %r: breaking must be true or false" % f["name"])
        if not isinstance(f["words"], list):
            raise ValueError("feed %r: words must be a list, e.g. [\"Pequot Lakes\", \"Hwy 371\"]"
                             % f["name"])
        for w in f["words"]:
            why = rss.word_error(w)
            if why:
                raise ValueError("feed %r: words: %s" % (f["name"], why))
        age = f["max_age_hours"]
        if isinstance(age, bool) or not isinstance(age, (int, float)) or age < 0:
            raise ValueError("feed %r: max_age_hours must be a number of hours, or 0 for no limit"
                             % f["name"])
        feeds.append(f)
    cfg["feeds"] = feeds
    from sitrep import places
    cfg["places"] = places.parse(cfg.get("places") or [])
    po = cfg["position"]
    if not isinstance(po.get("towerwitch"), bool):
        raise ValueError("position.towerwitch must be true or false")
    if isinstance(po.get("port"), bool) or not isinstance(po.get("port"), int) or not 1 <= po["port"] <= 65535:
        raise ValueError("position.port must be a port number, e.g. 12345")
    if not isinstance(po.get("from"), str):
        raise ValueError('position.from must be "", an address such as "192.168.1.50", or "any"')
    w = cfg["sources"]["wmo"]
    if str(w.get("min_severity")).lower() not in ("minor", "moderate", "severe", "extreme"):
        raise ValueError("sources.wmo.min_severity must be Minor, Moderate, Severe or Extreme")
    tiers = cfg["sources"]["op25"].get("tiers")
    if not (isinstance(tiers, list) and all(isinstance(g, list) and g and all(isinstance(w, str) and w.strip()
                                                                                  for w in g) for g in tiers)):
        raise ValueError('sources.op25.tiers must be groups of words, e.g. [["fire", "ems"], ["sheriff", "police"]]')
    op = cfg["sources"]["op25"]
    if not (isinstance(op.get("busy_ratio"), (int, float)) and not isinstance(op["busy_ratio"], bool)
            and op["busy_ratio"] > 1):
        raise ValueError("sources.op25.busy_ratio must be a number above 1, e.g. 3")
    if not (isinstance(op.get("busy_calls"), int) and not isinstance(op["busy_calls"], bool) and op["busy_calls"] >= 2):
        raise ValueError("sources.op25.busy_calls must be a whole number, 2 or more, e.g. 12")
    if op.get("dongles"):
        from sitrep import dongles
        dongles.check_address(op["dongles"])
    elif not isinstance(op.get("dongles"), str):
        raise ValueError('sources.op25.dongles must be the dongle scheduler\'s port on this machine, '
                         'e.g. "127.0.0.1:12000", or ""')
    if not isinstance(op.get("history"), str):
        raise ValueError('sources.op25.history must be an address, e.g. "http://127.0.0.1:8000/op25/rec", or ""')
    rn = cfg["songbird"]
    if rn.get("from") not in ("network", "unit"):
        raise ValueError('songbird.from must be "network" or "unit"')
    if not isinstance(rn.get("machine"), str) or len(rn["machine"]) > 64:
        raise ValueError('songbird.machine must be a machine\'s name, e.g. "Duluth", or ""')
    for where, u in (("sources.songbird.url", cfg["sources"]["songbird"].get("url")), ("listen.url", cfg["listen"].get("url"))):
        if not (isinstance(u, str) and (u.strip() == "auto" or u.startswith(("http://", "https://")))):
            raise ValueError('%s must be "auto" or an http:// address' % where)
    if not isinstance(cfg["map"].get("roads"), bool):
        raise ValueError("map.roads must be true or false")
    sp = cfg["scanner"].get("port")
    if not isinstance(sp, int) or isinstance(sp, bool) or not 0 <= sp <= 65535:
        raise ValueError("scanner.port must be a port number, or 0 for no scanner page")
    if sp and sp == cfg["server"]["port"]:
        raise ValueError("scanner.port must differ from server.port (%d)" % sp)
    rot = cfg["rotation"]
    if not (isinstance(rot.get("seconds"), int) and not isinstance(rot["seconds"], bool)
            and ROTATION_SECONDS[0] <= rot["seconds"] <= ROTATION_SECONDS[1]):
        raise ValueError("rotation.seconds must be a whole number of seconds, %d to %d" % ROTATION_SECONDS)
    for k in ROTATION_MAPS:
        if not isinstance(rot.get(k), bool):
            raise ValueError("rotation.%s must be true or false" % k)
    for k in SIRENS:
        if not isinstance(cfg["sirens"].get(k), bool):
            raise ValueError("sirens.%s must be true or false" % k)
    if not isinstance(cfg["display"].get("wind_motion"), bool):
        raise ValueError("display.wind_motion must be true or false")
    cr = cfg["display"].get("cloud_relief")
    if not isinstance(cr, int) or isinstance(cr, bool) or not CLOUD_RELIEF[0] <= cr <= CLOUD_RELIEF[1]:
        raise ValueError("display.cloud_relief must be a whole number, %d to %d" % CLOUD_RELIEF)
    up = cfg["updates"]
    if not isinstance(up.get("check"), bool):
        raise ValueError("updates.check must be true or false")
    ih = up.get("interval_hours")
    if isinstance(ih, bool) or not isinstance(ih, (int, float)) or not 0.25 <= ih <= 720:
        raise ValueError("updates.interval_hours must be a number of hours, 0.25 to 720")
    if not (isinstance(up.get("repo"), str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", up["repo"])):
        raise ValueError('updates.repo must be a GitHub repository, e.g. "skpeterson2000/SITREP"')
    if not (isinstance(up.get("branch"), str) and re.fullmatch(r"[A-Za-z0-9_./-]{1,100}", up["branch"])):
        raise ValueError('updates.branch must be a branch\'s name, e.g. "main"')
    if cfg["display"]["units"] not in ("mi", "km"):
        raise ValueError("display.units must be \"mi\" or \"km\"")
    return cfg


def station(cfg):
    s = cfg["station"]
    if s.get("lat") is None or s.get("lon") is None:
        return None
    return (float(s["lat"]), float(s["lon"]))
