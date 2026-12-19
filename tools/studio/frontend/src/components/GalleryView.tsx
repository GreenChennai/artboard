import React, { useMemo, useRef, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Box,
  Check,
  Copy,
  Download,
  FileCode2,
  FolderOpen,
  Image as ImageIcon,
  Layers,
  MapPin,
  Move,
  PanelRightClose,
  PanelRightOpen,
  Search,
  Send,
  SlidersHorizontal,
  Square,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../api';
import type { ProjectFileEntry, ProjectSummary, RectPct, VisualAnnotation } from '../types';

interface Props {
  projects: ProjectSummary[];
  activeRoot: string;
  annotations: VisualAnnotation[];
  onSelectProject: (proj: ProjectSummary) => Promise<void>;
  onOpenEdit: (proj: ProjectSummary) => Promise<void>;
  onOpenMaterial: (proj: ProjectSummary, imageUrl?: string) => Promise<void>;
  onOpenWeChat: (proj: ProjectSummary) => Promise<void>;
  onOpenReview: (proj: ProjectSummary) => Promise<void>;
  onAddAnnotation: (payload: Omit<VisualAnnotation, 'id' | 'created_at'>) => Promise<void>;
  onResolveAnnotation: (id: string) => Promise<void>;
  onDeleteAnnotation: (id: string) => Promise<void>;
  onNotify: (msg: string) => void;
}

type AnnMode = 'off' | 'pin' | 'box' | 'move';

export const GalleryView: React.FC<Props> = ({
  projects,
  activeRoot,
  annotations,
  onSelectProject,
  onOpenEdit,
  onOpenMaterial,
  onOpenWeChat,
  onOpenReview,
  onAddAnnotation,
  onResolveAnnotation,
  onDeleteAnnotation,
  onNotify,
}) => {
  const [openedProjectId, setOpenedProjectId] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [scopeFilter, setScopeFilter] = useState<'all' | 'workspace' | 'archive'>('all');
  const [cardSize, setCardSize] = useState(290);
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Lightbox + Visual Annotation (Pin / Box / Move-Target)
  const [lightboxItem, setLightboxItem] = useState<ProjectFileEntry | null>(null);
  const [annMode, setAnnMode] = useState<AnnMode>('off');
  const [draftPin, setDraftPin] = useState<{ x: number; y: number } | null>(null);
  const [draftBox, setDraftBox] = useState<RectPct | null>(null);
  const [draftMoveFrom, setDraftMoveFrom] = useState<RectPct | null>(null);
  const [draftMoveTo, setDraftMoveTo] = useState<RectPct | null>(null);
  const [dragOrigin, setDragOrigin] = useState<{ x: number; y: number } | null>(null);
  const [annText, setAnnText] = useState('');
  const imgStageRef = useRef<HTMLDivElement | null>(null);

  const openedProject = useMemo(
    () => projects.find((p) => p.id === openedProjectId) || null,
    [projects, openedProjectId],
  );

  const filteredProjects = useMemo(() => {
    const q = query.trim().toLowerCase();
    return projects.filter((p) => {
      if (scopeFilter === 'workspace' && p.scope === 'archive') return false;
      if (scopeFilter === 'archive' && p.scope !== 'archive') return false;
      if (!q) return true;
      return p.name.toLowerCase().includes(q) || p.dir_name.toLowerCase().includes(q);
    });
  }, [projects, query, scopeFilter]);

  const handleOpenProject = async (proj: ProjectSummary) => {
    setOpenedProjectId(proj.id);
    setDrawerOpen(false);
    await onSelectProject(proj);
  };

  const handleCopyFile = async (entry: ProjectFileEntry, e?: React.MouseEvent) => {
    e?.stopPropagation();
    const res = await api.copyToClipboard(entry.url);
    if (res.ok) {
      onNotify(`已复制文件「${entry.name}」到剪贴板，可直接 Ctrl+V 发到微信 / 企微 / QQ / 文件夹`);
    } else {
      onNotify(`复制失败：${res.error || '未知错误'}`);
    }
  };

  const handleTrayDrag = async (entry: ProjectFileEntry, e?: React.MouseEvent) => {
    e?.stopPropagation();
    const res = await api.openTrayDrag(entry.url);
    if (res.ok) {
      onNotify(res.message || `已唤起原生拖出浮窗：按住「${entry.name}」即可拖入微信 / QQ / 文件夹`);
    } else {
      onNotify(`拖出失败：${res.error || '未知错误'}`);
    }
  };

  const getPctPoint = (e: React.MouseEvent) => {
    const el = imgStageRef.current;
    if (!el) return { x: 0, y: 0 };
    const rect = el.getBoundingClientRect();
    const x = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
    const y = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    return { x: Number(x.toFixed(1)), y: Number(y.toFixed(1)) };
  };

  const handleStageMouseDown = (e: React.MouseEvent) => {
    if (annMode === 'off') return;
    const pt = getPctPoint(e);
    if (annMode === 'pin') {
      setDraftPin(pt);
      setDraftBox(null);
      setDraftMoveFrom(null);
      setDraftMoveTo(null);
      return;
    }
    setDragOrigin(pt);
    if (annMode === 'box') {
      setDraftBox({ x: pt.x, y: pt.y, w: 0, h: 0 });
    } else if (annMode === 'move') {
      if (!draftMoveFrom) {
        setDraftMoveFrom({ x: pt.x, y: pt.y, w: 0, h: 0 });
        setDraftMoveTo(null);
      } else {
        setDraftMoveTo({ x: pt.x, y: pt.y, w: draftMoveFrom.w, h: draftMoveFrom.h });
      }
    }
  };

  const handleStageMouseMove = (e: React.MouseEvent) => {
    if (!dragOrigin || annMode === 'off' || annMode === 'pin') return;
    const pt = getPctPoint(e);
    const box: RectPct = {
      x: Number(Math.min(dragOrigin.x, pt.x).toFixed(1)),
      y: Number(Math.min(dragOrigin.y, pt.y).toFixed(1)),
      w: Number(Math.abs(pt.x - dragOrigin.x).toFixed(1)),
      h: Number(Math.abs(pt.y - dragOrigin.y).toFixed(1)),
    };
    if (annMode === 'box') {
      setDraftBox(box);
    } else if (annMode === 'move') {
      if (!draftMoveTo) {
        setDraftMoveFrom(box);
      } else {
        setDraftMoveTo({
          x: Number(Math.max(0, Math.min(100 - draftMoveFrom!.w, pt.x - draftMoveFrom!.w / 2)).toFixed(1)),
          y: Number(Math.max(0, Math.min(100 - draftMoveFrom!.h, pt.y - draftMoveFrom!.h / 2)).toFixed(1)),
          w: draftMoveFrom!.w,
          h: draftMoveFrom!.h,
        });
      }
    }
  };

  const handleStageMouseUp = () => {
    setDragOrigin(null);
  };

  const resetDraft = () => {
    setDraftPin(null);
    setDraftBox(null);
    setDraftMoveFrom(null);
    setDraftMoveTo(null);
    setAnnText('');
  };

  const handleSubmitAnnotation = async () => {
    if (!lightboxItem || !annText.trim()) return;
    if (annMode === 'pin' && draftPin) {
      await onAddAnnotation({
        kind: 'pin',
        image: lightboxItem.rel_path,
        x: draftPin.x,
        y: draftPin.y,
        text: annText.trim(),
        status: 'open',
      });
    } else if (annMode === 'box' && draftBox && draftBox.w > 1 && draftBox.h > 1) {
      await onAddAnnotation({
        kind: 'box',
        image: lightboxItem.rel_path,
        box: draftBox,
        text: annText.trim(),
        status: 'open',
      });
    } else if (annMode === 'move' && draftMoveFrom && draftMoveTo) {
      await onAddAnnotation({
        kind: 'move',
        image: lightboxItem.rel_path,
        from_box: draftMoveFrom,
        to_box: draftMoveTo,
        dx: Number((draftMoveTo.x - draftMoveFrom.x).toFixed(1)),
        dy: Number((draftMoveTo.y - draftMoveFrom.y).toFixed(1)),
        text: annText.trim(),
        status: 'open',
      });
    } else {
      onNotify('请先在画面上点标、框选或拖出位移目标');
      return;
    }
    resetDraft();
  };

  const currentImgAnns = useMemo(() => {
    if (!lightboxItem) return [];
    return annotations.filter((a) => a.image === lightboxItem.rel_path || a.image === lightboxItem.name);
  }, [annotations, lightboxItem]);

  // ── Level 1: Project Overview Grid (Finals Only!) ─────────────────────
  if (!openedProject) {
    return (
      <div className="gallery-wrap">
        <div className="gallery-toolbar">
          <div>
            <h1 className="section-title">项目成品画廊</h1>
            <p className="section-sub">
              外层按项目聚合，仅呈现最终成品封面；点进项目进入 Miora 画板查看排布成品、素材与工程文件
            </p>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <div style={{ position: 'relative' }}>
              <Search size={14} style={{ position: 'absolute', left: 10, top: 9, color: 'var(--muted)' }} />
              <input
                className="input"
                style={{ paddingLeft: 30, width: 210 }}
                placeholder="搜索项目名…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <div style={{ display: 'flex', gap: 4 }}>
              {(['all', 'workspace', 'archive'] as const).map((sc) => (
                <button
                  key={sc}
                  className={`btn btn-sm ${scopeFilter === sc ? 'btn-primary' : ''}`}
                  onClick={() => setScopeFilter(sc)}
                >
                  {sc === 'all' ? '全部' : sc === 'workspace' ? '工作区' : '归档'}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="project-grid">
          {filteredProjects.map((proj) => {
            const isCurrent = proj.root_path.toLowerCase() === activeRoot.toLowerCase();
            return (
              <div key={proj.id} className="project-card" onClick={() => handleOpenProject(proj)}>
                <div className="project-cover">
                  {proj.cover ? (
                    <img src={proj.cover.url} alt={proj.name} loading="lazy" />
                  ) : (
                    <div className="project-cover-empty">
                      <FolderOpen size={24} />
                      <span>暂无导出成品</span>
                    </div>
                  )}
                  <span className="project-count-chip">
                    {proj.final_count > 0 ? `${proj.final_count} 张成品` : '待出图'}
                  </span>
                </div>
                <div className="project-meta">
                  <div className="project-name" title={proj.name}>
                    {proj.name}
                  </div>
                  <div className="project-tags">
                    {isCurrent && <span className="tag-pill accent">当前项目</span>}
                    {proj.has_index_html && <span className="tag-pill">可微调/图层</span>}
                    {proj.asset_count > 0 && <span className="tag-pill">{proj.asset_count} 素材</span>}
                    {proj.video_count > 0 && <span className="tag-pill">{proj.video_count} 视频</span>}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  // ── Level 2: Miora Inner Project Board ────────────────────────────────
  return (
    <div className="miora-shell">
      <div className="miora-main">
        <div className="gallery-toolbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <button className="btn btn-sm" onClick={() => setOpenedProjectId(null)}>
              <ArrowLeft size={14} /> 返回项目列表
            </button>
            <div>
              <h1 className="section-title" style={{ fontSize: 16.5 }}>
                {openedProject.name}
              </h1>
              <p className="section-sub">
                {openedProject.final_count} 张成品 · {openedProject.asset_count} 原始素材 ·{' '}
                {openedProject.engineering_count} 工程文件
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--muted)' }}>
              排布尺寸
              <input
                type="range"
                min={200}
                max={460}
                value={cardSize}
                onChange={(e) => setCardSize(Number(e.target.value))}
                style={{ width: 88 }}
              />
            </label>
            {openedProject.has_index_html && (
              <button className="btn btn-sm btn-primary" onClick={() => onOpenEdit(openedProject)}>
                <SlidersHorizontal size={13} /> 轻编辑与图层
              </button>
            )}
            <button
              className="btn btn-sm"
              onClick={() => onOpenMaterial(openedProject, openedProject.cover?.url)}
            >
              <Box size={13} /> 3D 材质台
            </button>
            {openedProject.has_gzh_html && (
              <button className="btn btn-sm" onClick={() => onOpenWeChat(openedProject)}>
                <Send size={13} /> 公众号复制
              </button>
            )}
            {openedProject.video_count > 0 && (
              <button className="btn btn-sm" onClick={() => onOpenReview(openedProject)}>
                审片台
              </button>
            )}
            <button className="btn btn-sm" onClick={() => setDrawerOpen((v) => !v)}>
              {drawerOpen ? <PanelRightClose size={14} /> : <PanelRightOpen size={14} />}
              素材与工程 ({openedProject.asset_count + openedProject.engineering_count})
            </button>
          </div>
        </div>

        {openedProject.finals.length === 0 ? (
          <div className="card-box" style={{ alignItems: 'center', padding: 48, color: 'var(--muted)' }}>
            <ImageIcon size={28} />
            <div>该项目暂无已导出的成品图，可点击右上角「轻编辑与图层」重渲，或展开右侧抽屉查看素材与工程。</div>
          </div>
        ) : (
          <div
            className="miora-grid"
            style={{ ['--miora-card-w' as string]: `${cardSize}px` }}
          >
            {openedProject.finals.map((item) => {
              const annCount = annotations.filter(
                (a) => (a.image === item.rel_path || a.image === item.name) && a.status === 'open',
              ).length;
              return (
                <div key={item.id} className="miora-card">
                  <div
                    className="miora-img-wrap"
                    onClick={() => {
                      setLightboxItem(item);
                      setAnnMode('off');
                      resetDraft();
                    }}
                  >
                    <img
                      src={item.url}
                      alt={item.name}
                      draggable
                      onDragStart={(e) => {
                        const absUrl = `${window.location.origin}${item.url}`;
                        e.dataTransfer.setData('DownloadURL', `application/octet-stream:${item.name}:${absUrl}`);
                      }}
                    />
                    {annCount > 0 && (
                      <span className="project-count-chip" style={{ background: 'var(--accent)' }}>
                        {annCount} 条待改批注
                      </span>
                    )}
                  </div>
                  <div className="miora-card-bar">
                    <div className="miora-file-name" title={item.rel_path}>
                      {item.name}
                    </div>
                    <div className="miora-actions">
                      <button
                        className="btn btn-sm btn-primary"
                        onClick={(e) => handleCopyFile(item, e)}
                        title="写入系统剪贴板真实文件对象，直接 Ctrl+V 发到微信 / 企微 / QQ / 文件夹"
                      >
                        <Copy size={12} /> 复制发微信/QQ
                      </button>
                      <button
                        className="btn btn-sm"
                        onClick={(e) => handleTrayDrag(item, e)}
                        title="唤起原生悬浮拖出窗，直接鼠标拖进微信/企微/QQ"
                      >
                        <Move size={12} /> 拖出
                      </button>
                      <button
                        className="btn btn-sm"
                        onClick={() => onOpenMaterial(openedProject, item.url)}
                        title="送入 3D 材质台查看纸张/谷子/包装效果"
                      >
                        <Box size={12} /> 3D
                      </button>
                      <a className="btn btn-sm" href={item.url} download={item.name} title="下载原图">
                        <Download size={12} />
                      </a>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {drawerOpen && (
        <aside className="miora-drawer">
          <div className="drawer-header">
            <span>素材与工程文件</span>
            <button className="btn btn-ghost btn-icon" onClick={() => setDrawerOpen(false)}>
              <X size={15} />
            </button>
          </div>
          <div className="drawer-body">
            <div>
              <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8, color: 'var(--muted)' }}>
                原始素材 ({openedProject.assets.length})
              </div>
              {openedProject.assets.length === 0 ? (
                <div style={{ fontSize: 12, color: 'var(--muted)' }}>无独立素材图</div>
              ) : (
                <div className="asset-mini-grid">
                  {openedProject.assets.map((a) => (
                    <div key={a.id} className="asset-mini" title={a.rel_path}>
                      <img src={a.url} alt={a.name} loading="lazy" />
                      <div className="asset-mini-cap">{a.name}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8, color: 'var(--muted)' }}>
                工程与配置文件 ({openedProject.engineering.length})
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                {openedProject.engineering.map((eng) => (
                  <div key={eng.id} className="eng-item">
                    <span style={{ display: 'flex', alignItems: 'center', gap: 6, overflow: 'hidden' }}>
                      <FileCode2 size={13} />
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{eng.rel_path}</span>
                    </span>
                    <span style={{ color: 'var(--muted)', fontSize: 11 }}>{Math.max(1, Math.round(eng.size_bytes / 1024))}K</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </aside>
      )}

      {/* ── Lightbox + Agent Visual Annotation (Pin / Box / Move-Target) ── */}
      {lightboxItem && (
        <div className="modal-backdrop" onClick={() => setLightboxItem(null)}>
          <div className="modal-box" onClick={(e) => e.stopPropagation()}>
            <div className="panel-head">
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span>{lightboxItem.name}</span>
                <div style={{ display: 'flex', gap: 4 }}>
                  <button
                    className={`btn btn-sm ${annMode === 'pin' ? 'btn-primary' : ''}`}
                    onClick={() => {
                      setAnnMode(annMode === 'pin' ? 'off' : 'pin');
                      resetDraft();
                    }}
                  >
                    <MapPin size={12} /> 点标批注
                  </button>
                  <button
                    className={`btn btn-sm ${annMode === 'box' ? 'btn-primary' : ''}`}
                    onClick={() => {
                      setAnnMode(annMode === 'box' ? 'off' : 'box');
                      resetDraft();
                    }}
                  >
                    <Square size={12} /> 框选批注
                  </button>
                  <button
                    className={`btn btn-sm ${annMode === 'move' ? 'btn-primary' : ''}`}
                    onClick={() => {
                      setAnnMode(annMode === 'move' ? 'off' : 'move');
                      resetDraft();
                    }}
                    title="先框选要移动的元素，再点击/拖到目标位置，自动生成位移矢量交给 Agent"
                  >
                    <Move size={12} /> 元素位移目标
                  </button>
                </div>
              </div>
              <div style={{ display: 'flex', gap: 6 }}>
                <button className="btn btn-sm btn-primary" onClick={() => handleCopyFile(lightboxItem)}>
                  <Copy size={12} /> 复制发微信/QQ
                </button>
                <button className="btn btn-ghost btn-icon" onClick={() => setLightboxItem(null)}>
                  <X size={16} />
                </button>
              </div>
            </div>

            <div style={{ flex: 1, display: 'grid', gridTemplateColumns: '1fr 310px', minHeight: 0 }}>
              <div
                style={{
                  background: 'var(--bg)',
                  display: 'grid',
                  placeItems: 'center',
                  padding: 20,
                  overflow: 'auto',
                }}
              >
                <div
                  ref={imgStageRef}
                  style={{ position: 'relative', display: 'inline-block', maxWidth: '100%', maxHeight: '100%' }}
                  onMouseDown={handleStageMouseDown}
                  onMouseMove={handleStageMouseMove}
                  onMouseUp={handleStageMouseUp}
                >
                  <img
                    src={lightboxItem.url}
                    alt={lightboxItem.name}
                    draggable={false}
                    style={{ maxHeight: '72vh', maxWidth: '100%', display: 'block', userSelect: 'none' }}
                  />

                  {/* Existing annotations */}
                  <div className="ann-overlay" style={{ pointerEvents: annMode === 'off' ? 'none' : 'auto' }}>
                    {currentImgAnns.map((a, idx) => {
                      if (a.kind === 'pin' && a.x != null && a.y != null) {
                        return (
                          <div key={a.id} className="ann-pin" style={{ left: `${a.x}%`, top: `${a.y}%` }} title={a.text}>
                            {idx + 1}
                          </div>
                        );
                      }
                      if (a.kind === 'box' && a.box) {
                        return (
                          <div
                            key={a.id}
                            className="ann-box"
                            style={{ left: `${a.box.x}%`, top: `${a.box.y}%`, width: `${a.box.w}%`, height: `${a.box.h}%` }}
                            title={a.text}
                          />
                        );
                      }
                      if (a.kind === 'move' && a.from_box && a.to_box) {
                        return (
                          <React.Fragment key={a.id}>
                            <div
                              className="ann-box"
                              style={{ left: `${a.from_box.x}%`, top: `${a.from_box.y}%`, width: `${a.from_box.w}%`, height: `${a.from_box.h}%` }}
                            />
                            <div
                              className="ann-box dest"
                              style={{ left: `${a.to_box.x}%`, top: `${a.to_box.y}%`, width: `${a.to_box.w}%`, height: `${a.to_box.h}%` }}
                            />
                          </React.Fragment>
                        );
                      }
                      return null;
                    })}

                    {/* Draft overlays */}
                    {draftPin && <div className="ann-pin" style={{ left: `${draftPin.x}%`, top: `${draftPin.y}%` }}>+</div>}
                    {draftBox && (
                      <div className="ann-box" style={{ left: `${draftBox.x}%`, top: `${draftBox.y}%`, width: `${draftBox.w}%`, height: `${draftBox.h}%` }} />
                    )}
                    {draftMoveFrom && (
                      <div className="ann-box" style={{ left: `${draftMoveFrom.x}%`, top: `${draftMoveFrom.y}%`, width: `${draftMoveFrom.w}%`, height: `${draftMoveFrom.h}%` }} />
                    )}
                    {draftMoveTo && (
                      <div className="ann-box dest" style={{ left: `${draftMoveTo.x}%`, top: `${draftMoveTo.y}%`, width: `${draftMoveTo.w}%`, height: `${draftMoveTo.h}%` }} />
                    )}
                  </div>
                </div>
              </div>

              <div className="editor-panel right">
                <div className="panel-head">
                  <span>Agent 批注队列 ({currentImgAnns.length})</span>
                </div>
                <div className="panel-scroll">
                  {annMode !== 'off' && (
                    <div className="ann-card" style={{ borderColor: 'var(--accent)' }}>
                      <div style={{ fontSize: 12, fontWeight: 600 }}>
                        {annMode === 'pin'
                          ? '点标模式：点击画面任意位置'
                          : annMode === 'box'
                            ? '框选模式：在画面拖出修改区域'
                            : !draftMoveFrom
                              ? '位移步骤 1/2：先框选要移动的元素'
                              : '位移步骤 2/2：点击或拖到目标位置'}
                      </div>
                      <textarea
                        className="textarea"
                        rows={3}
                        placeholder="填写给 Agent 的修改指令（如：把这个徽标移到右上角并缩小 15%）"
                        value={annText}
                        onChange={(e) => setAnnText(e.target.value)}
                      />
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button className="btn btn-sm btn-primary" onClick={handleSubmitAnnotation}>
                          保存批注给 Agent
                        </button>
                        <button className="btn btn-sm" onClick={resetDraft}>
                          重置
                        </button>
                      </div>
                    </div>
                  )}

                  {currentImgAnns.length === 0 ? (
                    <div style={{ fontSize: 12, color: 'var(--muted)', padding: 12 }}>
                      暂无批注。点击上方「点标 / 框选 / 元素位移目标」可在成品图上直接标记，Agent 会自动读取 `review/annotations.json` 定向修改。
                    </div>
                  ) : (
                    currentImgAnns.map((a, idx) => (
                      <div key={a.id} className={`ann-card ${a.status === 'resolved' ? 'resolved' : ''}`}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span className="tag-pill accent">
                            #{idx + 1} · {a.kind === 'move' ? '位移目标' : a.kind === 'box' ? '框选' : '点标'}
                          </span>
                          <div style={{ display: 'flex', gap: 4 }}>
                            {a.status === 'open' && (
                              <button className="btn btn-ghost btn-icon" onClick={() => onResolveAnnotation(a.id)} title="标记已解决">
                                <Check size={13} />
                              </button>
                            )}
                            <button className="btn btn-ghost btn-icon btn-danger" onClick={() => onDeleteAnnotation(a.id)} title="删除">
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </div>
                        {a.kind === 'move' && a.from_box && a.to_box && (
                          <div style={{ fontSize: 11, fontFamily: 'var(--font-mono)', color: 'var(--muted)', display: 'flex', alignItems: 'center', gap: 4 }}>
                            ({a.from_box.x}%, {a.from_box.y}%) <ArrowRight size={11} /> ({a.to_box.x}%, {a.to_box.y}%)
                          </div>
                        )}
                        <div>{a.text}</div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
