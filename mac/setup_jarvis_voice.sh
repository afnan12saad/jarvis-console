#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Jarvis voice - local, offline, free text-to-speech for the MacBook
# Model: Kokoro-82M (Apache-2.0). British male voices. No API keys, no account,
# no card, nothing sent anywhere. Runs on CPU, about 0.3-1s per sentence on
# Apple silicon.
#
# Usage:
#   bash setup_jarvis_voice.sh          # one time: ~415 MB download, ~570 MB on disk
#   ~/.jarvis/voice/say.sh "Good evening, sir."
#   ~/.jarvis/voice/say.sh --tone dry "Congratulations. | You've asked three times."
#   ~/.jarvis/voice/say.sh --tone flat "It's three in the morning, sir."
#
# Tones: calm | dry | flat   (default calm).  Put " | " in the text for a beat.
# Voices: bm_fable (default) bm_george bm_lewis bm_daniel am_michael am_puck
#   ~/.jarvis/voice/say.sh --voice bm_george "Good evening."
# Re-running this script is safe: it keeps the venv and the 338 MB of models,
# rewrites jarvis_say.py, and plays one test line.
# ---------------------------------------------------------------------------
set -euo pipefail

DIR="$HOME/.jarvis/voice"
MODELS="$DIR/models"
mkdir -p "$MODELS"

echo "==> checking python3"
if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found. Install the Xcode Command Line Tools first:"
  echo "  xcode-select --install"
  exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)' || {
  echo "python3 is too old (need 3.9+). Install a newer python3 and rerun."; exit 1; }
python3 -V

echo "==> python environment in $DIR/venv"
python3 -m venv "$DIR/venv"
"$DIR/venv/bin/pip" install --quiet --upgrade pip
"$DIR/venv/bin/pip" install --quiet kokoro-onnx soundfile

echo "==> downloading the voice model (311 MB + 27 MB voices, one time)"
[ -f "$MODELS/kokoro-v1.0.onnx" ] || curl -L --fail --progress-bar \
  -o "$MODELS/kokoro-v1.0.onnx" \
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
[ -f "$MODELS/voices-v1.0.bin" ] || curl -L --fail --progress-bar \
  -o "$MODELS/voices-v1.0.bin" \
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin

cat > "$DIR/jarvis_say.py" <<'JARVIS_PY'
"""Jarvis voice: Kokoro-82M (Apache-2.0) local TTS. Free, offline, no API keys.
British male voices (bm_*). Tone comes from voice choice, pace, pause length and
phrasing - not from pitch shifting.

Put " | " in the text to place a beat (a real pause) before a line lands.
"""
import argparse, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("JARVIS_KOKORO_MODEL", os.path.join(HERE, "models", "kokoro-v1.0.onnx"))
VOICES = os.environ.get("JARVIS_KOKORO_VOICES", os.path.join(HERE, "models", "voices-v1.0.bin"))

# tone -> voice, speed, sentence gap, beat length (for " | "), level
# bm_fable over bm_lewis: same British register, a brighter, more forward voice
# and shorter gaps, so it carries without being loud. JARVIS_VOICE or --voice
# overrides the voice for one line: bm_george, bm_lewis, am_michael, am_puck.
BASE_VOICE = os.environ.get("JARVIS_VOICE", "bm_fable")

TONES = {
    # level, courteous, understated - the default JARVIS register
    "calm":  dict(voice=BASE_VOICE, speed=1.05, gap=0.30, beat=0.45),
    # deadpan: same level delivery, no lift, a real beat before the punch line
    "dry":   dict(voice=BASE_VOICE, speed=1.06, gap=0.28, beat=0.55),
    # completely flat and cold: even pace, short gaps, nothing given away
    "flat":  dict(voice=BASE_VOICE, speed=1.00, gap=0.25, beat=0.40),
}

_cache = {}
def _kokoro():
    if "k" not in _cache:
        from kokoro_onnx import Kokoro
        _cache["k"] = Kokoro(MODEL, VOICES)
    return _cache["k"]


