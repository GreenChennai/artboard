export interface InvertResult {
  dx: number;
  dy: number;
  ok: boolean;
  reason?: string;
}

export function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

export function roundPx(v: number): number {
  return Math.round(v * 100) / 100;
}

export function fmtNum(v: number): string {
  return String(roundPx(v));
}

function is3DMatrix(m: DOMMatrixReadOnly): boolean {
  const eps = 1e-7;
  return (
    Math.abs(m.m13) > eps || Math.abs(m.m23) > eps || Math.abs(m.m31) > eps ||
    Math.abs(m.m32) > eps || Math.abs(m.m33 - 1) > eps || Math.abs(m.m43) > eps
  );
}

function isInvertible2D(m: DOMMatrixReadOnly): boolean {
  return Math.abs(m.a * m.d - m.b * m.c) > 1e-7;
}

function readMatrix(raw: string): DOMMatrix | null {
  if (!raw || raw === 'none') return null;
  try {
    const m = new DOMMatrixReadOnly(raw);
    return new DOMMatrix([m.a, m.b, m.c, m.d, m.e, m.f]);
  } catch {
    return null;
  }
}

export function getElementTransformSafety(el: Element, win: Window): string | null {
  const cs = win.getComputedStyle(el);
  if (cs.perspective && cs.perspective !== 'none') return '元素使用 perspective 3D 变换，写回不安全';
  const own = readMatrix(cs.transform);
  if (cs.transform && cs.transform !== 'none') {
    try {
      const full = new DOMMatrixReadOnly(cs.transform);
      if (is3DMatrix(full)) return '元素使用复杂 3D 变换，仅可批注';
    } catch {
      return '元素变换矩阵无法解析，仅可批注';
    }
    if (!own || !isInvertible2D(own)) {
      return '元素变换矩阵不可逆，仅可批注';
    }
  }
  let cur = el.parentElement;
  while (cur) {
    const pcs = win.getComputedStyle(cur);
    if (pcs.perspective && pcs.perspective !== 'none') return '父级使用 perspective 3D 变换，仅可批注';
    if (pcs.transform && pcs.transform !== 'none') {
      let full: DOMMatrixReadOnly;
      try {
        full = new DOMMatrixReadOnly(pcs.transform);
      } catch {
        return '父级变换矩阵无法解析，仅可批注';
      }
      if (is3DMatrix(full)) return '父级使用 3D 变换，不可逆映射写回';
      if (!isInvertible2D(full)) return '父级变换矩阵不可逆，仅可批注';
    }
    cur = cur.parentElement;
  }
  return null;
}

export function getParentLinearMatrix(el: Element, win: Window): DOMMatrix {
  let total = new DOMMatrix();
  let cur = el.parentElement;
  while (cur) {
    const cs = win.getComputedStyle(cur);
    const m = readMatrix(cs.transform);
    if (m) total = m.multiply(total);
    cur = cur.parentElement;
  }
  return new DOMMatrix([total.a, total.b, total.c, total.d, 0, 0]);
}

/** Convert a viewport (iframe CSS px) displacement into a local delta in the parent's axes. */
export function viewportDeltaToParentLocal(el: Element, win: Window, dxViewport: number, dyViewport: number): InvertResult {
  const safety = getElementTransformSafety(el, win);
  if (safety) return { dx: 0, dy: 0, ok: false, reason: safety };
  const linear = getParentLinearMatrix(el, win);
  if (!isInvertible2D(linear)) return { dx: 0, dy: 0, ok: false, reason: '父级变换矩阵不可逆，仅可批注' };
  const inv = linear.inverse();
  const pt = new DOMPoint(dxViewport, dyViewport).matrixTransform(inv);
  return { dx: pt.x, dy: pt.y, ok: true };
}

export function prependTranslate(original: string, dx: number, dy: number): string {
  const clean = (original || '').trim();
  const prefix = `translate(${fmtNum(dx)}px, ${fmtNum(dy)}px)`;
  if (!clean || clean === 'none') return prefix;
  return `${prefix} ${clean}`;
}

export function getStackingContextReasons(cs: CSSStyleDeclaration): string[] {
  const reasons: string[] = [];
  const opacity = parseFloat(cs.opacity || '1');
  if (Number.isFinite(opacity) && opacity < 0.999) reasons.push(`opacity ${fmtNum(opacity)}`);
  if (cs.transform && cs.transform !== 'none') reasons.push('transform');
  if (cs.isolation === 'isolate') reasons.push('isolation:isolate');
  if ((cs.position === 'relative' || cs.position === 'absolute' || cs.position === 'fixed' || cs.position === 'sticky') &&
      cs.zIndex && cs.zIndex !== 'auto') {
    reasons.push(`position+z-index ${cs.zIndex}`);
  }
  if (cs.filter && cs.filter !== 'none') reasons.push('filter');
  if (cs.backdropFilter && cs.backdropFilter !== 'none') reasons.push('backdrop-filter');
  if (cs.mixBlendMode && cs.mixBlendMode !== 'normal') reasons.push(`mix-blend-mode ${cs.mixBlendMode}`);
  if (cs.perspective && cs.perspective !== 'none') reasons.push('perspective');
  if (cs.willChange && /transform|opacity|filter/.test(cs.willChange)) reasons.push(`will-change ${cs.willChange}`);
  if (cs.contain && /layout|paint|strict|content/.test(cs.contain)) reasons.push(`contain ${cs.contain}`);
  return reasons;
}

export function getNearestStackingContext(el: Element, win: Window): { label: string; reasons: string[] } | null {
  let cur = el.parentElement;
  while (cur && cur.tagName !== 'HTML') {
    const reasons = getStackingContextReasons(win.getComputedStyle(cur));
    if (reasons.length) {
      const label = cur.getAttribute('data-ab-id') || cur.id || cur.tagName.toLowerCase();
      return { label, reasons };
    }
    cur = cur.parentElement;
  }
  return null;
}

export function isElementVisible(el: Element, win: Window): boolean {
  let cur: Element | null = el;
  while (cur) {
    const cs = win.getComputedStyle(cur);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
    cur = cur.parentElement;
  }
  return true;
}
