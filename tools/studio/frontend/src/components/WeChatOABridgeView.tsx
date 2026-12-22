import React, { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react';
import { ExternalLink, FileUp } from 'lucide-react';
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

export const WeChatOABridgeView = forwardRef<WeChatHandle, Props>(({ onToast, onActiveWorkChange }, ref) => {
  const [articles, setArticles] = useState<WeChatArticle[]>([]);
  const [activeId, setActiveId] = useState('');
  const [customHtml, setCustomHtml] = useState('');
  const [customMode, setCustomMode] = useState(false);
  const [customWarnings, setCustomWarnings] = useState<string[]>([]);
  const [viewportWidth, setViewportWidth] = useState(375);
  const [copying, setCopying] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.getWeChatArticles().then((data) => {
      if (!data.ok) return;
      const list = data.articles || [];
      setArticles(list);
      if (list.length > 0) setActiveId(list[0].id);
    }).catch((err) => onToast(errorMessage(err, '读取公众号图文列表失败'), 'danger'));
  }, [onToast]);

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
      // 预览仍可本地清洗，不需要阻塞。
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

  useImperativeHandle(ref, () => ({ copy }), [currentHtml, copying]);

  return (
    <div className="page wechat-page" data-testid="wechat-view">
      <div className="wechat-layout">
        <aside className="card wechat-sidebar">
          <div className="wechat-sidebar-head">
            <div>
              <h2 className="mini-title">图文源（{articles.length}）</h2>
              <span className="muted-sm">{copying ? '复制中…' : '选择工作区 HTML 或导入'}</span>
            </div>
            <div className="wechat-sidebar-actions">
              <button
                type="button"
                className="btn btn-secondary btn-xs"
                onClick={() => { setCustomMode(true); if (!customHtml) setCustomHtml(SAMPLE_WECHAT_HTML); }}
              >
                粘贴 HTML
              </button>
              <button type="button" className="btn btn-secondary btn-xs" onClick={() => fileInputRef.current?.click()}>
                <FileUp size={12} /> 导入
              </button>
              <input ref={fileInputRef} type="file" accept=".html,.htm" hidden onChange={handleImportFile} />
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
                <span className="wechat-article-meta">{art.project_name || '工作区'} · {art.char_count ?? 0} 字 · {art.img_count ?? 0} 图</span>
              </button>
            ))}
            {articles.length === 0 && (
              <div className="empty-inline">工作区暂无 HTML 图文，已加载内置示例；可粘贴或导入自定义源码。</div>
            )}
          </div>
        </aside>

        <section className="wechat-main">
          <div className="wechat-toolbar">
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
            <span className="toolbar-spacer" />
            <span className="muted-sm wechat-source-state">{copying ? '复制中…' : `预览宽度 ${viewportWidth}px`}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => window.open(WECHAT_EDITOR_URL, '_blank', 'noopener,noreferrer')}>
              <ExternalLink size={13} /> 打开公众号后台
            </button>
          </div>
          {currentWarnings.length > 0 && (
            <div className="notice-banner tone-warn" role="status">
              {currentWarnings.map((w, i) => <span key={i}>{w}</span>)}
            </div>
          )}
          <div className="wechat-preview-stage">
            <div className="wechat-device" style={{ width: viewportWidth }}>
              <div className="wechat-device-bar">
                <span>{customMode ? '自定义粘贴预览' : active?.title || 'Artboard 公众号示例'}</span>
                <span>{viewportWidth}px</span>
              </div>
              <iframe
                className="wechat-preview-frame"
                srcDoc={previewSrcDoc}
                title="微信公众号排版预览"
                sandbox="allow-same-origin"
              />
            </div>
          </div>
        </section>
      </div>
    </div>
  );
});
WeChatOABridgeView.displayName = 'WeChatOABridgeView';
