import React from 'react';
import { Check, Copy, MapPin, MessageSquarePlus, Move, RotateCcw, Square, Trash2 } from 'lucide-react';
import type { VisualAnnotation } from '../../types';
import { annotationNote, getAnnotationShape, kindLabel, statusLabel } from '../../lib/annotations';
import type { AnnDraft, AnnTool } from './lightboxTypes';

interface Props {
  tool: AnnTool;
  onToolChange: (tool: AnnTool) => void;
  draft: AnnDraft;
  note: string;
  onNoteChange: (v: string) => void;
  onSubmit: () => void;
  onClearDraft: () => void;
  filter: 'open' | 'needs_review' | 'resolved';
  onFilterChange: (f: 'open' | 'needs_review' | 'resolved') => void;
  allAnnotations: VisualAnnotation[];
  visibleAnnotations: VisualAnnotation[];
  activeAnnId: string | null;
  onCardSelect: (id: string) => void;
  registerCard: (id: string, el: HTMLDivElement | null) => void;
  onToggleResolved: (a: VisualAnnotation) => void;
  onDelete: (a: VisualAnnotation) => void;
  onReconcile: () => void;
  onCopyForAi: () => void;
  saving: boolean;
  error?: string | null;
}

const QUICK_TAGS = ['字号排版', '配色对比', '位置微调', '换图材质', '文案修改'];

function draftHint(tool: AnnTool, draft: AnnDraft): string {
  if (tool === 'off') return '点选下方「点标 / 框选 / 位移」，在左侧画面圈出要修改的位置。';
  if (tool === 'pin') return draft ? '已标记点位，写下修改要求后保存（Ctrl+Enter）。' : '点标模式：直接点击左侧画面任意位置。';
  if (tool === 'box') return draft ? '已框选区域，写下修改要求后保存（Ctrl+Enter）。' : '框选模式：在左侧画面拖出一个矩形区域。';
  return draft ? '已生成位移目标，写下修改要求后保存（Ctrl+Enter）。' : '位移模式：在左侧画面从元素起点拖到目标位置。';
}

