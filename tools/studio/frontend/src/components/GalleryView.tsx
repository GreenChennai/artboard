import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, errorMessage } from '../api';
import type {
  Notify, ProjectFileEntry, ProjectSummary, ScanDiagnostic, StudioInfo, VisualAnnotation,
} from '../types';
import { ProjectList } from './gallery/ProjectList';
import { ProjectDetail } from './gallery/ProjectDetail';
import { Lightbox } from './gallery/Lightbox';
import { CoverPicker } from './gallery/CoverPicker';
import { ConfirmDialog } from './common/ConfirmDialog';
import type { AnnTool } from './gallery/lightboxTypes';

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
  onRefreshProjects?: () => void;
}

export const GalleryView: React.FC<Props> = ({
  projects, loading, error, workspaceState, warnings, errors, ignored, activeRoot, info,
  scrollRef, onRetryProjects, onSelectProject, onOpenEdit, onOpenMaterial, onOpenWeChat,
  onOpenReview, onSetCover, onNotify, onActiveWorkChange, onRefreshProjects,
}) => {
  const [query, setQuery] = useState('');
  const [scope, setScope] = useState<'all' | 'workspace' | 'archive'>('all');
  const [openedProjectId, setOpenedProjectId] = useState<string | null>(null);
  const [annotations, setAnnotations] = useState<VisualAnnotation[]>([]);
  const [lightboxRel, setLightboxRel] = useState<string | null>(null);
  const [lightboxTool, setLightboxTool] = useState<AnnTool>('off');
  const [coverTarget, setCoverTarget] = useState<ProjectSummary | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<
    | { kind: 'project'; project: ProjectSummary }
    | { kind: 'file'; project: ProjectSummary; file: ProjectFileEntry }
    | null
  >(null);
  const [deleting, setDeleting] = useState(false);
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

  const approveFile = async (file: ProjectFileEntry) => {
    if (!openedProject) return;
    try {
      const res = await api.approveArtifact({
        project_id: openedProject.project_id,
        url: file.url,
        rel_path: file.rel_path,
      });
      if (res.ok) {
        onNotify(`已校验并登记「${file.name}」，现在可直接复制或交付`, 'success');
        onRefreshProjects?.();
      } else {
        const rawErr = res.detail || res.error || '未知错误';
        onNotify(
          rawErr.includes('UNKNOWN_ENDPOINT')
            ? '后端服务仍为旧进程，请重启桌面端 Artboard Studio 后再试'
            : `校验登记失败：${rawErr}`,
          'danger',
        );
      }
    } catch (err) {
      const msg = errorMessage(err, '校验登记失败');
      onNotify(
        msg.includes('UNKNOWN_ENDPOINT')
          ? '后端服务仍为旧进程，请重启桌面端 Artboard Studio 后再试'
          : msg,
        'danger',
      );
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget || deleting) return;
    setDeleting(true);
    try {
      if (deleteTarget.kind === 'project') {
        const proj = deleteTarget.project;
        const res = await api.deleteProject(proj.project_id);
        if (res.ok) {
          if (openedProjectId === proj.project_id) {
            setOpenedProjectId(null);
            setLightboxRel(null);
            onActiveWorkChange('未选择作品');
          }
          onNotify(
            `已删除项目「${proj.name}」${res.mode === 'recycle_bin' ? '（已移入回收站）' : ''}`,
            'success',
          );
          setDeleteTarget(null);
          onRefreshProjects?.();
        } else {
          onNotify(`删除项目失败：${res.detail || res.error || '未知错误'}`, 'danger');
        }
      } else {
        const { project, file } = deleteTarget;
        const res = await api.deleteProjectFile(project.project_id, file.rel_path);
        if (res.ok) {
          if (lightboxRel === file.rel_path) setLightboxRel(null);
          onNotify(
            `已删除图片「${file.name}」${res.mode === 'recycle_bin' ? '（已移入回收站）' : ''}`,
            'success',
          );
          setDeleteTarget(null);
          onRefreshProjects?.();
        } else {
          onNotify(`删除图片失败：${res.detail || res.error || '未知错误'}`, 'danger');
        }
      }
    } catch (err) {
      onNotify(errorMessage(err, '删除失败'), 'danger');
    } finally {
      setDeleting(false);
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

  const confirmModal = deleteTarget ? (
    <ConfirmDialog
      title={deleteTarget.kind === 'project' ? '删除整个项目？' : '删除这张图片？'}
      targetName={deleteTarget.kind === 'project' ? deleteTarget.project.name : deleteTarget.file.name}
      targetSub={deleteTarget.kind === 'project' ? deleteTarget.project.root_path : `${deleteTarget.project.name} / ${deleteTarget.file.rel_path}`}
      description={
        deleteTarget.kind === 'project'
          ? '将把该项目文件夹（包含全部成品、素材与工程源码）移入系统回收站，移除后画廊列表会立即更新。'
          : '将把这张图片移入系统回收站（不影响项目内其他成品与工程源码）。'
      }
      confirmLabel={deleteTarget.kind === 'project' ? '确认删除项目' : '确认删除图片'}
      busy={deleting}
      onCancel={() => setDeleteTarget(null)}
      onConfirm={() => { confirmDelete().catch(() => {}); }}
    />
  ) : null;

  if (!openedProject) {
    return (
      <>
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
          onOpenEdit={(p) => { onOpenEdit(p).catch((err) => onNotify(errorMessage(err), 'danger')); }}
          onOpenMaterial={(p) => { onOpenMaterial(p, p.cover?.url).catch((err) => onNotify(errorMessage(err), 'danger')); }}
          onDeleteProject={(p) => setDeleteTarget({ kind: 'project', project: p })}
          onRetry={onRetryProjects}
          onSetCover={onSetCover}
        />
        {confirmModal}
      </>
    );
  }

  return (
    <>
      <ProjectDetail
        project={openedProject}
        annotations={annotations}
        onBack={handleBack}
        onOpenLightbox={(file) => {
          setLightboxTool('off');
          setLightboxRel(file.rel_path);
          onActiveWorkChange(file.name);
        }}
        onOpenAnnotate={(file) => {
          setLightboxTool('box');
          setLightboxRel(file.rel_path);
          onActiveWorkChange(file.name);
        }}
        onOpenEdit={(p) => { onOpenEdit(p).catch((err) => onNotify(errorMessage(err), 'danger')); }}
        onOpenMaterial={(p, url) => { onOpenMaterial(p, url).catch((err) => onNotify(errorMessage(err), 'danger')); }}
        onOpenWeChat={(p) => { onOpenWeChat(p).catch((err) => onNotify(errorMessage(err), 'danger')); }}
        onOpenReview={(p) => { onOpenReview(p).catch((err) => onNotify(errorMessage(err), 'danger')); }}
        onDesignateCover={() => setCoverTarget(openedProject)}
        onCopyFile={copyFile}
        onApproveFile={approveFile}
        onDeleteFile={(file) => setDeleteTarget({ kind: 'file', project: openedProject, file })}
        onDeleteProject={(proj) => setDeleteTarget({ kind: 'project', project: proj })}
      />
      {lightboxRel && (
        <Lightbox
          project={openedProject}
          files={allProjectFiles}
          initialRelPath={lightboxRel}
          initialTool={lightboxTool}
          revision={info?.revision ?? null}
          onClose={() => {
            setLightboxRel(null);
            setLightboxTool('off');
            loadAnnotations(openedProject.project_id).catch(() => {});
            onActiveWorkChange(openedProject.name);
          }}
          onNotify={onNotify}
        />
      )}
      {coverTarget && (
        <CoverPicker project={coverTarget} onClose={() => setCoverTarget(null)} onSetCover={onSetCover} />
      )}
      {confirmModal}
    </>
  );
};
