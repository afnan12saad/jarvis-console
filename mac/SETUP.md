# Jarvis bridge: what to do by hand

One script starts everything: `bash mac/start.sh` from the repo root (or from inside the `mac` folder).
It makes a small python environment, installs one free library, finds the tv, starts the bridge, and opens the console.

## Before the first run, by hand

### The TV
1. Turn the tv on and make sure it is on the same wifi as the Mac.
2. Nothing else. The first time the bridge connects, the tv shows an "Allow" message. Accept it with the remote. It will not ask again.

### The phone, over USB (easiest, do this first)
1. On the phone: Settings, About device, tap "Build number" seven times. That unlocks Developer options.
2. Settings, System, Developer options, turn on "USB debugging".
3. On Realme and other ColorOS phones, also turn on "Disable permission monitoring" if it is there, and "USB debugging (Security settings)" if it is there. Without those, the phone accepts commands but refuses to inject taps and keystrokes, which is exactly what this bridge does.
4. Plug the phone into the Mac. On the phone, tap "Allow" on the "Allow USB debugging?" prompt. Tick "Always allow".
5. Run `bash mac/start.sh` and open the console. Type `phone state`. It should name the phone and its Android version.

### The phone, without a cable (wireless, do this once the USB one works)
1. Keep the phone and the Mac on the same wifi.
2. On the phone: Developer options, "Wireless debugging", turn it on.
3. Tap "Pair device with pairing code". It shows an address like `192.168.1.40:37125` and a 6 digit code.
4. On the Mac, in Terminal: `adb pair 192.168.1.40:37125` then type the code when it asks. (Use the address and code from the pairing screen, not the one under "Wireless debugging" itself.)
5. Then `adb connect 192.168.1.40:5555` using the IP and port shown on the Wireless debugging screen.
6. `adb devices` should list the phone. The bridge picks it up on its own within five seconds.

Wireless debugging turns itself off when the phone reboots. You re-pair, or you plug the cable in once and run `adb tcpip 5555`.

### adb, if the script says it is missing
Free from Google: https://developer.android.com/tools/releases/platform-tools
Unzip it and put the folder in your home folder as `~/platform-tools`. The script looks there, and in the usual Homebrew and Android Studio places.

## Settings, all optional, in `mac/config.json`

```json
{
  "tv_host": "192.168.1.24",
  "tv_mac": "aa:bb:cc:dd:ee:ff",
  "phone_pin": "1234",
  "contacts": { "sister": "+919812345678" },
  "apps": { "jiohotstar": "in.startv.hotstar" }
}
```

- `tv_mac` is only needed for turning the TV on. The script can usually read it from the network itself.
- `phone_pin` lets the bridge type your PIN to unlock. You do not have to edit this file for it: the first time you run `start.sh` it asks for the PIN with the typing hidden, says what it is for, and lets you press Enter to skip. It is written to `mac/config.json`, readable only by you, and never leaves the machine. Leave it out and the bridge can only wake the phone and clear a swipe lock.
- `contacts` is how "call my sister" finds a number. Android does not let adb read your contacts on a modern phone, so names live here.

## What it can and cannot do

