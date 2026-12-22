/* review_modes.js — V2.3.1 E1/R3 审片台统一控制器
 *
 * 顶层只有两种视图：
 *   ① static / 服务不可用 → 零 404 的居中极简空态卡（绝不请求 film.css / engine.js）
 *   ② 所有动效与视频（film / 通用 SEEK(t) HTML / 真实 MP4 / mixed）
 *        → 100% 进入原 151KB review.js 的 #rv-left + #rv-right 完整专业工作台：
 *          film 走原动态注入（film.css + engine.js + main.js + review.js）；
 *          其余由 review_adapter.js 提供 html_seek(iframe) / video_mp4(<video>) 驱动。
 * 右侧面板顶部紧凑承载：源切换、状态芯片、? 快捷键、导出/裁切状态、主题；
 * 顶部大标题 #rv-topbar 在 ?embed=1 时完全隐藏，把高度留给舞台与时间轴。 */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var state = {
    meta: null, mode: "loading", source: "none", sourceKind: "none", selectedMediaId: "",
    project: { project_id: "", revision: 0, name: "" },
    t: 0, playing: false, fps: 30, duration: 0, frameTimes: [], frameIndex: 0,
    html: null, iframeWin: null, videoReady: false,
    notes: [], subs: [], notesDirty: false, subsDirty: false,
    rangeAnchor: null, raf: 0, lastTs: 0, requestSeq: 0, lastAcceptedSeq: 0,
    lastHostOrigin: "", theme: "dark", audioOn: true, clipJob: null, clipRunning: false,
    logLines: [], ready: false, failure: "",
  };
  var API = "review_server.py";

  function applyTheme(theme) {
    if (theme !== "light" && theme !== "dark") return;
    state.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    var label = theme === "light" ? "☾ 暗色" : "☀ 亮色";
    ["gm-theme-btn", "rv-theme-btn"].forEach(function (id) {
      var b = $(id);
      if (b) b.textContent = label;
    });
  }

  function log(msg) {
    var line = "[" + new Date().toTimeString().slice(0, 8) + "] " + msg;
    state.logLines.push(line);
    if (state.logLines.length > 200) state.logLines.shift();
    if (window.console && console.debug) console.debug("[rv-modes] " + msg);
  }

  function fmtTime(t) {
    t = Math.max(0, Number(t) || 0);
    var m = Math.floor(t / 60), s = t - m * 60;
    return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s.toFixed(2);
  }

  var embedded = new URLSearchParams(location.search).get("embed") === "1" && window.parent !== window;
  function isTrustedOrigin(origin) {
    if (!embedded || !origin || !document.referrer) return false;
    try {
      var parent = new URL(document.referrer);
      return origin === parent.origin && ["http:", "https:"].includes(parent.protocol) &&
        ["127.0.0.1", "localhost", "[::1]"].includes(parent.hostname);
    } catch (e) { return false; }
  }

  /* Ctrl+K 命令面板转发（仅信任宿主） */
  function forwardCommand(event) {
    if ((event.ctrlKey || event.metaKey) && (event.key || "").toLowerCase() === "k" &&
        isTrustedOrigin(state.lastHostOrigin)) {
      event.preventDefault();
      window.parent.postMessage({ type: "studio:command" }, state.lastHostOrigin);
    }
  }
  window.addEventListener("keydown", forwardCommand);

  function postToHost(kind, extra) {
    if (kind === "ready") { state.ready = true; state.failure = ""; }
    if (kind === "error") { state.ready = false; state.failure = extra && extra.error; }
    var payload = Object.assign({
      type: "review:" + kind, kind: kind, request_seq: state.requestSeq || null, ready: !!state.ready,
      mode: state.mode, source: state.source, theme: state.theme,
      project_id: state.project.project_id, revision: state.project.revision,
      media_id: currentMediaId(), summary: state.mode,
    }, extra || {});
    try { window.dispatchEvent(new CustomEvent("review:" + kind, { detail: payload })); } catch (e) {}
    if (isTrustedOrigin(state.lastHostOrigin)) window.parent.postMessage(payload, state.lastHostOrigin);
    return payload;
  }

  function selectedMedia() {
    if (!state.meta || !state.meta.media) return null;
    return state.meta.media.filter(function (m) { return m.media_id === state.selectedMediaId; })[0] || null;
  }

  function currentMediaId() {
    var ad = window.__RV_SRC__;
    if (ad && typeof ad.currentMediaId === "function") return ad.currentMediaId();
    if (state.source === "video") return state.selectedMediaId || "";
    if (state.source === "html" && state.meta && state.meta.html) {
      return "html:" + (state.meta.html.entry_rel || "src/index.html");
    }
    if (state.source === "film") {
      return "film:" + ((state.meta && state.meta.html && state.meta.html.entry_rel) || "src/index.html");
    }
    if (state.meta && state.meta.media && state.meta.media.length) return state.meta.media[0].media_id || "";
    return "";
  }

  function bindings() {
    return {
      project_id: state.project.project_id || "",
      media_id: currentMediaId(),
      revision: state.project.revision || 0,
      source: state.source,
    };
  }

  function apiGet(action, params) {
    var q = new URLSearchParams(params || {});
    q.set("action", action);
    return fetch(API + "?" + q.toString(), { cache: "no-store" }).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "响应不是 JSON" }; });
    });
  }
  function apiPost(action, body) {
    return fetch(API + "?action=" + encodeURIComponent(action), {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    }).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "响应不是 JSON" }; });
    });
  }
  function escapeHtml(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }

  /* ── 极简空态：服务不可用 / 纯静态项目（零 404） ── */
  function hideAllViews() {
    document.body.classList.remove("rv-generic-mode", "rv-film-mode", "rv-workbench-mode", "rv-src-html", "rv-src-video");
    ["rv-left", "rv-right", "rv-help"].forEach(function (id) {
      var el = $(id); if (el) el.hidden = true;
    });
  }

  function showModePanel(kind, title, bodyHtml, actionsHtml) {
    hideAllViews();
    var panel = $("rv-mode");
    if (!panel) return;
    panel.hidden = false;
    panel.setAttribute("data-kind", kind);
    document.body.setAttribute("data-mode", kind);
    panel.innerHTML =
      '<div class="rv-mode-card ' + (kind === "unavailable" ? "rv-mode-bad" : "rv-mode-ok") + '" role="status">' +
      '<div class="rv-mode-icon">' + (kind === "unavailable" ? "⚠" : "▤") + "</div>" +
      "<h2>" + title + "</h2><div class=\"rv-mode-body\">" + bodyHtml + "</div>" +
      '<div class="rv-mode-actions">' + (actionsHtml || "") + "</div></div>";
    var retry = panel.querySelector("[data-act=retry]");
    if (retry) retry.addEventListener("click", function () { retryMeta(); });
    var back = panel.querySelector("[data-act=gallery]");
    if (back) back.addEventListener("click", function () {
      if (window.parent && window.parent !== window) postToHost("go-gallery");
      else if (window.history.length > 1) window.history.back();
      else log("返回画廊：独立窗口无宿主，请关闭本页或切回 Studio");
    });
  }

  function showUnavailable(err) {
    state.mode = "unavailable";
    state.ready = false;
    var url = window.location.href;
    var detail = String((err && err.message) || err || "未知错误");
    showModePanel("unavailable", "审片服务不可用",
      "<p>无法读取审片服务元信息：<code>" + escapeHtml(detail) + "</code></p>" +
      '<p>实际地址：<code class="rv-mode-url">' + escapeHtml(url) + "</code></p>" +
      '<p class="rv-dim">请确认 <code>review_server.py</code> 正在运行且端口可达；页面不会在服务不可用时加载任何动效资源。</p>',
      '<button class="gm-btn gm-primary" data-act="retry" type="button">重试</button>' +
      '<button class="gm-btn" data-act="gallery" type="button">返回画廊</button>');
    log("服务不可用: " + detail);
    postToHost("error", { error: detail });
  }

  function showStatic(meta, note) {
    state.mode = "static";
    state.meta = meta || state.meta;
    state.ready = false;
    var m = meta || {};
    var entry = m.html && m.html.entry ? m.html.entry : "";
    var parts = [];
    parts.push("<p>当前项目只有平面作品：没有视频成片，也没有已验证的 SEEK(t) 动画源。</p>");
    parts.push('<p class="rv-dim">已避免向审片服务请求缺失的 film.css / engine.js 等动效资源（零 404）。</p>');
    if (note) parts.push('<p class="rv-dim">' + escapeHtml(note) + "</p>");
    if (m.project) {
      parts.push('<p class="rv-dim">项目 <code>' + escapeHtml(m.project.project_id || "") +
        "</code> · rev " + escapeHtml(String(m.project.revision || 0)) + "</p>");
    }
    var actions = "";
    if (entry) actions += '<a class="gm-btn" href="' + escapeHtml(entry) + '" target="_blank" rel="noopener">打开项目页面</a>';
    actions += '<button class="gm-btn" data-act="gallery" type="button">返回成品画廊</button>';
    actions += '<button class="gm-btn gm-primary" data-act="retry" type="button">重试</button>';
    showModePanel("static", "当前项目只有平面作品", parts.join(""), actions);
    document.body.setAttribute("data-mode", "static");
    state.project = m.project || state.project;
    postToHost("ready", { summary: "static" });
  }

  /* ── 统一专业工作台（原 review.js #rv-left + #rv-right） ── */
  function showWorkbench(mode) {
    var panel = $("rv-mode"); if (panel) panel.hidden = true;
    ["rv-left", "rv-right"].forEach(function (id) { var el = $(id); if (el) el.hidden = false; });
    var hp = $("rv-help"); if (hp) hp.hidden = true;
    document.body.classList.remove("rv-generic-mode", "rv-film-mode", "rv-src-html", "rv-src-video");
    document.body.classList.add("rv-workbench-mode");
    if (mode) document.body.setAttribute("data-mode", mode);
  }

  function loadScript(src) {
    return new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = src;
      s.onload = function () { resolve(); };
      s.onerror = function () { reject(new Error("script load failed: " + src)); };
      document.body.appendChild(s);
    });
  }

  /* film 源：原汁原味动态注入 film.css + film_scripts + review.js（DevTools 拾取/音频/多轨字幕全保留） */
  function loadFilmLegacy(meta) {
    showWorkbench("film");
    document.body.classList.add("rv-film-mode");
    state.mode = meta.mode || "animation";
    state.source = "film"; state.sourceKind = "film";
    state.html = {
      verified: true, kind: "film", entry: meta.html.entry || "",
      entry_rel: meta.html.entry_rel || "", duration: Number(meta.html.duration || 0),
      fps: Number(meta.html.fps || 60), width: Number(meta.html.width || 1920),
      height: Number(meta.html.height || 1080), sampling: meta.html.sampling || null,
    };
    if (meta.html.has_film_css) {
      var l = document.createElement("link");
      l.rel = "stylesheet"; l.href = "/src/film.css";
      document.head.appendChild(l);
    }
    var seq = (meta.html.film_scripts || []).map(function (n) { return "/src/" + n; });
    return seq.reduce(function (p, src) { return p.then(function () { return loadScript(src); }); }, Promise.resolve())
      .then(function () { return loadScript("/__rv/review.js"); })
      .then(function () {
        var mv = window.MV || {};
        state.duration = Number(mv.duration) || state.duration;
        state.fps = Number(mv.fps) || state.fps;
        refreshChips();
        log("film 旧引擎已加载（原 151KB 工作台，多轨字幕/元素拾取/对照/全屏）");
        postToHost("ready", { summary: "film" });
        return { ok: true };
      });
  }

  /* 所有非 film 动效/视频/混合：review_adapter.js（html_seek / video_mp4）+ 原 review.js */
  function loadUnified(meta) {
    showWorkbench(meta.mode || "animation");
    state.mode = meta.mode || "animation";
    state.sourceKind = "none";
    /* 独立窗口时把顶栏标题换成项目名（embed 时整条 #rv-topbar 隐藏，由 Studio 承载） */
    var titleEl = document.querySelector("#rv-topbar .rv-title");
    var subEl = document.querySelector("#rv-topbar .rv-sub");
    if (titleEl && subEl) {
      var tn = state.project.name || meta.title || "审片台";
      var txtNode = null;
      for (var ci = 0; ci < titleEl.childNodes.length; ci++) {
        if (titleEl.childNodes[ci].nodeType === 3) { txtNode = titleEl.childNodes[ci]; break; }
      }
      if (txtNode) txtNode.nodeValue = tn;
      subEl.textContent = "审片台 · 原工作台 · HTML SEEK(t) / MP4 逐帧（源与裁切在右侧）";
    }
    return loadScript("/__rv/review_adapter.js")
      .then(function () {
        var ad = window.__RV_SRC__;
        if (!ad) throw new Error("review_adapter.js 未就绪");
        return ad.prepare();
      })
      .then(function (res) {
        if (!res || !res.ok) {
          showStatic(meta, "未检测到已验证的 SEEK(t) 动画源或视频媒体");
          return { ok: false };
        }
        return loadScript("/__rv/review.js").then(function () {
          var ad = window.__RV_SRC__;
          if (ad && typeof ad.attach === "function") ad.attach();
          syncFromAdapter();
          refreshChips();
          log("统一工作台已加载 · mode=" + state.mode + " · source=" + state.source +
            " · HTML SEEK(t) / MP4 均走原 review.js");
          postToHost("ready", { summary: state.mode });
          postToHost("state", { summary: state.mode });
          return { ok: true };
        });
      });
  }

  function syncFromAdapter() {
    var ad = window.__RV_SRC__;
    if (!ad) return;
    var s = ad.state || {};
    if (s.kind === "html" || s.kind === "video") {
      state.source = s.kind;
      state.sourceKind = s.kind;
      state.selectedMediaId = s.mediaId || "";
      state.duration = Number(s.duration) || state.duration;
      state.fps = Number(s.fps) || state.fps;
      state.frameTimes = Array.isArray(s.frameTimes) ? s.frameTimes.slice() : [];
      state.html = s.html || state.html;
    }
    state.iframeWin = s.iframeWin || state.iframeWin;
    if (window.__rv && window.__rv.state) state.t = Number(window.__rv.state.t) || state.t;
  }

  function refreshChips() {
    var modeChip = $("gm-mode-chip");
    var align = $("gm-align-chip");
    var idChip = $("gm-identity-chip");
    var clipChip = $("gm-clip-state");
    var ad = window.__RV_SRC__;
    var kind = ad && ad.kind ? ad.kind() : state.source;
    var modeLabel = state.mode === "mixed" ? "混合" : (state.mode === "animation" ? "动效" :
      (state.mode === "video" ? "视频" : (state.mode === "film" ? "film" : state.mode)));
    if (modeChip) modeChip.textContent = "模式 " + modeLabel;
    if (align) {
      var m = selectedMedia();
      var hd = state.html ? Number(state.html.duration || 0) : 0;
      var text = "时间对齐 —";
      if (kind === "video" && m) {
        text = m.name + " · " + m.width + "×" + m.height + " · " + String(m.fps).replace(/\.0+$/, "") +
          "fps · " + (m.vfr ? "VFR(PTS)" : "CFR") + " · " + Number(m.duration).toFixed(3) + "s";
      } else if (kind === "html" && state.html && state.html.verified) {
        text = "HTML " + (state.html.width || 0) + "×" + (state.html.height || 0) + " · " +
          String(state.html.fps || state.fps).replace(/\.0+$/, "") + "fps · " +
          Number(state.html.duration || state.duration).toFixed(3) + "s" +
          (state.html.kind ? " · " + state.html.kind : "");
      } else if (kind === "film") {
        text = "film 引擎 · " + Number(state.duration || 0).toFixed(3) + "s";
      }
      if (state.mode === "mixed" && hd > 0 && m && m.duration > 0) {
        var d = Math.abs(hd - m.duration);
        text += " · 对照 " + (d <= 0.05 ? "对齐 ✓" : "Δ " + d.toFixed(3) + "s");
      }
      align.textContent = text;
    }
    if (idChip) {
      idChip.textContent = (state.project.project_id || "proj_?") + " · rev " +
        (state.project.revision != null ? state.project.revision : 0) + " · " + (currentMediaId() || "—");
    }
    if (clipChip && !state.clipRunning) {
      clipChip.textContent = kind === "video" ? "裁切就绪" : "裁切：仅视频源";
    }
    renderSourceSelect();
  }

  function renderSourceSelect() {
    var ad = window.__RV_SRC__;
    if (ad && typeof ad.renderSourceSelect === "function") { try { ad.renderSourceSelect(); } catch (e) {} return; }
    var sel = $("rv-source-select"), lab = $("rv-src-label");
    if (sel) sel.hidden = true;
    if (lab) {
      lab.hidden = false;
      lab.textContent = state.source === "film" ? "film 引擎" :
        (selectedMedia() ? ("视频 · " + selectedMedia().name) : "—");
    }
  }

  /* ── 工作台就绪等待 / 定位 / 逐帧 / 源切换 / 批注 / 字幕保存 ── */
  function whenWorkbenchReady(fn) {
    if (state.ready && window.__rv && typeof window.__rv.seek === "function") { fn(); return; }
    var tries = 0;
    var iv = setInterval(function () {
      if ((state.ready && window.__rv && typeof window.__rv.seek === "function") || ++tries > 400) {
        clearInterval(iv); fn();
      }
    }, 25);
  }
  function whenAdapterReady(fn) {
    if (window.__RV_SRC__) { fn(window.__RV_SRC__); return; }
    var tries = 0;
    var iv = setInterval(function () {
      if (window.__RV_SRC__ || ++tries > 400) { clearInterval(iv); fn(window.__RV_SRC__); }
    }, 25);
  }

  function seekTo(t, opts) {
    opts = opts || {};
    t = Math.max(0, Math.min(Number(state.duration) || 0, Number(t) || 0));
    return new Promise(function (resolve) {
      whenWorkbenchReady(function () {
        if (window.__rv && typeof window.__rv.seek === "function") {
          window.__rv.seek(t);
          var ad = window.__RV_SRC__;
          if (opts.exact && ad && typeof ad.seekExact === "function") {
            ad.seekExact(t).then(function () {
              if (window.__rv && window.__rv.state) {
                window.__rv.state.t = Math.min(t, Math.max(0, (state.duration || t) - 1e-4));
                state.t = window.__rv.state.t;
              }
              resolve(state.t);
            });
            return;
          }
          state.t = (window.__rv.state && Number(window.__rv.state.t)) || t;
          resolve(state.t);
        } else { state.t = t; resolve(t); }
      });
    });
  }

  function stepFrame(delta) {
    return new Promise(function (resolve) {
      whenWorkbenchReady(function () {
        var ad = window.__RV_SRC__;
        var target;
        if (ad && typeof ad.stepFrame === "function") target = ad.stepFrame(delta);
        else target = (Number(state.t) || 0) + (Number(delta) || 0) / (Number(state.fps) || 30);
        seekTo(target, { exact: true }).then(resolve);
      });
    });
  }

  function selectVideo(mediaId) {
    return new Promise(function (resolve) {
      whenAdapterReady(function (ad) {
        if (!ad || typeof ad.selectSource !== "function") { resolve(false); return; }
        ad.selectSource("video", mediaId).then(function (ok) {
          if (!ok) { resolve(false); return; }
          var m = selectedMedia();
          state.source = "video"; state.sourceKind = "video"; state.selectedMediaId = mediaId;
          if (m) {
            state.duration = Number(m.duration) || 0;
            state.fps = Number(m.fps) || state.fps;
            state.frameTimes = Array.isArray(m.frame_times) ? m.frame_times.slice() : [];
          }
          state.clipJob = null; state.clipRunning = false;
          refreshChips();
          whenWorkbenchReady(function () {
            if (window.__rv && typeof window.__rv.seek === "function") window.__rv.seek(0);
            resolve(true);
          });
        });
      });
    });
  }

  function selectHtml() {
    return new Promise(function (resolve) {
      whenAdapterReady(function (ad) {
        if (!ad || typeof ad.selectSource !== "function") { resolve(false); return; }
        var html = state.html || (state.meta && state.meta.html) || {};
        if (!html.verified) {
          if (!(state.meta && state.meta.media && state.meta.media.length)) {
            showStatic(state.meta, "HTML 源未通过运行时 SEEK(t) 校验");
          } else {
            log("HTML 源未通过 SEEK(t) 校验，保持视频源");
          }
          resolve(false); return;
        }
        ad.selectSource("html", "").then(function (ok) {
          if (!ok) { resolve(false); return; }
          state.source = "html"; state.sourceKind = "html"; state.selectedMediaId = "";
          state.duration = Number(ad.state.duration) || state.duration;
          state.fps = Number(ad.state.fps) || state.fps;
          refreshChips();
          whenWorkbenchReady(function () {
            if (window.__rv && typeof window.__rv.seek === "function") window.__rv.seek(0);
            resolve(true);
          });
        });
      });
    });
  }

  function addNote(t0, t1, text, kind) {
    var item = null;
    if (window.__rv && typeof window.__rv.addNote === "function") {
      item = window.__rv.addNote(t0, t1, text || "这里需要改", "", null, "画面");
      if (item) {
        state.notes = (state.notes || []).concat([item]);
        state.notesDirty = true;
        postToHost("state", { summary: "note-added" });
      }
      return item;
    }
    var b = bindings();
    item = {
      id: "n_" + Date.now().toString(36) + "_" + Math.floor(Math.random() * 1e4).toString(36),
      t0: Number((+t0).toFixed(3)), t1: Number((+t1).toFixed(3)),
      text: text || "这里需要改", kind: kind || "point",
      project_id: b.project_id, revision: b.revision, media_id: b.media_id, source: b.source, bindings: b,
    };
    state.notes.push(item); state.notesDirty = true;
    return item;
  }

  function saveNotes() {
    if (window.__rv && typeof window.__rv.saveNotes === "function") {
      return Promise.resolve(window.__rv.saveNotes()).then(function (r) {
        if (r && r.ok) { state.notesDirty = false; postToHost("state", { summary: "notes-saved" }); }
        return r;
      });
    }
    var b = bindings();
    return apiPost("notes", { notes: state.notes, bindings: b, project_id: b.project_id, revision: b.revision })
      .then(function (r) {
        if (r && r.ok) state.notesDirty = false;
        return r;
      });
  }

  function saveSubs() {
    if (window.__rv && typeof window.__rv.saveSubs === "function") {
      return Promise.resolve(window.__rv.saveSubs()).then(function (r) {
        if (r && r.ok) { state.subsDirty = false; postToHost("state", { summary: "subs-saved" }); }
        return r;
      });
    }
    var b = bindings();
    return apiPost("subs", { lines: state.subs || [], bindings: b, project_id: b.project_id, revision: b.revision, media_id: b.media_id });
  }

  /* ── 裁切当前视频：严格绑定当前选中 media_id，明确区分「重渲染动画」 ── */
  function setClipBound(which) {
    var v = Number((Number(state.t) || 0).toFixed(3));
    var inp = $(which === "a" ? "gm-clip-t0" : "gm-clip-t1");
    if (inp) inp.value = String(v);
  }
  function setClipStatus(txt, isHtml) {
    var st = $("gm-clip-status");
    if (st) { if (isHtml) st.innerHTML = txt; else st.textContent = txt; }
    var chip = $("gm-clip-state");
    if (chip) chip.textContent = (txt || "裁切就绪").replace(/<[^>]+>/g, "").slice(0, 46);
  }
  function trimCurrent(t0, t1) {
    var a = $("gm-clip-t0"), b = $("gm-clip-t1");
    if (a) a.value = String(Number((Number(t0) || 0).toFixed(3)));
    if (b) b.value = String(Number((Number(t1) || 0).toFixed(3)));
    return runClip();
  }
  function runClip() {
    if (state.source !== "video" || !state.selectedMediaId) {
      setClipStatus("当前源不是视频：不能裁切视频。请选择视频媒体源；HTML 动画需外置重新渲染。");
      log("裁切被拒绝：当前源=" + state.source);
      return Promise.resolve({ ok: false, error: "NOT_VIDEO_SOURCE" });
    }
    var t0 = parseFloat(($("gm-clip-t0") || {}).value), t1 = parseFloat(($("gm-clip-t1") || {}).value);
    if (!(t1 > t0) || !(t0 >= 0)) {
      setClipStatus("裁切区间无效：需 t1 > t0 ≥ 0");
      return Promise.resolve({ ok: false, error: "BAD_RANGE" });
    }
    var b = bindings();
    var m = selectedMedia();
    state.clipRunning = true;
    setClipStatus("提交裁切… media=" + state.selectedMediaId);
    return apiPost("render", {
      t0: t0, t1: t1, media_id: state.selectedMediaId,
      project_id: b.project_id, revision: b.revision, kind: "trim_current_video",
      fps: m ? m.fps : state.fps, crf: 18, preset: "veryfast",
    }).then(function (r) {
      if (!r || !r.ok) {
        state.clipRunning = false;
        setClipStatus("裁切失败：" + ((r && r.error) || "未知错误"));
        return r || { ok: false };
      }
      state.clipJob = r.id;
      log("裁切提交 media=" + r.media_id + " " + t0.toFixed(2) + "–" + t1.toFixed(2) + "s job=" + r.id);
      setClipStatus("裁切中 0% · 源 " + (r.source || "") + " · " + (r.media_id || ""));
      return pollClip(r.id);
    });
  }
  function pollClip(id) {
    return apiGet("job", { id: id }).then(function (r) {
      if (!r || !r.ok) {
        state.clipRunning = false;
        setClipStatus("查询失败：" + ((r && r.error) || ""));
        return r || { ok: false };
      }
      if (r.state === "done") {
        state.clipRunning = false;
        state.lastClip = r;
        refreshChips();
        setClipStatus('裁切完成（FFmpeg trim · 源媒体 ' + escapeHtml(r.media_id || "") +
          '）→ <a href="' + escapeHtml(r.out_url || ("/" + r.out)) + '" target="_blank" rel="noopener">' +
          escapeHtml(r.out || "") + "</a>", true);
        var chip = $("gm-clip-state");
        if (chip) chip.textContent = "裁切完成 · " + (r.media_id || "");
        log("裁切完成: " + r.out + " media=" + r.media_id);
        postToHost("state", { summary: "clip-done", clip: r });
        return r;
      }
      if (r.state === "error") {
        state.clipRunning = false;
        setClipStatus("裁切失败");
        log("裁切失败");
        postToHost("state", { summary: "clip-error" });
        return r;
      }
      setClipStatus("裁切 " + r.state + " " + Math.round(r.pct || 0) + "% · media " + (r.media_id || ""));
      return new Promise(function (resolve) { setTimeout(function () { resolve(pollClip(id)); }, 300); });
    });
  }

  /* ── 工作台通用接线（film / HTML / MP4 共用，只绑一次） ── */
  var bound = false;
  function toggleTheme() {
    applyTheme(state.theme === "dark" ? "light" : "dark");
    log("切换主题 → " + state.theme + "（未重载，播放时间/选片/字幕草稿保留）");
    postToHost("state", { summary: "theme:" + state.theme });
  }
  function bindWorkbenchEvents() {
    if (bound) return;
    bound = true;
    var on = function (id, ev, fn) { var el = $(id); if (el) el.addEventListener(ev, fn); };
    on("rv-help-mini", "click", function () { var h = $("rv-help"); if (h) h.hidden = !h.hidden; });
    on("gm-clip-set-a", "click", function () { setClipBound("a"); });
    on("gm-clip-set-b", "click", function () { setClipBound("b"); });
    on("gm-clip-run", "click", function () { runClip(); });
    on("gm-theme-btn", "click", toggleTheme);
    on("rv-theme-btn", "click", toggleTheme);
  }

  /* ── 路由与启动 ── */
  function routeMeta(meta) {
    state.meta = meta;
    state.project = meta.project || { project_id: meta.project_id || "", revision: meta.revision || 0, name: meta.title || "" };
    state.mode = meta.mode || "static";
    state.failure = "";
    state.notes = []; state.subs = [];
    if (meta.mode === "static") { showStatic(meta); return Promise.resolve(); }
    var h = meta.html || {};
    var media = Array.isArray(meta.media) ? meta.media : [];
    var hasSeek = !!(h.entry && h.seek_candidate);
    var film = meta.mode === "animation" && h.film_ui && h.seek_candidate;
    if (film) {
      return loadFilmLegacy(meta).catch(function (e) {
        log("film 引擎加载失败，回退到静态说明: " + e.message);
        showStatic(meta, "film 引擎加载失败：" + e.message);
      });
    }
    if (!hasSeek && !media.length) {
      showStatic(meta, "未检测到已验证的 SEEK(t) 动画源或视频媒体");
      return Promise.resolve();
    }
    return loadUnified(meta).catch(function (e) {
      log("统一工作台加载失败: " + e.message);
      showStatic(meta, "工作台加载失败：" + e.message);
    });
  }

  var metaGeneration = 0;
  function retryMeta() {
    var generation = ++metaGeneration;
    state.ready = false;
    state.failure = "";
    var panel = $("rv-mode");
    if (panel) panel.hidden = true;
    state.mode = "loading";
    fetch(API + "?action=meta", { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    }).then(function (meta) {
      if (generation !== metaGeneration) return;
      if (!meta || !meta.ok) throw new Error((meta && meta.error) || "meta 无效");
      var expected = new URLSearchParams(location.search).get("project");
      if (embedded && expected && expected !== meta.project_id) throw new Error("审片服务项目不匹配，请重新检测");
      return routeMeta(meta);
    }).catch(function (e) {
      if (generation === metaGeneration) showUnavailable(e);
    });
  }

  function boot() {
    var q = new URLSearchParams(window.location.search);
    var theme = q.get("theme");
    applyTheme(theme === "light" || theme === "dark" ? theme :
      (document.documentElement.getAttribute("data-theme") || "dark"));
    if (q.get("embed") === "1") document.documentElement.classList.add("rv-embed");
    bindWorkbenchEvents();
    window.addEventListener("message", function (ev) {
      var msg = ev.data;
      if (!msg || typeof msg !== "object") return;
      if (ev.source !== window.parent || !isTrustedOrigin(ev.origin)) return;
      if (msg.type !== "studio:setTheme" && msg.type !== "set_theme") return;
      var nextTheme = msg.theme || (msg.payload && msg.payload.theme);
      if (["light", "dark"].indexOf(nextTheme) < 0) return;
      var seq = msg.request_seq;
      if (!Number.isSafeInteger(seq) || seq <= state.lastAcceptedSeq) return;
      state.lastHostOrigin = ev.origin;
      state.lastAcceptedSeq = state.requestSeq = seq;
      applyTheme(nextTheme);
      if (state.failure) postToHost("error", { error: state.failure });
      else postToHost("state", { summary: "theme:" + nextTheme });
    });
    retryMeta();
  }

  window.__RV_MODES__ = {
    state: state, seekTo: seekTo, stepFrame: stepFrame,
    selectVideo: selectVideo, selectHtml: selectHtml,
    addNote: addNote, saveNotes: saveNotes, saveSubs: saveSubs,
    runClip: runClip, trimCurrent: trimCurrent,
    applyTheme: applyTheme, bindings: bindings, currentMediaId: currentMediaId,
    refreshChips: refreshChips, renderSourceSelect: renderSourceSelect, log: log,
    retryMeta: retryMeta, getMeta: function () { return state.meta; },
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
