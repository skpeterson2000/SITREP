#!/bin/bash
# dump978 on this unit: the 978 MHz UAT decoder DarkStar reads, on its
# JSON port, 30979. dump978-fa, FlightAware's, which no Debian release
# carries: it is built here from FlightAware's source at a release tag,
# as FlightAware's own package, and installed with apt.
#
#   suite/install-dump978.sh                    asks before each step
#   suite/install-dump978.sh --serial 00000978  the dongle it decodes on
#   suite/install-dump978.sh --lan              its ports open to the network,
#                                               for DarkStar on another machine
#   suite/install-dump978.sh --tag v11.1        another release of dump978
#   suite/install-dump978.sh --yes              answers yes to every question
#   suite/install-dump978.sh --dry-run          says every step, runs none
#
# Its settings, /etc/default/dump978-fa, are written before the package
# goes in and kept by it, so it never starts on whatever dongle comes
# first: it is enabled only once it has a dongle by serial number, on the
# unit's word. The build takes a few minutes on a Pi 5, and wants more
# than 1 GB of memory. FlightAware's web map (skyaware978) is left out;
# DarkStar is the map. Debian, Ubuntu and Raspberry Pi OS.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$HERE/lib.sh"

SERIAL=""
LAN=0
TAG="v11.1"
WORK="$HOME/dump978"
while [ $# -gt 0 ]; do
    if common_option "$1"; then shift; continue; fi
    case "$1" in
        --serial) SERIAL="${2:?--serial wants the dongle serial number}"; shift ;;
        --lan) LAN=1 ;;
        --tag) TAG="${2:?--tag wants a release, such as v11.1}"; shift ;;
        --dir) WORK="${2:?--dir wants a folder}"; shift ;;
        -h|--help) sed -n '2,/^set -u$/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "install-dump978.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done
PKG="dump978-fa"
CONF="$ETC/default/$PKG"
SRC="$WORK/source"            # the package build leaves its .deb files beside this, in $WORK
VERSION="${TAG#v}"
HOST="127.0.0.1:"
[ "$LAN" -eq 1 ] && HOST=""

echo ""
echo "  dump978 - 978 MHz UAT, for DarkStar"
echo ""
if ! debian; then
    bad "this is not a Debian, Ubuntu or Raspberry Pi OS machine"
    exit 1
fi

installed="$(dpkg-query -W -f '${Version}' "$PKG" 2>/dev/null || true)"
if [ "$installed" = "$VERSION" ]; then
    ok "dump978-fa $VERSION is installed"
else
    [ -n "$installed" ] && miss "dump978-fa $installed is installed; $VERSION is asked for"
    MODULE="$(first_available soapysdr-module-rtlsdr soapysdr0.8-module-rtlsdr)"
    packages git build-essential fakeroot debhelper libboost-program-options-dev libboost-regex-dev \
             libboost-filesystem-dev libsoapysdr-dev "$MODULE" rtl-sdr || exit 1

    if [ "$DRY" -eq 0 ] && [ ! -d "$WORK" ]; then mkdir -p "$WORK"; fi
    # Kept at a release tag, so it is fetched, never pulled.
    if [ -d "$SRC/.git" ]; then
        ok "dump978's source is at $SRC"
    else
        checkout "$SRC" "$DUMP978_URL" "dump978's source" || exit 1
    fi
    if [ "$DRY" -eq 0 ] && [ -n "$(git -C "$SRC" status --porcelain --untracked-files=no)" ]; then
        bad "$SRC has changes of its own; left as it is"
        exit 1
    fi
    if ask "Put the source at release $TAG?"; then
        run git -C "$SRC" fetch --tags origin || { bad "could not fetch $DUMP978_URL"; exit 1; }
        run git -C "$SRC" checkout --detach "$TAG" || { bad "dump978 has no release $TAG"; exit 1; }
    else
        say "Left out."; exit 1
    fi

    say "Building dump978-fa $VERSION as FlightAware's package: a few minutes on a Pi 5."
    if ! ask "Build it now?"; then say "Left out."; exit 1; fi
    if [ "$DRY" -eq 1 ]; then
        echo "  +  cd $SRC && dpkg-buildpackage -b -uc -us"
    else
        ( cd "$SRC" && run dpkg-buildpackage -b -uc -us ) || { bad "the build stopped; its message is above"; exit 1; }
    fi
