#!/usr/bin/env python3
"""
Jarvis local bridge: one process on this Mac, two devices.

    Samsung TV   over the home wifi, Samsung's own remote protocol
    Android phone over adb, USB or wireless

Nothing leaves the machine. No cloud, no account, no telemetry.

    python3 jarvis_bridge.py --scan              find the TV's IP
    python3 jarvis_bridge.py --devices           show what is reachable
    python3 jarvis_bridge.py --host 192.168.1.24 start it
    python3 jarvis_bridge.py --stub              run with no devices, for the page

Config, all optional, in ~/jarvis/config.json:
    {"tv_host": "192.168.1.24", "tv_mac": "aa:bb:cc:dd:ee:ff",
     "phone_pin": "1234", "phone_serial": "",
     "contacts": {"sister": "+919812345678"},
     "apps": {"jiohotstar": "in.startv.hotstar"}}
"""
import argparse
import json
import os
import re
import secrets
import shutil
import tempfile
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, "local.html")

# The only other files this server will hand out: the app icon and its manifest.
# Exact paths only, so a request can never walk out of this folder.
STATIC = {
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon-512.png": ("icon-512.png", "image/png"),
    "/icon-maskable-512.png": ("icon-maskable-512.png", "image/png"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
    "/favicon.ico": ("favicon.ico", "image/x-icon"),
    "/favicon-32.png": ("favicon-32.png", "image/png"),
    "/favicon-16.png": ("favicon-16.png", "image/png"),
}


def config_path():
    """Config lives next to this file when it runs from a clone, and in the old
    ~/jarvis folder for anyone who set it up that way."""
    for path in (os.environ.get("JARVIS_CONFIG"),
                 os.path.join(HERE, "config.json"),
                 os.path.join(os.path.expanduser("~"), "jarvis", "config.json")):
        if path and os.path.isfile(path):
            return path
    return os.path.join(HERE, "config.json")


CONFIG = config_path()
TOKEN_FILE = os.path.join(os.path.expanduser("~"), ".jarvis_tv_token")
TOKEN_JSON = os.path.join(os.path.expanduser("~"), ".jarvis", "tv_token.json")

# Apps the bridge knows without asking the phone. Anything else is matched
# against the phone's own package list at run time.
KNOWN_APPS = {
    "jiohotstar": "in.startv.hotstar",
    "hotstar": "in.startv.hotstar",
    "disney hotstar": "in.startv.hotstar",
    "youtube": "com.google.android.youtube",
    "whatsapp": "com.whatsapp",
    "instagram": "com.instagram.android",
    "chrome": "com.android.chrome",
    "camera": "com.android.camera",
    "phone": "com.android.dialer",
    "dialer": "com.android.dialer",
    "settings": "com.android.settings",
    "spotify": "com.spotify.music",
    "netflix": "com.netflix.mediaclient",
    "gmail": "com.google.android.gm",
    "maps": "com.google.android.apps.maps",
    "paytm": "net.one97.paytm",
    "phonepe": "com.phonepe.app",
    "telegram": "org.telegram.messenger",
    "snapchat": "com.snapchat.android",
    "linkedin": "com.linkedin.android",
    "github": "com.github.android",
}

KEYS = {
    "home": "KEYCODE_HOME",
    "back": "KEYCODE_BACK",
    "recents": "KEYCODE_APP_SWITCH",
    "enter": "KEYCODE_ENTER",
    "wake": "KEYCODE_WAKEUP",
    "sleep": "KEYCODE_SLEEP",
    "volume up": "KEYCODE_VOLUME_UP",
    "volume down": "KEYCODE_VOLUME_DOWN",
    "mute": "KEYCODE_VOLUME_MUTE",
    "play": "KEYCODE_MEDIA_PLAY_PAUSE",
    "next": "KEYCODE_MEDIA_NEXT",
    "previous": "KEYCODE_MEDIA_PREVIOUS",
    "camera": "KEYCODE_CAMERA",
    "power": "KEYCODE_POWER",
}


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def load_config():
    cfg = {}
    try:
        with open(CONFIG, "r", encoding="utf-8") as fh:
            cfg = json.load(fh) or {}
    except FileNotFoundError:
        cfg = {}
    except Exception as exc:
        log("config.json could not be read, using defaults:", exc)
        cfg = {}
    return cfg


# ---------------------------------------------------------------- TV

def magic_packet(mac):
    raw = bytes.fromhex(mac.replace(":", "").replace("-", "").replace(".", ""))
    if len(raw) != 6:
        raise ValueError("bad mac address: %s" % mac)
    return b"\xff" * 6 + raw * 16


def mac_from_arp(host):
    try:
        out = subprocess.run(["/usr/sbin/arp", "-n", host], capture_output=True, text=True, timeout=5).stdout
        for tok in out.split():
            if tok.count(":") == 5 and len(tok) == 17:
                return tok
    except Exception:
        pass
    return None


def ssdp_scan(timeout=3.0):
    targets = [
        "urn:dial-multiscreen-org:service:dial:1",
        "urn:samsung.com:device:RemoteControlReceiver:1",
    ]
    found = {}
    for st in targets:
        msg = (
            "M-SEARCH * HTTP/1.1\r\n"
            "HOST: 239.255.255.250:1900\r\n"
            'MAN: "ssdp:discover"\r\n'
            "MX: 2\r\n"
            "ST: %s\r\n\r\n" % st
        ).encode()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        s.settimeout(timeout)
        try:
            s.sendto(msg, ("239.255.255.250", 1900))
        except OSError as exc:
            print("send failed:", exc)
            continue
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, addr = s.recvfrom(4096)
            except socket.timeout:
                break
            head = {}
            for line in data.decode("utf-8", "replace").splitlines()[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    head[k.strip().upper()] = v.strip()
            found[addr[0]] = head.get("SERVER", "")[:70] or head.get("ST", "")
        s.close()
    if not found:
        print("no TV answered. Check the TV is on, on the same wifi, and that the")
        print("Mac is on that wifi too. Or read the IP from the TV's network settings.")
        return 1
    for ip, server in sorted(found.items()):
        print("%-16s %s" % (ip, server))
    return 0


class TV(object):
    """Samsung TV over its websocket remote (Tizen, 2016 and later)."""

    def __init__(self, host=None, mac=None, stub=False, port=8001):
        self.host = host
        self.mac = mac
        self.stub = stub
        self.port = port
        self.lock = threading.Lock()
        self.tv = None
        self.model = None
        self.last_error = None
        self.cache = {"connected": False, "model": None, "host": host,
                      "error": None, "stub": stub}
        self._stop = threading.Event()
        self._backoff = 5.0

    def _token(self):
        """The token the TV gave us last time, if there is one. Kept in our own
        file as well as the library's, so a fresh install of the library still
        finds it."""
        for path in (TOKEN_JSON, TOKEN_FILE):
            try:
                with open(path) as fh:
                    data = json.load(fh)
                if isinstance(data, dict) and data.get(self.host):
                    return data[self.host]
            except Exception:
                continue
        return None

    def _save_token(self):
        tok = self._token()
        if not tok:
            return
        try:
            os.makedirs(os.path.dirname(TOKEN_JSON), exist_ok=True)
            data = {}
            try:
                with open(TOKEN_JSON) as fh:
                    data = json.load(fh)
            except Exception:
                data = {}
            if data.get(self.host) == tok:
                return
            data[self.host] = tok
            fd = os.open(TOKEN_JSON, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                json.dump(data, fh, indent=2)
                fh.write("\n")
            log("tv token saved for %s" % self.host)
        except Exception as exc:
            log("tv token not saved", str(exc)[:80])

    def _forget_token(self):
        for path in (TOKEN_JSON, TOKEN_FILE):
            try:
                with open(path) as fh:
                    data = json.load(fh)
                if isinstance(data, dict) and self.host in data:
                    data.pop(self.host, None)
                    with open(path, "w") as fh:
                        json.dump(data, fh)
            except Exception:
                continue
        log("tv token cleared for %s, pairing again once" % self.host)

    def _open(self):
        from samsungtvws import SamsungTVWS
        tok = self._token()
        tv = SamsungTVWS(host=self.host, port=self.port, token=tok, token_file=TOKEN_FILE,
                         name="Jarvis Console", timeout=2)
        tv.open()
        self._save_token()
        return tv

    def _alive(self):
        try:
            return self.tv is not None and self.tv.is_alive()
        except Exception:
            return False

    def _ensure_locked(self):
        if self.stub:
            return True
        if self._alive():
            return True
        self.tv = None
        had_token = self._token() is not None
        # No token yet: one pass, the TV will ask once. Token rejected: a second
        # pass without it, which is the one re-pair. Never more than that per try.
        for attempt in ((0, 1) if had_token else (0,)):
            for port in (self.port, 8002):
                saved = self.port
                self.port = port
                try:
                    self.tv = self._open()
                    self.last_error = None
                    log("tv connected at %s:%s%s" % (self.host, port, "" if not had_token else ", token reused"))
                    return True
                except Exception as exc:
                    self.last_error = "%s: %s" % (type(exc).__name__, exc)
                    text = str(exc).lower()
                    rejected = any(w in text for w in ("auth", "unauthor", "401", "token", "denied", "forbidden"))
                    if rejected:
                        # The TV answered, it just wants to pair again: one forget,
                        # one retry, and no second port this round.
                        if had_token and attempt == 0:
                            self._forget_token()
                            had_token = False
                        break
                finally:
                    self.port = saved
        return False

    def _read_model(self):
        try:
            info = self.tv.rest_device_info() or {}
            dev = info.get("device", {}) if isinstance(info, dict) else {}
            self.model = dev.get("modelName") or dev.get("name") or self.model
        except Exception:
            pass

    def start(self):
        if self.stub:
            self.cache.update(connected=True, model="Stub TV (no device)")
            return
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while not self._stop.is_set():
            try:
                if not self.host and not self.stub:
                    self.cache.update(connected=False, error="no tv host set, run start.sh again or put tv_host in config.json")
                    self._stop.wait(5.0)
                    continue
                with self.lock:
                    ok = self._ensure_locked()
                    if ok and self.model is None:
                        self._read_model()
                    self.cache.update(connected=ok, model=self.model,
                                      error=None if ok else self.last_error)
                # Healthy: look in every half minute. Not healthy: wait longer each
                # time, so a TV that is off or refusing never gets a prompt storm.
                if ok:
                    wait = 30.0
                else:
                    wait = min(max(5.0, self._backoff), 120.0)
                    self._backoff = min(self._backoff * 2.0, 120.0)
            except Exception as exc:
                self.cache.update(connected=False, error=str(exc))
                wait = min(max(5.0, self._backoff), 120.0)
                self._backoff = min(self._backoff * 2.0, 120.0)
            self._stop.wait(wait)

    def state(self):
        with self.lock:
            out = dict(self.cache)
        out["stub"] = self.stub
        return out

    def key(self, name):
        if self.stub:
            log("stub tv key", name)
            return True, "stub"
        with self.lock:
            self._backoff = 5.0
            if not self._ensure_locked():
                return False, "TV not reachable"
            try:
                self.tv.send_key(name)
                log("tv key", name)
                return True, None
            except Exception as exc:
                self.last_error = str(exc)
                self.tv = None
                return False, str(exc)

    def app(self, name):
        if self.stub:
            log("stub tv app", name)
            return True, "stub"
        with self.lock:
            if not self._ensure_locked():
                return False, "TV not reachable"
            app_id = None
            try:
                for a in self.tv.app_list() or []:
                    if (a.get("name") or "").strip().lower() == name.strip().lower():
                        app_id = a.get("appId")
                        break
                if not app_id:
                    for a in self.tv.app_list() or []:
                        if name.strip().lower() in (a.get("name") or "").lower():
                            app_id = a.get("appId")
                            break
            except Exception:
                pass
            if not app_id:
                return False, "app not found on this TV"
            try:
                self.tv.run_app(app_id)
                log("tv app", name, app_id)
                return True, None
            except Exception as exc:
                return False, str(exc)

    def power(self, on):
        if self.stub:
            log("stub tv power", "on" if on else "off")
            return True, "stub"
        if not on:
            ok, err = self.key("KEY_POWER")
            if ok:
                self.tv = None
            return ok, err
        mac = self.mac or mac_from_arp(self.host)
        if not mac:
            return False, "no MAC address for wake on LAN"
        self.mac = mac
        sent = False
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.sendto(magic_packet(mac), ("255.255.255.255", 9))
            s.close()
            sent = True
        except OSError:
            pass
        log("tv wake on LAN", mac, "sent" if sent else "failed")
        return (True, None) if sent else (False, "wake on LAN failed")


# ---------------------------------------------------------------- phone

ADB_CANDIDATES = [
    "/opt/homebrew/bin/adb",
    "/usr/local/bin/adb",
    os.path.expanduser("~/Library/Android/sdk/platform-tools/adb"),
    os.path.expanduser("~/platform-tools/adb"),
]


def find_adb():
    for path in ADB_CANDIDATES:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return shutil.which("adb")


class Phone(object):
    """Android over adb. USB or wireless, whichever is connected."""

    def __init__(self, serial=None, pin=None, contacts=None, apps=None, stub=False):
        self.serial = serial or ""
        self.pin = str(pin or "")
        self.contacts = {k.strip().lower(): v for k, v in (contacts or {}).items()}
        self.apps = {k.strip().lower(): v for k, v in (apps or {}).items()}
        self.stub = stub
        self.lock = threading.Lock()
        self.adb = find_adb()
        self.cache = {"connected": False, "model": None, "android": None,
                      "serial": None, "error": None, "adb": bool(self.adb), "stub": stub}
        self._stop = threading.Event()
        self._picked = None
        self._picked_at = 0.0

    # -- plumbing -----------------------------------------------------
    def _run(self, args, timeout=15):
        cmd = [self.adb] + args
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return p.returncode, p.stdout.strip(), p.stderr.strip()
        except subprocess.TimeoutExpired:
            return 124, "", "adb timed out"
        except Exception as exc:
            return 1, "", str(exc)

    def _devices(self):
        if not self.adb:
            return []
        code, out, err = self._run(["devices", "-l"], timeout=10)
        if code != 0:
            return []
        rows = []
        for line in out.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            serial = parts[0]
            state = parts[1] if len(parts) > 1 else "unknown"
            model = ""
            for p in parts[2:]:
                if p.startswith("model:"):
                    model = p.split(":", 1)[1].replace("_", " ")
            rows.append({"serial": serial, "state": state, "model": model})
        return rows

    def _pick(self):
        if not self.adb:
            return None, "adb is not installed, so the phone cannot be reached"
        now = time.time()
        if self._picked and now - self._picked_at < 3.0:
            return self._picked
        rows = self._devices()
        if not rows:
            return None, "no phone is connected over adb"
        if self.serial:
            for r in rows:
                if r["serial"] == self.serial:
                    self._picked = (r, None)
                    self._picked_at = time.time()
                    return r, None
            return None, "the saved phone (%s) is not connected" % self.serial
        for r in rows:
            if r["state"] == "device":
                self._picked = (r, None)
                self._picked_at = time.time()
                return r, None
        for r in rows:
            if r["state"] == "unauthorized":
                return None, "the phone is connected but has not allowed this Mac yet, check the prompt on the phone"
        return None, "the phone is not ready (%s)" % rows[0]["state"]

    def _sh(self, args, timeout=15):
        row, err = self._pick()
        if not row:
            return 1, "", err
        return self._run(["-s", row["serial"], "shell"] + args, timeout=timeout)

    # -- state --------------------------------------------------------
    def start(self):
        if self.stub:
            self.cache.update(connected=True, model="Stub phone (no device)", android="14", serial="stub")
            return
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while not self._stop.is_set():
            try:
                row, err = self._pick()
                if row:
                    model = row["model"]
                    android = None
                    code, out, _ = self._run(["-s", row["serial"], "shell", "getprop", "ro.build.version.release"], timeout=6)
                    if code == 0 and out:
                        android = out.strip()
                    self.cache.update(connected=True, model=model, android=android,
                                      serial=row["serial"], error=None, adb=True)
                else:
                    self.cache.update(connected=False, error=err, adb=bool(self.adb))
            except Exception as exc:
                self.cache.update(connected=False, error=str(exc))
            self._stop.wait(5.0)

    def state(self):
        with self.lock:
            out = dict(self.cache)
        out["stub"] = self.stub
        return out

    # -- actions ------------------------------------------------------
    def key(self, name):
        code = KEYS.get(str(name).strip().lower())
        if not code:
            return False, "unknown key: %s" % name
        if self.stub:
            log("stub phone key", code)
            return True, "stub"
        with self.lock:
            rc, out, err = self._sh(["input", "keyevent", code])
            if rc != 0:
                return False, err or "adb refused the key"
            log("phone key", code)
            return True, None

    def unlock(self):
        """Wake, clear a swipe keyguard, and type the PIN if one is configured."""
        if self.stub:
            log("stub phone unlock")
            return True, "stub"
        with self.lock:
            rc, out, err = self._sh(["input", "keyevent", "KEYCODE_WAKEUP"])
            if rc != 0:
                return False, err or "adb refused"
            self._sh(["wm", "dismiss-keyguard"])
            if self.pin:
                self._sh(["input", "text", self.pin])
                self._sh(["input", "keyevent", "KEYCODE_ENTER"])
                log("phone unlock, pin typed")
            else:
                # swipe up, in case the keyguard only needed a swipe
                self._sh(["input", "swipe", "540", "1800", "540", "700", "200"])
                log("phone unlock, no pin configured")
            return True, None

    def open_app(self, name):
        if self.stub:
            log("stub phone open", name)
            return True, "stub"
        want = str(name or "").strip()
        if not want:
            return False, "no app named"
        with self.lock:
            pkg = self.apps.get(want.lower()) or KNOWN_APPS.get(want.lower())
            if not pkg:
                rc, out, err = self._sh(["pm", "list", "packages", "-3"])
                if rc == 0:
                    for line in out.splitlines():
                        cand = line.replace("package:", "").strip()
                        if want.lower().replace(" ", "") in cand.lower():
                            pkg = cand
                            break
            if not pkg:
                return False, "no app called %s on this phone" % want
            rc, out, err = self._sh(["monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"], timeout=20)
            if rc != 0 or "No activities found" in (out + err):
                rc2, out2, err2 = self._sh(["cmd", "package", "resolve-activity", "--brief", pkg])
                if rc2 == 0 and out2:
                    self._sh(["am", "start", "-n", out2.splitlines()[-1].strip()])
                    log("phone open", want, pkg)
                    return True, None
                return False, "the phone has %s but would not start it" % pkg
            log("phone open", want, pkg)
            return True, None

    def _number(self, target):
        t = str(target or "").strip()
        if not t:
            return None
        digits = re.sub(r"[^0-9+]", "", t)
        if len(re.sub(r"[^0-9]", "", digits)) >= 6:
            return digits
        return self.contacts.get(t.lower())

    def call(self, target):
        if self.stub:
            log("stub phone call", target)
            return True, "stub"
        number = self._number(target)
        if not number:
            return False, "no number for %s, add it to config.json contacts" % target
        with self.lock:
            self._sh(["input", "keyevent", "KEYCODE_WAKEUP"])
            rc, out, err = self._sh(["am", "start", "-a", "android.intent.action.CALL", "-d", "tel:" + number])
            if rc == 0 and "Error" not in (out + err) and "Exception" not in (out + err):
                log("phone call", number)
                return True, None
            rc2, out2, err2 = self._sh(["am", "start", "-a", "android.intent.action.DIAL", "-d", "tel:" + number])
            if rc2 != 0:
                return False, err2 or err or "the phone refused the call"
            self._sh(["input", "keyevent", "KEYCODE_CALL"])
            log("phone call via dialer", number)
            return True, None


# ---------------------------------------------------------------- voice

VOICE_DIR = os.path.join(os.path.expanduser("~"), ".jarvis", "voice")
VOICE_PY = os.path.join(VOICE_DIR, "venv", "bin", "python")
VOICE_SCRIPT = os.path.join(VOICE_DIR, "jarvis_say.py")
VOICE_TONES = ("calm", "dry", "flat")


class Voice(object):
    """The real voice model, when it is installed. Nothing is faked if it is not."""

    def __init__(self):
        self.lock = threading.Lock()

    def installed(self):
        return os.path.isfile(VOICE_PY) and os.path.isfile(VOICE_SCRIPT)

    def state(self):
        return {"installed": self.installed(), "tones": list(VOICE_TONES)}

    def say(self, text, tone):
        """Return (wav bytes, None) or (None, reason). The path is ours, never the caller's."""
        said = " ".join(str(text or "").split())
        if not said:
            return None, "nothing to say"
        if len(said) > 600:
            said = said[:600]
        if tone not in VOICE_TONES:
            tone = "calm"
        if not self.installed():
            return None, "voice not installed"
        with self.lock:
            tmpdir = tempfile.mkdtemp(prefix="jarvis-voice-")
            out = os.path.join(tmpdir, "line.wav")
            try:
                p = subprocess.run(
                    [VOICE_PY, VOICE_SCRIPT, said, "--tone", tone, "--out", out],
                    capture_output=True, text=True, timeout=40,
                )
                if p.returncode != 0:
                    return None, (p.stderr or p.stdout or "the voice failed").strip()[:200]
                with open(out, "rb") as fh:
                    data = fh.read()
                if not data:
                    return None, "the voice produced an empty file"
                log("voice", tone, "%d bytes" % len(data))
                return data, None
            except subprocess.TimeoutExpired:
                return None, "the voice took too long"
            except Exception as exc:
                return None, str(exc)
            finally:
                shutil.rmtree(tmpdir, ignore_errors=True)


# ---------------------------------------------------------------- conversation

OLLAMA = os.environ.get("JARVIS_OLLAMA", "http://127.0.0.1:11434")
DEFAULT_CHAT_MODEL = "llama3.2:3b"
# Spoken answers are two lines unless the question really needs more. This is the
# hard stop behind the instruction in the prompt, so a chatty model cannot ramble.
MAX_SENTENCES = int(os.environ.get("JARVIS_MAX_SENTENCES", "3"))
MAX_ANSWER_CHARS = int(os.environ.get("JARVIS_MAX_ANSWER_CHARS", "360"))
CHAT_MODEL_FILE = os.path.join(os.path.expanduser("~"), ".jarvis", "chat_model")


def clean_speech(text):
    """Strip what a model writes but nobody says: markdown marks and list numbers."""
    t = " ".join(str(text or "").split())
    t = t.replace("**", "").replace("__", "").replace("`", "")
    t = re.sub(r"(^|\s)[*_#]+", " ", t)
    t = re.sub(r"(^|\s)(\d{1,2})[.)]\s+", " ", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()


def trim_answer(text):
    """Keep the spoken answer to a couple of lines, whatever the model felt like writing."""
    out, cur = [], ""
    for ch in text:
        cur += ch
        if ch in ".!?" and len(cur.strip()) > 1:
            out.append(cur.strip())
            cur = ""
            if len(out) >= MAX_SENTENCES:
                break
    if cur.strip() and len(out) < MAX_SENTENCES:
        out.append(cur.strip())
    joined = clean_speech(" ".join(out).strip() or text.strip())
    if len(joined) > MAX_ANSWER_CHARS:
        joined = joined[:MAX_ANSWER_CHARS].rsplit(" ", 1)[0] + "."
    return joined


def chat_model():
    """Which model answers: JARVIS_CHAT_MODEL, then ~/.jarvis/chat_model, then the
    small default. Read per question, so switching takes effect without a restart."""
    env = os.environ.get("JARVIS_CHAT_MODEL", "").strip()
    if env:
        return env
    try:
        with open(CHAT_MODEL_FILE) as fh:
            name = fh.read().strip()
        if name:
            return name
    except Exception:
        pass
    return DEFAULT_CHAT_MODEL


CHAT_MODEL = chat_model()

CHAT_SYSTEM = (
    "You are Jarvis, the voice of a home console on this Mac. Answer out loud: two short lines is "
    "the ideal, and go longer only when the question genuinely needs it. Plain spoken English, no "
    "lists, no headings, no markdown, no emoji. You cannot work the television or the phone; those "
    "take a typed command."
)


class Chat(object):
    """The local model, when Ollama is running on this Mac. Nothing is invented if it is not."""

    def __init__(self):
        self.lock = threading.Lock()
        self.history = []

    def _json(self, path, payload=None, timeout=3.0):
        url = OLLAMA.rstrip("/") + path
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read() or b"{}")

    def models(self, timeout=2.0):
        """Names of the models Ollama has pulled, or None when Ollama is not answering."""
        try:
            tags = self._json("/api/tags", timeout=timeout)
        except Exception:
            return None
        return sorted(m.get("name", "") for m in (tags.get("models") or []))

    def state(self):
        want = chat_model()
        names = self.models()
        if names is None:
            return {"running": False, "model": want, "ready": False, "models": []}
        ready = any(n == want or n.split(":")[0] == want.split(":")[0] for n in names)
        return {"running": True, "model": want, "ready": ready, "models": names}


    def stream(self, text):
        """Yield the answer a sentence at a time, so the first line can be spoken
        while the rest is still being written. Raises RuntimeError with a message
        that can be said out loud."""
        said = " ".join(str(text or "").split())
        if not said:
            raise RuntimeError("nothing was asked")
        if len(said) > 600:
            said = said[:600]
        want = chat_model()
        st = self.state()
        if not st["running"]:
            raise RuntimeError("the local model is not running, so there is no answer. start it with brew services start ollama")
        if not st["ready"]:
            raise RuntimeError("the model %s is not on this mac yet, run bash mac/setup_jarvis_chat.sh --model %s" % (want, want))
        turns = list(self.history) + [{"role": "user", "content": said}]
        payload = {
            "model": want,
            "stream": True,
            "messages": [{"role": "system", "content": CHAT_SYSTEM}] + turns,
            "options": {"temperature": 0.7, "num_predict": 110},
            "keep_alive": "2h",
        }
        req = urllib.request.Request(OLLAMA.rstrip("/") + "/api/chat",
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        buf = ""
        full = ""
        sent_count = 0
        started = time.time()
        try:
            with urllib.request.urlopen(req, timeout=90.0) as res:
                for raw in res:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    piece = ((obj.get("message") or {}).get("content") or "")
                    if piece:
                        buf += piece
                        full += piece
                        while True:
                            cut = -1
                            for i, ch in enumerate(buf):
                                if ch in ".!?" and (i + 1 == len(buf) or buf[i + 1] in " \n"):
                                    cut = i
                                    break
                            if cut < 0:
                                break
                            sentence, buf = buf[:cut + 1], buf[cut + 1:].lstrip()
                            if sentence.strip():
                                yield clean_speech(sentence)
                                sent_count += 1
                                if sent_count >= MAX_SENTENCES:
                                    raise StopIteration
        except urllib.error.URLError as exc:
            raise RuntimeError("the local model took too long, so it was dropped" if "timed out" in str(exc).lower()
                               else "the local model stopped answering, check that ollama is still running")
        except StopIteration:
            pass
        except socket.timeout:
            raise RuntimeError("the local model took too long, so it was dropped")
        if buf.strip() and sent_count < MAX_SENTENCES:
            yield clean_speech(buf.strip())
            full += "" if full.endswith(buf.strip()) else buf.strip()
        answer = " ".join(full.split())
        if answer:
            with self.lock:
                self.history = (turns + [{"role": "assistant", "content": answer}])[-4:]
            log("chat", want, "%.1fs" % (time.time() - started))

    def ask(self, text):
        """Return (answer, None) or (None, reason the caller can say out loud)."""
        said = " ".join(str(text or "").split())
        if not said:
            return None, "nothing was asked"
        if len(said) > 600:
            said = said[:600]
        want = chat_model()
        st = self.state()
        if not st["running"]:
            return None, "the local model is not running, so there is no answer. start it with brew services start ollama"
        if not st["ready"]:
            return None, "the model %s is not on this mac yet, run bash mac/setup_jarvis_chat.sh --model %s" % (want, want)
        with self.lock:
            turns = list(self.history) + [{"role": "user", "content": said}]
            payload = {
                "model": want,
                "stream": False,
                "messages": [{"role": "system", "content": CHAT_SYSTEM}] + turns,
                "options": {"temperature": 0.7, "num_predict": 110},
                "keep_alive": "2h",
            }
            started = time.time()
            try:
                res = self._json("/api/chat", payload, timeout=90.0)
            except urllib.error.URLError as exc:
                if "timed out" in str(exc).lower():
                    return None, "the local model took too long, so it was dropped"
                return None, "the local model stopped answering, check that ollama is still running"
            except socket.timeout:
                return None, "the local model took too long, so it was dropped"
            except Exception as exc:
                return None, "the local model failed: %s" % str(exc)[:120]
            answer = " ".join(((res.get("message") or {}).get("content") or "").split())
            answer = trim_answer(answer)
            if not answer:
                return None, "the local model gave an empty answer"
            self.history = (turns + [{"role": "assistant", "content": answer}])[-4:]
            log("chat", want, "%.1fs" % (time.time() - started))
            return answer, None



# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    tv = None
    phone = None
    voice = None
    chat = None
    token = ""

    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        pass

    def _same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self.headers.get("Host") or ""
        return origin in ("http://" + host, "https://" + host)

    def do_OPTIONS(self):
        self._send(403, json.dumps({"ok": False, "error": "no cross origin"}))

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html", "/local.html"):
            try:
                with open(PAGE, "r", encoding="utf-8") as fh:
                    html = fh.read()
            except FileNotFoundError:
                self._send(500, "local.html missing next to jarvis_bridge.py", "text/plain")
                return
            self._send(200, html.replace("__JARVIS_TOKEN__", self.token), "text/html; charset=utf-8")
            return
        if path in STATIC:
            name, ctype = STATIC[path]
            try:
                with open(os.path.join(HERE, name), "rb") as fh:
                    self._send(200, fh.read(), ctype)
            except FileNotFoundError:
                self._send(404, json.dumps({"ok": False, "error": "missing " + name}))
            return
        if path == "/api/state":
            self._send(200, json.dumps({"tv": self.tv.state(), "phone": self.phone.state(),
                                        "voice": self.voice.state(), "chat": self.chat.state()}))
            return
        self._send(404, json.dumps({"ok": False, "error": "not found"}))

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self._same_origin():
            self._send(403, json.dumps({"ok": False, "error": "another page tried to control this, refused"}))
            return
        if self.headers.get("x-jarvis-token") != self.token:
            self._send(403, json.dumps({"ok": False, "error": "this request did not come from the page the bridge served, refused"}))
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            payload = {}

        if path == "/api/ask/stream":
            # Same gate as everything else, then the answer one sentence at a time.
            # The body was already read above, so nothing else is taken off the wire.
            body = payload
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            started = time.time()
            first = None
            try:
                for sentence in self.chat.stream(body.get("q") or body.get("text") or ""):
                    if first is None:
                        first = time.time() - started
                        log("chat", "first sentence", "%.1fs" % first)
                    self.wfile.write((json.dumps({"s": sentence}) + "\n").encode("utf-8"))
                    self.wfile.flush()
                self.wfile.write((json.dumps({"done": True, "first": None if first is None else round(first, 2),
                                              "secs": round(time.time() - started, 2)}) + "\n").encode("utf-8"))
                self.wfile.flush()
            except Exception as exc:
                try:
                    self.wfile.write((json.dumps({"error": str(exc)}) + "\n").encode("utf-8"))
                    self.wfile.flush()
                except Exception:
                    pass
            return

        if path == "/api/ask":
            # A question, not a command. The model's words are spoken and logged;
            # they are never fed back into the console's command matcher.
            answer, err = self.chat.ask(payload.get("q") or payload.get("text") or "")
            if answer:
                self._send(200, json.dumps({"ok": True, "answer": answer, "model": chat_model()}))
            else:
                self._send(503, json.dumps({"ok": False, "error": err}))
            return

        if path == "/api/voice":
            data, err = self.voice.say(payload.get("text", ""), payload.get("tone", "calm"))
            if data:
                self._send(200, data, "audio/wav")
            else:
                self._send(503 if err == "voice not installed" else 502,
                           json.dumps({"ok": False, "error": err}))
            return

        result = None
        if path == "/api/tv/key":
            result = self.tv.key(payload.get("key", ""))
        elif path == "/api/tv/app":
            result = self.tv.app(payload.get("app", ""))
        elif path == "/api/tv/power":
            result = self.tv.power(bool(payload.get("on")))
        elif path == "/api/phone/unlock":
            result = self.phone.unlock()
        elif path == "/api/phone/app":
            result = self.phone.open_app(payload.get("app", ""))
        elif path == "/api/phone/call":
            result = self.phone.call(payload.get("name", ""))
        elif path == "/api/phone/key":
            result = self.phone.key(payload.get("key", ""))
        elif path == "/api/phone/wake":
            result = self.phone.key("wake")
        else:
            self._send(404, json.dumps({"ok": False, "error": "not found"}))
            return
        ok, err = result
        self._send(200 if ok else 502, json.dumps({"ok": ok, "error": err}))


def main():
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=cfg.get("tv_host"), help="the TV's IP address")
    ap.add_argument("--mac", default=cfg.get("tv_mac"), help="the TV's MAC, for turning it on")
    ap.add_argument("--phone", default=cfg.get("phone_serial"), help="adb serial, if more than one device")
    ap.add_argument("--pin", default=cfg.get("phone_pin"), help="phone lock PIN, if you want the bridge to type it")
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--serve", type=int, default=8765)
    ap.add_argument("--stub", action="store_true", help="run with no devices, for checking the page")
    ap.add_argument("--scan", action="store_true", help="look for the TV on this network and exit")
    ap.add_argument("--devices", action="store_true", help="show the TV and the phone adb can see, then exit")
    args = ap.parse_args()

    if args.scan:
        sys.exit(ssdp_scan())

    if args.devices:
        print("tv host:", args.host or "not set")
        adb = find_adb()
        print("adb:", adb or "NOT FOUND, install Android platform-tools")
        if adb:
            p = subprocess.run([adb, "devices", "-l"], capture_output=True, text=True)
            print(p.stdout.strip() or p.stderr.strip())
        sys.exit(0)

    Handler.token = secrets.token_urlsafe(18)
    Handler.tv = TV(args.host, args.mac, args.stub, args.port)
    Handler.phone = Phone(args.phone, args.pin, cfg.get("contacts"), cfg.get("apps"), args.stub)
    Handler.voice = Voice()
    Handler.chat = Chat()
    Handler.tv.start()
    Handler.phone.start()

    server = ThreadingHTTPServer(("0.0.0.0", args.serve), Handler)
    print("Jarvis bridge on http://localhost:%d  (same wifi: http://<this-mac-ip>:%d)" % (args.serve, args.serve))
    print("tv:", "stub" if args.stub else (args.host or "not set"))
    print("phone:", "stub" if args.stub else (find_adb() or "adb not found"))
    print("voice:", "installed" if Handler.voice.installed() else "not installed, the browser voice will be used")
    _cs = Handler.chat.state()
    if not _cs["running"]:
        print("chat: ollama is not running, questions will say so")
    elif not _cs["ready"]:
        print("chat: ollama is up but %s is not pulled, run bash mac/setup_jarvis_chat.sh --model %s" % (_cs["model"], _cs["model"]))
    else:
        print("chat: %s, local" % _cs["model"])
    print("Ctrl-C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped.")


if __name__ == "__main__":
    main()
