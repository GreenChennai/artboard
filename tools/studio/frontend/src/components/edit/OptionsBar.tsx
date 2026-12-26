import React from 'react';
import { Eye, EyeOff, Layers, Minus, PanelRight, Plus, Redo2, Save, Undo2 } from 'lucide-react';
import type { LayerInfo } from '../../lib/layers';
import { NumField } from './NumField';

export interface DetectedArtboard {
  id: string;
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

interface Props {
  selectedLayer: LayerInfo | null;
  selectedCount: number;
  rect: { x: number; y: number; width: number; height: number } | null;
  htmlFiles?: Array<{ rel_path: string; name: string }>;
  activeHtml?: string;
  onSelectHtml?: (relPath: string) => void;
  artboards?: DetectedArtboard[];
  activeArtboardId?: string;
  onSelectArtboard?: (boardId: string) => void;
  zoom: number;
  autoFit: boolean;
  canUndo: boolean;
  canRedo: boolean;
  saving: boolean;
  cleanMode: boolean;
  mobilePanel: 'none' | 'layers' | 'inspector';
  onMoveTo: (field: 'x' | 'y', value: number) => void;
  onSize: (field: 'w' | 'h', value: number) => void;
  onZoomFit: () => void;
  onZoomActual: () => void;
  onZoomStep: (dir: 1 | -1) => void;
  onZoomSet: (value: number) => void;
  onUndo: () => void;
  onRedo: () => void;
  onSave: () => void;
  onSaveRender: () => void;
  onToggleClean: () => void;
  onOpenDrawer: (panel: 'layers' | 'inspector') => void;
}

const PRESETS = [25, 50, 100, 150, 200];

export const OptionsBar: React.FC<Props> = ({
  selectedLayer, selectedCount, rect, htmlFiles = [], activeHtml = '', onSelectHtml,
  artboards = [], activeArtboardId = 'all', onSelectArtboard,
  zoom, autoFit, canUndo, canRedo, saving, cleanMode, mobilePanel,
  onMoveTo, onSize, onZoomFit, onZoomActual, onZoomStep, onZoomSet, onUndo, onRedo, onSave, onSaveRender,
  onToggleClean, onOpenDrawer,
}) => {
  const pct = Math.round(zoom * 100);
  const selectable = Boolean(selectedLayer) && !selectedLayer?.readonlyReason && selectedCount === 1;
  const zoomValue = autoFit ? 'fit' : String(pct);
  const customPct = !autoFit && !PRESETS.includes(pct) ? pct : null;
  const name = selectedCount > 1
    ? `已多选 ${selectedCount} 个图层`
    : selectedLayer ? selectedLayer.label : '未选中元素';

  return (
    <div className="edit-optionsbar" data-testid="edit-optionsbar" role="toolbar" aria-label="工具选项条">
      <div className="opt-group">
        <button
          type="button"
          className="btn btn-secondary btn-sm narrow-only"
          onClick={() => onOpenDrawer('inspector')}
          data-testid="drawer-inspector"
          title="打开属性面板"
        >
          <PanelRight size={15} /> 属性
        </button>
        <button
          type="button"
          className="btn btn-secondary btn-sm narrow-only"
          onClick={() => onOpenDrawer('layers')}
          data-testid="drawer-layers"
          title="打开图层面板"
        >
          <Layers size={15} /> 图层
        </button>
      </div>

      {htmlFiles.length > 1 && onSelectHtml && (
        <>
          <select
            className="select-input opt-file-select"
            aria-label="切换工程文件"
            title="切换当前项目内的 HTML 工程文件"
            value={activeHtml}
            onChange={(e) => onSelectHtml(e.target.value)}
          >
            {htmlFiles.map((f) => (
              <option key={f.rel_path} value={f.rel_path}>{f.rel_path}</option>
            ))}
          </select>
          <span className="opt-sep" />
        </>
      )}
      {artboards.length > 1 && onSelectArtboard && (
        <>
          <select
            className="select-input opt-board-select"
            aria-label="切换画板"
            title="定位到文档内的指定画板"
            value={activeArtboardId}
            onChange={(e) => onSelectArtboard(e.target.value)}
          >
            <option value="all">全部画板 ({artboards.length})</option>
            {artboards.map((b, idx) => (
              <option key={b.id} value={b.id}>
                画板 {idx + 1} · {b.label} ({Math.round(b.width)}×{Math.round(b.height)})
              </option>
            ))}
          </select>
          <span className="opt-sep" />
        </>
      )}

      <span className="opt-name" data-testid="selected-name" title={name}>
        <span className="opt-name-text">{name}</span>
      </span>
      <span className="opt-sep opt-sep-opt" />

      {selectedCount <= 1 && (
        <div className="opt-group opt-box-group">
          <NumField label="X" value={rect?.x ?? null} disabled={!selectable} testId="opt-x" onCommit={(v) => onMoveTo('x', v)} />
          <NumField label="Y" value={rect?.y ?? null} disabled={!selectable} testId="opt-y" onCommit={(v) => onMoveTo('y', v)} />
          <NumField label="W" value={rect?.width ?? null} disabled={!selectable} testId="opt-w" onCommit={(v) => onSize('w', v)} />
          <NumField label="H" value={rect?.height ?? null} disabled={!selectable} testId="opt-h" onCommit={(v) => onSize('h', v)} />
        </div>
      )}
      <span className="opt-sep opt-sep-opt" />

      <div className="opt-group" role="group" aria-label="画布缩放">
        <button type="button" className="btn btn-secondary opt-btn" aria-label="缩小 (Ctrl+-)" title="缩小 (Ctrl+-)" onClick={() => onZoomStep(-1)}>
          <Minus size={15} />
        </button>
        <select
          className="select-input opt-zoom-select"
          aria-label="缩放下拉"
          data-testid="edit-zoom-select"
          value={zoomValue}
          onChange={(e) => {
            if (e.target.value === 'fit') onZoomFit();
            else onZoomSet(Number(e.target.value) / 100);
          }}
        >
          <option value="fit">适屏 Ctrl+0</option>
          <option value="100">100% Ctrl+1</option>
          {customPct != null && <option value={String(customPct)}>{customPct}%</option>}
          {PRESETS.filter((v) => v !== 100).map((v) => (
            <option key={v} value={String(v)}>{v}%</option>
          ))}
        </select>
        <button type="button" className="btn btn-secondary opt-btn" aria-label="放大 (Ctrl+=)" title="放大 (Ctrl+=)" onClick={() => onZoomStep(1)}>
          <Plus size={15} />
        </button>
        <span className="opt-zoom-readout" data-testid="edit-zoom-readout">{pct}%</span>
      </div>

      <span className="opt-spacer" />

      <div className="opt-group opt-history">
        <button type="button" className="btn btn-secondary opt-btn" disabled={!canUndo} onClick={onUndo} title="撤销 (Ctrl+Z)" aria-label="撤销 (Ctrl+Z)" data-testid="edit-undo">
          <Undo2 size={15} />
        </button>
        <button type="button" className="btn btn-secondary opt-btn" disabled={!canRedo} onClick={onRedo} title="重做 (Ctrl+Shift+Z)" aria-label="重做 (Ctrl+Shift+Z)" data-testid="edit-redo">
          <Redo2 size={15} />
        </button>
        <button type="button" className="btn btn-secondary opt-btn-wide opt-render-btn" disabled={saving} onClick={onSaveRender} title="保存并请求按当前修订重渲 PNG" data-testid="edit-save-render">
          <Save size={15} /> 渲染
        </button>
        <button type="button" className="btn btn-primary opt-btn-wide" disabled={saving} onClick={onSave} title="保存修改 (Ctrl+S)" data-testid="edit-save">
          <Save size={15} /> 保存
        </button>
      </div>
      <button
        type="button"
        className={`btn btn-secondary opt-btn-wide ${cleanMode ? 'is-active' : ''}`}
        onClick={onToggleClean}
        aria-pressed={cleanMode}
        title="净屏预览：隐藏工具条与停靠面板 (Tab)"
        data-testid="opt-clean-toggle"
      >
        {cleanMode ? <EyeOff size={15} /> : <Eye size={15} />}
        <span>净屏</span>
      </button>
    </div>
  );
};
