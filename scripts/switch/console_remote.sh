#!/usr/bin/env bash
# Drives the shared test console from the PC: buttons, pictures, and the game's files over sphaira's FTP.
#
# Usage:   console_remote.sh press [STEP...]        presses buttons (BUTTONS[:HOLD_MS[:WAIT_MS]], wait up to 10000), then a picture
#          console_remote.sh watch COUNT GAP [STEP...]   presses, then COUNT pictures GAP seconds apart, joined in sheet.jpg
#          console_remote.sh idle SECONDS           waits; a short press of the left stick every 4 minutes keeps the console awake
#          console_remote.sh skip-cutscene         default for every test: once a level is loaded, PLUS and A ("Skip cutscene")
#          console_remote.sh send-package NEW OLD   card folders on this computer: sends the game files of NEW that differ
#                                                  from OLD, the package that is on the card now. To go back, swap them
#          console_remote.sh send-program | send-arguments "TEXT" | get-log      needs sphaira on the screen
# Needs:   the turn (console_turn.sh start fish in nx-devlink), its agent on USB, ImageMagick for watch.
# Env:     NXDL_FTP_HOST  console address, for the file commands (never commit it); NXDL_FTP_PORT (5000)
#          NX_DEVLINK     folder of the tool (default: ../nx-devlink)
# Output:  outputs/console_remote/: screen.jpg, sheet.jpg, and <timestamp>/ for files. Writes only in /switch/iamfish.
# Example: scripts/switch/console_remote.sh watch 4 10 A:150:3000
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
devlink="${NX_DEVLINK:-$root/../nx-devlink}"
out="$root/outputs/console_remote"
folder="$out/$(date +%Y-%m-%d_%H%M%S)"
KEEP_AWAKE_SECONDS=240
mkdir -p "$out"

agent() { (cd "$devlink" && .venv/bin/python spikes/phase0/host/spike.py --usb "$@"); }
# No limit on the whole time: a console behind a laptop gets about 1.7 MB/s. Gives up when nothing moves for 2 minutes.
transfer() { curl -sS --connect-timeout 30 --speed-limit 1 --speed-time 120 "$@"; }
remote() { echo "ftp://${NXDL_FTP_HOST:?console address}:${NXDL_FTP_PORT:-5000}$1"; }

picture() {
    local file
    file="$(agent screenshot | tail -n 1)"
    cp "$file" "$1"
    echo "$(date +%T) $(agent status | grep application_pid) $1"
}

press() {
    if [[ $# -gt 0 ]]; then agent input "$@" | head -n 1; fi
}

watch() {
    local count="$1" gap="$2" number
    shift 2
    press "$@"
    mkdir -p "$folder"
    for ((number = 1; number <= count; number++)); do
        picture "$folder/$(printf '%02d' "$number").jpg"
        if ((number < count)); then sleep "$gap"; fi
    done
    montage "$folder"/*.jpg -tile 2x -geometry 640x360+4+4 "$out/sheet.jpg"
}

idle() {
    local left="$1" part
    while ((left > 0)); do
        part=$((left < KEEP_AWAKE_SECONDS ? left : KEEP_AWAKE_SECONDS))
        sleep "$part"
        left=$((left - part))
        press LSTICK:60:100
    done
}

# Sends a file, reads it back and compares.
send() {
    mkdir -p "$folder"
    transfer -o "$folder/before-$(basename "$2")" "$(remote "$2")" || true
    transfer -T "$1" "$(remote "$2")"
    transfer -o "$folder/after-$(basename "$2")" "$(remote "$2")"
    cmp "$1" "$folder/after-$(basename "$2")"
    echo "sent and compared: $2 (the earlier one is in $folder)"
}

size_on_card() { transfer -I "$(remote "$1")" | tr -d '\r' | awk 'tolower($1) == "content-length:" {print $2}'; }

# Too large to read back over the network: the size must agree.
send_large() {
    transfer -T "$1" "$(remote "$2")"
    [[ "$(size_on_card "$2")" == "$(stat -c %s "$1")" ]] || { echo "not whole on the card: $2" >&2; return 1; }
    echo "$(date +%T) sent, size agrees: $2"
}

# The description of the package goes last, so that a copy that stopped does not look finished.
send_package() {
    local new="$1/switch/iamfish" old="$2/switch/iamfish" name
    [[ -f "$new/package.txt" && -f "$old/package.txt" ]] || { echo "not card folders: $1 $2" >&2; exit 2; }
    for name in $(cd "$new" && printf '%s\n' obb/* lib/* base.apk manifest.json package.txt); do
        if cmp -s "$new/$name" "$old/$name"; then
            echo "already on the card: $name"
        else
            send_large "$new/$name" "/switch/iamfish/$name"
        fi
    done
}

send_arguments() {
    mkdir -p "$folder"
    printf '%s\n' "$1" >"$folder/arguments.txt"
    send "$folder/arguments.txt" /switch/iamfish/arguments.txt
}

get_log() {
    mkdir -p "$folder"
    transfer -o "$folder/iamfish.log" "$(remote /switch/iamfish/iamfish.log)"
    echo "$folder/iamfish.log"
}

command="${1:?command, see the header}"
shift
case "$command" in
    press) press "$@"; picture "$out/screen.jpg" ;;
    watch) watch "$@" ;;
    idle) idle "$@" ;;
    skip-cutscene) press PLUS:200:2500 A:200:6000; picture "$out/screen.jpg" ;;
    send-package) send_package "${1:?new folder}" "${2:?old folder}" ;;
    send-program) send "$root/build/switch/iamfish.nro" /switch/iamfish/iamfish.nro ;;
    send-arguments) send_arguments "$@" ;;
    get-log) get_log ;;
    *) echo "unknown command: $command" >&2; exit 2 ;;
esac
