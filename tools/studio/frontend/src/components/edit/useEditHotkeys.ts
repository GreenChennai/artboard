import { useEffect, useRef } from 'react';
import type { EditController } from '../../lib/editController';
import type { NotifyTone } from '../../types';
import type { EditTool } from './ToolStrip';

interface HotkeyOptions {
  controller: EditController;
  spaceHeld: boolean;
  setSpaceHeld: (held: boolean) => void;
  setTool: (tool: EditTool) => void;
  mobilePanel: 'none' | 'layers' | 'inspector';
  setMobilePanel: (panel: 'none' | 'layers' | 'inspector') => void;
  isTextEditing: () => boolean;
  onToggleClean: () => void;
  onSave: () => void;
  onZoomFit: () => void;
  onZoomActual: () => void;
  onZoomStep: (dir: 1 | -1) => void;
  toast: (message: string, tone?: NotifyTone) => void;
}

/**
 * PS / AI-style keyboard system for the light editor.
 * Inputs, selects, textareas and the inline text editor yield all shortcuts untouched.
 */
export function useEditHotkeys(opts: HotkeyOptions): void {
  const ref = useRef(opts);
  ref.current = opts;

  useEffect(() => {
    const isTypingTarget = (target: EventTarget | null): boolean => {
      const el = target as HTMLElement | null;
      if (!el || !el.tagName) return false;
      return el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' ||
        el.tagName === 'SELECT' || el.isContentEditable === true;
    };

    const onKeyDown = (e: KeyboardEvent) => {
      const p = ref.current;
      if (isTypingTarget(e.target) || p.isTextEditing()) return;

      if (e.code === 'Space') {
        if (!e.ctrlKey && !e.metaKey && !e.altKey) {
          e.preventDefault();
          const active = document.activeElement as HTMLElement | null;
          if (active && active.tagName === 'BUTTON') active.blur();
          if (!p.spaceHeld) p.setSpaceHeld(true);
        }
        return;
      }

      const mod = e.ctrlKey || e.metaKey;
      const key = e.key.toLowerCase();
      if (mod) {
        if (key === 's') {
          e.preventDefault();
          p.onSave();
          return;
        }
        if (key === 'z') {
          e.preventDefault();
          const ok = e.shiftKey ? p.controller.stepRedo() : p.controller.stepUndo();
          if (!ok) p.toast(e.shiftKey ? '没有可重做的编辑' : '没有未保存的编辑可撤销', 'info');
          return;
        }
        if (key === 'y') {
          e.preventDefault();
          const ok = p.controller.stepRedo();
          if (!ok) p.toast('没有可重做的编辑', 'info');
          return;
        }
        if (key === '0') {
          e.preventDefault();
          p.onZoomFit();
          return;
        }
        if (key === '1') {
          e.preventDefault();
          p.onZoomActual();
          return;
        }
        if (key === '=' || key === '+') {
          e.preventDefault();
          p.onZoomStep(1);
          return;
        }
        if (key === '-') {
          e.preventDefault();
          p.onZoomStep(-1);
          return;
        }
        if (e.code === 'BracketRight' || key === ']' || key === '}') {
          e.preventDefault();
          const uid = p.controller.selectedUids[0];
          if (!uid) { p.toast('请先选中图层', 'warn'); return; }
          p.controller.reorder(uid, e.shiftKey ? 'top' : 'up');
          return;
        }
        if (e.code === 'BracketLeft' || key === '[' || key === '{') {
          e.preventDefault();
          const uid = p.controller.selectedUids[0];
          if (!uid) { p.toast('请先选中图层', 'warn'); return; }
          p.controller.reorder(uid, e.shiftKey ? 'bottom' : 'down');
          return;
        }
        return;
      }

      if (e.key === 'Tab') {
        e.preventDefault();
        p.onToggleClean();
        return;
      }
      if (!e.altKey && !e.shiftKey) {
        if (key === 'v') { p.setTool('select'); return; }
        if (key === 't') { p.setTool('text'); return; }
        if (key === 'h') { p.setTool('hand'); return; }
        if (key === 'z') { p.setTool('zoom'); return; }
      }
      if (e.key.startsWith('Arrow') && p.controller.selectedUids.length) {
        if (e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown') && p.controller.selectedUids.length === 1) {
          e.preventDefault();
          p.controller.reorder(p.controller.selectedUids[0], e.key === 'ArrowUp' ? 'up' : 'down');
          return;
        }
        const step = e.shiftKey ? 10 : 1;
        let dx = 0;
        let dy = 0;
        if (e.key === 'ArrowLeft') dx = -step;
        else if (e.key === 'ArrowRight') dx = step;
        else if (e.key === 'ArrowUp') dy = -step;
        else if (e.key === 'ArrowDown') dy = step;
        else return;
        e.preventDefault();
        p.controller.nudge(dx, dy);
        return;
      }
      if (e.key === 'Escape') {
        if (p.mobilePanel !== 'none') p.setMobilePanel('none');
        else if (p.controller.selectedUids.length) p.controller.select(null);
      }
    };

    const onKeyUp = (e: KeyboardEvent) => {
      if (e.code === 'Space') ref.current.setSpaceHeld(false);
    };
    const onBlur = () => ref.current.setSpaceHeld(false);

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    window.addEventListener('blur', onBlur);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
      window.removeEventListener('blur', onBlur);
    };
  }, []);
}
