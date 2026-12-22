/* review_adapter.js — V2.3.1 E1/R3 PlaybackSourceAdapter
 *
 * 把两种非 film 播放源接进原 151KB review.js 工作台（#rv-left + #rv-right）：
 *   ① html_seek：同源 <iframe> 放在 #rv-scaler 内，驱动 SEEK(t) / __ab.seek(t)
 *   ② video_mp4：原生 <video> 放在 #rv-scaler 内，逐帧按 FFprobe 真实 fps / VFR PTS 表
 * 对 review.js 暴露它原本期望的 window.SEEK / MV / FILM / ENG / __READY 与一组钩子
 * （stepFrame / retime / seekExact / bindings / clockTime / setPlaying 等）。
 * film 源（film.css + engine.js + main.js）完全不加载本文件，零侵入。 */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var M = window.__RV_MODES__;
  var meta = (M && M.getMeta && M.getMeta()) || {};
  var PROJ = meta.project || { project_id: meta.project_id || "", revision: meta.revision != null ? meta.revision : 0 };
  var frame = $("rv-frame"), video = $("rv-video"), scaler = $("rv-scaler");
  var AD = {
    kind: "none", mediaId: "", media: null,
    html: null, iframeWin: null,
    duration: 0, fps: 30, frameTimes: [], vfr: false,
    nativePlaying: false, speed: 1, audioOn: true, loop: false, volume: 0.82,
    prepared: false, attached: false, logicalW: 1920, logicalH: 1080,
  };

  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }
  function fmtFps(v) {
    v = Number(v) || 0;
    return Math.abs(v - Math.round(v)) < 0.01 ? String(Math.round(v)) : v.toFixed(2);
  }
  function mediaList() { return (meta && Array.isArray(meta.media)) ? meta.media : []; }
  function findMedia(id) {
    return mediaList().filter(function (m) { return m.media_id === id; })[0] || null;
  }

  /* ── 舞台几何：把内容画幅等比装进 1920×1080 逻辑盒，字幕层与之同框 ── */
  function fitBox(aw, ah) {
    aw = Math.max(1, Number(aw) || 1920);
    ah = Math.max(1, Number(ah) || 1080);
    var k = Math.min(1920 / aw, 1080 / ah);
    return { w: aw * k, h: ah * k, k: k, aw: aw, ah: ah };
  }
  function setScaler(w, h) {
    AD.logicalW = w; AD.logicalH = h;
    if (scaler) { scaler.style.width = w + "px"; scaler.style.height = h + "px"; }
    if (window.__rv && typeof window.__rv.fit === "function") { try { window.__rv.fit(); } catch (e) {} }
  }
  function applyHtmlGeometry() {
    var h = AD.html || meta.html || {};
    var box = fitBox(h.width || 1920, h.height || 1080);
    if (frame) {
      frame.style.position = "absolute"; frame.style.left = "0"; frame.style.top = "0";
      frame.style.width = box.aw + "px"; frame.style.height = box.ah + "px";
      frame.style.transform = "scale(" + box.k + ")"; frame.style.transformOrigin = "top left";
    }
    setScaler(box.w, box.h);
  }
  function applyVideoGeometry(m) {
    var w = (m && m.width) || (video && video.videoWidth) || 1920;
    var h = (m && m.height) || (video && video.videoHeight) || 1080;
    var box = fitBox(w, h);
    setScaler(box.w, box.h);
  }

  /* ── HTML 源：运行时校验 SEEK / __ab.seek / seek，并把键盘事件转回工作台 ── */
  function forwardFrameKey(ev) {
    var tg = ev.target;
    if (tg && (tg.tagName === "INPUT" || tg.tagName === "TEXTAREA" ||
               tg.tagName === "SELECT" || tg.isContentEditable)) return;
    var key = ev.key;
    var interesting = [" ", "ArrowLeft", "ArrowRight", "Home", "End", "m", "M", "k", "r", "R",
      "b", "B", "f", "F", "?", "/", "s", "S", "l", "L", "a", "A", "p", "P", "d", "D",
      "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "[", "]", ",", "."];
    if (interesting.indexOf(key) < 0 && !((key === "C" || (key || "").toLowerCase() === "z") && ev.ctrlKey)) return;
    try {
      document.dispatchEvent(new KeyboardEvent("keydown", {
        key: key, code: ev.code, ctrlKey: ev.ctrlKey, metaKey: ev.metaKey,
        shiftKey: ev.shiftKey, altKey: ev.altKey, bubbles: true, cancelable: true
      }));
    } catch (e) {}
  }
  function probeHtml() {
    var h = meta.html || {};
    AD.html = {
      verified: false, kind: "", entry: h.entry || "", entry_rel: h.entry_rel || "",
      duration: Number(h.duration) || 0, fps: Number(h.fps) || 30,
      width: Number(h.width) || 1920, height: Number(h.height) || 1080,
      sampling: h.sampling || null,
    };
    if (!h.entry || !h.seek_candidate || !frame) return Promise.resolve(false);
    applyHtmlGeometry();
    return new Promise(function (resolve) {
      var settled = false;
      function finish() {
        if (settled) return; settled = true;
        var w = null, kind = "";
        try {
          w = frame.contentWindow;
          if (w && typeof w.SEEK === "function") kind = "SEEK";
          else if (w && w.__ab && typeof w.__ab.seek === "function") kind = "__ab.seek";
          else if (w && typeof w.seek === "function") kind = "seek";
        } catch (e) { kind = ""; }
        if (!kind) { AD.html.verified = false; resolve(false); return; }
        AD.html.verified = true; AD.html.kind = kind; AD.iframeWin = w;
        var dur = AD.html.duration;
        try { if (!dur && w.DUR) dur = Number(w.DUR); } catch (e) {}
        AD.html.duration = dur || Number(meta.dur) || 0;
        try { w.addEventListener("keydown", forwardFrameKey); } catch (e) {}
        resolve(true);
      }
      frame.addEventListener("load", function () { setTimeout(finish, 60); }, { once: true });
      try { frame.src = h.entry; } catch (e) { setTimeout(finish, 0); }
      setTimeout(finish, 5000);
    });
  }
  function ensureHtmlLoaded() {
    if (!frame || !AD.html || !AD.html.entry) return;
    var cur = frame.getAttribute("src") || frame.src || "";
    if (!cur || cur.indexOf(AD.html.entry) < 0 && !AD.iframeWin) {
      try { frame.src = AD.html.entry; } catch (e) {}
    }
  }

  /* ── 播放源切换 ── */
  function syncM() {
    if (!M || !M.state) return;
    var s = M.state;
    s.source = AD.kind === "html" ? "html" : (AD.kind === "video" ? "video" : "none");
    s.sourceKind = AD.kind;
    s.selectedMediaId = AD.kind === "video" ? AD.mediaId : "";
    s.duration = AD.duration; s.fps = AD.fps;
    s.frameTimes = AD.frameTimes;
    if (AD.html) s.html = AD.html;
    s.iframeWin = AD.iframeWin || null;
    s.videoReady = !!(video && video.readyState >= 1);
  }
  function pushToWorkbench(dur, fps, resetTime) {
    if (window.MV) { window.MV.duration = dur; window.MV.fps = fps; }
    if (window.__rv && typeof window.__rv.retime === "function") {
      try { window.__rv.retime(dur, fps); } catch (e) {}
      if (resetTime && typeof window.__rv.seek === "function") { try { window.__rv.seek(0); } catch (e) {} }
    }
    if (window.__rv && typeof window.__rv.fit === "function") { try { window.__rv.fit(); } catch (e) {} }
  }
  function renderSourceSelect() {
    var sel = $("rv-source-select"), lab = $("rv-src-label");
    if (!sel) return;
    var media = mediaList();
    var htmlOk = !!(AD.html && AD.html.verified);
    if (!htmlOk && media.length <= 1) {
      sel.hidden = true;
      if (lab) {
        lab.hidden = false;
        lab.textContent = AD.kind === "video" && AD.media
          ? ("视频 · " + AD.media.name + " (" + fmtFps(AD.fps) + "fps" + (AD.vfr ? " VFR" : "") + ")")
          : (AD.kind === "html" ? ("HTML 动效 · " + ((meta.html && meta.html.entry_rel) || "index.html")) : "—");
      }
      return;
    }
    var h = [];
    if (htmlOk) {
      h.push('<option value="html|">HTML 动效 · ' + esc((meta.html && meta.html.entry_rel) || "index.html") +
        (AD.html.kind ? " (" + esc(AD.html.kind) + ")" : "") + "</option>");
    }
    media.forEach(function (m) {
      h.push('<option value="video|' + esc(m.media_id) + '">视频 · ' + esc(m.name) +
        " (" + fmtFps(m.fps) + "fps" + (m.vfr ? " VFR" : "") + ")</option>");
    });
    sel.innerHTML = h.join("");
    sel.hidden = false;
    if (lab) lab.hidden = true;
    sel.value = AD.kind === "html" ? "html|" : ("video|" + AD.mediaId);
  }
  function selectSource(kind, mediaId) {
    if (kind === "html") {
      if (!AD.html || !AD.html.verified) return Promise.resolve(false);
      if (video) { try { video.pause(); } catch (e) {} video.hidden = true; }
      if (frame) frame.hidden = false;
      AD.kind = "html"; AD.mediaId = ""; AD.media = null;
      AD.duration = Number(AD.html.duration) || Number(meta.dur) || 0;
      AD.fps = Number(AD.html.fps) || 30;
      AD.frameTimes = []; AD.vfr = false; AD.nativePlaying = false;
      document.body.classList.remove("rv-src-video");
      document.body.classList.add("rv-src-html");
      applyHtmlGeometry();
      ensureHtmlLoaded();
      pushToWorkbench(AD.duration, AD.fps, true);
      syncM(); renderSourceSelect();
      if (M && M.refreshChips) M.refreshChips();
      return Promise.resolve(true);
    }
    var m = findMedia(mediaId);
    if (!m) return Promise.resolve(false);
    if (frame) frame.hidden = true;
    if (video) {
      video.hidden = false;
      if (video.getAttribute("data-media-id") !== m.media_id) {
        video.setAttribute("data-media-id", m.media_id);
        video.src = m.url;
        try { video.load(); } catch (e) {}
      }
      try { video.muted = !AD.audioOn; video.volume = clamp(AD.volume, 0, 1); } catch (e) {}
    }
    AD.kind = "video"; AD.mediaId = m.media_id; AD.media = m;
    AD.duration = Number(m.duration) || 0;
    AD.fps = Number(m.fps) || 30;
    AD.frameTimes = Array.isArray(m.frame_times) ? m.frame_times.slice() : [];
    AD.vfr = !!m.vfr; AD.nativePlaying = false;
    document.body.classList.remove("rv-src-html");
    document.body.classList.add("rv-src-video");
    applyVideoGeometry(m);
    pushToWorkbench(AD.duration, AD.fps, true);
    syncM(); renderSourceSelect();
    if (M && M.refreshChips) M.refreshChips();
    return Promise.resolve(true);
  }

  /* ── 逐帧定位：review.js 的 draw(t) 会调用 window.SEEK(t) ── */
  function globalSeek(t) {
    t = Number(t) || 0;
    if (AD.kind === "html") {
      var w = AD.iframeWin || (frame && frame.contentWindow);
      if (!w) return;
      try {
        if (typeof w.SEEK === "function") w.SEEK(t);
        else if (w.__ab && typeof w.__ab.seek === "function") w.__ab.seek(t);
        else if (typeof w.seek === "function") w.seek(t);
      } catch (e) {}
    } else if (AD.kind === "video" && video) {
      if (!AD.nativePlaying) {
        var tt = clamp(t, 0, Math.max(0, AD.duration - 0.001));
        try { if (Math.abs(video.currentTime - tt) > 1e-4) video.currentTime = tt; } catch (e) {}
      }
    }
  }
  function indexForTime(t) {
    var ft = AD.frameTimes;
    if (!ft || !ft.length) return Math.max(0, Math.round(t * AD.fps));
    var lo = 0, hi = ft.length - 1, best = 0;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      if (ft[mid] <= t + 0.0006) { best = mid; lo = mid + 1; } else { hi = mid - 1; }
    }
    return best;
  }
  function frameCount() {
    if (AD.kind === "video") {
      if (AD.frameTimes.length) return AD.frameTimes.length;
      return Math.max(1, Math.round((AD.duration || 0) * AD.fps));
    }
    if (!AD.duration || !AD.fps) return 0;
    var s = AD.html && AD.html.sampling;
    if (s === "hold") return Math.max(1, Math.floor(AD.duration * AD.fps + 0.5));
    return Math.max(1, Math.ceil(AD.duration * AD.fps));
  }
  function curT() {
    return (window.__rv && window.__rv.state && typeof window.__rv.state.t === "number")
      ? window.__rv.state.t : 0;
  }
  function stepFrame(delta) {
    var n = frameCount();
    if (!n) return 0;
    var cur = curT();
    var mult = Math.abs(delta | 0) || 1;
    var dir = delta < 0 ? -1 : 1;
    if (AD.kind === "video") {
      if (AD.frameTimes.length) {
        var idx = clamp(indexForTime(cur) + dir * mult, 0, AD.frameTimes.length - 1);
        return AD.frameTimes[idx];
      }
      var f = AD.fps || 30;
      var i2 = clamp(Math.round(cur * f) + dir * mult, 0, n - 1);
      return clamp(i2 / f, 0, Math.max(0, AD.duration - 0.0001));
    }
    var f2 = AD.fps || 30;
    var i3 = clamp(Math.round(cur * f2) + dir * mult, 0, n - 1);
    var t3 = i3 / f2;
    if (AD.html && AD.html.sampling === "hold" && i3 === n - 1 && n > 1) t3 = AD.duration;
    return clamp(t3, 0, Math.max(0, AD.duration - 0.0001));
  }
  function seekExact(t) {
    t = clamp(Number(t) || 0, 0, Math.max(0, AD.duration - 0.0001));
    if (AD.kind === "html") { globalSeek(t); return Promise.resolve(t); }
    if (AD.kind !== "video" || !video) return Promise.resolve(t);
    return new Promise(function (resolve) {
      var settled = false;
      function done() {
        if (settled) return; settled = true;
        video.removeEventListener("seeked", done);
        video.removeEventListener("loadedmetadata", onMeta);
        resolve(t);
      }
      function doSeek() { try { video.currentTime = t; } catch (e) { done(); } }
      function onMeta() { doSeek(); }
      if (video.readyState < 1) {
        video.addEventListener("loadedmetadata", onMeta);
        setTimeout(done, 1500);
        return;
      }
      if (Math.abs(video.currentTime - t) <= 0.0005 && video.readyState >= 2) { done(); return; }
      video.addEventListener("seeked", done);
      doSeek();
      setTimeout(done, 1500);
    }).then(function (v) {
      if (!video) return v;
      return new Promise(function (r2) {
        var ok = false;
        function fin() { if (ok) return; ok = true; r2(v); }
        if (typeof video.requestVideoFrameCallback === "function") {
          try { video.requestVideoFrameCallback(fin); } catch (e) { fin(); }
          setTimeout(fin, 140);
        } else {
          requestAnimationFrame(function () { requestAnimationFrame(fin); });
          setTimeout(fin, 140);
        }
      });
    });
  }
  function frameInfo(t) {
    if (AD.kind === "video") {
      var ft = AD.frameTimes;
      if (ft && ft.length) {
        return "f" + (indexForTime(t) + 1) + " / " + ft.length + "  @" +
          fmtFps(AD.fps) + "fps · " + (AD.vfr ? "VFR(PTS)" : "CFR");
      }
      var n = Math.max(1, Math.round(AD.duration * AD.fps));
      return "f" + (Math.round(t * AD.fps) + 1) + " / " + n + "  @" + fmtFps(AD.fps) + "fps";
    }
    if (AD.kind === "html") {
      var n2 = frameCount();
      var idx = clamp(Math.round(t * AD.fps), 0, Math.max(0, n2 - 1));
      return "f" + (idx + 1) + " / " + n2 + "  @" + fmtFps(AD.fps) + "fps";
    }
    return "";
  }

  /* ── 身份绑定 / 音频 / 时钟 / 画面导出 ── */
  function currentMediaId() {
    if (AD.kind === "video" && AD.media) return AD.media.media_id || "";
    if (AD.kind === "html") {
      return "html:" + ((meta.html && meta.html.entry_rel) || "src/index.html");
    }
    return "";
  }
  function bindings() {
    return {
      project_id: PROJ.project_id || meta.project_id || "",
      media_id: currentMediaId(),
      revision: PROJ.revision != null ? PROJ.revision : (meta.revision != null ? meta.revision : 0),
      source: AD.kind === "html" ? "html" : (AD.kind === "video" ? "video" : ""),
    };
  }
  function ownsAudio() { return AD.kind === "video"; }
  function allowExternalAudio() { return AD.kind !== "video"; }
  function clockTime() {
    if (AD.kind === "video" && AD.nativePlaying && video && !video.paused && !video.ended) {
      return video.currentTime;
    }
    return null;
  }
  function isEnded() {
    if (AD.kind !== "video" || !video) return false;
    return !!video.ended || (AD.duration > 0 && video.currentTime >= AD.duration - 0.01);
  }
  function setPlaying(on, speed, audioOn, loop) {
    if (speed != null) AD.speed = Number(speed) || 1;
    if (audioOn != null) AD.audioOn = !!audioOn;
    if (loop != null) AD.loop = !!loop;
    if (AD.kind !== "video" || !video) return;
    if (on) {
      try {
        video.muted = !AD.audioOn;
        video.volume = clamp(AD.volume, 0, 1);
        video.playbackRate = clamp(AD.speed, 0.0625, 16);
      } catch (e) {}
      AD.nativePlaying = true;
      var p = null;
      try { p = video.play(); } catch (e) { AD.nativePlaying = false; }
      if (p && p.catch) p.catch(function () { AD.nativePlaying = false; });
    } else {
      AD.nativePlaying = false;
      try { video.pause(); } catch (e) {}
      var tt = clamp(curT(), 0, Math.max(0, AD.duration - 0.0001));
      try { video.currentTime = tt; } catch (e) {}
    }
  }
  function setSpeed(v) {
    AD.speed = Number(v) || 1;
    if (AD.kind === "video" && video) { try { video.playbackRate = clamp(AD.speed, 0.0625, 16); } catch (e) {} }
  }
  function setAudio(on) {
    AD.audioOn = !!on;
    if (AD.kind === "video" && video) { try { video.muted = !AD.audioOn; } catch (e) {} }
  }
  function setVolume(v) {
    AD.volume = clamp(Number(v) || 0, 0, 1);
    if (AD.kind === "video" && video) { try { video.volume = AD.volume; } catch (e) {} }
  }
  function restart() {
    if (AD.kind === "video" && video) {
      try {
        video.currentTime = 0;
        var p = video.play();
        if (p && p.catch) p.catch(function () {});
      } catch (e) {}
      AD.nativePlaying = true;
    }
  }
  function curSubText(t) {
    var SUB = window.__rv && window.__rv.subs;
    if (!SUB || !SUB.on || !SUB.lines) return "";
    for (var i = 0; i < SUB.lines.length; i++) {
      var l = SUB.lines[i];
      if (t >= l.t && t < l.e) return l.s;
    }
    return "";
  }
  function resText() {
    if (AD.kind === "video" && AD.media) {
      var m = AD.media;
      return "视频 " + (m.width || 0) + "×" + (m.height || 0) + " · " + fmtFps(AD.fps) +
        "fps" + (AD.vfr ? " · VFR(PTS)" : " · CFR");
    }
    if (AD.kind === "html") {
      var h = meta.html || {};
      return "HTML " + (h.width || 1920) + "×" + (h.height || 1080) + " · " + fmtFps(AD.fps) + "fps";
    }
    return "—";
  }
  function describe(t) {
    var sub = curSubText(t);
    if (AD.kind === "video" && AD.media) {
      var m = AD.media;
      var total = AD.frameTimes.length || Math.max(1, Math.round(AD.duration * AD.fps));
      var idx = AD.frameTimes.length ? indexForTime(t) + 1 : Math.round(t * AD.fps) + 1;
      return {
        source: "视频 " + m.name + " · " + (m.width || 0) + "×" + (m.height || 0) + " · " +
          fmtFps(AD.fps) + "fps" + (AD.vfr ? " · VFR(PTS)" : " · CFR") + " · 帧 " + idx + "/" + total,
        lyric: sub || "（无字幕）",
      };
    }
    if (AD.kind === "html") {
      var h = meta.html || {};
      return {
        source: "HTML 动效 " + (h.entry_rel || "index.html") + " · " +
          (h.width || 1920) + "×" + (h.height || 1080) + " · " + fmtFps(AD.fps) + "fps",
        lyric: sub || "（无字幕）",
      };
    }
    return null;
  }
  function drawFrame(dst, w, h) {
    if (AD.kind === "video" && video && video.readyState >= 2 && video.videoWidth) {
      var g = dst.getContext("2d");
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.clearRect(0, 0, dst.width, dst.height);
      g.drawImage(video, 0, 0, w || dst.width, h || dst.height);
      return true;
    }
    return false;
  }

  /* ── 准备初始源（运行时校验 iframe / 选默认视频）与挂接工作台 ── */
  function prepare() {
    var q = new URLSearchParams(location.search);
    var want = q.get("media_id") || "";
    var h = meta.html || {};
    var canHtml = !!(h.entry && h.seek_candidate);
    var p = canHtml ? probeHtml() : Promise.resolve(false);
    return p.then(function (ok) {
      if (!AD.html) AD.html = null;
      syncM();
      var media = mediaList();
      var pref = media.filter(function (m) { return m.media_id === want; })[0] || media[0] || null;
      var initial = null;
      if (meta.mode === "mixed" && ok) initial = { kind: "html" };
      else if (pref) initial = { kind: "video", id: pref.media_id };
      else if (ok) initial = { kind: "html" };
      if (!initial) { AD.prepared = false; return { ok: false }; }
      AD.prepared = true;
      return selectSource(initial.kind, initial.id || "").then(function () {
        return { ok: true, kind: initial.kind };
      });
    });
  }
  function attach() {
    if (AD.attached) return;
    AD.attached = true;
    if (window.__rv && typeof window.__rv.retime === "function") {
      try { window.__rv.retime(AD.duration, AD.fps); } catch (e) {}
    }
    try {
      var tab = document.querySelector('.rv-tab[data-tab="tab-sub"]');
      if (tab && !tab.classList.contains("rv-on")) tab.click();
    } catch (e) {}
    if (window.__rv && typeof window.__rv.seek === "function") { try { window.__rv.seek(0); } catch (e) {} }
    if (window.__rv && typeof window.__rv.fit === "function") { try { window.__rv.fit(); } catch (e) {} }
    syncM(); renderSourceSelect();
    if (M && M.refreshChips) M.refreshChips();
  }

  /* ── 元素事件 ── */
  if (video) {
    video.addEventListener("loadedmetadata", function () {
      syncM();
      if (!AD.nativePlaying) {
        try { video.currentTime = clamp(curT(), 0, Math.max(0, AD.duration - 0.0001)); } catch (e) {}
      }
      if (M && M.refreshChips) M.refreshChips();
      if (window.__rv && typeof window.__rv.paint === "function") { try { window.__rv.paint(); } catch (e) {} }
    });
    video.addEventListener("error", function () {
      if (M && M.log) M.log("视频加载失败: " + (video.getAttribute("src") || ""));
    });
  }
  var selEl = $("rv-source-select");
  if (selEl) {
    selEl.addEventListener("change", function () {
      var parts = String(this.value || "").split("|");
      var kind = parts[0];
      var id = parts.slice(1).join("|");
      if (window.__rv && typeof window.__rv.play === "function") {
        try { window.__rv.play(false); } catch (e) {}
      }
      selectSource(kind, id).then(function () {
        if (window.__rv && typeof window.__rv.seek === "function") { try { window.__rv.seek(0); } catch (e) {} }
        if (M && M.log) M.log("切换源 → " + (kind === "html" ? "HTML 动效" : ("视频 " + (findMedia(id) || {}).name)));
      });
    });
  }

  var api = {
    state: AD,
    kind: function () { return AD.kind; },
    prepare: prepare,
    attach: attach,
    selectSource: selectSource,
    seek: function (t) { globalSeek(t); },
    seekExact: seekExact,
    stepFrame: stepFrame,
    frameInfo: frameInfo,
    frameCount: frameCount,
    indexForTime: indexForTime,
    bindings: bindings,
    currentMediaId: currentMediaId,
    ownsAudio: ownsAudio,
    allowExternalAudio: allowExternalAudio,
    clockTime: clockTime,
    isEnded: isEnded,
    setPlaying: setPlaying,
    setSpeed: setSpeed,
    setAudio: setAudio,
    setVolume: setVolume,
    restart: restart,
    describe: describe,
    resText: resText,
    drawFrame: drawFrame,
    supportsSnap: function () { return AD.kind === "video"; },
    canPick: false,
    noHoverSeek: function () { return AD.kind === "video"; },
    renderSourceSelect: renderSourceSelect,
    meta: function () { return meta; },
    probeHtml: probeHtml,
  };
  window.__RV_ADAPTER__ = api;
  window.__RV_SRC__ = api;

  /* review.js 期望的 film 全局兼容桩（film 源不会加载本文件） */
  window.MV = { duration: 0, fps: 30, moves: [], hits: [], cuts: [] };
  window.FILM = { lyrics: [] };
  window.ENG = { ADEC: 1, AREUSE: 0, SS: 1 };
  window.SEEK = globalSeek;
  window.__READY = true;
})();