fi

# The settings, written before the package is installed (it keeps a
# settings file it finds), and rewritten only when they differ.
echo ""
NOW="$(sed -n 's/.*serial=\([^ ",]*\).*/\1/p' "$CONF" 2>/dev/null | head -1)"
DEVICE="$(choose_dongle "dump978 (978 MHz)" "$SERIAL")"
[ -z "$DEVICE" ] && DEVICE="$NOW"
ENABLED=no
if [ -n "$DEVICE" ]; then
    users="$(dongle_user "$DEVICE" dump978)"
    [ -n "$users" ] && miss "dongle $DEVICE is set for $users too; two programs cannot share one"
    if grep -qs '^ENABLED=yes' "$CONF"; then
        ENABLED=yes
    elif ask "Start dump978 now and at every boot, on dongle $DEVICE?"; then
        ENABLED=yes
    fi
    RECEIVER="--sdr driver=rtlsdr,serial=$DEVICE --format CS8"
else
    miss "no dongle given; dump978 will be installed but will not start"
    say "Give it one by serial number:  suite/install-dump978.sh --serial <serial>"
    list="$(dongles)"
    [ -n "$list" ] && say "Plugged in now: $(echo "$list" | tr '\n' ' ')"
    RECEIVER="--sdr driver=rtlsdr --format CS8"
fi
WANT="# dump978-fa's settings, written by suite/install-dump978.sh.
# It starts only with ENABLED=yes; DarkStar reads its JSON port, 30979.
ENABLED=$ENABLED
RECEIVER_OPTIONS=\"$RECEIVER\"
DECODER_OPTIONS=\"\"
NET_OPTIONS=\"--raw-port ${HOST}30978 --json-port ${HOST}30979\""
changed=0
if [ -f "$CONF" ] && [ "$(cat "$CONF")" = "$WANT" ]; then
    ok "its settings ($CONF) are as they should be"
else
    changed=1
    say "Its settings, $CONF:"
    printf '%s\n' "$WANT" | sed 's/^/       /'
    if [ "$DRY" -eq 1 ]; then
        echo "  +  sudo tee $CONF"
    else
        [ -f "$CONF" ] && run sudo cp -p "$CONF" "$CONF.bak-suite"
        printf '%s\n' "$WANT" | run sudo tee "$CONF" >/dev/null || exit 1
    fi
fi
if [ "$LAN" -eq 1 ]; then
    say "Its ports answer the whole network: DarkStar on another machine sets"
    say "[feeds.uat_978] host to this unit's address."
fi

if [ "$installed" != "$VERSION" ]; then
    DEB="$WORK/${PKG}_${VERSION}_$(dpkg --print-architecture).deb"
    if ask "Install dump978-fa $VERSION with apt (sudo)?"; then
        run sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
            -o Dpkg::Options::=--force-confold "$DEB" || { bad "apt could not install $DEB"; exit 1; }
        changed=1
    else
        say "Left out. Install it later:  sudo apt-get install $DEB"
        exit 1
    fi
fi

if [ "$ENABLED" = yes ] && [ "$changed" -eq 1 ]; then
    run sudo systemctl enable "$PKG" || true
    run sudo systemctl restart "$PKG" || bad "dump978 did not start; journalctl -u $PKG says why"
elif [ "$ENABLED" = yes ]; then
    ok "dump978 runs on dongle $DEVICE"
fi
if [ -e /sys/module/dvb_usb_rtl28xxu ]; then
    say "The TV driver still holds the dongles until the unit restarts once (rtl-sdr has put it aside)."
fi
echo ""
say "DarkStar reads it at [feeds.uat_978], port 30979."
echo ""
