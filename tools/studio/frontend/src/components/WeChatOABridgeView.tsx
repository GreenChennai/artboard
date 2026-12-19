import React, { useEffect, useMemo, useRef, useState } from 'react';
import { WeChatArticle } from '../types';

interface Props {
  onToast: (msg: string) => void;
}

const WECHAT_EDITOR_URL = 'https://mp.weixin.qq.com/';

const BLOCKED_TAGS = new Set([
  'SCRIPT', 'IFRAME', 'OBJECT', 'EMBED', 'APPLET', 'LINK', 'META', 'BASE',
  'FORM', 'INPUT', 'BUTTON', 'TEXTAREA', 'SELECT', 'OPTION', 'NOSCRIPT', 'TEMPLATE',
]);

const URL_ATTRS = new Set(['href', 'src', 'xlink:href', 'action', 'formaction', 'poster', 'background']);

function safeUrlAttribute(attrName: string, rawValue: string): string | null {
  const value = String(rawValue || '').trim();
  if (!value) return '';
  if (value.startsWith('#') || value.startsWith('/') || value.startsWith('./') || value.startsWith('../')) {
    return value;
  }
  const normalized = value.replace(/[\u0000-\u0020]+/g, '').toLowerCase();
  if (normalized.startsWith('http://') || normalized.startsWith('https://')) return value;
  if (attrName === 'href' && (normalized.startsWith('mailto:') || normalized.startsWith('tel:'))) return value;
  if (attrName === 'src' && /^data:image\/(png|jpe?g|gif|webp);base64,/i.test(normalized)) return value;
  if (normalized.startsWith('javascript:') || normalized.startsWith('vbscript:') || normalized.startsWith('data:')) {
    return null;
  }
  return value;
}

