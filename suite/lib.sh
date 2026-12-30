# The suite's installers share these: setup.sh, install-songbird.sh and
# install-op25.sh. The suite/ folder is kept the same in SITREP and
# DarkStar, so a unit setting up either is offered the same companions
# (Scott, 2026-12-12: "all the dependencies (RAVEN, OP25, etc) are offered
# on each unit setting up one of the programs from the suite").
#
# Every step is said before it runs ("+ the command"), and asked first:
# --yes answers yes, --dry-run shows every step and runs none, and with no
# keyboard (a script, a pipe) nothing is installed without --yes.

SUITE_BASE="${SUITE_GIT_BASE:-https://github.com/skpeterson2000}"
BOATBOD_URL="${SUITE_BOATBOD_URL:-https://github.com/boatbod/op25}"
DUMP978_URL="${SUITE_DUMP978_URL:-https://github.com/flightaware/dump978}"
# Where the system's settings and the USB devices are read; the test
# points these at folders of its own.
ETC="${SUITE_ETC:-/etc}"
SYSFS="${SUITE_SYSFS:-/sys/bus/usb/devices}"
DRY=0
YES=0

say()  { echo "  $*"; }
ok()   { echo "  [ ok ]  $*"; }
miss() { echo "  [miss]  $*"; }
bad()  { echo "  [FAIL]  $*" >&2; }

# Say a command, then run it (not in a dry run).
run() {
    echo "  +  $*"
    [ "$DRY" -eq 1 ] && return 0
    "$@"
}

# A yes-or-no question, yes unless the answer starts with n. --yes answers
# yes; a dry run answers yes, to show every step; with no keyboard, no.
ask() {
    if [ "$YES" -eq 1 ]; then return 0; fi
    if [ "$DRY" -eq 1 ]; then echo "  ?  $1 [Y/n] (dry run: yes)"; return 0; fi
    if [ ! -t 0 ]; then echo "  ?  $1 - not asked, no keyboard here (--yes answers yes)"; return 1; fi
    local a
    read -r -p "  ?  $1 [Y/n] " a
    case "$a" in [nN]*) return 1 ;; *) return 0 ;; esac
}

debian() { command -v apt-get >/dev/null 2>&1 && command -v dpkg >/dev/null 2>&1; }

# Of the packages named, the ones not installed.
missing_packages() {
    local p
    for p in "$@"; do
        dpkg -s "$p" >/dev/null 2>&1 || printf '%s ' "$p"
    done
}

# Of the package names given, the first apt has: a package that is named
# differently in different releases (soapysdr-module-rtlsdr, which
# bookworm calls soapysdr0.8-module-rtlsdr).
first_available() {
    local p
    for p in "$@"; do
        if apt-cache show "$p" >/dev/null 2>&1; then echo "$p"; return 0; fi
    done
    echo "$1"
}

# Install the packages named that are missing, asking first. APT_QUIET=1
# answers the packages' own questions with their defaults, for a package
# whose settings the script makes itself; APT_LEAN=1 leaves out what it
# only recommends (dump1090's web server: DarkStar is the map).
APT_QUIET=0
APT_LEAN=0
packages() {
    local want env=() opts=(-y)
    want="$(missing_packages "$@")"
    if [ -z "$want" ]; then ok "packages: $* already installed"; return 0; fi
    miss "packages not installed: $want"
    [ "$APT_QUIET" -eq 1 ] && env=(DEBIAN_FRONTEND=noninteractive)
    [ "$APT_LEAN" -eq 1 ] && opts+=(--no-install-recommends)
    if ask "Install them with apt (sudo)?"; then
        # shellcheck disable=SC2086
        run sudo ${env[@]+"${env[@]}"} apt-get install "${opts[@]}" $want || { bad "apt could not install $want"; return 1; }
    else
        say "Left out. Install them yourself: sudo apt-get install $want"
        return 1
    fi
}

# Whether this unit can read a repository. A private one needs the unit
# signed in to GitHub; git is never let ask for a password here.
reachable() {
    if [ "$DRY" -eq 1 ]; then echo "  +  git ls-remote $1 (dry run: not asked)"; return 0; fi
    GIT_TERMINAL_PROMPT=0 git ls-remote "$1" HEAD >/dev/null 2>&1
}

private_help() {
    bad "this unit cannot read $1"
    say "It is a private repository, so the unit needs a GitHub sign-in that may read it,"
    say "as the OP25 Pi has:  gh auth login   then   gh auth setup-git"
    say "and run this again."
}

