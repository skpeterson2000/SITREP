#!/usr/bin/env python3
"""SITREP: a rolling map and list of what is happening, Local, Regional,
National and Global, with the unit's radio beside it (GhostNet, NOAA
Weather Radio and a station through SongBird, P25 through OP25).

    ./sitrep.py                 fetch the live feeds and serve the display
    ./sitrep.py --demo          saved feeds and a made-up radio, no network
    ./sitrep.py --demo=web      saved feeds only: a unit with no radio
    ./sitrep.py --demo --demo-town "Austin, MN"
                                the demo stands at that town, not one at random
    ./sitrep.py --config FILE   settings from FILE instead of sitrep.toml
    ./sitrep.py --port N        serve on N instead of [server] port (8095)
    ./sitrep.py --receive-only  never transmit, whatever sitrep.toml says
    ./sitrep.py --verbose       debug lines in the log
    ./sitrep.py --open          and open it in this machine's browser (the
                                Windows launcher's way); a SITREP already
                                running on the port is opened instead
    ./sitrep.py --install       start SITREP with this user's services, at boot
                                where the desktop logs in by itself (with the
                                --config and --port given); --uninstall stops it

Saving in the Settings dialog starts the same process again (os.execv at
the foot of main), so a service manager sees nothing stop. Windows has no
exec, so there the new process is started and waited for.
"""

import argparse
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path

from sitrep import (busy, catalog, config, demo, desktop, dongles, follow, ghostmaps, incidents, listen, names, op25, overlays, playlog, position, quakes, radar,
                    songbirds, receiver, relay, report, roads, server, settings, sites, snowice, stories, surgemap, talkgroups, update, voice)
from sitrep.events import Store

HERE = Path(__file__).resolve().parent


