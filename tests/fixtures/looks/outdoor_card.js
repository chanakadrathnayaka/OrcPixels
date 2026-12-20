
var PX = (function () {
  var W = 64, H = 64, buf = new Array(W * H), clip = null;
  function hx(c) { return [parseInt(c.substr(1, 2), 16), parseInt(c.substr(3, 2), 16), parseInt(c.substr(5, 2), 16)]; }
  function th(r) { return '#' + r.map(function (v) { v = Math.max(0, Math.min(255, Math.round(v))); return (v < 16 ? '0' : '') + v.toString(16); }).join(''); }
  function mix(a, b, t) { if (t <= 0) return a; if (t >= 1) return b; var x = hx(a), y = hx(b); return th([x[0] + (y[0] - x[0]) * t, x[1] + (y[1] - x[1]) * t, x[2] + (y[2] - x[2]) * t]); }
  var BY = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]];
  function dz(x, y, t) { return t > (BY[y & 3][x & 3] + 0.5) / 16; }
  function P(x, y, c) {
    x = Math.round(x); y = Math.round(y);
    if (x < 0 || y < 0 || x >= W || y >= H) return;
    if (clip && (x < clip[0] || y < clip[1] || x > clip[2] || y > clip[3])) return;
    buf[y * W + x] = c;
  }
  function G(x, y) { return buf[Math.max(0, Math.min(63, Math.round(y))) * W + Math.max(0, Math.min(63, Math.round(x)))] || '#000000'; }
  function rect(x, y, w, h, c) { for (var j = y; j < y + h; j++) for (var i = x; i < x + w; i++) P(i, j, c); }
  function disc(cx, cy, r, c) { for (var j = Math.floor(cy - r); j <= cy + r; j++) for (var i = Math.floor(cx - r); i <= cx + r; i++) if ((i - cx) * (i - cx) + (j - cy) * (j - cy) <= r * r + r * 0.6) P(i, j, c); }
  function vgrad(y0, y1, st, x0, x1) {
    x0 = x0 || 0; x1 = x1 === undefined ? 63 : x1;
    for (var y = y0; y <= y1; y++) {
      var u = (y - y0) / Math.max(1, y1 - y0) * (st.length - 1), i = Math.min(st.length - 2, Math.floor(u)), f = u - i;
      for (var x = x0; x <= x1; x++) P(x, y, dz(x, y, f) ? st[i + 1] : st[i]);
    }
  }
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
  function rnd(n) { var s = n * 9301 + 49297; s = (s * 233280 + 12345) % 2147483647; return (s % 10000) / 10000; }

  // ---------- light and sky ----------
  var KEYS = [
    [0, ['#0b1026', '#17204a', '#2a3468']], [5.5, ['#0f1430', '#28285a', '#4a3a72']], [7, ['#3b2f6a', '#c0688a', '#ffb98a']],
    [9, ['#4a8fd6', '#82c3ec', '#d4f0f6']], [16.5, ['#4a8fd6', '#8cc6e6', '#e8eecc']], [18, ['#3a2c6a', '#b45a88', '#ffa36c']],
    [19.6, ['#121838', '#2c2a5c', '#5a3a6c']], [24, ['#0b1026', '#17204a', '#2a3468']]
  ];
  var OVER = { sun: 0, partly: 0.12, cloud: 0.4, rain: 0.55, snow: 0.45, fog: 0.62, storm: 0.7 };
  function isNight(h) { return h < 6.6 || h > 19.2; }
  function sky(h, wx) {
    var a = KEYS[0], b = KEYS[1];
    for (var k = 0; k < KEYS.length - 1; k++) if (h >= KEYS[k][0] && h <= KEYS[k + 1][0]) { a = KEYS[k]; b = KEYS[k + 1]; break; }
    var t = (h - a[0]) / Math.max(0.001, b[0] - a[0]);
    var st = a[1].map(function (c, i) { return mix(c, b[1][i], t); });
    var gc = wx === 'snow' ? '#c4ccdc' : wx === 'fog' ? '#c9cdd2' : wx === 'storm' ? '#2e3044' : '#78809a';
    return st.map(function (c) { return mix(c, isNight(h) ? mix(gc, '#10142a', 0.62) : gc, OVER[wx] || 0); });
  }
  function env(s) {
    var h = s.h, dk = h < 5.5 || h > 20.2 ? 1 : h < 8 ? 1 - (h - 5.5) / 2.5 : h > 17 ? (h - 17) / 3.2 : 0;
    var warm = Math.max(0, 1 - Math.abs(h - 7.4) / 1.4) + Math.max(0, 1 - Math.abs(h - 17.9) / 1.4);
    if (s.wx !== 'sun' && s.wx !== 'partly') warm *= 0.3;
    return { dk: dk, warm: warm, over: OVER[s.wx] || 0, snow: s.wx === 'snow', wet: s.wx === 'rain' || s.wx === 'storm', fog: s.wx === 'fog', night: isNight(h), lamps: dk > 0.35 || s.wx === 'storm' || s.wx === 'fog' };
  }
  // shade a scene colour for time of day and weather (hue-shifted toward blue at night, toward peach at dusk)
  function sh(c, e) {
    c = mix(c, '#1c2346', e.dk * 0.68);
    if (e.warm) c = mix(c, '#ff9a6a', e.warm * 0.17 * (1 - e.dk));
    if (e.over) c = mix(c, '#7c8494', e.over * 0.3 * (1 - e.dk * 0.6));
    return c;
  }
  function stars(x0, y0, x1, y1, f, n) {
    for (var i = 0; i < n; i++) {
      var x = x0 + Math.floor(rnd(i + 3) * (x1 - x0)), y = y0 + Math.floor(rnd(i + 77) * (y1 - y0));
      P(x, y, (Math.floor(f / 3) + i) % 7 === 0 ? '#ffffff' : '#8a93c8');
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
  function cloud(cx, cy, w, base, hi, shd) {
    var s = cloudShape(cx, cy, w);
    for (var y = Math.floor(cy - w * 0.45); y <= cy + w * 0.25; y++) for (var x = Math.floor(cx - w * 0.5); x <= cx + w * 0.5; x++) {
      if (!s(x, y)) continue;
      var c = y >= cy + w * 0.1 ? shd : base;
      if (!s(x, y - 1) || (!s(x - 1, y) && y < cy)) c = hi;
      P(x, y, c);
    }
  }
  function sun(cx, cy, r, f, core, ring, ray) {
    if (ray) for (var k = 0; k < 8; k++) {
      var a = k * Math.PI / 4 + (f % 16) / 16 * (Math.PI / 4), L = (k + Math.floor(f / 4)) % 2 ? 2 : 3;
      for (var d = r + 2; d < r + 2 + L; d++) P(cx + Math.cos(a) * d, cy + Math.sin(a) * d, ray);
    }
    disc(cx, cy, r, ring); disc(cx, cy, r - 1.2, core);
  }
  function moon(cx, cy, r, lit, dark, phase) {
    for (var j = -r; j <= r; j++) for (var i = -r; i <= r; i++) {
      if (i * i + j * j > r * r + r * 0.6) continue;
      var half = Math.sqrt(Math.max(0, r * r - j * j)), k = Math.cos(phase * 2 * Math.PI) * half;
      P(cx + i, cy + j, (phase < 0.5 ? i > k : i < -k) ? lit : dark);
    }
  }
  // sky body on an arc kept to the right half so the readout on the left stays clear
  function body(s) {
    var h = s.h, hor = s.hor, p, n = isNight(h);
    p = n ? ((h - 19.2 + 24) % 24) / 11.4 : (h - 6.6) / 12.6;
    p = Math.max(0, Math.min(1, p));
    return { x: Math.round(32 + p * 26), y: Math.round(hor - 3 - Math.sin(Math.PI * p) * (hor - 11)), night: n };
  }
  function skyLayer(s, e, f, hor) {
    vgrad(0, hor + 2, sky(s.h, s.wx));
    var wx = s.wx, b = body({ h: s.h, hor: hor });
    if (e.night && (wx === 'sun' || wx === 'partly')) stars(0, 0, 63, hor - 4, f, 26);
    if (wx === 'sun' || wx === 'partly' || wx === 'fog') {
      if (b.night) { if (wx !== 'fog') moon(b.x, b.y, 3, '#fff3cf', '#3a3f6e', 0.62); }
      else if (wx === 'fog') { disc(b.x, b.y, 3.5, mix(G(b.x, b.y), '#fff6e0', 0.55)); disc(b.x, b.y, 2.5, mix(G(b.x, b.y), '#fffaf0', 0.8)); }
      else sun(b.x, b.y, 4, f, '#fff6c8', '#ffcf5c', e.warm > 0.4 ? '#ffb07a' : '#ffd98a');
    }
    var drift = (f % 64) / 8;
    var nt = e.dk;
    function C(base, hi, sd) { return [mix(base, '#3c4470', nt * 0.7), mix(hi, '#5a6390', nt * 0.7), mix(sd, '#262c50', nt * 0.7)]; }
    if (wx === 'partly') {
      var c1 = C('#ffffff', '#ffffff', '#d3dcea'); cloud(b.x - 8 + drift * 0.5, b.y + 5, 15, c1[0], c1[1], c1[2]);
      cloud(14 + drift * 0.3, hor - 9, 11, c1[0], c1[1], c1[2]);
    }
    if (wx === 'cloud') {
      var c2 = C('#eef1f6', '#ffffff', '#b9c2d4'), c3 = C('#c9d0dc', '#e6eaf0', '#9aa3b8');
      cloud(46 + drift * 0.4, 9, 24, c3[0], c3[1], c3[2]); cloud(22 + drift * 0.6, hor - 12, 20, c2[0], c2[1], c2[2]); cloud(54 - drift * 0.3, hor - 6, 14, c2[0], c2[1], c2[2]);
    }
    if (wx === 'rain' || wx === 'storm' || wx === 'snow') {
      var bb = wx === 'storm' ? '#5a5d78' : wx === 'snow' ? '#e8ecf6' : '#a9b2c8', hi = wx === 'storm' ? '#7a7d98' : '#f0f3fa', sd = wx === 'storm' ? '#3c3e58' : wx === 'snow' ? '#c1c9dc' : '#7e879f';
      var c4 = C(bb, hi, sd);
      cloud(14 + drift * 0.3, 6, 26, c4[2], c4[0], mix(c4[2], '#000000', 0.15));
      cloud(48 - drift * 0.3, 5, 30, c4[0], c4[1], c4[2]);
      cloud(30 + drift * 0.5, 12, 22, c4[0], c4[1], c4[2]);
    }
  }
  // weather in front of the scene
  function front(s, e, f, hor) {
    var wx = s.wx, i;
    if (wx === 'rain' || wx === 'storm') {
      var n = wx === 'storm' ? 70 : 44, rc = e.dk > 0.5 ? '#7fa8d8' : '#b4dcff', rc2 = e.dk > 0.5 ? '#3e5a8a' : '#6e9ad8';
      for (i = 0; i < n; i++) {
        var x = Math.floor(rnd(i + 11) * 70) - 3, span = 70, y = ((Math.floor(rnd(i + 41) * span) + f * 3) % span) - 4;
        var xx = x - Math.floor(y / (wx === 'storm' ? 3 : 6));
        P(xx, y, rc2); P(xx, y + 1, rc); if (wx === 'storm') P(xx - 1, y + 2, rc);
      }
    }
    if (wx === 'storm') {
      var ph = f % 24;
      if (ph < 6 || f === 0) {
        var lx = 31, ly = 13;
        [[0, 0], [1, 1], [1, 2], [0, 3], [-1, 4], [0, 5], [1, 6], [2, 7], [1, 8], [0, 9], [1, 10], [2, 11]].forEach(function (p) { P(lx + p[0], ly + p[1], '#fff3a0'); P(lx + p[0] + 1, ly + p[1], '#ffe066'); });
      }
      if (ph === 3) for (i = 0; i < buf.length; i++) if (buf[i]) buf[i] = mix(buf[i], '#e8ecff', 0.32);
    }
    if (wx === 'snow') {
      for (i = 0; i < 46; i++) {
        var sy = (Math.floor(rnd(i + 5) * 66) + Math.floor(f / 2)) % 66 - 1;
        var sx = Math.floor(rnd(i + 23) * 64) + Math.round(Math.sin((f + i * 7) / 6));
        P(sx, sy, i % 5 === 0 ? '#ffffff' : (e.dk > 0.5 ? '#c8d0e8' : '#ffffff'));
        if (i % 9 === 0) P(sx + 1, sy, '#dfe6f4');
      }
    }
    if (wx === 'fog') {
      var fc = mix('#cfd3d8', '#3e445e', e.dk * 0.85);
      for (var y2 = 0; y2 < 64; y2++) {
        var base = 0.22 + 0.5 * Math.exp(-Math.pow((y2 - hor - 4) / 9, 2));
        for (var x2 = 0; x2 < 64; x2++) {
          var a = base + 0.16 * Math.sin(x2 / 8 + f / 10 + y2 * 0.55) + 0.08 * Math.sin(x2 / 3.3 - f / 7 + y2);
          a = Math.round(Math.max(0, Math.min(0.85, a)) * 8) / 8;
          buf[y2 * 64 + x2] = mix(buf[y2 * 64 + x2] || '#000000', fc, a);
        }
      }
    }
  }
  var WXNAME = { sun: 'SUNNY', partly: 'PARTLY', cloud: 'CLOUDY', rain: 'RAIN', snow: 'SNOW', fog: 'FOG', storm: 'STORM' };
  function fmt(h, h24) { var hh = Math.floor(h) % 24, mm = Math.floor((h - Math.floor(h)) * 60 + 1e-6); if (!h24) { hh = hh % 12; if (hh === 0) hh = 12; } return hh + ':' + (mm < 10 ? '0' : '') + mm; }
  function deg(t) { return (t < 0 ? '-' : '') + Math.abs(t) + '°'; }
  function readout(s, e) {
    if (s.ro === 'none') return;
    var ink = '#fff7e6', shd = mix('#1a1630', '#000000', 0.2), sub = e.dk > 0.5 ? '#c9c2ff' : '#ffe9b8';
    text(deg(s.t), 3, 3, ink, 2, shd);
    if (s.ro === 'temp') return;
    var w = WXNAME[s.wx]; if (s.wx === 'sun' && isNight(s.h)) w = 'CLEAR';
    text(w, 3, 15, sub, 1, shd);
    text(fmt(s.h, s.h24), 3, 22, ink, 1, shd);
  }
  // ---------- shared props ----------
  function pine(cx, base, hgt, col, hi, snowc) {
    for (var k = 0; k < hgt; k++) {
      var r = hgt - k, tier = k % 4, hw = Math.max(0, Math.floor(r * 0.36) - (tier === 3 ? 1 : 0));
      if (k === hgt - 1) hw = 0;
      for (var i = -hw; i <= hw; i++) P(cx + i, base - k, i === -hw && hi ? hi : col);
      if (snowc && (tier === 3 || k === hgt - 1)) for (var j = -hw; j <= Math.ceil(hw / 3); j++) P(cx + j, base - k, snowc);
    }
    P(cx, base + 1, col);
  }

  // ================= SCENES =================
  var D = {};
  D.hills = {
    name: 'Meadow hills', pal: 'Spring meadow',
    colors: ['#3d6640', '#4f7a4a', '#7fae5a', '#c4dc7a', '#88b4a4', '#f2e6a8', '#f6c2c8', '#e98a6a', '#fff7e6', '#5a3f3a'],
    line: 'Rolling hills with a winding path, a lone tree and a farmhouse whose window lights up after dark. Snow settles on the hills; wildflowers bloom in fair weather.',
    draw: function (s, f, e) {
      var hor = 33; skyLayer(s, e, f, hor);
      var SN = e.snow, x, y, top;
      for (x = 0; x < 64; x++) { top = 31 + Math.round(Math.sin(x * 0.09 + 1) * 2.5 + Math.sin(x * 0.23) * 1); for (y = top; y < 64; y++) P(x, y, sh(SN ? '#dfe6ee' : '#88b4a4', e)); P(x, top, sh(SN ? '#ffffff' : '#a8cbb8', e)); }
      // farmhouse
      var fx = 9, fy = 28;
      rect(fx, fy, 7, 4, sh('#fff7e6', e)); rect(fx + 5, fy, 2, 4, sh('#e8d6b8', e));
      for (var k = 0; k < 3; k++) rect(fx - 1 + k, fy - 1 - k, 9 - 2 * k, 1, sh(SN ? '#ffffff' : '#e98a6a', e));
      P(fx + 2, fy + 1, e.lamps ? '#ffd27a' : sh('#5a3f3a', e)); P(fx + 4, fy + 2, sh('#5a3f3a', e)); P(fx + 4, fy + 3, sh('#5a3f3a', e));
      rect(fx + 5, fy - 4, 1, 2, sh('#5a3f3a', e));
      if (!e.wet) for (k = 0; k < 4; k++) if ((k + f) % 5 !== 4) P(fx + 5 + Math.round(Math.sin((k + f / 2) / 1.5)), fy - 5 - k, sh('#c9c0c0', e));
      var mid = [];
      for (x = 0; x < 64; x++) {
        top = 38 + Math.round(Math.sin(x * 0.07 + 3) * 3); mid[x] = top;
        for (y = top; y < 64; y++) P(x, y, sh(SN ? (dz(x, y, (y - top) / 14) ? '#d8e0ea' : '#f0f4f8') : (dz(x, y, (y - top) / 14) ? '#5f9450' : '#7fae5a'), e));
        P(x, top, sh(SN ? '#ffffff' : '#c4dc7a', e));
      }
      // lone tree
      var tx = 48, ty = mid[48];
      rect(tx, ty - 4, 1, 4, sh('#5a3f3a', e));
      disc(tx, ty - 8, 4.5, sh('#4f7a4a', e)); disc(tx - 1, ty - 9, 3, sh('#6a9a52', e)); P(tx - 2, ty - 11, sh('#a3c47c', e)); P(tx - 3, ty - 10, sh('#a3c47c', e));
      if (SN) { for (x = tx - 4; x <= tx + 4; x++) for (y = ty - 13; y < ty - 6; y++) if (G(x, y) !== G(x, y - 1) && y < ty - 8) { P(x, y, '#f4f8fc'); break; } }
      if (e.wet) { P(tx - 3, ty - 6, sh('#9fd0ff', e)); }
      // near hill
      var near = [];
      for (x = 0; x < 64; x++) {
        top = 49 + Math.round(Math.sin(x * 0.11 + 0.5) * 2.5); near[x] = top;
        for (y = top; y < 64; y++) P(x, y, sh(SN ? (dz(x, y, (y - top) / 16) ? '#c8d2e0' : '#e6ecf4') : (dz(x, y, (y - top) / 16) ? '#3d6640' : '#4f7a4a'), e));
        P(x, top, sh(SN ? '#ffffff' : '#7fae5a', e));
      }
      if (!SN) for (k = 0; k < 18; k++) { x = Math.floor(rnd(k + 300) * 64); y = near[x] + 2 + Math.floor(rnd(k + 400) * 11); if (s.wx === 'sun' || s.wx === 'partly' || k % 2) P(x, y, sh(k % 3 ? '#f6c2c8' : '#f2e6a8', e)); }
      // winding path
      for (y = mid[38] + 1; y < 64; y++) {
        var u = (y - mid[38]) / (63 - mid[38]), cx = 38 - u * 8 + Math.sin(u * 5) * 3, hw = 0.5 + u * 4;
        for (x = Math.round(cx - hw); x <= Math.round(cx + hw); x++) P(x, y, sh(SN ? (x === Math.round(cx - hw) ? '#c8d2e0' : '#eef2f8') : (x === Math.round(cx - hw) || x === Math.round(cx + hw) ? '#d9c88a' : '#f2e6a8'), e));
        if (e.wet && y > 54 && (y + x) % 5 === 0) P(Math.round(cx), y, sh('#9fc0d8', e));
      }
      // fence
      var fc = sh(SN ? '#e8e0d8' : '#c8a27a', e);
      for (x = 46; x < 64; x++) { var fy2 = near[x] - 3; P(x, fy2, fc); if (x % 5 === 1) { P(x, fy2 - 1, fc); P(x, fy2 + 1, fc); P(x, fy2 + 2, fc); } }
      // fireflies on clear summer nights
      if (e.dk > 0.6 && (s.wx === 'sun' || s.wx === 'partly')) for (k = 0; k < 6; k++) if ((Math.floor(f / 4) + k) % 3 !== 0) P(8 + Math.floor(rnd(k + 500) * 50) + Math.round(Math.sin((f + k * 9) / 7)), 44 + Math.floor(rnd(k + 600) * 14), '#fff3a0');
      front(s, e, f, hor);
    }
  };
  D.forest = {
    name: 'Pine hollow', pal: 'Moss and ember',
    colors: ['#14241e', '#1f3a2c', '#2f5a3c', '#4a7a78', '#5a8a4a', '#9cc46a', '#e07a4a', '#ff9a4a', '#ffd27a', '#4a2f28'],
    line: 'A tent and campfire in a clearing between pines. The fire glows at night; in rain it goes out and a lantern lights the tent instead.',
    draw: function (s, f, e) {
      var hor = 36, x, y, k, SN = e.snow; skyLayer(s, e, f, hor);
      for (x = 0; x < 64; x++) for (y = 37; y < 64; y++) P(x, y, sh('#4a7a78', e));
      for (k = 0; k < 14; k++) pine(2 + k * 5 + (k % 2), 38, 6 + Math.floor(rnd(k + 9) * 5), sh('#4a7a78', e), null, SN ? sh('#e8eef6', e) : null);
      for (x = 0; x < 64; x++) for (y = 44; y < 64; y++) P(x, y, sh('#2f5a3c', e));
      for (k = 0; k < 10; k++) pine(1 + k * 7, 44, 10 + Math.floor(rnd(k + 31) * 6), sh('#2f5a3c', e), sh('#3f7048', e), SN ? sh('#f0f4fa', e) : null);
      // clearing
      for (y = 46; y < 64; y++) for (x = 0; x < 64; x++) P(x, y, sh(SN ? (dz(x, y, (y - 46) / 18) ? '#dde4ee' : '#f0f4f8') : (dz(x, y, (y - 46) / 18) ? '#4a7a3e' : '#5a8a4a'), e));
      for (x = 0; x < 64; x++) P(x, 46 + (Math.sin(x * 0.4) > 0.6 ? 0 : 1), sh(SN ? '#ffffff' : '#9cc46a', e));
      var fireOn = !e.wet;
      // fire glow
      if (fireOn && e.dk > 0.15) for (y = 44; y < 64; y++) for (x = 26; x < 58; x++) { var d = Math.hypot(x - 42, (y - 56) * 1.6) / 15; if (y > 46 && d < 1 && dz(x, y, (1 - d) * e.dk)) P(x, y, mix(G(x, y), '#ff9a4a', 0.3)); }
      // tent
      var tx = 22, tb = 56, th2 = 12;
      for (k = 0; k <= th2; k++) { var yy = tb - k, hw = Math.round((th2 - k) * 0.75); for (x = tx - hw; x <= tx + hw; x++) P(x, yy, sh(x < tx ? '#e07a4a' : '#b85a3a', e)); }
      for (k = 0; k <= 6; k++) { var hw2 = Math.round((6 - k) * 0.45); for (x = tx - hw2; x <= tx + hw2; x++) P(x, tb - k, (e.lamps || e.wet) ? (k < 2 ? '#ffd27a' : '#ffb35a') : sh('#4a2f28', e)); }
      if (SN) for (k = 0; k <= th2; k++) { var hw3 = Math.round((th2 - k) * 0.75); P(tx - hw3, tb - k, '#f4f8fc'); }
      P(tx, tb - th2 - 1, sh('#4a2f28', e)); P(tx, tb - th2 - 2, sh('#4a2f28', e));
      rect(tx - 11, tb + 1, 22, 1, sh(SN ? '#c8d2e0' : '#3f6a36', e));
      // campfire
      var cx = 42, cy = 57;
      rect(cx - 3, cy, 7, 1, sh('#4a2f28', e)); P(cx - 3, cy - 1, sh('#6e4a3a', e)); P(cx + 3, cy - 1, sh('#6e4a3a', e));
      [-4, -2, 0, 2, 4].forEach(function (o) { P(cx + o, cy + 1, sh('#8a8a90', e)); });
      if (fireOn) {
        for (k = -2; k <= 2; k++) { var hh = 5 - Math.abs(k) * 1.6 + Math.sin(f * 0.9 + k * 2) * 1.2; for (var j = 0; j < hh; j++) P(cx + k, cy - 1 - j, j < hh * 0.4 ? '#ffd27a' : j < hh * 0.75 ? '#ff9a4a' : '#e0573a'); }
        if (f % 6 < 3) P(cx + (f % 3) - 1, cy - 8 - (f % 4), '#ffd27a');
      } else for (k = 0; k < 6; k++) if ((k + f) % 7 !== 6) P(cx + Math.round(Math.sin((k + f / 2) / 1.7)), cy - 2 - k, sh(k > 3 ? '#6a6a78' : '#a0a0aa', e));
      // stump seat
      rect(50, 54, 4, 3, sh('#8a5e44', e)); rect(50, 54, 4, 1, sh(SN ? '#ffffff' : '#c8946a', e));
      // framing pines
      pine(3, 60, 44, sh('#14241e', e), sh('#1f3a2c', e), SN ? sh('#dfe8f2', e) : null);
      pine(61, 62, 40, sh('#14241e', e), sh('#1f3a2c', e), SN ? sh('#dfe8f2', e) : null);
      if (e.dk > 0.6 && (s.wx === 'sun' || s.wx === 'partly')) for (k = 0; k < 5; k++) if ((Math.floor(f / 4) + k) % 3) P(10 + Math.floor(rnd(k + 70) * 44) + Math.round(Math.sin((f + k * 5) / 6)), 40 + Math.floor(rnd(k + 90) * 12), '#fff3a0');
      front(s, e, f, hor);
    }
  };
  D.town = {
    name: 'Lamplight lane', pal: 'Brick and lamplight',
    colors: ['#1e1a2e', '#3a2f4a', '#7a3f3f', '#b85a4a', '#e8c890', '#6a8aa8', '#8aa86a', '#e8a46a', '#ffe3a0', '#5a5068'],
    line: 'A little street of shopfronts with string lights, a street lamp and a cat on a rooftop. Rain turns the street into a mirror of the lit windows.',
    draw: function (s, f, e) {
      var hor = 30, x, y, k, SN = e.snow; skyLayer(s, e, f, hor);
      var B = [[0, 15, 30, '#b85a4a', 'flat'], [15, 12, 30, '#e8c890', 'gable'], [27, 13, 13, '#6a8aa8', 'gable'], [40, 11, 21, '#c87a5a', 'flat'], [51, 13, 16, '#8aa86a', 'gable']];
      var lights = [];
      B.forEach(function (b, bi) {
        var bx = b[0], bw = b[1], top = b[2], wall = sh(b[3], e), dark = sh(mix(b[3], '#3a2f4a', 0.35), e);
        rect(bx, top, bw, 52 - top, wall); rect(bx + bw - 1, top, 1, 52 - top, dark);
        if (b[4] === 'gable') { for (k = 0; k < Math.ceil(bw / 2) + 1; k++) rect(bx - 1 + k, top - 1 - k, bw + 2 - 2 * k, 1, sh(SN ? (k === Math.ceil(bw / 2) ? '#ffffff' : '#eef2f8') : '#3a2f4a', e)); if (SN) rect(bx - 1, top - 1, bw + 2, 1, '#ffffff'); }
        else { rect(bx, top, bw, 1, sh(SN ? '#ffffff' : mix(b[3], '#1e1a2e', 0.5), e)); }
        for (var r = 0; r < 4; r++) for (var c = 0; c < 3; c++) {
          var wx = bx + 2 + c * 4, wy = top + 3 + r * 5;
          if (wx + 2 > bx + bw - 1 || wy + 3 > 40) continue;
          var lit = e.lamps && rnd(bi * 31 + r * 7 + c) > 0.35;
          rect(wx, wy, 2, 3, lit ? '#ffd27a' : sh('#3a2f4a', e)); if (lit) { P(wx, wy, '#ffe9b8'); lights.push(wx); }
          rect(wx, wy + 3, 2, 1, sh(SN ? '#ffffff' : '#e8dcc8', e));
        }
      });
      // shopfronts with awnings
      [[2, 10, '#e05a4a'], [29, 9, '#e8a46a'], [53, 9, '#5a8aa8']].forEach(function (a, i) {
        var ax = a[0], aw = a[1];
        rect(ax, 44, aw, 7, e.lamps ? '#ffc870' : sh('#3a4a6a', e)); rect(ax + (aw >> 1), 44, 1, 7, sh('#3a2f4a', e)); rect(ax, 50, aw, 1, sh('#3a2f4a', e)); rect(ax, 44, aw, 1, e.lamps ? '#ffe3a0' : sh('#6a8aa8', e));
        if (!e.lamps) P(ax + 1, 46, sh('#c8d8e0', e)); if (e.lamps) { lights.push(ax + 2); lights.push(ax + aw - 3); }
        for (x = ax - 1; x <= ax + aw; x++) { var st = (x - ax) % 4 < 2; P(x, 41, sh(SN ? '#ffffff' : st ? a[2] : '#fff7e6', e)); P(x, 42, sh(st ? a[2] : '#fff7e6', e)); if (st) P(x, 43, sh(a[2], e)); }
      });
      rect(19, 44, 3, 8, sh('#4a2f28', e)); P(21, 48, sh('#e8c890', e));
      rect(43, 44, 3, 8, sh('#3a2f4a', e));
      // cat on the flat roof
      var kx = 44, ky = 20, cc = sh('#2a2030', e);
      rect(kx, ky - 3, 3, 3, cc); P(kx, ky - 4, cc); P(kx + 2, ky - 4, cc); rect(kx + 3, ky - 2, 3, 2, cc); P(kx + 6, ky - 2 - (Math.floor(f / 6) % 2), cc); P(kx + 6, ky - 3, cc);
      if (e.dk > 0.5) { P(kx, ky - 2, '#c8e870'); P(kx + 2, ky - 2, '#c8e870'); }
      // string lights across
      for (x = 15; x < 52; x++) { var ly = 33 + Math.round(Math.sin((x - 15) / 37 * Math.PI) * 3); P(x, ly, sh('#1e1a2e', e)); if ((x - 15) % 5 === 2) { var on = e.lamps ? ['#ffd27a', '#ff9a6a', '#fff1c9'][(Math.floor(f / 5) + x) % 3] : sh('#d8c8a8', e); P(x, ly + 1, on); } }
      // pavement and street
      rect(0, 51, 64, 2, sh(SN ? '#eef2f8' : '#b8a898', e)); rect(0, 53, 64, 1, sh('#6a5a5a', e));
      for (y = 54; y < 64; y++) for (x = 0; x < 64; x++) { var cob = ((x + (y % 2) * 2) % 4 === 0) || y % 3 === 0; P(x, y, sh(SN ? (cob ? '#d8e0ea' : '#eef2f8') : (cob ? '#4a4258' : '#5a5068'), e)); }
      // lamp
      var lx = 59; rect(lx, 34, 1, 18, sh('#1e1a2e', e)); rect(lx - 1, 51, 3, 1, sh('#1e1a2e', e)); rect(lx - 2, 30, 5, 1, sh('#1e1a2e', e));
      rect(lx - 1, 31, 3, 3, e.lamps ? '#ffe3a0' : sh('#c8c0b0', e)); P(lx, 29, sh('#1e1a2e', e));
      if (e.lamps) { for (y = 34; y < 54; y++) for (x = lx - 10; x <= lx + 4; x++) { var d = Math.abs(x - lx) / (1 + (y - 31) * 0.5); if (d < 1 && dz(x, y, (1 - d) * 0.6)) P(x, y, mix(G(x, y), '#ffe3a0', 0.28)); } lights.push(lx); }
      // wet street reflects every light
      if (e.wet) {
        for (x = 0; x < 64; x++) for (y = 54; y < 64; y++) if ((x * 7 + y * 3) % 11 === 0) P(x, y, mix(G(x, y), '#9fb8d8', 0.35));
        lights.forEach(function (lxx, i) { for (y = 54; y < 64; y++) if ((y + f + i) % 3 !== 0) P(lxx + ((y + f) % 4 === 0 ? 1 : 0), y, mix(G(lxx, y), '#ffd27a', 0.55)); });
      }
      front(s, e, f, hor);
    }
  };
  D.lake = {
    name: 'Still lake', pal: 'Glacier',
    colors: ['#0f1e2e', '#1f3a52', '#3a6a8a', '#6aa0c0', '#b8dce8', '#f4f8f8', '#5a6a90', '#2f4a3a', '#c87a5a', '#ffd27a'],
    line: 'Snowy peaks mirrored in a mountain lake, with a dock, a rowboat and a lantern at the end of the dock. Rain rings the water; fog sits low on it.',
    draw: function (s, f, e) {
      var hor = 37, x, y, k, SN = e.snow; skyLayer(s, e, f, hor);
      function peak(ax, ay, x0, x1, base, col, dcol, cap) {
        for (x = x0; x <= x1; x++) {
          var t = x < ax ? (x - x0) / (ax - x0) : (x1 - x) / (x1 - ax), jag = Math.round(Math.sin(x * 1.7) * 0.8);
          var top = Math.round(base - t * (base - ay)) + (t < 0.95 ? jag : 0);
          for (y = top; y <= base; y++) {
            var c = x < ax ? col : dcol;
            if (y - top < (cap + Math.round(Math.sin(x * 0.9) * 1.5)) * t && t > 0.35) c = x < ax ? '#f4f8f8' : '#c8d8e8';
            P(x, y, sh(c, e));
          }
        }
      }
      peak(13, 23, -6, 34, 37, '#7a88aa', '#5a6a90', 4);
      peak(44, 11, 20, 70, 37, '#8a98b8', '#5a6a90', 9);
      if (SN) for (x = 0; x < 64; x++) for (y = 28; y < 37; y++) if (G(x, y) !== G(x, y - 1) && dz(x, y, 0.5)) P(x, y, sh('#e8eef6', e));
      for (k = 0; k < 22; k++) pine(1 + k * 3, 37, 3 + Math.floor(rnd(k + 41) * 4), sh('#2f4a3a', e), null, SN ? sh('#e8eef6', e) : null);
      rect(0, 37, 64, 1, sh(SN ? '#e8eef6' : '#3a5a42', e));
      // mirror
      var wc = sh(e.wet || s.wx === 'storm' ? '#2a4258' : '#1f3a52', e);
      for (y = 38; y < 64; y++) {
        var src = 75 - y, amp = (y - 38) / 12;
        for (x = 0; x < 64; x++) {
          var off = Math.round(Math.sin(y * 1.3 + f / 3 + x * 0.05) * amp * 0.6);
          P(x, y, mix(G(x + off, src), wc, 0.32 + (y - 38) * 0.012));
        }
      }
      // sun or moon glitter
      var b = body({ h: s.h, hor: hor });
      if (s.wx === 'sun' || s.wx === 'partly') for (k = 0; k < 9; k++) { var gy = 40 + k * 2 + (k % 2), gx = b.x - 2 + Math.floor(rnd(k + Math.floor(f / 3) * 13) * 5); rect(gx, gy, 2 + (k % 2), 1, b.night ? '#d8dcff' : '#fff6c8'); }
      for (k = 0; k < 6; k++) { var sx = Math.floor(rnd(k + 200) * 56) + ((f + k * 5) % 8), sy = 42 + Math.floor(rnd(k + 210) * 20); rect(sx, sy, 3, 1, mix(G(sx, sy), '#b8dce8', 0.35)); }
      if (e.wet) for (k = 0; k < 7; k++) {
        var ph = (f + k * 5) % 10, rx = Math.floor(rnd(k * 3 + Math.floor((f + k * 5) / 10) * 17) * 60) + 2, ry = 42 + Math.floor(rnd(k * 7 + Math.floor((f + k * 5) / 10) * 23) * 20);
        var rr = ph < 4 ? Math.floor(ph / 2) + 1 : 0; if (rr) { P(rx - rr, ry, '#9fc0d8'); P(rx + rr, ry, '#9fc0d8'); if (rr > 1) { P(rx, ry - 1, '#7fa0c0'); P(rx, ry + 1, '#7fa0c0'); } } else P(rx, ry, '#9fc0d8');
      }
      // rowboat
      var bx = 38, by = 52, hull = sh('#c87a5a', e);
      rect(bx, by, 11, 1, sh('#fff7e6', e)); rect(bx + 1, by + 1, 9, 1, hull); rect(bx + 2, by + 2, 7, 1, sh('#8a4a3a', e));
      rect(bx + 2, by + 3, 7, 1, mix(G(bx + 2, by + 3), '#0f1e2e', 0.4)); rect(bx + 1, by + 4, 9, 1, mix(G(bx + 1, by + 4), '#0f1e2e', 0.3));
      if (SN) rect(bx + 2, by - 1, 7, 1, '#ffffff');
      P(bx + 4, by - 1, sh('#8a5a3a', e)); P(bx + 3, by - 2, sh('#8a5a3a', e));
      // dock
      for (y = 47; y < 64; y++) {
        var xl = Math.round(9 - (y - 47) * 0.45), xr = Math.round(15 + (y - 47) * 0.2);
        for (x = xl; x <= xr; x++) P(x, y, sh(SN ? (y % 3 === 0 ? '#c8d2e0' : '#eef2f8') : (y % 3 === 0 ? '#8a4a3a' : '#c87a5a'), e));
        if (y % 4 === 1) { P(xl - 1, y + 1, sh('#4a2f28', e)); P(xr + 1, y + 1, sh('#4a2f28', e)); }
      }
      // lantern post
      rect(9, 42, 1, 6, sh('#4a2f28', e)); rect(8, 40, 3, 2, e.lamps ? '#ffd27a' : sh('#d8c8a8', e)); P(9, 39, sh('#4a2f28', e));
      if (e.lamps) for (y = 49; y < 63; y += 2) if ((y + f) % 4) P(16 + (y % 3), y, mix(G(16, y), '#ffd27a', 0.5));
      front(s, e, f, hor);
    }
  };
  D.beach = {
    name: 'Shoreline', pal: 'Salt and peach',
    colors: ['#1a2a4a', '#2a6a8a', '#4ab0c0', '#a8e4e0', '#fff4dc', '#f4d4a0', '#e88a6a', '#ff6a5a', '#3a7a4a', '#3a4a5a'],
    line: 'A quiet beach with rolling foam, a striped umbrella and a lighthouse on the point whose beam sweeps the sea at night. The umbrella folds up in bad weather.',
    draw: function (s, f, e) {
      var hor = 34, x, y, k, SN = e.snow, rough = e.wet || s.wx === 'storm'; skyLayer(s, e, f, hor);
      // headland and lighthouse
      for (x = 46; x < 64; x++) { var top = Math.round(29 + Math.max(0, (52 - x)) * 0.9 + Math.sin(x * 0.8) * 0.6); for (y = top; y < 42; y++) P(x, y, sh(y - top < 2 ? (SN ? '#ffffff' : '#3a7a4a') : (dz(x, y, (y - top) / 12) ? '#2a3442' : '#3a4a5a'), e)); }
      var lx = 56, ly = 14;
      for (y = ly + 3; y < 30; y++) { var hw = 1 + Math.floor((y - ly) / 9); for (x = lx - hw; x <= lx + hw; x++) P(x, y, sh(Math.floor((y - ly) / 4) % 2 ? '#e05a4a' : '#fff4dc', e)); }
      rect(lx - 2, ly, 5, 1, sh('#3a4a5a', e)); rect(lx - 1, ly - 1, 3, 1, sh('#3a4a5a', e)); rect(lx - 1, ly + 1, 3, 2, e.lamps ? '#ffe3a0' : sh('#a8d8e8', e)); rect(lx - 2, ly + 3, 5, 1, sh('#3a4a5a', e));
      // sea
      var st = rough ? ['#1e3a4a', '#2a5466', '#4a7a88'] : ['#2a6a8a', '#3a90a8', '#4ab0c0', '#a8e4e0'];
      vgrad(hor, 47, st.map(function (c) { return sh(c, e); }), 0, 45);
      for (x = 46; x < 64; x++) for (y = 42; y < 48; y++) P(x, y, G(10, y));
      for (k = 0; k < 10; k++) { var wx = Math.floor(rnd(k + 50) * 60) + ((f >> 2) + k) % 4, wy = 36 + Math.floor(rnd(k + 60) * 10); rect(wx, wy, 2 + k % 2, 1, sh(rough ? '#6a8a98' : '#c8eef0', e)); }
      var b = body({ h: s.h, hor: hor });
      if (s.wx === 'sun' || s.wx === 'partly') for (k = 0; k < 6; k++) rect(b.x - 2 + Math.floor(rnd(k + (f >> 2) * 7) * 4), 36 + k * 2, 3, 1, b.night ? '#d8dcff' : '#fff6c8');
      // sailboat
      if (!rough) { var sx = 12 + ((f >> 3) % 6); rect(sx - 2, 33, 6, 1, sh('#3a4a5a', e)); for (k = 0; k < 5; k++) rect(sx, 32 - k, Math.max(1, 3 - Math.floor(k / 2)), 1, sh('#fff4dc', e)); P(sx - 1, 31, sh('#e88a6a', e)); }
      // lighthouse beam at night
      if (e.lamps) {
        var ang = Math.PI * 0.9 + (f % 48) / 48 * Math.PI * 2, ca = Math.cos(ang), sa = Math.sin(ang) * 0.25;
        if (ca < -0.15) for (k = 3; k < 31; k++) for (var w2 = -1 - Math.floor(k / 14); w2 <= 1 + Math.floor(k / 14); w2++) { var px = Math.round(lx + ca * k), py = Math.round(ly + 2 + sa * k + w2); if (dz(px, py, 0.7 - k / 100)) P(px, py, mix(G(px, py), '#ffe3a0', 0.45)); }
        else { P(lx - 2, ly + 1, '#fff6c8'); P(lx + 2, ly + 1, '#fff6c8'); }
      }
      // sand
      for (y = 48; y < 64; y++) for (x = 0; x < 64; x++) P(x, y, sh(SN ? (dz(x, y, 0.15) ? '#d8e0ea' : '#f0f4f8') : ((x * 13 + y * 7) % 17 === 0 ? '#e0b880' : '#f4d4a0'), e));
      for (x = 0; x < 64; x++) { var fy = 47 + Math.round(Math.sin(x / 6 + f / 5) * 0.9 + (rough ? Math.sin(x / 3 - f / 3) : 0)); P(x, fy, sh('#fff4dc', e)); P(x, fy + 1, sh(SN ? '#b8c8d8' : '#d8b880', e)); if ((x + (f >> 1)) % 9 < 3) P(x, fy - 1, sh('#e0f4f4', e)); }
      // umbrella, towel, bucket
      var ux = 24, uy = 45, closed = e.wet || SN || e.dk > 0.5 || s.wx === 'fog';
      rect(ux, uy, 1, 13, sh('#fff4dc', e));
      if (!closed) {
        for (y = -6; y <= 0; y++) for (x = -9; x <= 9; x++) { if (x * x / 81 + y * y / 36 > 1) continue; P(ux + x, uy + y, sh(Math.floor((x + 9) / 3) % 2 ? '#fff4dc' : '#ff6a5a', e)); }
        for (x = -9; x <= 9; x += 3) P(ux + x, uy + 1, sh('#ff6a5a', e));
        for (x = ux - 7; x <= ux + 8; x++) P(x, 58, mix(G(x, 58), '#c09070', 0.4));
        rect(ux + 3, 54, 10, 4, sh('#4ab0c0', e)); rect(ux + 3, 55, 10, 1, sh('#fff4dc', e));
      } else { for (k = 0; k < 9; k++) { var cw = k < 2 ? 1 : k < 6 ? 2 : 1; rect(ux - (cw >> 1), uy - 7 + k, cw, 1, sh(k % 3 ? '#ff6a5a' : '#c84a3a', e)); } }
      var kx = 40, ky = 56; rect(kx, ky, 4, 3, sh('#ff6a5a', e)); rect(kx - 1, ky - 1, 6, 1, sh('#e05a4a', e)); P(kx + 4, ky - 2, sh('#ffcf5c', e));
      for (k = 0; k < 3; k++) rect(kx + 6 + k * 3, ky + 2 - k, 3, 3 + k, sh(SN ? '#ffffff' : '#e8c088', e));
      P(10, 60, sh('#e88a6a', e)); P(9, 59, sh('#e88a6a', e)); P(11, 59, sh('#e88a6a', e)); P(10, 61, sh('#e88a6a', e));
      front(s, e, f, hor);
    }
  };
  function render(id, s, f) {
    buf = new Array(W * H); clip = null; f = f || 0;
    var e = env(s);
    D[id].draw(s, f, e);
    readout(s, e);
    for (var i = 0; i < buf.length; i++) if (!buf[i]) buf[i] = '#000000';
    return buf;
  }
  return { D: D, render: render, ORDER: ['hills', 'forest', 'town', 'lake', 'beach'] };
})();
if (typeof module !== 'undefined') module.exports = PX;
