#!/usr/bin/env node
// Renders the reference pictures the outdoor look tests compare against, from the kept outdoor
// design card's own JavaScript (tests/fixtures/looks/outdoor_card.js, from ORCP-50). Run it only
// when a scene or a case changes; the pictures are committed, so the tests need no node:
//
//     node tools/render_outdoor_refs.js
//
// Writes tests/fixtures/looks/ref/outdoor-<id>.png (64x64, frame 0) and ref/outdoor_cases.json
// (what each picture was drawn from). Two things in the card are patched, each by an exact-text
// replacement that fails loudly if the card changes, because the project's scenes differ there on
// purpose (see orcpixels/looks/outdoor.py):
//   * the readout has no time line (a weather screen shows no clock time);
//   * the fog is a veil plus a few bands at fixed strengths, not per-pixel noise.
// The storm's bolt shows on frame 0 in the card too, and its flash is on a later frame, so
// frame 0 needs no patch for it.
'use strict';
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const ROOT = path.resolve(__dirname, '..');
const FIX = path.join(ROOT, 'tests', 'fixtures', 'looks');
const OUT = path.join(FIX, 'ref');

const EDITS = [
  ["text(fmt(s.h, s.h24), 3, 22, ink, 1, shd);", ''],
  ["          var a = base + 0.16 * Math.sin(x2 / 8 + f / 10 + y2 * 0.55) + 0.08 * Math.sin(x2 / 3.3 - f / 7 + y2);\n" +
   "          a = Math.round(Math.max(0, Math.min(0.85, a)) * 8) / 8;\n",
   "          var a = base >= 0.4 ? 0.5 : 0.25;\n"],
  ["          buf[y2 * 64 + x2] = mix(buf[y2 * 64 + x2] || '#000000', fc, a);\n        }\n      }\n",
   "          buf[y2 * 64 + x2] = mix(buf[y2 * 64 + x2] || '#000000', fc, a);\n        }\n      }\n" +
   "      [[-8, 6, 26, 0.25], [-2, 30, 34, 0.25], [4, -4, 40, 0.4], [10, 34, 30, 0.25], [16, 8, 38, 0.4]].forEach(function (bd) {\n" +
   "        for (var r = 0; r < 3; r++) {\n" +
   "          var inset = r === 1 ? 0 : 2, yy = hor + bd[0] + r;\n" +
   "          for (var xx = bd[1] + inset; xx < bd[1] + bd[2] - inset; xx++) P(xx, yy, mix(G(xx, yy), fc, r === 1 ? bd[3] : bd[3] / 2));\n" +
   "        }\n      });\n"],
];

let src = fs.readFileSync(path.join(FIX, 'outdoor_card.js'), 'utf8');
for (const [from, to] of EDITS) {
  if (!src.includes(from)) throw new Error('card text not found: ' + from.slice(0, 60));
  src = src.split(from).join(to);
}
const m = { exports: {} };
new Function('module', 'document', src)(m, undefined);
const card = m.exports;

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

// The project's condition -> the card's sky key.
const WX = { 'sunny': 'sun', 'clear night': 'sun', 'partly cloudy': 'partly', 'cloudy': 'cloud', 'fog': 'fog',
  'rain': 'rain', 'snow': 'snow', 'thunderstorm': 'storm' };
// The card's scene ids are the project's look ids.
const CASES = [
  // [look, condition, design hour, temperature]
  ['hills', 'sunny', 12.5, 18], ['hills', 'partly cloudy', 8.25, 11], ['hills', 'clear night', 22, 9],
  ['hills', 'snow', 13, -4], ['hills', 'rain', 17.75, 7], ['hills', 'fog', 7.5, 3],
  ['forest', 'sunny', 12.5, 16], ['forest', 'rain', 18.2, 8], ['forest', 'clear night', 21.5, 5],
  ['forest', 'snow', 14, -7], ['forest', 'thunderstorm', 20, 12], ['forest', 'cloudy', 10, 10],
  ['town', 'cloudy', 14, 12], ['town', 'rain', 17.75, 9], ['town', 'clear night', 22.5, 2],
  ['town', 'snow', 12, -2], ['town', 'fog', 8, 4], ['town', 'sunny', 11, 20],
  ['lake', 'sunny', 12.5, 15], ['lake', 'rain', 15, 8], ['lake', 'fog', 9, 6],
  ['lake', 'clear night', 23, -3], ['lake', 'snow', 13, -9], ['lake', 'partly cloudy', 17.9, 13],
  ['beach', 'sunny', 12.5, 26], ['beach', 'rain', 12, 14], ['beach', 'clear night', 22, 17],
  ['beach', 'thunderstorm', 15, 19], ['beach', 'fog', 7.4, 10], ['beach', 'partly cloudy', 9, 22],
  ['beach', 'snow', 13, 0], ['beach', 'cloudy', 16, 18],
];

fs.mkdirSync(OUT, { recursive: true });
const cases = [];
for (const [look, condition, h, t] of CASES) {
  const id = 'outdoor-' + look + '-' + condition.replace(/ /g, '-') + '-' + String(h).replace('.', '_');
  const px = card.render(look, { wx: WX[condition], h, t, ro: 'cond', h24: true }, 0);
  fs.writeFileSync(path.join(OUT, id + '.png'), png(px));
  cases.push({ id, look, condition, h, t, phase: 0.62 });
}
fs.writeFileSync(path.join(OUT, 'outdoor_cases.json'), JSON.stringify(cases, null, 1) + '\n');
console.log('wrote ' + cases.length + ' reference pictures to ' + path.relative(ROOT, OUT));
