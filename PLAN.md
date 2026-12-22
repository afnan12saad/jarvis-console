# Plan

## What this is meant to be

A Jarvis style console for Mohammed's own devices. It opens on the MacBook and on the Android phone, it looks like something a senior developer built rather than a template, it keeps working offline where it can, and it costs nothing.

## What exists today

- One page, one file, no dependencies. Live at https://home-dashboard-832.pages.dev, source in this repo.
- Real readings from the browser: clock, uptime, frame rate, latency to the page's own origin, connection type, memory and battery where the browser exposes them, viewport, user agent, and a log fed by real events.
- Five device slots that read Unavailable. Nothing is connected yet, so nothing pretends to be.
- The design is settled: the cyan console that was approved. Later steps add function, they do not restyle the page. If a step would change how it looks, ask first.

## The eight Mac commands

The v1 plan File at https://files.instinct.com/71job3mj0fpo-jarvis-v1-eight-commands-mac-only could not be opened while this repo was set up, so this section is deliberately blank. It needs the eight commands copied from that File. They are not written here from memory, because a wrong command would be worse than a missing one.

## Next step: Home Assistant, on the 24th

- Home Assistant runs on the MacBook, on the home network. The console talks to it to read and switch the five devices.
- The catch: it only works while the Mac is on and at home. If the laptop is asleep, or he is away from the house, the device slots go back to Unavailable. That is the honest state, not a bug.
- The page keeps its current look. The slots gain real states, On, Off and Unavailable, once the bridge answers.

## Open questions

- Which devices first: the five already on the page, or something else in the house?
- Does the MacBook stay on and awake when he leaves the house?
- Should the console be reachable outside the home network, or only at home?
