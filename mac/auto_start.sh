#!/bin/zsh
# Starts My Attic by itself when the iPhone and the archive disk are both connected.
#   auto_start.sh on | off | status     switch it on or off
#   auto_start.sh check                 run by macOS every 30 seconds and whenever a disk appears
set -u
SELF="${0:A}"
APP="${SELF%%/Contents/*}"; [[ "$APP" == *.app ]] || APP="$HOME/Applications/My Attic.app"     # the app this script came with
SUPPORT="${WA_SUPPORT:-$HOME/Library/Application Support/WA Backup}"
AGENT="$HOME/Library/LaunchAgents/app.wabackup.autostart.plist"
LABEL="app.wabackup.autostart"
HANDLED="$SUPPORT/auto-handled"        # exists while this connection has already been dealt with
SUCCESS="$SUPPORT/last-success"        # touched by the engine after every finished backup
MIN_HOURS=12                           # charging the phone from the Mac should not start one each time

phone_connected() { [[ -n "${WA_TEST_PHONE:-}" ]] && return $((1 - WA_TEST_PHONE)); /usr/sbin/ioreg -p IOUSB -w0 | /usr/bin/grep -q '+-o iPhone'; }
disk_connected() {
  [[ -n "${WA_TEST_DISK:-}" ]] && return $((1 - WA_TEST_DISK))
  local image; image=$(/usr/bin/plutil -extract disk_image raw "$SUPPORT/settings.json" 2>/dev/null) || return 1
  [[ -n "$image" && -e "$image" ]]
}
launch() { if [[ -n "${WA_TEST_PHONE:-}" ]]; then echo started; else /usr/bin/open "$APP"; fi; }

case "${1:-}" in
  check)
    if ! phone_connected || ! disk_connected; then rm -f "$HANDLED"; exit 0; fi
    [[ -e "$HANDLED" ]] && exit 0
    touch "$HANDLED"
    [[ -n $(/usr/bin/find "$SUCCESS" -mmin -$((MIN_HOURS * 60)) 2>/dev/null) ]] && exit 0
    touch "$SUPPORT/start-now"         # the app looks for this file and starts the backup
    launch ;;
  on)
    mkdir -p "${AGENT:h}" "$SUPPORT"
    phone_connected && disk_connected && touch "$HANDLED"   # begin with the next connection, not this one
    cat > "$AGENT" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/zsh</string><string>$SELF</string><string>check</string></array>
  <key>StartInterval</key><integer>30</integer>
  <key>StartOnMount</key><true/>
  <key>ProcessType</key><string>Background</string>
</dict></plist>
PLIST
    /bin/launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
    /bin/launchctl bootstrap "gui/$(id -u)" "$AGENT" && echo on ;;
  off)
    /bin/launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
    rm -f "$AGENT" "$HANDLED" "$SUPPORT/start-now"; echo off ;;
  status) [[ -e "$AGENT" ]] && echo on || echo off ;;
  look)                                # what the app shows: phone, disk, time of the last backup
    phone_connected && p=1 || p=0; disk_connected && d=1 || d=0
    echo "$p $d $(/usr/bin/stat -f %m "$SUCCESS" 2>/dev/null || echo 0)" ;;
  *) echo "Usage: auto_start.sh on | off | status | look | check"; exit 1 ;;
esac
