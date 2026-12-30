#!/bin/bash
# SongBird on this unit: the receiver the suite listens through - a station,
# NOAA Weather Radio and its alerts, GhostNet's frequencies - on a HackRF,
# or on an RTL-SDR dongle given to it.
#
#   suite/install-songbird.sh              asks before each step
#   suite/install-songbird.sh --rtl        an RTL-SDR dongle too (the rtl-sdr package)
#   suite/install-songbird.sh --dir DIR    where SongBird goes (default ~/SongBird)
#   suite/install-songbird.sh --yes        answers yes to every question
#   suite/install-songbird.sh --dry-run    says every step, runs none
#
# The steps are SongBird's README's: the packages (hackrf, libhackrf0,
# python3-numpy, python3-flask), SongBird itself from its repository, its
# doctor, then - offered - SongBird started at boot (songbird.py --install, its
# own user service, no root) and its icon in the menu (launch.sh
# --install). Run again, it brings SongBird up to date and changes nothing
# that is already as it should be. Debian, Ubuntu and Raspberry Pi OS;
# SongBird's README says how on Windows.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$HERE/lib.sh"

DIR="$HOME/SongBird"
RTL=0
while [ $# -gt 0 ]; do
    if common_option "$1"; then shift; continue; fi
    case "$1" in
        --rtl) RTL=1 ;;
        --dir) DIR="${2:?--dir wants a folder}"; shift ;;
        -h|--help) sed -n '2,/^set -u$/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "install-songbird.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done

echo ""
echo "  SongBird - the suite's receiver"
echo ""
if ! debian; then
    bad "this is not a Debian, Ubuntu or Raspberry Pi OS machine; SongBird's README says how elsewhere"
    exit 1
fi

pkgs="hackrf libhackrf0 python3-numpy python3-flask"
[ "$RTL" -eq 1 ] && pkgs="$pkgs rtl-sdr"
# shellcheck disable=SC2086
packages $pkgs || exit 1

# SongBird was called RAVEN until 2026-12-30. A unit set up before then has
# it in ~/RAVEN, run by raven.service. Bringing that folder up to date where
# it stands would take raven.py out from under its service, so the folder
# and the service move to the new name together, on one answer, or nothing
# is changed. The new version is fetched before anything moves: a unit with
# no network at that moment is left exactly as it was.
OLD_DIR="$HOME/RAVEN"
OLD_UNIT="$HOME/.config/systemd/user/raven.service"
if [ "$DIR" = "$HOME/SongBird" ] && [ ! -e "$DIR" ] && [ -d "$OLD_DIR/.git" ] \
        && { [ -f "$OLD_DIR/raven.py" ] || [ -f "$OLD_DIR/songbird.py" ]; }; then
    say "This unit has SongBird under the name it had until 2026-12-30, RAVEN, at $OLD_DIR."
    if [ -n "$(git -C "$OLD_DIR" status --porcelain --untracked-files=no 2>/dev/null)" ]; then
        miss "$OLD_DIR has changes of its own; left as it is, and nothing on this unit is changed"
        exit 0
    fi
    if ! ask "Move it to $DIR and bring it up to date? Its service takes the new name with it."; then
        say "Left as it is: RAVEN at $OLD_DIR, and nothing on this unit is changed."
        exit 0
    fi
    run git -C "$OLD_DIR" remote set-url origin "$SUITE_BASE/SongBird.git" || exit 1
    run git -C "$OLD_DIR" fetch origin || { bad "could not fetch SongBird; $OLD_DIR is as it was"; exit 1; }
    run mv "$OLD_DIR" "$DIR" || { bad "could not move $OLD_DIR to $DIR"; exit 1; }
    run git -C "$DIR" merge --ff-only FETCH_HEAD || { bad "could not update $DIR"; exit 1; }
    if [ -f "$OLD_UNIT" ]; then
        say "raven.service was its service. songbird.py --install takes over from it: the same"
        say "radio, watch, address and port, started at boot only if raven.service was."
        run python3 "$DIR/songbird.py" --install || bad "songbird.py --install did not finish; its message is above"
    fi
    if [ -f "$HOME/.local/share/applications/raven.desktop" ] && { [ "$DRY" -eq 1 ] || [ -x "$DIR/launch.sh" ]; }; then
        run "$DIR/launch.sh" --install || bad "launch.sh --install did not finish"
    fi
else
    checkout "$DIR" "$SUITE_BASE/SongBird.git" "SongBird" || exit 1
fi
if [ "$DRY" -eq 0 ] && [ ! -f "$DIR/songbird.py" ]; then
    bad "$DIR has no songbird.py; it is not SongBird"
    exit 1
fi

echo ""
say "SongBird's own check of the libraries and the radio:"
if ! run python3 "$DIR/songbird.py" --doctor; then
    say "The doctor found something to fix, above. A radio not plugged in yet is fine:"
    say "SongBird waits for it. If the HackRF is there but will not open, log out and back"
    say "in (the plugdev group), or unplug it and plug it in again."
fi

echo ""
# A unit whose SongBird already starts at boot keeps its service as it is:
# songbird.py --install with no options would write over the radio and the
# watch it was given (SaintPaul's: --radio rtl:73795933 --watch noaa).
UNIT="$HOME/.config/systemd/user/songbird.service"
if [ "$DRY" -eq 1 ] && [ -f "$OLD_UNIT" ]; then
    ok "SongBird's service would be the one raven.service was"
elif [ -f "$UNIT" ]; then
    ok "SongBird already starts at boot ($UNIT); left as it is"
    say "To change its radio or watch:  python3 $DIR/songbird.py --install --radio ... --watch ..."
elif ask "Start SongBird at boot, as this user's service (songbird.py --install)?"; then
    run python3 "$DIR/songbird.py" --install || bad "songbird.py --install did not finish; its message is above"
fi
if [ "$DRY" -eq 1 ] && [ -f "$HOME/.local/share/applications/raven.desktop" ]; then
    ok "SongBird's console would be in the menu, where RAVEN's was"
elif [ -f "$HOME/.local/share/applications/songbird.desktop" ]; then
    ok "SongBird's console is in the menu already"
elif { [ "$DRY" -eq 1 ] || [ -x "$DIR/launch.sh" ]; } && ask "Put SongBird's console in the menu, with its icon (launch.sh --install)?"; then
    run "$DIR/launch.sh" --install || bad "launch.sh --install did not finish"
fi

echo ""
say "SongBird answers at http://localhost:7283/ once it serves. SITREP's [listen] and"
say "[sources.songbird] settings point at it (Settings, Radio)."
echo ""
