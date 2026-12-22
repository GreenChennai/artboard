import React, { useMemo, useState } from 'react';
import {
  ArrowDownToLine, ArrowUpToLine, ChevronDown, ChevronUp, Eye, EyeOff, Image as ImageIcon, Layers, Lock, LockOpen,
  MoveDown, MoveUp, Search, Type,
} from 'lucide-react';
import type { LayerInfo } from '../../lib/layers';
import type { EditController } from '../../lib/editController';

type ReorderDir = 'up' | 'down' | 'top' | 'bottom';

interface Props {
  controller: EditController;
  layers: LayerInfo[];
  selectedUids: string[];
  showFullDom: boolean;
  onToggleFullDom: (value: boolean) => void;
  onSelect: (uid: string, additive: boolean) => void;
  onReorder: (uid: string, dir: ReorderDir) => void;
  onToggleVisible: (uid: string, visible: boolean) => void;
  onToggleLocked: (uid: string, locked: boolean) => void;
}

function layerIcon(layer: LayerInfo) {
  if (layer.kind === 'text') return <Type size={15} />;
  if (layer.kind === 'image') return <ImageIcon size={15} />;
  if (layer.kind === 'anchor') return <Layers size={15} />;
  return <span className="layer-tag">{layer.tag.slice(0, 3)}</span>;
}