def _sentences(text):
    out, cur = [], ""
    for ch in text:
        cur += ch
        if ch in ".!?":
            out.append(cur.strip()); cur = ""
    if cur.strip():
        out.append(cur.strip())
    return [s for s in out if s]


def _fade(a, sr, ms=8):
    """raised-cosine fade in/out, so no segment starts or stops on a hard edge"""
    n = max(1, int(sr * ms / 1000.0))
    if len(a) < 2 * n:
        return a
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))
    a = a.copy()
    a[:n] *= ramp
    a[-n:] *= ramp[::-1]
    return a


def _segments(text):
    """Split on " | " into segments; each segment splits into sentences."""
    return [seg for seg in text.split("|") if seg.strip()]


def synth(text, tone="calm", voice=None, speed=None, gap=None, beat=None):
    k = _kokoro()
    p = dict(TONES.get(tone, TONES["calm"]))
    if voice: p["voice"] = voice
    if speed: p["speed"] = speed
    if gap is not None: p["gap"] = gap
    if beat is not None: p["beat"] = beat
    sr = 24000
    segs = _segments(text)
    parts = []
    for si, seg in enumerate(segs):
        for i, s in enumerate(_sentences(seg)):
            samples, sr = k.create(s, voice=p["voice"], speed=p["speed"], lang="en-gb")
            samples = _fade(np.asarray(samples, dtype=np.float32), sr)
            if parts:
                g = p["gap"] if i else p["beat"]
                parts.append(np.zeros(int(g * sr), dtype=np.float32))
            parts.append(samples)
    audio = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
    audio = audio * float(p.get("gain", 1.0))
    peak = float(np.abs(audio).max()) or 1.0
    if peak > 0.89:
        audio = audio * (0.89 / peak)
    return audio, sr, p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?")
    ap.add_argument("--text-file")
    ap.add_argument("--tone", default="calm", choices=sorted(TONES))
    ap.add_argument("--voice")
    ap.add_argument("--speed", type=float)
    ap.add_argument("--gap", type=float)
    ap.add_argument("--beat", type=float)
    ap.add_argument("--out", default="jarvis.wav")
    a = ap.parse_args()
    text = a.text or (open(a.text_file).read().strip() if a.text_file else None)
    if not text:
        sys.exit("give text or --text-file")
    audio, sr, p = synth(text, a.tone, a.voice, a.speed, a.gap, a.beat)
    import soundfile as sf
    sf.write(a.out, audio, sr)
    print(f"{a.out}  tone={a.tone} voice={p['voice']} speed={p['speed']} "
          f"dur={len(audio)/sr:.2f}s sr={sr}")

if __name__ == "__main__":
    main()

JARVIS_PY

cat > "$DIR/say.sh" <<'SAY_SH'
#!/usr/bin/env bash
# speak text out loud through the Mac speakers
set -euo pipefail
DIR="$HOME/.jarvis/voice"
OUT="${TMPDIR:-/tmp}/jarvis_say_out.wav"
"$DIR/venv/bin/python" "$DIR/jarvis_say.py" "$@" --out "$OUT"
afplay "$OUT"
SAY_SH
chmod +x "$DIR/say.sh"

echo
echo "==> testing"
"$DIR/venv/bin/python" "$DIR/jarvis_say.py" "Good evening, sir. All systems are online." --tone calm --out "$DIR/test.wav"
afplay "$DIR/test.wav" || true

echo
echo "Done. Speak with:"
echo "  ~/.jarvis/voice/say.sh \"Good evening, sir.\""
echo "  ~/.jarvis/voice/say.sh --tone dry \"Congratulations. | You've asked four times.\""
echo "  ~/.jarvis/voice/say.sh --tone flat \"It's three in the morning, sir.\""
echo
echo "From the console, call it as a subprocess and it plays out loud."
echo "Disk used: about 570 MB in $DIR  (338 MB model + 230 MB python env)"
