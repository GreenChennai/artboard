import React, { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react';
import {
  ExternalLink, FileUp, Hand, ImageDown, Minus, Plus, RotateCcw,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import type { Notify, WeChatArticle } from '../types';
import { buildWeChatPreviewHtml, SAMPLE_WECHAT_HTML, sanitizeForWeChat } from '../lib/wechat';

interface Props {
  onToast: Notify;
  onActiveWorkChange: (name: string) => void;
}

export interface WeChatHandle {
  copy: () => Promise<void>;
}

const WECHAT_EDITOR_URL = 'https://mp.weixin.qq.com/';

function clampZoom(v: number): number {
  return Math.max(0.4, Math.min(2.0, Math.round(v * 100) / 100));
}

export const WeChatOABridgeView = forwardRef<WeChatHandle, Props>(({ onToast, onActiveWorkChange }, ref) => {
  const [articles, setArticles] = useState<WeChatArticle[]>([]);
  const [activeId, setActiveId] = useState('');
  const [customHtml, setCustomHtml] = useState('');
  const [customMode, setCustomMode] = useState(false);
  const [customWarnings, setCustomWarnings] = useState<string[]>([]);
  const [viewportWidth, setViewportWidth] = useState(375);
  const [copying, setCopying] = useState(false);
  const [includeAll, setIncludeAll] = useState(false);
  const [exportingLong, setExportingLong] = useState(false);

  // Zoom & Pan state for preview stage
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [panMode, setPanMode] = useState(false);
  const [spaceHeld, setSpaceHeld] = useState(false);
  const [panning, setPanning] = useState(false);
  const panOriginRef = useRef<{ x: number; y: number; px: number; py: number } | null>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.getWeChatArticles(includeAll).then((data) => {
      if (!data.ok) return;
      const list = data.articles || [];
      setArticles(list);
      setActiveId((prev) => (list.some((a) => a.id === prev) ? prev : (list[0]?.id || '')));
    }).catch((err) => onToast(errorMessage(err, '读取公众号图文列表失败'), 'danger'));
  }, [onToast, includeAll]);

  // Spacebar temporary hand pan
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.code === 'Space' && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        setSpaceHeld(true);
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.code === 'Space') setSpaceHeld(false);
    };
    const onBlur = () => setSpaceHeld(false);
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    window.addEventListener('blur', onBlur);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
      window.removeEventListener('blur', onBlur);
    };
  }, []);

  // Ctrl + Wheel zoom on stage
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.1 : 1 / 1.1;
      setZoom((z) => clampZoom(z * factor));
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  const resetView = useCallback(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, []);

  const beginPan = (e: React.PointerEvent<HTMLElement>) => {
    panOriginRef.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
    setPanning(true);
    try { e.currentTarget.setPointerCapture(e.pointerId); } catch { /* ignore */ }
    e.preventDefault();
  };

  const movePan = (e: React.PointerEvent<HTMLElement>) => {
    const origin = panOriginRef.current;
    if (!origin) return;
    setPan({
      x: origin.px + (e.clientX - origin.x),
      y: origin.py + (e.clientY - origin.y),
    });
  };

  const endPan = (e: React.PointerEvent<HTMLElement>) => {
    if (!panOriginRef.current) return;
    panOriginRef.current = null;
    setPanning(false);
    try { e.currentTarget.releasePointerCapture(e.pointerId); } catch { /* ignore */ }
  };

  const active = useMemo(() => articles.find((a) => a.id === activeId) || articles[0] || null, [articles, activeId]);
  const currentHtml = customMode ? (customHtml || SAMPLE_WECHAT_HTML) : (active?.html || SAMPLE_WECHAT_HTML);
  const currentBaseUrl = customMode ? '' : (active?.base_url || '');
  const currentWarnings = customMode ? customWarnings : (active?.warnings || []);

  const previewSrcDoc = useMemo(() => {
    const cleanBody = sanitizeForWeChat(currentHtml);
    return buildWeChatPreviewHtml(cleanBody, currentBaseUrl);
  }, [currentHtml, currentBaseUrl]);

  useEffect(() => {
    const title = customMode ? '自定义公众号图文' : (active?.title || '公众号排版示例');
    onActiveWorkChange(title);
  }, [customMode, active?.title, onActiveWorkChange]);

  const inspectCustom = async (html: string) => {
    setCustomHtml(html);
    setCustomMode(true);
    try {
      const data = await api.inspectWeChatHtml(html);
      if (data.ok) setCustomWarnings(data.warnings || []);
    } catch {
      // ignore
    }
  };

  const handleImportFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      inspectCustom(String(reader.result || '')).catch(() => {});
      onToast(`已导入本地图文：${file.name}`, 'success');
    };
    reader.readAsText(file, 'utf-8');
    e.target.value = '';
  };

  const copy = async () => {
    if (copying) return;
    setCopying(true);
    try {
      const cleanHtml = sanitizeForWeChat(currentHtml);
      const tmp = document.createElement('div');
      tmp.innerHTML = cleanHtml;
      const plainText = tmp.textContent || '';
      let copied = false;
      if (navigator.clipboard && 'ClipboardItem' in window) {
        try {
          const htmlBlob = new Blob([cleanHtml], { type: 'text/html' });
          const textBlob = new Blob([plainText], { type: 'text/plain' });
          await navigator.clipboard.write([new ClipboardItem({ 'text/html': htmlBlob, 'text/plain': textBlob })]);
          copied = true;
        } catch {
          copied = false;
        }
      }
      if (!copied) {
        const host = document.createElement('div');
        host.contentEditable = 'true';
        host.style.position = 'fixed';
        host.style.left = '-99999px';
        host.style.opacity = '0';
        host.innerHTML = cleanHtml;
        document.body.appendChild(host);
        const sel = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(host);
        sel?.removeAllRanges();
        sel?.addRange(range);
        copied = document.execCommand('copy');
        sel?.removeAllRanges();
        document.body.removeChild(host);
      }
      if (copied) onToast('已复制富文本到剪贴板，请到公众号后台 Ctrl+V 粘贴', 'success');
      else onToast('浏览器限制了自动复制，请先在预览区 Ctrl+A 后 Ctrl+C', 'warn');
    } finally {
      setCopying(false);
    }
  };

  const exportLongImage = async () => {
    if (exportingLong) return;
    setExportingLong(true);
    onToast('正在以 2x 高清渲染并分段拼接长图，超长文章可能需要数秒…', 'info');
    try {
      const title = customMode ? '自定义公众号图文' : (active?.title || 'wechat-article');
      const cleanHtml = sanitizeForWeChat(currentHtml);
      const blob = await api.exportWeChatLongImage({
        html: cleanHtml,
        base_url: currentBaseUrl,
        width: viewportWidth,
        title,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${title.replace(/[\\/:*?"<>|]+/g, '_').slice(0, 60) || 'wechat-article'}_${viewportWidth}px.png`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
      onToast('长图已导出并开始下载', 'success');
    } catch (err) {
      onToast(errorMessage(err, '导出长图失败'), 'danger');
    } finally {
      setExportingLong(false);
    }
  };

  useImperativeHandle(ref, () => ({ copy }), [currentHtml, copying]);

  const showPanShield = panMode || spaceHeld || panning;

  return (
    <div className="page wechat-page" data-testid="wechat-view">
      <div className="wechat-layout">
        <aside className="wechat-sidebar" aria-label="公众号图文列表">
          <div className="wechat-sidebar-head">
            <div className="wechat-sidebar-title-wrap">
              <h2 className="mini-title">图文文稿（{articles.length}）</h2>
              <span className="muted-sm">{includeAll ? '显示工作区全部 HTML' : '自动识别真实公众号文稿'}</span>
            </div>
            <div className="wechat-sidebar-actions">
              <button
                type="button"
                className={`btn btn-secondary btn-xs ${customMode ? 'is-active' : ''}`}
                onClick={() => { setCustomMode((v) => !v); if (!customHtml) setCustomHtml(SAMPLE_WECHAT_HTML); }}
              >
                {customMode ? '收起粘贴' : '粘贴'}
              </button>
              <button type="button" className="btn btn-secondary btn-xs" onClick={() => fileInputRef.current?.click()}>
                <FileUp size={13} /> 导入
              </button>
              <input ref={fileInputRef} type="file" accept=".html,.htm" hidden onChange={handleImportFile} />
            </div>
          </div>

          <div className="wechat-filter-row">
            <div className="segmented segmented-compact" role="group" aria-label="文稿筛选">
              <button
                type="button"
                className={`segmented-btn ${!includeAll ? 'active' : ''}`}
                onClick={() => setIncludeAll(false)}
                data-testid="wechat-filter-oa"
              >
                仅公众号文稿
              </button>
              <button
                type="button"
                className={`segmented-btn ${includeAll ? 'active' : ''}`}
                onClick={() => setIncludeAll(true)}
                data-testid="wechat-filter-all"
              >
                全部 HTML
              </button>
            </div>
          </div>

          {customMode && (
            <textarea
              className="textarea wechat-custom"
              rows={6}
              aria-label="粘贴公众号 HTML 源码"
              value={customHtml}
              onChange={(e) => inspectCustom(e.target.value).catch(() => {})}
              placeholder="粘贴 <section>...</section> 或完整 HTML 文档..."
            />
          )}

          <div className="wechat-article-list">
            {articles.map((art) => (
              <button
                key={art.id}
                type="button"
                className={`wechat-article-item ${!customMode && active?.id === art.id ? 'active' : ''}`}
                onClick={() => { setCustomMode(false); setActiveId(art.id); }}
              >
                <span className="wechat-article-title">{art.title}</span>
                <span className="wechat-article-meta">
                  {art.project_name || '工作区'} · {art.char_count ?? 0} 字 · {art.img_count ?? 0} 图
                </span>
              </button>
            ))}
            {articles.length === 0 && (
              <div className="empty-inline">
                {includeAll
                  ? '工作区暂无 HTML 文件，已加载内置示例；可点击右上角粘贴或导入。'
                  : '当前工作区未识别到公众号长文，可切换「全部 HTML」或点击「导入」。'}
              </div>
            )}
          </div>
        </aside>

        <section className="wechat-main">
          <div className="wechat-toolbar" role="toolbar" aria-label="公众号预览工具栏">
            <div className="segmented" role="group" aria-label="手机预览宽度">
              {[375, 430, 677].map((w) => (
                <button
                  key={w}
                  type="button"
                  className={`segmented-btn ${viewportWidth === w ? 'active' : ''}`}
                  aria-pressed={viewportWidth === w}
                  onClick={() => setViewportWidth(w)}
                >
                  {w === 375 ? 'iPhone 375' : w === 430 ? 'Pro Max 430' : '公众号 677'}
                </button>
              ))}
            </div>

            <span className="wechat-toolbar-sep" aria-hidden="true" />

            <div className="wechat-toolbar-group" aria-label="缩放与平移">
              <button
                type="button"
                className="btn btn-secondary btn-icon btn-xs"
                title="缩小预览"
                onClick={() => setZoom((z) => clampZoom(z / 1.15))}
              >
                <Minus size={14} />
              </button>
              <button
                type="button"
                className="wechat-zoom-pill"
                title="点击复位 100% 视图与位置"
                onClick={resetView}
              >
                {Math.round(zoom * 100)}%
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-icon btn-xs"
                title="放大预览"
                onClick={() => setZoom((z) => clampZoom(z * 1.15))}
              >
                <Plus size={14} />
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-icon btn-xs"
                title="复位画布位置与缩放"
                onClick={resetView}
              >
                <RotateCcw size={13} />
              </button>
              <button
                type="button"
                className={`btn btn-secondary btn-xs ${panMode || spaceHeld ? 'is-active' : ''}`}
                aria-pressed={panMode || spaceHeld}
                title="开启抓手拖拽移动画布（也可按住空格键或中键随时拖拽）"
                onClick={() => setPanMode((v) => !v)}
                data-testid="wechat-pan-toggle"
              >
                <Hand size={13} /> {panMode || spaceHeld ? '拖拽中' : '抓手'}
              </button>
            </div>

            <span className="toolbar-spacer" />

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={exportingLong}
              onClick={() => { exportLongImage().catch(() => {}); }}
              data-testid="wechat-export-long-image"
              title="以 2x 高清渲染并在安全断点自动分段拼接为完整 PNG 长图"
            >
              <ImageDown size={14} /> {exportingLong ? '生成长图中…' : '导出长图 PNG'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => window.open(WECHAT_EDITOR_URL, '_blank', 'noopener,noreferrer')}
            >
              <ExternalLink size={14} /> 公众号后台
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={copying}
              onClick={() => { copy().catch(() => {}); }}
            >
              {copying ? '复制中…' : '复制到公众号'}
            </button>
          </div>

          {currentWarnings.length > 0 && (
            <div className="notice-banner tone-warn" style={{ margin: '8px 14px 0' }} role="status">
              {currentWarnings.map((w, i) => <span key={i}>{w}</span>)}
            </div>
          )}

          <div
            ref={stageRef}
            className={`wechat-preview-stage ${panning ? 'is-panning' : ''}`}
            onPointerDown={(e) => {
              if (e.button === 1 || e.target === stageRef.current || showPanShield) {
                beginPan(e);
              }
            }}
            onPointerMove={movePan}
            onPointerUp={endPan}
            onPointerCancel={endPan}
            onAuxClick={(e) => { if (e.button === 1) e.preventDefault(); }}
          >
            <div
              className="wechat-pan-layer"
              style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
            >
              <div className="wechat-device" style={{ width: viewportWidth }}>
                <div
                  className="wechat-device-bar"
                  title="拖拽标题栏可移动预览窗"
                  onPointerDown={beginPan}
                  onPointerMove={movePan}
                  onPointerUp={endPan}
                  onPointerCancel={endPan}
                >
                  <span>{customMode ? '自定义粘贴预览' : active?.title || 'Artboard 公众号示例'}</span>
                  <span>{viewportWidth}px · {Math.round(zoom * 100)}%</span>
                </div>
                <div className="wechat-frame-wrap">
                  <iframe
                    className="wechat-preview-frame"
                    srcDoc={previewSrcDoc}
                    title="微信公众号排版预览"
                    sandbox="allow-same-origin"
                  />
                  {showPanShield && (
                    <div
                      className="wechat-pan-shield"
                      onPointerDown={beginPan}
                      onPointerMove={movePan}
                      onPointerUp={endPan}
                      onPointerCancel={endPan}
                    />
                  )}
                </div>
              </div>
            </div>
            <div className="wechat-stage-hint">
              Ctrl + 滚轮缩放 · 空格 / 抓手 / 拖拽空白处平移
            </div>
          </div>
        </section>
      </div>
    </div>
  );
});
WeChatOABridgeView.displayName = 'WeChatOABridgeView';
