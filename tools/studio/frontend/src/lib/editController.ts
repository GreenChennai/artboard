import type { EditCommand, MoveChange } from './editCommands';
import { applyCommand } from './editCommands';
import {
  cancelMoveSession,
  createMoveSession,
  previewMoveSession,
  type MoveSession,
  type SnapGuide,
} from './editMove';
import { buildOpsFromStack, type BuiltOps } from './editSerialize';
import { findFirstTextNode, findLayerElement, LayerRegistry, type LayerInfo } from './layers';
import { checkReorderRestriction } from './reorderGuard';
import { fmtNum, getElementTransformSafety, prependTranslate, viewportDeltaToParentLocal } from './transform';

export type ToastTone = 'info' | 'success' | 'warn' | 'danger';

interface ControllerOptions {
  onChange: () => void;
  onToast: (message: string, tone?: ToastTone) => void;
}

export class EditController {
  doc: Document | null = null;
  win: Window | null = null;
  registry = new LayerRegistry();
  layers: LayerInfo[] = [];
  layerByUid = new Map<string, LayerInfo>();
  selectedUids: string[] = [];
  hoverUid: string | null = null;
  soloUid: string | null = null;
  private soloStyle: HTMLStyleElement | null = null;
  undoStack: EditCommand[] = [];
  redoStack: EditCommand[] = [];
  showFullDom = false;
  snapEnabled = true;
  private observer: MutationObserver | null = null;
  private scanTimer: number | null = null;
  private options: ControllerOptions;

  constructor(options: ControllerOptions) {
    this.options = options;
  }

  attach(doc: Document, win: Window) {
    this.detach();
    this.doc = doc;
    this.win = win;
    this.registry = new LayerRegistry();
    this.undoStack = [];
    this.redoStack = [];
    this.selectedUids = [];
    this.hoverUid = null;
    this.soloUid = null;
    try {
      const observer = new MutationObserver((mutations) => {
        if (this.registry.internalMutation) return;
        let added = false;
        for (const m of mutations) {
          if (m.type !== 'childList' || !m.addedNodes.length) continue;
          m.addedNodes.forEach((node) => {
            if (node.nodeType === Node.ELEMENT_NODE && !(node as Element).matches('style[data-ab-editor="1"]')) {
              this.registry.markDynamicSubtree(node as Element);
              added = true;
            }
          });
        }
        if (added) this.scheduleScan();
      });
      observer.observe(doc.documentElement, { childList: true, subtree: true });
      this.observer = observer;
    } catch {
      this.observer = null;
    }
    this.scan();
  }

  detach() {
    if (this.observer) {
      this.observer.disconnect();
      this.observer = null;
    }
    this.soloStyle?.remove();
    this.soloStyle = null;
    if (this.scanTimer && this.win) {
      this.win.clearTimeout(this.scanTimer);
      this.scanTimer = null;
    }
  }

  private scheduleScan() {
    if (!this.win) return;
    if (this.scanTimer) this.win.clearTimeout(this.scanTimer);
    this.scanTimer = this.win.setTimeout(() => {
      this.scanTimer = null;
      this.scan();
    }, 60);
  }

  emit() {
    this.options.onChange();
  }

  toast(message: string, tone: ToastTone = 'info') {
    this.options.onToast(message, tone);
  }

  setShowFullDom(value: boolean) {
    this.showFullDom = value;
    this.scan();
  }

  scan() {
    if (!this.doc || !this.win) return;
    this.soloStyle?.remove();
    this.soloStyle = null;
    // Keep hidden text leaves reachable, even when semantic scanning normally
    // filters invisible text. Rebuild their display ancestry after filtering.
    const includeHidden = !this.showFullDom && !!this.doc.querySelector('[data-ab-hidden]');
    this.layers = this.registry.scan(this.doc, this.win, this.showFullDom || includeHidden);
    if (includeHidden) {
      this.layers = this.layers.filter(layer => layer.kind !== 'dom' && (layer.kind !== 'text' || layer.visible ||
        this.elementFor(layer.uid)?.closest('[data-ab-hidden]')));
    }
    this.layerByUid = new Map(this.layers.map((l) => [l.uid, l]));
    for (const layer of this.layers) {
      const el = this.elementFor(layer.uid)!;
      layer.label = el.getAttribute('data-ab-name') || layer.label;
      let parent = el.parentElement;
      while (parent && !this.layerByUid.has(this.registry.uidOf.get(parent) || '')) parent = parent.parentElement;
      const group = parent && this.layerFor(this.registry.uidOf.get(parent)!);
      layer.displayParentUid = group?.uid ?? null;
      layer.depth = group ? group.depth + 1 : 0;
      layer.groupLabel = group?.label ?? '根层';
    }
    this.refreshSolo();
    this.selectedUids = this.selectedUids.filter((uid) => this.layerByUid.has(uid));
    if (this.hoverUid && !this.layerByUid.has(this.hoverUid)) this.hoverUid = null;
    this.emit();
  }