Phone, over adb:
- Wake the screen, clear a swipe-only lock, and type a PIN if you put one in the config.
- Open an app by name (JioHotstar, YouTube, WhatsApp and the rest are built in; anything else is matched against the phone's own app list).
- Place a call by name from `contacts`, or by number.
- Home, back, recents, play/pause, volume.
- It cannot get past a pattern or a password lock without more steps, and it cannot read your contacts, messages or notifications.

TV, over Samsung's own remote:
- Power on (wake on LAN, if the TV has it), power off, volume, mute, source, remote keys, and the installed apps.
- It needs the TV on the same wifi and awake enough to answer. Nothing works while the Mac is asleep or away from home.

## The TV

The bridge speaks Samsung's modern remote protocol, which is what a 2020 or later set uses. Turn the TV on, accept the Allow prompt once, and it is done.

## The voice

If the voice model is installed at ~/.jarvis/voice, the console speaks with it: the bridge runs it on the Mac, makes a wav, and the page plays it. Three tones, calm, dry and flat, and a " | " in the text is a real pause.

The voice is a light male voice from Kokoro-82M (am_eric), lifted two semitones, with a light saturation and a 60 Hz ring on it, so it reads younger and a little mechanical without turning into a vocoder.

Four takes, and switching is one word. It applies to the next line spoken: no reinstall, no restart, nothing re-rendered.

    ~/.jarvis/voice/style.sh machine

    subtle    the starting value: 2 semitones, 60 Hz ring at 8%, light saturation
    machine   3 semitones, 90 Hz ring at 16%, a 1.5 ms comb, more presence
    digital   3.5 semitones, 120 Hz ring at 24%, 13 bit, the most machine-like
    plain     the raw model voice, no character at all

    ~/.jarvis/voice/style.sh            shows the take in use now

For one line only: `~/.jarvis/voice/say.sh --style digital "Good evening."`, or `JARVIS_STYLE=digital` in front of any command. Every knob behind a take is reachable on its own, as a flag or an environment variable: `--semitones`, `--ring`, `--ring-mix`, `--drive`, `--presence` (or `JARVIS_SEMITONES` and the rest). The takes live in one dict, `STYLES`, at the top of `~/.jarvis/voice/jarvis_say.py`.

If it is not installed, or it fails, the page falls back to the browser's own voice and says so in the event log. It never pretends.

Nothing about the voice needs the internet and no audio leaves the Mac.

## The conversation, optional

The console answers device commands on its own. Anything else it sends to a small model running on the Mac, prints the answer, and speaks it in the same voice.

    bash mac/setup_jarvis_chat.sh          # asks first, then pulls about 2 GB
    bash mac/setup_jarvis_chat.sh --small  # the 1.3 GB model instead
    bash mac/setup_jarvis_chat.sh --yes    # no question

It installs Ollama (free, open source, no account, no card) with Homebrew when Homebrew is there; without Homebrew it points you at the free app at https://ollama.com/download/mac, because there is no honest way to install a Mac app from a shell script. Then it starts the server, says how big the model is, asks, pulls it, and ends by asking the model one real question so you see it work.

- The model is llama3.2:3b, about 2 GB, and it stays in ~/.ollama. Remove it with `ollama rm llama3.2:3b`.
- Commands always come first. The console checks every device command before anything reaches the model, and the model cannot move a device: its words are spoken and logged, nothing else.
- If the model is not running, or not pulled, the console says so out loud instead of staying quiet, and every command still works.
- Nothing is sent anywhere. Ollama listens on 127.0.0.1 only.

## One click, as an app

    bash mac/install_jarvis_app.sh

That builds Jarvis.app into /Applications (or ~/Applications when /Applications is not writable), gives it the console's own icon, and registers a login item so the bridge also starts, silently, when he logs in.

- Double click Jarvis: the bridge starts in the background, no Terminal window opens, and http://localhost:8765 opens by itself.
- If the bridge is already running, a double click just opens the console. It never starts a second one, so the "Address already in use" error cannot happen.
- Nothing appears in the Dock or the menu bar. The app is a switch, not a window.
- The bridge's own output and the app's notes go to ~/Library/Logs/Jarvis.log.

Options: `--folder PATH` when the jarvis folder lives somewhere else, `--no-login` for the app without the login item.

To undo all of it:

    bash mac/install_jarvis_app.sh --remove

That removes the app and the login item. The jarvis folder, config.json and everything downloaded stay where they are.

## The icon, if you want it in the Dock

The bridge serves the console's own icon and manifest, so it installs like an app.

Safari: open http://localhost:8765, click Share in the toolbar, then Add to Dock.
Chrome: open it, then the install button at the right of the address bar, or menu, Cast Save and Share, Install page as app.

The icon is near black with the green dial and one lit arc, drawn from the same palette as the local console. Nothing to download and nothing to make by hand; the files come from the repo (`mac/icons/` and `mac/manifest.webmanifest`).

One caveat: Safari keeps a web app to the address it was added from, so add it while the bridge is running at http://localhost:8765.
