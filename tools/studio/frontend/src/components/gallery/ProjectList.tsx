import React, { useMemo, useState } from 'react';
import { AlertTriangle, Box, FolderOpen, Images, RefreshCw, Search, SlidersHorizontal, Trash2, X } from 'lucide-react';
import type { ProjectSummary, ScanDiagnostic } from '../../types';
import { diagnosticLine } from '../../lib/gallery';
import { ProjectCover } from './ProjectCover';
import { CoverPicker } from './CoverPicker';

interface Props {
  projects: ProjectSummary[];
  totalCount: number;
  loading: boolean;
  error: string | null;
  workspaceState: string;
  warnings: ScanDiagnostic[];
  errors: ScanDiagnostic[];
  ignored: ScanDiagnostic[];
  query: string;
  onQueryChange: (q: string) => void;
  scope: 'all' | 'workspace' | 'archive';
  onScopeChange: (s: 'all' | 'workspace' | 'archive') => void;
  activeRoot: string;
  activeProjectId?: string;
  onOpenProject: (proj: ProjectSummary) => void;
  onOpenEdit?: (proj: ProjectSummary) => void;
  onOpenMaterial?: (proj: ProjectSummary) => void;
  onDeleteProject?: (proj: ProjectSummary) => void;
  onRetry: () => void;
  onSetCover: (projectId: string, relPath: string) => Promise<void>;
}

const MEDIA_RULES: Array<[RegExp, string]> = [
  [/ticket|票/, '票券'], [/badge|徽章/, '徽章'], [/standee|立牌/, '立牌'],
  [/card|卡/, '卡片'], [/poster|海报/, '海报'], [/board|合板/, '合板'],
];
const MEDIA_ORDER = ['票券', '徽章', '立牌', '卡片', '海报', '合板', '其他', '视频动效', '公众号图文'];

function projectMediaTags(p: ProjectSummary): string[] {
  const tags = new Set<string>();
  for (const f of p.finals || []) {
    const name = f.name.toLowerCase();
    const hit = MEDIA_RULES.find(([re]) => re.test(name));
    tags.add(hit ? hit[1] : '其他');
  }
  if (p.video_count > 0) tags.add('视频动效');
  if (p.has_gzh_html) tags.add('公众号图文');
  return [...tags];
}

