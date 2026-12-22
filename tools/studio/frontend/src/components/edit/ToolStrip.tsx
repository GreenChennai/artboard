import React from 'react';
import { Code2, Hand, Magnet, Move, RotateCcw, Type, ZoomIn, type LucideProps } from 'lucide-react';

export type EditTool = 'select' | 'text' | 'hand' | 'zoom';

interface Props {
  tool: EditTool;
  spaceHeld: boolean;
  snapEnabled: boolean;
  showFullDom: boolean;
  onTool: (tool: EditTool) => void;
  onToggleSnap: () => void;
  onToggleFullDom: () => void;
  onResetView: () => void;
}

const TOOLS: Array<{ id: EditTool; label: string; key: string; icon: React.ComponentType<LucideProps> }> = [
  { id: 'select', label: '选择 / 移动工具', key: 'V', icon: Move },
  { id: 'text', label: '文字编辑工具', key: 'T', icon: Type },
  { id: 'hand', label: '抓手平移工具（按住 Space 临时切换）', key: 'H', icon: Hand },
  { id: 'zoom', label: '缩放工具（Alt+单击缩小）', key: 'Z', icon: ZoomIn },
];

export const ToolStrip: React.FC<Props> = ({
  tool, spaceHeld, snapEnabled, showFullDom, onTool, onToggleSnap, onToggleFullDom, onResetView,
}) => (
  <aside className="edit-toolstrip" aria-label="轻编辑工具栏" data-testid="edit-toolstrip">
    {TOOLS.map((item) => {
      const Icon = item.icon;
      const active = spaceHeld ? item.id === 'hand' : tool === item.id;
      return (
        <button
          key={item.id}
          type="button"
          className={`ps-tool-btn ${active ? 'active' : ''} ${spaceHeld && item.id === 'hand' ? 'is-space' : ''}`}
          aria-pressed={active}
          aria-label={`${item.label} (${item.key})`}
          title={`${item.label} (${item.key})`}
          data-testid={`tool-${item.id}`}
          onClick={() => onTool(item.id)}
        >
          <Icon size={18} />
          <span className="ps-tool-key">{item.key}</span>
        </button>
      );
    })}
    <div className="toolstrip-sep" />
    <button
      type="button"
      className={`ps-tool-btn ${snapEnabled ? 'toggle-on' : ''}`}
      aria-pressed={snapEnabled}
      aria-label="参考线磁吸开关"
      title={`参考线磁吸：${snapEnabled ? '开启' : '关闭'}（拖动时按住 Alt 可临时关闭）`}
      data-testid="tool-snap"
      onClick={onToggleSnap}
    >
      <Magnet size={18} />
    </button>
    <button
      type="button"
      className={`ps-tool-btn ${showFullDom ? 'toggle-on' : ''}`}
      aria-pressed={showFullDom}
      aria-label="显示完整 DOM 开关"
      title={`显示完整 DOM（高级）：${showFullDom ? '开启' : '关闭'}`}
      data-testid="tool-full-dom"
      onClick={onToggleFullDom}
    >
      <Code2 size={18} />
    </button>
    <button
      type="button"
      className="ps-tool-btn"
      aria-label="复位画布视角 (Ctrl+0)"
      title="复位画布视角 · 适屏 (Ctrl+0)"
      data-testid="tool-reset-view"
      onClick={onResetView}
    >
      <RotateCcw size={18} />
    </button>
  </aside>
);
