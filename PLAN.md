# Plan

## What this is meant to be

A Jarvis style console for Mohammed's own devices. It opens on the MacBook and on the Android phone, it looks like something a senior developer built rather than a template, it keeps working offline where it can, and it costs nothing.

## What exists today

- One page, one file, no dependencies. Live at https://home-dashboard-832.pages.dev, source in this repo.
- Real readings from the browser: clock, uptime, frame rate, latency to the page's own origin, connection type, memory and battery where the browser exposes them, viewport, user agent, and a log fed by real events.
- Five device slots that read Unavailable. Nothing is connected yet, so nothing pretends to be.
- The design is settled: the cyan console that was approved. Later steps add function, they do not restyle the page. If a step would change how it looks, ask first.

## The eight Mac commands

The v1 plan came back with eight commands, in this order. Easy, medium and hard is how much work each one is.

1. Open an app (easy)
2. Volume and music control (easy)
3. Start my project, meaning open a saved project setup in one go (medium)
4. Find a file (medium)
5. Today's calendar (medium)
6. Write this down, dictating a note to a file (medium)
7. Send a message (hard)
8. Lock the screen or take a screenshot (easy)

The stack the plan settled on, all of it free and offline:

- Whisper through whisper.cpp, for hearing
- openWakeWord for the wake word, using its pretrained "hey jarvis" model
- Ollama for understanding
- plain Python for acting
- macOS `shortcuts run` for the actions

What v1 deliberately leaves out, because these are where a live demo breaks:

- always on listening
- typing into other apps
- anything on the phone

Two notes before starting:

- Check the Mac's RAM first with `sysctl hw.memsize`, then pick a 4B or an 8B model.
- Get one command working end to end before adding the rest.

## Next step: Home Assistant, on the 24th

- Home Assistant runs on the MacBook, on the home network. The console talks to it to read and switch the five devices.
- The catch: it only works while the Mac is on and at home. If the laptop is asleep, or he is away from the house, the device slots go back to Unavailable. That is the honest state, not a bug.
- The page keeps its current look. The slots gain real states, On, Off and Unavailable, once the bridge answers.

## Open questions

- Which devices first: the five already on the page, or something else in the house?
- Does the MacBook stay on and awake when he leaves the house?
- Should the console be reachable outside the home network, or only at home?
