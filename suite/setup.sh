#!/bin/bash
# The suite's companions on this unit: says which are here, and offers the
# rest. The same suite/ folder ships with SITREP and with DarkStar.
#
#   suite/setup.sh                       says what is here, asks what to add
#   suite/setup.sh --raven               RAVEN, without asking which
#   suite/setup.sh --op25 boatbod|kc9sp  OP25 from that source
#   suite/setup.sh --yes                 answers yes to every question
#   suite/setup.sh --dry-run             says every step, runs none
#
# RAVEN is the receiver: a station, NOAA Weather Radio, GhostNet's
# frequencies, on a HackRF or an RTL-SDR dongle. OP25 is the P25 trunking
# receiver. Each has its own script beside this one, which can be run by
# itself (--help on either says how).
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$HERE/lib.sh"

RAVEN=0
OP25=""
PASS=()
while [ $# -gt 0 ]; do
    case "$1" in
        --yes|-y) YES=1; PASS+=("$1") ;;
        --dry-run) DRY=1; PASS+=("$1") ;;
        --raven) RAVEN=1 ;;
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
if [ -f "$HOME/RAVEN/raven.py" ]; then
    ok "RAVEN is at ~/RAVEN"
    have_raven=1
else
    miss "RAVEN is not here"
    have_raven=0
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
echo ""

chosen=0
if [ "$RAVEN" -eq 1 ] || [ -n "$OP25" ]; then
    chosen=1
elif [ "$YES" -eq 1 ] || [ "$DRY" -eq 1 ] || [ ! -t 0 ]; then
    say "Nothing chosen. Say which:  suite/setup.sh --raven   suite/setup.sh --op25 boatbod|kc9sp"
    exit 0
fi

if [ "$chosen" -eq 0 ]; then
    if [ "$have_raven" -eq 1 ]; then q="Bring RAVEN up to date?"; else q="Add RAVEN, the receiver?"; fi
    read -r -p "  ?  $q [y/N] " a
    case "$a" in [yY]*) RAVEN=1 ;; esac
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
fi

status=0
if [ "$RAVEN" -eq 1 ]; then
    "$HERE/install-raven.sh" ${PASS[@]+"${PASS[@]}"} || status=1
fi
if [ -n "$OP25" ]; then
    "$HERE/install-op25.sh" --source "$OP25" ${PASS[@]+"${PASS[@]}"} || status=1
fi
if [ "$RAVEN" -eq 0 ] && [ -z "$OP25" ]; then
    say "Nothing added. Run suite/setup.sh again any time."
fi
exit $status
