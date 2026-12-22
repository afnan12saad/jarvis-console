# Jarvis console

A single page home console for Mohammed's own devices: a live clock and system panel today, real device control later.

- `index.html` is the whole app. One file, no build step, no dependencies, nothing loaded from anywhere else.
- Live at https://home-dashboard-832.pages.dev
- This repo is the source for that Pages site.

## What it shows today

Real readings from whatever browser opens it: time, uptime, frame rate measured off requestAnimationFrame, latency from a real request to the page's own origin, connection type, memory and battery where the browser exposes them, viewport and device pixel ratio, user agent, and an event log fed by real events (load, ping, resize, visibility change, network change, button presses).

Five device slots: television, air conditioner, living room lights, air purifier, front door camera. These are placeholders, not live devices. Each one reads Unavailable until a bridge is paired. No fake states, no invented numbers, no pretend camera feed.

## Local use

Double click `index.html`. Two things behave differently from a file: the ping has no web origin to measure, and the browser may block clipboard access. The page reports both in the event log instead of showing a number it does not have.

## Design

Near black and cyan, mono type, thin panel rules, one ringed dial. No purple, no emoji icons, no invented metrics, no em dashes.

Next steps: see [PLAN.md](PLAN.md).

## Deploy

This repo is connected to the Cloudflare Pages project `home-dashboard`, so a push to `main` deploys the site. No build step: the build command is empty and the output directory is the repo root.

`a/`, `b/` and `c/` hold the earlier colour variants of the same page, kept so those links keep working. The cyan console at the root is the one in use.
