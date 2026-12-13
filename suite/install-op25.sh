#!/bin/bash
# OP25 on this unit: the P25 trunking receiver that SITREP's P25 panel and
# its stream listen to. Two sources (Scott, 2026-12-12: "The OP25 should
# give the option to use Boatbod's fork, or this one"):
#
#   --source boatbod   boatbod's OP25 as he publishes it (master). You set
#                      up its configuration for your own system, as his
#                      README says; nothing of the suite is added.
#   --source kc9sp     the OP25 the suite's units run: boatbod's at the
#                      commit Switchboard was made against, with
#                      Switchboard's patch, its programs and its services
#                      (the relay, the receiver, the dongle scheduler, the
#                      Icecast stream). Switchboard is a private repository.
#
#   suite/install-op25.sh --source kc9sp     asks before each step
#   suite/install-op25.sh --dir DIR          where OP25 goes (default ~/op25)
#   suite/install-op25.sh --archive          kc9sp: the nightly archive too
#   suite/install-op25.sh --yes              answers yes to every question
#   suite/install-op25.sh --dry-run          says every step, runs none
#
# The build is boatbod's own install.sh: GNU Radio 3.10 and its libraries
# from apt, then OP25 compiled - most of an hour on a Pi - and a reboot
# afterward, for the RTL-SDR driver it puts aside. Run again, the script
# brings what is there up to date and leaves alone what has changes of its
# own. The Icecast password is never handled here: you put it where the
# script says, and the services wait until you have.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$HERE/lib.sh"

DIR="$HOME/op25"
SB="$HOME/Switchboard"
SOURCE=""
ARCHIVE=0
PLACEHOLDER="SET-ON-THE-UNIT"
while [ $# -gt 0 ]; do
    if common_option "$1"; then shift; continue; fi
    case "$1" in
        --source) SOURCE="${2:-}"; shift ;;
        --dir) DIR="${2:?--dir wants a folder}"; shift ;;
        --switchboard) SB="${2:?--switchboard wants a folder}"; shift ;;
        --archive) ARCHIVE=1 ;;
        -h|--help) sed -n '2,/^set -u$/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "install-op25.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done
case "$SOURCE" in
    boatbod|kc9sp) ;;
    "") echo "install-op25.sh: say which OP25: --source boatbod or --source kc9sp (see --help)" >&2; exit 2 ;;
    *) echo "install-op25.sh: --source is boatbod or kc9sp, not $SOURCE" >&2; exit 2 ;;
esac
APPS="$DIR/op25/gr-op25_repeater/apps"

echo ""
if [ "$SOURCE" = "boatbod" ]; then
    echo "  OP25 - boatbod's, as published"
else
    echo "  OP25 - the suite's: boatbod's with Switchboard"
fi
echo ""
if ! debian; then
    bad "OP25 builds on Debian, Ubuntu and Raspberry Pi OS; this is none of them"
    exit 1
fi

if [ "$SOURCE" = "kc9sp" ]; then
    # Icecast serves the stream; ffmpeg feeds it (op25_stream.sh).
    # Switchboard plays through PulseAudio or PipeWire's stand-in for it:
    # pactl names the outputs, libpulse-simple plays.
    packages git icecast2 ffmpeg pulseaudio-utils libpulse0 || exit 1
else
    packages git || exit 1
fi

# Switchboard first: its patch says which commit of boatbod's OP25 to use.
BASE=""
if [ "$SOURCE" = "kc9sp" ]; then
    checkout "$SB" "$SUITE_BASE/Switchboard.git" "Switchboard" || exit 1
    if [ -f "$SB/op25/boatbod.patch" ] && [ -f "$SB/op25/boatbod.base.txt" ]; then
        BASE="$(tr -d '[:space:]' < "$SB/op25/boatbod.base.txt")"
    elif [ "$DRY" -eq 1 ]; then
        # Not cloned yet, in a dry run: name it rather than read it.
        BASE="(the commit in $SB/op25/boatbod.base.txt)"
    else
        bad "$SB has no op25/boatbod.patch and boatbod.base.txt; it is not Switchboard"
        exit 1
    fi
fi

# OP25 itself. MOVED is set when the checkout changes, so the build that
# is there no longer matches it.
MOVED=0
# Patched: at Switchboard's commit, and changed only in the files the patch
# changes. The operator's own edits since (the Icecast password in
# op25.liq) are in those files, so a patched checkout still counts.
patched() {
    [ -f "$SB/op25/boatbod.patch" ] || return 1
    [ "$(git -C "$DIR" rev-parse HEAD 2>/dev/null)" = "$BASE" ] || return 1
    git -C "$DIR" apply --reverse --check "$SB/op25/boatbod.patch" >/dev/null 2>&1 && return 0
    local changed touched f
    changed="$(git -C "$DIR" diff --name-only HEAD)"
    [ -n "$changed" ] || return 1
    touched="$(git -C "$DIR" apply --numstat "$SB/op25/boatbod.patch" | cut -f3)"
    for f in $changed; do
        printf '%s\n' "$touched" | grep -qxF "$f" || return 1
    done
}
dirty() { [ -n "$(git -C "$DIR" status --porcelain --untracked-files=no 2>/dev/null)" ]; }

