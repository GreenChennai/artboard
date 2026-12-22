import React from 'react';
import { Info, RotateCcw, SquarePen } from 'lucide-react';
import type { LayerInfo } from '../../lib/layers';
import { NumField } from './NumField';

type ReorderDir = 'up' | 'down' | 'top' | 'bottom';

interface Props {
  selectedLayers: LayerInfo[];
  formatTransform: (uid: string) => string;
  getRect: (uid: string) => { x: number; y: number; width: number; height: number } | null;
  onStartTextEdit: (uid: string) => void;
  onReorder: (uid: string, dir: ReorderDir) => void;
  onToggleVisible: (uid: string, visible: boolean) => void;
  onToggleLocked: (uid: string, locked: boolean) => void;
  onMoveTo: (field: 'x' | 'y', value: number) => void;
  onSize: (field: 'w' | 'h', value: number) => void;
  onServerUndo: () => void;
  serverUndoBusy: boolean;
}

export const InspectorPanel: React.FC<Props> = ({
  selectedLayers, formatTransform, getRect, onStartTextEdit, onReorder, onToggleVisible,
  onToggleLocked, onMoveTo, onSize, onServerUndo, serverUndoBusy,
}) => {
  const primary = selectedLayers[0];
  const rect = primary && selectedLayers.length === 1 ? getRect(primary.uid) : null;
  const editable = Boolean(primary) && !primary?.readonlyReason && selectedLayers.length === 1;
  return (
    <aside className="panel-column inspector-panel" data-testid="inspector-panel">
      <div className="panel-column-head">
        <div>
          <h2 className="panel-title">属性</h2>
          {selectedLayers.length > 1 && (
            <span className="panel-sub">已多选 {selectedLayers.length} 个图层</span>
          )}
        </div>
      </div>

      {selectedLayers.length === 0 && (
        <div className="empty-inline inspector-empty">
          <Info size={18} />
          <div>
            在舞台中点击元素，或从右下角图层选择。拖动可位移，双击文字可直接编辑；按 <kbd>?</kbd> 查看快捷键。
          </div>
        </div>
      )}

      {selectedLayers.length > 1 && (
        <div className="inspector-block">
          <div className="inspector-kv"><span>同父空间</span><strong>{primary.groupLabel}</strong></div>
          <div className="inspector-kv"><span>选中数量</span><strong>{selectedLayers.length}</strong></div>
          <ul className="selected-mini-list">
            {selectedLayers.map((l) => (
              <li key={l.uid}>{l.label} <span>{l.tag}</span></li>
            ))}
          </ul>
        </div>
      )}

      {primary && selectedLayers.length === 1 && (
        <>
          <div className="inspector-block">
            <div className="inspector-title-row">
              <strong className="inspector-title">{primary.label}</strong>
              <span className="badge">{primary.tag}</span>
              {primary.abId && <span className="badge accent">data-ab-id</span>}
            </div>
            {primary.readonlyReason ? (
              <div className="readonly-banner" role="status">
                <strong>只读 · 可批注</strong>
                <span>{primary.readonlyReason}</span>
              </div>
            ) : (
              <div className="writable-banner">可写回源稿 · 仅提交定点补丁</div>
            )}
            <div className="inspector-subtitle">位置与尺寸（px）</div>
            <div className="inspector-box-grid">
              <NumField label="X" value={rect?.x ?? null} disabled={!editable} testId="prop-x" onCommit={(v) => onMoveTo('x', v)} />
              <NumField label="Y" value={rect?.y ?? null} disabled={!editable} testId="prop-y" onCommit={(v) => onMoveTo('y', v)} />
              <NumField label="W" value={rect?.width ?? null} disabled={!editable} testId="prop-w" onCommit={(v) => onSize('w', v)} />
              <NumField label="H" value={rect?.height ?? null} disabled={!editable} testId="prop-h" onCommit={(v) => onSize('h', v)} />
            </div>
            <div className="inspector-kv"><span>所属组</span><strong>{primary.groupLabel}</strong></div>
            <div className="inspector-kv"><span>定位 / z-index</span><strong>{primary.position} · {primary.zIndex}</strong></div>
            <div className="inspector-kv"><span>当前变换</span><strong className="mono-wrap">{formatTransform(primary.uid)}</strong></div>
            {primary.ancestorStack && (
              <div className="inspector-kv">
                <span>所属层叠上下文</span>
                <strong>{primary.ancestorStack.label} · {primary.ancestorStack.reasons.join(' / ')}</strong>
              </div>
            )}
            {primary.selfStackReasons.length > 0 && (
              <div className="inspector-kv">
                <span>自身层叠上下文</span>
                <strong>{primary.selfStackReasons.join(' / ')}</strong>
              </div>
            )}
          </div>

          <div className="inspector-block">
            <div className="inspector-subtitle">快捷操作</div>
            <div className="inspector-actions-grid">
              {primary.canEditText && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => onStartTextEdit(primary.uid)} title="仅修改目标文本节点，保留行内强调 (T)">
                  <SquarePen size={14} /> 编辑文字
                </button>
              )}
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onReorder(primary.uid, 'up')} title="上移一层 (Ctrl+])">上移一层</button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onReorder(primary.uid, 'down')} title="下移一层 (Ctrl+[)">下移一层</button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onReorder(primary.uid, 'top')} title="置顶 (Ctrl+Shift+])">置顶</button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onReorder(primary.uid, 'bottom')} title="置底 (Ctrl+Shift+[)">置底</button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onToggleVisible(primary.uid, !primary.visible)}>
                {primary.visible ? '隐藏图层' : '显示图层'}
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onToggleLocked(primary.uid, !primary.locked)}>
                {primary.locked ? '解锁图层' : '锁定图层'}
              </button>
            </div>
          </div>
        </>
      )}

      <div className="inspector-block inspector-footer">
        <div className="inspector-subtitle">服务端修订</div>
        <div className="inspector-hint">撤销最近一次已保存修订（生成新 revision，可追溯）。</div>
        <button type="button" className="btn btn-secondary btn-sm server-undo-btn" disabled={serverUndoBusy} onClick={onServerUndo} title="调用 /api/patch/undo 撤销上次已保存修订">
          <RotateCcw size={14} /> {serverUndoBusy ? '撤销中…' : '撤销上次已保存修订'}
        </button>
      </div>
    </aside>
  );
};
