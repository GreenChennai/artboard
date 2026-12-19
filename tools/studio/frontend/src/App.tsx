import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Box,
  Command,
  Film,
  FolderOpen,
  Images,
  Moon,
  Send,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Sun,
} from 'lucide-react';
import { api } from './api';
import type {
  AgentEvent,
  ProjectSummary,
  StudioInfo,
  StudioTab,
  ThemeMode,
  VisualAnnotation,
} from './types';
import { GalleryView } from './components/GalleryView';
import { MicroEditView } from './components/MicroEditView';
import { MaterialLabView } from './components/MaterialLabView';
import { ReviewStationView } from './components/ReviewStationView';
import { WeChatOABridgeView } from './components/WeChatOABridgeView';
import { SettingsView } from './components/SettingsView';

export default function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const saved = localStorage.getItem('artboard_studio_theme');
    return saved === 'dark' ? 'dark' : 'light';
  });
  const [tab, setTab] = useState<StudioTab>('gallery');
  const [info, setInfo] = useState<StudioInfo | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [annotations, setAnnotations] = useState<VisualAnnotation[]>([]);
  const [materialImageUrl, setMaterialImageUrl] = useState<string>('');
  const [sseLive, setSseLive] = useState(false);
  const [latestEvent, setLatestEvent] = useState<AgentEvent | null>(null);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState('');
  const [toast, setToast] = useState<string | null>(null);

  const notify = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast((cur) => (cur === msg ? null : cur)), 3200);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('artboard_studio_theme', theme);
  }, [theme]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen((v) => !v);
        setCmdQuery('');
      }
      if (e.key === 'Escape') setCmdOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const refreshInfo = useCallback(async () => {
    const data = await api.getInfo();
    setInfo(data);
  }, []);

  const refreshProjects = useCallback(async () => {
    const res = await api.getProjects();
    if (res.ok) setProjects(res.projects);
  }, []);

  const refreshAnnotations = useCallback(async () => {
    const res = await api.getAnnotations();
    if (res.ok) setAnnotations(res.annotations);
  }, []);

  useEffect(() => {
    refreshInfo().catch(() => {});
    refreshProjects().catch(() => {});
    refreshAnnotations().catch(() => {});
  }, [refreshInfo, refreshProjects, refreshAnnotations]);

  useEffect(() => {
    const es = new EventSource('/api/events');
    es.onopen = () => setSseLive(true);
    es.onerror = () => setSseLive(false);
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as AgentEvent;
        setLatestEvent(parsed);
        if (parsed.type === 'render_done' || parsed.type === 'project_switched') {
          refreshInfo().catch(() => {});
          refreshProjects().catch(() => {});
        }
        if (parsed.type === 'notes_updated' || parsed.type === 'project_switched') {
          refreshAnnotations().catch(() => {});
        }
      } catch {
        // ignore keepalive
      }
    };
    return () => es.close();
  }, [refreshInfo, refreshProjects, refreshAnnotations]);

  const activeProject = useMemo(() => {
    if (!info) return null;
    return projects.find((p) => p.root_path.toLowerCase() === info.root.toLowerCase()) || null;
  }, [projects, info]);

  const handleSelectProject = async (proj: ProjectSummary) => {
    const res = await api.selectProject(proj.root_path);
    if (res.ok) {
      await Promise.all([refreshInfo(), refreshAnnotations()]);
    }
  };

  const handleAddAnnotation = async (payload: Omit<VisualAnnotation, 'id' | 'created_at'>) => {
    const res = await api.addAnnotation(payload);
    if (res.ok) {
      setAnnotations(res.annotations);
      notify('批注已保存到 review/annotations.json，Agent 可直接读取修改');
    }
  };

  const handleResolveAnnotation = async (id: string) => {
    const res = await api.resolveAnnotation(id);
    if (res.ok) {
      setAnnotations(res.annotations);
      notify('已标记该条批注为已解决');
    }
  };

  const handleDeleteAnnotation = async (id: string) => {
    const next = annotations.filter((a) => a.id !== id);
    const res = await api.replaceAnnotations(next);
    if (res.ok) {
      setAnnotations(res.annotations);
      notify('已删除该条批注');
    }
  };

  const openAnnCount = annotations.filter((a) => a.status === 'open').length;

  const navItems: Array<{ id: StudioTab; label: string; icon: React.ComponentType<{ size?: number | string }>; badge?: string }> = [
    { id: 'gallery', label: '成品画廊', icon: Images, badge: String(projects.length || '') },
    { id: 'edit', label: '轻编辑与图层', icon: SlidersHorizontal, badge: openAnnCount > 0 ? String(openAnnCount) : '' },
    { id: 'material', label: '3D 材质台', icon: Box },
    { id: 'review', label: '动画审片台', icon: Film },
    { id: 'wechat', label: '公众号一键复制', icon: Send },
    { id: 'settings', label: '设置与连通', icon: Settings },
  ];

  const cmdMatches = useMemo(() => {
    const q = cmdQuery.trim().toLowerCase();
    const actions: Array<{ id: string; label: string; hint: string; run: () => void }> = [
      ...navItems.map((n) => ({
        id: `tab:${n.id}`,
        label: `切换到 ${n.label}`,
        hint: '工作区',
        run: () => setTab(n.id),
      })),
      {
        id: 'theme',
        label: theme === 'light' ? '切换为深色主题' : '切换为亮白主题',
        hint: '外观',
        run: () => setTheme((t) => (t === 'light' ? 'dark' : 'light')),
      },
      ...projects.slice(0, 12).map((p) => ({
        id: `proj:${p.id}`,
        label: `切换项目：${p.name}`,
        hint: `${p.final_count} 成品`,
        run: () => {
          handleSelectProject(p).catch(() => {});
          setTab('gallery');
        },
      })),
    ];
    if (!q) return actions;
    return actions.filter((a) => a.label.toLowerCase().includes(q) || a.hint.toLowerCase().includes(q));
  }, [cmdQuery, projects, theme]);

  return (
    <div className="studio-app">
      <aside className="studio-sidebar">
        <div className="brand-row">
          <div className="brand-mark" aria-hidden="true">
            <Sparkles size={15} />
          </div>
          <div className="brand-meta">
            <div className="brand-name">Artboard Studio</div>
            <div className="brand-ver">v{info?.version || '2.3.0'} · Unified</div>
          </div>
        </div>

        <div className="nav-section-label">工作区</div>
        <nav className="nav-list" aria-label="主工作区导航">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                className={`nav-item ${tab === item.id ? 'active' : ''}`}
                onClick={() => setTab(item.id)}
              >
                <Icon size={15} />
                <span>{item.label}</span>
                {item.badge && <span className="nav-badge">{item.badge}</span>}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <button className="cmd-trigger" onClick={() => setCmdOpen(true)}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Command size={13} /> 快捷命令
            </span>
            <span className="kbd">Ctrl K</span>
          </button>
        </div>
      </aside>

      <div className="studio-main">
        <header className="studio-topbar">
          <div className="topbar-left">
            <div className="project-pill" title={info?.root || ''}>
              <FolderOpen size={13} style={{ color: 'var(--accent)', flex: 'none' }} />
              <span>{info?.project_name || '加载中…'}</span>
            </div>
            {info && (
              <span style={{ fontSize: 12, color: 'var(--muted)', fontFamily: 'var(--font-mono)' }}>
                {info.canvas.width}×{info.canvas.height} · rev #{info.revision}
              </span>
            )}
          </div>

          <div className="topbar-right">
            <div className="status-pill" title="Agent / Studio SSE 实时联动状态">
              <span className={`dot ${sseLive ? 'ok' : 'warn'}`} />
              <span>{sseLive ? 'Agent Live' : '连接中'}</span>
            </div>
            <button
              className="btn btn-icon"
              onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
              title={theme === 'light' ? '切换深色模式' : '切换亮色模式'}
            >
              {theme === 'light' ? <Moon size={15} /> : <Sun size={15} />}
            </button>
          </div>
        </header>

        <main className="studio-content">
          {tab === 'gallery' && (
            <GalleryView
              projects={projects}
              activeRoot={info?.root || ''}
              annotations={annotations}
              onSelectProject={handleSelectProject}
              onOpenEdit={async (p) => {
                await handleSelectProject(p);
                setTab('edit');
              }}
              onOpenMaterial={async (p, imgUrl) => {
                await handleSelectProject(p);
                if (imgUrl) setMaterialImageUrl(imgUrl);
                setTab('material');
              }}
              onOpenWeChat={async (p) => {
                await handleSelectProject(p);
                setTab('wechat');
              }}
              onOpenReview={async (p) => {
                await handleSelectProject(p);
                setTab('review');
              }}
              onAddAnnotation={handleAddAnnotation}
              onResolveAnnotation={handleResolveAnnotation}
              onDeleteAnnotation={handleDeleteAnnotation}
              onNotify={notify}
            />
          )}

          {tab === 'edit' && (
            <MicroEditView
              info={info}
              projects={projects}
              onSelectProject={handleSelectProject}
              onRefreshInfo={refreshInfo}
              onToast={notify}
            />
          )}

          {tab === 'material' && (
            <MaterialLabView
              theme={theme}
              projects={projects}
              initialImageUrl={materialImageUrl}
              initialTitle={activeProject?.name || info?.project_name || ''}
              onToast={notify}
            />
          )}

          {tab === 'review' && (
            <ReviewStationView
              theme={theme}
              projects={projects}
              activeRoot={info?.root || ''}
              onSelectProject={handleSelectProject}
              onToast={notify}
            />
          )}

          {tab === 'wechat' && (
            <WeChatOABridgeView onToast={notify} />
          )}

          {tab === 'settings' && (
            <SettingsView
              onNotify={notify}
              onSettingsSaved={async () => {
                await Promise.all([refreshInfo(), refreshProjects()]);
              }}
            />
          )}
        </main>
      </div>

      {cmdOpen && (
        <div className="modal-backdrop" onClick={() => setCmdOpen(false)}>
          <div className="cmd-modal" onClick={(e) => e.stopPropagation()}>
            <input
              autoFocus
              className="cmd-input"
              placeholder="输入工作区、项目名或操作…"
              value={cmdQuery}
              onChange={(e) => setCmdQuery(e.target.value)}
            />
            <div className="cmd-list">
              {cmdMatches.map((item) => (
                <button
                  key={item.id}
                  className="cmd-item"
                  onClick={() => {
                    item.run();
                    setCmdOpen(false);
                  }}
                >
                  <span>{item.label}</span>
                  <span className="tag-pill">{item.hint}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
