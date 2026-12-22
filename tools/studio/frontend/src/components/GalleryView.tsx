import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, errorMessage } from '../api';
import type {
  Notify, ProjectFileEntry, ProjectSummary, ScanDiagnostic, StudioInfo, VisualAnnotation,
} from '../types';
import { ProjectList } from './gallery/ProjectList';
import { ProjectDetail } from './gallery/ProjectDetail';
import { Lightbox } from './gallery/Lightbox';
import { CoverPicker } from './gallery/CoverPicker';

interface Props {
  projects: ProjectSummary[];
  loading: boolean;
  error: string | null;
  workspaceState: string;
  warnings: ScanDiagnostic[];
  errors: ScanDiagnostic[];
  ignored: ScanDiagnostic[];
  activeRoot: string;
  info: StudioInfo | null;
  scrollRef: React.RefObject<HTMLDivElement>;
  onRetryProjects: () => void;
  onSelectProject: (proj: ProjectSummary) => Promise<void>;
  onOpenEdit: (proj: ProjectSummary) => Promise<void>;
  onOpenMaterial: (proj: ProjectSummary, imageUrl?: string) => Promise<void>;
  onOpenWeChat: (proj: ProjectSummary) => Promise<void>;
  onOpenReview: (proj: ProjectSummary) => Promise<void>;
  onSetCover: (projectId: string, relPath: string) => Promise<void>;
  onNotify: Notify;
  onActiveWorkChange: (name: string) => void;
}