if [ ! -e "$DIR" ]; then
    if ask "Fetch boatbod's OP25 into $DIR (git clone)?"; then
        run git clone "$BOATBOD_URL" "$DIR" || { bad "could not clone $BOATBOD_URL"; exit 1; }
        MOVED=1
    else
        say "Left out."; exit 1
    fi
elif [ ! -d "$DIR/.git" ]; then
    bad "$DIR is there but is not a git checkout; move it aside and run this again"
    exit 1
else
    ok "OP25 is at $DIR"
fi

if [ "$SOURCE" = "boatbod" ]; then
    if dirty; then
        miss "$DIR has changes of its own (Switchboard's patch, perhaps); left as it is"
        say "To go back to boatbod's own:  git -C $DIR checkout -- .   then run this again."
    elif [ "$MOVED" -eq 0 ] && ask "Bring OP25 up to boatbod's master (git fetch, checkout, pull)?"; then
        before="$(git -C "$DIR" rev-parse HEAD 2>/dev/null)"
        run git -C "$DIR" fetch origin || { bad "could not fetch $BOATBOD_URL"; exit 1; }
        run git -C "$DIR" checkout master || exit 1
        run git -C "$DIR" pull --ff-only origin master || exit 1
        [ "$DRY" -eq 0 ] && [ "$(git -C "$DIR" rev-parse HEAD)" != "$before" ] && MOVED=1
        [ "$DRY" -eq 1 ] && say "(if the pull brings anything new, the build is offered after it)"
    fi
