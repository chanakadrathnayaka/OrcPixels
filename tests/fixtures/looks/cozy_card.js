
var PX = (function () {
  var W = 64, H = 64, buf = new Array(W * H), clip = null;
  function hx(c) { return [parseInt(c.substr(1, 2), 16), parseInt(c.substr(3, 2), 16), parseInt(c.substr(5, 2), 16)]; }
  function th(r) { return '#' + r.map(function (v) { v = Math.max(0, Math.min(255, Math.round(v))); return (v < 16 ? '0' : '') + v.toString(16); }).join(''); }
  function mix(a, b, t) { var x = hx(a), y = hx(b); return th([x[0] + (y[0] - x[0]) * t, x[1] + (y[1] - x[1]) * t, x[2] + (y[2] - x[2]) * t]); }
  var BY = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]];
  function dz(x, y, t) { return t > (BY[y & 3][x & 3] + 0.5) / 16; }
  function P(x, y, c) {
    x = Math.round(x); y = Math.round(y);
    if (x < 0 || y < 0 || x >= W || y >= H) return;
    if (clip && (x < clip[0] || y < clip[1] || x > clip[2] || y > clip[3])) return;
    buf[y * W + x] = c;
  }
  function G(x, y) { return buf[Math.max(0, Math.min(63, y)) * W + Math.max(0, Math.min(63, x))] || '#000000'; }
  function rect(x, y, w, h, c) { for (var j = y; j < y + h; j++) for (var i = x; i < x + w; i++) P(i, j, c); }
  function disc(cx, cy, r, c) { for (var j = Math.floor(cy - r); j <= cy + r; j++) for (var i = Math.floor(cx - r); i <= cx + r; i++) if ((i - cx) * (i - cx) + (j - cy) * (j - cy) <= r * r + r * 0.6) P(i, j, c); }
  function vgrad(y0, y1, st, x0, x1) {
    x0 = x0 || 0; x1 = x1 === undefined ? 63 : x1;
    for (var y = y0; y <= y1; y++) {
      var u = (y - y0) / Math.max(1, y1 - y0) * (st.length - 1), i = Math.min(st.length - 2, Math.floor(u)), f = u - i;
      for (var x = x0; x <= x1; x++) P(x, y, dz(x, y, f) ? st[i + 1] : st[i]);
    }
  }
  // 3x5 font
  var F = {
    '0': '111101101101111', '1': '010110010010111', '2': '111001111100111', '3': '111001011001111', '4': '101101111001001',
    '5': '111100111001111', '6': '111100111101111', '7': '111001010010010', '8': '111101111101111', '9': '111101111001111',
    A: '010101111101101', B: '110101110101110', C: '011100100100011', D: '110101101101110', E: '111100110100111', F: '111100110100100',
    G: '011100101101011', H: '101101111101101', I: '111010010010111', J: '001001001101010', K: '101101110101101', L: '100100100100111',
    M: '101111111101101', N: '110101101101101', O: '010101101101010', P: '110101110100100', Q: '010101101110011', R: '110101110101101',
    S: '011100010001110', T: '111010010010010', U: '101101101101111', V: '101101101101010', W: '101101111111101', X: '101101010101101',
    Y: '101101010010010', Z: '111001010100111', '-': '000000111000000', '%': '101001010100101', '/': '001001010100100'
  };
  var NARROW = { ':': '01010', '.': '00001', ' ': '00000' }, TWO = { '°': '1111000000' };
  function tw(s, sc) { sc = sc || 1; var w = 0; for (var k = 0; k < s.length; k++) { var ch = s[k]; w += (NARROW[ch] ? (ch === ' ' ? 2 : 1) : TWO[ch] ? 2 : 3) * sc + sc; } return w - sc; }
  function glyphs(s, x, y, sc, fn) {
    for (var k = 0; k < s.length; k++) {
      var ch = s[k], g = F[ch], gw = 3;
      if (NARROW[ch]) { g = NARROW[ch]; gw = 1; if (ch === ' ') { x += 3 * sc; continue; } }
      if (TWO[ch]) { g = TWO[ch]; gw = 2; }
      if (!g) { x += 4 * sc; continue; }
      for (var r = 0; r < 5; r++) for (var c = 0; c < gw; c++) if (g[r * gw + c] === '1') fn(x + c * sc, y + r * sc, sc);
      x += gw * sc + sc;
    }
  }
  function text(s, x, y, c, sc, shadow) {
    sc = sc || 1;
    if (shadow) glyphs(s, x + 1, y + 1, sc, function (a, b, s2) { rect(a, b, s2, s2, shadow); });
    glyphs(s, x, y, sc, function (a, b, s2) { rect(a, b, s2, s2, c); });
  }
  // chunky digits with softened outer corners
  function soft(s, x, y, sc, c, shadow) {
    var m = {};
    glyphs(s, x, y, sc, function (a, b, s2) { for (var j = 0; j < s2; j++) for (var i = 0; i < s2; i++) m[(a + i) + ',' + (b + j)] = 1; });
    function on(i, j) { return !!m[i + ',' + j]; }
    var pts = Object.keys(m).map(function (k) { return k.split(',').map(Number); });
    pts = pts.filter(function (p) { var i = p[0], j = p[1]; var cut = (!on(i - 1, j) && !on(i, j - 1) && !on(i - 1, j - 1)) || (!on(i + 1, j) && !on(i, j - 1) && !on(i + 1, j - 1)) || (!on(i - 1, j) && !on(i, j + 1) && !on(i - 1, j + 1)) || (!on(i + 1, j) && !on(i, j + 1) && !on(i + 1, j + 1)); return !cut; });
    if (shadow) pts.forEach(function (p) { P(p[0] + 1, p[1] + 1, shadow); });
    pts.forEach(function (p) { P(p[0], p[1], c); });
  }
  function rnd(n) { var s = n * 9301 + 49297; s = (s * 233280 + 12345) % 2147483647; return (s % 10000) / 10000; }

  // ---- sky by hour and weather
  var KEYS = [
    [0, ['#0b1026', '#17204a', '#2a3468']], [5.5, ['#0f1430', '#28285a', '#4a3a72']], [7, ['#3b2f6a', '#c0688a', '#ffb98a']],
    [9, ['#4a8fd6', '#82c3ec', '#d4f0f6']], [16.5, ['#4a8fd6', '#8cc6e6', '#e8eecc']], [18, ['#3a2c6a', '#b45a88', '#ffa36c']],
    [19.6, ['#121838', '#2c2a5c', '#5a3a6c']], [24, ['#0b1026', '#17204a', '#2a3468']]
  ];
  function sky(h, wx) {
    var a = KEYS[0], b = KEYS[1];
    for (var k = 0; k < KEYS.length - 1; k++) if (h >= KEYS[k][0] && h <= KEYS[k + 1][0]) { a = KEYS[k]; b = KEYS[k + 1]; break; }
    var t = (h - a[0]) / Math.max(0.001, b[0] - a[0]);
    var st = a[1].map(function (c, i) { return mix(c, b[1][i], t); });
    var grey = { sun: 0, cloud: 0.35, rain: 0.5, snow: 0.4, storm: 0.65 }[wx] || 0;
    var gc = wx === 'snow' ? '#b9c2d6' : wx === 'storm' ? '#2e3044' : '#6d7488';
    return st.map(function (c) { return mix(c, isNight(h) ? mix(gc, '#10142a', 0.6) : gc, grey); });
  }
  function isNight(h) { return h < 6.6 || h > 19.2; }
  function stars(x0, y0, x1, y1, f, n, cols) {
    for (var i = 0; i < n; i++) {
      var x = x0 + Math.floor(rnd(i + 3) * (x1 - x0)), y = y0 + Math.floor(rnd(i + 77) * (y1 - y0));
      var tw2 = (Math.floor(f / 3) + i) % 7;
      P(x, y, tw2 === 0 ? cols[1] : cols[0]);
    }
  }
  function cloudShape(cx, cy, w) {
    var d = [[cx - w * 0.28, cy + w * 0.02, w * 0.2], [cx - w * 0.02, cy - w * 0.12, w * 0.27], [cx + w * 0.27, cy + w * 0.04, w * 0.19]];
    return function (x, y) {
      if (y > cy + w * 0.2) return false;
      if (x >= cx - w * 0.44 && x <= cx + w * 0.44 && y >= cy && y <= cy + w * 0.2) return true;
      for (var k = 0; k < 3; k++) { var e = d[k]; if ((x - e[0]) * (x - e[0]) + (y - e[1]) * (y - e[1]) <= e[2] * e[2]) return true; }
      return false;
    };
  }
  function cloud(cx, cy, w, base, hi, sh) {
    var s = cloudShape(cx, cy, w);
    for (var y = Math.floor(cy - w * 0.45); y <= cy + w * 0.25; y++) for (var x = Math.floor(cx - w * 0.5); x <= cx + w * 0.5; x++) {
      if (!s(x, y)) continue;
      var c = y >= cy + w * 0.1 ? sh : base;
      if (!s(x, y - 1) || (!s(x - 1, y) && y < cy)) c = hi;
      P(x, y, c);
    }
  }
  function sun(cx, cy, r, f, core, ring, ray) {
    for (var k = 0; k < 8; k++) {
      var a = k * Math.PI / 4 + (f % 16) / 16 * (Math.PI / 4), L = (k + Math.floor(f / 4)) % 2 ? 2 : 3;
      for (var d = r + 2; d < r + 2 + L; d++) P(cx + Math.cos(a) * d, cy + Math.sin(a) * d, ray);
    }
    disc(cx, cy, r, ring); disc(cx, cy, r - 1.2, core);
  }
  function moon(cx, cy, r, lit, dark, phase) {
    // phase 0 new .. 0.5 full .. 1 new ; draw lit portion by terminator ellipse
    for (var j = -r; j <= r; j++) for (var i = -r; i <= r; i++) {
      if (i * i + j * j > r * r + r * 0.6) continue;
      var half = Math.sqrt(Math.max(0, r * r - j * j)), k = Math.cos(phase * 2 * Math.PI) * half;
      var on = phase < 0.5 ? i > k : i < -k;
      P(cx + i, cy + j, on ? lit : dark);
    }
  }
  function rain(x0, y0, x1, y1, f, n, c, c2) {
    for (var i = 0; i < n; i++) {
      var x = x0 + Math.floor(rnd(i + 11) * (x1 - x0 + 1)), span = y1 - y0 + 4;
      var y = y0 + ((Math.floor(rnd(i + 41) * span) + f * 2) % span) - 2;
      P(x, y, c2); P(x, y + 1, c);
    }
  }
  function snow(x0, y0, x1, y1, f, n, c) {
    for (var i = 0; i < n; i++) {
      var span = y1 - y0 + 2, y = y0 + ((Math.floor(rnd(i + 5) * span) + Math.floor(f / 2)) % span);
      var x = x0 + Math.floor(rnd(i + 23) * (x1 - x0 + 1)) + Math.round(Math.sin((f + i * 7) / 6));
      if (x >= x0 && x <= x1) P(x, y, c);
    }
  }
  function sky2(x0, y0, x1, y1, h, wx, f, opt) {
    opt = opt || {};
    var old = clip; clip = [x0, y0, x1, y1];
    vgrad(y0, y1, sky(h, wx), x0, x1);
    var night = isNight(h), w = x1 - x0, cx = opt.cx !== undefined ? opt.cx : x0 + w * 0.68, cy = opt.cy !== undefined ? opt.cy : y0 + (y1 - y0) * 0.35;
    if (night && (wx === 'sun' || wx === 'cloud')) stars(x0, y0, x1, y1 - 4, f, Math.max(6, Math.round(w * (y1 - y0) / 90)), ['#8a93c8', '#ffffff']);
    var cs = opt.cs || Math.max(10, w * 0.42);
    if (wx === 'sun') { if (night) moon(cx, cy, Math.max(3, cs * 0.18), '#fff3cf', '#3a3f6e', 0.62); else sun(cx, cy, Math.max(3, Math.round(cs * 0.2)), f, '#fff6c8', '#ffcf5c', '#ffd98a'); }
    if (wx === 'cloud') {
      if (night) moon(cx + cs * 0.2, cy - cs * 0.15, Math.max(3, cs * 0.16), '#fff3cf', '#3a3f6e', 0.62); else sun(cx + cs * 0.22, cy - cs * 0.18, Math.max(3, Math.round(cs * 0.17)), f, '#fff6c8', '#ffcf5c', '#ffd98a');
      var drift = (f % 40) / 20 - 1;
      cloud(cx - cs * 0.05 + drift, cy + cs * 0.12, cs, night ? '#7c82a8' : '#ffffff', night ? '#a4a9cc' : '#ffffff', night ? '#565c85' : '#d3dcea');
    }
    if (wx === 'rain' || wx === 'storm' || wx === 'snow') {
      var b = wx === 'storm' ? '#5a5d78' : wx === 'snow' ? '#e8ecf6' : '#a9b2c8', hi = wx === 'storm' ? '#7a7d98' : '#f0f3fa', sh = wx === 'storm' ? '#3c3e58' : wx === 'snow' ? '#c1c9dc' : '#7e879f';
      if (night) { b = mix(b, '#2a2f55', 0.35); hi = mix(hi, '#2a2f55', 0.3); sh = mix(sh, '#1a1f40', 0.35); }
      cloud(x0 + w * 0.3, cy - cs * 0.05, cs * 0.8, sh, b, mix(sh, '#000000', 0.15));
      cloud(cx, cy + cs * 0.05, cs, b, hi, sh);
      var ry = Math.round(cy + cs * 0.28);
      if (wx === 'snow') snow(x0, ry - 2, x1, y1, f, Math.round(w * 0.55), '#ffffff');
      else rain(x0, ry, x1, y1, f, Math.round(w * 0.45), '#9fd0ff', '#5e8fd0');
      if (wx === 'storm' && (f % 24 === 3 || f % 24 === 5)) {
        var lx = cx - 2, ly = ry;
        [[0, 0], [1, 1], [1, 2], [0, 3], [-1, 4], [0, 5], [1, 6], [1, 7], [0, 8]].forEach(function (p) { P(lx + p[0], ly + p[1], '#fff3a0'); });
      }
    }
    clip = old;
  }
  function icon(x, y, wx, night) { // 7x7 mini icons
    var Y = '#ffcf5c', Wc = '#f4f7fb', S = '#b9c4d6', B = '#6ab0f0', D = '#6d7488';
    var pats = {
      sun: ['...Y...', '.Y...Y.', '..YYY..', 'Y.YYY.Y', '..YYY..', '.Y...Y.', '...Y...'],
      moon: ['..YY...', '.YY....', 'YY.....', 'YY.....', 'YY....Y', '.YYYYY.', '..YYY..'],
      cloud: ['.......', '..WW...', '.WWWWY.', 'WWWWWW.', 'SSSSSS.', '.......', '.......'],
      rain: ['..WW...', '.WWWW..', 'WWWWWW.', 'SSSSSS.', '.......', '.B.B.B.', 'B.B.B..'],
      snow: ['..WW...', '.WWWW..', 'WWWWWW.', 'SSSSSS.', '.......', '.W..W..', '...W..W'],
      storm: ['..DD...', '.DDDD..', 'DDDDDD.', '..Y....', '.YY....', '..Y....', '.Y.....']
    };
    var p = pats[wx === 'sun' && night ? 'moon' : wx] || pats.cloud, map = { Y: Y, W: Wc, S: S, B: B, D: D };
    for (var j = 0; j < 7; j++) for (var i = 0; i < 7; i++) { var ch = p[j][i]; if (map[ch]) P(x + i, y + j, map[ch]); }
  }
  var WXNAME = { sun: 'CLEAR', cloud: 'CLOUDY', rain: 'RAIN', snow: 'SNOW', storm: 'STORM' };
  function fmt(h, h24) { var hh = Math.floor(h) % 24, mm = Math.floor((h - Math.floor(h)) * 60); if (!h24) { hh = hh % 12; if (hh === 0) hh = 12; } return hh + ':' + (mm < 10 ? '0' : '') + mm; }
  function hilo(t) { return 'H' + (t + 3) + ' L' + (t - 4); }
  function deg(t) { return (t < 0 ? '-' : '') + Math.abs(t) + '°'; }

  // ================= DESIGNS =================
  var D = {};
  D.nook = {
    name: 'Window nook', kind: 'Weather', pal: 'Ember cabin',
    colors: ['#1b1423', '#3a2434', '#6b3b3f', '#a8573e', '#e0884a', '#f7c66b', '#fff1c9', '#8fb3b5', '#6d9a5a', '#a3c47c'],
    line: 'The view from a warm room: the weather happens outside the glass, with a mug, a plant and string lights on this side.',
    draw: function (s, f) {
      rect(0, 0, 64, 64, '#3a2434');
      for (var x = 0; x < 64; x += 6) for (var y = 0; y < 64; y++) if ((y + x) % 4 === 0) P(x, y, '#44293b');
      // window + sky
      rect(6, 6, 52, 36, '#6b3b3f'); rect(6, 6, 52, 1, '#a8573e');
      sky2(8, 8, 55, 39, s.h, s.wx, f, { cx: 42, cy: 17, cs: 22 });
      rect(31, 8, 2, 32, '#6b3b3f'); rect(8, 23, 48, 1, '#6b3b3f'); P(31, 8, '#a8573e');
      // rain on glass
      if (s.wx === 'rain' || s.wx === 'storm') for (var i = 0; i < 5; i++) { var gx = 10 + Math.floor(rnd(i + 90) * 44), gy = 10 + ((Math.floor(rnd(i + 60) * 28) + Math.floor(f / 3)) % 28); P(gx, gy, '#cfe6f0'); P(gx, gy + 1, '#8fb3b5'); }
      // curtains
      for (var y2 = 6; y2 < 40; y2++) {
        var cw = y2 < 26 ? 5 : Math.max(2, 5 - Math.floor((y2 - 26) / 3));
        rect(5, y2, cw, 1, '#a8573e'); P(5 + cw - 1, y2, '#e0884a'); if (y2 % 2) P(6, y2, '#6b3b3f');
        rect(59 - cw, y2, cw, 1, '#a8573e'); P(59 - cw, y2, '#e0884a'); if (y2 % 2) P(57, y2, '#6b3b3f');
      }
      rect(5, 26, 4, 1, '#f7c66b'); rect(55, 26, 4, 1, '#f7c66b');
      // string lights
      for (var x3 = 4; x3 < 60; x3++) { var yy = 3 + Math.round(Math.sin((x3 - 4) / 55 * Math.PI) * 2); P(x3, yy, '#1b1423'); if ((x3 - 4) % 7 === 3) { var on = (Math.floor(f / 5) + x3) % 3; var cc = ['#f7c66b', '#e0884a', '#fff1c9'][on]; P(x3, yy + 1, cc); P(x3, yy + 2, mix(cc, '#3a2434', 0.55)); } }
      // sill
      rect(3, 40, 58, 3, '#a8573e'); rect(3, 40, 58, 1, '#e0884a'); rect(4, 43, 56, 1, '#1b1423');
      // mug
      rect(12, 34, 6, 6, '#fff1c9'); rect(17, 34, 1, 6, '#e8c9a0'); rect(12, 34, 6, 1, '#6b3b3f'); P(18, 35, '#fff1c9'); P(19, 36, '#fff1c9'); P(18, 37, '#fff1c9'); rect(13, 37, 4, 1, '#e0884a');
      for (var k = 0; k < 6; k++) { var sy = 32 - k, sx = 14 + Math.round(Math.sin((k + f / 2) / 1.6)); if ((k + f) % 6 !== 5) P(sx, sy, k > 3 ? '#6b5560' : '#c9b7b0'); }
      // plant
      rect(45, 35, 7, 5, '#e0884a'); rect(44, 35, 9, 1, '#a8573e'); rect(51, 36, 1, 4, '#a8573e');
      [[46, 34], [47, 33], [48, 32], [48, 31], [49, 33], [50, 34], [44, 32], [45, 33], [51, 31], [52, 32], [47, 30], [50, 30], [49, 29]].forEach(function (p, i) { P(p[0], p[1], i % 3 ? '#6d9a5a' : '#a3c47c'); });
      // readout
      text(deg(s.t), 5, 48, '#f7c66b', 2, '#1b1423');
      text(WXNAME[s.wx], 37, 48, '#fff1c9');
      text(hilo(s.t), 37, 55, '#8fb3b5');
    }
  };
  D.glass = {
    name: 'Glass forecast', kind: 'Weather', pal: 'Sea glass',
    colors: ['#0f2230', '#1f4256', '#2f6f7f', '#58a9a5', '#a6dcc4', '#f3f0d7', '#ff9f80', '#ffd27a'],
    line: 'A modern phone-style weather card: full-bleed sky behind a frosted panel, big temperature and four hours ahead.',
    draw: function (s, f) {
      sky2(0, 0, 63, 63, s.h, s.wx, f, { cx: 44, cy: 11, cs: 30 });
      var night = isNight(s.h), ink = night ? '#f3f0d7' : '#0f2230', sub = night ? '#a6dcc4' : '#1f4256';
      text(fmt(s.h), 3, 3, '#f3f0d7', 1, night ? null : '#2f6f7f');
      for (var y = 25; y <= 61; y++) for (var x = 2; x <= 61; x++) {
        if ((x === 2 || x === 61) && (y === 25 || y === 61)) continue;
        var base = G(x, y), t = night ? 0.22 : 0.5, tgt = night ? '#a6dcc4' : '#f3f0d7';
        var c = mix(base, tgt, y === 25 ? t + 0.3 : t);
        if (y === 61) c = mix(base, '#0f2230', 0.25);
        P(x, y, c);
      }
      text(deg(s.t), 6, 29, ink, 2);
      text(WXNAME[s.wx], 36, 29, ink);
      text(hilo(s.t), 36, 36, sub);
      for (var x2 = 6; x2 <= 57; x2++) if (x2 % 2 === 0) P(x2, 42, mix(G(x2, 42), ink, 0.35));
      var seq = { sun: ['sun', 'sun', 'cloud', 'cloud'], cloud: ['cloud', 'rain', 'cloud', 'sun'], rain: ['rain', 'rain', 'cloud', 'cloud'], snow: ['snow', 'snow', 'cloud', 'snow'], storm: ['storm', 'rain', 'rain', 'cloud'] }[s.wx];
      for (var k = 0; k < 4; k++) {
        var hx2 = 6 + k * 14, hh = s.h + k + 1;
        icon(hx2 + 1, 45, seq[k], isNight(hh % 24));
        var tt = String(s.t + [1, 0, -1, -2][k]);
        text(tt, hx2 + 4 - Math.floor(tw(tt) / 2), 54, ink);
      }
    }
  };
  D.jar = {
    name: 'Terrarium', kind: 'Weather', pal: 'Matcha morning',
    colors: ['#1f2a24', '#35503f', '#5f8a5c', '#a3c47c', '#e9e3b4', '#f4c38a', '#e57b5a', '#fffaf0', '#b07a5a'],
    line: 'Today\'s weather kept in a glass jar on a shelf: a tiny world with its own sky, with the temperature on a paper tag.',
    draw: function (s, f) {
      var night = isNight(s.h);
      vgrad(0, 53, night ? ['#2a3530', '#35503f', '#3d5a46'] : ['#f2ecc4', '#e9e3b4', '#d9d39e']);
      // shelf
      rect(0, 54, 64, 3, '#b07a5a'); rect(0, 54, 64, 1, '#d39b6a'); rect(0, 57, 64, 7, night ? '#1f2a24' : '#35503f');
      for (var x = 0; x < 64; x += 2) P(x, 57, '#6e4a3a');
      // jar body
      var jx0 = 15, jx1 = 48, jy0 = 14, jy1 = 53;
      sky2(jx0 + 1, jy0 + 1, jx1 - 1, jy1 - 1, s.h, s.wx, f, { cx: 34, cy: 22, cs: 16 });
      var old = clip; clip = [jx0 + 1, jy0 + 1, jx1 - 1, jy1 - 1];
      for (var x1 = jx0; x1 <= jx1; x1++) {
        var gy = 44 + Math.round(Math.sin((x1 - jx0) / 6) * 1.5);
        P(x1, gy, s.wx === 'snow' ? '#ffffff' : '#a3c47c');
        for (var y = gy + 1; y <= jy1; y++) P(x1, y, y < gy + 3 ? (s.wx === 'snow' ? '#dfe6ee' : '#5f8a5c') : (y % 3 === 0 && x1 % 4 === 1 ? '#8a5e44' : '#6e4a3a'));
      }
      // tiny mushroom and tree
      rect(22, 39, 5, 2, '#e57b5a'); P(23, 39, '#fffaf0'); P(25, 40, '#fffaf0'); rect(23, 38, 3, 1, '#e57b5a'); rect(24, 41, 1, 3, '#fffaf0');
      rect(40, 36, 1, 8, '#6e4a3a'); disc(40, 34, 3, s.wx === 'snow' ? '#eef3f8' : '#5f8a5c'); P(39, 32, s.wx === 'snow' ? '#ffffff' : '#a3c47c'); P(41, 33, s.wx === 'snow' ? '#ffffff' : '#a3c47c');
      clip = old;
      // glass outline and shine
      var gl = night ? '#8fb3a0' : '#fffaf0';
      for (var y2 = jy0 + 2; y2 <= jy1 - 2; y2++) { P(jx0, y2, gl); P(jx1, y2, mix(gl, '#5f8a5c', 0.4)); }
      rect(jx0 + 2, jy1, jx1 - jx0 - 3, 1, mix(gl, '#5f8a5c', 0.3)); P(jx0 + 1, jy1 - 1, gl); P(jx1 - 1, jy1 - 1, gl); P(jx0 + 1, jy0 + 1, gl); P(jx1 - 1, jy0 + 1, gl);
      rect(jx0 + 2, jy0, jx1 - jx0 - 3, 1, gl);
      for (var y3 = 18; y3 < 32; y3++) P(18, y3, '#ffffff'); for (var y4 = 20; y4 < 26; y4++) P(20, y4, mix('#ffffff', G(20, y4), 0.4));
      // cork
      rect(20, 9, 24, 5, '#b07a5a'); rect(20, 9, 24, 1, '#e0a878'); for (var x5 = 21; x5 < 44; x5 += 3) P(x5, 11, '#8a5e44'); rect(19, 13, 26, 1, '#6e4a3a');
      // tag on string
      P(44, 11, '#6e4a3a'); P(46, 12, '#6e4a3a'); P(48, 13, '#6e4a3a'); P(50, 14, '#6e4a3a');
      rect(48, 15, 15, 9, '#fffaf0'); rect(48, 23, 15, 1, '#e9d9a8'); P(50, 16, '#b07a5a');
      var tt = deg(s.t); text(tt, 56 - Math.floor(tw(tt) / 2), 17, '#35503f');
      var nm = WXNAME[s.wx]; text(nm, 32 - Math.floor(tw(nm) / 2), 59, night ? '#a3c47c' : '#e9e3b4');
    }
  };
  D.cat = {
    name: 'Nap cat clock', kind: 'Clock', pal: 'Peach soda',
    colors: ['#2a1b33', '#5c2a4f', '#a33f5c', '#ef6f6c', '#ffaf7a', '#ffe0a3', '#fff8e8', '#6ec7d6'],
    line: 'Big soft-cornered digits over a rooftop skyline, with a cat asleep on the minutes. The sky follows the real hour.',
    draw: function (s, f) {
      var night = isNight(s.h);
      sky2(0, 0, 63, 63, s.h, s.wx === 'sun' ? 'sun' : 'cloud', f, { cx: 10, cy: 9, cs: 16 });
      // rooftops
      var roofs = [[0, 50, 9], [9, 46, 8], [17, 52, 7], [24, 47, 10], [34, 51, 6], [40, 45, 9], [49, 49, 8], [57, 47, 7]];
      roofs.forEach(function (r, i) {
        rect(r[0], r[1], r[2], 64 - r[1], '#2a1b33'); rect(r[0], r[1], r[2], 1, '#5c2a4f');
        for (var w = 0; w < 4; w++) { var wx = r[0] + 2 + (w % 2) * 3, wy = r[1] + 3 + Math.floor(w / 2) * 5; if (wx + 1 < r[0] + r[2] && rnd(i * 7 + w) > (night ? 0.3 : 0.75)) rect(wx, wy, 2, 2, night ? '#ffaf7a' : '#5c2a4f'); }
      });
      rect(26, 43, 2, 4, '#2a1b33');
      var t = fmt(s.h, s.h24), x0 = 32 - Math.floor(tw(t, 3) / 2);
      soft(t, x0, 20, 3, '#fff8e8', '#a33f5c');
      // cat on last digit
      var cx = x0 + tw(t, 3) - 14, cy = 14;
      rect(cx + 1, cy + 2, 11, 4, '#ffaf7a'); rect(cx + 2, cy + 1, 9, 1, '#ffaf7a'); rect(cx + 1, cy + 5, 11, 1, '#ef6f6c');
      P(cx + 4, cy + 1, '#ef6f6c'); P(cx + 6, cy + 2, '#ef6f6c'); P(cx + 8, cy + 1, '#ef6f6c');
      rect(cx - 2, cy + 2, 4, 4, '#ffaf7a'); P(cx - 2, cy + 1, '#ffaf7a'); P(cx + 1, cy + 1, '#ffaf7a'); P(cx - 1, cy + 4, '#5c2a4f'); P(cx, cy + 4, '#5c2a4f'); P(cx - 2, cy + 5, '#ffe0a3');
      var sw = Math.round(Math.sin(f / 4) * 1.5);
      P(cx + 12, cy + 4, '#ffaf7a'); P(cx + 13, cy + 5, '#ffaf7a'); P(cx + 13, cy + 6, '#ffaf7a'); P(cx + 13 + (sw > 0 ? 1 : 0), cy + 7, '#ef6f6c'); P(cx + 13 + sw, cy + 8, '#ef6f6c');
      var zf = f % 24; if (zf < 18) text('Z', cx - 5 - Math.floor(zf / 6), cy - 3 - Math.floor(zf / 4), zf < 12 ? '#ffe0a3' : '#ef6f6c');
      var d = 'SUN 20 DEC'; text(d, 32 - Math.floor(tw(d) / 2), 39, '#ffe0a3', 1, '#2a1b33');
    }
  };
  D.hearth = {
    name: 'Hearth', kind: 'Clock', pal: 'Midnight cocoa',
    colors: ['#120e1a', '#241a2e', '#3d2a3a', '#6e4a4a', '#b07a5a', '#e8b07a', '#ffe9c2', '#d8573a'],
    line: 'A fireplace at night with the time in a framed picture over the mantel. The fire flickers and lights the bricks.',
    draw: function (s, f) {
      rect(0, 0, 64, 64, '#241a2e');
      for (var y = 0; y < 27; y++) for (var x = 0; x < 64; x++) { var d = Math.hypot(x - 32, (y - 40) * 1.2) / 44; if (dz(x, y, 1 - d)) P(x, y, '#2f2236'); if ((x + y * 3) % 11 === 0 && y % 4 === 1) P(x, y, '#2d2038'); }
      // frame with time
      rect(11, 3, 42, 18, '#b07a5a'); rect(11, 3, 42, 1, '#e8b07a'); rect(13, 5, 38, 14, '#120e1a'); rect(13, 5, 38, 1, '#241a2e');
      var t = fmt(s.h, s.h24); text(t, 32 - Math.floor(tw(t, 2) / 2), 7, '#ffe9c2', 2, '#6e4a4a');
      rect(30, 1, 4, 1, '#6e4a4a'); P(31, 2, '#6e4a4a'); P(32, 2, '#6e4a4a');
      // mantel
      rect(5, 24, 54, 3, '#b07a5a'); rect(5, 24, 54, 1, '#e8b07a'); rect(6, 27, 52, 1, '#120e1a');
      // candle
      rect(6, 19, 2, 5, '#ffe9c2'); P(7, 20, '#e8b07a'); var fl = f % 6 < 3 ? 0 : 1; P(6 + fl, 17, '#ffe9c2'); P(6, 18, '#e8b07a'); P(7, 18, '#e8b07a'); P(6 + fl, 16, '#d8573a');
      // small book stack and mug
      rect(54, 21, 5, 1, '#d8573a'); rect(55, 22, 4, 1, '#6ec0a8'); rect(54, 23, 5, 1, '#e8b07a');
      // bricks
      for (var by = 28; by < 64; by++) for (var bx = 8; bx < 56; bx++) {
        var row = Math.floor((by - 28) / 3), off = row % 2 ? 3 : 0, mortar = (by - 28) % 3 === 2 || (bx + off) % 6 === 0;
        var dist = Math.hypot(bx - 32, by - 55) / 30, lit = dz(bx, by, 1 - dist);
        P(bx, by, mortar ? '#241a2e' : (lit ? '#8a5a4e' : '#6e4a4a'));
      }
      // opening with arch
      for (var oy = 38; oy < 64; oy++) for (var ox = 19; ox <= 44; ox++) { if (oy < 41) { var dx = Math.min(ox - 19, 44 - ox); if (dx < (41 - oy)) continue; } P(ox, oy, '#120e1a'); }
      // fire
      for (var fx = 21; fx <= 42; fx++) {
        var hgt = 8 + 6 * Math.sin((fx - 21) / 21 * Math.PI) + 2.5 * Math.sin(fx * 1.7 + f * 0.9) + 1.5 * Math.sin(fx * 0.6 - f * 1.3);
        for (var k = 0; k < hgt; k++) { var fy = 58 - k, u = k / hgt; var c = u < 0.35 ? '#ffe9c2' : u < 0.65 ? '#e8b07a' : u < 0.88 ? '#d8573a' : (dz(fx, fy, 0.5) ? '#d8573a' : null); if (Math.abs(fx - 31.5) > 7 && u < 0.35) c = '#e8b07a'; if (c) P(fx, fy, c); }
      }
      if (f % 5 < 2) P(28 + (f % 9), 42 - (f % 4), '#ffe9c2');
      rect(21, 59, 22, 2, '#6e4a4a'); rect(23, 58, 8, 1, '#b07a5a'); rect(33, 58, 8, 1, '#b07a5a'); P(22, 59, '#e8b07a'); P(42, 59, '#e8b07a');
      rect(17, 61, 30, 3, '#3d2a3a');
    }
  };
  D.arc = {
    name: 'Day arc', kind: 'Clock', pal: 'Lavender dusk',
    colors: ['#1a1630', '#2e2752', '#534a8a', '#8a73c2', '#d79ad1', '#ffb7a8', '#ffe3b8', '#5cc8c2'],
    line: 'The sun or moon rides a dotted arc over layered hills, so the day\'s progress reads at a glance; time sits in the valley.',
    draw: function (s, f) {
      var h = s.h, night = isNight(h);
      vgrad(0, 50, sky(h, s.wx === 'sun' ? 'sun' : 'cloud'));
      if (night) stars(0, 0, 63, 34, f, 22, ['#8a73c2', '#ffe3b8']);
      var cx = 32, cy = 46, R = 27;
      for (var a = 0; a <= 180; a += 6) P(cx - Math.cos(a * Math.PI / 180) * R, cy - Math.sin(a * Math.PI / 180) * R, night ? '#534a8a' : '#ffe3b8');
      var p = night ? (((h + 24 - 19.2) % 24) / (24 - 12.6)) : (h - 6.6) / 12.6, ang = Math.PI * Math.max(0, Math.min(1, p));
      var bx = cx - Math.cos(ang) * R, by = cy - Math.sin(ang) * R;
      if (night) moon(bx, by, 4, '#ffe3b8', '#2e2752', 0.62);
      else { disc(bx, by, 5.5, mix('#ffb7a8', sky(h, 'sun')[1], 0.5)); disc(bx, by, 4, '#ffb7a8'); disc(bx, by, 3, '#ffe3b8'); }
      if (s.wx !== 'sun') cloud(18 + (f % 60) / 10, 16, 16, night ? '#534a8a' : '#f2e6f2', night ? '#8a73c2' : '#ffffff', night ? '#2e2752' : '#d79ad1');
      var layers = [[42, 0.18, 3, night ? '#2e2752' : '#8a73c2', night ? '#534a8a' : '#d79ad1'], [48, 0.11, 2.5, night ? '#221d42' : '#534a8a', null], [54, 0.07, 2, '#1a1630', null]];
      layers.forEach(function (L, li) {
        for (var x = 0; x < 64; x++) { var top = Math.round(L[0] + Math.sin(x * L[1] + li * 2) * L[2]); for (var y = top; y < 64; y++) P(x, y, L[3]); if (L[4]) P(x, top, L[4]); }
      });
      // little cabin with lit window on mid hill
      rect(47, 45, 6, 4, '#1a1630'); P(46, 45, '#1a1630'); P(53, 45, '#1a1630'); rect(48, 44, 4, 1, '#1a1630'); rect(49, 43, 2, 1, '#1a1630'); P(49, 46, night || h > 16.5 ? '#ffb7a8' : '#534a8a');
      var t = fmt(h, s.h24); text(t, 32 - Math.floor(tw(t, 2) / 2), 53, '#ffe3b8', 2, '#2e2752');
      text(night ? 'RISE 7:58' : 'SET 4:18', 2, 2, night ? '#8a73c2' : '#2e2752');
    }
  };
  D.moon = {
    name: 'Moon page', kind: 'Calendar', pal: 'Ink and paper',
    colors: ['#141a33', '#23284a', '#3a4170', '#c9bfa2', '#f4ecd0', '#fff8e8', '#e57b5a', '#2a1b33'],
    line: 'A tear-off calendar page under tonight\'s real moon phase, drawn with the dark side faintly lit by earthshine.',
    draw: function (s, f) {
      vgrad(0, 63, ['#0e1328', '#141a33', '#23284a']);
      stars(0, 0, 63, 34, f, 26, ['#5a6296', '#f4ecd0']);
      // phase for 20 Dec 2026
      var days = (Date.UTC(2026, 11, 20, 12) - Date.UTC(2000, 0, 6, 18, 14)) / 86400000, ph = (days % 29.530588) / 29.530588;
      disc(32, 16, 13, '#1b2142');
      moon(32, 16, 11, '#f4ecd0', '#2c3358', ph);
      [[28, 12, '#c9bfa2'], [29, 12, '#c9bfa2'], [35, 19, '#c9bfa2'], [31, 21, '#c9bfa2'], [36, 11, '#c9bfa2'], [26, 18, '#c9bfa2']].forEach(function (c) { if (G(c[0], c[1]) === '#f4ecd0') P(c[0], c[1], c[2]); });
      // calendar page
      var px = 15, py = 33;
      rect(px + 1, py + 1, 34, 29, '#0a0e20');
      rect(px, py, 34, 29, '#fff8e8'); rect(px, py, 34, 7, '#e57b5a'); rect(px, py + 7, 34, 1, '#c9604a');
      P(px + 7, py - 1, '#c9bfa2'); P(px + 7, py, '#c9bfa2'); P(px + 26, py - 1, '#c9bfa2'); P(px + 26, py, '#c9bfa2');
      var top = 'SUN DEC'; text(top, px + 17 - Math.floor(tw(top) / 2), py + 1, '#fff8e8');
      soft('20', px + 17 - Math.floor(tw('20', 3) / 2), py + 10, 3, '#2a1b33');
      // page curl
      P(px + 33, py + 28, '#141a33'); P(px + 32, py + 28, '#d9d0b4'); P(px + 33, py + 27, '#d9d0b4');
      var pct = Math.round((1 - Math.cos(ph * 2 * Math.PI)) / 2 * 100) + '%'; text(pct, 61 - tw(pct), 58, '#5a6296');
    }
  };
  function render(id, s, f) { buf = new Array(W * H); clip = null; D[id].draw(s, f || 0); for (var i = 0; i < buf.length; i++) if (!buf[i]) buf[i] = '#000000'; return buf; }
  return { D: D, render: render, ORDER: ['nook', 'glass', 'jar', 'cat', 'hearth', 'arc', 'moon'] };
})();
if (typeof module !== 'undefined') module.exports = PX;