export const LayerPanel: React.FC<Props> = ({
  layers, selectedUids, showFullDom, onToggleFullDom, onSelect, onReorder,
  controller, onToggleVisible, onToggleLocked,
}) => {
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<string | null>(null);
  const dragging = React.useRef<string | null>(null);
  const [drop, setDrop] = useState<{ uid: string; above: boolean; error: string | null } | null>(null);
  const endDrag = () => {
    dragging.current = null;
    setDrop(null);
    controller.hover(null);
  };
  const dropAt = (event: React.DragEvent<HTMLDivElement>, uid: string, commit: boolean) => {
    const source = dragging.current;
    if (!source) return;
    event.preventDefault();
    const box = event.currentTarget.getBoundingClientRect();
    const above = event.clientY <= box.top + box.height / 2;
    const error = controller.insertionError(source, uid, above);
    if (commit) {
      endDrag();
      if (controller.insertLayer(source, uid, above)) onSelect(source, false);
      return;
    }
    event.dataTransfer.dropEffect = error ? 'none' : 'move';
    if (drop?.uid !== uid || drop.above !== above || drop.error !== error) setDrop({ uid, above, error });
  };
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return layers;
    return layers.filter((l) =>
      l.label.toLowerCase().includes(q) || l.abId.toLowerCase().includes(q) ||
      l.tag.toLowerCase().includes(q) || l.groupLabel.toLowerCase().includes(q),
    );
  }, [layers, query]);
  // 视觉堆叠顺序：DOM 中靠后的元素显示在视觉上方，图层面板顶部即最上层（PS/AI 习惯）。
  const visualOrder = useMemo(() => filtered.slice().reverse(), [filtered]);
  const primary = selectedUids[0] || '';
  const canMove = Boolean(primary);

  return (
    <aside className="panel-column layer-panel" data-testid="layer-panel" aria-label="图层面板">
      <div className="layer-head">
        <div className="layer-title-row">
          <h2 className="panel-title">图层</h2>
          {controller.soloUid
            ? <button type="button" className="layer-solo" data-testid="layer-solo-exit" onClick={() => controller.toggleSolo(controller.soloUid!)}>退出独显</button>
            : <span className="layer-count">Alt + 眼睛独显</span>}
          <span className="layer-count" data-testid="layer-count">{layers.length} 个节点</span>
        </div>
        <div className="search-box layer-search">
          <Search size={15} aria-hidden="true" />
          <input
            className="input search-input input-sm"
            placeholder="筛选图层 / data-ab-id / 组…"
            aria-label="筛选图层"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        {drop?.error ? <div className="layer-drop-error" role="status">{drop.error}</div> : <label className="toggle-row">
          <input type="checkbox" checked={showFullDom} onChange={(e) => onToggleFullDom(e.target.checked)} />
          <span>显示完整 DOM（高级）</span>
        </label>}
      </div>

      <div className="layer-tree" role="tree" aria-label="图层树">
        {visualOrder.length === 0 ? (
          <div className="empty-inline">{query ? '没有匹配的图层' : '画布中暂无可识别图层'}</div>
        ) : visualOrder.map((layer) => {
          const active = selectedUids.includes(layer.uid);
          return (
            <div
              key={layer.uid}
              role="treeitem"
              aria-level={layer.depth + 1}
              aria-selected={active}
              className={`layer-row ${active ? 'active' : ''} ${layer.abId ? 'is-anchor' : ''} ${!layer.visible ? 'is-hidden' : ''} ${layer.readonlyReason ? 'is-readonly' : ''}`}
              style={{ paddingLeft: 6 + layer.depth * 12 }}
              tabIndex={0}
              data-layer-uid={layer.uid}
              data-ab-id={layer.abId || undefined}
              data-layer-label={layer.label}
              title="双击重命名 · 拖动或 Alt + ↑/↓ 同层排序"
              data-solo={controller.soloUid === layer.uid}
              data-in-view={controller.inView(layer.uid)}
              draggable={editing !== layer.uid && !layer.readonlyReason}
              onDragStart={e => {
                dragging.current = layer.uid;
                e.dataTransfer.effectAllowed = 'move';
                e.dataTransfer.setData('application/x-artboard-layer', layer.uid);
                controller.hover(null);
              }}
              onDragOver={e => dropAt(e, layer.uid, false)}
              onDragLeave={e => {
                if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDrop(null);
              }}
              onDrop={e => dropAt(e, layer.uid, true)}
              onDragEnd={endDrag}
              onPointerEnter={() => { if (!dragging.current) controller.hover(layer.uid); }}
              onPointerLeave={() => controller.hover(null)}
              onClick={(e) => onSelect(layer.uid, e.shiftKey)}
              onDoubleClick={e => {
                if ((e.target as Element).closest('button,input')) return;
                if (layer.readonlyReason) controller.toast(layer.readonlyReason, 'warn');
                else setEditing(layer.uid);
              }}
              onKeyDown={(e) => {
                if (e.target !== e.currentTarget) return;
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelect(layer.uid, e.shiftKey);
                  return;
                }
                if (!e.altKey || (e.key !== 'ArrowUp' && e.key !== 'ArrowDown')) return;
                e.preventDefault();
                e.stopPropagation();
                if (!active) onSelect(layer.uid, false);
                onReorder(layer.uid, e.key === 'ArrowUp' ? 'up' : 'down');
              }}
            >
              {drop?.uid === layer.uid && <span className="layer-insertion" data-testid="layer-insertion" data-valid={!drop.error} data-side={drop.above ? 'above' : 'below'} />}
              <button
                type="button"
                className="row-eye-btn"
                title={`${layer.visible ? '隐藏图层' : '显示图层'} · Alt + 单击切换独显（仅预览）`}
                aria-label={layer.visible ? '隐藏图层' : '显示图层'}
                onClick={(e) => {
                  e.stopPropagation();
                  if (e.altKey) controller.toggleSolo(layer.uid);
                  else {
                    if (controller.soloUid) controller.toggleSolo(controller.soloUid);
                    else onToggleVisible(layer.uid, !layer.visible);
                  }
                }}
              >
                {layer.visible && controller.inView(layer.uid) ? <Eye size={15} /> : <EyeOff size={15} />}
              </button>
              <span className="layer-icon">{layerIcon(layer)}</span>
              <div className="layer-main">
                <div className="layer-name-line">
                  {editing === layer.uid ? <input type="text" className="layer-rename" data-testid="layer-rename" aria-label="图层名称"
                    autoFocus defaultValue={layer.label} maxLength={100} onFocus={e => e.currentTarget.select()}
                    onClick={e => e.stopPropagation()}
                    onBlur={e => {
                      setEditing(null);
                      if (!e.currentTarget.dataset.cancel) controller.rename(layer.uid, e.currentTarget.value);
                    }}
                    onKeyDown={e => {
                      e.stopPropagation();
                      if (e.nativeEvent.isComposing || !['Escape', 'Enter'].includes(e.key)) return;
                      e.preventDefault();
                      if (e.key === 'Escape') e.currentTarget.dataset.cancel = 'true';
                      e.currentTarget.closest<HTMLElement>('.layer-row')?.focus({ preventScroll: true });
                    }}
                  /> : <span className="layer-name" title={layer.label}>{layer.label}</span>}
                </div>
                <div className="layer-sub">
                  <span className="layer-sub-text">
                    {layer.tag}
                    {layer.groupLabel && layer.groupLabel !== '根层' ? ` · 组 ${layer.groupLabel}` : ''}
                    {layer.locked ? ' · 已锁定' : ''}
                    {!layer.visible ? ' · 已隐藏' : ''}
                    {layer.readonlyReason ? ` · ${layer.readonlyReason}` : ''}
                  </span>
                  {layer.abId && <span className="layer-pill">ab-id</span>}
                  {layer.selfStackReasons.length > 0 && (
                    <span className="layer-pill stack" title={layer.selfStackReasons.join(' / ')}>层叠上下文</span>
                  )}
                </div>
              </div>
              <div className="layer-actions" onClick={(e) => e.stopPropagation()}>
                <button type="button" className="icon-btn" title="同层上移 (Ctrl+])" aria-label="同层上移" onClick={() => onReorder(layer.uid, 'up')}>
                  <ChevronUp size={14} />
                </button>
                <button type="button" className="icon-btn" title="同层下移 (Ctrl+[)" aria-label="同层下移" onClick={() => onReorder(layer.uid, 'down')}>
                  <ChevronDown size={14} />
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  title={layer.locked ? '解锁图层' : '锁定图层'}
                  aria-label={layer.locked ? '解锁图层' : '锁定图层'}
                  onClick={() => onToggleLocked(layer.uid, !layer.locked)}
                >
                  {layer.locked ? <Lock size={14} /> : <LockOpen size={14} />}
                </button>
              </div>
            </div>
          );
        })}
      </div>

      <div className="layer-footer" role="toolbar" aria-label="图层顺序操作">
        <button type="button" className="layer-move-btn" disabled={!canMove} onClick={() => onReorder(primary, 'up')} title="上移一层 (Ctrl+])" data-testid="layer-move-up">
          <MoveUp size={15} /> 上移
        </button>
        <button type="button" className="layer-move-btn" disabled={!canMove} onClick={() => onReorder(primary, 'down')} title="下移一层 (Ctrl+[)" data-testid="layer-move-down">
          <MoveDown size={15} /> 下移
        </button>
        <button type="button" className="layer-move-btn" disabled={!canMove} onClick={() => onReorder(primary, 'top')} title="置顶 (Ctrl+Shift+])" data-testid="layer-move-top">
          <ArrowUpToLine size={15} /> 置顶
        </button>
        <button type="button" className="layer-move-btn" disabled={!canMove} onClick={() => onReorder(primary, 'bottom')} title="置底 (Ctrl+Shift+[)" data-testid="layer-move-bottom">
          <ArrowDownToLine size={15} /> 置底
        </button>
      </div>
    </aside>
  );
};