  hover(uid: string | null) {
    if (this.hoverUid === uid) return;
    this.hoverUid = uid;
    this.emit();
  }

  inView(uid: string) {
    const solo = this.soloUid && this.elementFor(this.soloUid);
    const el = this.elementFor(uid);
    return !solo || !!el && (solo.contains(el) || el.contains(solo));
  }

  toggleSolo(uid: string) {
    if (this.soloUid !== uid && !this.layerFor(uid)?.visible) {
      this.toast('请先显示图层及其父级，再独显', 'warn');
      return;
    }
    this.soloUid = this.soloUid === uid ? null : uid;
    if (this.soloUid) this.selectedUids = [uid];
    this.scan();
  }

  private refreshSolo() {
    if (!this.doc || !this.soloUid) return;
    if (!this.layerFor(this.soloUid)?.visible) { this.soloUid = null; return; }
    // A preview-only stylesheet: no source attribute, no layout reflow, and
    // sibling selectors also cover wrappers absent from the semantic tree.
    const path: number[] = [];
    let node = this.elementFor(this.soloUid);
    while (node && node !== this.doc.body && node.parentElement) {
      path.unshift(Array.from(node.parentElement.children).indexOf(node) + 1);
      node = node.parentElement;
    }
    let selector = 'body';
    const style = this.doc.createElement('style');
    style.dataset.abEditor = '1';
    style.textContent = path.map(index => {
      const others = `${selector} > :not(:nth-child(${index}))`;
      selector += ` > :nth-child(${index})`;
      return `${others}, ${others} * { visibility: hidden !important; }`;
    }).join('\n');
    this.soloStyle = style;
    this.doc.head.appendChild(style);
  }

  layerFor(uid: string): LayerInfo | null {
    return this.layerByUid.get(uid) || null;
  }

  elementFor(uid: string): HTMLElement | null {
    return (this.registry.elementOf.get(uid) as HTMLElement | undefined) || null;
  }

