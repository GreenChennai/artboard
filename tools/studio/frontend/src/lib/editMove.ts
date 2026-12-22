import { clamp, prependTranslate, roundPx, viewportDeltaToParentLocal } from './transform';

export interface SnapGuide {
  axis: 'x' | 'y';
  pos: number;
}

export interface MoveItem {
  uid: string;
  el: HTMLElement;
  beforeTransform: string;
  baseTransform: string;
  startRect: { x: number; y: number; width: number; height: number };
  localDx: number;
  localDy: number;
}

export interface MoveSession {
  items: MoveItem[];
  primaryUid: string;
  parent: Element | null;
  moved: boolean;
}

export function createMoveSession(items: Array<{ uid: string; el: HTMLElement; win: Window }>, primaryUid: string): MoveSession | null {
  if (!items.length) return null;
  const mapped: MoveItem[] = items.map(({ uid, el, win }) => {
    const r = el.getBoundingClientRect();
    const inline = el.style.transform || '';
    let base = inline;
    if (!base) {
      const computed = win.getComputedStyle(el).transform;
      base = computed && computed !== 'none' ? computed : '';
    }
    return {
      uid,
      el,
      beforeTransform: inline,
      baseTransform: base,
      startRect: { x: r.left, y: r.top, width: r.width, height: r.height },
      localDx: 0,
      localDy: 0,
    };
  });
  const primary = mapped.find((m) => m.uid === primaryUid) || mapped[0];
  return { items: mapped, primaryUid: primary.uid, parent: primary.el.parentElement, moved: false };
}

function candidateLines(rect: { x: number; y: number; width: number; height: number }) {
  return {
    x: [
      { kind: 'left', val: rect.x },
      { kind: 'center', val: rect.x + rect.width / 2 },
      { kind: 'right', val: rect.x + rect.width },
    ],
    y: [
      { kind: 'top', val: rect.y },
      { kind: 'middle', val: rect.y + rect.height / 2 },
      { kind: 'bottom', val: rect.y + rect.height },
    ],
  };
}

export function computeSnapAdjustment(
  session: MoveSession,
  win: Window,
  desiredDx: number,
  desiredDy: number,
  thresholdViewport: number,
): { dx: number; dy: number; guides: SnapGuide[] } {
  const guides: SnapGuide[] = [];
  const primary = session.items.find((i) => i.uid === session.primaryUid) || session.items[0];
  if (!session.parent || thresholdViewport <= 0) return { dx: desiredDx, dy: desiredDy, guides };
  const target = {
    x: primary.startRect.x + desiredDx,
    y: primary.startRect.y + desiredDy,
    width: primary.startRect.width,
    height: primary.startRect.height,
  };
  const tLines = candidateLines(target);
  const selectedEls = new Set<Element>(session.items.map((i) => i.el as Element));
  const referenceRects: Array<{ x: number; y: number; width: number; height: number }> = [];
  for (const sibling of Array.from(session.parent.children)) {
    if (selectedEls.has(sibling)) continue;
    const cs = win.getComputedStyle(sibling);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = sibling.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    referenceRects.push({ x: r.left, y: r.top, width: r.width, height: r.height });
  }
  const pr = session.parent.getBoundingClientRect();
  if (pr.width > 0 && pr.height > 0) referenceRects.push({ x: pr.left, y: pr.top, width: pr.width, height: pr.height });

  let bestX: { diff: number; delta: number; pos: number } | null = null;
  let bestY: { diff: number; delta: number; pos: number } | null = null;
  for (const ref of referenceRects) {
    const rLines = candidateLines(ref);
    for (const tl of tLines.x) {
      for (const rl of rLines.x) {
        const diff = rl.val - tl.val;
        const abs = Math.abs(diff);
        if (abs <= thresholdViewport && (!bestX || abs < bestX.diff)) {
          bestX = { diff: abs, delta: diff, pos: rl.val };
        }
      }
    }
    for (const tl of tLines.y) {
      for (const rl of rLines.y) {
        const diff = rl.val - tl.val;
        const abs = Math.abs(diff);
        if (abs <= thresholdViewport && (!bestY || abs < bestY.diff)) {
          bestY = { diff: abs, delta: diff, pos: rl.val };
        }
      }
    }
  }
  let dx = desiredDx;
  let dy = desiredDy;
  if (bestX) {
    dx += bestX.delta;
    guides.push({ axis: 'x', pos: bestX.pos });
  }
  if (bestY) {
    dy += bestY.delta;
    guides.push({ axis: 'y', pos: bestY.pos });
  }
  return { dx, dy, guides };
}

export function previewMoveSession(
  session: MoveSession,
  win: Window,
  dxViewport: number,
  dyViewport: number,
  snapEnabled: boolean,
  thresholdViewport: number,
): { dx: number; dy: number; guides: SnapGuide[] } {
  let dx = dxViewport;
  let dy = dyViewport;
  let guides: SnapGuide[] = [];
  if (snapEnabled) {
    const snapped = computeSnapAdjustment(session, win, dx, dy, thresholdViewport);
    dx = snapped.dx;
    dy = snapped.dy;
    guides = snapped.guides;
  }
  for (const item of session.items) {
    const local = viewportDeltaToParentLocal(item.el, win, dx, dy);
    if (!local.ok) continue;
    item.localDx = local.dx;
    item.localDy = local.dy;
    item.el.style.transform = prependTranslate(item.baseTransform, local.dx, local.dy);
  }
  session.moved = Math.abs(dx) > 0.01 || Math.abs(dy) > 0.01 || Math.abs(dyViewport) > 0.01 || Math.abs(dxViewport) > 0.01;
  return { dx, dy, guides };
}

export function cancelMoveSession(session: MoveSession) {
  for (const item of session.items) {
    item.el.style.transform = item.beforeTransform;
    item.localDx = 0;
    item.localDy = 0;
  }
}

export function clampRectDelta(rect: { width: number; height: number }, parent: DOMRect, dx: number, dy: number) {
  // Keeps the element origin inside a sane range; intentionally permissive for transforms.
  const maxX = Math.max(4000, parent.width * 3);
  const maxY = Math.max(4000, parent.height * 3);
  return { dx: clamp(roundPx(dx), -maxX, maxX), dy: clamp(roundPx(dy), -maxY, maxY) };
}
