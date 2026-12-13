#!/bin/bash
# RAVEN on this unit: the receiver the suite listens through - a station,
# NOAA Weather Radio and its alerts, GhostNet's frequencies - on a HackRF,
# or on an RTL-SDR dongle given to it.
#
#   suite/install-raven.sh              asks before each step
#   suite/install-raven.sh --rtl        an RTL-SDR dongle too (the rtl-sdr package)
#   suite/install-raven.sh --dir DIR    where RAVEN goes (default ~/RAVEN)
#   suite/install-raven.sh --yes        answers yes to every question
#   suite/install-raven.sh --dry-run    says every step, runs none
#
# The steps are RAVEN's README's: the packages (hackrf, libhackrf0,
# python3-numpy, python3-flask), RAVEN itself from its repository, its
# doctor, then - offered - RAVEN started at boot (raven.py --install, its
# own user service, no root) and its icon in the menu (launch.sh
# --install). Run again, it brings RAVEN up to date and changes nothing
# that is already as it should be. Debian, Ubuntu and Raspberry Pi OS;
# RAVEN's README says how on Windows.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$HERE/lib.sh"

DIR="$HOME/RAVEN"
RTL=0
while [ $# -gt 0 ]; do
    if common_option "$1"; then shift; continue; fi
    case "$1" in
        --rtl) RTL=1 ;;
        --dir) DIR="${2:?--dir wants a folder}"; shift ;;
        -h|--help) sed -n '2,/^set -u$/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "install-raven.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done

echo ""
echo "  RAVEN - the suite's receiver"
echo ""
if ! debian; then
    bad "this is not a Debian, Ubuntu or Raspberry Pi OS machine; RAVEN's README says how elsewhere"
    exit 1
fi

pkgs="hackrf libhackrf0 python3-numpy python3-flask"
[ "$RTL" -eq 1 ] && pkgs="$pkgs rtl-sdr"
# shellcheck disable=SC2086
packages $pkgs || exit 1

checkout "$DIR" "$SUITE_BASE/RAVEN.git" "RAVEN" || exit 1
if [ "$DRY" -eq 0 ] && [ ! -f "$DIR/raven.py" ]; then
    bad "$DIR has no raven.py; it is not RAVEN"
    exit 1
fi

echo ""
say "RAVEN's own check of the libraries and the radio:"
if ! run python3 "$DIR/raven.py" --doctor; then
    say "The doctor found something to fix, above. A radio not plugged in yet is fine:"
    say "RAVEN waits for it. If the HackRF is there but will not open, log out and back"
    say "in (the plugdev group), or unplug it and plug it in again."
fi

echo ""
# A unit whose RAVEN already starts at boot keeps its service as it is:
# raven.py --install with no options would write over the radio and the
# watch it was given (SaintPaul's: --radio rtl:73795933 --watch noaa).
UNIT="$HOME/.config/systemd/user/raven.service"
if [ -f "$UNIT" ]; then
    ok "RAVEN already starts at boot ($UNIT); left as it is"
    say "To change its radio or watch:  python3 $DIR/raven.py --install --radio ... --watch ..."
elif ask "Start RAVEN at boot, as this user's service (raven.py --install)?"; then
    run python3 "$DIR/raven.py" --install || bad "raven.py --install did not finish; its message is above"
fi
if [ -f "$HOME/.local/share/applications/raven.desktop" ]; then
    ok "RAVEN's console is in the menu already"
elif { [ "$DRY" -eq 1 ] || [ -x "$DIR/launch.sh" ]; } && ask "Put RAVEN's console in the menu, with its icon (launch.sh --install)?"; then
    run "$DIR/launch.sh" --install || bad "launch.sh --install did not finish"
fi

echo ""
say "RAVEN answers at http://localhost:7283/ once it serves. SITREP's [listen] and"
say "[sources.raven] settings point at it (Settings, Radio)."
echo ""
