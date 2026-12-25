#!/bin/bash
# ---------------------------------------------------------------------------
# Jarvis as an app: double click it, no Terminal window, nothing in the Dock.
#
#   bash mac/install_jarvis_app.sh                  uses the folder this script is in
#   bash mac/install_jarvis_app.sh --folder ~/jarvis
#   bash mac/install_jarvis_app.sh --no-login       app only, no login item
#   bash mac/install_jarvis_app.sh --remove         undo everything
#
# What it does:
#   1. builds Jarvis.app into /Applications (or ~/Applications if that is not writable)
#   2. the app starts the bridge in the background and opens the console, and if the
#      bridge is already running it just opens the console
#   3. registers a LaunchAgent so the bridge also starts, silently, at login
#
# Nothing is downloaded, nothing is paid, nothing leaves the Mac.
# ---------------------------------------------------------------------------
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
LABEL="com.jarvis.console"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
FOLDER="$ROOT"
DO_LOGIN=1
REMOVE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --folder) shift; FOLDER="${1:-}";;
    --no-login) DO_LOGIN=0;;
    --remove) REMOVE=1;;
    -h|--help) sed -n '2,20p' "$0"; exit 0;;
    *) echo "unknown option: $1"; exit 1;;
  esac
  shift
done

FOLDER="${FOLDER/#\~/$HOME}"
APPS="${JARVIS_APPS_DIR:-}"
if [ -z "$APPS" ]; then
  if [ -w /Applications ]; then APPS="/Applications"; else APPS="$HOME/Applications"; fi
fi
APP="$APPS/Jarvis.app"

if [ "$REMOVE" -eq 1 ]; then
  launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || launchctl unload -w "$PLIST" >/dev/null 2>&1 || true
  rm -f "$PLIST"
  rm -rf "$APP"
  echo "Removed:"
  echo "  $APP"
  echo "  $PLIST"
  echo "The jarvis folder and your config are untouched. A bridge that is running now"
  echo "keeps running until you quit it; the app was only the switch that started it."
  exit 0
fi

if [ ! -f "$FOLDER/mac/start.sh" ]; then
  echo "No mac/start.sh in $FOLDER. Point me at the folder that holds it:"
  echo "  bash mac/install_jarvis_app.sh --folder ~/Downloads/jarvis"
  exit 1
fi

echo "==> building $APP"
mkdir -p "$APPS"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat >"$APP/Contents/Info.plist" <<'PLIST_TEMPLATE'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>Jarvis</string>
    <key>CFBundleDisplayName</key>
    <string>Jarvis</string>
    <key>CFBundleIdentifier</key>
    <string>com.jarvis.console</string>
    <key>CFBundleExecutable</key>
    <string>Jarvis</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleVersion</key>
    <string>1.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>LSMinimumSystemVersion</key>
    <string>11.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <!-- no Dock icon, no menu bar: this app is a switch, not a window -->
    <key>LSUIElement</key>
    <true/>
</dict>
</plist>
PLIST_TEMPLATE
cat >"$APP/Contents/MacOS/Jarvis" <<'LAUNCHER'
#!/bin/bash
# Jarvis: one click. Start the bridge if it is not already running, then open
# the console. Nothing opens a Terminal window and nothing sits in the Dock.
#
#   Jarvis            start it and open http://localhost:8765
#   Jarvis --quiet    start it, do not open a browser (used at login)
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
RES="$HERE/../Resources"
APP_HOME="$(cat "$RES/home.txt" 2>/dev/null || echo "$HOME/jarvis")"
LOG_DIR="$HOME/Library/Logs"
LOG="$LOG_DIR/Jarvis.log"
PORT=8765
URL="http://localhost:$PORT"

QUIET=0
[ "${1:-}" = "--quiet" ] && QUIET=1

mkdir -p "$LOG_DIR" 2>/dev/null
log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >>"$LOG" 2>/dev/null; }

