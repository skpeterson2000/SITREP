#!/usr/bin/env python3
"""SITREP command line.

  python sitrep.py --setup         download the KJV and WEB texts (once)
  python sitrep.py --now           collect the news and issue a SITREP
  python sitrep.py --show          print the latest Brief; --full for the Full report
  python sitrep.py --collect       collect and sort only
  python sitrep.py --issue         issue a SITREP from what is already collected
  python sitrep.py --serve         phone page on port 8080, collecting every hour
  python sitrep.py --status        what SITREP has, and how old it is
  python sitrep.py --geology       earthquake frequency and intensity against the record
  python sitrep.py --measures      economy, food and water, the heavens, weather, and the calendar
  python sitrep.py --sentinels     check the sentinels once (alerts if one fires)
  python sitrep.py --test-alert    sound every configured alert channel
  python sitrep.py --simulate      a FLASH SITREP from last year's largest Ring of Fire
                                   quake, marked SIMULATED, with a test alert

Add --digest to any of these to leave Claude out (keyword sorting, headlines
only). Without an ANTHROPIC_API_KEY that is what happens anyway.
"""

import argparse
import platform
import sqlite3
import sys

from sitrep import __version__, bible, claude, paths, render, store
from sitrep.logs import log, setup


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sitrep", description="SITREP: a watchman's situation report")
    ap.add_argument("--version", action="version", version="SITREP " + __version__)
    ap.add_argument("--debug", action="store_true", help="verbose logging")
    ap.add_argument("--setup", action="store_true", help="download the KJV and WEB texts")
    ap.add_argument("--collect", action="store_true", help="fetch and sort the news")
    ap.add_argument("--issue", action="store_true", help="issue a SITREP from collected news")
    ap.add_argument("--now", action="store_true", help="--collect then --issue")
    ap.add_argument("--show", action="store_true", help="print the latest SITREP as Markdown")
    ap.add_argument("--full", action="store_true", help="with --show: the Full report, not the Brief")
    ap.add_argument("--digest", action="store_true", help="do not use Claude")
    ap.add_argument("--status", action="store_true", help="report what SITREP has")
    ap.add_argument("--geology", action="store_true", help="earthquake frequency and intensity")
    ap.add_argument("--measures", action="store_true", help="the other measured domains and the calendar")
    ap.add_argument("--sentinels", action="store_true", help="check the sentinels once")
    ap.add_argument("--test-alert", action="store_true", help="sound every configured alert channel")
    ap.add_argument("--simulate", action="store_true", help="issue a SIMULATED FLASH SITREP")
    ap.add_argument("--quiet", action="store_true", help="with --simulate: no alert")
    ap.add_argument("--serve", action="store_true", help="serve the phone page")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--every", type=int, default=60, metavar="MIN", help="with --serve: collect every MIN minutes")
    ap.add_argument("--issue-every", type=float, default=12, metavar="HRS",
                    help="with --serve: issue a SITREP every HRS hours (0: only on request)")
    args = ap.parse_args(argv)
    setup(args.debug)
    log.debug("SITREP %s, Python %s on %s, state %s, argv %s", __version__, platform.python_version(),
              platform.platform(), paths.STATE, sys.argv[1:] if argv is None else argv)
    try:
        return run(ap, args)
    except KeyboardInterrupt:
        log.info("interrupted")
        return 130
    except sqlite3.Error as exc:
        print("database error:", exc)
        return 1
    except Exception:  # noqa: BLE001 - the last line of defence; logged with its traceback
        log.exception("SITREP stopped on an unexpected error")
        print("SITREP stopped on an unexpected error; details in", paths.STATE / "sitrep.log")
        return 1


def run(ap, args):
    use_claude = not args.digest

    if args.setup:
        reason = bible.fetch()
        if reason:
            print(reason)
            return 1
        print("KJV and WEB saved under", paths.STATE / "bible")
        return 0
    if args.status:
        return status()
    if args.geology:
        return show_geology()
    if args.measures:
        from sitrep import measures, seasons
        measures.refresh()
        seasons.refresh()
        sys.stdout.reconfigure(encoding="utf-8")
        print(render.measures_md(measures.snapshot(), full=True))
        s = seasons.snapshot()
        print(render.seasons_md(s) if s else "no calendar yet; it needs the network once")
        return 0
    if args.test_alert:
        from sitrep import alert
        results = alert.sound("SITREP TEST", "This is a test of the SITREP alert.", None)
        import time
        time.sleep(1)  # let the buzzer and speaker threads begin before reporting
        for ch, res in results.items():
            print("%-8s %s" % (ch, res))
        if not results:
            print("no alert channels configured ([alert] channels in settings.toml)")
        return 0
    if args.sentinels:
        from sitrep import sentinels
        fired = sentinels.check()
        print("%d sentinel event%s fired" % (len(fired), "" if len(fired) == 1 else "s"))
        for ev in fired:
            print(" ", ev["headline"], "-> FLASH SITREP", ev.get("flash"))
        return 0
    if args.simulate:
        from sitrep import flash
        record, reason = flash.simulate(sound=not args.quiet)
        if record is None:
            print("no simulation:", reason)
            return 1
        sys.stdout.reconfigure(encoding="utf-8")
        print(render.markdown(record))
        return 0
    if args.serve:
        from sitrep import server
        reason = server.serve(args.host, args.port, args.every, args.issue_every)
        if reason:
            print("cannot serve:", reason)
            return 1
        return 0

    from sitrep import pipeline
    if args.collect or args.now:
        print(pipeline.collect(use_claude))
    if args.issue or args.now:
        record, reason = pipeline.issue(use_claude)
        if record is None:
            print("no SITREP issued:", reason)
            return 1
        print("SITREP %d issued (%s)." % (record["identification"]["report_number"],
                                         "summarized by Claude" if record["mode"] == "claude"
                                         else "offline digest: " + (record.get("mode_note") or "by request")))
        args.show = True
    if args.show:
        record = store.last_report()
        if record is None:
            print("no SITREP yet: run with --now")
            return 1
        sys.stdout.reconfigure(encoding="utf-8")
        print(render.markdown(record, full=args.full))
        return 0
    if not (args.collect or args.issue or args.now):
        ap.print_help()
    return 0


def show_geology():
    from sitrep import geology
    n, reason = geology.sync()
    if reason:
        print("catalogue not updated:", reason)
    st = geology.stats()
    if not st:
        print("no earthquake catalogue yet; it needs the network once")
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(render.geology_md(st, full=True))
    print("Catalogue: %d events since %s, newest %s." % (st["catalog_events"], st["catalog_from"],
                                                         st["catalog_newest"]))
    return 0


def status():
    have = bible.available()
    print("state folder:  ", paths.STATE)
    print("Bible texts:   ", ", ".join("%s %s" % (v, "yes" if ok else "missing (--setup)") for v, ok in have.items()))
    print("Claude:        ", "available (%s)" % claude.MODEL if claude.available() else
          "not available (%s)" % claude._get_client()[1])
    lc = store.last_collection()
    if lc:
        print("last collected:", render.age(lc["at"]), "- %d new items, %d sources answered, %d failed"
              % (lc["new_items"], lc["sources_ok"], len(lc["failures"])))
    else:
        print("last collected: never")
    r = store.last_report()
    if r:
        print("last SITREP:   ", "No. %d, %s (%s)" % (r["identification"]["report_number"],
                                                     render.age(r["timing"]["issued_at"]), r["mode"]))
    else:
        print("last SITREP:    none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
