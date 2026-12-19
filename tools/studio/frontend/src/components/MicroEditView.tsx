import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ProjectSummary, StudioInfo } from '../types';

interface Props {
  info: StudioInfo | null;
  projects: ProjectSummary[];
  onSelectProject: (proj: ProjectSummary) => Promise<void>;
  onRefreshInfo: () => Promise<void>;
  onToast: (msg: string) => void;
}

interface ScannedLayer {
  uid: string;
  tag: string;
  label: string;
  abId: string;
  zIndex: number;
  visible: boolean;
  locked: boolean;
  tx: number;
  ty: number;
  width: number;
  height: number;
  opacity: number;
  fontSize: number;
  color: string;
  text: string;
  isTextLeaf: boolean;
  domIndex: number;
}

function buildInjectedEditorScript(): string {
  return `
(function(){
  if (window.__AB_EDITOR_INSTALLED__) return;
  window.__AB_EDITOR_INSTALLED__ = true;

  var selectedUid = null;
  var editingUid = null;
  var uidMap = new Map();

  var styleEl = document.createElement('style');
  styleEl.setAttribute('data-ab-editor', '1');
  styleEl.textContent = \`
    .__ab_overlay { position: fixed; inset: 0; pointer-events: none; z-index: 2147483640; }
    .__ab_hover { position: fixed; border: 1.5px dashed rgba(79,110,247,0.75); pointer-events: none; display: none; box-sizing: border-box; }
    .__ab_sel { position: fixed; border: 2px solid #4f6ef7; background: rgba(79,110,247,0.06); pointer-events: none; display: none; box-sizing: border-box; }
    .__ab_badge { position: absolute; left: -2px; top: -24px; background: #4f6ef7; color: #fff; font: 600 11px/18px -apple-system,BlinkMacSystemFont,sans-serif; padding: 1px 7px; border-radius: 4px; white-space: nowrap; box-shadow: 0 2px 8px rgba(0,0,0,0.22); }
    .__ab_handle { position: absolute; width: 10px; height: 10px; background: #fff; border: 2px solid #4f6ef7; border-radius: 2px; pointer-events: auto; box-sizing: border-box; }
    .__ab_handle[data-h="nw"] { left: -5px; top: -5px; cursor: nwse-resize; }
    .__ab_handle[data-h="ne"] { right: -5px; top: -5px; cursor: nesw-resize; }
    .__ab_handle[data-h="sw"] { left: -5px; bottom: -5px; cursor: nesw-resize; }
    .__ab_handle[data-h="se"] { right: -5px; bottom: -5px; cursor: nwse-resize; }
    [data-ab-editing="1"] { outline: 2px solid #a855f7 !important; cursor: text !important; }
  \`;
  document.head.appendChild(styleEl);

  var overlay = document.createElement('div');
  overlay.className = '__ab_overlay';
  overlay.setAttribute('data-ab-editor', '1');
  var hoverBox = document.createElement('div');
  hoverBox.className = '__ab_hover';
  var selBox = document.createElement('div');
  selBox.className = '__ab_sel';
  var badge = document.createElement('div');
  badge.className = '__ab_badge';
  selBox.appendChild(badge);
  ['nw','ne','sw','se'].forEach(function(h){
    var hd = document.createElement('div');
    hd.className = '__ab_handle';
    hd.setAttribute('data-h', h);
    selBox.appendChild(hd);
  });
  overlay.appendChild(hoverBox);
  overlay.appendChild(selBox);
  document.body.appendChild(overlay);

  function parseTranslate(el) {
    var t = el.style.transform || '';
    var m = t.match(/translate\\(\\s*([-\\d.]+)px\\s*,\\s*([-\\d.]+)px\\s*\\)/i);
    if (m) return { tx: parseFloat(m[1]) || 0, ty: parseFloat(m[2]) || 0 };
    return { tx: 0, ty: 0 };
  }

  function setTranslate(el, tx, ty) {
    var t = el.style.transform || '';
    var clean = t.replace(/translate\\([^)]*\\)/gi, '').trim();
    var next = 'translate(' + Math.round(tx) + 'px, ' + Math.round(ty) + 'px)';
    el.style.transform = clean ? (next + ' ' + clean) : next;
  }

  function rgbToHex(rgb) {
    if (!rgb) return '#111827';
    if (rgb.startsWith('#')) return rgb;
    var m = rgb.match(/\\d+/g);
    if (!m || m.length < 3) return '#111827';
    return '#' + [0,1,2].map(function(i){ return ('0' + parseInt(m[i],10).toString(16)).slice(-2); }).join('');
  }

  function isTextLeaf(el) {
    if (!el || el.tagName === 'IMG' || el.tagName === 'SVG' || el.tagName === 'CANVAS') return false;
    var childEls = Array.from(el.children || []);
    if (childEls.length === 0 && (el.textContent || '').trim().length > 0) return true;
    return childEls.every(function(c){ return c.tagName === 'BR' || c.tagName === 'SPAN'; }) && (el.textContent || '').trim().length > 0;
  }

  function describeEl(el, idx) {
    var cs = window.getComputedStyle(el);
    var rect = el.getBoundingClientRect();
    var tr = parseTranslate(el);
    var zRaw = parseInt(cs.zIndex, 10);
    var zIndex = isNaN(zRaw) ? idx : zRaw;
    var abId = el.getAttribute('data-ab-id') || '';
    var txt = (el.textContent || '').replace(/\\s+/g, ' ').trim();
    var label = abId || (txt ? txt.slice(0, 26) : (el.id ? '#' + el.id : (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/)[0] : el.tagName.toLowerCase())));
    return {
      uid: el.getAttribute('data-ab-uid'),
      tag: el.tagName.toLowerCase(),
      label: label,
      abId: abId,
      zIndex: zIndex,
      visible: cs.display !== 'none' && cs.visibility !== 'hidden',
      locked: el.getAttribute('data-ab-locked') === '1',
      tx: Math.round(tr.tx),
      ty: Math.round(tr.ty),
      width: Math.round(rect.width),
      height: Math.round(rect.height),
      opacity: Math.round((parseFloat(cs.opacity) || 1) * 100) / 100,
      fontSize: Math.round(parseFloat(cs.fontSize) || 16),
      color: rgbToHex(cs.color),
      text: isTextLeaf(el) ? (el.innerText || '').trim() : '',
      isTextLeaf: isTextLeaf(el),
      domIndex: idx
    };
  }

  function scanLayers() {
    uidMap.clear();
    var root = document.querySelector('#canvas, .canvas, .poster, .artboard, main') || document.body;
    var candidates = [];
    var seen = new Set();

    function collect(node, depth) {
      if (!node || node.nodeType !== 1) return;
      if (node.getAttribute('data-ab-editor') === '1') return;
      var tag = node.tagName;
      if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'LINK' || tag === 'META') return;
      var rect = node.getBoundingClientRect();
      var hasAb = node.hasAttribute('data-ab-id');
      var meaningful = hasAb || tag === 'IMG' || tag === 'SVG' || tag === 'H1' || tag === 'H2' || tag === 'H3' || tag === 'P' || (depth <= 3 && rect.width >= 16 && rect.height >= 12);
      if (node !== root && node !== document.body && meaningful && !seen.has(node)) {
        seen.add(node);
        candidates.push(node);
      }
      if (tag === 'SVG' || depth >= 5) return;
      Array.from(node.children || []).forEach(function(ch){ collect(ch, depth + 1); });
    }
    collect(root, 0);

    var layers = [];
    candidates.forEach(function(el, i) {
      var uid = el.getAttribute('data-ab-uid') || ('ab_u_' + i);
      el.setAttribute('data-ab-uid', uid);
      uidMap.set(uid, el);
      layers.push(describeEl(el, i));
    });
    window.parent.postMessage({ type: 'ab:layers', layers: layers, selectedUid: selectedUid }, '*');
  }

  function updateSelBox() {
    if (!selectedUid || !uidMap.has(selectedUid)) {
      selBox.style.display = 'none';
      return;
    }
    var el = uidMap.get(selectedUid);
    var r = el.getBoundingClientRect();
    selBox.style.display = 'block';
    selBox.style.left = r.left + 'px';
    selBox.style.top = r.top + 'px';
    selBox.style.width = Math.max(8, r.width) + 'px';
    selBox.style.height = Math.max(8, r.height) + 'px';
    var tr = parseTranslate(el);
    badge.textContent = (el.getAttribute('data-ab-id') || el.tagName.toLowerCase()) + ' · ' + Math.round(r.width) + '×' + Math.round(r.height) + (tr.tx || tr.ty ? ' (' + Math.round(tr.tx) + ',' + Math.round(tr.ty) + ')' : '');
  }

  function findEditableTarget(node) {
    var cur = node;
    while (cur && cur !== document.body && cur !== document.documentElement) {
      if (cur.getAttribute && cur.getAttribute('data-ab-editor') === '1') return null;
      if (cur.getAttribute && cur.getAttribute('data-ab-uid')) return cur;
      cur = cur.parentElement;
    }
    return null;
  }

  function selectUid(uid) {
    if (editingUid && editingUid !== uid) {
      var prev = uidMap.get(editingUid);
      if (prev) {
        prev.removeAttribute('contenteditable');
        prev.removeAttribute('data-ab-editing');
      }
      editingUid = null;
    }
    selectedUid = uid || null;
    updateSelBox();
    var el = selectedUid ? uidMap.get(selectedUid) : null;
    window.parent.postMessage({
      type: 'ab:selected',
      uid: selectedUid,
      detail: el ? describeEl(el, 0) : null
    }, '*');
  }

  // Hover highlight
  document.addEventListener('mousemove', function(e) {
    if (dragState) return;
    var t = findEditableTarget(e.target);
    if (!t || t.getAttribute('data-ab-uid') === selectedUid) {
      hoverBox.style.display = 'none';
      return;
    }
    var r = t.getBoundingClientRect();
    hoverBox.style.display = 'block';
    hoverBox.style.left = r.left + 'px';
    hoverBox.style.top = r.top + 'px';
    hoverBox.style.width = r.width + 'px';
    hoverBox.style.height = r.height + 'px';
  }, true);

  // Drag & Resize state
  var dragState = null;

  document.addEventListener('mousedown', function(e) {
    if (e.button !== 0) return;
    var handle = e.target && e.target.getAttribute && e.target.getAttribute('data-h');
    if (handle && selectedUid && uidMap.has(selectedUid)) {
      var elR = uidMap.get(selectedUid);
      if (elR.getAttribute('data-ab-locked') === '1') return;
      e.preventDefault();
      e.stopPropagation();
      var rect0 = elR.getBoundingClientRect();
      var tr0 = parseTranslate(elR);
      dragState = { mode: 'resize', handle: handle, el: elR, startX: e.clientX, startY: e.clientY, w0: rect0.width, h0: rect0.height, tx0: tr0.tx, ty0: tr0.ty };
      return;
    }
    var t = findEditableTarget(e.target);
    if (!t) {
      selectUid(null);
      return;
    }
    var uid = t.getAttribute('data-ab-uid');
    if (editingUid === uid) return;
    e.preventDefault();
    selectUid(uid);
    if (t.getAttribute('data-ab-locked') === '1') return;
    var tr = parseTranslate(t);
    dragState = { mode: 'move', el: t, startX: e.clientX, startY: e.clientY, tx0: tr.tx, ty0: tr.ty, moved: false };
  }, true);

  window.addEventListener('mousemove', function(e) {
    if (!dragState) return;
    var dx = e.clientX - dragState.startX;
    var dy = e.clientY - dragState.startY;
    if (Math.abs(dx) > 1 || Math.abs(dy) > 1) dragState.moved = true;
    if (dragState.mode === 'move') {
      setTranslate(dragState.el, dragState.tx0 + dx, dragState.ty0 + dy);
    } else if (dragState.mode === 'resize') {
      var nw = dragState.w0;
      var nh = dragState.h0;
      var ntx = dragState.tx0;
      var nty = dragState.ty0;
      if (dragState.handle.includes('e')) nw = Math.max(16, dragState.w0 + dx);
      if (dragState.handle.includes('s')) nh = Math.max(16, dragState.h0 + dy);
      if (dragState.handle.includes('w')) { nw = Math.max(16, dragState.w0 - dx); ntx = dragState.tx0 + dx; }
      if (dragState.handle.includes('n')) { nh = Math.max(16, dragState.h0 - dy); nty = dragState.ty0 + dy; }
      dragState.el.style.width = Math.round(nw) + 'px';
      dragState.el.style.height = Math.round(nh) + 'px';
      setTranslate(dragState.el, ntx, nty);
    }
    updateSelBox();
  }, true);

  window.addEventListener('mouseup', function() {
    if (!dragState) return;
    var changed = dragState.moved || dragState.mode === 'resize';
    var el = dragState.el;
    dragState = null;
    if (changed) {
      window.parent.postMessage({ type: 'ab:dirty', detail: describeEl(el, 0) }, '*');
      scanLayers();
    }
  }, true);

  // Double-click inline text edit
  document.addEventListener('dblclick', function(e) {
    var t = findEditableTarget(e.target);
    if (!t || t.getAttribute('data-ab-locked') === '1') return;
    if (!isTextLeaf(t)) return;
    e.preventDefault();
    var uid = t.getAttribute('data-ab-uid');
    editingUid = uid;
    t.setAttribute('contenteditable', 'true');
    t.setAttribute('data-ab-editing', '1');
    t.focus();
    t.addEventListener('blur', function onBlur() {
      t.removeEventListener('blur', onBlur);
      t.removeAttribute('contenteditable');
      t.removeAttribute('data-ab-editing');
      editingUid = null;
      updateSelBox();
      window.parent.postMessage({ type: 'ab:dirty', detail: describeEl(t, 0) }, '*');
      scanLayers();
    });
  }, true);

  // Keyboard arrow nudge
  window.addEventListener('keydown', function(e) {
    if (editingUid) {
      if (e.key === 'Escape') {
        var ed = uidMap.get(editingUid);
        if (ed) ed.blur();
      }
      return;
    }
    if (!selectedUid || !uidMap.has(selectedUid)) return;
    var el = uidMap.get(selectedUid);
    if (el.getAttribute('data-ab-locked') === '1') return;
    var step = e.shiftKey ? 10 : 1;
    var dx = 0, dy = 0;
    if (e.key === 'ArrowLeft') dx = -step;
    else if (e.key === 'ArrowRight') dx = step;
    else if (e.key === 'ArrowUp') dy = -step;
    else if (e.key === 'ArrowDown') dy = step;
    else return;
    e.preventDefault();
    var tr = parseTranslate(el);
    setTranslate(el, tr.tx + dx, tr.ty + dy);
    updateSelBox();
    window.parent.postMessage({ type: 'ab:dirty', detail: describeEl(el, 0) }, '*');
    scanLayers();
  });

  // Commands from Studio parent
  window.addEventListener('message', function(ev) {
    var msg = ev.data;
    if (!msg || typeof msg !== 'object') return;
    if (msg.type === 'ab:rescan') {
      scanLayers();
      updateSelBox();
    } else if (msg.type === 'ab:select') {
      selectUid(msg.uid);
    } else if (msg.type === 'ab:updateProp' && msg.uid && uidMap.has(msg.uid)) {
      var el = uidMap.get(msg.uid);
      var p = msg.patch || {};
      if (p.tx !== undefined || p.ty !== undefined) {
        var cur = parseTranslate(el);
        setTranslate(el, p.tx !== undefined ? Number(p.tx) : cur.tx, p.ty !== undefined ? Number(p.ty) : cur.ty);
      }
      if (p.width !== undefined && Number(p.width) > 0) el.style.width = Math.round(Number(p.width)) + 'px';
      if (p.height !== undefined && Number(p.height) > 0) el.style.height = Math.round(Number(p.height)) + 'px';
      if (p.zIndex !== undefined) {
        var cs = window.getComputedStyle(el);
        if (cs.position === 'static') el.style.position = 'relative';
        el.style.zIndex = String(Math.round(Number(p.zIndex)));
      }
      if (p.opacity !== undefined) el.style.opacity = String(p.opacity);
      if (p.fontSize !== undefined && Number(p.fontSize) > 0) el.style.fontSize = Math.round(Number(p.fontSize)) + 'px';
      if (p.color !== undefined) el.style.color = String(p.color);
      if (p.visible !== undefined) el.style.display = p.visible ? '' : 'none';
      if (p.locked !== undefined) {
        if (p.locked) el.setAttribute('data-ab-locked', '1');
        else el.removeAttribute('data-ab-locked');
      }
      if (p.text !== undefined && isTextLeaf(el)) {
        el.innerText = String(p.text);
      }
      updateSelBox();
      window.parent.postMessage({ type: 'ab:dirty', detail: describeEl(el, 0) }, '*');
      scanLayers();
    } else if (msg.type === 'ab:reorderZ' && Array.isArray(msg.orderedUids)) {
      var total = msg.orderedUids.length;
      msg.orderedUids.forEach(function(uid, idx) {
        var el = uidMap.get(uid);
        if (!el) return;
        var cs = window.getComputedStyle(el);
        if (cs.position === 'static') el.style.position = 'relative';
        el.style.zIndex = String((total - idx) * 10);
      });
      updateSelBox();
      window.parent.postMessage({ type: 'ab:dirty' }, '*');
      scanLayers();
    } else if (msg.type === 'ab:requestSerialize') {
      var clone = document.documentElement.cloneNode(true);
      clone.querySelectorAll('[data-ab-editor="1"]').forEach(function(n){ n.remove(); });
      clone.querySelectorAll('[data-ab-uid]').forEach(function(n){
        n.removeAttribute('data-ab-uid');
        n.removeAttribute('data-ab-locked');
        n.removeAttribute('data-ab-editing');
        n.removeAttribute('contenteditable');
      });
      var html = '<!doctype html>\\n' + clone.outerHTML;
      window.parent.postMessage({ type: 'ab:serialized', html: html }, '*');
    }
  });

  setTimeout(function(){ scanLayers(); updateSelBox(); }, 120);
})();
`;
}

