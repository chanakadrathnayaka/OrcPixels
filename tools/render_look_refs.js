#!/usr/bin/env node
// Renders the reference pictures the look tests compare against, from the kept design cards'
// own JavaScript (tests/fixtures/looks/cozy_card.js, from ORCP-49, and outdoor_card.js, from
// ORCP-50; the Moon page is in the first). Run it only when a look or a case changes; the pictures are committed, so the tests
// need no node:
//
//     node tools/render_look_refs.js
//
// Writes tests/fixtures/looks/ref/<id>.png (64x64, frame 0) and ref/cases.json (what each
// picture was drawn from). Three things in the cards are patched, each by an exact-text
// replacement that fails loudly if the card changes, because the project's looks differ there
// on purpose:
//   * Glass forecast's top-left time becomes FEELS and the feels-like temperature (a weather
//     screen shows no clock time, only redrawn every 15 minutes).
//   * the condition word comes from the state (SUNNY by day and CLEAR at night, PARTLY, CLOUDY, ...),
//     where the card names every cloud sky CLOUDY and every clear sky CLEAR.
//   * Window nook and Terrarium name the condition the same way; their high and low are the card's own
//     (the temperature plus 3 and minus 4), given to the project's looks through the reading.
//   * Day arc's RISE/SET line, a fixed text in the card, becomes the case's own sun line.
//   * "cloudy" draws the cloud sky without its sun (the card's cloud sky always has one; that is
//     the project's "partly cloudy").
'use strict';
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const ROOT = path.resolve(__dirname, '..');
const FIX = path.join(ROOT, 'tests', 'fixtures', 'looks');
const OUT = path.join(FIX, 'ref');

function patched(file, edits) {
  let src = fs.readFileSync(path.join(FIX, file), 'utf8');
  for (const [from, to] of edits) {
    if (!src.includes(from)) throw new Error('card text not found: ' + from.slice(0, 60));
    src = src.split(from).join(to);
  }
  const m = { exports: {} };
  new Function('module', 'document', src)(m, undefined);
  return m.exports;
}

const NOSUN = [[
  "if (night) moon(cx + cs * 0.2, cy - cs * 0.15, Math.max(3, cs * 0.16), '#fff3cf', '#3a3f6e', 0.62); else sun(cx + cs * 0.22, cy - cs * 0.18, Math.max(3, Math.round(cs * 0.17)), f, '#fff6c8', '#ffcf5c', '#ffd98a');",
  '']];
const FEELS = [[
  "text(fmt(s.h), 3, 3, '#f3f0d7', 1, night ? null : '#2f6f7f');",
  "text('FEELS ' + deg(s.t - 2), 3, 3, '#f3f0d7', 1, night ? null : '#2f6f7f');"],
  ['text(WXNAME[s.wx], 36, 29, ink);', 'text(s.word, 36, 29, ink);'],
  ['text(WXNAME[s.wx], 37, 48, \'#fff1c9\');', 'text(s.word, 37, 48, \'#fff1c9\');'],
  ['var nm = WXNAME[s.wx];', 'var nm = s.word;'],
  ["text(night ? 'RISE 7:58' : 'SET 4:18', 2, 2, night ? '#8a73c2' : '#2e2752');",
   "text(s.sunline, 2, 2, night ? '#8a73c2' : '#2e2752');"]];
// Moon page: the card hard-codes 20 Dec 2026 and works the phase out itself; the project's page
// takes the date text and the phase from livefeeds.moon_phase, so they come from the state.
const MOON = [
  ["var days = (Date.UTC(2026, 11, 20, 12) - Date.UTC(2000, 0, 6, 18, 14)) / 86400000, ph = (days % 29.530588) / 29.530588;", "var ph = s.phase;"],
  ["var top = 'SUN DEC';", "var top = s.top;"],
  ["soft('20', px + 17 - Math.floor(tw('20', 3) / 2), py + 10, 3, '#2a1b33');", "soft(s.day, px + 17 - Math.floor(tw(s.day, 3) / 2), py + 10, 3, '#2a1b33');"]];
const moonCard = patched('cozy_card.js', MOON);
const cozy = patched('cozy_card.js', FEELS);
const cozyNoSun = patched('cozy_card.js', FEELS.concat(NOSUN));

