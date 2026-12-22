import { getElementTransformSafety, getNearestStackingContext, getStackingContextReasons, isElementVisible } from './transform';

export interface LayerRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface LayerInfo {
  uid: string;
  tag: string;
  label: string;
  abId: string;
  kind: 'anchor' | 'text' | 'image' | 'svg' | 'media' | 'group' | 'dom';
  depth: number;
  displayParentUid: string | null;
  parentDomUid: string | null;
  groupLabel: string;
  visible: boolean;
  locked: boolean;
  readonlyReason: string;
  text: string;
  canEditText: boolean;
  isTextLeaf: boolean;
  position: string;
  zIndex: string;
  transform: string;
  width: number;
  height: number;
  selfStackReasons: string[];
  ancestorStack: { label: string; reasons: string[] } | null;
  domIndex: number;
}

const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'LINK', 'META', 'NOSCRIPT', 'TEMPLATE', 'HEAD', 'TITLE', 'BASE']);
const MEDIA_TAGS = new Set(['CANVAS', 'VIDEO', 'IFRAME', 'OBJECT', 'EMBED']);

function directText(el: Element): string {
  let out = '';
  el.childNodes.forEach((n) => {
    if (n.nodeType === Node.TEXT_NODE) out += n.nodeValue || '';
  });
  return out.replace(/\s+/g, ' ').trim();
}

function elementChildren(el: Element): Element[] {
  return Array.from(el.children || []);
}

export class LayerRegistry {
  uidOf = new WeakMap<Element, string>();
  elementOf = new Map<string, Element>();
  dynamic = new WeakSet<Element>();
  private counter = 0;
  internalMutation = false;

  uidFor(el: Element): string {
    let uid = this.uidOf.get(el);
    if (!uid) {
      uid = `el_${++this.counter}`;
      this.uidOf.set(el, uid);
    }
    this.elementOf.set(uid, el);
    return uid;
  }

  markDynamicSubtree(node: Element) {
    this.dynamic.add(node);
    node.querySelectorAll('*').forEach((child) => this.dynamic.add(child));
  }

  resetElements(doc: Document) {
    for (const uid of Array.from(this.elementOf.keys())) {
      const el = this.elementOf.get(uid);
      if (!el || !el.isConnected || el.ownerDocument !== doc) this.elementOf.delete(uid);
    }
  }

  scan(doc: Document, win: Window, showFullDom: boolean): LayerInfo[] {
    this.resetElements(doc);
    const root = doc.body || doc.documentElement;
    if (!root) return [];
    const layers: LayerInfo[] = [];
    let domIndex = 0;
    const limit = showFullDom ? 700 : 180;
    let visited = 0;

    const visit = (el: Element, semanticDepth: number, displayParent: { uid: string; label: string } | null) => {
      if (visited >= limit) return;
      visited += 1;
      const tag = el.tagName.toUpperCase();
      if (SKIP_TAGS.has(tag)) return;
      const abId = el.getAttribute('data-ab-id') || '';
      const isTextLeaf = !['IMG', 'SVG', 'CANVAS', 'VIDEO', 'IFRAME', 'PICTURE'].includes(tag) &&
        elementChildren(el).length === 0 && (el.textContent || '').trim().length > 0;
      const isImage = tag === 'IMG' || tag === 'PICTURE';
      const isSvg = tag === 'SVG';
      const isMedia = MEDIA_TAGS.has(tag);
      const visible = isElementVisible(el, win);
      const semantic = showFullDom || Boolean(abId) || isImage || isSvg || isMedia || (isTextLeaf && visible);
      let nextParent = displayParent;
      let nextDepth = semanticDepth;

      if (semantic) {
        const uid = this.uidFor(el);
        const cs = win.getComputedStyle(el);
        const rect = el.getBoundingClientRect();
        const text = (el.textContent || '').replace(/\s+/g, ' ').trim();
        let label = abId;
        if (!label && tag === 'IMG') {
          label = el.getAttribute('alt') || (el.getAttribute('src') || '').split('/').pop() || 'image';
        }
        if (!label && isTextLeaf) label = text.slice(0, 30);
        if (!label) label = el.id ? `#${el.id}` : tag.toLowerCase();
        const lockedAncestor = el.closest('[data-ab-locked="1"]');
        const locked = Boolean(lockedAncestor);
        let readonlyReason = '';
        if (locked) {
          readonlyReason = lockedAncestor === el ? '作者已锁定（data-ab-locked）' : '继承父级锁定，仅可批注';
        } else if (this.dynamic.has(el)) {
          readonlyReason = '脚本动态元素，仅可批注';
        } else if (isMedia) {
          readonlyReason = '脚本绘制/媒体元素，仅可批注';
        } else if (tag === 'HTML' || tag === 'BODY') {
          readonlyReason = '文档根节点不可移动';
        } else if (!visible) {
          readonlyReason = '元素当前隐藏，仅可批注';
        } else {
          const safety = getElementTransformSafety(el, win);
          if (safety) readonlyReason = safety;
        }
        const parentDomUid = el.parentElement ? this.uidFor(el.parentElement) : null;
        const selfStackReasons = getStackingContextReasons(cs);
        const kind: LayerInfo['kind'] = abId ? 'anchor' : isImage ? 'image' : isSvg ? 'svg' : isMedia ? 'media' : isTextLeaf ? 'text' : showFullDom ? 'dom' : 'group';
        const info: LayerInfo = {
          uid,
          tag: el.tagName.toLowerCase(),
          label: label || el.tagName.toLowerCase(),
          abId,
          kind,
          depth: semanticDepth,
          displayParentUid: displayParent?.uid || null,
          parentDomUid,
          groupLabel: displayParent?.label || '根层',
          visible,
          locked,
          readonlyReason,
          text: text.slice(0, 120),
          canEditText: text.length > 0 && !readonlyReason,
          isTextLeaf,
          position: cs.position,
          zIndex: cs.zIndex,
          transform: (el as HTMLElement).style.transform || cs.transform || 'none',
          width: Math.round(rect.width * 10) / 10,
          height: Math.round(rect.height * 10) / 10,
          selfStackReasons,
          ancestorStack: getNearestStackingContext(el, win),
          domIndex: domIndex++,
        };
        layers.push(info);
        nextParent = { uid, label: label || el.tagName.toLowerCase() };
        nextDepth = semanticDepth + 1;
      }

      if (isSvg) return;
      for (const child of Array.from(el.children)) visit(child, nextDepth, nextParent);
    };

    visit(root, 0, null);
    return layers;
  }
}

export function findLayerElement(node: Node | null, registry: LayerRegistry, layerByUid: Map<string, LayerInfo>): Element | null {
  let cur: Node | null = node;
  while (cur) {
    if (cur.nodeType === Node.ELEMENT_NODE) {
      const el = cur as Element;
      const uid = registry.uidOf.get(el);
      if (uid && layerByUid.has(uid)) return el;
    }
    cur = cur.parentElement || cur.parentNode;
  }
  return null;
}

export function findFirstTextNode(el: Element): Text | null {
  const walker = el.ownerDocument.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  let node = walker.nextNode();
  while (node) {
    if ((node.nodeValue || '').trim().length > 0) return node as Text;
    node = walker.nextNode();
  }
  return null;
}
