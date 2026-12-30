#!/bin/bash
# The suite's companions on this unit: says which are here, and offers the
# rest. The same suite/ folder ships with SITREP and with DarkStar.
#
#   suite/setup.sh                       says what is here, asks what to add
#   suite/setup.sh --songbird               SongBird, without asking which
#   suite/setup.sh --op25 boatbod|kc9sp  OP25 from that source
#   suite/setup.sh --dump1090 --dump978  the ADS-B decoders DarkStar reads
#   suite/setup.sh --yes                 answers yes to every question
#   suite/setup.sh --dry-run             says every step, runs none
#
# SongBird is the receiver: a station, NOAA Weather Radio, GhostNet's
# frequencies, on a HackRF or an RTL-SDR dongle. OP25 is the P25 trunking
# receiver. dump1090 and dump978 decode the aircraft on 1090 and 978 MHz
# for DarkStar, each on a dongle of its own. Each has its own script
# beside this one, which can be run by itself (--help on any says how,
# and --serial gives a decoder its dongle).
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$HERE/lib.sh"

SONGBIRD=0
OP25=""
D1090=0
D978=0
PASS=()
while [ $# -gt 0 ]; do
    case "$1" in
        --yes|-y) YES=1; PASS+=("$1") ;;
        --dry-run) DRY=1; PASS+=("$1") ;;
        --songbird) SONGBIRD=1 ;;
        --dump1090) D1090=1 ;;
        --dump978) D978=1 ;;
        --op25)
            OP25="${2:-}"; shift
            case "$OP25" in boatbod|kc9sp) ;; *) echo "setup.sh: --op25 is boatbod or kc9sp" >&2; exit 2 ;; esac ;;
        -h|--help) sed -n '2,/^set -u$/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "setup.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done

echo ""
echo "  The suite's companions on this unit"
echo ""
if [ -f "$HOME/SongBird/songbird.py" ]; then
    ok "SongBird is at ~/SongBird"
    have_songbird=1
elif [ -f "$HOME/RAVEN/raven.py" ] || [ -f "$HOME/RAVEN/songbird.py" ]; then
    ok "SongBird is at ~/RAVEN, under the name it had until 2026-12-30"
    have_songbird=1
else
    miss "SongBird is not here"
    have_songbird=0
fi
if [ -d "$HOME/op25/.git" ]; then
    what="boatbod's"
    [ -f "$HOME/op25/op25/gr-op25_repeater/apps/switchboard_audio.py" ] && what="the suite's, with Switchboard"
    built="not built yet"
    [ -f "$HOME/op25/build/CMakeCache.txt" ] && built="built"
    ok "OP25 is at ~/op25: $what, $built"
    have_op25=1
else
    miss "OP25 is not here"
    have_op25=0
fi
if dpkg -s dump1090-mutability >/dev/null 2>&1; then
    ok "dump1090 is installed (dump1090-mutability)"
    have_1090=1
elif command -v dump1090-fa >/dev/null 2>&1 || command -v readsb >/dev/null 2>&1; then
    ok "a 1090 MHz decoder of another kind is installed (dump1090-fa or readsb); DarkStar reads it the same"
    have_1090=1
else
    miss "dump1090 is not here"
    have_1090=0
fi
if dpkg -s dump978-fa >/dev/null 2>&1; then
    ok "dump978 is installed (dump978-fa)"
    have_978=1
else
    miss "dump978 is not here"
    have_978=0
fi
n="$(dongles | grep -c .)"
[ "$n" -gt 0 ] && say "RTL-SDR dongles plugged in: $n: $(dongles_said)"
echo ""

chosen=0
if [ "$SONGBIRD" -eq 1 ] || [ -n "$OP25" ] || [ "$D1090" -eq 1 ] || [ "$D978" -eq 1 ]; then
    chosen=1
elif [ "$YES" -eq 1 ] || [ "$DRY" -eq 1 ] || [ ! -t 0 ]; then
    say "Nothing chosen. Say which:  suite/setup.sh --songbird   suite/setup.sh --op25 boatbod|kc9sp"
    say "                             suite/setup.sh --dump1090 --dump978"
    exit 0
fi

if [ "$chosen" -eq 0 ]; then
    if [ "$have_songbird" -eq 1 ]; then q="Bring SongBird up to date?"; else q="Add SongBird, the receiver?"; fi
    read -r -p "  ?  $q [y/N] " a
    case "$a" in [yY]*) SONGBIRD=1 ;; esac
    if [ "$have_op25" -eq 1 ]; then q="Bring OP25 up to date?"; else q="Add OP25, the P25 receiver?"; fi
    read -r -p "  ?  $q [y/N] " a
    case "$a" in
        [yY]*)
            echo "     Which OP25:"
            echo "       1  boatbod's, as he publishes it; you set it up for your own system"
            echo "       2  the suite's: boatbod's with Switchboard's patch and services"
            echo "          (Switchboard is a private repository; the unit needs a GitHub sign-in)"
            read -r -p "  ?  1 or 2: " a
            case "$a" in 1) OP25=boatbod ;; 2) OP25=kc9sp ;; *) say "Neither; OP25 left out." ;; esac ;;
    esac
    if [ "$have_1090" -eq 1 ]; then q="Look over dump1090's settings?"; else q="Add dump1090, 1090 MHz aircraft, for DarkStar?"; fi
    read -r -p "  ?  $q [y/N] " a
    case "$a" in [yY]*) D1090=1 ;; esac
    if [ "$have_978" -eq 1 ]; then q="Look over dump978's settings?"; else q="Add dump978, 978 MHz aircraft, for DarkStar?"; fi
    read -r -p "  ?  $q [y/N] " a
    case "$a" in [yY]*) D978=1 ;; esac
fi

status=0
if [ "$SONGBIRD" -eq 1 ]; then
    "$HERE/install-songbird.sh" ${PASS[@]+"${PASS[@]}"} || status=1
fi
if [ -n "$OP25" ]; then
    "$HERE/install-op25.sh" --source "$OP25" ${PASS[@]+"${PASS[@]}"} || status=1
fi
if [ "$D1090" -eq 1 ]; then
    "$HERE/install-dump1090.sh" ${PASS[@]+"${PASS[@]}"} || status=1
fi
if [ "$D978" -eq 1 ]; then
    "$HERE/install-dump978.sh" ${PASS[@]+"${PASS[@]}"} || status=1
fi
if [ "$SONGBIRD" -eq 0 ] && [ -z "$OP25" ] && [ "$D1090" -eq 0 ] && [ "$D978" -eq 0 ]; then
    say "Nothing added. Run suite/setup.sh again any time."
fi
exit $status
