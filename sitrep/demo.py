"""The demo: real feed payloads saved on 2026-11-08, replayed with no
network, on a clock set back to when they were saved so the ages and
expiry times read as they did then.

The payloads under data/demo/ are trimmed copies of what each service
sent; the tests read the same files.

Beside them, made-up traffic that no public feed has: GhostNet, NOAA
Weather Radio heard by SongBird, P25 with its site and dongles, two
stations' news, and an incident, all with invented callsigns and numbers.

The road conditions are the state DOTs' real reports of 2026-12-11 round
Des Moines (all Seasonal that day), saved later than the rest, so their
times are moved back to the demo's clock (ROADS_SAVED_AT).

The clouds and the temperature (overlays.py) are real pictures of the
lower 48 too, of 2026-12-12 at about 23:15 UTC: nowCOAST's GOES
infrared, saved as a greyscale JPEG at quality 60, and the NWS's forecast
temperature for 02:00 UTC, saved as a PNG of its own 93 colors, every
pixel as sent. The demo says each was made a few minutes before its own
clock, as it does for the roads.

The hurricane (sources/nhc.py) is Milton as the National Hurricane
Center had it in advisory 12, 03:00 UTC on 2024-10-08: a category 5 off
Yucatan, its cone across Florida. The track, the cone, the wind field now and forecast,
the watches and warnings, wind's and surge's, and the peak storm surge are NHC's own files of that advisory, as sent,
but that the surge's, a bare 2.3 MB KML, is kept here zipped. NHC keeps no copy of its list of
storms, so nhc.json is that advisory's figures set out as the list sets
them out, its times moved to the demo's day: issued at 03:00 UTC, as it
was, two hours before the demo's clock starts (nhc_answer). Where Milton
had been (nhc_past.kml) is cut from the best track NHC keeps now, its
positions up to 00:00 UTC that day as NHC sets them out, without the
later ones, the wind's outlines or the pictures; they are NHC's after
the season, not the working ones of that night, which it does not keep.
Nothing was active on the demo's own day in 2026.

The typhoon and the cyclone (sources/jtwc.py) are the Joint Typhoon
Warning Center's of 09:00 UTC on 2026-10-28, from the Internet Archive's
copies: Super Typhoon In-fa east of the Marianas, warning 20, and
Tropical Cyclone Arnab on India's coast, its final warning. The feed
and each storm's data file are as sent, but for the data files' dates,
the warning's two and those of where the storm had been, moved to the
demo's day (jtwc_answer); each storm's satellite fix bulletin is that
hour's too, its hours moved the same way and the analyst's name left
off; each overlay is JTWC's
with its pictures left out, 450 KB otherwise.
"""

import calendar
import gzip
import json
import logging
import math
import random
import re
import time
from pathlib import Path

from .fetch import FetchError

log = logging.getLogger("sitrep.demo")

DIR = Path(__file__).resolve().parent / "data" / "demo"
SAVED_AT = 1794114057.0        # USGS's "generated" stamp on the saved feed
STATION = (41.5868, -93.6250)  # Des Moines: puts the Iowa flood warnings near
HOME = "Des Moines, IA"        # the saved day's own place: the tests and the guide's figures
# Where the demo stands, a town picked at random at each start (Scott,
# 2026-12-12: "a random list of towns to use as dummy placements"), so a
# demo shows the rings, distances and tiers from somewhere new each time
# and never from a real station. The saved feeds are the same day's
# wherever it stands: the alerts, clouds and temperature cover the
# country, the road conditions only the Midwest, and the made-up radio
# keeps its own names. --demo-town names one instead, Des Moines too.
TOWNS = {
    "Pine City, MN": (45.8261, -92.9685),
    "Sierra Vista, AZ": (31.5455, -110.2773),
    "Montezuma, IA": (41.5856, -92.5277),
    "St. Cloud, MN": (45.5579, -94.1632),
    "Austin, MN": (43.6666, -92.9746),
    "Owatonna, MN": (44.0839, -93.2260),
    "Lake Panasoffkee, FL": (28.7556, -82.0948),
    "Virginia Beach, VA": (36.8529, -75.9780),
    "Corpus Christi, TX": (27.8006, -97.3964),
    "Orlando, FL": (28.5384, -81.3789),
    "North Chicago, IL": (42.3256, -87.8412),
    "Philadelphia, PA": (39.9526, -75.1652),
    "New York, NY": (40.7128, -74.0060),
}


