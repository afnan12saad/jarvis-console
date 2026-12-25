Jarvis console

A single page home console for Mohammed's own devices: a live clock and system panel, a real command line, and real device control through a small bridge on his Mac.

Two halves

| What | Where | What it is |
| --- | --- | --- |
| The public console | `index.html` | The page live on Cloudflare Pages. Design and showcase: the clock, the telemetry, the command line, the event log. No devices attached. |
| The Mac side | `mac/` | The bridge that drives the TV and the phone, plus the local copy of the console that talks to it. |

Inside `mac/`: `start.sh` starts everything, `jarvis_bridge.py` is the bridge, `local.html` is the console page it serves at http://localhost:8765, `setup_jarvis_voice.sh` installs the offline voice once, `setup_jarvis_chat.sh` installs the local conversation model, `manifest.webmanifest` with `icons/` is the app icon, and `SETUP.md` has the one-time steps.

Set up, once

    git clone https://github.com/afnan12saad/jarvis-console.git
    cd jarvis-console
    bash mac/setup_jarvis_voice.sh
    bash mac/setup_jarvis_chat.sh
    bash mac/start.sh

The voice step comes first. `mac/setup_jarvis_voice.sh` downloads the offline voice model once, about 415 MB, free, no account, into ~/.jarvis/voice, and takes a few minutes. If you skip it, `bash mac/start.sh` still runs: the console falls back to the browser voice and says in the event log which voice it used.

The conversation step is optional and can wait. `mac/setup_jarvis_chat.sh` installs Ollama, a free local model runner, and pulls llama3.2:3b, about 2 GB, after telling you the size and asking. Skip it and every command still works; a question then says out loud that the local model is not there, rather than going quiet. Add `--small` to pull the 1.3 GB model instead.

The first run of `bash mac/start.sh` also asks for the phone's lock PIN once, with the typing hidden, and writes it to config.json beside the scripts with owner-only permissions. Press Enter to skip that. A config that is already there is never overwritten.

Then open http://localhost:8765. To update later, `git pull` then `bash mac/start.sh` again; re-running either setup script is safe and skips whatever is already downloaded. Nothing leaves the Mac: no cloud, no account, no telemetry.

The public page

index.html is the whole app. One file, no build step, no dependencies, nothing loaded from anywhere else.
Live at https://home-dashboard-832.pages.dev
This repo is the source for that Pages site.

What it shows today

Real readings from whatever browser opens it: time, uptime, frame rate measured off requestAnimationFrame (a dash, not a zero, when the browser is not drawing frames), latency from a real request to the page's own origin, connection type, memory and battery where the browser exposes them, viewport and device pixel ratio, user agent, and an event log fed by real events.

Five device slots: television, air conditioner, living room lights, air purifier, front door camera. On the public page these are placeholders and read Unavailable. No fake states, no invented numbers, no pretend camera feed.

Voice and commands

The command line answers typed and spoken commands, and speaks back. The public page uses the browser voice; the Mac bridge uses the offline voice model when it is installed, and says in the event log which one it used. The local voice is a young, slightly mechanical take on a light male voice, and there are four takes to switch between with one word: `~/.jarvis/voice/style.sh machine`, or subtle, digital, plain. It applies to the next line spoken. A device change only happens from a command typed or spoken on purpose: a loose phrase or a model's guess is shown as a suggestion and not run.

Anything that is not a command is a question. With the local model installed, the Mac console sends it there, prints the answer, and speaks it in the same voice. Commands always win: the console checks every device command first, and only what is left over reaches the model. The model's words are spoken and logged and nothing more; it cannot move the television, the phone or anything else, and it is told so.

As an app

For a double click and no Terminal at all: `bash mac/install_jarvis_app.sh` builds Jarvis.app into /Applications, registers it to start silently at login, and a double click starts the bridge in the background and opens the console. If the bridge is already running it just opens the console. `bash mac/install_jarvis_app.sh --remove` undoes it.

The console also carries its own icon and manifest, so it can sit in the Dock instead of a browser tab.
Safari: open http://localhost:8765, then Share, then Add to Dock.
Chrome: open it, then the install button in the address bar, or the menu, Cast Save and Share, Install page as app.
The icon is the console's own mark: near-black field, green dial, one lit arc. Nothing to download; it comes from the bridge.

Local use of the public page

Double click index.html. Two things behave differently from a file: the ping has no web origin to measure, and the browser may block clipboard access. The page reports both in the event log instead of showing a number it does not have.

Design

True black, one warm amber core, thin hairline panels, mono type, one ringed dial. No purple, no emoji icons, no invented metrics, no em dashes.

The public page is the amber build. The local console on the Mac wears the green skin, taken from the c/ variant: same layout, same panels, same behaviour, a green core instead of amber. The four device slots that report nothing keep an amber dot, as that skin does.

Next steps: see PLAN.md.

Deploy

This repo is connected to the Cloudflare Pages project home-dashboard, so a push to main deploys the site. No build step: the build command is empty and the output directory is the repo root.

a/, b/ and c/ hold the earlier colour variants of the same page, kept so those links keep working. The console at the root is the one in use.