export const ProjectList: React.FC<Props> = ({
  projects, totalCount, loading, error, workspaceState, warnings, errors, ignored,
  query, onQueryChange, scope, onScopeChange, activeRoot, activeProjectId,
  onOpenProject, onOpenEdit, onOpenMaterial, onDeleteProject, onRetry, onSetCover,
}) => {
  const [diagOpen, setDiagOpen] = useState(errors.length > 0);
  const [pickerProject, setPickerProject] = useState<ProjectSummary | null>(null);
  const [carrier, setCarrier] = useState('');
  const mediaByProject = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const p of projects) map.set(p.project_id, projectMediaTags(p));
    return map;
  }, [projects]);
  const carrierOptions = useMemo(() => {
    const present = new Set<string>();
    for (const tags of mediaByProject.values()) for (const t of tags) present.add(t);
    return MEDIA_ORDER.filter((t) => present.has(t));
  }, [mediaByProject]);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return projects.filter((p) => {
      if (scope === 'workspace' && p.scope === 'archive') return false;
      if (scope === 'archive' && p.scope !== 'archive') return false;
      if (carrier && !(mediaByProject.get(p.project_id) || []).includes(carrier)) return false;
      if (!q) return true;
      return p.name.toLowerCase().includes(q) || p.dir_name.toLowerCase().includes(q) || p.project_id.toLowerCase().includes(q);
    });
  }, [projects, query, scope, carrier, mediaByProject]);

  const hasDiag = warnings.length > 0 || errors.length > 0;
  const fatal = workspaceState === 'root_unreadable' || Boolean(error);
  const noProjects = !loading && projects.length === 0;
  const noFiltered = !loading && projects.length > 0 && filtered.length === 0;

  return (
    <div className="page gallery-page" data-testid="gallery-view">
      <div className="compact-toolbar gallery-toolbar" data-testid="gallery-toolbar" role="toolbar" aria-label="成品画廊筛选工具栏">
        <div className="search-box">
          <Search size={15} aria-hidden="true" />
          <input
            className="input search-input"
            placeholder="搜索项目名、目录或 project_id…"
            aria-label="搜索项目"
            value={query}
            onChange={(e) => onQueryChange(e.target.value)}
          />
          {query && (
            <button type="button" className="input-clear" onClick={() => onQueryChange('')} aria-label="清空搜索">
              <X size={13} />
            </button>
          )}
        </div>
        <div className="segmented" role="group" aria-label="项目范围筛选">
          {([
            ['all', '全部'], ['workspace', '工作区'], ['archive', '归档'],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`segmented-btn ${scope === key ? 'active' : ''}`}
              aria-pressed={scope === key}
              onClick={() => onScopeChange(key)}
            >
              {label}
            </button>
          ))}
        </div>
        <select
          className="select-input"
          aria-label="载体筛选"
          data-testid="gallery-carrier-filter"
          value={carrier}
          onChange={(e) => setCarrier(e.target.value)}
        >
          <option value="">全部载体</option>
          {carrierOptions.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <span className="toolbar-spacer" />
        <button type="button" className="btn btn-secondary btn-icon" onClick={onRetry} aria-label="刷新项目" title="刷新项目">
          <RefreshCw size={15} className={loading ? 'spin' : ''} />
        </button>
      </div>

      {hasDiag && (
        <div className={`diag-banner ${errors.length ? 'is-error' : 'is-warn'}`} role="status">
          <button type="button" className="diag-summary" onClick={() => setDiagOpen((v) => !v)} aria-expanded={diagOpen}>
            <AlertTriangle size={15} />
            <span>
              扫描发现 {errors.length} 条错误、{warnings.length} 条警告
              {ignored.length > 0 ? `，已忽略 ${ignored.length} 个非项目目录` : ''}
            </span>
            <span className="diag-toggle">{diagOpen ? '收起' : '展开原因'}</span>
          </button>
          {diagOpen && (
            <div className="diag-body">
              {errors.map((d, i) => (
                <div key={`e-${i}`} className="diag-line error">{diagnosticLine(d)}</div>
              ))}
              {warnings.map((d, i) => (
                <div key={`w-${i}`} className="diag-line">{diagnosticLine(d)}</div>
              ))}
              <div className="diag-actions">
                <button type="button" className="btn btn-secondary btn-xs" onClick={onRetry}>
                  <RefreshCw size={12} /> 重新扫描
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {loading && projects.length === 0 && (
        <div className="state-panel" role="status" aria-live="polite" data-testid="gallery-loading">
          <div className="state-icon spin-ring" aria-hidden="true" />
          <h2>正在读取工作区…</h2>
          <p>扫描项目身份、成品索引与可靠封面。</p>
          <div className="skeleton-grid" aria-hidden="true">
            {[0, 1, 2].map((i) => <div key={i} className="skeleton-card" />)}
          </div>
        </div>
      )}

      {!loading && fatal && (
        <div className="state-panel" role="alert" data-testid="gallery-fatal">
          <div className="state-icon danger"><AlertTriangle size={22} /></div>
          <h2>{workspaceState === 'root_unreadable' ? '工作区根目录不可读' : '无法获取项目列表'}</h2>
          <p>{error || (errors[0] ? diagnosticLine(errors[0]) : '请检查目录权限或服务状态。')}</p>
          <div className="state-actions">
            <button type="button" className="btn btn-primary" onClick={onRetry}>
              <RefreshCw size={14} /> 重试扫描
            </button>
          </div>
        </div>
      )}

      {noProjects && !fatal && (
        <div className="state-panel" data-testid="gallery-empty">
          <div className="state-icon"><FolderOpen size={22} /></div>
          <h2>还没有可用项目</h2>
          <p>工作区目前为空。创建一个包含 src/index.html 或 export 成品的项目后，点击重新扫描。</p>
          <div className="state-actions">
            <button type="button" className="btn btn-primary" onClick={onRetry}>
              <RefreshCw size={14} /> 重新扫描
            </button>
          </div>
        </div>
      )}

      {noFiltered && (
        <div className="state-panel" data-testid="gallery-no-results">
          <div className="state-icon"><Search size={22} /></div>
          <h2>没有匹配的项目</h2>
          <p>当前搜索词「{query}」或范围 / 载体筛选下没有结果。</p>
          <div className="state-actions">
            <button type="button" className="btn btn-secondary" onClick={() => { onQueryChange(''); onScopeChange('all'); setCarrier(''); }}>
              清除筛选
            </button>
          </div>
        </div>
      )}

      {!fatal && !noProjects && filtered.length > 0 && (
        <div className="project-grid" data-testid="project-grid" aria-label={`项目列表，共 ${filtered.length} 个`}>
          {filtered.map((proj) => {
            const isCurrent = (activeProjectId && activeProjectId === proj.project_id) ||
              (activeRoot && proj.root_path.toLowerCase() === activeRoot.toLowerCase());
            return (
              <article
                key={proj.project_id || proj.id}
                className={`project-card ${isCurrent ? 'is-current' : ''}`}
                tabIndex={0}
                role="button"
                aria-label={`打开项目 ${proj.name}`}
                data-project-id={proj.project_id}
                onClick={() => onOpenProject(proj)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    onOpenProject(proj);
                  }
                }}
              >
                <ProjectCover project={proj} onDesignateCover={() => setPickerProject(proj)} />
                <div className="project-card-body">
                  <div className="project-card-title" title={proj.name}>{proj.name}</div>
                  <div className="project-card-sub" title={proj.dir_name}>{proj.dir_name}</div>
                  <div className="project-card-tags">
                    {isCurrent && <span className="badge accent">当前活跃</span>}
                    {proj.scope === 'archive' && <span className="badge">归档</span>}
                    {proj.has_index_html ? (
                      <span className="badge tone-ok"><SlidersHorizontal size={11} /> 含源稿</span>
                    ) : (
                      <span className="badge">仅成品</span>
                    )}
                    {proj.video_count > 0 && <span className="badge">{proj.video_count} 视频</span>}
                  </div>
                  <div
                    className="project-card-actions"
                    style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 8, paddingTop: 8, borderTop: '1px solid var(--border)' }}
                    onClick={(e) => e.stopPropagation()}
                  >
                    <button
                      type="button"
                      className="btn btn-secondary btn-xs"
                      style={{ flex: 1 }}
                      onClick={() => onOpenProject(proj)}
                      title="进入项目查看全部成品与批注"
                    >
                      <Images size={12} /> 查看成品 ({proj.final_count})
                    </button>
                    {proj.has_index_html && onOpenEdit && (
                      <button
                        type="button"
                        className="btn btn-primary btn-xs"
                        onClick={() => onOpenEdit(proj)}
                        title="选中该项目并直接进入轻编辑画布"
                      >
                        <SlidersHorizontal size={12} /> 轻编辑
                      </button>
                    )}
                    {proj.final_count > 0 && onOpenMaterial && (
                      <button
                        type="button"
                        className="btn btn-ghost btn-icon btn-xs"
                        onClick={() => onOpenMaterial(proj)}
                        title="送入 3D 材质台"
                        aria-label={`3D 材质预览 ${proj.name}`}
                      >
                        <Box size={13} />
                      </button>
                    )}
                    {onDeleteProject && (
                      <button
                        type="button"
                        className="btn btn-ghost btn-icon btn-xs btn-danger-hover"
                        onClick={() => onDeleteProject(proj)}
                        title={`删除项目「${proj.name}」`}
                        aria-label={`删除项目 ${proj.name}`}
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {pickerProject && (
        <CoverPicker project={pickerProject} onClose={() => setPickerProject(null)} onSetCover={onSetCover} />
      )}
      <span className="sr-only">项目总数 {totalCount}</span>
    </div>
  );
};
