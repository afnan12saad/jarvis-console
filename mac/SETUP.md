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

If it is not installed, or it fails, the page falls back to the browser's own voice and says so in the event log. It never pretends.

Nothing about the voice needs the internet and no audio leaves the Mac.
