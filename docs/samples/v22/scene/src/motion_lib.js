/* artboard motion_lib.js — 零依赖确定性动效数学库,暴露 window.ABMotion
 * 吸收自 lemo-opuscar/core/lib.js:种子 PRNG / 缓动 / Fritsch–Carlson 单调三次样条 / 包络。
 * 规则:动效页一律引用本库,禁止每次手写缓动与关键帧插值。所有函数纯函数、同输入同输出。
 */
(function (root) {
  'use strict';
  var clamp = function (x, a, b) { a = a === undefined ? 0 : a; b = b === undefined ? 1 : b; return Math.max(a, Math.min(b, x)); };
  var lerp = function (a, b, t) { return a + (b - a) * t; };
  var remap = function (x, a, b, c, d, clip) { var t = (x - a) / (b - a); if (clip !== false) t = clamp(t); return c + (d - c) * t; };
  var seg = function (t, a, b) { return clamp((t - a) / (b - a)); };
  var ss = function (t) { t = clamp(t); return t * t * (3 - 2 * t); };
  var eio = function (t) { t = clamp(t); return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
  var eo = function (t) { return 1 - Math.pow(1 - clamp(t), 3); };
  var ei = function (t) { return Math.pow(clamp(t), 3); };
  var back = function (t, s) { s = s === undefined ? 1.8 : s; t = clamp(t) - 1; return 1 + t * t * ((s + 1) * t + s); };
  /* 弹簧落定:0→1,带 1–2 次回弹;k=刚度感,z=阻尼比(0<z<1) */
  var spring = function (t, k, z) { k = k === undefined ? 7 : k; z = z === undefined ? .35 : z; t = Math.max(0, t); return 1 - Math.exp(-z * k * t) * Math.cos(k * Math.sqrt(1 - z * z) * t * 1.6); };
  function mulberry(seed) { return function () { seed |= 0; seed = seed + 0x6D2B79F5 | 0; var t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  var hash = function (n) { n = Math.sin(n * 127.1 + 311.7) * 43758.5453; return n - Math.floor(n); };
  var vnoise = function (x) { var i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return lerp(hash(i), hash(i + 1), u); };
  var TAU = Math.PI * 2;
  /* 单调三次插值(Fritsch–Carlson):keys=[[t,v],...],不过冲 */
  function monotone(keys) {
    var n = keys.length, xs = keys.map(function (k) { return k[0]; }), ys = keys.map(function (k) { return k[1]; });
    if (n === 1) return function () { return ys[0]; };
    var d = [], m = new Array(n).fill(0), i;
    for (i = 0; i < n - 1; i++) d.push((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]));
    m[0] = d[0]; m[n - 1] = d[n - 2];
    for (i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
    for (i = 0; i < n - 1; i++) {
      if (d[i] === 0) { m[i] = m[i + 1] = 0; continue; }
      var a = m[i] / d[i], b = m[i + 1] / d[i], s = a * a + b * b;
      if (s > 9) { var k = 3 / Math.sqrt(s); m[i] = k * a * d[i]; m[i + 1] = k * b * d[i]; }
    }
    return function (t) {
      if (t <= xs[0]) return ys[0]; if (t >= xs[n - 1]) return ys[n - 1];
      var j = 0; while (t > xs[j + 1]) j++;
      var h = xs[j + 1] - xs[j], u = (t - xs[j]) / h, u2 = u * u, u3 = u2 * u;
      return (2 * u3 - 3 * u2 + 1) * ys[j] + (u3 - 2 * u2 + u) * h * m[j] + (-2 * u3 + 3 * u2) * ys[j + 1] + (u3 - u2) * h * m[j + 1];
    };
  }
  /* 多维关键帧:[[t,[a,b,c]],...] → t => [..] */
  function track(keys) {
    var dim = keys[0][1].length, fs = [];
    for (var j = 0; j < dim; j++) fs.push(monotone(keys.map(function (k) { return [k[0], k[1][j]]; })));
    return function (t) { return fs.map(function (f) { return f(t); }); };
  }
  /* 包络:[a,b] 区间 0→1→0,fi/fo 为淡入/淡出秒数 */
  var env = function (t, a, b, fi, fo) { fi = fi === undefined ? .3 : fi; fo = fo === undefined ? .3 : fo; return Math.min(seg(t, a, a + fi), 1 - seg(t, b - fo, b)); };
  // 独立属性的关键帧可以稀疏，不在某帧重复声明未变的属性。
  function keyframes(keys) {
    var channels = new Map();
    keys.forEach(function (pair, i) {
      var t = pair[0];
      if (!Number.isFinite(t) || t < 0 || (i && t <= keys[i - 1][0])) throw Error('关键帧时间需严格递增');
      Object.entries(pair[1]).forEach(function (kv) {
        if (!Number.isFinite(kv[1])) throw Error('关键帧数值无效');
        if (!channels.has(kv[0])) channels.set(kv[0], []);
        channels.get(kv[0]).push([t, kv[1]]);
      });
    });
    var curves = Array.from(channels, function (kv) { return [kv[0], monotone(kv[1])]; });
    return function (t) { return Object.fromEntries(curves.map(function (kv) { return [kv[0], kv[1](t)]; })); };
  }
  var api = { keyframes: keyframes, clamp: clamp, lerp: lerp, remap: remap, seg: seg, ss: ss, eio: eio, eo: eo, ei: ei, back: back, spring: spring,
    mulberry: mulberry, hash: hash, vnoise: vnoise, TAU: TAU, monotone: monotone, track: track, env: env, version: '2.2.0' };
  root.ABMotion = api;
  if (typeof module === 'object' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
