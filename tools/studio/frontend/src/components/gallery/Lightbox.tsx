import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Copy, GitCompareArrows, X } from 'lucide-react';
import { api, errorMessage } from '../../api';
import type { Notify, ProjectFileEntry, ProjectSummary, VisualAnnotation } from '../../types';
import { annotationMatchesFile, annotationNote, createAnnotationPayload, getAnnotationShape, kindLabel } from '../../lib/annotations';
import { artifactForFile } from '../../lib/gallery';
import { LightboxStage } from './LightboxStage';
import { LightboxPanel } from './LightboxPanel';
import type { AnnDraft, AnnTool } from './lightboxTypes';

interface Props {
  project: ProjectSummary;
  files: ProjectFileEntry[];
  initialRelPath: string;
  initialTool?: AnnTool;
  revision: number | null;
  onClose: () => void;
  onNotify: Notify;
}

export const Lightbox: React.FC<Props> = ({
  project, files, initialRelPath, initialTool = 'off', revision, onClose, onNotify,
}) => {
  const [activeRel, setActiveRel] = useState(initialRelPath);
  const [annotations, setAnnotations] = useState<VisualAnnotation[]>([]);
  const [loadingAnns, setLoadingAnns] = useState(true);
  const [panelError, setPanelError] = useState<string | null>(null);
  const [zoomMode, setZoomMode] = useState<'fit' | 'actual'>('fit');
  const [tool, setTool] = useState<AnnTool>(initialTool);
  const [draft, setDraft] = useState<AnnDraft>(null);
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [filter, setFilter] = useState<'open' | 'needs_review' | 'resolved'>('open');
  const [activeAnnId, setActiveAnnId] = useState<string | null>(null);
  const [compareRel, setCompareRel] = useState('');
  const [wipe, setWipe] = useState(false);
  const [split, setSplit] = useState(50);
  const [natural, setNatural] = useState({ w: 0, h: 0 });
  const dialogRef = useRef<HTMLDivElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const cardRefs = useRef(new Map<string, HTMLDivElement>());
  const markerRefs = useRef(new Map<string, HTMLButtonElement>());
  const scrollARef = useRef<HTMLDivElement>(null);
  const scrollBRef = useRef<HTMLDivElement>(null);
  const syncingRef = useRef(false);

  const file = useMemo(() => files.find((f) => f.rel_path === activeRel) || files[0], [files, activeRel]);
  const compareFile = useMemo(() => files.find((f) => f.rel_path === compareRel) || null, [files, compareRel]);
  const artifact = useMemo(() => (file ? artifactForFile(project, file) : undefined), [project, file]);

  const loadAnnotations = useCallback(async () => {
    setLoadingAnns(true);
    setPanelError(null);
    try {
      const res = await api.getAnnotations(project.project_id);
      setAnnotations(res.annotations || []);
    } catch (err) {
      setPanelError(errorMessage(err, '读取批注失败'));
    } finally {
      setLoadingAnns(false);
    }
  }, [project.project_id]);

  useEffect(() => { loadAnnotations().catch(() => {}); }, [loadAnnotations]);

  useEffect(() => {
    openerRef.current = document.activeElement as HTMLElement | null;
    dialogRef.current?.focus();
    return () => {
      window.setTimeout(() => openerRef.current?.focus?.(), 0);
    };
  }, []);

  const currentAnns = useMemo(() => {
    if (!file) return [];
    return annotations.filter((a) => annotationMatchesFile(a, file, artifact?.artifact_id));
  }, [annotations, file, artifact]);
  const visibleAnns = useMemo(() => currentAnns.filter((a) => a.status === filter), [currentAnns, filter]);
  const activeIndex = files.findIndex((f) => f.rel_path === file?.rel_path);

  const go = useCallback((delta: number) => {
    if (files.length < 2) return;
    const nextIndex = (activeIndex + delta + files.length) % files.length;
    const next = files[nextIndex];
    if (!next) return;
    setActiveRel(next.rel_path);
    setDraft(null);
    setNote('');
    setActiveAnnId(null);
    setCompareRel('');
    setNatural({ w: 0, h: 0 });
  }, [activeIndex, files]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable);
      if (e.key === 'Escape') {
        e.preventDefault();
        if (draft) setDraft(null);
        else if (tool !== 'off') { setTool('off'); setDraft(null); }
        else onClose();
        return;
      }
      if (typing || target?.tagName === 'SELECT') return;
      if (e.key === 'ArrowLeft') { e.preventDefault(); go(-1); }
      if (e.key === 'ArrowRight') { e.preventDefault(); go(1); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [draft, tool, onClose, go]);

  const handleMarkerClick = (id: string) => {
    setActiveAnnId(id);
    cardRefs.current.get(id)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  };
  const handleCardSelect = (id: string) => {
    setActiveAnnId(id);
    markerRefs.current.get(id)?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
  };

  const handleSubmit = async () => {
    if (!file || !draft || !note.trim()) return;
    const kind = draft.kind;
    let shape = {};
    if (draft.kind === 'pin') shape = { pin: draft.pin };
    else if (draft.kind === 'box') shape = { box: draft.box };
    else shape = { move: draft.move };
    setSaving(true);
    setPanelError(null);
    try {
      const payload = createAnnotationPayload({
        projectId: project.project_id, artifact, file, kind, shape,
        note: note.trim(), imageWidth: natural.w, imageHeight: natural.h, revision,
      });
      const res = await api.upsertAnnotation(project.project_id, payload);
      setAnnotations(res.annotations || []);
      setDraft(null);
      setNote('');
      setTool('off');
      onNotify('批注已保存并持久化', 'success');
    } catch (err) {
      setPanelError(errorMessage(err, '保存批注失败'));
    } finally {
      setSaving(false);
    }
  };

  const handleToggleResolved = async (a: VisualAnnotation) => {
    const next = a.status === 'resolved' ? 'open' : 'resolved';
    try {
      const res = await api.patchAnnotation(project.project_id, a.id, { status: next });
      setAnnotations(res.annotations || []);
      onNotify(next === 'resolved' ? '批注已标记为已解决' : '批注已重新打开', 'success');
    } catch (err) {
      setPanelError(errorMessage(err, '更新批注失败'));
    }
  };

  const handleDelete = async (a: VisualAnnotation) => {
    try {
      const res = await api.deleteAnnotation(project.project_id, a.id);
      setAnnotations(res.annotations || []);
      if (activeAnnId === a.id) setActiveAnnId(null);
      onNotify('批注已删除', 'info', {
        actionLabel: '撤回',
        durationMs: 5000,
        onAction: async () => {
          try {
            const restored = await api.upsertAnnotation(project.project_id, { ...a, id: a.id });
            setAnnotations(restored.annotations || []);
            onNotify('已撤回删除', 'success');
          } catch (err) {
            onNotify(errorMessage(err, '撤回删除失败'), 'danger');
          }
        },
      });
    } catch (err) {
      setPanelError(errorMessage(err, '删除批注失败'));
    }
  };

  const handleReconcile = async () => {
    try {
      const targetRev = artifact?.render_revision ?? revision ?? 0;
      const res = await api.reconcileAnnotations(project.project_id, artifact?.artifact_id || '', targetRev);
      setAnnotations(res.annotations || []);
      await loadAnnotations();
      onNotify(`旧稿批注对账完成：${res.changed ?? 0} 条标记为待复核`, 'info');
    } catch (err) {
      setPanelError(errorMessage(err, '批注对账失败'));
    }
  };

  const handleCopyForAi = async () => {
    if (!file) return;
    const pending = currentAnns.filter((a) => a.status !== 'resolved');
    if (pending.length === 0) {
      onNotify('当前图片暂无待改批注，请先点标或框选添加批注', 'warn');
      return;
    }
    const lines = [
      `请根据以下 Artboard Studio 视觉批注修改项目「${project.name}」（文件：${file.rel_path}）：`,
      '',
      ...pending.map((a, idx) => {
        const shape = getAnnotationShape(a);
        const loc = shape.pin
          ? `点位 (${(shape.pin.x * 100).toFixed(1)}%, ${(shape.pin.y * 100).toFixed(1)}%)`
          : shape.box
            ? `区域 [${(shape.box.x * 100).toFixed(1)}%, ${(shape.box.y * 100).toFixed(1)}% · 宽 ${(shape.box.w * 100).toFixed(1)}% × 高 ${(shape.box.h * 100).toFixed(1)}%]`
            : shape.move
              ? `位移 (${(shape.move.fromX * 100).toFixed(1)}%, ${(shape.move.fromY * 100).toFixed(1)}%) → (${(shape.move.toX * 100).toFixed(1)}%, ${(shape.move.toY * 100).toFixed(1)}%)`
              : '全图';
        return `${idx + 1}. [${kindLabel(a.kind)} · ${loc}] ${annotationNote(a) || '（无文字说明）'}`;
      }),
      '',
      '（批注已同步写入 review/annotations.json，可直接读取并按批注修改后核销。）',
    ];
    const text = lines.join('\n');
    try {
      await navigator.clipboard.writeText(text);
      onNotify(`已复制 ${pending.length} 条批注修改指令，可直接粘贴给 AI`, 'success');
    } catch {
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        onNotify(`已复制 ${pending.length} 条批注修改指令，可直接粘贴给 AI`, 'success');
      } catch {
        onNotify('复制失败，请检查剪贴板权限', 'danger');
      }
    }
  };

  const toggleCompare = () => {
    if (compareRel) { setCompareRel(''); return; }
    const other = files.find((f) => f.rel_path !== file?.rel_path);
    if (!other) { onNotify('当前项目没有第二个版本可供对照', 'warn'); return; }
    setCompareRel(other.rel_path);
  };

  const syncScroll = (source: HTMLDivElement) => {
    const other = source === scrollARef.current ? scrollBRef.current : scrollARef.current;
    if (!other || syncingRef.current) return;
    syncingRef.current = true;
    const maxY = source.scrollHeight - source.clientHeight;
    const maxX = source.scrollWidth - source.clientWidth;
    other.scrollTop = maxY > 0 ? (source.scrollTop / maxY) * Math.max(0, other.scrollHeight - other.clientHeight) : 0;
    other.scrollLeft = maxX > 0 ? (source.scrollLeft / maxX) * Math.max(0, other.scrollWidth - other.clientWidth) : 0;
    requestAnimationFrame(() => { syncingRef.current = false; });
  };

  if (!file) return null;

  return (
    <div className="modal-backdrop lightbox-backdrop" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={dialogRef} className="lightbox-card" role="dialog" aria-modal="true" aria-label={`作品灯箱 ${file.name}`} tabIndex={-1} data-testid="lightbox">
        <header className="lb-topbar">
          <div className="lb-title-wrap">
            <div className="lb-title">{file.name}</div>
            <div className="lb-sub">{project.name} · {activeIndex + 1}/{files.length} {natural.w > 0 ? `· ${natural.w}×${natural.h}` : ''}</div>
          </div>
          <div className="lb-nav">
            <button type="button" className="btn btn-secondary btn-icon" onClick={() => go(-1)} aria-label="上一张" title="上一张 (←)" data-testid="lightbox-prev">
              <ArrowLeft size={15} />
            </button>
            <button type="button" className="btn btn-secondary btn-icon" onClick={() => go(1)} aria-label="下一张" title="下一张 (→)" data-testid="lightbox-next">
              <ArrowRight size={15} />
            </button>
          </div>
          <div className="segmented" role="group" aria-label="缩放模式">
            <button type="button" className={`segmented-btn ${zoomMode === 'fit' ? 'active' : ''}`} onClick={() => setZoomMode('fit')} data-testid="lightbox-zoom-fit">适屏</button>
            <button type="button" className={`segmented-btn ${zoomMode === 'actual' ? 'active' : ''}`} onClick={() => setZoomMode('actual')} data-testid="lightbox-zoom-actual">100% 原尺寸</button>
          </div>
          <button type="button" className={`btn btn-secondary btn-sm ${compareRel ? 'is-active' : ''}`} onClick={toggleCompare} data-testid="lightbox-compare-toggle">
            <GitCompareArrows size={14} /> 同步对照
          </button>
          {compareRel && (
            <button className="btn btn-secondary btn-sm" aria-pressed={wipe} onClick={() => setWipe(!wipe)}>{wipe ? '并排' : '卷帘'}</button>
          )}
          {compareRel && (
            <select className="select-input select-sm" value={compareRel} onChange={(e) => setCompareRel(e.target.value)} aria-label="选择对照版本">
              {files.filter((f) => f.rel_path !== file.rel_path).map((f) => <option key={f.rel_path} value={f.rel_path}>{f.name}</option>)}
            </select>
          )}
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose} aria-label="关闭灯箱 (Esc)" title="关闭 (Esc)" data-testid="lightbox-close">
            <X size={17} />
          </button>
        </header>

        <div className="lb-body">
          <div className="lb-stage-area">
            {wipe && compareFile ? <div className="wipe-view">
              <img src={compareFile.url} alt={compareFile.name}/>
              <img src={file.url} alt={file.name} style={{clipPath:`inset(0 ${100-split}% 0 0)`}}/>
              <i style={{left:`${split}%`}}/>
              <input type="range" aria-label="卷帘位置" value={split} onChange={e => setSplit(+e.target.value)}/>
            </div> : <div className={`lb-stage-grid ${compareRel ? 'is-compare' : ''}`}>
              <div className="lb-pane">
                {compareRel && <div className="lb-pane-label">A · {file.name}</div>}
                <LightboxStage
                  file={file}
                  zoomMode={zoomMode}
                  tool={tool}
                  annotations={currentAnns}
                  activeAnnId={activeAnnId}
                  draft={draft}
                  onDraftChange={setDraft}
                  onMarkerClick={handleMarkerClick}
                  markerRef={(id, el) => { if (el) markerRefs.current.set(id, el); else markerRefs.current.delete(id); }}
                  scrollRef={compareRel ? scrollARef : undefined}
                  onScroll={compareRel ? syncScroll : undefined}
                  onNaturalSize={(w, h) => setNatural({ w, h })}
                  stageLabel="main"
                />
              </div>
              {compareRel && compareFile && (
                <div className="lb-pane">
                  <div className="lb-pane-label">B · {compareFile.name}</div>
                  <LightboxStage
                    file={compareFile}
                    zoomMode={zoomMode}
                    tool="off"
                    annotations={[]}
                    scrollRef={scrollBRef}
                    onScroll={syncScroll}
                    stageLabel="compare"
                  />
                </div>
              )}
            </div>}
          </div>
          <LightboxPanel
            tool={tool}
            onToolChange={(next) => { setWipe(false); setTool(next); setDraft(null); }}
            draft={draft}
            note={note}
            onNoteChange={setNote}
            onSubmit={handleSubmit}
            onClearDraft={() => setDraft(null)}
            filter={filter}
            onFilterChange={setFilter}
            allAnnotations={loadingAnns ? [] : currentAnns}
            visibleAnnotations={loadingAnns ? [] : visibleAnns}
            activeAnnId={activeAnnId}
            onCardSelect={handleCardSelect}
            registerCard={(id, el) => { if (el) cardRefs.current.set(id, el); else cardRefs.current.delete(id); }}
            onToggleResolved={handleToggleResolved}
            onDelete={handleDelete}
            onReconcile={handleReconcile}
            onCopyForAi={handleCopyForAi}
            saving={saving}
            error={panelError}
          />
        </div>
      </div>
    </div>
  );
};
