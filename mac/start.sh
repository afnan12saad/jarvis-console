#!/bin/bash
# Jarvis bridge. One script, one process, both devices.
# Run it with:  bash mac/start.sh   (from the repo root)
cd "$(dirname "$0")" || exit 1
echo "== jarvis bridge =="

PY=python3
if ! command -v $PY >/dev/null 2>&1; then
  echo "python3 is not here. Install it once from python.org, then run this again."
  exit 1
fi
echo "python: $($PY -V 2>&1)"

if [ ! -d .venv ]; then
  $PY -m venv .venv || { echo "could not make a virtual env"; exit 1; }
fi
if ! ./.venv/bin/python -c "import samsungtvws" >/dev/null 2>&1; then
  echo "installing the tv library once, free, small"
  ./.venv/bin/pip install --quiet --upgrade pip >/dev/null 2>&1
  ./.venv/bin/pip install --quiet samsungtvws || { echo "the install failed, check the internet once and run again"; exit 1; }
fi

ADB=""
for p in /opt/homebrew/bin/adb /usr/local/bin/adb "$HOME/Library/Android/sdk/platform-tools/adb" "$HOME/platform-tools/adb"; do
  if [ -x "$p" ]; then ADB="$p"; break; fi
done
if [ -z "$ADB" ] && command -v adb >/dev/null 2>&1; then ADB=$(command -v adb); fi

if [ -z "$ADB" ]; then
  echo
  echo "adb is not installed, so the phone part cannot work yet."
  echo "It is free from Google: https://developer.android.com/tools/releases/platform-tools"
  echo "Unzip it, move the folder to your home folder as ~/platform-tools, then run this again."
  echo "The tv part will still start below."
  echo
fi

# config lives beside this script, so a clone keeps its own settings
CFG="$(pwd)/config.json"
OLDCFG="$HOME/jarvis/config.json"
if [ ! -f "$CFG" ] && [ -f "$OLDCFG" ]; then CFG="$OLDCFG"; fi
HOST=$("./.venv/bin/python" - "$CFG" <<'PY'
import json, os, sys
try:
    with open(sys.argv[1]) as fh:
        print(json.load(fh).get("tv_host", ""))
except Exception:
    print("")
PY
)

if [ -z "$HOST" ]; then
  echo "looking for the tv on this network"
  SCANOUT=$(mktemp)
  ./.venv/bin/python jarvis_bridge.py --scan | tee "$SCANOUT"
  FOUND=$(grep -E '^[0-9]{1,3}(\.[0-9]{1,3}){3}' "$SCANOUT" | head -1 | awk '{print $1}')
  rm -f "$SCANOUT"
  if [ -n "$FOUND" ]; then
    HOST="$FOUND"
    echo "found the tv at $HOST, saving it"
    ./.venv/bin/python - "$CFG" "$HOST" <<'PY'
import json, os, sys
path, host = sys.argv[1], sys.argv[2]
cfg = {}
if os.path.exists(path):
    try:
        cfg = json.load(open(path))
    except Exception:
        cfg = {}
cfg["tv_host"] = host
os.makedirs(os.path.dirname(path), exist_ok=True)
json.dump(cfg, open(path, "w"), indent=2)
PY
  else
    echo "no tv answered. The phone part will still work."
    echo "Turn the tv on, on the same wifi, and run this again, or put its IP in $CFG as tv_host."
  fi
fi

# First run: offer the optional phone PIN, hidden, and never touch a config that exists.
if [ ! -f "$CFG" ] && [ -t 0 ]; then
  echo
  echo "Optional: your phone's lock PIN, so the bridge can unlock the phone for you."
  echo "It is written to $CFG on this Mac only, readable by you alone, and never sent anywhere."
  printf "PIN, hidden, or press Enter to skip: "
  stty -echo 2>/dev/null
  read -r JARVIS_PIN
  stty echo 2>/dev/null
  echo
  if [ -n "$JARVIS_PIN" ]; then
    ./.venv/bin/python - "$CFG" "$JARVIS_PIN" <<'PY'
import json, os, sys
path, pin = sys.argv[1], sys.argv[2]
cfg = {}
if os.path.exists(path):
    try:
        with open(path) as fh:
            cfg = json.load(fh)
    except Exception:
        cfg = {}
cfg["phone_pin"] = pin
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as fh:
    json.dump(cfg, fh, indent=2)
    fh.write("\n")
os.chmod(path, 0o600)
PY
    echo "saved, only you can read it. Remove the phone_pin line any time to undo."
  else
    echo "skipped. The bridge can still wake the phone and clear a swipe lock."
  fi
fi

if [ ! -f "$HOME/.jarvis/voice/jarvis_say.py" ]; then
  echo
  echo "The offline voice is not installed yet, so the console will use the browser voice and say so."
  echo "To install it once, free: bash mac/setup_jarvis_voice.sh"
fi

if ! command -v ollama >/dev/null 2>&1; then
  echo
  echo "The conversation model is not installed, so a question will say so out loud."
  echo "To add it once, free, about 2 GB: bash mac/setup_jarvis_chat.sh"
fi

echo
echo "starting. leave this window open. Ctrl-C stops it."
echo "open http://localhost:8765 on this Mac, or http://<this-mac-ip>:8765 on the phone."
echo
sleep 1
# The app sets JARVIS_NO_OPEN when it is starting the bridge itself (at login,
# or before it opens the page once), so the browser is not opened twice.
if [ "${JARVIS_NO_OPEN:-0}" != "1" ]; then
  open "http://localhost:8765" >/dev/null 2>&1 &
fi
exec ./.venv/bin/python jarvis_bridge.py ${HOST:+--host "$HOST"}
