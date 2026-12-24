// POST /api/ask
// Answers a free-text question with Cloudflare Workers AI (free tier).
// The console sends anything that is not one of its own commands here.
// Every request must carry the console passcode in the x-console-pass header.

const MODEL = '@cf/meta/llama-3.1-8b-instruct-fp8-fast';

const SYSTEM = [
  'You are the assistant inside a small home console terminal, the kind a person keeps open on a phone.',
  'Answer in plain text, short and useful: two or three sentences, at most 60 words.',
  'No markdown, no bullet points, no headings, no emoji, no em dashes.',
  'You can only talk. You cannot control or use anything: no lights, television, air conditioner, purifier, camera, music, volume, messages, notes, calendar, reminders, files, apps or the Mac. Never say or suggest that you can, not even with a condition such as if it is connected. If asked, say plainly that the console cannot do that yet.',
  'If you are not sure of a fact, say you are not sure. Never invent an answer.',
  'If the person is asking for something the console itself can do, do not explain and do not chat: reply with exactly one line, COMMAND: <command>, and nothing else.',
  'The only commands you may send that way are: help, status, devices, ip, version, ping, clear, mic, tv on, tv off, tv state, lights on, lights off, lights state, ac on, ac off, ac state, purifier on, purifier off, camera state, open APP, volume up, volume down, volume mute, music play, music pause, music next, project, find NAME, today, note TEXT, message CONTACT TEXT, lock, screenshot.',
  'For anything else, answer normally in plain words.'
].join(' ');

const WINDOW_MS = 10 * 60 * 1000;
const MAX_ASKS = 40;
const MAX_WRONG = 8;
const MAX_WRONG_VOICE = 20;
const seen = new Map();

function json(body, status) {
  return new Response(JSON.stringify(body), {
    status: status,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'cache-control': 'no-store'
    }
  });
}

function norm(v) {
  return String(v || '').toLowerCase().replace(/[\s\-_.,'"`!?;:()\[\]{}]/g, '');
}

function same(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string') { return false; }
  if (a.length !== b.length) { return false; }
  let diff = 0;
  for (let i = 0; i < a.length; i++) { diff |= a.charCodeAt(i) ^ b.charCodeAt(i); }
  return diff === 0;
}

const HEADS = ['help', 'status', 'devices', 'device', 'ip', 'version', 'about', 'ping', 'clear', 'mic', 'voice',
  'open', 'volume', 'vol', 'music', 'project', 'find', 'search', 'today', 'calendar', 'agenda', 'note', 'message', 'msg',
  'lock', 'screenshot', 'shot', 'screen', 'tv', 'television', 'telly', 'ac', 'aircon', 'conditioner',
  'lights', 'light', 'lamp', 'lamps', 'purifier', 'filter', 'camera', 'door'];

function asCommand(text) {
  const m = /^\s*(?:command|run)\s*:\s*(.+?)\s*$/i.exec(String(text || ''));
  if (!m) { return ''; }
  let cmd = m[1].replace(/[`"']/g, '').replace(/\s+/g, ' ').trim();
  if (cmd.length > 60) { return ''; }
  const head = cmd.toLowerCase().split(' ')[0];
  if (HEADS.indexOf(head) === -1) { return ''; }
  return cmd;
}

function tidy(text) {
  let out = String(text || '');
  out = out.replace(/\u2014/g, ',').replace(/\u2013/g, '-');
  out = out.replace(/```[\s\S]*?```/g, ' ');
  out = out.replace(/[*_#`>]+/g, ' ');
  out = out.replace(/^\s*[-\u2022]\s+/gm, ' ');
  out = out.replace(/\s+/g, ' ').trim();
  return out;
}

export async function onRequestPost(context) {
  const request = context.request;
  const env = context.env;
  const ip = request.headers.get('cf-connecting-ip') || 'unknown';
  const now = Date.now();

  let rec = seen.get(ip);
  if (!rec) { rec = { asks: [], wrong: [], wrongVoice: [] }; seen.set(ip, rec); }
  if (!rec.wrongVoice) { rec.wrongVoice = []; }
  rec.asks = rec.asks.filter((t) => now - t < WINDOW_MS);
  rec.wrong = rec.wrong.filter((t) => now - t < WINDOW_MS);
  rec.wrongVoice = rec.wrongVoice.filter((t) => now - t < WINDOW_MS);

  if (rec.wrong.length >= MAX_WRONG) {
    return json({ error: 'limited', message: 'too many wrong passcodes, wait a few minutes' }, 429);
  }
  if (rec.asks.length >= MAX_ASKS) {
    return json({ error: 'limited', message: 'that is a lot of questions for ten minutes, try again shortly' }, 429);
  }

  const expected = env.PASSCODE;
  if (!expected) {
    return json({ error: 'no_passcode', message: 'no passcode is set on the server, questions are off' }, 503);
  }

  const given = request.headers.get('x-console-pass') || '';
  const spoken = (request.headers.get('x-console-src') || '') === 'voice';
  if (spoken && rec.wrongVoice.length >= MAX_WRONG_VOICE) {
    return json({ error: 'limited', message: 'too many spoken tries, type the passcode or wait a few minutes' }, 429);
  }
  const ok = spoken ? (same(given, expected) || same(norm(given), norm(expected))) : same(given, expected);
  if (!ok) {
    if (spoken) { rec.wrongVoice.push(now); } else { rec.wrong.push(now); }
    return json({ error: 'passcode', message: 'wrong passcode' }, 401);
  }

  let body = null;
  try { body = await request.json(); } catch (e) { body = null; }
  const q = tidy(body && body.q ? body.q : '');
  if (!q) { return json({ error: 'empty', message: 'no question was sent' }, 400); }
  if (q.length > 400) {
    return json({ error: 'long', message: 'that question is too long, keep it under 400 characters' }, 400);
  }

  if (!env.AI || typeof env.AI.run !== 'function') {
    return json({ error: 'no_binding', message: 'Workers AI is not bound to this project' }, 503);
  }

  rec.asks.push(now);

  try {
    const out = await env.AI.run(MODEL, {
      messages: [
        { role: 'system', content: SYSTEM },
        { role: 'user', content: q }
      ],
      max_tokens: 220,
      temperature: 0.4
    });
    const raw = String((out && (out.response || out.result)) || '');
    const command = asCommand(raw);
    if (command) { return json({ command: command, model: MODEL }, 200); }
    const answer = tidy(raw);
    if (!answer) { return json({ error: 'empty', message: 'the model returned nothing' }, 502); }
    return json({ answer: answer.slice(0, 800), model: MODEL }, 200);
  } catch (err) {
    const message = String((err && err.message) || err || '');
    if (/rate|limit|quota|neuron|429|capacity/i.test(message)) {
      return json({ error: 'limited', message: 'the free allowance is used up for now, try later' }, 429);
    }
    return json({ error: 'model', message: 'the model did not answer' }, 502);
  }
}

export async function onRequestGet() {
  return json({ error: 'method', message: 'ask takes a POST, not a GET' }, 405);
}