function safeStyleAttribute(rawStyle: string): string {
  const value = String(rawStyle || '');
  if (!value) return '';
  if (/expression\s*\(|javascript\s*:|vbscript\s*:|behavior\s*:|-moz-binding|@import/i.test(value)) {
    return '';
  }
  return value.replace(/url\s*\(([^)]*)\)/gi, (full, inner) => {
    const cleaned = String(inner || '').trim().replace(/^['"]|['"]$/g, '');
    const norm = cleaned.replace(/[\u0000-\u0020]+/g, '').toLowerCase();
    if (!cleaned || norm.startsWith('javascript:') || norm.startsWith('vbscript:') || (norm.startsWith('data:') && !/^data:image\/(png|jpe?g|gif|webp);base64,/i.test(norm))) {
      return 'none';
    }
    return full;
  });
}

function sanitizeForWeChat(rawHtml: string): string {
  const parser = new DOMParser();
  const doc = parser.parseFromString(rawHtml, 'text/html');
  const root = doc.body || doc.documentElement;
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
  const toRemove: Element[] = [];
  let cur = walker.nextNode() as Element | null;
  while (cur) {
    if (BLOCKED_TAGS.has(cur.tagName.toUpperCase())) {
      toRemove.push(cur);
    } else {
      for (const attr of Array.from(cur.attributes)) {
        const name = attr.name.toLowerCase();
        if (name.startsWith('on') || name === 'srcdoc') {
          cur.removeAttribute(attr.name);
          continue;
        }
        if (URL_ATTRS.has(name)) {
          const safe = safeUrlAttribute(name, attr.value);
          if (safe === null) cur.removeAttribute(attr.name);
          else if (safe !== attr.value) cur.setAttribute(attr.name, safe);
        } else if (name === 'style') {
          const safeCss = safeStyleAttribute(attr.value);
          if (!safeCss) cur.removeAttribute(attr.name);
          else if (safeCss !== attr.value) cur.setAttribute(attr.name, safeCss);
        }
      }
    }
    cur = walker.nextNode() as Element | null;
  }
  toRemove.forEach((n) => n.remove());
  return root.innerHTML;
}

const SAMPLE_WECHAT_HTML = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Artboard 公众号排版示例</title></head>
<body style="margin:0;padding:20px;background:#ffffff;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;color:#1f2329;">
  <section style="max-width:640px;margin:0 auto;">
    <section style="padding:18px 20px;border-radius:14px;background:linear-gradient(135deg,#eef4ff,#f7eeff);border:1px solid #e1e8ff;margin-bottom:18px;">
      <p style="margin:0 0 6px;font-size:12px;letter-spacing:1.4px;color:#4f6ef7;font-weight:700;">ARTBOARD STUDIO · 微信公众号直贴预览</p>
      <h1 style="margin:0 0 8px;font-size:21px;line-height:1.4;color:#141824;">用内联样式直接粘贴到公众号后台，所见即所得</h1>
      <p style="margin:0;font-size:14px;line-height:1.75;color:#4b5563;">本工具会自动清洗危险脚本与事件属性，并保留公众号支持的全部内联排版、渐变卡片与强调块。点击右上角「一键复制到微信公众号」后，在公众号后台 Ctrl+V 即可。</p>
    </section>
    <section style="border-left:3px solid #4f6ef7;padding:4px 0 4px 14px;margin:16px 0;">
      <p style="margin:0;font-size:15px;line-height:1.8;color:#1f2329;"><strong>提示：</strong>你也可以直接在左侧列表切换工作区 HTML，或点击「粘贴 / 导入 HTML」将任意公众号排版代码放进来即时预览与一键复制。</p>
    </section>
  </section>
</body></html>`;

export const WeChatOABridgeView: React.FC<Props> = ({ onToast }) => {
  const [articles, setArticles] = useState<WeChatArticle[]>([]);
  const [activeId, setActiveId] = useState<string>('');
  const [customHtml, setCustomHtml] = useState<string>('');
  const [customMode, setCustomMode] = useState<boolean>(false);
  const [customWarnings, setCustomWarnings] = useState<string[]>([]);
  const [viewportWidth, setViewportWidth] = useState<number>(375);
  const [copying, setCopying] = useState(false);
  const previewFrameRef = useRef<HTMLIFrameElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadArticles = async () => {
    try {
      const res = await fetch('/api/wechat-oa/articles', { cache: 'no-store' });
      const data = await res.json();
      if (data.ok) {
        const list = (data.articles || []) as WeChatArticle[];
        setArticles(list);
        if (list.length > 0 && !activeId) {
          setActiveId(list[0].id);
        }
      }
    } catch {
      onToast('读取公众号图文列表失败');
    }
  };

  useEffect(() => {
    loadArticles();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const active = useMemo(() => articles.find((a) => a.id === activeId) || articles[0] || null, [articles, activeId]);
  const currentHtml = customMode ? (customHtml || SAMPLE_WECHAT_HTML) : (active?.html || SAMPLE_WECHAT_HTML);
  const currentBaseUrl = customMode ? '' : (active?.base_url || '');
  const currentWarnings = customMode ? customWarnings : (active?.warnings || []);

  const previewSrcDoc = useMemo(() => {
    const cleanBody = sanitizeForWeChat(currentHtml);
    const baseTag = currentBaseUrl ? `<base href="${currentBaseUrl}">` : '';
    return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">${baseTag}<style>html,body{margin:0;padding:0;background:#ffffff;color:#1f2329;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;}img{max-width:100%;height:auto;}</style></head><body>${cleanBody}</body></html>`;
  }, [currentHtml, currentBaseUrl]);

  const inspectCustom = async (html: string) => {
    setCustomHtml(html);
    setCustomMode(true);
    try {
      const res = await fetch('/api/wechat-oa/inspect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ html }),
      });
      const data = await res.json();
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
      inspectCustom(String(reader.result || ''));
      onToast(`已导入本地图文：${file.name}`);
    };
    reader.readAsText(file, 'utf-8');
    e.target.value = '';
  };

  const handleCopyToWeChat = async () => {
    setCopying(true);
    try {
      const cleanHtml = sanitizeForWeChat(currentHtml);
      const plainText = (() => {
        const tmp = document.createElement('div');
        tmp.innerHTML = cleanHtml;
        return tmp.textContent || '';
      })();

      let copied = false;
      if (navigator.clipboard && 'ClipboardItem' in window) {
        try {
          const htmlBlob = new Blob([cleanHtml], { type: 'text/html' });
          const textBlob = new Blob([plainText], { type: 'text/plain' });
          await navigator.clipboard.write([
            new ClipboardItem({ 'text/html': htmlBlob, 'text/plain': textBlob }),
          ]);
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
        host.style.top = '0';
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

      if (copied) {
        onToast('已复制富文本到剪贴板，请直接到微信公众号后台 Ctrl+V 粘贴');
      } else {
        onToast('浏览器限制了自动复制，请先在预览区 Ctrl+A 后 Ctrl+C');
      }
    } finally {
      setCopying(false);
    }
  };

  return (
    <div className="wechat-shell">
      <aside className="wechat-sidebar">
        <div className="wechat-sidebar-head">
          <div>
            <h3>公众号图文源</h3>
            <span className="muted-sm">共 {articles.length} 篇工作区 HTML</span>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <button
              className={`btn btn-sm ${customMode ? 'btn-primary' : ''}`}
              onClick={() => {
                setCustomMode(true);
                if (!customHtml) setCustomHtml(SAMPLE_WECHAT_HTML);
              }}
            >
              粘贴 HTML
            </button>
            <button className="btn btn-sm" onClick={() => fileInputRef.current?.click()}>
              导入文件
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".html,.htm"
              style={{ display: 'none' }}
              onChange={handleImportFile}
            />
          </div>
        </div>

        {customMode && (
          <div className="wechat-custom-box">
            <label className="muted-sm">直接粘贴公众号 HTML 源码（自动清洗危险标签并实时预览）</label>
            <textarea
              className="wechat-textarea"
              rows={8}
              value={customHtml}
              onChange={(e) => inspectCustom(e.target.value)}
              placeholder="在此粘贴 <section>...</section> 或完整 HTML 文档..."
            />
          </div>
        )}

        <div className="wechat-article-list">
          {articles.map((art) => (
            <button
              key={art.id}
              className={`wechat-article-item ${!customMode && active?.id === art.id ? 'active' : ''}`}
              onClick={() => {
                setCustomMode(false);
                setActiveId(art.id);
              }}
            >
              <div className="wechat-article-title">{art.title}</div>
              <div className="wechat-article-meta">
                <span>{art.project_name || '当前项目'}</span>
                <span>{art.char_count ?? 0} 字 · {art.img_count ?? 0} 图</span>
              </div>
            </button>
          ))}
          {articles.length === 0 && (
            <div className="empty-inline">
              工作区暂无 HTML 文件，已加载内置示例；你也可以点击上方「粘贴 HTML」或「导入文件」。
            </div>
          )}
        </div>
      </aside>

      <section className="wechat-main">
        <div className="wechat-toolbar">
          <div className="wechat-viewports">
            {[
              { w: 375, label: 'iPhone 375px' },
              { w: 430, label: 'Pro Max 430px' },
              { w: 677, label: 'PC 公众号 677px' },
            ].map((vp) => (
              <button
                key={vp.w}
                className={`pill-btn ${viewportWidth === vp.w ? 'active' : ''}`}
                onClick={() => setViewportWidth(vp.w)}
              >
                {vp.label}
              </button>
            ))}
          </div>

          <div className="wechat-actions">
            <button
              className="btn btn-sm"
              onClick={() => window.open(WECHAT_EDITOR_URL, '_blank', 'noopener,noreferrer')}
            >
              打开公众号后台 ↗
            </button>
            <button className="btn btn-primary" onClick={handleCopyToWeChat} disabled={copying}>
              {copying ? '复制中…' : '一键复制到微信公众号'}
            </button>
          </div>
        </div>

        {currentWarnings.length > 0 && (
          <div className="wechat-warning-banner">
            {currentWarnings.map((w, i) => (
              <div key={i}>⚠ {w}</div>
            ))}
          </div>
        )}

        <div className="wechat-stage">
          <div className="wechat-device" style={{ width: viewportWidth }}>
            <div className="wechat-device-bar">
              <span>{customMode ? '自定义粘贴预览' : active?.title || 'Artboard 公众号示例'}</span>
              <span>{viewportWidth}px</span>
            </div>
            <iframe
              ref={previewFrameRef}
              className="wechat-preview-frame"
              srcDoc={previewSrcDoc}
              title="微信公众号排版预览"
              sandbox="allow-same-origin"
            />
          </div>
        </div>
      </section>
    </div>
  );
};
