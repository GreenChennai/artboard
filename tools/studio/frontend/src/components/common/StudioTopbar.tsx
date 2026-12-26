import React from 'react';
import {
  Box, Command, Film, FolderOpen, HelpCircle, Images, Moon, Send, Settings, SlidersHorizontal, Sun,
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
  { id: 'gallery', label: '画廊', icon: Images },
  { id: 'edit', label: '轻编辑', icon: SlidersHorizontal },
  { id: 'material', label: '3D 材质', icon: Box },
  { id: 'review', label: '审片', icon: Film },
  { id: 'wechat', label: '公众号', icon: Send },
  { id: 'settings', label: '设置', icon: Settings },
];

export const StudioTopbar: React.FC<Props> = ({
  tab, onTabChange, info, projects, activeProject, activeWork, theme, sseLive, saveStatus, saveStatusTone,
  primaryLabel, primaryDisabled, onSelectProject, onToggleTheme, onPrimary, onOpenShortcuts, onOpenCommand,
}) => {
  const currentId = activeProject?.project_id || info?.project_id || '';
  const known = projects.some((p) => p.project_id === currentId);
  const showSavePill = tab === 'edit' || saveStatusTone === 'warn';
  const versionText = info?.handshake?.product_version ? `v${info.handshake.product_version}` : 'v2.3.2';

  return (
    <header className="studio-topbar" data-testid="topbar">
      <div className="topbar-left">
        <div className="brand-row" title={info?.root || 'Artboard Studio'}>
          <div className="brand-mark" aria-hidden="true">
            <svg className="brand-logo-svg" viewBox="0 0 128 128" fill="none" xmlns="http://www.w3.org/2000/svg">
              <defs>
                <linearGradient id="ab-topbar-l" x1="26" y1="100" x2="73" y2="24" gradientUnits="userSpaceOnUse">
                  <stop offset="0%" stopColor="#1E1B4B" />
                  <stop offset="100%" stopColor="#3730A3" />
                </linearGradient>
                <linearGradient id="ab-topbar-r" x1="55" y1="24" x2="102" y2="100" gradientUnits="userSpaceOnUse">
                  <stop offset="0%" stopColor="#6366F1" />
                  <stop offset="100%" stopColor="#4F46E5" />
                </linearGradient>
              </defs>
              <rect x="4" y="4" width="120" height="120" rx="28" fill="#FFFFFF" stroke="#E4E4E7" strokeWidth="2" />
              <path d="M55 24 L73 24 L45 99 L26 99 Z" fill="url(#ab-topbar-l)" />
              <path d="M55 24 L73 24 L102 99 L83 99 Z" fill="url(#ab-topbar-r)" />
              <polygon points="50,99 64,66 78,99 64,89" fill="#06B6D4" />
            </svg>
          </div>
          <div className="brand-name">Artboard Studio</div>
          <span className="brand-ver-pill">{versionText}</span>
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
                <Icon size={15} />
                <span>{item.label}</span>
                {item.id === 'gallery' && projects.length > 0 && <span className="nav-badge">{projects.length}</span>}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="topbar-right">
        <div className="project-select-wrap topbar-project" title={`${info?.root || ''}${activeWork ? ` · ${activeWork}` : ''}`}>
          <FolderOpen size={14} aria-hidden="true" />
          <select
            className="project-select"
            aria-label="当前项目"
            data-testid="project-select"
            value={known ? currentId : ''}
            onChange={(e) => onSelectProject(e.target.value)}
          >
            {!known && <option value="">{info?.project_name || '选择项目…'}</option>}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>{p.name}</option>
            ))}
          </select>
        </div>

        {showSavePill && (
          <span className={`status-pill save-status topbar-save tone-${saveStatusTone}`} data-testid="save-status">
            <span className={`status-dot ${saveStatusTone === 'ok' ? 'ok' : saveStatusTone === 'warn' ? 'warn' : ''}`} />
            {saveStatus}
          </span>
        )}

        <span
          className="sse-dot-btn"
          title={sseLive ? `实时联动在线 · rev ${info?.revision ?? '—'}` : 'SSE 实时联动重连中'}
          aria-label={sseLive ? '实时联动在线' : '实时联动重连中'}
        >
          <span className={`status-dot ${sseLive ? 'ok' : 'warn'}`} />
        </span>

        <button
          type="button"
          className="btn btn-secondary btn-icon topbar-icon-btn topbar-cmd"
          onClick={onOpenCommand}
          aria-label="快捷命令 (Ctrl+K)"
          title="快捷命令 (Ctrl+K)"
        >
          <Command size={15} />
        </button>
        <button
          type="button"
          className="btn btn-secondary btn-icon topbar-icon-btn topbar-shortcuts"
          onClick={onOpenShortcuts}
          aria-label="快捷键指南 (?)"
          title="快捷键指南 (?)"
          data-testid="shortcuts-toggle"
        >
          <HelpCircle size={15} />
        </button>
        <button
          type="button"
          className="btn btn-secondary btn-icon topbar-icon-btn topbar-theme-btn"
          onClick={onToggleTheme}
          aria-label={theme === 'light' ? '切换暗色主题' : '切换亮色主题'}
          title={theme === 'light' ? '切换暗色主题' : '切换亮色主题'}
          data-testid="theme-toggle"
        >
          {theme === 'light' ? <Moon size={15} /> : <Sun size={15} />}
        </button>

        <span className="topbar-divider" aria-hidden="true" />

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
