#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Jarvis voice - local, offline, free text-to-speech for the MacBook
# Model: Kokoro-82M (Apache-2.0). A light male voice, lifted and given a clean
# synthetic edge. No API keys, no account,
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
# Voice: am_eric, pitch lifted 2 semitones, light saturation and a 60 Hz ring for
# a young, slightly mechanical edge. Retint it without reinstalling:
#   JARVIS_SEMITONES=3 ~/.jarvis/voice/say.sh "Good evening."
#   ~/.jarvis/voice/say.sh --semitones 3 --ring-mix 0.18 "Good evening."
#   ~/.jarvis/voice/say.sh --plain "Good evening."   (raw model voice, no character)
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

A light male voice lifted a couple of semitones and given a clean synthetic
edge, so it reads younger and a little mechanical without becoming a vocoder.

Three takes, and you can move between them without reinstalling anything:

  subtle   the starting value: 2 semitones, 60 Hz ring at 8%, light saturation
  machine  3 semitones, 90 Hz ring at 16%, a 1.5 ms comb, more presence
  digital  3.5 semitones, 120 Hz ring at 24%, 13 bit, the most machine-like
  plain    the raw model voice, no character at all

Switch with one word (applies to the next line spoken, no restart, no reinstall):

  ~/.jarvis/voice/style.sh machine
  ~/.jarvis/voice/style.sh          # shows the current one

Or per line: --style machine, or JARVIS_STYLE=machine. Every knob behind a
style is also reachable on its own: --semitones --ring --ring-mix --drive
--presence, or the same names with JARVIS_ in front.

