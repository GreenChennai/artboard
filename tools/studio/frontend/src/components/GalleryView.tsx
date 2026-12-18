import React, { useMemo, useRef, useState } from 'react';
import { Columns2, Layers, MessageSquarePlus, SlidersHorizontal, Sparkles, Trash2, X } from 'lucide-react';
import type { AnnotationBox, GalleryItem, ReviewNote } from '../types';

interface Props {
  items: GalleryItem[];
  notes: ReviewNote[];
  onAddNote: (payload: Omit<ReviewNote, 'id' | 'created_at'>) => Promise<void>;
  onDeleteNote: (id: string) => Promise<void>;
  onOpenEdit: () => void;
  onOpenMaterial: () => void;
}

export const GalleryView: React.FC<Props> = ({
  items,
  notes,
  onAddNote,
  onDeleteNote,
  onOpenEdit,
  onOpenMaterial,
}) => {
  const [scopeFilter, setScopeFilter] = useState<'all' | 'project' | 'archive'>('all');
  const [query, setQuery] = useState('');
  const [activeItem, setActiveItem] = useState<GalleryItem | null>(null);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [compareMode, setCompareMode] = useState<'split' | 'side'>('split');
  const [splitPos, setSplitPos] = useState(50);

  // Miora-style box annotation state
  const [annotateMode, setAnnotateMode] = useState(false);
  const [draftBox, setDraftBox] = useState<AnnotationBox | null>(null);
  const [noteText, setNoteText] = useState('');
  const dragStartRef = useRef<{ x: number; y: number } | null>(null);
  const frameRef = useRef<HTMLDivElement | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((it) => {
      if (scopeFilter !== 'all' && it.scope !== scopeFilter) return false;
      if (q && !it.name.toLowerCase().includes(q) && !it.tag.toLowerCase().includes(q) && !it.rel_path.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [items, scopeFilter, query]);

  const comparePair = useMemo(
    () => compareIds.map((id) => items.find((i) => i.id === id)).filter(Boolean) as GalleryItem[],
    [compareIds, items],
  );

  const itemNotes = useMemo(
    () => (activeItem ? notes.filter((n) => n.image === activeItem.rel_path || n.image === activeItem.name) : []),
    [activeItem, notes],
  );

  const toggleCompare = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 2) return [prev[1], id];
      return [...prev, id];
    });
  };

  const handleMouseDown = (e: React.MouseEvent) => {
    if (!annotateMode || !frameRef.current) return;
    const rect = frameRef.current.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    dragStartRef.current = { x, y };
    setDraftBox({ x, y, w: 0, h: 0 });
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!annotateMode || !dragStartRef.current || !frameRef.current) return;
    const rect = frameRef.current.getBoundingClientRect();
    const curX = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const curY = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    const sx = dragStartRef.current.x;
    const sy = dragStartRef.current.y;
    setDraftBox({
      x: Math.min(sx, curX),
      y: Math.min(sy, curY),
      w: Math.abs(curX - sx),
      h: Math.abs(curY - sy),
    });
  };

  const handleMouseUp = () => {
    dragStartRef.current = null;
  };

  const submitAnnotation = async () => {
    if (!activeItem || !noteText.trim()) return;
    await onAddNote({
      image: activeItem.rel_path,
      box: draftBox && draftBox.w > 0.01 ? draftBox : null,
      text: noteText.trim(),
      kind: 'miora_box',
      status: 'open',
    });
    setNoteText('');
    setDraftBox(null);
    setAnnotateMode(false);
  };

  return (
    <div className="gallery-wrap">
      <div className="gallery-toolbar">
        <div className="filter-pills">
          <button className={`pill ${scopeFilter === 'all' ? 'active' : ''}`} onClick={() => setScopeFilter('all')}>
            全部作品 ({items.length})
          </button>
          <button className={`pill ${scopeFilter === 'project' ? 'active' : ''}`} onClick={() => setScopeFilter('project')}>
            当前项目 ({items.filter((i) => i.scope === 'project').length})
          </button>
          <button className={`pill ${scopeFilter === 'archive' ? 'active' : ''}`} onClick={() => setScopeFilter('archive')}>
            归档展厅 ({items.filter((i) => i.scope === 'archive').length})
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {comparePair.length === 2 && (
            <button className="btn btn-primary btn-sm" onClick={() => setCompareOpen(true)}>
              <Columns2 size={14} />
              AB 硬对比 (2)
            </button>
          )}
          {compareIds.length > 0 && (
            <button className="btn btn-sm" onClick={() => setCompareIds([])}>
              清空选择 ({compareIds.length})
            </button>
          )}
          <input
            className="search-input"
            placeholder="搜索海报文件名 / 标签..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      <div className="gallery-scroll">
        {filtered.length === 0 ? (
          <div className="empty-state">
            <Sparkles size={26} style={{ opacity: 0.45, marginBottom: 10 }} />
            <div>当前筛选下暂无成品图片</div>
            <div style={{ fontSize: 12, marginTop: 6 }}>
              导出成品到 <code>export/</code> 或启动时传入 <code>--archive</code> 目录即可自动陈列
            </div>
          </div>
        ) : (
          <div className="gallery-grid">
            {filtered.map((item) => {
              const isPicked = compareIds.includes(item.id);
              return (
                <div
                  key={item.id}
                  className={`gallery-card ${isPicked ? 'selected' : ''}`}
                  onClick={() => {
                    setActiveItem(item);
                    setDraftBox(null);
                    setAnnotateMode(false);
                  }}
                >
                  <img className="gallery-thumb" src={item.url} alt={item.name} loading="lazy" />
                  <div className="gallery-meta">
                    <span className="gallery-name" title={item.rel_path}>
                      {item.name}
                    </span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span className="gallery-tag">{item.tag}</span>
                      <button
                        className="btn btn-sm"
                        style={{ padding: '2px 7px', fontSize: 11 }}
                        onClick={(e) => toggleCompare(e, item.id)}
                        title="加入 AB 对比"
                      >
                        {isPicked ? '已选' : '对比'}
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Miora-style Detail + Box Annotation Modal */}
      {activeItem && (
        <div className="modal-backdrop" onClick={() => setActiveItem(null)}>
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div>
                <div style={{ fontWeight: 600 }}>{activeItem.name}</div>
                <div style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
                  {activeItem.rel_path} · {(activeItem.size_bytes / 1024).toFixed(1)} KB
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  className={`btn btn-sm ${annotateMode ? 'btn-primary' : ''}`}
                  onClick={() => setAnnotateMode((v) => !v)}
                >
                  <MessageSquarePlus size={14} />
                  {annotateMode ? '在图上拖拽框选区域...' : '框选批注给 Agent'}
                </button>
                <button
                  className="btn btn-sm"
                  onClick={() => {
                    setActiveItem(null);
                    onOpenEdit();
                  }}
                >
                  <SlidersHorizontal size={14} />
                  去轻编辑台
                </button>
                <button
                  className="btn btn-sm"
                  onClick={() => {
                    setActiveItem(null);
                    onOpenMaterial();
                  }}
                >
                  <Layers size={14} />
                  3D 材质预览
                </button>
                <button className="btn btn-icon" onClick={() => setActiveItem(null)}>
                  <X size={16} />
                </button>
              </div>
            </div>

            <div className="modal-body">
              <div className="stage-center">
                <div
                  ref={frameRef}
                  className="annotate-frame"
                  style={{ cursor: annotateMode ? 'crosshair' : 'default' }}
                  onMouseDown={handleMouseDown}
                  onMouseMove={handleMouseMove}
                  onMouseUp={handleMouseUp}
                >
                  <img src={activeItem.url} alt={activeItem.name} draggable={false} />
                  {itemNotes.map((n, idx) =>
                    n.box ? (
                      <div
                        key={n.id}
                        className="annotate-box"
                        style={{
                          left: `${n.box.x * 100}%`,
                          top: `${n.box.y * 100}%`,
                          width: `${n.box.w * 100}%`,
                          height: `${n.box.h * 100}%`,
                        }}
                      >
                        <span className="annotate-badge">#{idx + 1}</span>
                      </div>
                    ) : null,
                  )}
                  {draftBox && draftBox.w > 0.005 && (
                    <div
                      className="annotate-box"
                      style={{
                        left: `${draftBox.x * 100}%`,
                        top: `${draftBox.y * 100}%`,
                        width: `${draftBox.w * 100}%`,
                        height: `${draftBox.h * 100}%`,
                        borderStyle: 'dashed',
                      }}
                    />
                  )}
                </div>
              </div>

              <aside className="side-rail">
                <div className="rail-section">
                  <div className="rail-title">
                    <span>Miora 风格框选批注</span>
                    <span>{itemNotes.length} 条</span>
                  </div>
                  <textarea
                    className="field-textarea"
                    placeholder="框选画面局部后输入修改建议（如：主标题往左移 20px、字号再大一档），自动落盘到 review/审片意见.json 供 Agent 读取..."
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                  />
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10 }}>
                    <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                      {draftBox && draftBox.w > 0.01 ? '已锁定局部框选坐标' : '整图意见（可点上方框选）'}
                    </span>
                    <button className="btn btn-primary btn-sm" disabled={!noteText.trim()} onClick={submitAnnotation}>
                      落盘意见
                    </button>
                  </div>
                </div>

                <div className="rail-section" style={{ flex: 1 }}>
                  <div className="rail-title">已记录批注</div>
                  {itemNotes.length === 0 ? (
                    <div style={{ fontSize: 12, color: 'var(--ink-faint)' }}>暂无针对此图的批注。</div>
                  ) : (
                    itemNotes.map((n, idx) => (
                      <div key={n.id} className="note-item">
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                          <span style={{ fontWeight: 600, fontSize: 11.5 }}>#{idx + 1}</span>
                          <button
                            className="btn btn-ghost btn-sm"
                            style={{ padding: 2 }}
                            onClick={() => onDeleteNote(n.id)}
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                        <div>{n.text}</div>
                      </div>
                    ))
                  )}
                </div>
              </aside>
            </div>
          </div>
        </div>
      )}

      {/* Miora-style AB Compare Lightbox */}
      {compareOpen && comparePair.length === 2 && (
        <div className="modal-backdrop" onClick={() => setCompareOpen(false)}>
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div style={{ fontWeight: 600 }}>
                AB 硬对比：{comparePair[0].name} vs {comparePair[1].name}
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  className={`btn btn-sm ${compareMode === 'split' ? 'btn-primary' : ''}`}
                  onClick={() => setCompareMode('split')}
                >
                  滑杆叠图
                </button>
                <button
                  className={`btn btn-sm ${compareMode === 'side' ? 'btn-primary' : ''}`}
                  onClick={() => setCompareMode('side')}
                >
                  左右并排
                </button>
                <button className="btn btn-icon" onClick={() => setCompareOpen(false)}>
                  <X size={16} />
                </button>
              </div>
            </div>
            <div className="modal-body">
              <div className="stage-center" style={{ flexDirection: 'column', gap: 16 }}>
                {compareMode === 'split' ? (
                  <>
                    <div className="split-compare">
                      <img src={comparePair[1].url} alt={comparePair[1].name} />
                      <div
                        className="split-overlay"
                        style={{ clipPath: `inset(0 ${100 - splitPos}% 0 0)` }}
                      >
                        <img src={comparePair[0].url} alt={comparePair[0].name} />
                      </div>
                      <div className="split-divider" style={{ left: `${splitPos}%` }} />
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      value={splitPos}
                      onChange={(e) => setSplitPos(Number(e.target.value))}
                      style={{ width: 320, accentColor: '#9b72cb' }}
                    />
                  </>
                ) : (
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20, maxWidth: '100%' }}>
                    {comparePair.map((it, idx) => (
                      <div key={it.id} style={{ textAlign: 'center' }}>
                        <img
                          src={it.url}
                          alt={it.name}
                          style={{ maxHeight: '68vh', maxWidth: '100%', borderRadius: 8, boxShadow: 'var(--shadow-md)' }}
                        />
                        <div style={{ marginTop: 8, fontSize: 12, color: 'var(--ink-muted)' }}>
                          {idx === 0 ? 'A · ' : 'B · '}
                          {it.name}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