# A checkout at dir from url: cloned when there is none, brought up to date
# when there is one with nothing changed, and left alone when it has
# changes of its own or is not a checkout at all.
checkout() {
    local dir="$1" url="$2" name="$3"
    if [ -d "$dir/.git" ]; then
        if [ -n "$(git -C "$dir" status --porcelain --untracked-files=no 2>/dev/null)" ]; then
            miss "$name at $dir has changes of its own; left as it is"
            return 0
        fi
        ok "$name is at $dir"
        if ask "Bring $name up to date (git pull)?"; then
            run git -C "$dir" pull --ff-only || { bad "could not update $dir"; return 1; }
        fi
        return 0
    fi
    if [ -e "$dir" ]; then
        bad "$dir is there but is not a git checkout; move it aside and run this again"
        return 1
    fi
    if ! reachable "$url"; then private_help "$url"; return 1; fi
    if ask "Fetch $name into $dir (git clone)?"; then
        run git clone "$url" "$dir" || { bad "could not clone $url"; return 1; }
    else
        say "Left out."
        return 1
    fi
}

# The options every installer takes; the rest are each script's own.
common_option() {
    case "$1" in
        --yes|-y) YES=1 ;;
        --dry-run) DRY=1 ;;
        *) return 1 ;;
    esac
}

# --- the dongles ---

# The RTL-SDR dongles plugged in, a serial number to a line, read from
# what the kernel says of them: no dongle is opened, so one in use by OP25
# or SongBird is not disturbed.
dongles() {
    local d
    for d in "$SYSFS"/*; do
        [ -f "$d/idVendor" ] && [ -f "$d/idProduct" ] || continue
        [ "$(cat "$d/idVendor")" = "0bda" ] || continue
        case "$(cat "$d/idProduct")" in 2832|2838) ;; *) continue ;; esac
        cat "$d/serial" 2>/dev/null || echo "(no serial)"
    done
}

# What on this unit is set to use a dongle: SongBird's service, OP25's
# dongles, the two ADS-B decoders. Read from their settings, never asked
# of the dongle.
dongle_user() {
    local s="$1" but="${2:-}" users="" u out=""
    [ -n "$s" ] || return 0
    # raven.service: SongBird's unit under the name it had until 2026-12-30.
    if grep -qs "rtl:$s" "$HOME/.config/systemd/user/songbird.service" "$HOME/.config/systemd/user/raven.service"; then
        users="$users, SongBird"
    fi
    grep -qs "\"$s\"" "$HOME/op25/op25/gr-op25_repeater/apps/dongles.json" && users="$users, OP25's dongles.json"
    grep -qs "^DEVICE=\"\{0,1\}$s\"\{0,1\}\$" "$ETC/default/dump1090-mutability" && users="$users, dump1090"
    grep -qs "serial=$s[ \",]" "$ETC/default/dump978-fa" && users="$users, dump978"
    # Leave out the program asking (the second argument).
    IFS=',' read -r -a u <<< "${users#, }"
    for users in ${u[@]+"${u[@]}"}; do
        users="${users# }"
        [ -n "$users" ] && [ "$users" != "$but" ] && out="$out, $users"
    done
    echo "${out#, }"
}

# The dongles plugged in, on one line, each with what is set to use it:
# "73795933 (SongBird), 56308745". The second argument is left out as a user.
dongles_said() {
    local s u out=""
    while read -r s; do
        [ -n "$s" ] || continue
        u="$(dongle_user "$s" "${1:-}")"
        out="$out, $s${u:+ ($u)}"
    done <<< "$(dongles)"
    echo "${out#, }"
}

# The dongle for a decoder: the serial given, else one asked for from those
# plugged in, else none (the caller says what to do about it).
choose_dongle() {
    local what="$1" given="$2" list n=0 s a
    if [ -n "$given" ]; then echo "$given"; return 0; fi
    list="$(dongles)"
    if [ "$YES" -eq 1 ] || [ "$DRY" -eq 1 ] || [ ! -t 0 ] || [ -z "$list" ]; then return 0; fi
    {
        echo "     The dongles plugged in, for $what:"
        while read -r s; do
            n=$((n + 1))
            u="$(dongle_user "$s")"
            echo "       $n  $s${u:+   (set for $u)}"
        done <<< "$list"
    } >&2
    read -r -p "  ?  Which (a number, or Enter for none): " a
    case "$a" in
        ''|*[!0-9]*) return 0 ;;
    esac
    sed -n "${a}p" <<< "$list"
}
