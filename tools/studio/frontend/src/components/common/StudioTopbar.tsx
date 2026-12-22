import React from 'react';
import {
  Box, Command, Film, FolderOpen, HelpCircle, Images, Moon, Send, Settings, SlidersHorizontal, Sparkles, Sun,
  type LucideProps,
} from 'lucide-react';
import type { ProjectSummary, StudioInfo, StudioTab, ThemeMode } from '../../types';

interface Props {
  tab: StudioTab;
  onTabChange: (tab: StudioTab) => void;
  info: StudioInfo | null;
  projects: ProjectSummary[];
  activeProject: ProjectSummary | null;
  activeWork: string;
  theme: ThemeMode;
  sseLive: boolean;
  saveStatus: string;
  saveStatusTone: 'ok' | 'warn' | 'info';
  primaryLabel: string;
  primaryDisabled?: boolean;
  onSelectProject: (projectId: string) => void;
  onToggleTheme: () => void;
  onPrimary: () => void;
  onOpenShortcuts: () => void;
  onOpenCommand: () => void;
}

const NAV: Array<{ id: StudioTab; label: string; icon: React.ComponentType<LucideProps> }> = [
  { id: 'gallery', label: '成品画廊', icon: Images },
  { id: 'edit', label: '轻编辑', icon: SlidersHorizontal },
  { id: 'material', label: '3D 材质', icon: Box },
  { id: 'review', label: '动画审片', icon: Film },
  { id: 'wechat', label: '公众号', icon: Send },
  { id: 'settings', label: '设置', icon: Settings },
];

export const StudioTopbar: React.FC<Props> = ({
  tab, onTabChange, info, projects, activeProject, activeWork, theme, sseLive, saveStatus, saveStatusTone,
  primaryLabel, primaryDisabled, onSelectProject, onToggleTheme, onPrimary, onOpenShortcuts, onOpenCommand,
}) => {
  const currentId = activeProject?.project_id || info?.project_id || '';
  const known = projects.some((p) => p.project_id === currentId);
  return (
    <header className="studio-topbar" data-testid="topbar">
      <div className="topbar-left">
        <div className="brand-row" title={info?.root || 'Artboard Studio'}>
          <div className="brand-mark" aria-hidden="true"><Sparkles size={17} /></div>
          <div className="brand-name">Artboard Studio</div>
        </div>
        <nav className="topbar-nav" aria-label="工作区导航">
          {NAV.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${tab === item.id ? 'active' : ''}`}
                aria-current={tab === item.id ? 'page' : undefined}
                data-testid={`nav-${item.id}`}
                onClick={() => onTabChange(item.id)}
              >
                <Icon size={16} />
                <span>{item.label}</span>
                {item.id === 'gallery' && projects.length > 0 && <span className="nav-badge">{projects.length}</span>}
              </button>
            );
          })}
        </nav>
      </div>
      <div className="topbar-right">
        <div className="project-select-wrap topbar-project" title={info?.root || ''}>
          <FolderOpen size={15} aria-hidden="true" />
          <select
            className="project-select"
            aria-label="当前项目"
            data-testid="project-select"
            value={known ? currentId : ''}
            onChange={(e) => onSelectProject(e.target.value)}
          >
            {!known && <option value="">{info?.project_name || '加载项目…'}</option>}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>{p.name}</option>
            ))}
          </select>
        </div>
        <span className="topbar-work" data-testid="active-work" title={activeWork || '未选择作品'}>
          {activeWork || '未选择作品'}
        </span>
        <span className="rev-chip" data-testid="revision-badge">rev {info?.revision ?? '—'}</span>
        <span className={`status-pill save-status topbar-save tone-${saveStatusTone}`} data-testid="save-status">
          <span className={`status-dot ${saveStatusTone === 'ok' ? 'ok' : saveStatusTone === 'warn' ? 'warn' : ''}`} />
          {saveStatus}
        </span>
        <span className="sse-indicator" title={sseLive ? 'SSE 实时联动在线' : 'SSE 重连中'}>
          <span className={`status-dot ${sseLive ? 'ok' : 'warn'}`} />
          <span className="sse-label">{sseLive ? '实时' : '重连中'}</span>
        </span>
        <button
          type="button"
          className="btn btn-secondary btn-icon topbar-icon-btn topbar-cmd"
          onClick={onOpenCommand}
          aria-label="快捷命令 (Ctrl+K)"
          title="快捷命令 (Ctrl+K)"
        >
          <Command size={16} />
        </button>
        <button
          type="button"
          className="btn btn-secondary topbar-btn topbar-shortcuts"
          onClick={onOpenShortcuts}
          aria-label="快捷键指南 (?)"
          title="快捷键指南 (?)"
          data-testid="shortcuts-toggle"
        >
          <HelpCircle size={16} />
          <span className="topbar-shortcuts-label">快捷键</span>
        </button>
        <button
          type="button"
          className="btn btn-secondary btn-icon topbar-icon-btn topbar-theme-btn"
          onClick={onToggleTheme}
          aria-label={theme === 'light' ? '切换暗色主题' : '切换亮色主题'}
          title={theme === 'light' ? '切换暗色主题（不重载作品）' : '切换亮色主题（不重载作品）'}
          data-testid="theme-toggle"
        >
          {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
        </button>
        <button
          type="button"
          className="btn btn-primary topbar-primary"
          onClick={onPrimary}
          disabled={primaryDisabled}
          data-testid="primary-action"
        >
          {primaryLabel}
        </button>
      </div>
    </header>
  );
};