function png(pixels) {                  // pixels: 4096 '#rrggbb' strings
  const raw = Buffer.alloc(64 * (1 + 64 * 3));
  for (let y = 0; y < 64; y++) {
    raw[y * 193] = 0;
    for (let x = 0; x < 64; x++) {
      const c = pixels[y * 64 + x];
      for (let k = 0; k < 3; k++) raw[y * 193 + 1 + x * 3 + k] = parseInt(c.substr(1 + 2 * k, 2), 16);
    }
  }
  const crcT = new Int32Array(256).map((_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c; });
  const crc = (b) => { let c = -1; for (const v of b) c = crcT[(c ^ v) & 255] ^ (c >>> 8); return (c ^ -1) >>> 0; };
  const chunk = (t, d) => { const b = Buffer.alloc(12 + d.length); b.writeUInt32BE(d.length, 0); b.write(t, 4); d.copy(b, 8); b.writeUInt32BE(crc(b.subarray(4, 8 + d.length)), 8 + d.length); return b; };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(64, 0); ihdr.writeUInt32BE(64, 4); ihdr[8] = 8; ihdr[9] = 2;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}

// Glass forecast's hours ahead, as the card derives them from its weather (the project's looks
// are given the same numbers through the reading).
const SEQ = { sun: ['sun', 'sun', 'cloud', 'cloud'], cloud: ['cloud', 'rain', 'cloud', 'sun'], rain: ['rain', 'rain', 'cloud', 'cloud'], snow: ['snow', 'snow', 'cloud', 'snow'], storm: ['storm', 'rain', 'rain', 'cloud'] };

const CASES = [
  // [id, look, module, state]
  ['glass-sunny-noon', 'glass', cozy, { h: 12.5, wx: 'sun', t: 9, word: 'SUNNY' }, 'sunny'],
  ['glass-clear-evening', 'glass', cozy, { h: 17.75, wx: 'sun', t: 3, word: 'SUNNY' }, 'sunny'],
  ['glass-clear-night', 'glass', cozy, { h: 21, wx: 'sun', t: -4, word: 'CLEAR' }, 'clear night'],
  ['glass-partly-morning', 'glass', cozy, { h: 8.25, wx: 'cloud', t: 12, word: 'PARTLY' }, 'partly cloudy'],
  ['glass-partly-night', 'glass', cozy, { h: 23, wx: 'cloud', t: 1, word: 'PARTLY' }, 'partly cloudy'],
  ['glass-cloudy-noon', 'glass', cozyNoSun, { h: 14, wx: 'cloud', t: 7, word: 'CLOUDY' }, 'cloudy'],
  ['glass-rain-dusk', 'glass', cozy, { h: 17.75, wx: 'rain', t: 9, word: 'RAIN' }, 'rain'],
  ['glass-snow-night', 'glass', cozy, { h: 22.18, wx: 'snow', t: -3, word: 'SNOW' }, 'snow'],
  ['glass-storm-day', 'glass', cozy, { h: 13, wx: 'storm', t: 24, word: 'STORM' }, 'thunderstorm'],
  ['cat-clear-morning', 'cat', cozy, { h: 8.25, wx: 'sun', h24: false }, 'sunny'],
  ['cat-partly-noon', 'cat', cozy, { h: 13, wx: 'cloud', h24: false }, 'partly cloudy'],
  ['cat-clear-night-24h', 'cat', cozy, { h: 22.5, wx: 'sun', h24: true }, 'clear night'],
  ['cat-cloudy-dusk', 'cat', cozyNoSun, { h: 17.75, wx: 'cloud', h24: true }, 'cloudy'],
  ['nook-sunny-noon', 'nook', cozy, { h: 12.5, wx: 'sun', t: 9, word: 'SUNNY' }, 'sunny'],
  ['nook-clear-night', 'nook', cozy, { h: 21, wx: 'sun', t: -4, word: 'CLEAR' }, 'clear night'],
  ['nook-partly-dusk', 'nook', cozy, { h: 17.75, wx: 'cloud', t: 4, word: 'PARTLY' }, 'partly cloudy'],
  ['nook-cloudy-noon', 'nook', cozyNoSun, { h: 14, wx: 'cloud', t: 7, word: 'CLOUDY' }, 'cloudy'],
  ['nook-rain-morning', 'nook', cozy, { h: 8.25, wx: 'rain', t: 11, word: 'RAIN' }, 'rain'],
  ['nook-snow-night', 'nook', cozy, { h: 22.18, wx: 'snow', t: -3, word: 'SNOW' }, 'snow'],
  ['nook-storm-day', 'nook', cozy, { h: 13, wx: 'storm', t: 24, word: 'STORM' }, 'thunderstorm'],
  ['jar-sunny-noon', 'jar', cozy, { h: 12.5, wx: 'sun', t: 9, word: 'SUNNY' }, 'sunny'],
  ['jar-clear-night', 'jar', cozy, { h: 21, wx: 'sun', t: -4, word: 'CLEAR' }, 'clear night'],
  ['jar-partly-dusk', 'jar', cozy, { h: 17.75, wx: 'cloud', t: 4, word: 'PARTLY' }, 'partly cloudy'],
  ['jar-cloudy-noon', 'jar', cozyNoSun, { h: 14, wx: 'cloud', t: 7, word: 'CLOUDY' }, 'cloudy'],
  ['jar-rain-morning', 'jar', cozy, { h: 8.25, wx: 'rain', t: 11, word: 'RAIN' }, 'rain'],
  ['jar-snow-night', 'jar', cozy, { h: 22.18, wx: 'snow', t: -3, word: 'SNOW' }, 'snow'],
  ['jar-storm-day', 'jar', cozy, { h: 13, wx: 'storm', t: 24, word: 'STORM' }, 'thunderstorm'],
  ['hearth-noon-12h', 'hearth', cozy, { h: 12.5, wx: 'sun', h24: false }, 'sunny'],
  ['hearth-night-24h', 'hearth', cozy, { h: 22.5, wx: 'sun', h24: true }, 'clear night'],
  ['hearth-morning-12h', 'hearth', cozy, { h: 8.25, wx: 'cloud', h24: false }, 'partly cloudy'],
  ['arc-day-set', 'arc', cozy, { h: 12.5, wx: 'sun', h24: false, sun: ['SET', 16, 18] }, 'sunny'],
  ['arc-morning-cloudy', 'arc', cozyNoSun, { h: 8.25, wx: 'cloud', h24: true, sun: ['SET', 16, 18] }, 'cloudy'],
  ['arc-dusk-rise', 'arc', cozy, { h: 17.75, wx: 'sun', h24: false, sun: ['RISE', 7, 58] }, 'sunny'],
  ['arc-night-rise', 'arc', cozy, { h: 22.5, wx: 'sun', h24: true, sun: ['RISE', 7, 58] }, 'clear night'],
  ['arc-night-partly-no-line', 'arc', cozy, { h: 3.5, wx: 'cloud', h24: false, sun: null }, 'partly cloudy'],
];
// [id, phase (0 new .. 0.5 full .. 1 new), page top, day]
const MOON_CASES = [
  ['moon-gibbous-20-dec', 0.62, 'SUN DEC', '20'],
  ['moon-crescent-7-jan', 0.05, 'THU JAN', '7'],
  ['moon-full-31-aug', 0.5, 'MON AUG', '31'],
  ['moon-waning-3-mar', 0.9, 'TUE MAR', '3'],
];