export const MicroEditView: React.FC<Props> = ({
  info,
  projects,
  onSelectProject,
  onRefreshInfo,
  onToast,
}) => {
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const stageWrapRef = useRef<HTMLDivElement>(null);
  const [layers, setLayers] = useState<ScannedLayer[]>([]);
  const [selectedUid, setSelectedUid] = useState<string | null>(null);
  const [layerQuery, setLayerQuery] = useState('');
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [zoom, setZoom] = useState<number>(0.6);
  const [autoFit, setAutoFit] = useState(true);
  const pendingSaveResolve = useRef<((html: string) => void) | null>(null);

  const canvasW = info?.canvas.width || 1080;
  const canvasH = info?.canvas.height || 1440;

  const computeFitZoom = useCallback(() => {
    const el = stageWrapRef.current;
    if (!el) return;
    const availW = Math.max(280, el.clientWidth - 48);
    const availH = Math.max(280, el.clientHeight - 48);
    const next = Math.min(availW / canvasW, availH / canvasH, 1);
    setZoom(Math.max(0.15, Math.round(next * 100) / 100));
  }, [canvasW, canvasH]);

  useEffect(() => {
    if (!autoFit) return;
    computeFitZoom();
    const ro = new ResizeObserver(() => computeFitZoom());
    if (stageWrapRef.current) ro.observe(stageWrapRef.current);
    return () => ro.disconnect();
  }, [autoFit, computeFitZoom]);

  useEffect(() => {
    const onMsg = (ev: MessageEvent) => {
      const msg = ev.data;
      if (!msg || typeof msg !== 'object') return;
      if (msg.type === 'ab:layers' && Array.isArray(msg.layers)) {
        setLayers(msg.layers);
        if (msg.selectedUid !== undefined) setSelectedUid(msg.selectedUid);
      } else if (msg.type === 'ab:selected') {
        setSelectedUid(msg.uid || null);
      } else if (msg.type === 'ab:dirty') {
        setDirty(true);
      } else if (msg.type === 'ab:serialized' && typeof msg.html === 'string') {
        if (pendingSaveResolve.current) {
          const fn = pendingSaveResolve.current;
          pendingSaveResolve.current = null;
          fn(msg.html);
        }
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, []);

  const injectEditor = () => {
    const doc = iframeRef.current?.contentDocument;
    if (!doc) return;
    try {
      const s = doc.createElement('script');
      s.setAttribute('data-ab-editor', '1');
      s.textContent = buildInjectedEditorScript();
      doc.body.appendChild(s);
    } catch {
      onToast('无法注入画布编辑脚本，请刷新重试');
    }
  };

  const sortedLayers = useMemo(() => {
    const q = layerQuery.trim().toLowerCase();
    return [...layers]
      .sort((a, b) => b.zIndex - a.zIndex || b.domIndex - a.domIndex)
      .filter((l) => !q || l.label.toLowerCase().includes(q) || l.tag.includes(q) || l.abId.toLowerCase().includes(q));
  }, [layers, layerQuery]);

  const selectedLayer = useMemo(
    () => layers.find((l) => l.uid === selectedUid) || null,
    [layers, selectedUid]
  );

  const postToCanvas = (payload: Record<string, unknown>) => {
    iframeRef.current?.contentWindow?.postMessage(payload, '*');
  };

  const updateProp = (uid: string, patch: Record<string, unknown>) => {
    postToCanvas({ type: 'ab:updateProp', uid, patch });
  };

  const moveLayerOrder = (uid: string, dir: 'up' | 'down' | 'top' | 'bottom') => {
    const ordered = [...layers].sort((a, b) => b.zIndex - a.zIndex || b.domIndex - a.domIndex).map((l) => l.uid);
    const idx = ordered.indexOf(uid);
    if (idx < 0) return;
    ordered.splice(idx, 1);
    if (dir === 'top') ordered.unshift(uid);
    else if (dir === 'bottom') ordered.push(uid);
    else if (dir === 'up') ordered.splice(Math.max(0, idx - 1), 0, uid);
    else ordered.splice(Math.min(ordered.length, idx + 1), 0, uid);
    postToCanvas({ type: 'ab:reorderZ', orderedUids: ordered });
  };

  const handleSave = async () => {
    if (!iframeRef.current?.contentWindow) return;
    setSaving(true);
    try {
      const fullHtml = await new Promise<string>((resolve, reject) => {
        pendingSaveResolve.current = resolve;
        postToCanvas({ type: 'ab:requestSerialize' });
        setTimeout(() => {
          if (pendingSaveResolve.current) {
            pendingSaveResolve.current = null;
            reject(new Error('画布序列化超时'));
          }
        }, 4000);
      });
      const res = await fetch('/api/patch/apply', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          full_html: fullHtml,
          if_revision: info?.revision,
          summary: 'Studio 轻编辑（位移 / 尺寸 / 文案 / 图层顺序）',
        }),
      });
      const data = await res.json();
      if (data.ok) {
        setDirty(false);
        await onRefreshInfo();
        onToast(`已保存到源码（rev ${data.revision}）`);
      } else {
        onToast(`保存失败：${data.error || '未知错误'}`);
      }
    } catch (err) {
      onToast(err instanceof Error ? err.message : '保存异常');
    } finally {
      setSaving(false);
    }
  };

  const handleUndo = async () => {
    const res = await fetch('/api/patch/undo', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ steps: 1 }),
    });
    const data = await res.json();
    if (data.ok) {
      setDirty(false);
      await onRefreshInfo();
      setReloadKey((k) => k + 1);
      onToast(`已撤销至 rev ${data.revision}`);
    } else {
      onToast(data.error || '暂无可撤销的历史记录');
    }
  };

  const handleRender = async () => {
    if (dirty) await handleSave();
    setRendering(true);
    try {
      const res = await fetch('/api/render', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ width: canvasW, height: canvasH, scale: 2 }),
      });
      const data = await res.json();
      if (data.ok) onToast('2× 高清 PNG 重渲完成，已同步至项目成品画廊');
      else onToast(`重渲失败：${data.error || '请检查 quick_render.py'}`);
    } finally {
      setRendering(false);
    }
  };

  const editableProjects = useMemo(() => projects.filter((p) => p.has_index_html), [projects]);

  return (
    <div className="micro-shell">
      <div className="micro-topbar">
        <div className="micro-topbar-left">
          <select
            className="select-input"
            value={info?.root || ''}
            onChange={async (e) => {
              const target = projects.find((p) => p.root_path === e.target.value);
              if (target) {
                await onSelectProject(target);
                setSelectedUid(null);
                setDirty(false);
                setReloadKey((k) => k + 1);
              }
            }}
          >
            {editableProjects.map((p) => (
              <option key={p.root_path} value={p.root_path}>
                {p.name}
              </option>
            ))}
            {!editableProjects.some((p) => p.root_path === info?.root) && info && (
              <option value={info.root}>{info.project_name}（无 index.html）</option>
            )}
          </select>
          <span className="micro-dim-chip">
            {canvasW} × {canvasH} · rev {info?.revision ?? 0}
          </span>
          {dirty && <span className="micro-dirty-badge">未保存更改</span>}
        </div>

        <div className="micro-zoom-group">
          <button
            className="btn btn-sm"
            onClick={() => {
              setAutoFit(false);
              setZoom((z) => Math.max(0.15, Math.round((z - 0.1) * 100) / 100));
            }}
          >
            −
          </button>
          <button
            className={`btn btn-sm ${autoFit ? 'btn-primary' : ''}`}
            onClick={() => {
              setAutoFit(true);
              computeFitZoom();
            }}
          >
            适配 ({Math.round(zoom * 100)}%)
          </button>
          <button
            className="btn btn-sm"
            onClick={() => {
              setAutoFit(false);
              setZoom(1);
            }}
          >
            100%
          </button>
          <button
            className="btn btn-sm"
            onClick={() => {
              setAutoFit(false);
              setZoom((z) => Math.min(2, Math.round((z + 0.1) * 100) / 100));
            }}
          >
            +
          </button>
        </div>

        <div className="micro-topbar-right">
          <button className="btn btn-sm" onClick={handleUndo}>
            撤销 Undo
          </button>
          <button className="btn btn-primary btn-sm" onClick={handleSave} disabled={saving || !info?.has_index_html}>
            {saving ? '保存中…' : '保存写回源码'}
          </button>
          <button className="btn btn-sm" onClick={handleRender} disabled={rendering || !info?.has_index_html}>
            {rendering ? '渲染中…' : '2× 重渲 PNG'}
          </button>
        </div>
      </div>

      {!info?.has_index_html ? (
        <div className="empty-card">
          <h3>当前项目没有可编辑的 src/index.html</h3>
          <p>请在上方下拉框切换一个包含 HTML 工程的项目，或先从成品画廊点击任意项目的「打开轻编辑」。</p>
        </div>
      ) : (
        <div className="micro-body">
          {/* Left: Layer Tree */}
          <aside className="micro-panel">
            <div className="micro-panel-head">
              <h4>图层顺序 ({layers.length})</h4>
              <button className="btn btn-xs" onClick={() => postToCanvas({ type: 'ab:rescan' })}>
                重新扫描
              </button>
            </div>
            <input
              className="micro-search"
              placeholder="筛选图层 / data-ab-id…"
              value={layerQuery}
              onChange={(e) => setLayerQuery(e.target.value)}
            />
            <div className="layer-list">
              {sortedLayers.map((layer) => (
                <div
                  key={layer.uid}
                  className={`layer-row ${selectedUid === layer.uid ? 'active' : ''} ${!layer.visible ? 'hidden-layer' : ''}`}
                  onClick={() => postToCanvas({ type: 'ab:select', uid: layer.uid })}
                >
                  <div className="layer-main">
                    <span className="layer-tag">{layer.tag}</span>
                    <span className="layer-name" title={layer.label}>
                      {layer.label}
                    </span>
                    <span className="layer-z">z:{layer.zIndex}</span>
                  </div>
                  <div className="layer-actions" onClick={(e) => e.stopPropagation()}>
                    <button title="上移一层" onClick={() => moveLayerOrder(layer.uid, 'up')}>↑</button>
                    <button title="下移一层" onClick={() => moveLayerOrder(layer.uid, 'down')}>↓</button>
                    <button title="置顶" onClick={() => moveLayerOrder(layer.uid, 'top')}>⤒</button>
                    <button
                      title={layer.visible ? '隐藏' : '显示'}
                      onClick={() => updateProp(layer.uid, { visible: !layer.visible })}
                    >
                      {layer.visible ? '👁' : '◌'}
                    </button>
                    <button
                      title={layer.locked ? '解锁' : '锁定'}
                      onClick={() => updateProp(layer.uid, { locked: !layer.locked })}
                    >
                      {layer.locked ? '🔒' : '🔓'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </aside>

          {/* Center: Scaled Artboard Viewport */}
          <div
            ref={stageWrapRef}
            className="micro-stage-wrap"
            onWheel={(e) => {
              if (e.ctrlKey) {
                e.preventDefault();
                setAutoFit(false);
                setZoom((z) => Math.min(2, Math.max(0.15, Math.round((z - e.deltaY * 0.001) * 100) / 100)));
              }
            }}
          >
            <div
              className="micro-canvas-holder"
              style={{
                width: Math.round(canvasW * zoom),
                height: Math.round(canvasH * zoom),
              }}
            >
              <iframe
                ref={iframeRef}
                key={`${info.root}_${reloadKey}`}
                className="micro-iframe"
                src={`${info.index_url}?_k=${reloadKey}`}
                title="Artboard 轻编辑画布"
                style={{
                  width: canvasW,
                  height: canvasH,
                  transform: `scale(${zoom})`,
                  transformOrigin: '0 0',
                }}
                onLoad={injectEditor}
              />
            </div>
          </div>

          {/* Right: Property Inspector */}
          <aside className="micro-panel">
            <div className="micro-panel-head">
              <h4>属性检查器</h4>
              <span className="muted-sm">双击文字可直编</span>
            </div>
            {!selectedLayer ? (
              <div className="empty-inline">
                点击画布中的任意元素或左侧图层，即可拖拽位移、拖拽四角缩放、方向键 1px/10px 微调或修改文字。
              </div>
            ) : (
              <div className="inspector-form">
                <div className="inspector-title">
                  <strong>{selectedLayer.label}</strong>
                  <span className="layer-tag">{selectedLayer.tag}</span>
                </div>

                <div className="inspector-grid2">
                  <label>
                    <span>位移 X (px)</span>
                    <input
                      type="number"
                      value={selectedLayer.tx}
                      onChange={(e) => updateProp(selectedLayer.uid, { tx: Number(e.target.value) })}
                    />
                  </label>
                  <label>
                    <span>位移 Y (px)</span>
                    <input
                      type="number"
                      value={selectedLayer.ty}
                      onChange={(e) => updateProp(selectedLayer.uid, { ty: Number(e.target.value) })}
                    />
                  </label>
                  <label>
                    <span>宽 W (px)</span>
                    <input
                      type="number"
                      value={selectedLayer.width}
                      onChange={(e) => updateProp(selectedLayer.uid, { width: Number(e.target.value) })}
                    />
                  </label>
                  <label>
                    <span>高 H (px)</span>
                    <input
                      type="number"
                      value={selectedLayer.height}
                      onChange={(e) => updateProp(selectedLayer.uid, { height: Number(e.target.value) })}
                    />
                  </label>
                  <label>
                    <span>图层 z-index</span>
                    <input
                      type="number"
                      value={selectedLayer.zIndex}
                      onChange={(e) => updateProp(selectedLayer.uid, { zIndex: Number(e.target.value) })}
                    />
                  </label>
                  <label>
                    <span>不透明度</span>
                    <input
                      type="number"
                      min={0}
                      max={1}
                      step={0.05}
                      value={selectedLayer.opacity}
                      onChange={(e) => updateProp(selectedLayer.uid, { opacity: Number(e.target.value) })}
                    />
                  </label>
                </div>

                {selectedLayer.isTextLeaf && (
                  <>
                    <div className="inspector-grid2">
                      <label>
                        <span>字号 (px)</span>
                        <input
                          type="number"
                          min={8}
                          max={300}
                          value={selectedLayer.fontSize}
                          onChange={(e) => updateProp(selectedLayer.uid, { fontSize: Number(e.target.value) })}
                        />
                      </label>
                      <label>
                        <span>文字颜色</span>
                        <input
                          type="color"
                          value={selectedLayer.color}
                          onChange={(e) => updateProp(selectedLayer.uid, { color: e.target.value })}
                        />
                      </label>
                    </div>
                    <label className="inspector-full">
                      <span>文案内容</span>
                      <textarea
                        rows={4}
                        value={selectedLayer.text}
                        onChange={(e) => updateProp(selectedLayer.uid, { text: e.target.value })}
                      />
                    </label>
                  </>
                )}

                <div className="inspector-actions">
                  <button className="btn btn-sm" onClick={() => moveLayerOrder(selectedLayer.uid, 'top')}>
                    置于顶层
                  </button>
                  <button className="btn btn-sm" onClick={() => moveLayerOrder(selectedLayer.uid, 'bottom')}>
                    置于底层
                  </button>
                </div>
              </div>
            )}
          </aside>
        </div>
      )}
    </div>
  );
};
