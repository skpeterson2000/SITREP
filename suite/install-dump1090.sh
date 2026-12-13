#!/bin/bash
# dump1090 on this unit: the 1090 MHz ADS-B decoder DarkStar reads, on its
# BaseStation port, 30003. dump1090-mutability, from Debian's own archive.
#
#   suite/install-dump1090.sh                    asks before each step
#   suite/install-dump1090.sh --serial 00000102  the dongle it decodes on
#   suite/install-dump1090.sh --lan              its ports open to the network,
#                                                for DarkStar on another machine
#   suite/install-dump1090.sh --yes              answers yes to every question
#   suite/install-dump1090.sh --dry-run          says every step, runs none
#
# The package's own questions are answered for it, so it does not start
# on whatever dongle comes first while it installs: it starts only once it
# has been given a dongle by serial number, on the unit's word. Its web
# map (lighttpd) is left out; DarkStar is the map. Settings live in
# /etc/default/dump1090-mutability, and only the lines this script sets
# are changed there. Debian, Ubuntu and Raspberry Pi OS.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$HERE/lib.sh"

SERIAL=""
LAN=0
while [ $# -gt 0 ]; do
    if common_option "$1"; then shift; continue; fi
    case "$1" in
        --serial) SERIAL="${2:?--serial wants the dongle serial number}"; shift ;;
        --lan) LAN=1 ;;
        -h|--help) sed -n '2,/^set -u$/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "install-dump1090.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done
PKG="dump1090-mutability"
CONF="$ETC/default/$PKG"
BIND="127.0.0.1"
[ "$LAN" -eq 1 ] && BIND=""

echo ""
echo "  dump1090 - 1090 MHz ADS-B, for DarkStar"
echo ""
if ! debian; then
    bad "this is not a Debian, Ubuntu or Raspberry Pi OS machine"
    exit 1
fi

# Installed with its questions answered: not started, on this address.
if ! dpkg -s "$PKG" >/dev/null 2>&1; then
    say "The package would start at once on the first dongle; it is told not to:"
    if [ "$DRY" -eq 1 ]; then
        echo "  +  sudo debconf-set-selections  ($PKG/auto-start false, net-bind-address \"$BIND\")"
    elif ask "Tell the package not to start until it has a dongle (sudo debconf-set-selections)?"; then
        printf '%s\n' "$PKG $PKG/auto-start boolean false" \
                      "$PKG $PKG/net-bind-address string $BIND" | run sudo debconf-set-selections || exit 1
    fi
fi
APT_QUIET=1
APT_LEAN=1
packages "$PKG" rtl-sdr || exit 1

# The settings: only the lines that differ are changed.
setting() {
    local key="$1" value="$2" now
    now="$(sed -n "s/^$key=\"\{0,1\}\([^\"]*\)\"\{0,1\}\$/\1/p" "$CONF" 2>/dev/null | tail -1)"
    if [ -f "$CONF" ] && [ "$now" = "$value" ]; then return 1; fi
    if [ "$DRY" -eq 0 ] && [ -f "$CONF" ] && ! grep -q "^$key=" "$CONF"; then
        printf '%s="%s"\n' "$key" "$value" | run sudo tee -a "$CONF" >/dev/null
    else
        run sudo sed -i "s|^$key=.*|$key=\"$value\"|" "$CONF"
    fi
    return 0
}

echo ""
NOW_DEVICE="$(sed -n 's/^DEVICE="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$CONF" 2>/dev/null | tail -1)"
DEVICE="$(choose_dongle "dump1090 (1090 MHz)" "$SERIAL")"
[ -z "$DEVICE" ] && DEVICE="$NOW_DEVICE"
changed=0
if [ -z "$DEVICE" ]; then
    miss "no dongle given; dump1090 is installed but will not start"
    say "Give it one by serial number:  suite/install-dump1090.sh --serial <serial>"
    list="$(dongles)"
    [ -n "$list" ] && say "Plugged in now: $(echo "$list" | tr '\n' ' ')"
else
    users="$(dongle_user "$DEVICE" dump1090)"
    [ -n "$users" ] && miss "dongle $DEVICE is set for $users too; two programs cannot share one"
    if setting DEVICE "$DEVICE"; then changed=1; else ok "dump1090 decodes on dongle $DEVICE"; fi
fi
if setting NET_BIND_ADDRESS "$BIND"; then changed=1; fi
if [ "$LAN" -eq 1 ]; then
    say "Its ports, 30003 among them, answer the whole network: DarkStar on another"
    say "machine sets [feeds.sbs_1090] host to this unit's address."
fi

if [ -n "$DEVICE" ]; then
    if grep -qs '^START_DUMP1090="\{0,1\}yes' "$CONF"; then
        ok "dump1090 starts at boot"
        if [ "$changed" -eq 1 ] && ask "Restart dump1090 with its new settings?"; then
            run sudo systemctl restart "$PKG" || bad "dump1090 did not restart; journalctl -u $PKG says why"
        fi
    elif ask "Start dump1090 now and at every boot, on dongle $DEVICE?"; then
        setting START_DUMP1090 yes || true
        run sudo systemctl enable "$PKG" || true
        run sudo systemctl restart "$PKG" || bad "dump1090 did not start; journalctl -u $PKG says why"
    fi
fi
if [ -e /sys/module/dvb_usb_rtl28xxu ]; then
    say "The TV driver still holds the dongles until the unit restarts once (rtl-sdr has put it aside)."
fi
echo ""
say "DarkStar reads it at [feeds.sbs_1090], port 30003."
echo ""
