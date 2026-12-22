import type { EditCommand } from './editCommands';
import { collectChangedElements } from './editCommands';

export interface BuiltOps {
  ops: Array<Record<string, unknown>>;
  mode: 'anchors' | 'write_html';
  serializedHtml?: string;
  changedCount: number;
}

function sourceClone(root: Element, dynamic?: WeakSet<Element>): Element {
  const clone = root.cloneNode(true) as Element;
  if (dynamic) {
    const nodes = clone.querySelectorAll('*');
    root.querySelectorAll('*').forEach((node, i) => { if (dynamic.has(node)) nodes[i].remove(); });
  }
  return clone;
}

export function serializeCleanDocument(doc: Document, dynamic?: WeakSet<Element>): string {
  const clone = sourceClone(doc.documentElement, dynamic);
  clone.querySelectorAll('[data-ab-editor="1"]').forEach((n) => n.remove());
  clone.querySelectorAll('[data-ab-uid]').forEach((n) => n.removeAttribute('data-ab-uid'));
  clone.querySelectorAll('[data-ab-editing]').forEach((n) => n.removeAttribute('data-ab-editing'));
  clone.querySelectorAll('[data-ab-editor]').forEach((n) => n.removeAttribute('data-ab-editor'));
  clone.querySelectorAll('[contenteditable]').forEach((n) => n.removeAttribute('contenteditable'));
  return `<!doctype html>\n${clone.outerHTML}`;
}

export function buildOpsFromStack(
  stack: EditCommand[],
  elementOf: Map<string, Element>,
  doc: Document,
  dynamic?: WeakSet<Element>,
): BuiltOps {
  if (!stack.length) return { ops: [], mode: 'write_html', changedCount: 0 };
  const changed = collectChangedElements(stack, elementOf);
  const fallback = () => {
    const html = serializeCleanDocument(doc, dynamic);
    return {
      ops: [{ op: 'write_html', html }],
      mode: 'write_html' as const,
      serializedHtml: html,
      changedCount: changed.length,
    };
  };
  if (changed.length === 0) return fallback();

  const anchorEls = new Set<Element>();
  for (const el of changed) {
    const anchor = el.closest('[data-ab-id]');
    if (!anchor) return fallback();
    anchorEls.add(anchor);
  }
  const anchors = Array.from(anchorEls);
  const topLevel = anchors.filter((anchor) => {
    return !anchors.some((other) => other !== anchor && other.contains(anchor));
  });
  const ops: Array<Record<string, unknown>> = [];
  for (const anchor of topLevel) {
    const anchorId = anchor.getAttribute('data-ab-id') || '';
    if (!anchorId) return fallback();
    ops.push({ op: 'replace_anchor', anchor_id: anchorId, mode: 'html', value: sourceClone(anchor, dynamic).outerHTML });
  }
  return { ops, mode: 'anchors', changedCount: changed.length };
}