export const GalleryView: React.FC<Props> = ({
  projects, loading, error, workspaceState, warnings, errors, ignored, activeRoot, info,
  scrollRef, onRetryProjects, onSelectProject, onOpenEdit, onOpenMaterial, onOpenWeChat,
  onOpenReview, onSetCover, onNotify, onActiveWorkChange,
}) => {
  const [query, setQuery] = useState('');
  const [scope, setScope] = useState<'all' | 'workspace' | 'archive'>('all');
  const [openedProjectId, setOpenedProjectId] = useState<string | null>(null);
  const [annotations, setAnnotations] = useState<VisualAnnotation[]>([]);
  const [lightboxRel, setLightboxRel] = useState<string | null>(null);
  const [coverTarget, setCoverTarget] = useState<ProjectSummary | null>(null);
  const savedScroll = useRef(0);
  const pendingScroll = useRef<number | null>(null);
  const activeProjectId = info?.project_id || undefined;

  const openedProject = useMemo(
    () => (openedProjectId ? projects.find((p) => p.project_id === openedProjectId) || null : null),
    [projects, openedProjectId],
  );

  const loadAnnotations = useCallback(async (projectId: string) => {
    try {
      const res = await api.getAnnotations(projectId);
      setAnnotations(res.annotations || []);
    } catch {
      setAnnotations([]);
    }
  }, []);

  useEffect(() => {
    if (openedProject?.project_id) loadAnnotations(openedProject.project_id).catch(() => {});
  }, [openedProject?.project_id, loadAnnotations]);

  useEffect(() => {
    if (openedProjectId && !openedProject && !loading) {
      setOpenedProjectId(null);
    }
  }, [openedProjectId, openedProject, loading]);

  const handleOpenProject = async (proj: ProjectSummary) => {
    savedScroll.current = scrollRef.current?.scrollTop || 0;
    pendingScroll.current = null;
    setOpenedProjectId(proj.project_id);
    setLightboxRel(null);
    onActiveWorkChange(proj.cover?.name || '项目总览');
    try {
      await onSelectProject(proj);
      await loadAnnotations(proj.project_id);
    } catch (err) {
      onNotify(errorMessage(err, '切换项目失败'), 'danger');
    }
  };

  const handleBack = () => {
    pendingScroll.current = savedScroll.current;
    setOpenedProjectId(null);
    setLightboxRel(null);
    onActiveWorkChange('未选择作品');
  };

  useEffect(() => {
    if (openedProjectId !== null || pendingScroll.current === null) return;
    const y = pendingScroll.current;
    pendingScroll.current = null;
    const timers: number[] = [];
    let raf = 0;
    const apply = () => {
      const el = scrollRef.current;
      if (!el || y <= 0) return;
      // wait until the restored grid is tall enough to scroll; retry across layout flushes
      if (el.scrollHeight - el.clientHeight < y) return;
      if (el.scrollTop !== y) el.scrollTop = y;
    };
    const schedule = () => {
      raf = requestAnimationFrame(() => {
        apply();
        requestAnimationFrame(apply);
      });
    };
    schedule();
    for (const delay of [80, 180, 320, 480]) timers.push(window.setTimeout(apply, delay));
    return () => {
      cancelAnimationFrame(raf);
      timers.forEach((t) => window.clearTimeout(t));
    };
  }, [openedProjectId, scrollRef]);

  const copyFile = async (file: ProjectFileEntry) => {
    try {
      const res = await api.copyToClipboard(file.url);
      if (res.ok) onNotify(`已复制文件「${file.name}」到剪贴板`, 'success');
      else onNotify(`复制失败：${res.error || '未知错误'}`, 'danger');
    } catch (err) {
      onNotify(errorMessage(err, '复制失败'), 'danger');
    }
  };

  const trayDrag = async (file: ProjectFileEntry) => {
    try {
      const art = openedProject?.artifacts?.find(a => a.rel_path === file.rel_path);
      if (!art || !['approved', 'quality_pass'].includes(art.verification_status)) return onNotify('请先校验并登记这份成品', 'info');
      const res = await api.openTrayDrag(file.url, art);
      onNotify(res.message || res.error || (res.ok ? `已唤起托盘：${file.name}` : '托盘未就绪'), res.ok ? 'success' : 'danger');
    } catch (err) {
      onNotify(errorMessage(err, '拖出失败'), 'danger');
    }
  };

  const allProjectFiles = useMemo<ProjectFileEntry[]>(() => {
    if (!openedProject) return [];
    return [...openedProject.finals, ...openedProject.assets];
  }, [openedProject]);

  const lightboxOpen = Boolean(lightboxRel && openedProject);
  useEffect(() => {
    if (lightboxOpen && openedProject) {
      const file = allProjectFiles.find((f) => f.rel_path === lightboxRel);
      if (file) onActiveWorkChange(file.name);
    }
  }, [lightboxOpen, lightboxRel, openedProject, allProjectFiles, onActiveWorkChange]);

  if (!openedProject) {
    return (
      <ProjectList
        projects={projects}
        totalCount={projects.length}
        loading={loading}
        error={error}
        workspaceState={workspaceState}
        warnings={warnings}
        errors={errors}
        ignored={ignored}
        query={query}
        onQueryChange={setQuery}
        scope={scope}
        onScopeChange={setScope}
        activeRoot={activeRoot}
        activeProjectId={activeProjectId}
        onOpenProject={handleOpenProject}
        onRetry={onRetryProjects}
        onSetCover={onSetCover}
      />
    );
  }

  return (
    <>
      <ProjectDetail
        project={openedProject}
        annotations={annotations}
        onBack={handleBack}
        onOpenLightbox={(file) => {
          setLightboxRel(file.rel_path);
          onActiveWorkChange(file.name);
        }}
        onOpenEdit={(p) => { onOpenEdit(p).catch((err) => onNotify(errorMessage(err), 'danger')); }}
        onOpenMaterial={(p, url) => { onOpenMaterial(p, url).catch((err) => onNotify(errorMessage(err), 'danger')); }}
        onOpenWeChat={(p) => { onOpenWeChat(p).catch((err) => onNotify(errorMessage(err), 'danger')); }}
        onOpenReview={(p) => { onOpenReview(p).catch((err) => onNotify(errorMessage(err), 'danger')); }}
        onDesignateCover={() => setCoverTarget(openedProject)}
        onCopyFile={copyFile}
        onTrayDrag={trayDrag}
      />
      {lightboxRel && (
        <Lightbox
          project={openedProject}
          files={allProjectFiles}
          initialRelPath={lightboxRel}
          revision={info?.revision ?? null}
          onClose={() => {
            setLightboxRel(null);
            onActiveWorkChange(openedProject.name);
          }}
          onNotify={onNotify}
        />
      )}
      {coverTarget && (
        <CoverPicker project={coverTarget} onClose={() => setCoverTarget(null)} onSetCover={onSetCover} />
      )}
    </>
  );
};
