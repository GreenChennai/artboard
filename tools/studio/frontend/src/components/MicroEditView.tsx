import React, { useEffect, useRef, useState } from 'react';
import Moveable from 'moveable';
import {
  Check,
  EyeOff,
  MousePointerClick,
  RefreshCw,
  RotateCcw,
  Save,
  Sparkles,
  Undo2,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { api } from '../api';
import type { AgentEvent, StudioInfo } from '../types';

interface Props {
  info: StudioInfo | null;
  latestEvent: AgentEvent | null;
  onRefreshInfo: () => Promise<void>;
  onRefreshGallery: () => Promise<void>;
  onNotify: (msg: string) => void;
}

interface SelectedProps {
  tag: string;
  abId: string;
  text: string;
  fontSize: string;
  color: string;
  opacity: string;
}

function rgbToHex(rgb: string): string {
  const m = rgb.match(/\d+/g);
  if (!m || m.length < 3) return '#111318';
  return (
    '#' +
    m
      .slice(0, 3)
      .map((n) => Number(n).toString(16).padStart(2, '0'))
      .join('')
  );
}

export const MicroEditView: React.FC<Props> = ({
  info,
  latestEvent,
  onRefreshInfo,
  onRefreshGallery,
  onNotify,
}) => {
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const moveableRef = useRef<Moveable | null>(null);
  const selectedElRef = useRef<HTMLElement | null>(null);

  const [editEnabled, setEditEnabled] = useState(true);
  const [zoom, setZoom] = useState(0.55);
  const [iframeKey, setIframeKey] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sel, setSel] = useState<SelectedProps | null>(null);

  const width = info?.canvas.width || 1080;
  const height = info?.canvas.height || 1440;

  const cleanupMoveable = () => {
    if (moveableRef.current) {
      moveableRef.current.destroy();
      moveableRef.current = null;
    }
    if (selectedElRef.current) {
      selectedElRef.current.contentEditable = 'false';
      selectedElRef.current = null;
    }
    setSel(null);
  };

  const attachMoveable = (doc: Document, el: HTMLElement) => {
    cleanupMoveable();
    selectedElRef.current = el;
    const cs = doc.defaultView?.getComputedStyle(el);
    setSel({
      tag: el.tagName.toLowerCase(),
      abId: el.getAttribute('data-ab-id') || '',
      text: el.childElementCount === 0 ? el.textContent || '' : '',
      fontSize: cs ? cs.fontSize : '16px',
      color: cs ? rgbToHex(cs.color) : '#111318',
      opacity: cs ? cs.opacity : '1',
    });

    const siblings = Array.from(doc.body.querySelectorAll<HTMLElement>('*')).filter(
      (n) => n !== el && n.offsetWidth > 0 && n.offsetHeight > 0 && !n.className.toString().includes('moveable'),
    );

    const mv = new Moveable(doc.body, {
      target: el,
      draggable: true,
      resizable: true,
      snappable: true,
      snapDirections: { top: true, left: true, bottom: true, right: true, center: true, middle: true },
      elementGuidelines: siblings.slice(0, 40),
      origin: false,
      edge: false,
      throttleDrag: 0,
      throttleResize: 0,
    });

    mv.on('drag', ({ target, transform }) => {
      (target as HTMLElement).style.transform = transform;
      setDirty(true);
    });

    mv.on('resize', ({ target, width: w, height: h, drag }) => {
      const t = target as HTMLElement;
      t.style.width = `${Math.round(w)}px`;
      t.style.height = `${Math.round(h)}px`;
      t.style.transform = drag.transform;
      setDirty(true);
    });

    moveableRef.current = mv;
  };

  const bindIframeHandlers = () => {
    const iframe = iframeRef.current;
    const doc = iframe?.contentDocument;
    if (!doc || !doc.body) return;

    // Inject subtle highlight style for Agent SSE pulses & clean moveable styling
    if (!doc.getElementById('__ab_studio_style')) {
      const st = doc.createElement('style');
      st.id = '__ab_studio_style';
      st.textContent = `
        .moveable-line { background: #7b61ff !important; }
        .moveable-control { border-color: #7b61ff !important; background: #fff !important; }
        @keyframes abPulse { 0%{box-shadow:0 0 0 0 rgba(155,114,203,.7)} 70%{box-shadow:0 0 0 14px rgba(155,114,203,0)} 100%{box-shadow:0 0 0 0 rgba(155,114,203,0)} }
        .__ab_pulse { outline: 2px solid #9b72cb !important; animation: abPulse 1.2s ease-out 2; }
      `;
      doc.head.appendChild(st);
    }

    const onClick = (e: MouseEvent) => {
      if (!editEnabled) return;
      const target = e.target as HTMLElement | null;
      if (!target || target === doc.body || target === doc.documentElement) {
        cleanupMoveable();
        return;
      }
      if (target.closest('.moveable-control-box')) return;
      e.preventDefault();
      e.stopPropagation();
      attachMoveable(doc, target);
    };

    const onDblClick = (e: MouseEvent) => {
      if (!editEnabled) return;
      const target = e.target as HTMLElement | null;
      if (!target || target.childElementCount > 0) return;
      e.preventDefault();
      e.stopPropagation();
      target.contentEditable = 'true';
      target.focus();
      const onInput = () => {
        setDirty(true);
        setSel((prev) => (prev ? { ...prev, text: target.textContent || '' } : prev));
      };
      target.addEventListener('input', onInput, { once: false });
    };

    doc.body.addEventListener('click', onClick, true);
    doc.body.addEventListener('dblclick', onDblClick, true);
  };

  useEffect(() => {
    if (!editEnabled) cleanupMoveable();
  }, [editEnabled]);

  // Pulse-highlight [data-ab-id] when SSE event arrives from Agent
  useEffect(() => {
    if (!latestEvent?.target_id) return;
    const doc = iframeRef.current?.contentDocument;
    if (!doc) return;
    const el = doc.querySelector<HTMLElement>(`[data-ab-id="${latestEvent.target_id}"]`);
    if (el) {
      el.classList.remove('__ab_pulse');
      void el.offsetWidth;
      el.classList.add('__ab_pulse');
    }
  }, [latestEvent]);

  const updateSelectedProp = (patch: Partial<SelectedProps>) => {
    const el = selectedElRef.current;
    if (!el || !sel) return;
    const next = { ...sel, ...patch };
    setSel(next);
    if (patch.text !== undefined && el.childElementCount === 0) {
      el.textContent = patch.text;
    }
    if (patch.fontSize !== undefined) el.style.fontSize = patch.fontSize;
    if (patch.color !== undefined) el.style.color = patch.color;
    if (patch.opacity !== undefined) el.style.opacity = patch.opacity;
    moveableRef.current?.updateRect();
    setDirty(true);
  };

  const hideSelected = () => {
    const el = selectedElRef.current;
    if (!el) return;
    el.style.display = 'none';
    cleanupMoveable();
    setDirty(true);
  };

  const saveToSource = async (alsoRender = false) => {
    const doc = iframeRef.current?.contentDocument;
    if (!doc) return;
    setBusy(true);
    try {
      cleanupMoveable();
      // Remove studio-injected helper style & moveable DOM before serializing
      const clone = doc.documentElement.cloneNode(true) as HTMLElement;
      clone.querySelector('#__ab_studio_style')?.remove();
      clone.querySelectorAll('.moveable-control-box').forEach((n) => n.remove());
      clone.querySelectorAll('[contenteditable]').forEach((n) => n.removeAttribute('contenteditable'));
      const fullHtml = '<!doctype html>\n' + clone.outerHTML;

      const res = await api.applyPatch({
        full_html: fullHtml,
        if_revision: info?.revision,
        summary: 'Artboard Studio 画布轻编辑微调',
      });
      if (!res.ok) {
        onNotify(`保存失败：${res.error || '请刷新重试'}`);
        return;
      }
      setDirty(false);
      await onRefreshInfo();
      onNotify(`已写回源码（Revision #${res.revision}）`);

      if (alsoRender) {
        onNotify('正在 2× 高清重渲 PNG...');
        const r = await api.renderPng({ width, height, scale: 2 });
        if (r.ok) {
          await onRefreshGallery();
          onNotify(`重渲完成（溢出告警：${r.overflow_count ?? 0}）`);
        } else {
          onNotify(`重渲失败：${r.error || '请检查 quick_render.py'}`);
        }
      }
    } finally {
      setBusy(false);
    }
  };

  const handleUndo = async () => {
    setBusy(true);
    try {
      const res = await api.undoPatch(1);
      if (res.ok) {
        cleanupMoveable();
        setDirty(false);
        setIframeKey((k) => k + 1);
        await onRefreshInfo();
        onNotify(`已回滚至 Revision #${res.revision}`);
      } else {
        onNotify(res.error || '没有可撤销的历史记录');
      }
    } finally {
      setBusy(false);
    }
  };

  const handleAgentDecision = async (action: 'keep' | 'undo') => {
    setBusy(true);
    try {
      const res = await api.agentAction(action, 1);
      if (action === 'undo' && res.ok) {
        setIframeKey((k) => k + 1);
        await onRefreshInfo();
        onNotify('已一键回滚 Agent 修改');
      } else if (action === 'keep') {
        onNotify('已保留当前 Agent 修改');
      }
    } finally {
      setBusy(false);
    }
  };

  if (!info?.has_index_html) {
    return (
      <div className="empty-state" style={{ margin: 'auto' }}>
        <Sparkles size={28} style={{ opacity: 0.45, marginBottom: 10 }} />
        <div style={{ fontWeight: 500, fontSize: 15 }}>当前项目目录未发现 <code>src/index.html</code></div>
        <div style={{ fontSize: 12.5, marginTop: 8 }}>
          使用 <code>--root &lt;项目路径&gt;</code> 启动 Studio，即可在此拖拽挪移元素、双击改文案并一键写回源码。
        </div>
      </div>
    );
  }

  return (
    <div className="edit-layout">
      <div className="edit-stage">
        <div className="edit-toolbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <button
              className={`btn btn-sm ${editEnabled ? 'btn-primary' : ''}`}
              onClick={() => setEditEnabled((v) => !v)}
            >
              <MousePointerClick size={14} />
              {editEnabled ? '微调模式已开启' : '纯预览模式'}
            </button>
            <button className="btn btn-sm" onClick={() => setZoom((z) => Math.max(0.25, +(z - 0.1).toFixed(2)))}>
              <ZoomOut size={14} />
            </button>
            <span style={{ fontSize: 12, fontFamily: 'var(--font-mono)', minWidth: 44, textAlign: 'center' }}>
              {Math.round(zoom * 100)}%
            </span>
            <button className="btn btn-sm" onClick={() => setZoom((z) => Math.min(1.5, +(z + 0.1).toFixed(2)))}>
              <ZoomIn size={14} />
            </button>
            <span style={{ fontSize: 12, color: 'var(--ink-muted)', fontFamily: 'var(--font-mono)', marginLeft: 6 }}>
              {width}×{height} · Rev #{info.revision}
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <button className="btn btn-sm" disabled={busy} onClick={handleUndo} title="确定性回滚上一版本">
              <Undo2 size={14} />
              撤销
            </button>
            <button
              className="btn btn-sm"
              disabled={busy}
              onClick={() => {
                cleanupMoveable();
                setDirty(false);
                setIframeKey((k) => k + 1);
              }}
            >
              <RotateCcw size={14} />
              重载
            </button>
            <button className="btn btn-sm" disabled={busy || !dirty} onClick={() => saveToSource(false)}>
              <Save size={14} />
              仅写回源码
            </button>
            <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => saveToSource(true)}>
              <RefreshCw size={14} />
              保存并 2× 重渲
            </button>
          </div>
        </div>

        <div className="edit-viewport">
          <div
            className="artboard-frame-wrap"
            style={{
              width: width * zoom,
              height: height * zoom,
            }}
          >
            <iframe
              key={iframeKey}
              ref={iframeRef}
              className="artboard-iframe"
              src={`${info.index_url}?t=${iframeKey}`}
              title="Artboard Canvas"
              onLoad={bindIframeHandlers}
              style={{
                width,
                height,
                transform: `scale(${zoom})`,
                transformOrigin: 'top left',
              }}
            />
          </div>
        </div>
      </div>

      <aside className="side-rail">
        {latestEvent && (
          <div className="live-banner">
            <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 4 }}>
              Agent 实时修订 · {latestEvent.target_id || latestEvent.type}
            </div>
            <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginBottom: 10 }}>
              {latestEvent.summary || '画布已更新'}
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn btn-sm" onClick={() => handleAgentDecision('keep')}>
                <Check size={13} />
                Keep
              </button>
              <button className="btn btn-sm" onClick={() => handleAgentDecision('undo')}>
                <Undo2 size={13} />
                Undo
              </button>
            </div>
          </div>
        )}

        <div className="rail-section">
          <div className="rail-title">
            <span>元素微调</span>
            {sel && <span style={{ fontFamily: 'var(--font-mono)' }}>&lt;{sel.tag}&gt;</span>}
          </div>

          {!sel ? (
            <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', lineHeight: 1.7 }}>
              点击画布上任意元素即可拖拽挪位、缩放与磁吸对齐；双击纯文本可直接行内改文案。
            </div>
          ) : (
            <>
              {sel.abId && (
                <div className="field-row">
                  <span className="field-label">语义锚点</span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: 12 }}>{sel.abId}</span>
                </div>
              )}
              {selectedElRef.current?.childElementCount === 0 && (
                <div style={{ marginBottom: 12 }}>
                  <div className="field-label" style={{ marginBottom: 5 }}>文案内容</div>
                  <textarea
                    className="field-textarea"
                    style={{ minHeight: 60 }}
                    value={sel.text}
                    onChange={(e) => updateSelectedProp({ text: e.target.value })}
                  />
                </div>
              )}
              <div className="field-row">
                <span className="field-label">字号</span>
                <input
                  className="field-input"
                  value={sel.fontSize}
                  onChange={(e) => updateSelectedProp({ fontSize: e.target.value })}
                />
              </div>
              <div className="field-row">
                <span className="field-label">颜色</span>
                <input
                  type="color"
                  value={sel.color}
                  onChange={(e) => updateSelectedProp({ color: e.target.value })}
                  style={{ width: 42, height: 28, border: 'none', background: 'none', cursor: 'pointer' }}
                />
              </div>
              <div className="field-row">
                <span className="field-label">不透明度</span>
                <input
                  className="field-input"
                  value={sel.opacity}
                  onChange={(e) => updateSelectedProp({ opacity: e.target.value })}
                />
              </div>
              <button className="btn btn-sm" style={{ width: '100%', marginTop: 6 }} onClick={hideSelected}>
                <EyeOff size={13} />
                隐藏此元素
              </button>
            </>
          )}
        </div>

        <div className="rail-section">
          <div className="rail-title">快捷提示</div>
          <div style={{ fontSize: 12, color: 'var(--ink-muted)', lineHeight: 1.7 }}>
            · 拖动自动吸附相邻元素边缘与中线<br />
            · 每次写回自动生成 checkpoint，随时一键撤销<br />
            · 动效逐帧审片仍兼容 <code>tools/review-station/</code>
          </div>
        </div>
      </aside>
    </div>
  );
};