Put " | " in the text to place a beat (a real pause) before a line lands.
"""
import argparse, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("JARVIS_KOKORO_MODEL", os.path.join(HERE, "models", "kokoro-v1.0.onnx"))
VOICES = os.environ.get("JARVIS_KOKORO_VOICES", os.path.join(HERE, "models", "voices-v1.0.bin"))

BASE_VOICE = os.environ.get("JARVIS_VOICE", "am_eric")

# The three takes, and the raw voice. One dict each, so a retint is one line.
STYLES = {
    "subtle":  dict(semitones=2.0, ring_hz=60.0,  ring_mix=0.08, drive=1.25, presence=1.5, comb=None,       bits=None),
    "machine": dict(semitones=3.0, ring_hz=90.0,  ring_mix=0.16, drive=1.55, presence=2.5, comb=(1.5, 0.10), bits=None),
    "digital": dict(semitones=3.5, ring_hz=120.0, ring_mix=0.24, drive=1.75, presence=3.0, comb=None,       bits=13),
    "plain":   dict(semitones=0.0, ring_hz=0.0,   ring_mix=0.0,  drive=1.0,  presence=0.0, comb=None,       bits=None),
}
STYLE_FILE = os.path.join(HERE, "style")


def current_style():
    """JARVIS_STYLE, then the style file, then subtle. One word either way."""
    env = os.environ.get("JARVIS_STYLE", "").strip().lower()
    if env in STYLES:
        return env
    try:
        with open(STYLE_FILE) as fh:
            name = fh.read().strip().lower()
        if name in STYLES:
            return name
    except Exception:
        pass
    return "subtle"


def knobs(style=None, semitones=None, ring_hz=None, ring_mix=None, drive=None, presence=None):
    """Style first, then env overrides, then explicit flags."""
    name = (style or current_style()).strip().lower()
    p = dict(STYLES.get(name, STYLES["subtle"]))
    for key, env, val in (("semitones", "JARVIS_SEMITONES", semitones),
                          ("ring_hz", "JARVIS_RING_HZ", ring_hz),
                          ("ring_mix", "JARVIS_RING_MIX", ring_mix),
                          ("drive", "JARVIS_DRIVE", drive),
                          ("presence", "JARVIS_PRESENCE", presence)):
        if env in os.environ:
            try:
                p[key] = float(os.environ[env])
            except ValueError:
                pass
        if val is not None:
            p[key] = float(val)
    return name, p

TONES = {
    # level, courteous, understated - the default JARVIS register
    "calm":  dict(voice=BASE_VOICE, speed=0.86, gap=0.30, beat=0.45),
    # deadpan: same level delivery, no lift, a real beat before the punch line
    "dry":   dict(voice=BASE_VOICE, speed=0.87, gap=0.28, beat=0.55),
    # completely flat and cold: even pace, short gaps, nothing given away
    "flat":  dict(voice=BASE_VOICE, speed=0.82, gap=0.25, beat=0.40),
}

_cache = {}
def _kokoro():
    if "k" not in _cache:
        from kokoro_onnx import Kokoro
        _cache["k"] = Kokoro(MODEL, VOICES)
    return _cache["k"]


def _lang(voice):
    return "en-us" if str(voice).startswith("am_") else "en-gb"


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
    return [seg for seg in text.split("|") if seg.strip()]


# ---- the character: pitch, edge, presence. All of it reversible with the knobs.

def _stretch(x, rate, n_fft=1024, hop_a=256):
    """Phase vocoder: rate > 1 makes it longer, pitch unchanged."""
    w = np.hanning(n_fft).astype(np.float32)
    xp = np.concatenate([np.zeros(n_fft, dtype=np.float32), x, np.zeros(n_fft, dtype=np.float32)])
    hop_s = max(1, int(round(hop_a * rate)))
    frames = 1 + (len(xp) - n_fft) // hop_a
    out = np.zeros(n_fft + (frames - 1) * hop_s + n_fft, dtype=np.float32)
    wsum = np.zeros_like(out)
    bins = n_fft // 2 + 1
    prev = np.zeros(bins); acc = np.zeros(bins)
    omega = 2 * np.pi * np.arange(bins) / n_fft
    for i in range(frames):
        frame = xp[i * hop_a:i * hop_a + n_fft] * w
        spec = np.fft.rfft(frame)
        mag = np.abs(spec); ph = np.angle(spec)
        d = ph - prev - omega * hop_a
        d = np.mod(d + np.pi, 2 * np.pi) - np.pi
        acc = acc + (omega + d / hop_a) * hop_s
        prev = ph
        y = np.fft.irfft(mag * np.exp(1j * acc), n_fft) * w
        o = i * hop_s
        out[o:o + n_fft] += y
        wsum[o:o + n_fft] += w * w
    out = out / np.maximum(wsum, 1e-6)
    return out[n_fft:n_fft + int(round(len(x) * rate))].astype(np.float32)


def _resample(x, factor):
    n = max(2, int(round(len(x) / factor)))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def _pitch(x, semitones):
    if abs(semitones) < 1e-3:
        return x
    r = 2.0 ** (semitones / 12.0)
    y = _resample(_stretch(x, r), r)
    return y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))


def _ring(x, sr, freq, mix):
    if mix <= 0:
        return x
    t = np.arange(len(x)) / sr
    return ((1 - mix) * x + mix * x * np.cos(2 * np.pi * freq * t)).astype(np.float32)


def _drive(x, amount):
    if amount <= 1.0:
        return x
    return (np.tanh(amount * x) / np.tanh(amount)).astype(np.float32)


def _eq(x, sr, db=0.0, f_lo=2000.0, f_hi=5000.0, hp=90.0):
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / sr)
    g = np.interp(f, [0, f_lo, f_hi, sr / 2], [0, 0, db, db])
    y = np.fft.irfft(spec * (10 ** (g / 20.0)), len(x))
    if hp:
        g2 = np.interp(f, [0, hp * 0.6, hp, sr / 2], [-40, -40, 0, 0])
        y = np.fft.irfft(np.fft.rfft(y) * (10 ** (g2 / 20.0)), len(y))
    return y.astype(np.float32)


def _compress(x, thresh=0.30, ratio=2.6):
    a = np.abs(x); y = x.copy(); over = a > thresh
    y[over] = np.sign(x[over]) * (thresh + (a[over] - thresh) / ratio)
    return y


def _finish(x, peak=0.89):
    """Compress a little, then sit at the same level every time, so one take is
    as easy to hear as the next."""
    x = _compress(x)
    p = float(np.abs(x).max()) or 1.0
    return (x * (peak / p)).astype(np.float32)


def _comb(x, sr, ms, mix):
    d = max(1, int(sr * ms / 1000.0))
    y = x.copy()
    y[d:] += mix * x[:-d]
    return y.astype(np.float32)


def _bits(x, n):
    q = 2 ** (n - 1)
    return (np.round(x * q) / q).astype(np.float32)


def character(x, sr, p):
    """The young-robot character, in the order it was tuned."""
    y = _pitch(x, p["semitones"])
    y = _drive(y, p["drive"])
    y = _ring(y, sr, p["ring_hz"], p["ring_mix"])
    if p.get("comb"):
        y = _comb(y, sr, p["comb"][0], p["comb"][1])
    y = _eq(y, sr, p["presence"], hp=90.0 if not p.get("bits") else 140.0)
    if p.get("bits"):
        y = _bits(y, p["bits"])
    return _finish(y)


def synth(text, tone="calm", voice=None, speed=None, gap=None, beat=None, character_on=True, knobs_p=None):
    k = _kokoro()
    p = dict(TONES.get(tone, TONES["calm"]))
    if voice: p["voice"] = voice
    if speed: p["speed"] = speed
    if gap is not None: p["gap"] = gap
    if beat is not None: p["beat"] = beat
    sr = 24000
    parts = []
    for seg in _segments(text):
        for i, s in enumerate(_sentences(seg)):
            samples, sr = k.create(s, voice=p["voice"], speed=p["speed"], lang=_lang(p["voice"]))
            samples = _fade(np.asarray(samples, dtype=np.float32), sr)
            if parts:
                parts.append(np.zeros(int((p["gap"] if i else p["beat"]) * sr), dtype=np.float32))
            parts.append(samples)
    audio = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
    if character_on:
        audio = character(audio, sr, knobs_p or knobs()[1])
    peak = float(np.abs(audio).max()) or 1.0
    if peak > 0.89:
        audio = audio * (0.89 / peak)
    return audio, sr, p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?")
    ap.add_argument("--text-file")
    ap.add_argument("--tone", default="calm", choices=sorted(TONES))
    ap.add_argument("--voice", help="kokoro voice, default am_eric")
    ap.add_argument("--speed", type=float)
    ap.add_argument("--gap", type=float)
    ap.add_argument("--beat", type=float)
    ap.add_argument("--style", choices=sorted(STYLES), help="subtle | machine | digital | plain")
    ap.add_argument("--semitones", type=float, help="pitch lift, overrides the style")
    ap.add_argument("--ring", type=float, help="ring modulation in Hz")
    ap.add_argument("--ring-mix", type=float, help="0 turns the ring off")
    ap.add_argument("--drive", type=float, help="saturation, 1.0 is clean")
    ap.add_argument("--presence", type=float, help="presence shelf in dB")
    ap.add_argument("--plain", action="store_true", help="same as --style plain")
    ap.add_argument("--out", default="jarvis.wav")
    a = ap.parse_args()
    text = a.text or (open(a.text_file).read().strip() if a.text_file else None)
    if not text:
        sys.exit("give text or --text-file")
    style = "plain" if a.plain else a.style
    name, kn = knobs(style, a.semitones, a.ring, a.ring_mix, a.drive, a.presence)
    audio, sr, p = synth(text, a.tone, a.voice, a.speed, a.gap, a.beat, character_on=False)
    if name != "plain":
        audio = character(audio, sr, kn)
    import soundfile as sf
    sf.write(a.out, audio, sr)
    print(f"{a.out}  tone={a.tone} voice={p['voice']} speed={p['speed']} style={name} "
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

cat > "$DIR/style.sh" <<'STYLE_SH'
#!/usr/bin/env bash
# Pick the voice take. Applies to the next line spoken: no restart, no reinstall.
#   ~/.jarvis/voice/style.sh            show the current one
#   ~/.jarvis/voice/style.sh machine    switch to it
set -euo pipefail
DIR="$HOME/.jarvis/voice"
F="$DIR/style"
if [ $# -eq 0 ]; then
  cat "$F" 2>/dev/null || echo subtle
  exit 0
fi
case "$1" in
  subtle|machine|digital|plain)
    printf '%s\n' "$1" > "$F"
    echo "voice style: $1  (applies to the next line, nothing to reinstall)"
    ;;
  *)
    echo "pick one of: subtle machine digital plain"
    exit 1
    ;;
esac
STYLE_SH
chmod +x "$DIR/style.sh"
[ -f "$DIR/style" ] || printf 'subtle\n' > "$DIR/style"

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
echo "Switch takes any time, one word:"
echo "  ~/.jarvis/voice/style.sh machine     (or: subtle, digital, plain)"
echo "  ~/.jarvis/voice/style.sh             shows the current one"
echo
echo "From the console, call it as a subprocess and it plays out loud."
echo "Disk used: about 570 MB in $DIR  (338 MB model + 230 MB python env)"