export const LightboxPanel: React.FC<Props> = ({
  tool, onToolChange, draft, note, onNoteChange, onSubmit, onClearDraft, filter, onFilterChange,
  allAnnotations, visibleAnnotations, activeAnnId, onCardSelect, registerCard,
  onToggleResolved, onDelete, onReconcile, onCopyForAi, saving, error,
}) => {
  const counts = {
    open: allAnnotations.filter((a) => a.status === 'open').length,
    needs_review: allAnnotations.filter((a) => a.status === 'needs_review').length,
    resolved: allAnnotations.filter((a) => a.status === 'resolved').length,
  };
  const pendingTotal = counts.open + counts.needs_review;
  const canSubmit = Boolean(draft) && note.trim().length > 0 && !saving;

  const appendTag = (tag: string) => {
    const prefix = `[${tag}] `;
    if (note.includes(prefix)) return;
    onNoteChange(note.trim() ? `${prefix}${note}` : prefix);
  };

  return (
    <aside className="lb-panel" aria-label="批注与审阅面板">
      <div className="lb-panel-head">
        <div className="lb-panel-title">
          <MessageSquarePlus size={15} />
          <strong>AI 视觉批注</strong>
          {pendingTotal > 0 && <span className="badge accent">{pendingTotal} 条待改</span>}
        </div>
        <button
          type="button"
          className="btn btn-soft btn-xs"
          onClick={onCopyForAi}
          disabled={pendingTotal === 0}
          data-testid="ann-copy-ai-btn"
          title="将当前图片全部未解决批注格式化为修改指令并复制到剪贴板，可直接发给 AI"
        >
          <Copy size={12} /> 复制给 AI
        </button>
      </div>

      <div className="lb-panel-section">
        <div className="lb-composer-card">
          <div className="lb-tool-row" role="toolbar" aria-label="批注绘制工具">
            {([
              ['pin', '点标', MapPin],
              ['box', '框选', Square],
              ['move', '位移', Move],
            ] as const).map(([id, label, Icon]) => (
              <button
                key={id}
                type="button"
                className={`tool-btn ${tool === id ? 'active' : ''}`}
                aria-pressed={tool === id}
                data-testid={`ann-tool-${id}`}
                onClick={() => onToolChange(tool === id ? 'off' : id)}
              >
                <Icon size={13} /> {label}
              </button>
            ))}
          </div>
          <p className="lb-hint">
            {draftHint(tool, draft)} <kbd>Esc</kbd> 取消
          </p>
          {tool !== 'off' && (
            <div className="lb-annot-form">
              <div className="lb-quick-chips" aria-label="快捷批注标签">
                {QUICK_TAGS.map((tag) => (
                  <button
                    key={tag}
                    type="button"
                    className="lb-chip"
                    onClick={() => appendTag(tag)}
                  >
                    {tag}
                  </button>
                ))}
              </div>
              <textarea
                className="textarea"
                rows={3}
                placeholder="描述哪里不满意、希望 AI 怎么改…（如：标题字号加大 20%，往左上移 30px）"
                aria-label="批注说明"
                value={note}
                onChange={(e) => onNoteChange(e.target.value)}
                onKeyDown={(e) => {
                  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && canSubmit) {
                    e.preventDefault();
                    onSubmit();
                  }
                }}
                data-testid="ann-note-input"
              />
              <div className="lb-form-actions">
                <button type="button" className="btn btn-primary btn-sm" disabled={!canSubmit} onClick={onSubmit} data-testid="ann-save-btn">
                  {saving ? '保存中…' : '保存批注'}
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={onClearDraft}>清除选区</button>
              </div>
            </div>
          )}
        </div>
        {error && <div className="inline-error" role="alert">{error}</div>}
      </div>

      <div className="lb-annot-list-head">
        <div className="lb-list-toolbar">
          <div className="segmented segmented-compact" role="tablist" aria-label="批注状态筛选">
            {([
              ['open', '待改'], ['needs_review', '待复核'], ['resolved', '已解决'],
            ] as const).map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={filter === key}
                className={`segmented-btn ${filter === key ? 'active' : ''}`}
                onClick={() => onFilterChange(key)}
                data-testid={`ann-filter-${key}`}
              >
                {label} <span className="tab-count">{counts[key]}</span>
              </button>
            ))}
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-xs lb-reconcile-inline"
            onClick={onReconcile}
            title="把旧修订未解决批注对账标记为待复核"
          >
            对账
          </button>
        </div>
      </div>

      <div className="lb-cards">
        {visibleAnnotations.length === 0 ? (
          <div className="empty-inline">
            {filter === 'open'
              ? '暂无待改批注。选择上方「点标 / 框选 / 位移」，直接在画面标注需要 AI 修改的位置。'
              : '当前筛选下暂无批注。'}
          </div>
        ) : visibleAnnotations.map((a, idx) => {
          const noteText = annotationNote(a);
          const shape = getAnnotationShape(a);
          const coordText = shape.pin
            ? `点 (${(shape.pin.x * 100).toFixed(1)}%, ${(shape.pin.y * 100).toFixed(1)}%)`
            : shape.box
              ? `框 [${(shape.box.x * 100).toFixed(1)}%, ${(shape.box.y * 100).toFixed(1)}% · ${(shape.box.w * 100).toFixed(1)}%×${(shape.box.h * 100).toFixed(1)}%]`
              : shape.move
                ? `位移 (${(shape.move.fromX * 100).toFixed(1)}%, ${(shape.move.fromY * 100).toFixed(1)}%) → (${(shape.move.toX * 100).toFixed(1)}%, ${(shape.move.toY * 100).toFixed(1)}%)`
                : '无坐标';
          return (
            <div
              key={a.id}
              ref={(el) => registerCard(a.id, el)}
              className={`ann-card ${activeAnnId === a.id ? 'active' : ''} status-${a.status}`}
              role="button"
              tabIndex={0}
              data-ann-id={a.id}
              data-ann-status={a.status}
              onClick={() => onCardSelect(a.id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onCardSelect(a.id); }
              }}
            >
              <div className="ann-card-top">
                <span className="ann-index">#{idx + 1}</span>
                <span className={`badge ann-kind kind-${a.kind}`}>{kindLabel(a.kind)}</span>
                <span className={`badge status-${a.status}`}>{statusLabel(a.status)}</span>
                <div className="ann-card-actions" onClick={(e) => e.stopPropagation()}>
                  <button
                    type="button"
                    className="btn btn-ghost btn-icon btn-xs"
                    title={a.status === 'resolved' ? '重新打开' : '标记已解决'}
                    aria-label={a.status === 'resolved' ? '重新打开批注' : '标记批注已解决'}
                    onClick={() => onToggleResolved(a)}
                  >
                    {a.status === 'resolved' ? <RotateCcw size={12} /> : <Check size={13} />}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-icon btn-xs danger-icon"
                    title="删除批注（5 秒内可撤回）"
                    aria-label="删除批注"
                    onClick={() => onDelete(a)}
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              </div>
              <div className="ann-card-note">{noteText || '（无文字说明）'}</div>
              <div className="ann-card-coords">{coordText}</div>
              {a.status === 'needs_review' && (
                <div className="ann-card-warning">旧稿批注：{a.needs_review_reason || 'render_revision_changed'}</div>
              )}
            </div>
          );
        })}
      </div>
    </aside>
  );
};