def town(name=None, rng=random):
    """The demo's place: (name, (lat, lon)), the town named (any case, Des
    Moines too) or one of TOWNS at random. ValueError for one not known."""
    if name is None:
        name = rng.choice(sorted(TOWNS))
    known = dict(TOWNS, **{HOME: STATION})
    match = next((k for k in known if k.lower() == name.strip().lower()), None)
    if match is None:
        raise ValueError("no demo town %r; the towns are %s, and %s" % (name, "; ".join(sorted(TOWNS)), HOME))
    return match, known[match]
FILES = [
    ("earthquake.usgs.gov", "usgs.json"),
    # The tsunami warning centers' feeds (sources/tsunami.py), saved on
    # 2026-12-18, an Information Statement in each, with only their dates
    # moved back to the demo's day.
    ("PAAQAtom.xml", "ntwc.xml"),
    ("PHEBAtom.xml", "ptwc.xml"),
    ("api.weather.gov/alerts", "nws.json"),
    ("planetary-k-index", "kp.json"),
    ("products/alerts.json", "swpc_alerts.json"),
    ("eonet.gsfc.nasa.gov", "eonet.json"),
    ("gdacs.org", "gdacs.xml"),
    ("hans-public", "volcano.json"),
    ("volcano.si.edu", "gvp.xml"),
    # The National Ice Center's snow and ice (snowice.py): the newest day
    # there was when the rest were saved, Nov 7's, fetched from NSIDC on
    # 2026-12-09 with the year's listing cut to its last week. The file
    # before the listing: the listing's address is in the file's.
    ("_24km_v1.3.asc.gz", "ims2026311_00UTC_24km_v1.3.asc.gz"),
    ("G02156/24km/", "ims_listing.html"),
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


# Made-up NOAA Weather Radio alerts, as SongBird's /api/alerts would show
# them: the weekly test from before the demo starts, and a severe
# thunderstorm warning for Polk and Dallas counties three minutes in. Both
# invented; the counties are real so they land beside the station.
NOAA = [
    (-5, "RWT", "Required Weekly Test", "test", ["019153"], 30),
    (3, "SVR", "Severe Thunderstorm Warning", "warning", ["019153", "019049"], 45),
]
SONGBIRD_URL = "http://demo-songbird"
WATCH_URL = "http://demo-songbird-watch"   # a second SongBird, keeping the NOAA watch


def songbird_alerts(now, started=SAVED_AT):
    """What the demo's SongBird has heard by now: SongBird's own reply shape."""
    alerts = []
    for minutes, event, name, category, codes, valid in NOAA:
        t = started + minutes * 60
        if t > now:
            continue
        raw = "ZCZC-WXR-%s-%s+00%02d-DEMO-KDMX/NWS-" % (event, "-".join(codes), valid)
        alerts.append({
            "raw": raw, "originator": "WXR", "event": event, "event_name": name, "category": category,
            "locations": [{"code": c, "part": "", "fips": c[1:], "state_fips": c[1:3],
                           "county_fips": c[3:], "whole_state": False} for c in codes],
            "issued": t, "expires": t + valid * 60, "station": "KDMX/NWS", "freq_hz": 162_550_000,
            "times_heard": 1, "active": t + valid * 60 > now, "at": t})
    return json.dumps({"ok": True, "alerts": alerts[::-1],
                       "watch": {"on": True, "state": "listening", "freq_mhz": 162.55}}).encode()


def songbird_scope(now):
    """The demo's SongBird listening to 7.107 MHz upper sideband, the demo's
    GhostNet frequency: SongBird's /api/scope, made up. The channel fades
    slowly between about 0 and 16 dB above the noise, as a path does."""
    snr = 8 + 5 * math.sin(now / 47.0) + 3 * math.sin(now / 7.3)
    floor = -60.0
    signal = floor + 10 * math.log10(2400 / 585.9375) + snr
    return json.dumps({"ok": True, "mode": "usb", "tuned_hz": 7107000, "bin_hz": 585.9375,
                       "noise_floor_db": floor, "signal_db": round(signal, 1), "peak": 0.31,
                       "gains": {"lna_db": 24, "vga_db": 20}, "load": 0.12, "dropped_blocks": 0,
                       "squelch_open": True, "at": now}).encode()


def watch_scope(now):
    """The demo's second SongBird on its standing NOAA watch, 162.475 MHz NFM,
    a steady local transmitter some 13 dB over the noise: SongBird's
    /api/scope for the watch, made up."""
    snr = 13 + 0.8 * math.sin(now / 13.0)
    floor = -72.0
    signal = floor + 10 * math.log10(16000 / 58.59375) + snr
    return json.dumps({"ok": True, "watch": True, "mode": "nfm", "tuned_hz": 162475000, "bin_hz": 58.59375,
                       "noise_floor_db": floor, "signal_db": round(signal, 1), "peak": 0.08,
                       "gains": {"lna_db": None, "vga_db": None}, "load": 0.14, "dropped_blocks": 0,
                       "squelch_open": True, "at": now}).encode()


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


# The made-up site, as TowerWitch's RadioReference site export would name
# it (sitrep/sites.py): its control channel and an alternate, the three
# voice channels the made-up dongles follow, and one they never reach.
P25_SITES = {(1, 7): {"rfss": 1, "site": 7, "name": "Demo Tower", "county": "Demo", "lat": 41.6,
                      "lon": -93.3, "range_mi": 20.0,
                      "freqs": [(851.0125, True), (851.2625, False), (851.5125, False), (852.0375, False),
                                (852.2875, False), (852.5125, True)]}}


# The made-up dongles' windows, as OP25's config would give them: sdr1's
# takes in the control channel and its two voice channels, sdr0's its one,
# and neither reaches 852.2875 or the alternate control channel.
P25_DEVICES = [{"name": "sdr1", "frequency": 851262500, "rate": 1000000},
               {"name": "sdr0", "frequency": 852050000, "rate": 300000}]


def p25_update(now, started=SAVED_AT):
    s = int(now - started)
    # A channel carrying nothing has no talkgroup and no MER, as OP25
    # reports an idle one.
    idle = {"tgid": None, "tag": "", "system": "Demo P25", "srcaddr": 0, "srctag": "", "encrypted": 0,
            "emergency": 0, "mer": None}
    chans = {"0": dict(idle, name="A2", freq=851262500, device="sdr1"),
             "1": dict(idle, name="A3", freq=851512500, device="sdr1"),
             "2": dict(idle, name="B1", freq=852037500, device="sdr0")}
    voice = round(21 + 3 * math.sin(now / 11.0), 1)
    if s % 90 < 25:
        chans["0"].update({"tgid": 1001, "tag": "Demo Co Fire Disp", "srcaddr": 7001234, "mer": voice})
    if s % 60 < 30:
        chans["1"].update({"tgid": 2001, "tag": "Demo Sheriff Main", "srcaddr": 7005555, "encrypted": 1,
                           "mer": voice})
    if 120 <= s < 150:
        chans["2"].update({"tgid": 1005, "tag": "Demo Fire Ops 2", "srcaddr": 7004521, "srctag": "E-12",
                           "emergency": 1, "mer": round(17 + 2 * math.sin(now / 5.0), 1)})
    chans["9"] = {"name": "control", "freq": 851012500, "tgid": None, "tag": "Control Channel",
                  "system": "Demo P25", "srcaddr": 0, "encrypted": 0, "emergency": 0, "error": -640,
                  "device": "sdr1", "mer": round(26 + 2.5 * math.sin(now / 23.0), 1)}
    upd = {"json_type": "channel_update", "channels": list(chans)}
    upd.update(chans)
    trunk = {"system": "Demo P25", "rfid": 1, "stid": 7, "nac": 0x293, "rxchan": 851012500,
             "top_line": "P25  System 0ABC  Site 1.7  NAC 293  CC 851.012500  tsbks %d" % (s * 40)}
    return [{"json_type": "trunk_update", "0": trunk}, upd]


# Two made-up stations' news feeds, so the demo shows the news line. Each
# headline is (minutes before now, title); a feed keeps its breaking news,
# so the game and the cookies are left out, as a real station's would be.
NEWS_URL = "http://demo-news/"
NEWS = {
    "kx7": ("KX 7 News", [
        (4, "Hwy 65 closed at Mitchellville after a semi rollover"),
        (25, "Lady Cyclones win in overtime"),
        (50, "Crews restore power to most of Ankeny after an outage"),
        (130, "12 days of cookies: snickerdoodles"),
        (900, "Barn fire near Colfax, no one hurt"),
        # The other station's story too, a few minutes after it: one
        # headline on the display, naming both (sitrep/stories.py).
        (9, "Missing Altoona teenager found safe"),
    ]),
    "wire": ("Central Iowa Radio", [
        (12, "Missing Altoona teen found safe"),
        (70, "Polk County budget hearing set for Thursday"),
        (190, "Two injured in a crash on I-35 near Ames"),
    ]),
}


def news_feed(name, now):
    """A made-up station's RSS, its items dated back from now."""
    from email.utils import formatdate
    from xml.sax.saxutils import escape
    _, items = NEWS[name]
    body = "".join("<item><title>%s</title><guid>demo-%s-%d</guid><pubDate>%s</pubDate>"
                   "<link>https://example.org/%s/%d</link></item>"
                   % (escape(t), name, i, formatdate(now - m * 60, usegmt=True), name, i)
                   for i, (m, t) in enumerate(items))
    return ("<rss><channel>%s</channel></rss>" % body).encode()


def news_feeds(defaults):
    """The made-up stations as [[feeds]], over the config's defaults."""
    return [dict(defaults, name=name, label=label, url=NEWS_URL + name + ".rss", kind="news",
                 tier="local", breaking=True, max_age_hours=12)
            for name, (label, _) in NEWS.items()]


def demo_incidents():
    return [{"type": "Road closed", "what": "Tree down across both lanes", "how": "witnessed",
             "place": "Demo Rd at 3rd Ave", "lat": 41.61, "lon": -93.55, "severity": 2,
             "seen": SAVED_AT - 1500}]


NHC_ISSUED = 1728356400.0       # Milton's advisory 12, 2024-10-08 03:00 UTC
# It reads as issued on the hour, two hours before the hour the demo starts in.
NHC_SHIFT = (SAVED_AT // 3600 - 2) * 3600 - NHC_ISSUED
NHC = [("_TRACK.kmz", "nhc_track.kmz"), ("_CONE.kmz", "nhc_cone.kmz"), ("_initialradii_012adv.kmz", "nhc_wind.kmz"),
       ("_WW.kmz", "nhc_warn.kmz"), ("_forecastradii_012adv.kmz", "nhc_radii.kmz"), ("_WatchWarningSS_012adv.kml", "nhc_surge_warn.kml"),
       ("_PeakStormSurge_012adv.kml", "nhc_surge.kmz")]


# The flooding map's tiles (surgemap.py): Milton's, advisory 12, cut
# from NHC's archived GeoTIFF for Tampa Bay to Fort Myers at the zooms
# the page asks for (tools/surgemapdemo.py), each named z_x_y.png. A
# tile there is none of is clear, as NOAA's is over open water.
SURGEMAP = DIR / "surgemap"
SURGEMAP_ZOOM = 11          # the deepest the saved tiles go
_R = 6378137.0


def clear_png():
    """A 256 by 256 picture of nothing, as PNG."""
    import struct
    import zlib

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = (b"\x00" + b"\x00" * 256 * 4) * 256
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 256, 256, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def surgemap_answer(url):
    """NOAA's map service as the demo has it: its list of layers, and
    the picture of a tile's box."""
    if "/export?" not in url:
        return (DIR / "surgemap_layers.json").read_bytes()
    try:
        w, s, e, n = (float(v) for v in url.split("bbox=")[1].split("&")[0].split(","))
        z = int(round(math.log2(2 * math.pi * _R / (e - w))))
        span = 2 * math.pi * _R / 2 ** z
        name = "%d_%d_%d.png" % (z, int(round((w + math.pi * _R) / span)), int(round((math.pi * _R - n) / span)))
    except (IndexError, ValueError, ZeroDivisionError):
        raise FetchError("HTTP 400 from %s" % url) from None
    tile = SURGEMAP / name
    return tile.read_bytes() if tile.is_file() else clear_png()


JTWC_ISSUED = 1793178000.0      # In-fa's warning 20 and Arnab's 10, 2026-10-28 09:00 UTC
JTWC_SHIFT = (SAVED_AT // 3600 - 2) * 3600 - JTWC_ISSUED


def jtwc_answer(url):
    """The Joint Typhoon Warning Center's feed of 2026-10-28 as sent, or
    one of its two storms' files (sources/jtwc.py): a data file with its
    dates moved to the demo's day, the warning's two and its past
    positions', which is all of its dates that are read, a satellite
    fix bulletin with its hours moved too, or an overlay, JTWC's with its pictures left out."""
    name = url.rsplit("/", 1)[-1]
    if name == "jtwc.rss":
        return (DIR / "jtwc.rss").read_bytes()
    if not re.match(r"^(wp3026|io0226)(\.tcw|\.kmz|fix\.txt)$", name):
        raise FetchError("the demo has no saved copy of %s" % url)
    body = (DIR / ("jtwc_" + name)).read_bytes()
    if name.endswith(".kmz"):
        return body

    def stamp(t, form):
        return time.strftime(form, time.gmtime(calendar.timegm(time.strptime(t, form)) + JTWC_SHIFT))
    if name.endswith("fix.txt"):
        # A fix bulletin's days and hours, of October 2026, moved the same way.
        text = body.decode("ascii", "replace")
        text = re.sub(r"\b(\d\d)/(\d{4})Z", lambda m: "%s/%sZ" % tuple(
            stamp("202610" + m[1] + m[2], "%Y%m%d%H%M")[i:j] for i, j in ((6, 8), (8, 12))), text)
        text = re.sub(r"^(\w+ \w+ )(\d{6})", lambda m: m[1] + stamp("202610" + m[2], "%Y%m%d%H%M")[6:], text)
        return text.encode("ascii", "replace")
    text = body.decode("ascii", "replace")
    at = re.search(r"^(\d{10})(?= +\d\d[A-Z] )", text, re.M)[1]
    text = text.replace(at, stamp(at, "%Y%m%d%H"), 1)
    day = re.match(r"(WT[A-Z]{2}\d\d [A-Z]{4} )(\d{6})", text)
    issued = stamp(at[:6] + day[2], "%Y%m%d%H%M")
    text = day[1] + issued[6:] + text[day.end():]
    # Where the storm has been, under "//": each line's hour, after the
    # storm's number, moved the same way.
    head, mark, past = text.partition("\n//")
    past = re.sub(r"^(\d\d)(\d{8})(?= )", lambda m: m[1] + stamp("20" + m[2], "%Y%m%d%H")[2:], past, flags=re.M)
    return (head + mark + past).encode("ascii", "replace")


def nhc_answer(url):
    """The Hurricane Center's list, its times moved to the demo's day, or
    one of the storm's seven files as sent (the surge's zipped here, 2 MB
    as NHC sends it): a forecast point's time is
    counted from the list's (sources/nhc.py), so the files need no change.
    The eighth, its past track, is cut from NHC's and its hours moved
    with the list's."""
    for needle, name in NHC:
        if url.endswith(needle):
            return (DIR / name).read_bytes()
    shift = NHC_SHIFT
    if url.endswith("_best_track.kmz"):
        # Where Milton had been: each position's hour moved to the demo's day.
        def hour(m):
            t = calendar.timegm(time.strptime(m[1], "%Y%m%d%H")) + shift
            return "<atcfdtg>%s</atcfdtg>" % time.strftime("%Y%m%d%H", time.gmtime(t))
        text = (DIR / "nhc_past.kml").read_text(encoding="utf-8")
        return re.sub(r"<atcfdtg>(\d{10})</atcfdtg>", hour, text).encode("utf-8")

    def moved(v):
        if isinstance(v, dict):
            return {k: moved(x) for k, x in v.items()}
        if isinstance(v, list):
            return [moved(x) for x in v]
        if isinstance(v, str) and len(v) == 24 and v.endswith("Z") and v[10] == "T":
            t = calendar.timegm(time.strptime(v[:19], "%Y-%m-%dT%H:%M:%S")) + shift
            return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
        return v
    return json.dumps(moved(json.loads((DIR / "nhc.json").read_text(encoding="utf-8")))).encode()


ROADS_SAVED_AT = 1797048610.0   # when the saved road conditions were fetched
ROADS = [("511_IA_Road_Conditions_View", "roads_iowa.json.gz"),
         ("Midwest_Winter_Road_Conditions_View", "roads_midwest.json.gz")]


def roads_page(url):
    """A saved page of road conditions, its report times moved back to the
    demo's day, as long before SAVED_AT as they were before ROADS_SAVED_AT."""
    name = next(n for needle, n in ROADS if needle in url)
    doc = json.loads(gzip.decompress((DIR / name).read_bytes()))
    shift = (ROADS_SAVED_AT - SAVED_AT) * 1000
    for f in doc["features"]:
        p = f.get("properties") or {}
        for k in ("REPORT_UPDATED", "CARS_MSG_UPDATE_DATE"):
            if isinstance(p.get(k), (int, float)):
                p[k] = p[k] - shift
    return json.dumps(doc).encode()


def overlay_answer(url, now):
    """nowCOAST's and the NWS's answers for the clouds and temperature,
    and Environment Canada's grids for the temperature beyond the US and
    the wind, from the saved ones (2026-12-13), timed to the demo's clock:
    the clouds made in the last five minutes, the forecast hours the next
    three, a grid for whatever hour is asked."""
    if "GetCoverage" in url:
        for coverage, name in (("AirTemp_2m", "canada"), ("WindSpeed_10m", "wind-speed"),
                               ("WindDir_10m", "wind-dir")):
            if coverage in url:
                return gzip.decompress((DIR / ("%s.tif.gz" % name)).read_bytes())
        raise FetchError("the demo has no saved grid for %s" % url)
    if "GetCapabilities" in url:
        when = time.strftime("%Y-%m-%dT%H:%M:00Z", time.gmtime((now // 300) * 300 - 120))
        return ('<WMS_Capabilities><Layer><Name>goes_longwave_imagery</Name><Dimension name="time" '
                'default="%s" units="ISO8601">%s</Dimension></Layer></WMS_Capabilities>'
                % (when, when)).encode()
    if "GetMap" in url:
        return (DIR / "clouds.jpg").read_bytes()
    if "/query?" in url:
        hour = (now // 3600) * 3600
        return json.dumps({"features": [
            {"attributes": {"name": "demo", "idp_validtime": int((hour + 3600 * k) * 1000),
                            "idp_issueddate": int((hour - 3600) * 1000)}} for k in (1, 2, 3)]}).encode()
    return (DIR / "temperature.png").read_bytes()


def make_getter(clock):
    def get(url, headers=None, **_):
        if url.startswith(GHOST_URL):
            return ghost_heard(clock())
        if url.startswith(WATCH_URL + "/api/scope"):
            return watch_scope(clock())
        if url.startswith(SONGBIRD_URL + "/api/scope"):
            return songbird_scope(clock())
        if url.startswith(SONGBIRD_URL):
            return songbird_alerts(clock())
        if url.startswith(NEWS_URL):
            return news_feed(url[len(NEWS_URL):].split(".")[0], clock())
        if any(needle in url for needle, _ in ROADS):
            return roads_page(url)
        if "/geoserver/satellite/" in url or "/NDFD/NDFD_temp/" in url or "geo.weather.gc.ca" in url:
            return overlay_answer(url, clock())
        return getter(url, headers)
    return get


def getter(url, headers=None, **_):
    if "/NHC_tropical_weather/MapServer" in url:
        return surgemap_answer(url)
    if "nhc.noaa.gov" in url:
        return nhc_answer(url)
    if "metoc.navy.mil/jtwc/" in url:
        return jtwc_answer(url)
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