else
    if patched; then
        ok "OP25 is at Switchboard's commit with its patch"
    elif dirty; then
        bad "$DIR has changes of its own, not Switchboard's patch; left as it is"
        say "Look at them (git -C $DIR status), keep what you need, and run this again."
        exit 1
    elif ask "Put OP25 at Switchboard's commit and apply its patch?"; then
        if [ "$DRY" -eq 1 ] || ! git -C "$DIR" cat-file -e "$BASE^{commit}" 2>/dev/null; then
            run git -C "$DIR" fetch origin || { bad "could not fetch $BOATBOD_URL"; exit 1; }
        fi
        run git -C "$DIR" checkout --detach "$BASE" || { bad "$DIR has no commit $BASE"; exit 1; }
        run git -C "$DIR" apply --check "$SB/op25/boatbod.patch" || { bad "Switchboard's patch does not fit; nothing changed"; exit 1; }
        run git -C "$DIR" apply "$SB/op25/boatbod.patch" || exit 1
        MOVED=1
    else
        say "Left out."; exit 1
    fi

    # Switchboard's programs beside OP25's. armer.json and dongles.json
    # are the unit's own (its talk groups, channels and dongles), so a
    # unit that has them keeps them.
    echo ""
    say "Switchboard's programs, into $APPS:"
    if [ "$DRY" -eq 1 ] && [ ! -d "$SB/op25" ]; then
        echo "  +  cp -p each of $SB/op25/* (not test_*, the patch or its base) into $APPS,"
        echo "     keeping this unit's armer.json and dongles.json if it has them"
    elif [ "$DRY" -eq 1 ] || [ -d "$APPS" ]; then
        for f in "$SB"/op25/*; do
            [ -f "$f" ] || continue
            name="$(basename "$f")"
            case "$name" in
                test_*|boatbod.patch|boatbod.base.txt) continue ;;
            esac
            if [ -f "$APPS/$name" ]; then
                case "$name" in
                    armer.json|dongles.json) ok "$name: this unit's own, kept"; continue ;;
                esac
                cmp -s "$f" "$APPS/$name" && continue
                # A unit's copy that differs is kept beside the new one.
                run cp -p "$APPS/$name" "$APPS/$name.bak-suite" || exit 1
            fi
            run cp -p "$f" "$APPS/$name" || exit 1
            replaced=1
        done
        [ "${replaced:-0}" -eq 0 ] && ok "OP25's folder has Switchboard's programs already"
    else
        bad "$APPS is missing; the checkout is not OP25"
        exit 1
    fi

    # The services, with the home folder they were written for made this
    # user's.
    echo ""
    # Only those that differ from Switchboard's are put in, and a unit's
    # own that differs is kept beside it, so a unit whose services are
    # Switchboard's already is not touched.
    UNITS="$HOME/.config/systemd/user"
    changed=""
    for f in "$SB"/systemd/user/*; do
        [ -f "$f" ] || continue
        t="$UNITS/$(basename "$f")"
        [ -f "$t" ] && sed "s#/home/pi/#$HOME/#g" "$f" | cmp -s - "$t" && continue
        changed="$changed $(basename "$f")"
    done
    if [ "$DRY" -eq 1 ] && [ ! -d "$SB/systemd/user" ]; then
        changed=" (each of $SB/systemd/user/*)"
    fi
    if [ -z "$changed" ]; then
        ok "the services in $UNITS are Switchboard's already"
    else
        say "Services to put in $UNITS:$changed"
        if ask "Put them in, with /home/pi/ made $HOME/ (a unit's own that differs kept as .bak-suite)?"; then
            run mkdir -p "$UNITS"
            if [ "$DRY" -eq 1 ] && [ ! -d "$SB/systemd/user" ]; then
                echo "  +  cp each of $SB/systemd/user/* into $UNITS, with /home/pi/ made $HOME/"
            fi
            for name in $changed; do
                [ -f "$SB/systemd/user/$name" ] || continue
                [ -f "$UNITS/$name" ] && { run cp -p "$UNITS/$name" "$UNITS/$name.bak-suite" || exit 1; }
                run cp "$SB/systemd/user/$name" "$UNITS/$name" || exit 1
                run sed -i "s#/home/pi/#$HOME/#g" "$UNITS/$name" || exit 1
            done
            run systemctl --user daemon-reload || true
            if [ "$DRY" -eq 1 ] || systemctl --user is-active --quiet op25.target 2>/dev/null; then
                say "OP25 is running the old ones until:  systemctl --user restart op25.target"
            fi
        fi
    fi
    if [ "$ARCHIVE" -eq 1 ]; then
        say "The nightly archive pushes the day's calls to Scott's private op25-archive"
        say "repository; it is for his units."
        if ask "Put the archive's services in /etc/systemd/system (sudo)?"; then
            for f in "$SB"/systemd/system/*; do
                [ -f "$f" ] || continue
                run sudo cp "$f" /etc/systemd/system/ || exit 1
                run sudo sed -i "s#/home/pi/#$HOME/#g" "/etc/systemd/system/$(basename "$f")" || exit 1
            done
            run sudo systemctl daemon-reload || true
        fi
    fi
fi

# The build.
echo ""
built=0
[ -f "$DIR/build/CMakeCache.txt" ] && built=1
build=0
if [ "$built" -eq 1 ] && [ "$MOVED" -eq 0 ]; then
    # Not offered again: --yes would mean an hour's build on every run.
    ok "OP25 is built ($DIR/build); to build it again:  cd $DIR && ./install.sh"
else
    if [ "$built" -eq 1 ]; then
        miss "the build in $DIR/build was made before this checkout changed"
    else
        miss "OP25 is not built yet"
    fi
    say "boatbod's install.sh installs GNU Radio 3.10 and its libraries from apt (sudo),"
    say "then compiles OP25: most of an hour on a Pi."
    if ask "Build OP25 now?"; then
        build=1
    else
        say "Build it later:  cd $DIR && ./install.sh"
    fi
fi
if [ "$build" -eq 1 ]; then
    if [ "$DRY" -eq 1 ]; then
        echo "  +  cd $DIR && ./install.sh -f"
    else
        ( cd "$DIR" && run ./install.sh -f ) || { bad "the build stopped; boatbod's install.sh says why, above"; exit 1; }
    fi
    say "Restart the unit once, so the RTL-SDR driver the build put aside lets OP25 have the dongles."
fi

# Starting it.
echo ""
if [ "$SOURCE" = "boatbod" ]; then
    say "OP25 starts from $APPS with a configuration for your own system:"
    say "boatbod's README and the examples there say how (rx.py, or multi_rx.py with a .json)."
else
    waiting=""
    for f in "$APPS/armer.json" "$APPS/op25.liq"; do
        if [ "$DRY" -eq 1 ] && ! patched && ! { [ "$(basename "$f")" = armer.json ] && [ -f "$f" ]; }; then
            # The patch has not been applied yet: it, or Switchboard's
            # copy, brings the placeholder.
            waiting="$waiting $(basename "$f")"
        elif [ -f "$f" ]; then
            grep -q "$PLACEHOLDER" "$f" && waiting="$waiting $(basename "$f")"
        fi
    done
    if [ -n "$waiting" ]; then
        miss "the Icecast source password is still $PLACEHOLDER in:$waiting"
        say "Put in the source password from /etc/icecast2/icecast.xml (<source-password>):"
        say "  armer.json: every \"icecastPass\"     op25.liq: password = \"...\""
        say "Set armer.json's talk groups, channels and dongle serial numbers for this unit too."
        say "Then run this again, and it starts OP25 at boot."
    else
        if systemctl --user is-enabled --quiet op25.target 2>/dev/null; then
            ok "OP25 starts at boot already (op25.target)"
        elif ask "Start OP25 now and at every boot (systemctl --user enable --now op25.target)?"; then
            run systemctl --user daemon-reload || true
            run systemctl --user enable --now op25.target || bad "systemd could not start op25.target; journalctl --user -u op25-rx says why"
        fi
        if loginctl show-user "$(id -un)" -p Linger 2>/dev/null | grep -q "=yes"; then
            ok "this user's services run from boot, logged in or not (linger)"
        else
            say "So OP25 runs without anyone logged in, as the OP25 Pi's does:"
            if ask "Let this user's services run from boot (sudo loginctl enable-linger)?"; then
                run sudo loginctl enable-linger "$(id -un)" || true
            fi
        fi
    fi
fi
echo ""
