#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Jarvis conversation - a small local model, through Ollama. Free, offline,
# no account, no card, nothing sent anywhere.
#
#   bash mac/setup_jarvis_chat.sh            asks before the download
#   bash mac/setup_jarvis_chat.sh --yes      no question
#   bash mac/setup_jarvis_chat.sh --small    llama3.2:1b (1.3 GB) instead of 3b (2.0 GB)
#
# The bridge already answers device commands without any of this. This step only
# adds conversation: anything that is not a command goes to the model, and the
# console speaks the answer in the same voice.
#
# Ollama itself is free and open source: https://ollama.com/download
# ---------------------------------------------------------------------------
set -euo pipefail

MODEL="llama3.2:3b"
SIZE="2.0 GB"
YES=0
for a in "$@"; do
  case "$a" in
    --yes|-y) YES=1 ;;
    --small) MODEL="llama3.2:1b"; SIZE="1.3 GB" ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "unknown option: $a"; exit 1 ;;
  esac
done

echo "== jarvis conversation =="
echo "model: $MODEL, about $SIZE, free, no account, no card"

if ! command -v curl >/dev/null 2>&1; then
  echo "curl is missing, which is unusual on a Mac. Install the Xcode Command Line Tools:"
  echo "  xcode-select --install"
  exit 1
fi

ollama_up() {
  curl -s --max-time 2 http://127.0.0.1:11434/api/version >/dev/null 2>&1
}

# ---- 1. ollama itself
if ! command -v ollama >/dev/null 2>&1; then
  echo
  echo "==> ollama is not installed"
  if command -v brew >/dev/null 2>&1; then
    echo "homebrew is here, so this installs ollama with it. It is a small download."
    brew install ollama
  else
    echo "homebrew is not here, and the ollama app is the simplest way in."
    echo "It is free: https://ollama.com/download/mac"
    echo "Download it, open it once, let it sit in the menu bar, then run this again:"
    echo "  bash mac/setup_jarvis_chat.sh"
    exit 1
  fi
fi

# ---- 2. the server, running in the background
if ! ollama_up; then
  echo "==> starting the local server"
  if command -v brew >/dev/null 2>&1 && brew list --formula ollama >/dev/null 2>&1; then
    brew services start ollama >/dev/null 2>&1 || true
  fi
  if ! ollama_up; then
    nohup ollama serve >"${TMPDIR:-/tmp}/ollama.log" 2>&1 &
  fi
  for i in $(seq 1 30); do
    ollama_up && break
    sleep 1
  done
fi
if ! ollama_up; then
  echo "the local server did not come up. Try opening the Ollama app once, then run this again."
  exit 1
fi
echo "server: up on 127.0.0.1:11434"

# ---- 3. the model, with its size said out loud first
if ollama list 2>/dev/null | awk '{print $1}' | grep -qx "$MODEL"; then
  echo "model: $MODEL is already here, nothing to download"
else
  echo
  echo "==> this pulls $MODEL once, about $SIZE, into ~/.ollama"
  echo "    it stays on this Mac, and you can delete it with: ollama rm $MODEL"
  if [ "$YES" -ne 1 ]; then
    if [ -t 0 ]; then
      printf "continue? [y/N] "
      read -r GO
      case "$GO" in y|Y|yes|YES) ;; *) echo "stopped, nothing was downloaded"; exit 0 ;; esac
    else
      echo "not a terminal, so it stopped here. Run it from a terminal, or add --yes"
      exit 1
    fi
  fi
  ollama pull "$MODEL"
fi

# ---- 4. one real answer, so the last word is proof rather than a promise
echo
echo "==> asking it something, for real"
REPLY=$(curl -s --max-time 120 http://127.0.0.1:11434/api/chat -d "{
  \"model\": \"$MODEL\",
  \"stream\": false,
  \"messages\": [
    {\"role\": \"system\", \"content\": \"You are Jarvis, the voice of a home console running on this Mac. One or two short sentences, plain spoken English, no lists, no markdown.\"},
    {\"role\": \"user\", \"content\": \"In one sentence, what are you?\"}
  ],
  \"options\": {\"temperature\": 0.7, \"num_predict\": 80}
}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["message"]["content"].strip())' 2>/dev/null || true)
if [ -n "$REPLY" ]; then
  echo "it said: $REPLY"
else
  echo "the model is pulled but did not answer just now. The bridge will say so too rather than pretend."
fi

echo
echo "Done. Restart the bridge to pick it up:"
echo "  Ctrl-C in the bridge window, then: bash mac/start.sh"
echo "Then ask the console something that is not a command, for example: how do i fix a slow wifi?"
