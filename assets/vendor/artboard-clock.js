/* artboard-clock.js — 确定性虚拟时钟 + 声明式时间轴 DSL,暴露 window.__ab
 * 兼容 5 全局契约:window.DUR / window.render(t) / window.READY / window.EV / window.TEXTS(t)
 * __ab.seek(t):冻结 CSS/WAAPI(document.getAnimations)、GSAP(globalTimeline)与注册的 render(t),
 * 从精确第 0 帧 t=0 起推进(无 Kiln 式 ~1.0s 起播偏移)。
 * 预览:页面不在 seek 模式(window.__seekRender 未置)时,内置实时 RAF 驱动同一条时间轴。
 */
(function (W) {
  'use strict';
  var D = W.document, M = W.ABMotion || {};
  var EASE = { linear: function (t) { return t; }, ss: M.ss, eio: M.eio, eo: M.eo, ei: M.ei, back: M.back,
    spring: function (t) { return M.spring ? M.spring(t * 2.2) : t; } };
  var renders = [], tracks = [], beat = 0.5, cur = 0, frozen = !!W.__seekRender, rafId = 0, t0wall = 0;
  var marks = {}, policy = 'loop', shots = [], dynamic = false, timelines = 0;
  if (W.EV === undefined) W.EV = [];
  /* READY 契约:未设置即视为就绪;仅当页面主动置 window.READY = false 时渲染器等待其变 true */

  function q(sel) { return typeof sel === 'string' ? Array.prototype.slice.call(D.querySelectorAll(sel)) : [].concat(sel || []); }
  function easeFn(e) { if (typeof e === 'function') return e; return EASE[e || 'eo'] || EASE.eo; }

  /* at 语法:数字秒 | 'beat:N' | 'after:.sel+0.2' | 'end-0.6' | '1.2' */
  function resolveAt(at, endOf, dur) {
    if (typeof at === 'number') return at;
    var s = String(at || 0).trim(), m;
    if (s[0] === '@') {
      if (!Number.isFinite(marks[s.slice(1)])) throw Error('未定义节拍 ' + s);
      return marks[s.slice(1)];
    }
    if ((m = /^beat:(-?[\d.]+)$/.exec(s))) return parseFloat(m[1]) * beat;
    if ((m = /^after:(.+?)([+-][\d.]+)?$/.exec(s))) { var e = endOf[m[1].trim()]; if (e === undefined) throw new Error('__ab.timeline: after 目标未定义 ' + m[1]); return e + (m[2] ? parseFloat(m[2]) : 0); }
    if ((m = /^end([+-][\d.]+)?$/.exec(s))) return dur + (m[1] ? parseFloat(m[1]) : 0);
    return parseFloat(s) || 0;
  }

  /* spec = { dur, bpm?, items:[{ sel, at, dur, stagger, ease, from:{opacity,x,y,scale,rotate,blur}, to:{...}, sfx, gain, out:{at,dur,ease,to} }] } */
  function timeline(spec) {
    spec = spec || {};
    if (spec.bpm) beat = 60 / spec.bpm;
    var dur = spec.dur || W.DUR || 3; W.DUR = dur;
    if (!Number.isFinite(dur) || dur <= 0 || !Number.isFinite(beat) || beat <= 0) throw Error('时间参数错误');
    policy = spec.sampling || policy;
    var endOf = {};
    Object.entries(spec.marks || {}).forEach(function (kv) { marks[kv[0]] = resolveAt(kv[1], endOf, dur); });
    timelines++;
    var items = (spec.items || []).slice();
    if (spec.continuousCanvas) api.continuousCanvas = true;
    (spec.scenes || []).forEach(function (scene) {
      var start = resolveAt(scene.at, endOf, dur);
      shots.push({id:String(scene.id || scene.sel), start:start, sel:scene.sel, spec:scene});
      var entry = {sel:scene.sel, at:start, dur:scene.fade || .35, from:{opacity:start ? 0 : 1, reveal:scene.wipe && start ? 0 : 1}, to:{opacity:1,reveal:1}, sfx:scene.sfx};
      if (scene.until !== undefined) entry.out = {at:resolveAt(scene.until,endOf,dur),dur:scene.fade || .35};
      items.push(entry);
      if (scene.camera) items.push({sel:scene.camera.sel || scene.sel, at:start, keys:scene.camera.keys});
      (scene.items || []).forEach(function (item) { items.push(Object.assign({},item,{at:start+resolveAt(item.at,endOf,dur)})); });
    });
    items.forEach(function (it) {
      var els = q(it.sel), at = resolveAt(it.at, endOf, dur), d = it.dur === undefined ? .6 : it.dur, st = it.stagger || 0;
      if (typeof it.ease === 'function' || typeof it.out?.ease === 'function') dynamic = true;
      var curve = it.keys ? M.keyframes(it.keys) : null;
      if (curve) d = it.keys[it.keys.length-1][0];
      var from = it.from || (it.to || curve ? {} : {opacity:0,y:24});
      var to = it.to || (it.from || curve ? {} : {opacity:1,y:0});
      if (it.reverse) els.reverse();
      if (it.group) st = beat * it.group;
      var outAt = it.out ? resolveAt(it.out.at, endOf, dur) : null;
      els.forEach(function (el, i) {
        tracks.push({ curve:curve, el: el, a: at + i * st, d: d, ease: easeFn(it.ease) || EASE.linear, from: from, to: to,
          out: it.out ? { a: outAt + i * (it.out.stagger || 0), d: it.out.dur || .4, ease: easeFn(it.out.ease || 'ei'), to: it.out.to || { opacity: 0 } } : null });
      });
      endOf[it.sel] = at + Math.max(0, els.length - 1) * st + d;
      if (it.sfx && !W.EV.some(e => e.t === +at.toFixed(3) && e.sfx === it.sfx && e.sel === it.sel)) W.EV.push({ t: +at.toFixed(3), sfx: it.sfx, gain: it.gain === undefined ? -6 : it.gain, sel: it.sel });
    });
    W.EV.sort(function (a, b) { return a.t - b.t; });
    apply(cur);
    return api;
  }

  function mix(a, b, k, key, dflt) { var x = a[key] === undefined ? dflt : a[key], y = b[key] === undefined ? dflt : b[key]; return x + (y - x) * k; }
  function styleOf(st, el) {
    var tf = 'translate(' + st.x + 'px,' + st.y + 'px) scale(' + st.scale + ') rotate(' + st.rotate + 'deg)';
    if (st.transform) el.style.transform = tf;
    if (st.opacity !== undefined) el.style.opacity = String(st.opacity);
    if (st.reveal !== undefined) el.style.clipPath = 'inset(0 '+(100-100*Math.min(1,Math.max(0,st.reveal)))+'% 0 0)';
    if (st.blur !== undefined) el.style.filter = st.blur > 0.01 ? 'blur(' + st.blur + 'px)' : '';
  }
  function stateAt(tr, t) {
    var k = tr.ease(Math.max(0, Math.min(1, (t - tr.a) / Math.max(1e-6, tr.d)))), s = {};
    if (tr.curve) s = tr.curve(t-tr.a);
    var defaults = {opacity:1,x:0,y:0,scale:1,rotate:0,blur:0,reveal:1};
    Object.keys(defaults).forEach(function (p) {
      if (p in tr.from || p in tr.to) s[p]=mix(tr.from,tr.to,k,p,defaults[p]);
      if (tr.out && p in tr.out.to && !(p in s)) s[p]=defaults[p];
    });
    if (tr.out && t > tr.out.a) {
      var ko = tr.out.ease(Math.max(0, Math.min(1, (t - tr.out.a) / tr.out.d)));
      Object.keys(tr.out.to).forEach(function (p) { s[p] = s[p] + (tr.out.to[p] - s[p]) * ko; });
    }
    return s;
  }
  function apply(t) {
    var states = new Map();
    tracks.forEach(function (tr) {
      if (!states.has(tr.el)) states.set(tr.el, {});
      var state=states.get(tr.el);
      Object.entries(stateAt(tr,t)).forEach(function (kv) {
        if (t>=tr.a || !(kv[0] in state)) state[kv[0]]=kv[1];
      });
    });
    states.forEach(function (s,el) {
      var transform=['x','y','rotate','scale'].some(k=>k in s);
      styleOf(Object.assign({x:0,y:0,scale:1,rotate:0,transform:transform},s),el);
    });
    renders.forEach(function (fn) { fn(t); });
  }

  /* 核心:确定性 seek,单位秒 */
  function seek(t) {
    t = Math.max(0, +t || 0); cur = t;
    if (!frozen) { frozen = true; if (rafId) cancelAnimationFrame(rafId); }
    if (D.getAnimations) D.getAnimations().forEach(function (a) { a.pause(); a.currentTime = t * 1000; });
    if (W.gsap && W.gsap.globalTimeline) W.gsap.globalTimeline.pause(t);
    apply(t);
    return t;
  }
  function onRender(fn) { if (typeof fn === 'function' && !renders.includes(fn)) renders.push(fn); return api; }

  /* 默认 TEXTS(t):返回当前帧可见文字元素 {id,text,x,y,w,h,opacity} */
  function texts(t) {
    if (t !== undefined) seek(t);
    var out = [], vw = W.innerWidth, vh = W.innerHeight;
    var nodes = D.querySelectorAll('[data-text],h1,h2,h3,h4,p,li,span,div,em,strong,b');
    Array.prototype.forEach.call(nodes, function (el, idx) {
      var own = Array.prototype.some.call(el.childNodes, function (n) { return n.nodeType === 3 && n.textContent.trim(); });
      if (!own && !el.hasAttribute('data-text')) return;
      if (el.closest('[data-role="chrome"],.no-record')) return;
      var op = 1, e = el;
      while (e && e.nodeType === 1) { var cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return; op *= parseFloat(cs.opacity); e = e.parentElement; }
      if (op < 0.6) return;
      var r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return;
      out.push({ id: el.id || el.getAttribute('data-text') || (el.tagName.toLowerCase() + '#' + idx), text: (el.textContent || '').trim(),
        x: r.left, y: r.top, w: r.width, h: r.height, opacity: +op.toFixed(3), vw: vw, vh: vh });
    });
    return out;
  }

  /* 预览用实时驱动(seek 模式下永不启动) */
  function play() {
    if (W.__seekRender) return;
    cancelAnimationFrame(rafId); frozen = false; t0wall = performance.now();
    var loop = function (now) {
      if (frozen) return;
      var d=W.DUR || 3, t=Math.max(0,(now-t0wall)/1000);
      cur = policy==='hold' ? Math.min(d,t) : t%d; apply(cur);
      if (policy!=='hold'||t<d) rafId=requestAnimationFrame(loop);
    };
    rafId = requestAnimationFrame(loop);
  }

  function deterministic() {
    return frozen && timelines === 1 && tracks.length && !dynamic && !renders.length && !api.continuousCanvas &&
      !W.gsap && !W.render && !D.querySelector('canvas,video,iframe,animate,animateTransform,animateMotion') &&
      !D.getAnimations().length;
  }
  function frameSignature(t) {
    if (!deterministic() || !Number.isFinite(t)) return null;
    var parts = [];
    for (const tr of tracks) {
      if ((t >= tr.a && t < tr.a + tr.d) || (tr.out && t >= tr.out.a && t < tr.out.a + tr.out.d)) return null;
      parts.push((t < tr.a ? 'B' : 'H') + (tr.out && t >= tr.out.a + tr.out.d ? 'A' : ''));
    }
    return parts.join('|');
  }
  function getShots() {
    if (!deterministic()) return [];
    return shots.map((shot,i) => {
      const el=q(shot.sel)[0], roots=tracks.filter(tr=>tr.el===el && (tr.curve || 'opacity' in tr.from || 'opacity' in tr.to || tr.out));
      const root=roots[0];
      return {id:shot.id, start:shot.start, end:shots[i+1]?.start ?? W.DUR,
        independent:roots.length===1 && !root.curve && root.a===shot.start && (!root.a || root.from.opacity===0),
        hiddenAt:root?.out?.to.opacity===0 ? root.out.a+root.out.d : null,
        fingerprint:JSON.stringify(shot.spec), sel:shot.sel};
    });
  }
  // 只为单层纯文本横移动画裁掉恒定的上下底色。保留完整横向视口、字形余量和 JPEG 块边界。
  function horizontalBand() {
    if (!deterministic() || tracks.length !== 1 || W.devicePixelRatio !== 1 || W.scrollY || W.scrollX) return null;
    const tr=tracks[0], el=tr.el, body=D.body, html=D.documentElement;
    if (tr.curve || tr.out || el.parentElement!==body || el.children.length || el.shadowRoot ||
        !el.matches('h1,h2,h3,h4,h5,h6,p,div') || !el.textContent.trim() ||
        ![tr.from,tr.to].every(s=>Object.keys(s).every(k=>k==='x' && Number.isFinite(s[k])))) return null;
    for (const n of body.childNodes) {
      if (n===el || n.nodeType===8 || (n.nodeType===3 && !n.data.trim())) continue;
      if (n.nodeType!==1 || !n.matches('script,style,link') || getComputedStyle(n).display!=='none') return null;
    }
    const clear='rgba(0, 0, 0, 0)';
    for (const node of [html,body,el]) {
      const s=getComputedStyle(node);
      if (s.display!=='block' || s.backgroundImage!=='none' || s.opacity!=='1' || s.filter!=='none' ||
          s.backdropFilter!=='none' || s.maskImage!=='none' || s.clipPath!=='none' || s.mixBlendMode!=='normal' ||
          s.writingMode!=='horizontal-tb' || s.textShadow!=='none' || s.boxShadow!=='none' || s.outlineStyle!=='none' ||
          s.translate!=='none' || s.rotate!=='none' || s.scale!=='none' || (node!==el && s.transform!=='none') ||
          s.borderImageSource!=='none' || ['Top','Bottom','Left','Right'].some(k=>s['border'+k+'Width']!=='0px') ||
          (node===body ? !s.backgroundColor.startsWith('rgb(') : s.backgroundColor!==clear)) return null;
      for (const pseudo of ['::before','::after']) if (!['none','normal'].includes(getComputedStyle(node,pseudo).content)) return null;
    }
    const style=getComputedStyle(el);
    if (style.textDecorationLine!=='none' || style.webkitTextStrokeWidth!=='0px' || style.textEmphasisStyle!=='none' ||
        style.webkitBoxReflect!=='none' || style.columnCount!=='auto' || style.columnWidth!=='auto') return null;
    const range=D.createRange();range.selectNodeContents(el);
    const box=range.getBoundingClientRect(), height=W.innerHeight;
    const margin=Math.max(32,parseFloat(style.fontSize))+16;
    const top=Math.floor(Math.min(height/2,box.top-margin)/16)*16;
    const bottom=Math.floor(Math.min(height/2,height-box.bottom-margin)/16)*16;
    return box.height>0 && top>=16 && bottom>=16 && top+bottom>=height/3 && top+bottom<height ? [top,bottom] : null;
  }
  async function seekAndPaint(t) {
    await api.seek(t);
    return new Promise(resolve => requestAnimationFrame(() => resolve(true)));
  }
  var api = { seek: seek, timeline: timeline, onRender: onRender, texts: texts, play: play,
    frameSignature: frameSignature, getShots: getShots, seekAndPaint: seekAndPaint, horizontalBand: horizontalBand,
    get t() { return cur; }, get beat() { return beat; }, get marks(){return Object.assign({},marks);}, version: '2.2.0' };
  W.__ab = api;
  if (typeof W.TEXTS !== 'function') W.TEXTS = texts;
  /* 若页面自定义了 window.render(t),自动注册 */
  D.addEventListener('DOMContentLoaded', function () {
    if (Number.isFinite(W.DUR) && W.DUR > 0) onRender(W.render);
    if (W.__seekRender || W.__recording) seek(0); else play();
  });
})(window);
