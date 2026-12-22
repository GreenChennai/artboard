const BLOCKED_TAGS = new Set([
  'SCRIPT', 'IFRAME', 'OBJECT', 'EMBED', 'APPLET', 'LINK', 'META', 'BASE',
  'FORM', 'INPUT', 'BUTTON', 'TEXTAREA', 'SELECT', 'OPTION', 'NOSCRIPT', 'TEMPLATE',
]);
const URL_ATTRS = new Set(['href', 'src', 'xlink:href', 'action', 'formaction', 'poster', 'background']);

export const SAMPLE_WECHAT_HTML = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Artboard 公众号排版示例</title></head>
<body style="margin:0;padding:20px;background:#ffffff;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;color:#1f2329;">
  <section style="max-width:640px;margin:0 auto;">
    <section style="padding:18px 20px;border-radius:14px;background:#f7f7f8;border:1px solid #e6e6ea;margin-bottom:18px;">
      <p style="margin:0 0 6px;font-size:12px;letter-spacing:1.4px;color:#3b6cf6;font-weight:700;">ARTBOARD STUDIO · 微信公众号直贴预览</p>
      <h1 style="margin:0 0 8px;font-size:21px;line-height:1.4;color:#141416;">用内联样式直接粘贴到公众号后台</h1>
      <p style="margin:0;font-size:14px;line-height:1.75;color:#4b5563;">本工具会清洗危险脚本与事件属性，并保留公众号支持的内联排版、卡片与强调块。点击顶栏主操作复制后，在公众号后台 Ctrl+V 粘贴。</p>
    </section>
    <section style="border-left:3px solid #3b6cf6;padding:4px 0 4px 14px;margin:16px 0;">
      <p style="margin:0;font-size:15px;line-height:1.8;color:#1f2329;"><strong>提示：</strong>可导入本地 HTML 或输入自定义源码实时预览。</p>
    </section>
  </section>
</body></html>`;

function safeUrlAttribute(attrName: string, rawValue: string): string | null {
  const value = String(rawValue || '').trim();
  if (!value) return '';
  if (value.startsWith('#') || value.startsWith('/') || value.startsWith('./') || value.startsWith('../')) return value;
  const normalized = value.replace(/[\u0000-\u0020]+/g, '').toLowerCase();
  if (normalized.startsWith('http://') || normalized.startsWith('https://')) return value;
  if (attrName === 'href' && (normalized.startsWith('mailto:') || normalized.startsWith('tel:'))) return value;
  if (attrName === 'src' && /^data:image\/(png|jpe?g|gif|webp);base64,/i.test(normalized)) return value;
  if (normalized.startsWith('javascript:') || normalized.startsWith('vbscript:') || normalized.startsWith('data:')) return null;
  return value;
}

function safeStyleAttribute(rawStyle: string): string {
  const value = String(rawStyle || '');
  if (!value) return '';
  if (/expression\s*\(|javascript\s*:|vbscript\s*:|behavior\s*:|-moz-binding|@import/i.test(value)) return '';
  return value.replace(/url\s*\(([^)]*)\)/gi, (full, inner) => {
    const cleaned = String(inner || '').trim().replace(/^['"]|['"]$/g, '');
    const norm = cleaned.replace(/[\u0000-\u0020]+/g, '').toLowerCase();
    if (!cleaned || norm.startsWith('javascript:') || norm.startsWith('vbscript:') ||
        (norm.startsWith('data:') && !/^data:image\/(png|jpe?g|gif|webp);base64,/i.test(norm))) {
      return 'none';
    }
    return full;
  });
}

export function sanitizeForWeChat(rawHtml: string): string {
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

export function buildWeChatPreviewHtml(cleanBody: string, baseUrl: string): string {
  const baseTag = baseUrl ? `<base href="${baseUrl}">` : '';
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">${baseTag}<style>html,body{margin:0;padding:0;background:#ffffff;color:#1f2329;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;}img{max-width:100%;height:auto;}</style></head><body>${cleanBody}</body></html>`;
}