# is a bridge answering on the port right now?
up() { curl -s --max-time 2 "$URL/api/state" >/dev/null 2>&1; }

# is something holding the port without answering?
busy() { [ -n "$(lsof -nP -iTCP:$PORT -sTCP:LISTEN 2>/dev/null)" ]; }

say() {  # a real dialog, only when a person is there to see it
  [ "$QUIET" -eq 1 ] && return 0
  /usr/bin/osascript -e "display alert \"Jarvis\" message \"$1\"" >/dev/null 2>&1 || true
}

OPEN_CMD="${JARVIS_OPEN:-/usr/bin/open}"

open_console() {
  [ "$QUIET" -eq 1 ] && return 0
  "$OPEN_CMD" "$URL" >/dev/null 2>&1 || true
}

if up; then
  log "bridge already running, opening the console"
  open_console
  exit 0
fi

if busy; then
  log "port $PORT is held by something that does not answer /api/state"
  say "Something else is using port $PORT. Quit it and click Jarvis again."
  exit 1
fi

if [ ! -f "$APP_HOME/mac/start.sh" ]; then
  log "no start.sh at $APP_HOME/mac"
  say "The jarvis folder was not found at $APP_HOME. Move it back there, or reinstall with mac/install_jarvis_app.sh."
  exit 1
fi

log "starting the bridge from $APP_HOME"
cd "$APP_HOME" || exit 1
JARVIS_NO_OPEN=1 nohup /bin/bash mac/start.sh >>"$LOG" 2>&1 &

for _ in $(seq 1 90); do
  up && break
  sleep 1
done

if up; then
  log "bridge is up"
  open_console
else
  log "bridge did not answer within 90 s, see $LOG"
  say "The bridge did not start. Open ~/Library/Logs/Jarvis.log to see why."
fi
LAUNCHER
chmod +x "$APP/Contents/MacOS/Jarvis"
printf '%s\n' "$FOLDER" >"$APP/Contents/Resources/home.txt"

# the console's own icon, when the Mac tools for it are here
if command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1 && [ -f "$HERE/icon-512.png" ]; then
  TMP="$(mktemp -d)"
  ICONSET="$TMP/AppIcon.iconset"
  mkdir -p "$ICONSET"
  for s in 16 32 64 128 256 512; do
    sips -z "$s" "$s" "$HERE/icon-512.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null 2>&1 || true
  done
  for s in 16 32 128 256; do
    d=$((s * 2))
    sips -z "$d" "$d" "$HERE/icon-512.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns" >/dev/null 2>&1 || true
  rm -rf "$TMP"
fi
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true

if [ "$DO_LOGIN" -eq 1 ]; then
  echo "==> registering the silent login item"
  mkdir -p "$HOME/Library/LaunchAgents"
  cat >"$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>$APP/Contents/MacOS/Jarvis</string>
        <string>--quiet</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>ProcessType</key>
    <string>Background</string>
    <key>StandardOutPath</key>
    <string>$HOME/Library/Logs/Jarvis.log</string>
    <key>StandardErrorPath</key>
    <string>$HOME/Library/Logs/Jarvis.log</string>
</dict>
</plist>
PLISTEOF
  launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || launchctl load -w "$PLIST" >/dev/null 2>&1 || true
  if launchctl list "$LABEL" >/dev/null 2>&1; then
    echo "    login item: registered ($LABEL)"
  else
    echo "    login item: could not be registered now, the app still works"
  fi
fi

echo
echo "Done. Jarvis is at:"
echo "  $APP"
echo "Double click it: the bridge starts in the background, the console opens, no Terminal."
echo "If the bridge is already running, a double click just opens the console."
echo "Bridge output and the app's own notes: ~/Library/Logs/Jarvis.log"
echo
echo "To undo everything:"
echo "  bash \"$FOLDER/mac/install_jarvis_app.sh\" --remove"
