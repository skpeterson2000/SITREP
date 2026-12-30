#!/bin/bash
# SITREP, full screen, for a touch screen or any other.
#
#   ./launch.sh                    this machine's SITREP, started if it is not running
#   ./launch.sh --url URL          another unit's SITREP, e.g. http://<other unit>:8095/
#   ./launch.sh --windowed         in a window with a close button, not full screen
#   ./launch.sh --wait             wait for this machine's SITREP, up to 3 minutes,
#                                  and never start one: for a unit where SITREP is
#                                  a service, opened at login before it answers
#   ./launch.sh --install [--url URL] [--windowed]
#                                  a menu entry, its icon and a desktop shortcut
#                                  that open SITREP this way
#   ./launch.sh --uninstall        takes them away again
#   ./launch.sh --autostart [--url URL] [--windowed]
#                                  opens SITREP this way at every login, waiting
#                                  for it as --wait does: for a unit whose SITREP
#                                  is a service (sitrep.py --install)
#   ./launch.sh --no-autostart     opens it at login no more
#   ./launch.sh --dry-run ...      says what it would run, and runs nothing
#
# The browser is Chromium (or Chrome) with a profile of its own (in
# ~/.local/share/sitrep, or for a Chromium from a snap in its ~/snap), so the
# display's own choices - its tab, its view, the radar, snow, audio and
# monitor switches - are kept apart from anything else on the machine, and
# an open Chromium does not swallow the launch. Full screen it is set for a
# touch screen: no pinch zoom of the whole page (the map keeps its own), no
# swipe back, no menu on a long press, and under Wayland the on-screen
# keyboard for the Settings dialog. The page is opened with kiosk=1, which
# gives it an Exit button and leaves out links that would open a window
# nobody could close. Exit on the unit's own screen shuts SITREP down
# (and SongBird's unit, when SITREP runs it), service or not; on a screen
# showing another unit's SITREP it closes the window only.
#
# When it started SITREP itself, it stops it again when the browser closes;
# a SITREP that was already running (a service, another window) is left
# alone. With --wait it starts none: a kiosk opened at login on a unit
# whose SITREP is a service would otherwise race the service for its port.
#
# A browser update must never put the browser's own pages in front of the
# display: its welcome, a sign-in or sync offer, "what's new", a privacy
# notice, a search engine to choose. Nobody at a kiosk can dismiss them.
# On the OP25 Pi, 2026-12-12, after the unit's nightly upgrades, one did,
# and the Pi had to be rebooted (its kiosk then ran on the desktop's own
# profile, with none of these flags). A feature this Chromium does not
# know is ignored, so naming one an older or newer version lacks is
# harmless.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHARE="${XDG_DATA_HOME:-$HOME/.local/share}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/sitrep"
PROFILE="$SHARE/sitrep/browser"
DEFAULT_URL="http://localhost:8095/"
ICON_SIZES="48 64 128 192 256 512"

url="$DEFAULT_URL"
mode="kiosk"
action="run"
dry=0
wait_only=0
while [ $# -gt 0 ]; do
    case "$1" in
        --url) url="${2:-}"; shift ;;
        --url=*) url="${1#--url=}" ;;
        --windowed) mode="window" ;;
        --wait) wait_only=1 ;;
        --install) action="install" ;;
        --uninstall) action="uninstall" ;;
        --autostart) action="autostart" ;;
        --no-autostart) action="no-autostart" ;;
        --dry-run) dry=1 ;;
        -h|--help) sed -n '2,/^set -u$/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "launch.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done
case "$url" in
    http://*|https://*) ;;
    *) echo "launch.sh: --url wants an http:// or https:// address, not '$url'" >&2; exit 2 ;;
esac
case "$url" in */) ;; *\?*) ;; *\#*) ;; *) url="$url/" ;; esac