fs.mkdirSync(OUT, { recursive: true });
const cases = [];
for (const [id, look, mod, st, condition] of CASES) {
  const s = Object.assign({ h24: false }, st);
  if (look === 'arc') {
    const hm = (x) => { const hh = s.h24 ? x[1] : (x[1] % 12 || 12); return hh + ':' + (x[2] < 10 ? '0' : '') + x[2]; };
    s.sunline = s.sun ? s.sun[0] + ' ' + hm(s.sun) : '';
  }
  const px = mod.render(look, s, 0);
  fs.writeFileSync(path.join(OUT, id + '.png'), png(px));
  const c = { id, look, condition, h: s.h, phase: 0.62 };
  if (look === 'nook' || look === 'jar') {
    c.t = s.t; c.high = s.t + 3; c.low = s.t - 4;
  } else if (look === 'glass') {
    c.t = s.t; c.feels = s.t - 2; c.high = s.t + 3; c.low = s.t - 4;
    c.hourly = SEQ[s.wx].map((icon, k) => [s.t + [1, 0, -1, -2][k], icon]);
  } else {
    c.h24 = s.h24;
    if (look === 'cat') c.date = 'SUN 20 DEC';          // Hearth and Day arc have no date in the cards
    if (look === 'arc') c.sun = s.sun;
  }
  cases.push(c);
}
for (const [id, phase, top, day] of MOON_CASES) {
  fs.writeFileSync(path.join(OUT, id + '.png'), png(moonCard.render('moon', { phase, top, day }, 0)));
  cases.push({ id, look: 'moon', condition: 'sunny', h: 0, phase, top, day });
}
fs.writeFileSync(path.join(OUT, 'cases.json'), JSON.stringify(cases, null, 1) + '\n');
console.log('wrote ' + cases.length + ' reference pictures to ' + path.relative(ROOT, OUT));
