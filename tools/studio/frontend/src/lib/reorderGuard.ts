import { getNearestStackingContext, getStackingContextReasons } from './transform';

export function checkReorderRestriction(el: Element, neighbor: Element | null, win: Window): string | null {
  const parent = el.parentElement;
  if (!parent) return '元素没有父级，无法排序';
  if (!neighbor) {
    const ancestorStack = getNearestStackingContext(el, win);
    const parentTag = parent.tagName.toUpperCase();
    if (parentTag !== 'BODY' && parentTag !== 'HTML' && ancestorStack) {
      return `已在层叠上下文边界（父级 ${ancestorStack.label}: ${ancestorStack.reasons.join(' / ')}）。跨层叠上下文需调整所属组，不能盲改无效 z-index`;
    }
    return null;
  }
  const reasonsFor = (node: Element): string[] => {
    const reasons = getStackingContextReasons(win.getComputedStyle(node));
    return reasons.filter((r) =>
      r.startsWith('position+z-index') || r.startsWith('opacity') ||
      r === 'transform' || r === 'isolation:isolate' || r.startsWith('filter') || r.startsWith('contain'),
    );
  };
  const elReasons = reasonsFor(el);
  const neighborReasons = reasonsFor(neighbor);
  if (elReasons.length || neighborReasons.length) {
    const labelOf = (node: Element) => node.getAttribute('data-ab-id') || node.id || node.tagName.toLowerCase();
    const parts: string[] = [];
    if (elReasons.length) parts.push(`${labelOf(el)}: ${elReasons.join(', ')}`);
    if (neighborReasons.length) parts.push(`${labelOf(neighbor)}: ${neighborReasons.join(', ')}`);
    return `跨层叠上下文（${parts.join('；')}），DOM 排序与 z-index 都不会改变实际遮挡，已阻止无效修改`;
  }
  return null;
}