case "$url" in
    *[\"\`\$\\]*) echo "launch.sh: --url cannot hold \", \`, \$ or \\" >&2; exit 2 ;;
esac

say() { echo "launch.sh: $*"; }

# The options a menu or autostart entry passes on. The address is quoted
# and its % doubled, as a desktop entry's Exec line needs: an address with
# its own settings (?tier=regional&radar=on) holds characters the desktop
# would otherwise take for its own.
args=""
[ "$url" != "$DEFAULT_URL" ] && args=" --url \"${url//%/%%}\""
[ "$mode" = "window" ] && args="$args --windowed"

# --- the menu entry, the icon, the desktop shortcut ---

entry="$SHARE/applications/sitrep.desktop"
desktop_dir="$HOME/Desktop"
shortcut="$desktop_dir/sitrep.desktop"

if [ "$action" = "install" ]; then
    if [ $dry -eq 1 ]; then
        say "would write $entry, the icons under $SHARE/icons/hicolor, and $shortcut"
        exit 0
    fi
    mkdir -p "$SHARE/applications"
    cat > "$entry" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=SITREP
GenericName=Situation display
Comment=Alerts, incidents and radio round the station, on a map
Exec="$HERE/launch.sh"$args
Path=$HERE
Icon=sitrep
Terminal=false
Categories=Utility;HamRadio;
Keywords=sitrep;alerts;weather;scanner;p25;map;incident;
StartupNotify=true
Actions=Windowed;

[Desktop Action Windowed]
Name=Open in a window
Exec="$HERE/launch.sh"${args% --windowed} --windowed
EOF
    for s in $ICON_SIZES; do
        mkdir -p "$SHARE/icons/hicolor/${s}x${s}/apps"
        cp "$HERE/sitrep/static/icons/sitrep-$s.png" "$SHARE/icons/hicolor/${s}x${s}/apps/sitrep.png"
    done
    if [ -d "$desktop_dir" ]; then
        # A link to the menu entry, as ELMER's is: the file manager opens it
        # without asking whether to run a program.
        printf '[Desktop Entry]\nType=Link\nName=SITREP\nIcon=sitrep\nURL=%s\n' "$entry" > "$shortcut"
    fi
    command -v update-desktop-database >/dev/null && update-desktop-database "$SHARE/applications" >/dev/null 2>&1
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -f -t "$SHARE/icons/hicolor" >/dev/null 2>&1
    say "SITREP is in the menu${args:+ (with$args)}$([ -d "$desktop_dir" ] && echo ", and on the desktop")."
    # The rest of the suite, offered: SongBird and OP25 (suite/setup.sh).
    if [ -x "$HERE/suite/setup.sh" ] && [ -t 0 ] && [ -t 1 ]; then
        "$HERE/suite/setup.sh" || true
    else
        say "SongBird and OP25, the receivers SITREP listens to, are added with suite/setup.sh."
    fi
    exit 0
fi

if [ "$action" = "uninstall" ]; then
    removed=0
    for f in "$entry" "$shortcut"; do
        [ -f "$f" ] && grep -q "^Name=SITREP$" "$f" && rm -f "$f" && removed=$((removed + 1))
    done
    for s in $ICON_SIZES; do rm -f "$SHARE/icons/hicolor/${s}x${s}/apps/sitrep.png"; done
    command -v update-desktop-database >/dev/null && update-desktop-database "$SHARE/applications" >/dev/null 2>&1
    say "SITREP's menu entry, icon and shortcut are gone ($removed files)."
    exit 0
fi

# --- opened at login ---

# The desktop (labwc or LXDE on a Pi, GNOME, KDE, XFCE) runs every entry in
# this folder at login. On the OP25 Pi this entry was written by hand; here
# it is written the same way, with --wait, so the screen opens only once
# this machine's SITREP answers, or after 3 minutes whatever it says.
autostart="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/sitrep-kiosk.desktop"

if [ "$action" = "autostart" ]; then
    text="[Desktop Entry]
Type=Application
Version=1.0
Name=SITREP display
Comment=Opens SITREP on this screen at login, once this machine's SITREP answers. launch.sh --no-autostart removes it.
Exec=\"$HERE/launch.sh\" --wait$args
Path=$HERE
Icon=$HERE/sitrep/static/icons/sitrep-128.png
Terminal=false
X-GNOME-Autostart-enabled=true"
    if [ $dry -eq 1 ]; then
        say "would write $autostart:"
        echo "$text"
        exit 0
    fi
    mkdir -p "$(dirname "$autostart")"
    if [ -f "$autostart" ] && [ "$(cat "$autostart")" != "$text" ]; then
        bak="$autostart.bak-$(date +%Y%m%d-%H%M%S)"
        mv "$autostart" "$bak"
        say "$autostart said something else: kept as $(basename "$bak")"
    fi
    printf '%s\n' "$text" > "$autostart"
    say "SITREP opens on this screen at login${args:+ (with$args)}: $autostart"
    exit 0
fi

if [ "$action" = "no-autostart" ]; then
    if [ -f "$autostart" ] && grep -q '^Exec=.*launch\.sh' "$autostart"; then
        rm -f "$autostart"
        say "SITREP no longer opens at login."
    elif [ -f "$autostart" ]; then
        say "$autostart does not run launch.sh; left as it is" >&2
        exit 1
    else
        say "SITREP was not set to open at login; nothing to remove."
    fi
    exit 0
fi

# --- run ---

browser=""
for b in chromium chromium-browser google-chrome google-chrome-stable; do
    if command -v "$b" >/dev/null; then browser="$(command -v "$b")"; break; fi
done
if [ -z "$browser" ]; then
    say "no Chromium or Chrome on this machine; install chromium (apt install chromium) and try again" >&2
    exit 1
fi

# A Chromium from a snap (Ubuntu's) may not touch a hidden folder in the
# home folder, so it cannot use the profile under ~/.local/share: it stops
# at "Chromium cannot read and write to its data directory", a box nobody
# at a kiosk can dismiss. Found on the dev box, 2026-12-16, with Chromium
# 159. Its profile goes in the one place of the home folder a snap may
# always write, ~/snap/<its name>/common. /usr/bin/chromium-browser there
# is a short script that runs the snap.
snap=""
case "$browser" in
    */snap/bin/*) snap="$(basename "$browser")" ;;
    *) [ "$(head -c 2 "$browser" 2>/dev/null)" = "#!" ] && grep -q '/snap/bin/chromium' "$browser" 2>/dev/null && snap="chromium" ;;
esac
[ -n "$snap" ] && PROFILE="$HOME/snap/$snap/common/sitrep-browser"

# kiosk=1 goes with the address's own settings, before any #fragment: after
# one it would be part of the fragment, and the page would show no Exit.
page="$url"
if [ "$mode" = "kiosk" ]; then
    frag=""
    case "$page" in *\#*) frag="#${page#*#}"; page="${page%%#*}" ;; esac
    case "$page" in *\?*) page="$page&kiosk=1" ;; *) page="$page?kiosk=1" ;; esac
    page="$page$frag"
fi

flags=(
    "--user-data-dir=$PROFILE"
    --no-first-run --no-default-browser-check
    # Nobody is there to dismiss a restore bubble, an infobar, a keyring
    # prompt, or after an update the browser's welcome, sign-in, what's new
    # or privacy pages; any of them would sit on the screen for good.
    # The restore bubble ("Restore pages?", after the power went) has had
    # two names: Chromium 159 knows only --hide-crash-restore-bubble.
    --hide-crash-restore-bubble --disable-session-crashed-bubble --disable-infobars --noerrdialogs
    --password-store=basic --disable-sync --disable-search-engine-choice-screen
    --check-for-update-interval=31536000
    --disable-features=Translate,TouchpadOverscrollHistoryNavigation,ChromeWhatsNewUI,PrivacySandboxSettings4,SigninInterceptBubble
    # The P25 audio and the monitor's tone play without a tap first, once
    # the display has switched them on.
    --autoplay-policy=no-user-gesture-required
    # A finger on the screen: touch events always, no swipe back, no pinch
    # zoom of the page (the map's pinch is its own, and still works).
    --touch-events=enabled --overscroll-history-navigation=0 --disable-pinch
)
if [ -n "${WAYLAND_DISPLAY:-}" ]; then
    # The on-screen keyboard (squeekboard, wvkbd) for the Settings dialog.
    flags+=(--ozone-platform=wayland --enable-wayland-ime --wayland-text-input-version=3)
fi
if [ "$mode" = "kiosk" ]; then
    flags+=(--kiosk --start-fullscreen "$page")
else
    flags+=("--app=$page" --window-size=1280,800)
fi

answers() {
    python3 - "$1" <<'PY'
import re, sys, urllib.request
try:
    urllib.request.urlopen(re.split("[?#]", sys.argv[1])[0].rstrip("/") + "/api/settings", timeout=2).read()
except Exception:
    sys.exit(1)
PY
}

local_port=""
case "$url" in
    http://localhost:*|http://127.0.0.1:*) local_port="$(echo "$url" | sed -E 's#^http://[^:/]+:([0-9]+).*#\1#')" ;;
    http://localhost/*|http://127.0.0.1/*) local_port="80" ;;
esac

if [ $dry -eq 1 ]; then
    if [ -n "$local_port" ] && [ $wait_only -eq 1 ]; then
        say "would wait up to 3 minutes for SITREP at $url, and start none"
    elif [ -n "$local_port" ]; then
        say "would start $HERE/sitrep.py --port $local_port if nothing answers at $url"
    fi
    printf '%q ' "$browser" "${flags[@]}"; echo
    exit 0
fi

# One full-screen SITREP per profile: a second launch would only hand its
# address to the first and return at once.
if pgrep -u "$(id -u)" -f -- "--user-data-dir=$PROFILE( |$)" >/dev/null 2>&1; then
    say "SITREP is already open on this screen"
    exit 0
fi

mkdir -p "$STATE" "$PROFILE"
server=""
if [ $wait_only -eq 1 ]; then
    # By the clock, not by a count of tries: a try at an address that takes
    # the connection and says nothing lasts 2 seconds itself, and 90 of
    # them with their pauses came to 6 minutes. (SITREP_WAIT_SECONDS is for
    # the tests, which cannot take 3 minutes.)
    patience="${SITREP_WAIT_SECONDS:-180}"
    answered=0
    until=$((SECONDS + patience))
    while :; do
        answers "$url" && { answered=1; break; }
        [ "$SECONDS" -ge "$until" ] && break
        sleep 2
    done
    if [ $answered -eq 0 ]; then
        [ "$patience" = 180 ] && took="3 minutes" || took="$patience seconds"
        say "SITREP did not answer at $url in $took; opening it anyway" >&2
    fi
elif [ -n "$local_port" ] && ! answers "$url"; then
    say "starting SITREP on port $local_port (log: $STATE/launch.log)"
    (cd "$HERE" && exec python3 sitrep.py --port "$local_port") >> "$STATE/launch.log" 2>&1 &
    server=$!
    # Half a minute for it to answer, by the clock as --wait's is. A slow
    # start (a Pi reading a long saved state) is said, not passed over: the
    # browser opens on a page that may not be there yet. (SITREP_START_SECONDS
    # is for the tests.)
    patience="${SITREP_START_SECONDS:-30}"
    answered=0
    until=$((SECONDS + patience))
    while :; do
        answers "$url" && { answered=1; break; }
        kill -0 "$server" 2>/dev/null || { say "SITREP stopped as it started; see $STATE/launch.log" >&2; exit 1; }
        [ "$SECONDS" -ge "$until" ] && break
        sleep 0.5
    done
    [ $answered -eq 1 ] || say "SITREP has not answered at $url after $patience seconds; opening it anyway (log: $STATE/launch.log)" >&2
fi
stop_server() {
    if [ -n "$server" ] && kill -0 "$server" 2>/dev/null; then
        kill "$server" 2>/dev/null
        wait "$server" 2>/dev/null
    fi
}
trap stop_server EXIT
trap 'exit 130' INT TERM

"$browser" "${flags[@]}" >> "$STATE/browser.log" 2>&1
