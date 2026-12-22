export interface MoveChange {
  uid: string;
  before: string;
  after: string;
}

export type EditCommand =
  | { type: 'move'; changes: MoveChange[] }
  | { type: 'text'; uid: string; node: Text; before: string; after: string }
  | { type: 'visibility'; uid: string; before: string | null; after: string | null }
  | { type: 'lock' | 'rename'; uid: string; before: string | null; after: string | null }
  | { type: 'box'; uid: string; prop: 'width' | 'height'; before: string; after: string }
  | { type: 'reorder'; parent: Element; element: Element; before: ChildNode | null; after: ChildNode | null };

export function collectChangedElements(stack: EditCommand[], elementOf: Map<string, Element>): Element[] {
  const elements = new Set<Element>();
  for (const cmd of stack) {
    if (cmd.type === 'reorder') elements.add(cmd.parent);
    for (const uid of commandAffectedUids(cmd)) {
      const el = elementOf.get(uid);
      if (!el) throw new Error('图层已移除，请检查草稿后再保存');
      elements.add(el);
    }
  }
  return Array.from(elements);
}

export function applyCommand(cmd: EditCommand, direction: 'undo' | 'redo', elementOf: Map<string, Element>) {
  const pick = <T>(change: { before: T; after: T }) => direction === 'undo' ? change.before : change.after;
  if (cmd.type === 'move') {
    for (const change of cmd.changes) {
      const el = elementOf.get(change.uid) as HTMLElement | undefined;
      if (el) el.style.transform = pick(change);
    }
  } else if (cmd.type === 'text') {
    cmd.node.nodeValue = pick(cmd);
  } else if (cmd.type === 'reorder') {
    const next = pick(cmd);
    if (cmd.element.parentElement !== cmd.parent || (next && next.parentNode !== cmd.parent)) return false;
    cmd.parent.insertBefore(cmd.element, next);
  } else {
    const el = elementOf.get(cmd.uid) as HTMLElement | undefined;
    if (!el) return false;
    if (cmd.type === 'box') {
      el.style[cmd.prop] = pick(cmd);
    } else {
      const attr = cmd.type === 'lock' ? 'data-ab-locked' : cmd.type === 'rename' ? 'data-ab-name' : 'data-ab-hidden';
      const value = pick(cmd);
      if (cmd.type === 'visibility') {
        // Keep the original inline declaration across save/reopen. Preserve flow
        // (especially flex/grid) and never expose an author-hidden ancestor.
        const saved = cmd.before ?? cmd.after ?? '';
        if (value !== null) el.style.setProperty('visibility', 'hidden', 'important');
        else if (saved) el.style.setProperty('visibility', saved.replace(/ !important$/, ''), saved.endsWith(' !important') ? 'important' : '');
        else el.style.removeProperty('visibility');
      }
      if (value === null) el.removeAttribute(attr);
      else el.setAttribute(attr, value);
    }
  }
  return true;
}

export function commandAffectedUids(cmd: EditCommand): string[] {
  if (cmd.type === 'move') return cmd.changes.map(c => c.uid);
  if (cmd.type === 'reorder') return [];
  return [cmd.uid];
}
