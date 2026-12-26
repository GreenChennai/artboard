import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { AgentEvent, Notify, ProjectSummary, ScanDiagnostic, StudioInfo, StudioTab, ThemeMode, ToastMessage } from './types';
import { api, errorMessage } from './api';
import { StudioTopbar } from './components/common/StudioTopbar';
import { ShortcutsModal } from './components/common/ShortcutsModal';
import { ToastHost } from './components/common/ToastHost';
import { GalleryView } from './components/GalleryView';
import { MicroEditView, type MicroEditHandle } from './components/MicroEditView';
import { MaterialLabView } from './components/MaterialLabView';
import { ReviewStationView } from './components/ReviewStationView';
import { WeChatOABridgeView, type WeChatHandle } from './components/WeChatOABridgeView';
import { SettingsView, type SettingsHandle } from './components/SettingsView';

export default function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const saved = localStorage.getItem('artboard_studio_theme');
    if (saved === 'dark' || saved === 'light') return saved;
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  });
  const [tab, setTab] = useState<StudioTab>('gallery');
  const [info, setInfo] = useState<StudioInfo | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<string | null>(null);
  const [workspaceState, setWorkspaceState] = useState('ok');
  const [warnings, setWarnings] = useState<ScanDiagnostic[]>([]);
  const [scanErrors, setScanErrors] = useState<ScanDiagnostic[]>([]);
  const [ignored, setIgnored] = useState<ScanDiagnostic[]>([]);
  const [activeWork, setActiveWork] = useState('未选择作品');
  const [editDirty, setEditDirty] = useState(false);
  const [editStatusText, setEditStatusText] = useState('已保存');
  const [sseLive, setSseLive] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [materialTarget, setMaterialTarget] = useState({ url: '', title: '' });
  const [galleryKey, setGalleryKey] = useState(0);
  const [reviewRefreshTick, setReviewRefreshTick] = useState(0);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cursor, setCursor] = useState(0);
  const palette = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = palette.current;
    if (!cmdOpen || !dialog) return;
    if (!dialog.open) dialog.showModal();
    setCursor(0);
    return () => { if (dialog.open) dialog.close(); };
  }, [cmdOpen]);
  useEffect(() => {
    const forward = (ev: MessageEvent) => {
      if (ev.data?.type !== 'studio:command' || !['review','material'].includes(tab)) return;
      const frame = document.querySelector<HTMLIFrameElement>('.studio-content iframe');
      if (frame?.contentWindow === ev.source && frame && new URL(frame.src).origin === ev.origin) {
        setCmdQuery(''); setCmdOpen(true);
      }
    };
    window.addEventListener('message', forward);
    return () => window.removeEventListener('message', forward);
  }, [tab]);
  const [cmdQuery, setCmdQuery] = useState('');
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const editRef = useRef<MicroEditHandle>(null);
  const wechatRef = useRef<WeChatHandle>(null);
  const settingsRef = useRef<SettingsHandle>(null);
  const timersRef = useRef(new Map<number, number>());
  const toastSeq = useRef(1);

  const dismissToast = useCallback((id: number) => {
    const timer = timersRef.current.get(id);
    if (timer) window.clearTimeout(timer);
    timersRef.current.delete(id);
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const notify: Notify = useCallback((message, tone = 'info', options) => {
    const id = toastSeq.current++;
    const item: ToastMessage = {
      id, message, tone,
      actionLabel: options?.actionLabel,
      onAction: options?.onAction,
      durationMs: options?.durationMs,
    };
    setToasts((prev) => [...prev.slice(-3), item]);
    const duration = options?.durationMs ?? (options?.actionLabel ? 5000 : 3400);
    const timer = window.setTimeout(() => dismissToast(id), duration);
    timersRef.current.set(id, timer);
  }, [dismissToast]);

  useEffect(() => () => {
    timersRef.current.forEach((timer) => window.clearTimeout(timer));
    timersRef.current.clear();
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('artboard_studio_theme', theme);
  }, [theme]);

  const refreshInfo = useCallback(async () => {
    try {
      const data = await api.getInfo();
      setInfo(data);
    } catch (err) {
      notify(errorMessage(err, '读取 Studio 状态失败'), 'danger');
    }
  }, [notify]);

  const refreshProjects = useCallback(async () => {
    setProjectsLoading(true);
    try {
      const res = await api.getProjects();
      if (res.ok) {
        setProjects(res.projects || []);
        setWorkspaceState(res.workspace_state || 'ok');
        setWarnings(res.warnings || []);
        setScanErrors(res.errors || []);
        setIgnored(res.ignored || []);
        setProjectsError(null);
      } else {
        setProjectsError('项目扫描返回失败');
      }
    } catch (err) {
      setProjectsError(errorMessage(err, '无法读取项目列表'));
    } finally {
      setProjectsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshInfo().catch(() => {});
    refreshProjects().catch(() => {});
  }, [refreshInfo, refreshProjects]);

  useEffect(() => {
    const es = new EventSource('/api/events');
    let timer: number | undefined;
    es.onopen = () => setSseLive(true);
    es.onerror = () => setSseLive(false);
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as AgentEvent;
        if (timer) window.clearTimeout(timer);
        timer = window.setTimeout(() => {
          refreshInfo().catch(() => {});
          if (parsed.type === 'render_done' || parsed.type === 'project_switched') {
            refreshProjects().catch(() => {});
          }
        }, 160);
      } catch {
        // ignore keepalive
      }
    };
    return () => {
      if (timer) window.clearTimeout(timer);
      es.close();
    };
  }, [refreshInfo, refreshProjects]);

  const activeProject = useMemo(() => {
    if (!info) return null;
    return projects.find((p) => info.project_id && p.project_id === info.project_id)
      || projects.find((p) => p.root_path.toLowerCase() === info.root.toLowerCase())
      || null;
  }, [projects, info]);

  const selectProject = useCallback(async (proj: ProjectSummary) => {
    await api.selectProject({ project_id: proj.project_id });
    setMaterialTarget({url: proj.cover?.url || '', title: proj.cover?.name || proj.name});
    await refreshInfo();
  }, [refreshInfo]);

  const handleTopbarProject = useCallback(async (projectId: string) => {
    if (!projectId || (tab === 'edit' && editDirty && !window.confirm('切换项目将丢弃未保存的编辑，继续吗？'))) return;
    const proj = projects.find((p) => p.project_id === projectId);
    if (!proj) return;
    if (activeProject?.project_id === projectId && tab !== 'gallery') return;
    try {
      await selectProject(proj);
      if (tab === 'gallery') setGalleryKey((k) => k + 1);
    } catch (err) {
      notify(errorMessage(err, '切换项目失败'), 'danger');
    }
  }, [projects, activeProject, tab, editDirty, selectProject, notify]);

  const navigate = useCallback((next: StudioTab) => {
    if (tab === 'edit' && next !== tab && editDirty && !window.confirm('离开画布将丢弃未保存的编辑，继续吗？')) return;
    setTab(next);
  }, [tab,editDirty]);

  const handleSetCover = useCallback(async (projectId: string, relPath: string) => {
    try {
      await api.setProjectCover(projectId, relPath);
      await refreshProjects();
      notify('已更新项目封面', 'success');
    } catch (err) {
      notify(errorMessage(err, '设置封面失败'), 'danger');
    }
  }, [refreshProjects, notify]);

  const handleOpenEdit = useCallback(async (proj: ProjectSummary) => {
    await selectProject(proj);
    setTab('edit');
  }, [selectProject]);

  const handleOpenMaterial = useCallback(async (proj: ProjectSummary, imageUrl?: string) => {
    await selectProject(proj);
    setMaterialTarget({
      url: imageUrl || proj.cover?.url || proj.finals[0]?.url || '',
      title: imageUrl ? proj.name : (proj.cover?.name || proj.finals[0]?.name || proj.name),
    });
    setTab('material');
  }, [selectProject]);

  const handleOpenWeChat = useCallback(async (proj: ProjectSummary) => {
    await selectProject(proj);
    setTab('wechat');
  }, [selectProject]);

  const handleOpenReview = useCallback(async (proj: ProjectSummary) => {
    await selectProject(proj);
    setTab('review');
  }, [selectProject]);

  const handleSelectMotionProject = useCallback(async (proj: ProjectSummary) => {
    try {
      await selectProject(proj);
      setReviewRefreshTick((t) => t + 1);
    } catch (err) {
      notify(errorMessage(err, '切换动效项目失败'), 'danger');
    }
  }, [selectProject, notify]);

  const handleEditSaveStatus = useCallback((_dirty: boolean, status: string) => {
    setEditDirty(_dirty);
    setEditStatusText(status);
  }, []);

  const goGallery = useCallback(() => setTab('gallery'), []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' ||
        target.tagName === 'SELECT' || target.isContentEditable);
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen((v) => !v);
        setCmdQuery('');
      } else if (e.key === 'Escape' && !typing) {
        setCmdOpen(false);
        setShortcutsOpen(false);
      } else if (e.key === '?' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        setCmdOpen(false);
        setShortcutsOpen((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const primary = useMemo(() => {
    if (tab === 'gallery') return { label: '刷新项目', disabled: false, run: () => { refreshInfo().catch(() => {}); refreshProjects().catch(() => {}); } };
    if (tab === 'edit') return { label: '保存修改', disabled: !info?.has_index_html, run: () => { editRef.current?.save(false).catch(() => {}); } };
    if (tab === 'material') return { label: '独立材质台', disabled: !info?.has_material_viewer, run: () => window.open('/material-viewer/', '_blank', 'noopener,noreferrer') };
    if (tab === 'review') return { label: '重新检测', disabled: false, run: () => { refreshInfo().catch(() => {}); setReviewRefreshTick((t) => t + 1); } };
    if (tab === 'wechat') return { label: '复制到公众号', disabled: false, run: () => { wechatRef.current?.copy().catch(() => {}); } };
    return { label: '保存设置', disabled: false, run: () => { settingsRef.current?.save().catch(() => {}); } };
  }, [tab, info?.has_index_html, info?.has_material_viewer, refreshInfo, refreshProjects]);

  const saveStatus = tab === 'edit' ? (editStatusText || (editDirty ? '未保存' : '已保存')) : '已同步';
  const saveTone: 'ok' | 'warn' | 'info' = tab === 'edit'
    ? (saveStatus.includes('冲突') || saveStatus.includes('未保存') ? 'warn' : saveStatus.includes('保存中') ? 'info' : 'ok')
    : 'ok';

  const commandItems = useMemo(() => {
    const nav: Array<{ id: StudioTab; label: string }> = [
      { id: 'gallery', label: '成品画廊' }, { id: 'edit', label: '轻编辑' },
      { id: 'material', label: '3D 材质' }, { id: 'review', label: '动画审片' },
      { id: 'wechat', label: '公众号' }, { id: 'settings', label: '设置' },
    ];
    const items = [
      ...nav.map((n) => ({ id: `tab:${n.id}`, label: `切换到 ${n.label}`, hint: '导航', run: () => navigate(n.id) })),
      { id: 'theme', label: theme === 'light' ? '切换为暗色主题' : '切换为亮色主题', hint: '外观', run: () => setTheme((t) => (t === 'light' ? 'dark' : 'light')) },
      ...projects.map((p) => ({ id: `proj:${p.project_id}`, label: `切换项目：${p.name}`, hint: `${p.final_count} 成品`, run: () => { handleTopbarProject(p.project_id).catch(() => {}); } })),
    ];
    items.splice(nav.length + 1, 0, { id: 'help', label: '打开快捷键手册', hint: '?', run: () => setShortcutsOpen(true) });
    for (const f of activeProject?.finals || []) {
      const art = activeProject?.artifacts?.find(a => a.rel_path === f.rel_path);
      if (!art || !['quality_pass','approved'].includes(art.verification_status)) continue;
      items.push({id:`export:${art.artifact_id}`, label:`导出原件 · ${f.name}`, hint:art.format, run:() => {
        const a = document.createElement('a'); a.href = f.url; a.download = f.name; a.click();
      }}, {id:`copy:${art.artifact_id}`, label:`复制文件到剪贴板 · ${f.name}`, hint:art.format, run:() => {
        api.copyToClipboard(f.url).then(r => notify(r.ok ? `已复制「${f.name}」到剪贴板` : (r.error || '复制失败'), r.ok ? 'success':'danger')).catch(e => notify(errorMessage(e),'danger'));
      }});
    }
    const q = cmdQuery.toLowerCase().replace(/\s/g,'');
    return !q ? items : items.filter(i => {
      const text = `${i.label} ${i.hint} ${i.id}`.toLowerCase();
      let pos = -1;
      return Array.from(q).every(c => (pos = text.indexOf(c,pos+1)) >= 0);
    });
  }, [projects, theme, cmdQuery, handleTopbarProject, activeProject, notify, navigate]);
  useEffect(() => {
    palette.current?.querySelector('[aria-selected=true]')?.scrollIntoView({block:'nearest'});
  }, [cursor,commandItems]);

  return (
    <div className="studio-app">
      <StudioTopbar
        tab={tab}
        onTabChange={navigate}
        info={info}
        projects={projects}
        activeProject={activeProject}
        activeWork={activeWork}
        theme={theme}
        sseLive={sseLive}
        saveStatus={saveStatus}
        saveStatusTone={saveTone}
        primaryLabel={primary.label}
        primaryDisabled={primary.disabled}
        onSelectProject={handleTopbarProject}
        onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
        onPrimary={primary.run}
        onOpenShortcuts={() => { setCmdOpen(false); setShortcutsOpen(true); }}
        onOpenCommand={() => { setCmdOpen(true); setCmdQuery(''); }}
      />
      <div className="studio-main">
        <main className={`studio-content ${tab === 'edit' ? 'is-edit' : ''} ${tab === 'review' || tab === 'material' || tab === 'wechat' ? 'is-embed' : ''} ${tab === 'gallery' ? 'is-gallery' : ''}`} ref={scrollRef}>
          {tab === 'gallery' && (
            <GalleryView
              key={galleryKey}
              projects={projects}
              loading={projectsLoading}
              error={projectsError}
              workspaceState={workspaceState}
              warnings={warnings}
              errors={scanErrors}
              ignored={ignored}
              activeRoot={info?.root || ''}
              info={info}
              scrollRef={scrollRef}
              onRetryProjects={() => { refreshProjects().catch(() => {}); refreshInfo().catch(() => {}); }}
              onSelectProject={selectProject}
              onOpenEdit={handleOpenEdit}
              onOpenMaterial={handleOpenMaterial}
              onOpenWeChat={handleOpenWeChat}
              onOpenReview={handleOpenReview}
              onSetCover={handleSetCover}
              onNotify={notify}
              onActiveWorkChange={setActiveWork}
              onRefreshProjects={() => { refreshProjects().catch(() => {}); }}
            />
          )}
          {tab === 'edit' && (
            <MicroEditView
              ref={editRef}
              info={info}
              projects={projects}
              onSelectProject={(pid) => { handleTopbarProject(pid).catch(() => {}); }}
              onRefreshInfo={refreshInfo}
              onToast={notify}
              onActiveWorkChange={setActiveWork}
              onSaveStatusChange={handleEditSaveStatus}
            />
          )}
          {tab === 'material' && (
            <MaterialLabView
              key={activeProject?.project_id}
              theme={theme}
              info={info}
              activeProject={activeProject}
              initialImageUrl={materialTarget.url}
              initialTitle={materialTarget.title}
              onToast={notify}
              onActiveWorkChange={setActiveWork}
            />
          )}
          {tab === 'review' && (
            <ReviewStationView
              theme={theme}
              info={info}
              activeProject={activeProject}
              projects={projects}
              refreshSignal={reviewRefreshTick}
              onSelectMotionProject={handleSelectMotionProject}
              onToast={notify}
              onGoGallery={goGallery}
              onRefreshInfo={refreshInfo}
              onActiveWorkChange={setActiveWork}
            />
          )}
          {tab === 'wechat' && (
            <WeChatOABridgeView ref={wechatRef} onToast={notify} onActiveWorkChange={setActiveWork} />
          )}
          {tab === 'settings' && (
            <SettingsView ref={settingsRef} info={info} onRefreshInfo={refreshInfo} onNotify={notify} />
          )}
        </main>
      </div>

      {shortcutsOpen && <ShortcutsModal onClose={() => setShortcutsOpen(false)} />}
      {cmdOpen && (
        <dialog ref={palette} className="modal-card cmd-modal" aria-label="快捷命令" onCancel={() => setCmdOpen(false)} onClick={e => { if (e.target === e.currentTarget) setCmdOpen(false); }} onKeyDown={e => {
          if (e.nativeEvent.isComposing) return;
          const n = commandItems.length;
          if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setCmdOpen(false); }
          if (!n) return;
          if (['ArrowUp','ArrowDown'].includes(e.key)) {
            e.preventDefault(); setCursor((cursor + (e.key === 'ArrowUp' ? n-1 : 1)) % n);
          } else if (e.key === 'Enter' && e.target instanceof HTMLInputElement) {
            e.preventDefault(); commandItems[cursor]?.run(); setCmdOpen(false);
          }
        }}>
          <div className="cmd-modal-inner">
            <input
              autoFocus
              className="input cmd-input"
              placeholder="输入页面、项目名或操作…"
              aria-label="搜索命令"
              value={cmdQuery}
              onChange={(e) => { setCmdQuery(e.target.value); setCursor(0); }}
              role="combobox" aria-expanded="true" aria-controls="commands" aria-activedescendant={commandItems[cursor] ? `command-${cursor}` : undefined}
            />
            <div className="cmd-list" role="listbox" id="commands">
              {commandItems.map((item,i) => (
                <button key={item.id} id={`command-${i}`} role="option" aria-selected={cursor===i} tabIndex={-1} type="button" className="cmd-item" onClick={() => { item.run(); setCmdOpen(false); }}>
                  <span>{item.label}</span>
                  <span className="badge">{item.hint}</span>
                </button>
              ))}
              {commandItems.length === 0 && <div className="empty-inline">没有匹配的命令</div>}
            </div>
            <footer>↑ ↓ 选择　 Enter 执行　 Esc 关闭</footer>
          </div>
        </dialog>
      )}
      <ToastHost toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