  getRect(uid: string): { x: number; y: number; width: number; height: number } | null {
    const el = this.elementFor(uid);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: r.left, y: r.top, width: r.width, height: r.height };
  }

  select(uid: string | null, additive = false) {
    if (!uid) {
      if (!additive) this.selectedUids = [];
      this.emit();
      return;
    }
    const layer = this.layerFor(uid);
    if (!layer) return;
    if (!this.inView(uid)) {
      if (additive) { this.toast('请先退出独显再多选其他图层', 'warn'); return; }
      this.soloUid = null;
      this.scan();
    }
    if (!additive) {
      this.selectedUids = [uid];
      this.emit();
      return;
    }
    if (this.selectedUids.includes(uid)) {
      this.selectedUids = this.selectedUids.filter((x) => x !== uid);
      this.emit();
      return;
    }
    const existing = this.selectedUids.map((id) => this.layerFor(id)).filter(Boolean) as LayerInfo[];
    if (existing.some((o) => o.parentDomUid !== layer.parentDomUid)) {
      this.toast('多选仅支持同一父级空间，请先只选同组图层', 'warn');
      return;
    }
    this.selectedUids = [...this.selectedUids, uid];
    this.emit();
  }

  findLayerAtPoint(x: number, y: number): LayerInfo | null {
    if (!this.doc) return null;
    const target = this.doc.elementFromPoint(x, y);
    const el = findLayerElement(target, this.registry, this.layerByUid);
    if (!el) return null;
    const uid = this.registry.uidOf.get(el);
    return uid ? this.layerFor(uid) : null;
  }

  findUidAtTarget(target: EventTarget | null): string | null {
    if (!(target instanceof Node)) return null;
    const el = findLayerElement(target, this.registry, this.layerByUid);
    if (!el) return null;
    return this.registry.uidOf.get(el) || null;
  }

  private movableSelection(): { ok: boolean; reason?: string } {
    if (!this.selectedUids.length) return { ok: false, reason: '请先选中图层' };
    for (const uid of this.selectedUids) {
      const layer = this.layerFor(uid);
      if (!layer) return { ok: false, reason: '选中图层已不存在' };
      if (layer.readonlyReason) return { ok: false, reason: layer.readonlyReason };
      const el = this.elementFor(uid);
      if (el && this.win) {
        const safety = getElementTransformSafety(el, this.win);
        if (safety) return { ok: false, reason: safety };
      }
    }
    return { ok: true };
  }

  beginMove(): MoveSession | null {
    if (!this.win) return null;
    const check = this.movableSelection();
    if (!check.ok) {
      this.toast(check.reason || '当前元素只读，仅可批注', 'warn');
      return null;
    }
    const items = this.selectedUids
      .map((uid) => ({ uid, el: this.elementFor(uid), win: this.win as Window }))
      .filter((x): x is { uid: string; el: HTMLElement; win: Window } => Boolean(x.el));
    const manual = createMoveSession(items, this.selectedUids[0]);
    if (manual) manual.items.forEach((i) => { i.localDx = 0; i.localDy = 0; });
    // Fallback when createMoveSession's closure needs window reference.
    if (!manual) return null;
    return manual;
  }

  previewMove(session: MoveSession, dx: number, dy: number, snap: boolean, threshold: number): { dx: number; dy: number; guides: SnapGuide[] } {
    if (!this.win) return { dx, dy, guides: [] };
    return previewMoveSession(session, this.win, dx, dy, snap, threshold);
  }

  cancelMove(session: MoveSession) {
    cancelMoveSession(session);
  }

  commitMove(session: MoveSession): boolean {
    const changes: MoveChange[] = [];
    for (const item of session.items) {
      const after = item.el.style.transform || '';
      if (after !== item.beforeTransform) changes.push({ uid: item.uid, before: item.beforeTransform, after });
    }
    if (!changes.length) return false;
    this.pushCommand({ type: 'move', changes });
    this.scan();
    return true;
  }

  nudge(dxViewport: number, dyViewport: number) {
    if (!this.win) return;
    const check = this.movableSelection();
    if (!check.ok) {
      this.toast(check.reason || '请选择可移动图层', 'warn');
      return;
    }
    const changes: MoveChange[] = [];
    for (const uid of this.selectedUids) {
      const el = this.elementFor(uid);
      if (!el) continue;
      const local = viewportDeltaToParentLocal(el, this.win, dxViewport, dyViewport);
      if (!local.ok) {
        this.toast(local.reason || '变换不可逆，仅可批注', 'warn');
        return;
      }
      const before = el.style.transform || '';
      let base = before;
      if (!base && this.win) {
        const computed = this.win.getComputedStyle(el).transform;
        base = computed && computed !== 'none' ? computed : '';
      }
      const after = prependTranslate(base, local.dx, local.dy);
      el.style.transform = after;
      changes.push({ uid, before, after });
    }
    if (changes.length) {
      this.pushCommand({ type: 'move', changes });
      this.scan();
    }
  }

  getTextInfo(uid: string): { node: Text; value: string; rect: { x: number; y: number; width: number; height: number } } | null {
    const layer = this.layerFor(uid);
    const el = this.elementFor(uid);
    if (!layer || !el) return null;
    if (layer.readonlyReason) {
      this.toast(layer.readonlyReason, 'warn');
      return null;
    }
    const node = findFirstTextNode(el);
    if (!node) {
      this.toast('该图层没有可编辑的纯文本节点', 'warn');
      return null;
    }
    const r = el.getBoundingClientRect();
    return { node, value: node.nodeValue || '', rect: { x: r.left, y: r.top, width: r.width, height: r.height } };
  }

  commitText(uid: string, node: Text, value: string): boolean {
    const before = node.nodeValue || '';
    if (before === value) return false;
    this.withInternalMutation(() => { node.nodeValue = value; });
    this.pushCommand({ type: 'text', uid, node, before, after: value });
    this.scan();
    return true;
  }

  private execute(cmd: EditCommand) {
    if (!this.runCommand(cmd, 'redo')) return false;
    this.pushCommand(cmd);
    this.scan();
    return true;
  }

  rename(uid: string, name: string) {
    const layer = this.layerFor(uid);
    const el = this.elementFor(uid);
    const after = name.trim();
    if (!el || !layer || after === layer.label) return;
    if (!after || layer.readonlyReason) {
      this.toast(layer.readonlyReason || '图层名称不能为空', 'warn');
      return;
    }
    this.execute({ type: 'rename', uid, before: el.getAttribute('data-ab-name'), after });
  }

  setVisibility(uid: string, visible: boolean) {
    const layer = this.layerFor(uid);
    const el = this.elementFor(uid);
    if (!layer || !el || visible === layer.visible) return;
    const before = el.getAttribute('data-ab-hidden');
    if (visible && before === null) {
      this.toast('由父级或源稿样式隐藏，请先检查上级图层', 'warn');
      return;
    }
    if (layer.readonlyReason && (!visible || layer.locked || this.registry.dynamic.has(el))) {
      this.toast(layer.readonlyReason, 'warn');
      return;
    }
    const after = visible ? null : el.style.visibility + (el.style.getPropertyPriority('visibility') ? ' !important' : '');
    this.execute({ type: 'visibility', uid, before, after });
  }

  setLocked(uid: string, locked: boolean) {
    const layer = this.layerFor(uid);
    const el = this.elementFor(uid);
    if (!el || !layer) return;
    const before = el.getAttribute('data-ab-locked');
    if (layer.readonlyReason && (locked || before !== '1' || this.registry.dynamic.has(el))) {
      this.toast(layer.readonlyReason, 'warn');
      return;
    }
    const after = locked ? '1' : null;
    if (before !== after) this.execute({ type: 'lock', uid, before, after });
  }

  reorder(uid: string, dir: 'up' | 'down' | 'top' | 'bottom'): boolean {
    if (!this.win) return false;
    const el = this.elementFor(uid);
    const parent = el?.parentElement;
    if (!el || !parent) return false;
    const siblings = Array.from(parent.children);
    const idx = siblings.indexOf(el);
    if (dir === 'top' && idx === siblings.length - 1) {
      this.toast('已在同层最上方', 'info');
      return false;
    }
    if (dir === 'bottom' && idx === 0) {
      this.toast('已在同层最下方', 'info');
      return false;
    }
    let neighbor: Element | null;
    if (dir === 'up') neighbor = siblings[idx + 1] || null;
    else if (dir === 'down') neighbor = siblings[idx - 1] || null;
    else if (dir === 'top') neighbor = siblings[siblings.length - 1] || null;
    else neighbor = siblings[0] || null;
    if (!neighbor) {
      const restriction = checkReorderRestriction(el, null, this.win);
      this.toast(restriction || (dir === 'up' ? '已在同层最上方' : '已在同层最下方'), restriction ? 'warn' : 'info');
      return false;
    }
    return this.insertLayer(uid, this.registry.uidFor(neighbor), dir === 'up' || dir === 'top');
  }

  insertionError(uid: string, target: string, above: boolean): string | null {
    const el = this.elementFor(uid), to = this.elementFor(target);
    if (!this.win || !el?.parentElement || !to || !el.isConnected || to.parentElement !== el.parentElement) {
      return '禁止跨组或跨层叠上下文拖放';
    }
    const source = this.layerFor(uid);
    if (!source || source.readonlyReason) return source?.readonlyReason || '图层不可排序';
    if (el === to) return '不能拖放到自身';
    // Visual order is reversed. Validate every crossed sibling, not just the
    // endpoints: a locked layer or context may sit between two legal rows.
    const siblings = Array.from(el.parentElement.children);
    const start = siblings.indexOf(el);
    const slot = siblings.indexOf(to) + Number(above);
    if (slot === start || slot === start + 1) return '已在此位置';
    for (const other of siblings.slice(Math.min(start, slot), Math.max(start, slot))) {
      if (other === el) continue;
      const restriction = checkReorderRestriction(el, other, this.win);
      if (restriction) return restriction;
      const layer = this.layerFor(this.registry.uidOf.get(other) || '');
      if (layer?.readonlyReason) return layer.readonlyReason;
      if (this.registry.dynamic.has(other) || other.closest('[data-ab-locked="1"]') || other.matches('script,style,link,template,iframe,video,canvas')) return '不可跨越锁定或动态节点';
      const css = this.win.getComputedStyle(other);
      if (source.selfStackReasons.length || layer?.selfStackReasons.length || css.order !== this.win.getComputedStyle(el).order || css.zIndex !== source.zIndex) return '层叠上下文或 CSS 顺序不同，禁止排序';
    }
    return null;
  }

  insertLayer(uid: string, target: string, above: boolean): boolean {
    const error = this.insertionError(uid, target, above);
    if (error) { this.toast(error, 'warn'); return false; }
    const element = this.elementFor(uid)!, to = this.elementFor(target)!;
    const ok = this.execute({ type: 'reorder', parent: element.parentElement!, element,
      before: element.nextSibling, after: above ? to.nextSibling : to });
    if (ok) this.toast('已在同一层叠上下文内调整顺序', 'success');
    return ok;
  }

  setBoxProp(uid: string, prop: 'width' | 'height', value: number): boolean {
    const layer = this.layerFor(uid);
    const el = this.elementFor(uid);
    if (!layer || !el) return false;
    if (layer.readonlyReason) {
      this.toast(layer.readonlyReason, 'warn');
      return false;
    }
    if (!Number.isFinite(value) || value < 1) return false;
    const before = el.style[prop] || '';
    const after = `${Math.round(value * 100) / 100}px`;
    if (before === after) return false;
    this.withInternalMutation(() => { el.style[prop] = after; });
    this.pushCommand({ type: 'box', uid, prop, before, after });
    this.scan();
    return true;
  }

  moveSelectionTo(uid: string, x: number, y: number): boolean {
    if (!this.win) return false;
    const rect = this.getRect(uid);
    if (!rect || !Number.isFinite(x) || !Number.isFinite(y)) return false;
    if (!this.selectedUids.includes(uid)) this.select(uid, false);
    const dx = x - rect.x;
    const dy = y - rect.y;
    if (Math.abs(dx) < 0.01 && Math.abs(dy) < 0.01) return false;
    this.nudge(dx, dy);
    return true;
  }

  pushCommand(cmd: EditCommand) {
    this.undoStack.push(cmd);
    this.redoStack = [];
  }

  canUndo() {
    return this.undoStack.length > 0;
  }

  canRedo() {
    return this.redoStack.length > 0;
  }

  dirty() {
    return this.undoStack.length > 0;
  }

  private runCommand(cmd: EditCommand, direction: 'undo' | 'redo') {
    const ok = applyCommand(cmd, direction, this.registry.elementOf);
    // Mutation callbacks run asynchronously, after internalMutation is reset.
    // Consume our own move so a reordered static node stays editable.
    if (cmd.type === 'reorder' && ok) this.observer?.takeRecords();
    if (!ok) this.toast('图层结构已更改，无法执行此操作', 'warn');
    return ok;
  }

  stepUndo(): boolean {
    const cmd = this.undoStack[this.undoStack.length - 1];
    if (!cmd || !this.runCommand(cmd, 'undo')) return false;
    this.undoStack.pop();
    this.redoStack.push(cmd);
    this.scan();
    return true;
  }

  stepRedo(): boolean {
    const cmd = this.redoStack[this.redoStack.length - 1];
    if (!cmd || !this.runCommand(cmd, 'redo')) return false;
    this.redoStack.pop();
    this.undoStack.push(cmd);
    this.scan();
    return true;
  }

  resetHistory() {
    this.undoStack = [];
    this.redoStack = [];
    this.scan();
  }

  buildOps(): BuiltOps {
    if (!this.doc) return { ops: [], mode: 'write_html', changedCount: 0 };
    return buildOpsFromStack(this.undoStack, this.registry.elementOf, this.doc, this.registry.dynamic);
  }

  private withInternalMutation(fn: () => void) {
    this.registry.internalMutation = true;
    try {
      fn();
    } finally {
      this.registry.internalMutation = false;
    }
  }

  describeLayer(layer: LayerInfo): string {
    if ((layer.transform || 'none') !== 'none') return `${layer.transform}`;
    return `${layer.width}×${layer.height} · ${layer.position}`;
  }

  formatTransformSummary(el: HTMLElement | null): string {
    if (!el) return '';
    const t = el.style.transform || '';
    return t ? t.replace(/\s+/g, ' ').slice(0, 90) : '无位移';
  }

  formatDelta(value: number): string {
    return fmtNum(value);
  }
}
