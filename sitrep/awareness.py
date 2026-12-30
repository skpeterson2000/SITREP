"""What this unit can hear, and what would let it hear more.

The page changes with the sources a unit has. A unit with no radio input
working is "web-only": it shows the public feeds, says so on the bar, and
now and then offers one suggestion for hearing more. A unit with GhostNet,
P25 or NOAA Weather Radio through SongBird gets a Radio tab, and says when a radio source is down or hears only
encrypted traffic.

Suggestions are offered, never assigned: one at a time, each with the
reason it would help, dismissed with a press, and switched off with
display.hints = false. They come only from what is missing on this unit,
so a unit with everything set up shows none. A radio source to add (an
SDR for GhostNet, NOAA Weather Radio or P25) is suggested only to a
web-only unit: one already hearing a radio source has chosen what it
listens to, and an offer of more gear every 20 minutes is noise on its
screen (Scott, 2026-12-11, of the NOAA suggestion on the P25 kiosk:
"Useful suggestions are good, time wasters that fill the screen are a
boondoggle"). What is wrong is still said on every unit: a source down,
OP25 deaf or all encrypted, the internet unreachable, no position. A suggestion the Settings
dialog can act on names the part of it to open ("field"), so a display
that may change settings offers to set it there.
"""

RADIO = ("ghost", "op25", "songbird")
WORKING = ("live", "encrypted")


def picture(cfg, statuses, station):
    radio = [s for s in statuses if s["name"] in RADIO]
    web = [s for s in statuses if s["name"] not in RADIO]
    working = [s for s in radio if s["state"] in WORKING]
    mode = "radio" if working else "web-only"
    return {
        "mode": mode,
        "radio": [s["name"] for s in radio],
        "radio_working": [s["name"] for s in working],
        "web_working": sum(1 for s in web if s["state"] == "live"),
        "web": len(web),
        "hints": hints(cfg, statuses, station) if cfg["display"].get("hints", True) else [],
    }


def hints(cfg, statuses, station):
    by = {s["name"]: s for s in statuses}
    hearing = any(s["state"] in WORKING for s in statuses if s["name"] in RADIO)
    out = []

    def say(key, text, why, field=None):
        out.append({"id": key, "text": text, "why": why, "field": field})

    if station is None:
        say("station", "Set this station's position in sitrep.toml ([station] lat and lon).",
            "Until it is set, nothing can be Local, Regional or National, and everything shows as Global.",
            "station")
    if not cfg["feeds"]:
        say("feeds", "Add your county's emergency management or local news feed as a"
                     " [[feeds]] entry in sitrep.toml, with tier = \"local\".",
            "The public hazard feeds rarely carry road closures, shelters and outages;"
            " a local feed fills the Local tab.", "feeds")
    g = by.get("ghost")
    if g is None:
        if not hearing:
            say("ghost", "An RTL-SDR dongle and JS8Call, receive-only, with GHOST beside them,"
                         " let this unit hear GhostNet. No transmitter or license is needed to listen.",
                "GhostNet carries reports from people on the ground, which no web feed has.", "ghost")
    elif g["state"] in ("down", "stale"):
        say("ghost-down", "GhostNet is not coming through: %s." % (g.get("error") or "no answer"),
            "Check that GHOST and JS8Call are running and that JS8Call's API is switched on.",
            "ghost")
    r = by.get("songbird")
    if r is None:
        if not hearing:
            say("songbird", "An RTL-SDR dongle with SongBird keeping a watch on NOAA Weather Radio lets this"
                         " unit hear the National Weather Service's warnings over the air.",
                "A warning reaches this unit when the internet is down, which is when it matters most.",
                "songbird")
    elif r["state"] in ("down", "stale"):
        say("songbird-down", "NOAA Weather Radio alerts are not coming through: %s."
            % (r.get("error") or "no answer"),
            "Check that SongBird is running with --watch noaa and that this unit can reach it.",
            "songbird")
    p = by.get("op25")
    if p is None:
        if not hearing:
            say("op25", "If your area's public safety radio is P25, OP25 on a second Pi with an SDR"
                        " lets SITREP show which talkgroups are busy and any emergency button press.",
                "Dispatch activity shows trouble nearby before any web feed does. It shows activity"
                " only, never what was said.", "op25")
    elif p["state"] in ("down", "stale"):
        say("op25-down", "P25 is not coming through: %s." % (p.get("error") or "no answer"),
            "Check that OP25 is running with terminal_type http and that this unit can reach it.",
            "op25")
    elif p["state"] == "no-control":
        say("op25-nocontrol", p.get("note") or "OP25 is not decoding the control channel.",
            "Check the tuning error in OP25's own page first: an RTL dongle drifts, more when"
            " cold, and a few kHz off is enough to lose the control channel. Then the antenna,"
            " and whether the site is on the air.", "op25")
    elif p["state"] == "encrypted":
        say("op25-encrypted", p.get("note") or "Everything OP25 hears is encrypted.",
            "Unencrypted talkgroups (often fire, EMS, public works) are worth adding to OP25's"
            " list if your system has them.")
    if any(s["state"] == "down" for s in statuses if s["name"] not in RADIO):
        down = [s["label"] for s in statuses if s["name"] not in RADIO and s["state"] == "down"]
        say("web-down", "Not reaching: %s." % ", ".join(down),
            "Without the internet, GhostNet and NOAA alerts heard by radio and incidents entered"
            " by hand still work.")
    return out
