/* Artboard Studio 桌面端前端 — 单卡片服务控制与运行监控（剪贴板对接后台静默工作） */
(function () {
  'use strict';

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const LS_THEME = 'artboard.tray.theme';

  function toast(msg, kind) {
    kind = kind || 'info';
    const box = $('#toasts');
    if (!box) return;
    const sym = kind === 'ok' ? '✓' : kind === 'err' ? '×' : '·';
    const n = document.createElement('div');
    n.className = 'toast ' + kind;
    const s = document.createElement('span');
    s.className = 't-sym';
    s.textContent = sym;
    const t = document.createElement('span');
    t.textContent = String(msg == null ? '' : msg);
    n.append(s, t);
    box.append(n);
    while (box.children.length > 3) box.firstElementChild.remove();
    setTimeout(() => { n.classList.add('out'); setTimeout(() => n.remove(), 220); }, kind === 'err' ? 5000 : 2800);
  }

  async function api(path, opts) {
    opts = opts || {};
    const init = { method: opts.method || 'GET', headers: {}, cache: 'no-store' };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    const res = await fetch(path, init);
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) {}
    if (!res.ok) {
      throw new Error((data && (data.error || data.message)) || ('HTTP ' + res.status));
    }
    return data;
  }

  function applyTheme(t, persist) {
    const v = (t === 'light' || t === 'dark') ? t : 'system';
    const root = document.documentElement;
    if (v === 'system') root.removeAttribute('data-theme');
    else root.dataset.theme = v;
    if (persist !== false) {
      try { localStorage.setItem(LS_THEME, v); } catch (e) {}
    }
    $$('#theme-toggle button').forEach(b => b.classList.toggle('on', b.dataset.themeVal === v));
  }

  function setPill(el, txtEl, cls, sym, txt) {
    if (!el || !txtEl) return;
    el.className = 'status ' + cls;
    const symEl = el.querySelector('.sym');
    if (symEl) symEl.textContent = sym;
    txtEl.textContent = txt;
  }

  function renderState(st) {
    if (!st) return;

    const verEl = $('#brand-ver');
    if (verEl && st.version) verEl.textContent = 'v' + st.version;

    // Studio 服务状态与按钮启用态
    const mode = st.studio_mode || 'idle';
    const btnStart = $('#btn-start');
    const btnStop = $('#btn-stop');
    const btnRestart = $('#btn-restart');

    if (st.studio_online) {
      const tag = st.studio_owned ? '运行中（自有）' : '运行中（外部实例）';
      setPill($('#studio-pill'), $('#studio-pill-txt'), 'ok', '●', tag);
      if (btnStart) btnStart.disabled = true;
      if (btnStop) btnStop.disabled = !st.studio_owned;
      if (btnRestart) btnRestart.disabled = false;
    } else if (mode === 'starting') {
      setPill($('#studio-pill'), $('#studio-pill-txt'), 'accent', '◌', '正在启动…');
      if (btnStart) btnStart.disabled = true;
      if (btnStop) btnStop.disabled = true;
      if (btnRestart) btnRestart.disabled = true;
    } else if (mode === 'failed') {
      setPill($('#studio-pill'), $('#studio-pill-txt'), 'err', '×', '启动失败');
      if (btnStart) btnStart.disabled = false;
      if (btnStop) btnStop.disabled = true;
      if (btnRestart) btnRestart.disabled = false;
    } else {
      setPill($('#studio-pill'), $('#studio-pill-txt'), 'muted', '·', '已停止');
      if (btnStart) btnStart.disabled = false;
      if (btnStop) btnStop.disabled = true;
      if (btnRestart) btnRestart.disabled = false;
    }

    const portBadge = $('#studio-port-badge');
    if (portBadge) {
      portBadge.textContent = st.studio_port ? ('127.0.0.1:' + st.studio_port) : '未监听';
    }
    const wsPath = $('#studio-ws-path');
    if (wsPath) {
      wsPath.textContent = st.studio_error
        ? ('错误：' + st.studio_error)
        : ('工作区：' + (st.workspace_path || '—'));
      wsPath.title = st.workspace_path || '';
    }

    // 实时监控键值
    const kv = $('#diag-kv');
    if (kv) {
      const items = [
        ['版本 / 协议', (st.version || '—') + ' · ' + (st.tray_protocol || 'tray-v2'), false],
        ['Studio 状态', (st.studio_online ? '在线' : '离线') + ' (' + mode + ')', false],
        ['Studio 地址', (st.studio_url || '—') + (st.studio_pid ? (' · PID ' + st.studio_pid) : ''), true],
        ['托盘端口 / PID', '127.0.0.1:' + (st.tray_port || '—') + ' · ' + (st.pid || '—'), true],
      ];
      kv.textContent = '';
      for (const [k, v, full] of items) {
        const box = document.createElement('div');
        box.className = full ? 'kv-item full' : 'kv-item';
        const dk = document.createElement('div');
        dk.className = 'kv-k';
        dk.textContent = k;
        const dv = document.createElement('div');
        dv.className = 'kv-v mono';
        dv.title = String(v);
        dv.textContent = String(v);
        box.append(dk, dv);
        kv.append(box);
      }
    }

    const errs = Array.isArray(st.recent_errors) ? st.recent_errors : [];
    const errBox = $('#diag-errors');
    if (errBox) {
      errBox.textContent = errs.length ? errs.join('\n') : '暂无错误记录（所有服务正常）';
    }
    const logCount = $('#log-count');
    if (logCount) {
      logCount.textContent = errs.length ? (errs.length + ' 条记录') : '正常';
      logCount.className = errs.length ? 'log-badge warn' : 'log-badge';
    }
    scheduleResize();
  }

  let lastSentHeight = 0;
  let resizeTimer = null;
  function syncWindowHeight() {
    const header = $('.titlebar');
    const main = $('.main');
    if (!header || !main) return;
    const h = Math.ceil(header.offsetHeight + main.scrollHeight + 4);
    const clamped = Math.max(300, Math.min(820, h));
    if (Math.abs(clamped - lastSentHeight) < 2) return;
    lastSentHeight = clamped;
    api('/api/ui/resize', { method: 'POST', body: { height: clamped } }).catch(() => {});
  }
  function scheduleResize() {
    if (resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { requestAnimationFrame(syncWindowHeight); }, 30);
  }

  async function refreshState() {
    try {
      const st = await api('/api/ui/state');
      renderState(st);
    } catch (e) {
      // 忽略瞬时轮询抖动
    }
  }

  window.__artboardRefresh = refreshState;

  function wireWindowControls() {
    const winRuntime = import('/wails/runtime.js').catch(() => null);
    const cap = $('#wincap');
    if (cap) {
      cap.addEventListener('click', e => {
        const b = e.target && e.target.closest ? e.target.closest('button[data-cap]') : null;
        if (!b) return;
        if (b.dataset.cap === 'min') {
          winRuntime.then(w => { if (w && w.Window) w.Window.Minimise(); }).catch(() => {});
        } else if (b.dataset.cap === 'close') {
          api('/api/ui/hide', { method: 'POST' }).catch(() => {});
        }
      });
    }
  }

  function wireButtons() {
    $$('#theme-toggle button').forEach(btn => {
      btn.addEventListener('click', () => applyTheme(btn.dataset.themeVal, true));
    });

    const logDetails = $('#log-details');
    if (logDetails) {
      logDetails.addEventListener('toggle', () => scheduleResize());
    }

    $('#btn-open-studio').addEventListener('click', () => {
      api('/api/ui/open-studio', { method: 'POST' })
        .then(() => toast('已在浏览器中打开 Artboard Studio', 'ok'))
        .catch(e => toast('打开失败：' + e.message, 'err'));
    });

    $('#btn-open-ws').addEventListener('click', () => {
      api('/api/ui/open-workspace', { method: 'POST' })
        .catch(e => toast('打开工作区失败：' + e.message, 'err'));
    });

    $('#btn-start').addEventListener('click', () => {
      toast('正在启动 Studio 服务…', 'info');
      api('/api/ui/start', { method: 'POST' })
        .then(() => { toast('Studio 服务已启动', 'ok'); refreshState(); })
        .catch(e => { toast('启动失败：' + e.message, 'err'); refreshState(); });
    });

    $('#btn-stop').addEventListener('click', () => {
      toast('正在停止 Studio 服务…', 'info');
      api('/api/ui/stop', { method: 'POST' })
        .then(() => { toast('Studio 服务已停止', 'ok'); refreshState(); })
        .catch(e => { toast('停止失败：' + e.message, 'err'); refreshState(); });
    });

    $('#btn-restart').addEventListener('click', () => {
      toast('正在重启 Studio 服务…', 'info');
      api('/api/ui/restart', { method: 'POST' })
        .then(() => { toast('Studio 服务已重启', 'ok'); refreshState(); })
        .catch(e => { toast('重启失败：' + e.message, 'err'); refreshState(); });
    });

    $('#btn-hide').addEventListener('click', () => {
      api('/api/ui/hide', { method: 'POST' }).catch(() => {});
    });

    $('#btn-refresh-diag').addEventListener('click', () => {
      refreshState().then(() => toast('已刷新监控信息', 'ok'));
    });

    $('#btn-quit-app').addEventListener('click', () => {
      api('/api/ui/quit', { method: 'POST' }).catch(() => {});
    });
  }

  applyTheme((function () { try { return localStorage.getItem(LS_THEME); } catch (e) { return 'system'; } })(), false);
  wireWindowControls();
  wireButtons();
  refreshState();
  setInterval(refreshState, 2000);
})();