def main(argv=None):
    ap = argparse.ArgumentParser(description="local, regional, national and global events, and the radio")
    ap.add_argument("--config", default=HERE / "sitrep.toml", type=Path)
    ap.add_argument("--demo", nargs="?", const="radio", choices=["radio", "web"],
                    help="saved feeds, no network; --demo=web leaves out the made-up radio")
    ap.add_argument("--demo-town", metavar="TOWN",
                    help="where the demo stands, e.g. \"Austin, MN\" (default: one of its towns at random)")
    ap.add_argument("--port", type=int, help="web port (default 8095)")
    ap.add_argument("--receive-only", action="store_true",
                    help="never transmit, whatever sitrep.toml says")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--open", action="store_true", help="open the display in this machine's browser")
    ap.add_argument("--install", action="store_true",
                    help="run SITREP as a service of this user (systemd), with the --config and --port given")
    ap.add_argument("--uninstall", action="store_true", help="stop and remove that service")
    args = ap.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("sitrep")

    try:
        cfg = config.load(args.config)
    except (ValueError, OSError) as e:
        log.error("cannot use %s: %s", args.config, e)
        return 2
    if args.install or args.uninstall:
        if args.demo:
            log.error("--install is for the live display, not the demo")
            return 2
        from sitrep import install
        if args.uninstall:
            code, lines = install.uninstall()
        else:
            code, lines = install.install(args.port or int(cfg["server"]["port"]), config=args.config.resolve(),
                                          port_given=args.port)
        print("\n".join(lines))
        return code
    if args.open:
        # Double-clicked again while it runs: the page, not "address in use".
        url = desktop.local_url(cfg["server"]["host"], args.port or int(cfg["server"]["port"]))
        if desktop.answering(url):
            log.info("SITREP is already running at %s: opening it", url)
            desktop.open_page(url).join(15)
            return 0
    if args.demo_town and not args.demo:
        log.error("--demo-town is for the demo: give --demo too")
        return 2
    station = config.station(cfg)
    getter = clock = None
    if args.demo:
        # The demo stands at a town of its own, never at the station the
        # settings name, so no real position is ever on a demo's screen.
        try:
            where, station = demo.town(args.demo_town)
        except ValueError as e:
            log.error("%s", e)
            return 2
        cfg["station"]["name"] = where
        cfg["feeds"] = demo.news_feeds(config.FEED_DEFAULTS)
        clock = demo.Clock()
        getter = demo.make_getter(clock)
        if args.demo == "radio":
            cfg["sources"]["ghost"].update(enabled=True, url=demo.GHOST_URL, interval=60)
            cfg["sources"]["songbird"].update(enabled=True, url=demo.SONGBIRD_URL, interval=60, meter=True)
        log.info("demo: saved feeds from 2026-11-08, no network, standing at %s", where)
    if station is None:
        log.warning("no station position in %s: everything shows as Global", args.config)

    d = cfg["display"]
    store = Store(station=station, local_km=d["local_km"], regional_km=d["regional_km"],
                  national_km=d["national_km"],
                  max_age_hours=d["max_age_hours"], new_seconds=60 * d["new_minutes"],
                  places=cfg["places"])
    # Where the unit is now, when TowerWitch says (sitrep/position.py). The
    # demo stands at its own town and hears nobody.
    where_now = None
    if cfg["position"]["towerwitch"] and not args.demo:
        where_now = position.Follower(store, station, port=cfg["position"]["port"],
                                      sender=cfg["position"]["from"]).start()
    if cfg["places"]:
        log.info("following %d place(s) besides the station: %s", len(cfg["places"]),
                 "; ".join(p["name"] for p in cfg["places"]))
    state = Path(cfg["server"]["state_dir"] or HERE / "state")
    try:
        # The demo can transmit to nothing, so it shows the Report button
        # unless --receive-only asks to see a listening post instead.
        rx_only = args.receive_only or (bool(cfg["station"]["receive_only"]) and not args.demo)
        reporter = report.Reporter(cfg["report"], cfg["sources"]["ghost"]["url"], state,
                                   clock=clock, receive_only=rx_only)
    except ValueError as e:
        log.error("cannot use %s: %s", args.config, e)
        return 2
    if rx_only:
        log.info("receive-only: this unit never transmits%s",
                 "" if not cfg["report"]["enabled"] else " (report.enabled is ignored)")
    elif args.demo:
        # The demo's GHOST is a stand-in: the dialog can be tried, nothing
        # reaches JS8Call, and no report log is written.
        reporter.enabled = True
        reporter.state_dir = None
        reporter.poster = demo.ghost_send
        reporter.groups = ["@GHOSTNET", "@GNUSAIA"]     # the demo station is in Iowa
        log.info("demo: reporting goes to a stand-in for GHOST; nothing is transmitted")
    elif reporter.enabled:
        log.info("reporting on: a person presses send, from %s only, via %s",
                 ", ".join(sorted(reporter.allow_from)), reporter.send_url)
    # The FLASH relay is a stub: it watches what GhostNet hears and records
    # what it would relay. It cannot send (sitrep/relay.py).
    flash = relay.Relay()
    watchers = {"ghost": lambda evs, now: flash.observe(
        evs, now, own_sent=[x["text"] for x in reporter.sent])}
    ls = cfg["listen"]
    if ls.get("enabled") and not args.demo and (
            not isinstance(ls.get("freq_mhz"), (int, float)) or not ls["freq_mhz"] > 0
            or ls.get("mode") not in receiver.WIDTH_HZ):
        log.error("cannot use %s: [listen] needs freq_mhz and a mode SongBird has (%s)",
                  args.config, ", ".join(sorted(receiver.WIDTH_HZ)))
        return 2
    if ls.get("enabled") and not args.demo:
        try:
            listen.squelch_value(ls.get("squelch"))
        except listen.Invalid as e:
            log.error("cannot use %s: [listen] squelch: %s", args.config, e)
            return 2
    # Which SongBird "auto" means (sitrep/songbirds.py): by default one already
    # running on this network, heard greeting on udp/12348, so the dongle
    # and the work are on the machine that receives and this one serves.
    # It listens whichever is chosen, so Settings can name the SongBirds heard.
    rn, rv = cfg["songbird"], cfg["sources"]["songbird"]
    finder = None if args.demo else songbirds.Finder(rn["machine"], clock=clock).start()
    use = finder if rn["from"] == "network" else None
    try:
        sources = catalog.build(cfg, store, getter=getter, clock=clock, watchers=watchers, finder=use)
    except ValueError as e:
        log.error("cannot use %s: %s", args.config, e)
        return 2
    # P25: OP25's web terminal on this network, or in the radio demo a
    # made-up site with talk groups and dongles of its own.
    p = cfg["sources"]["op25"]
    watch = None
    if args.demo == "radio":
        p["meter"] = True
    if args.demo == "radio" or (p["enabled"] and not args.demo):
        ts = cfg["talkgroup_sources"]
        if args.demo == "radio":
            tgdir = talkgroups.Directory(manual=demo.P25_TALKGROUPS)
        else:
            tgdir = talkgroups.Directory(op25_apps=ts["op25_apps"], towerwitch=ts["towerwitch"],
                                        system=ts["system"], manual=cfg["talkgroups"],
                                        station=station)
        named = (sites.Sites(table=demo.P25_SITES) if args.demo == "radio"
                 else sites.Sites(ts["towerwitch_sites"]))
        mon = op25.Monitor(p["url"], store, interval=p["interval"], window_min=p["window_minutes"],
                           clock=clock, directory=tgdir, sites=named,
                           apps="" if args.demo == "radio" else ts["op25_apps"],
                           devices=demo.P25_DEVICES if args.demo == "radio" else None,
                           used_path=None if args.demo else state / "p25-frequencies.json")
        if args.demo == "radio":
            mon.getter = lambda url: demo.p25_update(clock())
            mon.url = "demo P25 (made up)"
        sources.append(mon)
        # Busy days (sitrep/busy.py): each talk group's calls against its
        # usual for the hour, from OP25's recordings, with the day's
        # history fetched only once OP25 has been quiet for QUIET_S.
        if p["history"] and p["switchboard"] and not args.demo:
            watch = mon.busy = busy.Busy(p["history"], p["switchboard"], state / "p25-history.json",
                                         directory=tgdir, clock=clock, ratio=p["busy_ratio"],
                                         min_calls=p["busy_calls"],
                                         quiet=lambda now: mon.last_call is None or now - mon.last_call >= busy.QUIET_S)
            log.info("P25 busy days: watching Switchboard's calls against %s", p["history"])
    for s in sources:
        s.start()
        log.info("%s every %ds: %s", s.name, s.interval,
                 "the SongBird heard on the network" if callable(s.url) else s.url)
    if watch is not None:
        watch.start()
    # A copy of every map in S2's GhostMaps (sitrep/ghostmaps.py), kept on
    # this unit and never shown. The demo fetches nothing.
    sm = cfg["sources"]["s2_maps"]
    if sm["enabled"] and not args.demo:
        folder = Path(str(sm["folder"])).expanduser() if sm["folder"] else state / "ghostmaps"
        ghostmaps.Backup(folder, sm["interval"]).start()
        log.info("GhostMaps backup every %ds into %s", max(3600, int(sm["interval"])), folder)

    book = incidents.Incidents(None if args.demo else state / "incidents.json", store, clock=clock,
                               seed=demo.demo_incidents() if args.demo else ())

    host = cfg["server"]["host"]
    port = args.port or int(cfg["server"]["port"])
    # The Settings dialog writes sitrep.toml (or --config), and SITREP then
    # starts again to take it up. The demo writes nothing.
    editor = None if args.demo else settings.Editor(args.config, HERE / "sitrep.example.toml")
    # A station to listen to, recorded from SongBird into a rolling buffer on
    # this unit (sitrep/listen.py). Never in the demo, which fetches nothing.
    # (Not `station`, which is the unit's position, given to the Store and
    # the talk group directory above.)
    listening = None
    # Last stopped by the kiosk's Exit, which stopped SongBird's unit with it:
    # that unit is started again, so opening SITREP brings back what Exit
    # switched off (the NOAA watch, which SongBird keeps with no display).
    exit_note = state / "stopped-at-exit.json"
    if not args.demo:
        for unit, ok, said in listen.start_after_exit(exit_note):
            if ok:
                log.info("exit: started %s again, stopped when Exit was last pressed", unit)
            else:
                log.warning("exit: could not start %s again: %s", unit, said)
    if ls.get("enabled") and not args.demo:
        # SITREP starts a SongBird only on this unit: [listen] service is
        # used with from = "unit", or an address written out, never for
        # one found on the network.
        own = rn["from"] == "unit" or str(ls["url"]).strip() != songbirds.AUTO
        listening = listen.Station(songbirds.address(ls["url"], rn["from"], use), ls["freq_mhz"], ls["mode"],
                                 volume=ls["volume"], buffer_s=ls["buffer_s"],
                                 folder=listen.buffer_dir(ls.get("folder"), port),
                                 squelch=ls.get("squelch"), service=ls.get("service") if own else "",
                                 on_demand=not own or None)
        listening.start()
    # The SongBird meters: the SongBird playing the station when there is one, and
    # [sources.songbird]'s when it is another (the NOAA watch on a dongle of
    # its own), a needle each; with what JS8Call has decoded, when GHOST is
    # on, beside [sources.songbird]'s. Asked only while a page shows them.
    gh = cfg["sources"]["ghost"]
    meters = []
    if rv.get("meter"):
        # As written: two "auto"s are the one SongBird [songbird] chooses.
        urls = [str(ls["url"]).strip()] if listening is not None else []
        if str(rv["url"]).strip().rstrip("/") not in [u.rstrip("/") for u in urls]:
            urls.append(str(rv["url"]).strip())
        if args.demo == "radio":
            urls.append(demo.WATCH_URL)     # the made-up NOAA watch, a second SongBird
        for url in urls:
            ghost = gh["url"] if gh["enabled"] and url == str(rv["url"]).strip() else None
            meters.append(receiver.Receiver(songbirds.address(url, rn["from"], use), ghost,
                                            getter=getter, clock=clock))
            log.info("receiver meter: SongBird %s%s",
                     "heard on the network" if url == songbirds.AUTO and use else "at " + songbirds.address(url, rn["from"], None),
                     ", JS8Call's decodes through GHOST" if ghost else "")
    # The monitor's voice: Piper on this unit, when [voice] names it and a model.
    vc, speaker = cfg["voice"], None
    if vc.get("piper") and vc.get("model"):
        speaker = voice.Voice(vc["piper"], vc["model"], alert=vc.get("alert_model") or None)
        why = speaker.problem()
        if why:
            log.warning("voice: %s: the monitor will not speak", why)
            speaker = None
        elif speaker.alert_problem():
            log.warning("voice: %s: the monitor reads its alerts aloud with %s instead",
                        speaker.alert_problem(), speaker.model.name)
        elif speaker.alert is not None:
            log.info("voice: the monitor reads its alerts aloud with %s, and the P25 audio's opening line with %s",
                     speaker.alert.name, speaker.model.name)
        else:
            log.info("voice: the monitor reads its alerts aloud with %s", speaker.model.name)
    # The dongle scheduler's calibration suggestions, on the P25 meters
    # (sitrep/dongles.py): the made-up one in the radio demo.
    calibrate = None
    if args.demo == "radio":
        calibrate = dongles.Dongles("demo", clock=clock, asker=dongles.Demo())
    elif p["enabled"] and p.get("meter") and p.get("dongles") and not args.demo:
        calibrate = dongles.Dongles(p["dongles"], clock=clock)
        log.info("calibration suggestions: from the dongle scheduler at %s", p["dongles"])
    # Whether main has a newer SITREP than this unit runs (sitrep/update.py),
    # asked of GitHub a few times a day; and Update now, for a display that
    # may change settings. The demo asks nothing.
    up = cfg["updates"]
    updater = None if args.demo else update.Updater(HERE, state, repo=up["repo"], branch=up["branch"],
                                                    interval_s=3600 * up["interval_hours"], check=up["check"]).start()
    if updater is not None and up["check"]:
        log.info("updates: asking GitHub about %s's %s every %g h; this unit runs %s", up["repo"], up["branch"],
                 up["interval_hours"], updater.inst["commit"][:7] or "a version it cannot name")
    httpd = server.SitrepServer((host, port), store, sources, cfg, clock=clock,
                                demo=bool(args.demo), reporter=reporter, relay=flash,
                                follows=follow.Book(None if args.demo else state / "followed.json", store),
                                storybook=stories.Book(None if args.demo else state / "stories.json"),
                                incidents=book, editor=editor, restart=editor is not None,
                                radar=None if args.demo else radar.Radar(),
                                # The demo's clouds and temperature are a saved copy.
                                overlays=overlays.Overlays(getter=getter if args.demo else None, clock=clock),
                                # NHC's flooding map, for a coast whose storm has one: the demo's
                                # tiles are cut from Milton's.
                                surgemap=surgemap.SurgeMap(store.flood_maps, getter=getter if args.demo else None,
                                                           clock=clock, max_zoom=demo.SURGEMAP_ZOOM if args.demo else 99),
                                # The demo's from a saved day, the rest from NSIDC.
                                snow=snowice.SnowIce(getter=getter if args.demo else None, clock=clock,
                                                     keep=None if args.demo else state / "snowice"),
                                # Road conditions for the Street map: the demo's are a saved copy.
                                roads=(roads.Roads(getter=getter if args.demo else None, clock=clock,
                                                   keep=None if args.demo else state / "roads")
                                       if cfg["map"]["roads"] else None),
                                receiver=meters, songbirds=finder, station=listening, voice=speaker, dongles=calibrate,
                                p25busy=watch, updater=updater, position=where_now,
                                names=names.Names(None if args.demo else state),
                                shaking=None if args.demo else quakes.Shaking(),
                                # What each display played of Switchboard's calls, kept a day a file.
                                playlog=(playlog.PlayLog(state / "p25-played", clock=clock)
                                         if cfg["sources"]["op25"]["switchboard"] and not args.demo else None))
    log.info("display at http://%s:%d/", "localhost" if host == "0.0.0.0" else host, port)
    if args.open:
        desktop.open_page(desktop.local_url(host, port))
    # The scanner page on its own port, for listeners on the network.
    scan = server.start_scanner(httpd, host, int(cfg["scanner"]["port"])) if not args.demo else None
    # Stopped by its service (systemctl stop), by launch.sh when its window
    # closes, or by a plain kill: SIGTERM, which by itself ends Python at
    # once and skips everything under "finally" below. Taken as Ctrl-C is,
    # so the requests being answered finish and the station's buffer is
    # cleared. A second one, if the first is slow to take, ends it at once.
    def stopped(signum, frame):
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        log.info("asked to stop: finishing up")
        raise KeyboardInterrupt
    try:
        signal.signal(signal.SIGTERM, stopped)
    except ValueError:
        pass                        # not the main thread (a test's): left as it was
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if scan is not None:
            scan.shutdown()
            scan.server_close()
        for s in sources:
            s.stop()
        if watch is not None:
            watch.stop()
        if updater is not None:
            updater.stop()
        httpd.server_close()        # waits for requests still being answered
        if listening is not None:
            listening.stop()
    if httpd.exit_requested:
        # The kiosk's Exit, pressed at the unit: the program and what it
        # runs here are shut down, not only its window. This unit's SongBird,
        # when SITREP uses it, is stopped whoever started it, and noted,
        # so the next start brings it back. Ending with 0 leaves SITREP's own service stopped
        # (Restart=on-failure) until it is opened again or the unit boots.
        for unit, ok, said in listen.stop_at_exit([] if args.demo else listen.exit_units(cfg), exit_note):
            if ok:
                log.info("exit: stopped %s", unit)
            else:
                log.warning("exit: could not stop %s: %s", unit, said)
        log.info("exit: SITREP is shut down")
        return 0
    if httpd.restart_requested:
        # The same program, arguments and process id, so a service manager
        # sees nothing stop. The new settings are read as at any start.
        # Why is said as it is: a save in Settings, or what an update did.
        why = httpd.restart_why or "settings saved"
        log.info("%s: starting again %s", why, "to take them up" if why == "settings saved" else "with it")
        logging.shutdown()
        argv = desktop.restart_argv(sys.argv[1:] if argv is None else list(argv))
        again = [sys.executable, str(HERE / "sitrep.py")] + argv
        if os.name == "nt":
            # Windows has no exec: os.execv there starts a new process and
            # ends this one, and sitrep.cmd's console takes that for SITREP
            # stopping. This one waits for the new one instead.
            return subprocess.call(again)
        os.execv(sys.executable, again)
    return 0


if __name__ == "__main__":
    sys.exit(main())
