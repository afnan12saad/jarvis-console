#!/usr/bin/env python3
"""Build local.html from the current live console page.

Only the device wiring changes: the Television row gets an id, a control strip
is added under the device list, and the console's own tv / devices commands read
the bridge instead of saying nothing is paired. Styling, layout and every other
panel are untouched.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = next((p for p in (os.path.join(HERE, "index.html"),
                        os.path.join(os.path.dirname(HERE), "index.html"))
            if os.path.isfile(p)), os.path.join(HERE, "index.html"))
OUT = os.path.join(HERE, "local.html")

TV_ROW = '<li class="dev"><span class="led amber" aria-hidden="true"></span><span class="name">Television</span><span class="st">Unavailable</span></li>'
TV_ROW_NEW = '<li class="dev" id="dev-tv"><span class="led amber" aria-hidden="true"></span><span class="name">Television</span><span class="st">Unavailable</span></li>'

NOTE = '<p class="dev-note">No bridge is paired, so none of these report a state. Each slot switches to On or Off when a real source is connected.</p>'
NOTE_NEW = '''<p class="dev-note">The television is read from the bridge on this Mac, over the home wifi. The other four slots are still placeholders and stay Unavailable.</p>
      <div class="tv-ctl" id="tv-ctl" aria-label="Television controls">
        <button type="button" id="tv-power">Power on</button>
        <span class="sep" aria-hidden="true"></span>
        <button type="button" data-need-live="1" data-key="KEY_VOLUMEDOWN" disabled>Vol -</button>
        <button type="button" data-need-live="1" data-key="KEY_MUTE" disabled>Mute</button>
        <button type="button" data-need-live="1" data-key="KEY_VOLUMEUP" disabled>Vol +</button>
        <span class="sep" aria-hidden="true"></span>
        <button type="button" data-need-live="1" data-app="YouTube" disabled>YouTube</button>
        <button type="button" data-need-live="1" data-app="Netflix" disabled>Netflix</button>
        <button type="button" data-need-live="1" data-app="Prime Video" disabled>Prime</button>
        <span class="hint" id="tv-hint">connecting</span>
      </div>'''

FOOT = '<p class="foot">Every number on this page is read from this browser or from the edge serving it. No device and no Mac is connected yet, so device and Mac commands say so instead of acting.</p>'
FOOT_NEW = '<p class="foot">Local build, served by the bridge on this Mac over the home wifi. The television reports only while this Mac is awake and on this network. Every other number on this page is read from this browser or from the edge serving it, and the other four devices are still not connected.</p>'

STATUS = "    log('devices 0 of 5 reporting, no bridge paired');"
STATUS_NEW = "    log('devices ' + (window.jarvisTV && window.jarvisTV.ready() ? '1 of 5 reporting, television live' : '0 of 5 reporting, no bridge paired'));"

SHOWDEV = "      log(DEVICES[i].name + ', unavailable, no bridge paired', 'warn');"
SHOWDEV_NEW = """      if (DEVICES[i].name === 'television' && window.jarvisTV) {
        log(window.jarvisTV.line(), window.jarvisTV.ready() ? '' : 'warn');
        continue;
      }
      log(DEVICES[i].name + ', unavailable, no bridge paired', 'warn');"""

RUN = "    say(device.name + ' ' + act + ', recognised, not run, no device is connected yet', 'warn', 'low');"
CALL = "    if (device) { runDevice(device, parts.slice(1).join(' ')); return; }"
CALL_NEW = "    if (device) { runDevice(device, parts.slice(1).join(' '), source); return; }"
SIG = "  function runDevice(device, action) {"
SIG_NEW = "  function runDevice(device, action, source) {"
RUN_NEW = """    if (device.name === 'television' && window.jarvisTV && window.jarvisTV.ready()) {
      var said = String(act || '').toLowerCase();
      if (said === 'state' || (source !== 'loose' && source !== 'ai')) {
        window.jarvisTV.command(said);
        return;
      }
      say('television ' + esc(said) + ', not run from a loose match or a model guess, type it or say it yourself', 'warn', 'low');
      return;
    }
    say(device.name + ' ' + act + ', recognised, not run, no device is connected yet', 'warn');"""

CSS = '''<style id="local-bridge-css">
  .tv-ctl{display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-top:10px}
  .tv-ctl .sep{width:1px; height:15px; background:var(--line); margin:0 2px}
  .tv-ctl .hint{font-size:9px; letter-spacing:.13em; color:var(--dim); text-transform:uppercase}
  .tv-ctl button[disabled]{opacity:.4; cursor:default}
</style>
</head>'''

JS = r'''<script id="local-bridge-js">
(function () {
  'use strict';
  var row = document.getElementById('dev-tv');
  if (!row) return;
  var led = row.querySelector('.led');
  var st = row.querySelector('.st');
  var count = document.getElementById('dev-count');
  var hint = document.getElementById('tv-hint');
  var logEl = document.getElementById('log');
  var logCount = document.getElementById('log-count');
  var powerBtn = document.getElementById('tv-power');
  var ctl = document.getElementById('tv-ctl');
  var TOKEN = '__JARVIS_TOKEN__';
  var live = false;
  var model = null;
  var phoneLive = false;
  var phoneModel = null;
  var phoneAndroid = null;
  var voiceInstalled = false;
  var voiceTold = '';

  function pad(n, w) { return String(n).padStart(w || 2, '0'); }
  function stamp() {
    var d = new Date();
    return pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds()) + '.' + pad(d.getMilliseconds(), 3);
  }
  function esc(t) {
    return String(t).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  function say(html, cls) {
    if (!logEl) return;
    var line = document.createElement('div');
    line.className = 'ln' + (cls ? ' ' + cls : '');
    var t = document.createElement('span'); t.className = 't'; t.textContent = stamp();
    var m = document.createElement('span'); m.className = 'm'; m.innerHTML = html;
    line.appendChild(t); line.appendChild(m);
    logEl.appendChild(line);
    if (logCount) logCount.textContent = logEl.children.length + ' lines';
    logEl.scrollTop = logEl.scrollHeight;
  }
  function paint(s) {
    var tv = (s && s.tv) || {};
    var ph = (s && s.phone) || {};
    var ok = !!tv.connected;
    if (ok !== live) {
      say('television <span class="v">' + (ok ? 'on' : 'no answer') + '</span>' +
          (ok && tv.model ? ', ' + esc(tv.model) : '') + ', from the bridge on this mac', ok ? '' : 'warn');
    }
    live = ok;
    if (tv.model) { model = tv.model; }
    phoneLive = !!ph.connected;
    phoneModel = ph.model || phoneModel;
    phoneAndroid = ph.android || phoneAndroid;
    voiceInstalled = !!(s && s.voice && s.voice.installed);
    led.className = 'led ' + (ok ? 'green' : 'off');
    st.textContent = ok ? 'On' : 'Off';
    if (count) count.textContent = (ok ? '1' : '0') + ' of 5';
    hint.textContent = ok ? 'connected' : 'no answer from the tv';
    powerBtn.textContent = ok ? 'Power off' : 'Power on';
    var mode = document.getElementById('cmd-mode');
    if (mode) { mode.textContent = ok ? 'TV BRIDGE' : (phoneLive ? 'PHONE BRIDGE' : 'NO BRIDGE'); }
    var btns = ctl.querySelectorAll('button[data-need-live]');
    for (var i = 0; i < btns.length; i++) { btns[i].disabled = !ok; }
  }
  function poll() {
    fetch('/api/state', { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(paint)
      .catch(function () { paint({ tv: { connected: false }, phone: { connected: false } }); });
  }
  function post(url, body, label) {
    fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-jarvis-token': TOKEN }, body: JSON.stringify(body) })
      .then(function (r) { return r.json(); })
      .then(function (res) {
        if (res.ok) { say(label + ' <span class="v">sent</span>'); if (window.consoleSpeak) { window.consoleSpeak(label, 'good'); } }
        else { say(label + ' not sent, ' + esc(res.error || 'no reason given'), 'warn'); if (window.consoleSpeak) { window.consoleSpeak('not sent, ' + (res.error || 'no reason given'), 'low'); } }
        setTimeout(poll, 700);
      })
      .catch(function () { say(label + ' not sent, the bridge is not running', 'warn'); });
  }

  var TONE_MAP = { neutral: 'dry', good: 'calm', low: 'flat' };
  var audioQueue = [];
  var audioPlaying = false;

  function playNext() {
    if (audioPlaying || !audioQueue.length) { return; }
    var blob = audioQueue.shift();
    audioPlaying = true;
    var url = URL.createObjectURL(blob);
    var a = new Audio(url);
    function done() { try { URL.revokeObjectURL(url); } catch (e) {} audioPlaying = false; playNext(); }
    a.onended = done;
    a.onerror = done;
    var p = a.play();
    if (p && p.catch) { p.catch(done); }
  }

  function voiceNote(which) {
    if (voiceTold === which) { return; }
    voiceTold = which;
    if (which === 'jarvis') {
      say('voice <span class="v">jarvis</span>, the model on this mac');
    } else {
      say('voice <span class="v">browser</span>, the mac voice is not installed, this is the fallback', 'warn');
    }
  }

  window.jarvisVoice = {
    installed: function () { return voiceInstalled; },
    say: function (text, tone) {
      if (!voiceInstalled) { voiceNote('browser'); return false; }
      var bTone = TONE_MAP[tone] || 'dry';
      fetch('/api/voice', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jarvis-token': TOKEN },
        body: JSON.stringify({ text: text, tone: bTone })
      })
        .then(function (r) { if (!r.ok) { throw new Error('voice ' + r.status); } return r.blob(); })
        .then(function (b) { audioQueue.push(b); playNext(); voiceNote('jarvis'); })
        .catch(function () { voiceNote('browser'); if (window.consoleSpeakRaw) { window.consoleSpeakRaw(text, tone); } });
      return true;
    }
  };

  window.jarvisTV = {
    ready: function () { return live; },
    line: function () {
      if (!live) { return 'television, <span class="v">no answer</span>, the bridge is running but the tv did not answer'; }
      return 'television, <span class="v">on</span>' + (model ? ', ' + esc(model) : '') + ', local bridge';
    },
    command: function (act) {
      var a = String(act || '').toLowerCase();
      if (a === 'state') {
        say('television, <span class="v">' + (live ? 'on' : 'off or out of reach') + '</span>' +
            (model ? ', ' + esc(model) : '') + ', from the bridge on this mac');
        return;
      }
      if (a === 'toggle') { a = live ? 'off' : 'on'; }
      if (a === 'on') { post('/api/tv/power', { on: true }, 'television on'); return; }
      if (a === 'off') { post('/api/tv/power', { on: false }, 'television off'); return; }
    }
  };


  var talking = false;
  window.jarvisLocal = {
    ask: function (text, source) {
      if (talking) { say('still answering the last question, one moment', 'warn'); return; }
      talking = true;
      var started = Date.now();
      var firstAt = null;
      var done = false;
      say('<span class="v">ask</span> ' + esc(text) + ', <span class="v">local</span>');
      function finish() { talking = false; }
      function speakLine(line) {
        if (firstAt === null) { firstAt = (Date.now() - started) / 1000; }
        say('<span class="v">jarvis</span> ' + esc(line));
        if (window.consoleSpeak) { window.consoleSpeak(line, 'neutral'); }
      }
      function failed(why) {
        if (done) { return; }
        done = true;
        finish();
        say('<span class="v">jarvis</span> not answered, ' + esc(why), 'warn');
        if (window.consoleSpeak) { window.consoleSpeak('not answered, ' + why, 'low'); }
      }
      fetch('/api/ask/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-jarvis-token': TOKEN },
        body: JSON.stringify({ q: text })
      })
        .then(function (r) {
          if (!r.ok || !r.body) {
            return r.json().then(function (b) { failed((b && b.error) || 'the local model did not answer'); });
          }
          var reader = r.body.getReader();
          var dec = new TextDecoder();
          var buf = '';
          function pump() {
            return reader.read().then(function (res) {
              if (res.done) { if (!done) { done = true; finish(); } return; }
              buf += dec.decode(res.value, { stream: true });
              var lines = buf.split('\n');
              buf = lines.pop();
              for (var i = 0; i < lines.length; i++) {
                var raw = lines[i].trim();
                if (!raw) { continue; }
                var o = null;
                try { o = JSON.parse(raw); } catch (e) { o = null; }
                if (!o) { continue; }
                if (o.s) { speakLine(o.s); }
                else if (o.error) { failed(o.error); }
                else if (o.done) {
                  if (!done) { done = true; finish(); }
                  var secs = ((Date.now() - started) / 1000).toFixed(1);
                  var first = firstAt === null ? 'never' : firstAt.toFixed(1);
                  say('answered in <span class="v">' + secs + 's</span>, first line at <span class="v">' + first + 's</span>');
                }
              }
              return pump();
            });
          }
          return pump();
        })
        .catch(function () { failed('the bridge is not running'); });
    }
  };

  window.jarvisPhone = {
    ready: function () { return phoneLive; },
    line: function () {
      if (!phoneLive) { return 'phone, <span class="v">not connected</span>, no adb device on this mac'; }
      return 'phone, <span class="v">connected</span>' + (phoneModel ? ', ' + esc(phoneModel) : '') +
        (phoneAndroid ? ', android ' + esc(phoneAndroid) : '') + ', over adb';
    },
    command: function (act, arg) {
      var a = String(act || '').toLowerCase();
      if (a === 'state') { say(window.jarvisPhone.line(), phoneLive ? '' : 'warn'); return; }
      if (!phoneLive) {
        say('phone ' + esc(a) + ', no phone is connected over adb, nothing was sent', 'warn');
        if (window.consoleSpeak) { window.consoleSpeak('no phone is connected', 'low'); }
        return;
      }
      var label = 'phone ' + a + (arg ? ' ' + arg : '');
      if (a === 'unlock') { post('/api/phone/unlock', {}, label); return; }
      if (a === 'app') { post('/api/phone/app', { app: arg || '' }, label); return; }
      if (a === 'call') { post('/api/phone/call', { name: arg || '' }, label); return; }
      if (a === 'key') { post('/api/phone/key', { key: arg || '' }, label); return; }
      say('phone ' + esc(a) + ', the bridge does not do that', 'warn');
    }
  };

  powerBtn.addEventListener('click', function () {
    if (live) { post('/api/tv/power', { on: false }, 'television off'); }
    else { post('/api/tv/power', { on: true }, 'television on'); }
  });
  ctl.addEventListener('click', function (ev) {
    var b = ev.target.closest ? ev.target.closest('button') : null;
    if (!b || b === powerBtn) return;
    if (b.dataset.key) { post('/api/tv/key', { key: b.dataset.key }, 'television ' + b.textContent.trim().toLowerCase()); }
    if (b.dataset.app) { post('/api/tv/app', { app: b.dataset.app }, b.dataset.app.toLowerCase() + ' on the television'); }
  });
  poll();
  setInterval(poll, 3000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) { poll(); } });
})();
</script>
</body>'''

AMBER_ICON = ("<link rel=\"icon\" href=\"data:image/svg+xml,"
              "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
              "%3Crect width='64' height='64' rx='14' fill='%23040705'/%3E"
              "%3Ccircle cx='32' cy='32' r='19' fill='none' stroke='%235BE49B' stroke-width='3'/%3E"
              "%3Ccircle cx='32' cy='32' r='4' fill='%23A6F7C9'/%3E%3C/svg%3E\">")


# The green repaint. Same structure as the amber ambience block in index.html,
# with the palette values from the /c skin of this console, so it is the green
# already on the site. One dict, one block: re-tinting means editing PALETTE.
PALETTE = dict(
    bg="#040705", panel="#071009", panel2="#071009",
    line="rgba(91,228,155,.16)", line2="rgba(91,228,155,.34)",
    text="#CFF3DA", label="#5F8A6C", dim="#3E5C48",
    cyan="#5BE49B", green="#5BE49B", amber="#E0A33A",
    arc="#6BEFA8", bright="#A6F7C9", time="#E8FFF0",
)

GREEN = """
<style id="green">
  /* One palette, green on near black, taken from the /c skin. The core is the brightest thing here. */
  :root{
    --bg:%(bg)s;
    --panel:%(bg)s;
    --panel-2:%(panel2)s;
    --line:%(line)s;
    --line-2:%(line2)s;
    --text:%(text)s;
    --label:%(label)s;
    --dim:%(dim)s;
    --cyan:%(cyan)s;
    --green:%(green)s;
    --amber:%(amber)s;
  }
  body{
    background:%(bg)s;
    background-image:radial-gradient(circle at 50%% 34%%, rgba(70,220,140,.055) 0%%, rgba(60,210,130,.02) 28%%, transparent 58%%);
    background-repeat:no-repeat;
  }
  .panel{
    background:rgba(7,16,9,.55);
    border-color:rgba(91,228,155,.17);
    box-shadow:0 0 0 1px rgba(0,0,0,.6), 0 0 28px rgba(60,210,130,.035) inset;
    backdrop-filter:blur(2px);
  }
  .edge{color:#6E9A7C; background:%(bg)s}
  .edge-r{color:var(--dim)}
  .ln .m{color:#A9CBB6}
  .ln.warn .m{color:#7C9E88}
  .ln .m .v{color:#8DF0B8}

  /* the core */
  .dial-wrap::before{
    content:""; position:absolute; inset:-16%%; border-radius:50%%; z-index:-2;
    background:radial-gradient(circle at 50%% 50%%,
      rgba(70,225,145,.20) 0%%,
      rgba(60,210,130,.10) 30%%,
      rgba(50,190,115,.035) 52%%,
      transparent 70%%);
  }
  .dial-wrap::after{
    content:""; position:absolute; inset:4%%; border-radius:50%%; z-index:-1;
    background:repeating-conic-gradient(from 0deg,
      rgba(140,240,185,.32) 0deg .3deg,
      transparent .3deg 7.2deg);
    -webkit-mask:radial-gradient(circle, transparent 56%%, #000 58%%, #000 95%%, transparent 97%%);
    mask:radial-gradient(circle, transparent 56%%, #000 58%%, #000 95%%, transparent 97%%);
    opacity:.62;
  }
  .dial .ring-outer{stroke:rgba(91,228,155,.30); stroke-width:1}
  .dial .ring-inner{stroke:rgba(91,228,155,.20); stroke-width:1}
  .dial .ring-mid{stroke:rgba(91,228,155,.13); stroke-width:1}
  .dial .tick{stroke:rgba(91,228,155,.26); stroke-width:1}
  .dial .tick.major{stroke:rgba(140,240,185,.85); stroke-width:1.6}
  .dial .arc-track{stroke:rgba(91,228,155,.10); stroke-width:2.5}
  .dial .arc{stroke:%(arc)s; filter:drop-shadow(0 0 5px rgba(60,220,140,.65))}
  .dial-time{color:%(time)s; text-shadow:0 0 18px rgba(60,220,140,.35)}
  .dial-up b{color:%(bright)s}
  .dial-center::before{
    content:""; position:absolute; width:52%%; height:52%%; border-radius:50%%; z-index:-1;
    background:radial-gradient(circle, rgba(70,225,145,.16) 0%%, rgba(60,210,130,.05) 45%%, transparent 70%%);
  }

  /* controls */
  button{border-radius:8px; background:%(panel2)s; border-color:rgba(91,228,155,.18); color:%(label)s}
  button:hover{color:%(text)s; border-color:rgba(91,228,155,.42)}
  button:focus-visible{outline:2px solid %(cyan)s; outline-offset:2px}
  .cmd-input{background:transparent; color:%(text)s}
  .cmd-input::placeholder{color:#4A6B55}
  .mic-btn.listening{color:#04120A; background:%(cyan)s; border-color:%(cyan)s}
  .led.green{background:%(green)s; box-shadow:0 0 7px rgba(91,228,155,.75)}
  .led.amber{background:#B98A34; box-shadow:0 0 6px rgba(224,163,58,.45)}
  .led.cyan{background:%(arc)s; box-shadow:0 0 7px rgba(91,228,155,.7)}
  .led.off{background:#12251A; box-shadow:none}
  ::selection{background:rgba(91,228,155,.25)}
</style>
""" % PALETTE

HEAD = """<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#000000">
<meta name="application-name" content="Jarvis">
<meta name="apple-mobile-web-app-title" content="Jarvis">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="/favicon-16.png" sizes="16x16" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
"""

BOOT = "  log('bridge, none paired, device and Mac commands will say so');"
BOOT_NEW = "  log('bridge, television only, the Mac commands still say so');"

ASK = (
    ("    if (source === 'voice') {\n      say('no command matched that, nothing was run', 'warn', 'low');\n    }\n    ask(line);", "    // Nothing matched a command. On the Mac bridge that means a question: the\n    // local model answers and the console speaks it. The public page has no\n    // jarvisLocal, so it keeps its own question path untouched.\n    if (window.jarvisLocal && window.jarvisLocal.ask) { window.jarvisLocal.ask(line, source); return; }\n    if (source === 'voice') {\n      say('no command matched that, nothing was run', 'warn', 'low');\n    }\n    ask(line);", 'conversation hook'),
)

PAIRS = (
    (TV_ROW, TV_ROW_NEW, 'tv row'),
    (NOTE, NOTE_NEW, 'dev note'),
    (FOOT, FOOT_NEW, 'foot'),
    (STATUS, STATUS_NEW, 'status line'),
    (SHOWDEV, SHOWDEV_NEW, 'showDevices'),
    (RUN, RUN_NEW, 'runDevice'),
    (CALL, CALL_NEW, 'runDevice call'),
    (SIG, SIG_NEW, 'runDevice signature'),
    (BOOT, BOOT_NEW, 'bridge boot line'),
)


def main():
    with open(SRC, encoding='utf-8') as fh:
        html = fh.read()
    # the inline favicon in index.html is the old cyan mark; the local page is amber
    html, n = re.subn(r'<link rel="icon" href="data:image/svg\+xml,[^"]*">', AMBER_ICON, html, count=1)
    if n != 1:
        print('MISS: favicon swap')
        sys.exit(1)
    for old, new, name in ASK + PAIRS:
        if old not in html:
            print('MISS:', name)
            sys.exit(1)
        html = html.replace(old, new, 1)
    for anchor, block, name in (('</head>', HEAD + CSS + GREEN, 'head+css+green'), ('</body>', JS, 'js')):
        if anchor not in html:
            print('MISS:', name)
            sys.exit(1)
        html = html.replace(anchor, block, 1)
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write(html)
    print('wrote', OUT, len(html), 'bytes')


if __name__ == '__main__':
    main()
