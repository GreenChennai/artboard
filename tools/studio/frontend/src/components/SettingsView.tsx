import React, { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle, CheckCircle2, ClipboardPaste, Copy, Cpu, Download, Eye, FileUp, FolderOpen, FolderPlus,
  HardDrive, KeyRound, Plus, RefreshCw, Save, SearchCheck, Shield, Sparkles, Trash2, Type,
  UploadCloud, Wifi, XCircle,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import { OMNISVG_PATH_KEYS, VectorAiSection } from './VectorAiSection';
import type {
  FontItem, FontsPayload, HubStatus, Notify, OmniSvgProbe, PastePreviewItem, PastePreviewResponse,
  PathValidation, SettingField, SettingRuntime, SettingsDetectResponse, SettingsPayload,
  StudioInfo,
} from '../types';

interface Props {
  info: StudioInfo | null;
  onRefreshInfo: () => Promise<void>;
  onNotify: Notify;
}

export interface SettingsHandle {
  save: () => Promise<void>;
}

type TabId = 'paths' | 'vector' | 'fonts' | 'secrets' | 'diagnostics';
type FontFilter = 'all' | 'user' | 'builtin';

const PATH_FIELDS = ['studio_dir', 'kiln_cli_exe', 'ffmpeg', 'chromium', 'arachne_cli'] as const;
type PathKey = typeof PATH_FIELDS[number];

const PATH_KINDS: Record<string, 'file' | 'dir'> = {
  studio_dir: 'dir',
  kiln_cli_exe: 'file',
  ffmpeg: 'file',
  chromium: 'file',
  arachne_cli: 'file',
  omnisvg_repo_dir: 'dir',
  omnisvg_weight_path: 'dir',
  omnisvg_python: 'file',
};

const PATH_FILTERS: Record<string, Array<[string, string]>> = {
  kiln_cli_exe: [['Kiln CLI', '*.exe'], ['所有文件', '*.*']],
  ffmpeg: [['FFmpeg', 'ffmpeg.exe'], ['所有可执行文件', '*.exe'], ['所有文件', '*.*']],
  chromium: [['浏览器', 'msedge.exe;chrome.exe;chromium.exe'], ['所有可执行文件', '*.exe'], ['所有文件', '*.*']],
  arachne_cli: [['Arachne CLI', 'arachne.exe'], ['所有可执行文件', '*.exe'], ['所有文件', '*.*']],
  omnisvg_python: [['Python 解释器', 'python.exe;python3.exe'], ['所有可执行文件', '*.exe'], ['所有文件', '*.*']],
};

const SOURCE_LABEL: Record<string, string> = {
  config: '本地设置',
  auto: '自动识别',
  env: '环境覆盖',
  missing: '未检测到',
};

const GROUP_LABELS: Record<string, string> = {
  paths: '环境与路径',
  vector_ai: 'AI 矢量引擎 · OmniSVG（可选）',
  vision: '视觉检查与 OCR',
  network: '网络与代理',
  integration: 'MCP 与浏览器扩展',
  assets: '图库与参考源密钥',
};

const TABS: Array<{ id: TabId; label: string; icon: React.ReactNode }> = [
  { id: 'paths', label: '环境与路径', icon: <HardDrive size={15} /> },
  { id: 'vector', label: 'AI 矢量引擎', icon: <Sparkles size={15} /> },
  { id: 'fonts', label: '字体管理', icon: <Type size={15} /> },
  { id: 'secrets', label: '密钥与集成', icon: <KeyRound size={15} /> },
  { id: 'diagnostics', label: '诊断与粘贴', icon: <Wifi size={15} /> },
];

const FONT_EXT_RE = /\.(ttf|otf|woff2|ttc)$/i;
const CSS_FORMAT: Record<string, string> = {
  ttf: 'truetype', otf: 'opentype', ttc: 'collection', woff2: 'woff2',
};

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function cssFormat(font: FontItem): string {
  return CSS_FORMAT[String(font.format || '').toLowerCase()] || 'truetype';
}

function makeFontFaceCss(font: FontItem): string {
  const range = font.weight_range && font.weight_range.length === 2 ? font.weight_range : [font.weight, font.weight];
  const hasRange = font.is_variable && range[1] > range[0];
  const weight = hasRange ? `${range[0]} ${range[1]}` : String(font.weight);
  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  return [
    '@font-face {',
    `  font-family: "${font.css_family}";`,
    `  src: url("${origin}${font.preview_url}") format("${cssFormat(font)}");`,
    `  font-weight: ${weight};`,
    '  font-style: normal;',
    '  font-display: swap;',
    '}',
  ].join('\n');
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // 回退到临时 textarea。
  }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

function errorText(err: unknown, fallback: string): string {
  if (err && typeof err === 'object' && 'data' in err) {
    const data = (err as { data?: Record<string, unknown> }).data;
    const detail = data?.detail ? String(data.detail) : '';
    const code = String((err as { message?: string }).message || fallback);
    return detail ? `${code} · ${detail}` : code;
  }
  return errorMessage(err, fallback);
}

function SourceBadge({ source, envOverride }: { source?: string; envOverride?: boolean }) {
  const key = String(source || 'missing');
  const tone = key === 'env' ? 'tone-warn' : key === 'config' ? 'tone-ok' : key === 'auto' ? 'tone-ok' : '';
  return <span className={`badge source-badge ${tone}`} data-source={key}>{SOURCE_LABEL[key] || key}{envOverride ? ' · ENV' : ''}</span>;
}

interface PathStatusProps {
  fieldKey: PathKey;
  value: string;
  runtime?: SettingRuntime;
  validation: PathValidation | null | undefined;
  pending: boolean;
  busy: boolean;
}

function PathStatusLine({ fieldKey, value, runtime, validation, pending, busy }: PathStatusProps) {
  if (busy) return <div className="path-status"><span className="status-dot warn" />正在实时校验路径与版本…</div>;
  if (pending && !validation) return <div className="path-status pending">已修改，失焦或点击「校验」后实时检查。</div>;
  const info: (PathValidation | SettingRuntime | undefined) = validation || runtime;
  const typed = String(value || '').trim();
  const effectivePath = typed || String(info?.path || '').trim();
  if (!effectivePath && !info?.path) {
    return (
      <div className="path-status muted">
        {fieldKey === 'studio_dir' ? '未指定本地工作目录，将使用默认 Studio 工作区。' : '未检测到可用路径；可留空自动探测，或手动填写 / 浏览选择。'}
      </div>
    );
  }
  if (info?.valid === false || info?.exists === false) {
    const reason = info?.error === 'NOT_A_FILE' ? '目标不是文件'
      : info?.error === 'NOT_A_DIRECTORY' ? '目标不是目录'
        : info?.error === 'PATH_NOT_ABSOLUTE' ? '请填写本机绝对路径'
          : info?.error === 'INVALID_PATH' ? '路径包含非法字符'
            : info?.error === 'VERSION_PROBE_FAILED' ? '文件存在，但版本探测失败（不是有效可执行工具）'
              : info?.error === 'KILN_PROBE_TIMEOUT' ? '版本探测超时'
                : info?.error === 'FFMPEG_PROBE_TIMEOUT' ? 'FFmpeg 版本探测超时'
                  : '路径不存在或当前不可用';
    return <div className="path-status danger"><XCircle size={13} />{reason}{typed ? `：${effectivePath}` : ''}</div>;
  }
  if (!info) return <div className="path-status muted">等待校验…</div>;
  const resolvedNote = info.path && typed && info.path !== typed ? <code className="path-resolved">{info.path}</code> : null;
  if (fieldKey === 'kiln_cli_exe') {
    const version = String(info.version || '');
    const meets = info.meets_baseline === true;
    const pre = info.is_prerelease === true;
    if (meets && !pre) {
      return (
        <div className="path-status ok">
          <CheckCircle2 size={13} />SemVer {version} · 达到基线 ≥ 0.16.0
          {resolvedNote}
        </div>
      );
    }
    return (
      <div className="path-status warn">
        <AlertTriangle size={13} />SemVer {version || '未知'} · {meets ? '预发布版本（需显式启用）' : '低于基线 0.16.0'}（仍可保存）
        {resolvedNote}
      </div>
    );
  }
  if (fieldKey === 'ffmpeg') {
    const ok = Boolean(info.version_ok && info.ffprobe_ok);
    return (
      <div className={`path-status ${ok ? 'ok' : 'warn'}`}>
        {ok ? <CheckCircle2 size={13} /> : <AlertTriangle size={13} />}
        FFmpeg {info.version || '版本未知'} · {info.ffprobe_ok ? `同目录 FFprobe ${info.ffprobe_version || '就绪'}` : '同目录缺少可用 FFprobe'}
        {resolvedNote}
      </div>
    );
  }
  if (fieldKey === 'chromium') {
    return <div className="path-status ok"><CheckCircle2 size={13} />浏览器可执行文件可用{info.browser ? ` · ${info.browser}` : ''}{resolvedNote}</div>;
  }
  if (fieldKey === 'studio_dir') {
    return <div className="path-status ok"><CheckCircle2 size={13} />工作目录存在且可用{resolvedNote}</div>;
  }
  return <div className="path-status ok"><CheckCircle2 size={13} />{fieldKey === 'arachne_cli' ? `Arachne CLI 可用${info.version ? ` · ${info.version}` : ''}` : '文件存在且可用'}{resolvedNote}</div>;
}

interface PathRowProps {
  field: SettingField;
  fieldKey: PathKey;
  value: string;
  runtime?: SettingRuntime;
  validation: PathValidation | null | undefined;
  pending: boolean;
  busy: boolean;
  detecting: boolean;
  detection?: SettingRuntime;
  recommended?: string;
  onDetectApply: (key: PathKey) => void;
  onChange: (key: string, value: string) => void;
  onBlur: (key: PathKey) => void;
  onValidate: (key: PathKey) => void;
  onBrowse: (key: PathKey) => void;
}

function PathRow({
  field, fieldKey, value, runtime, validation, pending, busy, detecting, detection, recommended,
  onDetectApply, onChange, onBlur, onValidate, onBrowse,
}: PathRowProps) {
  const rec = String(recommended || '');
  const current = String(value || '').trim();
  const showRecommendation = Boolean(rec) && rec.toLowerCase() !== current.toLowerCase();
  const recVersion = String(detection?.version || '');
  return (
    <div className="path-row" data-testid={`path-row-${fieldKey}`}>
      <div className="path-row-head">
        <div className="path-label-wrap">
          <strong>{field.label}</strong>
          <code>{fieldKey}</code>
        </div>
        <SourceBadge source={runtime?.source || field.source} envOverride={Boolean(runtime?.env_override)} />
      </div>
      <div className="path-input-row">
        <input
          className="input path-input"
          type="text"
          spellCheck={false}
          aria-label={field.label}
          data-testid={`path-input-${fieldKey}`}
          value={value}
          placeholder={runtime?.path ? `自动解析：${runtime.path}` : (fieldKey === 'studio_dir' ? '选择或填写工作目录绝对路径' : '填写绝对路径，或点击浏览 / 重新检测')}
          onChange={(e) => onChange(fieldKey, e.target.value)}
          onBlur={() => onBlur(fieldKey)}
        />
        <button type="button" className="btn btn-secondary btn-xs path-btn" disabled={busy} onClick={() => onValidate(fieldKey)}
          data-testid={`path-validate-${fieldKey}`} title="实时校验路径与版本">
          <SearchCheck size={14} /> {busy ? '校验中' : '校验'}
        </button>
        <button type="button" className="btn btn-secondary btn-xs path-btn" onClick={() => onBrowse(fieldKey)}
          data-testid={`path-browse-${fieldKey}`} title={PATH_KINDS[fieldKey] === 'dir' ? '浏览目录' : '浏览文件'}>
          <FolderOpen size={14} /> 浏览
        </button>
      </div>
      <PathStatusLine fieldKey={fieldKey} value={value} runtime={runtime} validation={validation} pending={pending} busy={busy} />
      {showRecommendation && (
        <div className="path-recommend" data-testid={`path-recommend-${fieldKey}`}>
          <span>
            {detecting ? '正在检测…' : '本机推荐'}：<code>{rec}</code>
            {recVersion ? <span className="rec-version"> · {recVersion}</span> : null}
          </span>
          <button type="button" className="btn btn-secondary btn-xs" onClick={() => onDetectApply(fieldKey)} data-testid={`path-apply-${fieldKey}`}>
            采用推荐
          </button>
        </div>
      )}
    </div>
  );
}

interface ToolInstallJobState {
  status: string;
  message: string;
}

interface PathsSectionProps {
  schema: SettingField[];
  values: Record<string, string | number | boolean>;
  extraWorkspaces: string[];
  toolJobs: Record<string, ToolInstallJobState>;
  runtime: Record<string, SettingRuntime>;
  validations: Record<string, PathValidation | null>;
  validationBusy: Record<string, boolean>;
  pendingKeys: Set<string>;
  detecting: boolean;
  detection: SettingsDetectResponse | null;
  onDetectApply: (key: PathKey) => void;
  onChange: (key: string, value: string) => void;
  onBlur: (key: PathKey) => void;
  onValidate: (key: PathKey) => void;
  onBrowse: (key: PathKey) => void;
  onAddWorkspace: () => void;
  onRemoveWorkspace: (dir: string) => void;
  onInstallTool: (tool: 'kiln' | 'ffmpeg' | 'arachne', force: boolean) => void;
}

function PathsSection({
  schema, values, extraWorkspaces, toolJobs, runtime, validations, validationBusy, pendingKeys, detecting, detection,
  onDetectApply, onChange, onBlur, onValidate, onBrowse, onAddWorkspace, onRemoveWorkspace, onInstallTool,
}: PathsSectionProps) {
  const fields = PATH_FIELDS.map((key) => schema.find((f) => f.key === key)).filter(Boolean) as SettingField[];
  const kilnRt = runtime.kiln_cli_exe;
  const ffRt = runtime.ffmpeg;
  const arachneRt = runtime.arachne_cli;
  const wsRt = runtime.studio_dir;
  const kilnJob = toolJobs.kiln;
  const ffJob = toolJobs.ffmpeg;
  const arachneJob = toolJobs.arachne;
  const kilnBusy = kilnJob?.status === 'running';
  const ffBusy = ffJob?.status === 'running';
  const arachneBusy = arachneJob?.status === 'running';
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }} data-testid="settings-paths-section">
    <section className="card settings-card paths-card">
      <div className="settings-card-head">
        <HardDrive size={16} />
        <h2>核心路径重定向</h2>
        <span className="toolbar-spacer" />
        <span className="badge">保存后立即刷新运行时探测</span>
      </div>
      <p className="settings-lead">
        全部本地工具路径统一在此重定向。支持手动输入、浏览选择、本机自动检测与实时校验；
        Kiln 显示完整 SemVer 与 <code>0.16.0</code> 基线判定，FFmpeg 同步检查同目录 FFprobe。
      </p>
      <div className="paths-quick-strip" aria-label="当前运行时摘要">
        <div className="quick-stat">
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
            <span className="quick-stat-label">Kiln 引擎</span>
            <button
              type="button"
              className="btn btn-secondary btn-xs"
              disabled={kilnBusy}
              onClick={() => onInstallTool('kiln', Boolean(kilnRt?.available))}
              data-testid="install-kiln-btn"
            >
              <Download size={13} /> {kilnBusy ? '安装中…' : (kilnRt?.available ? '一键更新' : '一键下载')}
            </button>
          </div>
          <strong>{kilnRt?.version ? `SemVer ${kilnRt.version}` : (kilnRt?.available ? '已发现，版本未知' : '未就绪')}</strong>
          <span className={`badge ${kilnRt?.meets_baseline ? 'tone-ok' : kilnRt?.available ? 'tone-warn' : ''}`}>
            {kilnBusy ? (kilnJob?.message || '正在下载…') : kilnRt?.meets_baseline ? '≥ 0.16.0 基线' : kilnRt?.available ? '低于基线 / 未知' : '待配置'}
          </span>
        </div>
        <div className="quick-stat">
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
            <span className="quick-stat-label">FFmpeg 工具链</span>
            <button
              type="button"
              className="btn btn-secondary btn-xs"
              disabled={ffBusy}
              onClick={() => onInstallTool('ffmpeg', Boolean(ffRt?.available))}
              data-testid="install-ffmpeg-btn"
            >
              <Download size={13} /> {ffBusy ? '安装中…' : (ffRt?.available ? '重新下载' : '一键下载')}
            </button>
          </div>
          <strong>{ffRt?.version || '未就绪'}</strong>
          <span className={`badge ${ffRt?.ffprobe_ok ? 'tone-ok' : ffRt?.available ? 'tone-warn' : ''}`}>
            {ffBusy ? (ffJob?.message || '正在下载…') : ffRt?.ffprobe_ok ? 'FFprobe 就绪' : ffRt?.available ? 'FFprobe 缺失' : '待配置'}
          </span>
        </div>
        <div className="quick-stat">
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
            <span className="quick-stat-label">Arachne 3D CLI</span>
            <button
              type="button"
              className="btn btn-secondary btn-xs"
              disabled={arachneBusy}
              onClick={() => onInstallTool('arachne', Boolean(arachneRt?.available))}
              data-testid="install-arachne-btn"
              title="从 GitHub Releases 自动下载并部署 Arachne 3D CLI（支持加速镜像兜底）"
            >
              <Download size={13} /> {arachneBusy ? '安装中…' : (arachneRt?.available ? '一键更新' : '一键下载')}
            </button>
          </div>
          <strong>{arachneRt?.version || (arachneRt?.available ? '已安装' : '未安装（可选）')}</strong>
          <span className={`badge ${arachneRt?.available ? 'tone-ok' : ''}`}>
            {arachneBusy ? (arachneJob?.message || '正在下载…') : arachneRt?.available ? '高阶 3D 就绪' : '默认走 Three.js'}
          </span>
        </div>
        <div className="quick-stat">
          <span className="quick-stat-label">主工作目录</span>
          <strong className="quick-stat-path" title={wsRt?.path || ''}>{wsRt?.available ? (wsRt.path || '已解析') : '默认工作区'}</strong>
          <span className={`badge ${wsRt?.available ? 'tone-ok' : ''}`}>{SOURCE_LABEL[wsRt?.source || 'missing'] || '未检测到'} · 附加 {extraWorkspaces.length} 个</span>
        </div>
      </div>
      <div className="path-list">
        {fields.map((field) => {
          const key = field.key as PathKey;
          return (
            <PathRow
              key={key}
              field={field}
              fieldKey={key}
              value={String(values[key] ?? '')}
              runtime={runtime[key]}
              validation={validations[key]}
              pending={pendingKeys.has(key)}
              busy={Boolean(validationBusy[key])}
              detecting={detecting}
              detection={detection?.detected?.[key]}
              recommended={detection?.recommended?.[key]}
              onDetectApply={onDetectApply}
              onChange={onChange}
              onBlur={onBlur}
              onValidate={onValidate}
              onBrowse={onBrowse}
            />
          );
        })}
      </div>
    </section>

    <section className="card settings-card" data-testid="settings-extra-workspaces">
      <div className="settings-card-head">
        <FolderPlus size={16} />
        <h2>多工作区文件夹（附加扫描目录）</h2>
        <span className="toolbar-spacer" />
        <button type="button" className="btn btn-primary btn-xs" onClick={onAddWorkspace} data-testid="add-workspace-btn">
          <Plus size={14} /> 添加工作区文件夹
        </button>
      </div>
      <p className="settings-lead">
        除主工作目录外，可将其他项目盘或客户素材目录加入此处；画廊与公众号文稿列表会自动联合扫描全部工作区。
      </p>
      {extraWorkspaces.length === 0 ? (
        <div className="empty-inline">暂未添加附加工作区，当前仅扫描主工作目录。点击右上角「添加工作区文件夹」即可扩展。</div>
      ) : (
        <div className="path-list">
          {extraWorkspaces.map((dir) => (
            <div key={dir} className="path-row" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
                <FolderOpen size={15} />
                <code style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={dir}>{dir}</code>
              </div>
              <button type="button" className="btn btn-secondary btn-xs btn-danger" onClick={() => onRemoveWorkspace(dir)}>
                <Trash2 size={13} /> 移除
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
    </div>
  );
}

interface FontCardProps {
  font: FontItem;
  specimen: string;
  onToggle: (font: FontItem) => void;
  onCopy: (font: FontItem) => void;
  onDelete: (font: FontItem) => void;
  onSaveMeta: (font: FontItem, alias: string, notes: string) => void;
}

function FontCard({ font, specimen, onToggle, onCopy, onDelete, onSaveMeta }: FontCardProps) {
  const [alias, setAlias] = useState(font.alias || '');
  const [notes, setNotes] = useState(font.notes || '');
  const [savingMeta, setSavingMeta] = useState(false);
  useEffect(() => {
    setAlias(font.alias || '');
    setNotes(font.notes || '');
  }, [font.id, font.alias, font.notes]);
  const isUser = font.source === 'user';
  const previewFamily = font.preview_family || font.css_family;
  const axesText = font.axes.map((a) => a.tag).join(' / ');
  const saveMeta = async () => {
    setSavingMeta(true);
    try {
      onSaveMeta(font, alias, notes);
    } finally {
      setSavingMeta(false);
    }
  };
  return (
    <article className={`card font-card ${isUser ? 'is-user' : 'is-builtin'} ${font.enabled ? '' : 'is-disabled'}`} data-testid={`font-card-${font.id}`}>
      <div className="font-card-head">
        <div className="font-card-title">
          <strong title={font.name}>{font.name}</strong>
          <span>{font.family} · {font.subfamily}</span>
        </div>
        <div className="font-badges">
          {isUser
            ? <span className="badge font-private-badge">本地私有·不外传</span>
            : <span className="badge tone-ok">内置开放许可</span>}
          <span className="badge">{font.license_label}</span>
        </div>
      </div>
      <div
        className="font-specimen"
        data-testid={`font-specimen-${font.id}`}
        style={{ fontFamily: `"${previewFamily}", "Microsoft YaHei UI", sans-serif`, fontWeight: font.is_variable ? 500 : font.weight }}
      >
        {specimen || '樱桃茶会 · Golden Hour 0123456789'}
      </div>
      <div className="font-meta-row">
        <span>真实字重 <b>{font.weight}</b></span>
        <span>中文 <b>{font.cjk_count.toLocaleString()}</b></span>
        <span>拉丁 <b>{font.latin_count.toLocaleString()}</b></span>
        <span>{String(font.format || '').toUpperCase()} · {formatBytes(font.size_bytes)}</span>
        {font.is_variable && <span className="badge font-axis-badge">可变轴 {axesText || 'fvar'}</span>}
        {font.available === false && <span className="badge tone-warn">文件缺失</span>}
      </div>
      <div className="font-card-actions">
        <label className={`font-switch ${isUser ? '' : 'is-readonly'}`} title={isUser ? '启用或停用该私有字体的入库状态' : '内置开放许可字体始终启用'}>
          <input type="checkbox" checked={font.enabled} disabled={!isUser} onChange={() => onToggle(font)} data-testid={`font-toggle-${font.id}`} />
          <span>{font.enabled ? '已启用' : '已停用'}</span>
        </label>
        <button type="button" className="btn btn-secondary btn-xs" onClick={() => onCopy(font)} data-testid={`font-copy-${font.id}`}>
          <Copy size={13} /> 复制 CSS
        </button>
        <button type="button" className="btn btn-secondary btn-xs btn-danger" disabled={!isUser} onClick={() => onDelete(font)}
          title={isUser ? '从私有字库删除（同时移除复制到私有库的副本）' : '内置开放许可字体禁止删除（403）'} data-testid={`font-delete-${font.id}`}>
          <Trash2 size={13} /> 删除
        </button>
      </div>
      {isUser && (
        <details className="font-card-details">
          <summary>别名 / 授权备注</summary>
          <div className="font-edit-grid">
            <input className="input input-sm" value={alias} onChange={(e) => setAlias(e.target.value)}
              placeholder="显示别名（留空使用真实字体名）" data-testid={`font-alias-${font.id}`} />
            <input className="input input-sm" value={notes} onChange={(e) => setNotes(e.target.value)}
              placeholder="授权备注（例如：个人商用授权，仅本机使用，禁止外传）" data-testid={`font-notes-${font.id}`} />
            <button type="button" className="btn btn-secondary btn-xs" disabled={savingMeta} onClick={saveMeta} data-testid={`font-save-meta-${font.id}`}>
              保存信息
            </button>
          </div>
        </details>
      )}
    </article>
  );
}

function FontsSection({ onNotify }: { onNotify: Notify }) {
  const [data, setData] = useState<FontsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [specimen, setSpecimen] = useState('樱桃茶会 · Golden Hour 0123456789');
  const [filter, setFilter] = useState<FontFilter>('all');
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [importPath, setImportPath] = useState('');
  const [importCopy, setImportCopy] = useState(true);
  const [importing, setImporting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadFonts = async (showError = true) => {
    try {
      const res = await api.getFonts();
      if (res.ok) {
        setData(res);
        setLoadError(null);
      } else {
        const msg = res.error || '字体库接口返回失败';
        setLoadError(msg);
        if (showError) onNotify(`字体库读取失败：${msg}`, 'danger');
      }
    } catch (err) {
      const msg = errorText(err, '读取字体库失败');
      setLoadError(msg);
      if (showError) onNotify(msg, 'danger');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadFonts().catch(() => {}); }, []);

  const fonts = data?.fonts || [];
  const userFonts = useMemo(() => fonts.filter((f) => f.source === 'user'), [fonts]);
  const builtinFonts = useMemo(() => fonts.filter((f) => f.source === 'builtin'), [fonts]);

  const uploadFiles = async (picked: File[]) => {
    if (!picked.length || uploading) return;
    const good = picked.filter((f) => FONT_EXT_RE.test(f.name));
    const bad = picked.filter((f) => !FONT_EXT_RE.test(f.name));
    if (bad.length) onNotify(`已跳过不支持的格式：${bad.map((f) => f.name).join('、')}`, 'warn');
    if (!good.length) return;
    setUploading(true);
    let okCount = 0;
    let dedupCount = 0;
    const errors: string[] = [];
    try {
      for (const file of good) {
        try {
          const res = await api.uploadFont(file);
          if (res.ok) {
            okCount += 1;
            if (res.deduplicated) dedupCount += 1;
          } else {
            errors.push(`${file.name}: ${res.error || '导入失败'}`);
          }
        } catch (err) {
          errors.push(`${file.name}: ${errorText(err, '导入失败')}`);
        }
      }
      if (okCount > 0) await loadFonts(false);
      if (okCount > 0) onNotify(`已导入 ${okCount} 个字体${dedupCount ? `（${dedupCount} 个按 SHA-256 去重）` : ''}`, 'success');
      if (errors.length) onNotify(`部分字体被拒绝：${errors[0]}`, 'danger');
    } finally {
      setUploading(false);
    }
  };

  const handleImportPath = async () => {
    const path = importPath.trim().replace(/^"|"$/g, '');
    if (!path) {
      onNotify('请填写本机字体文件的绝对路径', 'warn');
      return;
    }
    setImporting(true);
    try {
      const res = await api.importFontPath({ path, copy: importCopy });
      if (res.ok) {
        onNotify(res.deduplicated ? '该字体已在私有字库中（SHA-256 去重）' : `已${importCopy ? '复制并' : '按引用'}导入「${res.font?.name || '字体'}」`, 'success');
        setImportPath('');
        await loadFonts(false);
      } else {
        onNotify(`导入失败：${res.error || '未知错误'}${res.detail ? ` · ${res.detail}` : ''}`, 'danger');
      }
    } catch (err) {
      onNotify(errorText(err, '导入字体失败'), 'danger');
    } finally {
      setImporting(false);
    }
  };

  const handleToggle = async (font: FontItem) => {
    if (font.source !== 'user') return;
    try {
      const res = await api.patchFont(font.id, { enabled: !font.enabled });
      if (res.ok) {
        onNotify(`「${font.name}」已${font.enabled ? '停用' : '启用'}`, 'success');
        await loadFonts(false);
      }
    } catch (err) {
      onNotify(errorText(err, '更新字体状态失败'), 'danger');
    }
  };

  const handleCopy = async (font: FontItem) => {
    const ok = await copyText(makeFontFaceCss(font));
    onNotify(ok ? `已复制「${font.name}」的 @font-face CSS` : '复制失败，请检查剪贴板权限', ok ? 'success' : 'warn');
  };

  const handleDelete = async (font: FontItem) => {
    if (font.source !== 'user') return;
    const message = font.copied
      ? `确定从私有字库删除「${font.name}」？复制到私有库的字体副本将一并移除。`
      : `确定移除「${font.name}」的引用记录？原字体文件不会被删除。`;
    if (!window.confirm(message)) return;
    try {
      const res = await api.deleteFont(font.id);
      if (res.ok) {
        onNotify(`已删除「${font.name}」`, 'success');
        await loadFonts(false);
      }
    } catch (err) {
      onNotify(errorText(err, '删除字体失败'), 'danger');
    }
  };

  const handleSaveMeta = async (font: FontItem, alias: string, notes: string) => {
    try {
      const res = await api.patchFont(font.id, { alias, notes });
      if (res.ok) {
        onNotify('字体别名与授权备注已保存', 'success');
        await loadFonts(false);
      }
    } catch (err) {
      onNotify(errorText(err, '保存字体信息失败'), 'danger');
    }
  };

  const renderCards = (list: FontItem[]) => (
    <div className="font-grid">
      {list.map((font) => (
        <FontCard key={font.id} font={font} specimen={specimen}
          onToggle={handleToggle} onCopy={handleCopy} onDelete={handleDelete} onSaveMeta={handleSaveMeta} />
      ))}
    </div>
  );

  return (
    <div className="fonts-panel" data-testid="settings-fonts-section">
      {fonts.length > 0 && (
        <style>{fonts.map((font) => {
          const range = font.weight_range && font.weight_range.length === 2 ? font.weight_range : [font.weight, font.weight];
          const weight = font.is_variable && range[1] > range[0] ? `${range[0]} ${range[1]}` : String(font.weight);
          const family = font.preview_family || font.css_family;
          return `@font-face{font-family:${JSON.stringify(family)};src:url(${JSON.stringify(font.preview_url)}) format("${cssFormat(font)}");font-weight:${weight};font-style:normal;font-display:swap;}`;
        }).join('\n')}</style>
      )}
      <section className="card settings-card font-hero">
        <div
          className={`font-dropzone ${dragOver ? 'is-dragover' : ''}`}
          data-testid="font-dropzone"
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => { e.preventDefault(); setDragOver(false); uploadFiles(Array.from(e.dataTransfer.files || [])).catch(() => {}); }}
        >
          <div className="font-dropzone-icon"><UploadCloud size={22} /></div>
          <div className="font-dropzone-copy">
            <strong>拖拽付费 / 自购字体到这里</strong>
            <span>支持 .ttf / .otf / .woff2 / .ttc · 单文件 ≤ 64MB · fontTools 严格校验 + SHA-256 去重 · 私有字体仅存本机</span>
          </div>
          <button type="button" className="btn btn-primary btn-sm" disabled={uploading}
            onClick={() => fileInputRef.current?.click()} data-testid="font-pick-button">
            <Plus size={15} /> {uploading ? '正在解析导入…' : '添加本地付费字体'}
          </button>
          <input ref={fileInputRef} type="file" accept=".ttf,.otf,.woff2,.ttc" multiple hidden
            data-testid="font-file-input"
            onChange={(e) => { const picked = Array.from(e.target.files || []); e.target.value = ''; uploadFiles(picked).catch(() => {}); }} />
        </div>
        <div className="font-import-row">
          <input className="input input-sm" type="text" spellCheck={false} value={importPath}
            onChange={(e) => setImportPath(e.target.value)} data-testid="font-import-path"
            placeholder="或粘贴本机绝对路径导入已有付费字体，例如 D:\\Fonts\\MyPaidFont.ttf" />
          <label className="check-inline">
            <input type="checkbox" checked={importCopy} onChange={(e) => setImportCopy(e.target.checked)} data-testid="font-import-copy" />
            <span>复制到私有库</span>
          </label>
          <button type="button" className="btn btn-secondary btn-sm" disabled={importing} onClick={() => { handleImportPath().catch(() => {}); }} data-testid="font-import-button">
            <FileUp size={14} /> {importing ? '导入中…' : '按路径导入'}
          </button>
        </div>
        <div className="font-specimen-row">
          <label htmlFor="font-specimen-input"><Type size={14} /> 实时试字</label>
          <input id="font-specimen-input" className="input input-sm" type="text" value={specimen}
            onChange={(e) => setSpecimen(e.target.value)} data-testid="font-specimen-input"
            placeholder="输入任意文字，全部字体卡片实时变化" />
          <span className="font-counts-line">
            {loading ? '正在扫描字体库…' : `共 ${fonts.length} 款 · 我的 ${userFonts.length} · 内置 ${builtinFonts.length}`}
            {data?.user_fonts_dir ? <span title={data.user_fonts_dir}> · 私有库：{data.user_fonts_dir}</span> : null}
          </span>
        </div>
      </section>

      {loadError && <div className="notice-banner tone-warn" role="status"><span>字体库读取失败：{loadError}</span></div>}

      <div className="font-subtabs segmented segmented-compact" role="tablist" aria-label="字体来源筛选">
        {([
          ['all', '全部', fonts.length],
          ['user', '我的自定义 / 付费字体', userFonts.length],
          ['builtin', '内置开放许可字体', builtinFonts.length],
        ] as Array<[FontFilter, string, number]>).map(([id, label, count]) => (
          <button key={id} type="button" role="tab" aria-selected={filter === id}
            className={`segmented-btn ${filter === id ? 'active' : ''}`} onClick={() => setFilter(id)} data-testid={`font-filter-${id}`}>
            {label} <span className="tab-count">{count}</span>
          </button>
        ))}
      </div>

      {filter !== 'builtin' && (
        <section className="font-group" data-testid="font-group-user">
          <div className="font-group-head">
            <div><Shield size={15} /><h3>我的自定义 / 付费字体</h3><span className="badge font-private-badge">本地私有·不外传</span></div>
            <span className="muted-sm">仅存储于当前机器私有目录；删除时会移除私有库副本，第三方字体原文件不受影响。</span>
          </div>
          {userFonts.length > 0 ? renderCards(userFonts) : (
            <div className="empty-inline font-empty" data-testid="font-empty-user">
              还没有自定义 / 付费字体。拖拽字体文件到上方、点击「添加本地付费字体」，或粘贴本机绝对路径导入；所有卡片都会按上方试字内容实时渲染。
            </div>
          )}
        </section>
      )}

      {filter !== 'user' && (
        <section className="font-group" data-testid="font-group-builtin">
          <div className="font-group-head">
            <div><Sparkles size={15} /><h3>内置开放许可字体</h3><span className="badge tone-ok">开放许可 · 只读</span></div>
            <span className="muted-sm">来自 fonts/download.json 与仓库字体目录；真实字重、中文/拉丁覆盖率为本机实测。</span>
          </div>
          {builtinFonts.length > 0 ? renderCards(builtinFonts) : (
            <div className="empty-inline font-empty">{loading ? '正在扫描内置字体…' : '未在 fonts/ 目录中发现可用字体文件。'}</div>
          )}
        </section>
      )}
    </div>
  );
}

interface SecretsSectionProps {
  schema: SettingField[];
  values: Record<string, string | number | boolean>;
  runtime: Record<string, SettingRuntime>;
  clearKeys: Set<string>;
  onChange: (key: string, value: string | number | boolean) => void;
  onToggleClear: (key: string) => void;
}

function SecretsSection({ schema, values, runtime, clearKeys, onChange, onToggleClear }: SecretsSectionProps) {
  const groups = ['network', 'vision', 'integration', 'assets'];
  return (
    <div className="settings-secret-grid" data-testid="settings-secrets-section">
      {groups.map((grp) => {
        const fields = schema.filter((f) => f.group === grp && !(PATH_FIELDS as readonly string[]).includes(f.key));
        if (!fields.length) return null;
        return (
          <section key={grp} className="card settings-card">
            <div className="settings-card-head">
              {grp === 'assets' || grp === 'network' ? <Shield size={15} /> : grp === 'vision' ? <Eye size={15} /> : <KeyRound size={15} />}
              <h2>{GROUP_LABELS[grp] || grp}</h2>
            </div>
            {fields.map((f) => {
              const key = f.key;
              const rt = runtime[key];
              const isSecret = f.kind === 'secret';
              const clearing = clearKeys.has(key);
              const configured = Boolean(f.has_value || f.runtime?.has_value || rt?.has_value);
              const hasValue = configured && !clearing;
              const envOverride = Boolean(f.env_override || f.runtime?.env_override || rt?.env_override);
              return (
                <div key={key} className="field-row" data-testid={`setting-field-${key}`}>
                  <label className="field-label" htmlFor={`setting-${key}`}>
                    <span>{f.label}</span>
                    <code>{key}</code>
                  </label>
                  {f.kind === 'bool' ? (
                    <label className="toggle-row">
                      <input id={`setting-${key}`} type="checkbox" checked={Boolean(values[key])} data-testid={`setting-input-${key}`}
                        onChange={(e) => onChange(key, e.target.checked)} />
                      <span>{f.hint}</span>
                    </label>
                  ) : f.kind === 'select' ? (
                    <>
                      <select id={`setting-${key}`} className="select-input" value={String(values[key] ?? 'auto')} data-testid={`setting-input-${key}`}
                        onChange={(e) => onChange(key, e.target.value)}>
                        <option value="auto">auto（自动）</option>
                        <option value="local">local（本地）</option>
                      </select>
                      <span className="field-hint">{f.hint}</span>
                    </>
                  ) : isSecret ? (
                    <>
                      <div className="secret-input-row">
                        <span className={`badge ${hasValue ? 'tone-ok' : 'tone-warn'}`} data-testid={`secret-state-${key}`}>
                          {clearing ? '保存后清除' : hasValue ? '已配置 · 不回显' : '未配置'}
                        </span>
                        {envOverride && <span className="badge tone-warn">环境变量覆盖</span>}
                        <input id={`setting-${key}`} className="input" type="password" autoComplete="new-password"
                          value={String(values[key] ?? '')} data-testid={`setting-input-${key}`}
                          placeholder={clearing ? '点击「撤销清除」可恢复' : (hasValue ? '留空保留原值；输入新值将覆盖' : '可选，输入后保存')}
                          onChange={(e) => onChange(key, e.target.value)} />
                        {clearing ? (
                          <button type="button" className="btn btn-secondary btn-xs" onClick={() => onToggleClear(key)}>撤销清除</button>
                        ) : (
                          <button type="button" className="btn btn-secondary btn-xs btn-danger" disabled={!configured}
                            onClick={() => onToggleClear(key)} data-testid={`secret-clear-${key}`}>
                            <Trash2 size={13} /> 清除
                          </button>
                        )}
                      </div>
                      <span className="field-hint">{f.hint} · 密钥绝不回显明文；清除后保存立即生效。</span>
                    </>
                  ) : (
                    <>
                      <input id={`setting-${key}`} className="input"
                        type={f.kind === 'number' ? 'number' : 'text'}
                        value={String(values[key] ?? '')}
                        data-testid={`setting-input-${key}`}
                        onChange={(e) => onChange(key, f.kind === 'number' ? Number(e.target.value) : e.target.value)} />
                      <span className="field-hint">{f.hint}{rt?.source ? ` · 当前来源：${SOURCE_LABEL[rt.source] || rt.source}` : ''}</span>
                    </>
                  )}
                </div>
              );
            })}
          </section>
        );
      })}
    </div>
  );
}

interface DiagnosticsSectionProps {
  info: StudioInfo | null;
  hub: HubStatus | null;
  runtime: Record<string, SettingRuntime>;
  configPath: string;
  pasteText: string;
  onPasteText: (text: string) => void;
  pastePreview: PastePreviewResponse | null;
  pasteError: string | null;
  pasteBusy: boolean;
  onPreviewPaste: () => void;
  onApplyPaste: () => void;
  onFillForm: () => void;
  pasteRef: React.RefObject<HTMLTextAreaElement>;
}

function DiagnosticsSection({
  info, hub, runtime, configPath, pasteText, onPasteText, pastePreview, pasteError, pasteBusy,
  onPreviewPaste, onApplyPaste, onFillForm, pasteRef,
}: DiagnosticsSectionProps) {
  const hs = info?.handshake;
  const studioCap = hs?.capabilities?.studio;
  const reviewCap = hs?.capabilities?.review_station;
  const materialCap = hs?.capabilities?.material_viewer;
  const hsKiln = hs?.capabilities?.kiln;
  const hsFfmpeg = hs?.capabilities?.ffmpeg;
  const kilnRt = runtime.kiln_cli_exe;
  const ffRt = runtime.ffmpeg;
  const recentErrors = hs?.recent_errors || [];
  const kilnVersion = String(kilnRt?.version || hsKiln?.version || '');
  const kilnReady = Boolean(kilnRt?.valid ?? hsKiln?.ready);
  const kilnMeets = Boolean(kilnRt?.meets_baseline);
  const kilnStatusText = !kilnReady ? '未就绪'
    : !kilnVersion ? '版本未知'
      : kilnMeets ? `达到基线 ≥ 0.16.0（完整 SemVer ${kilnVersion}）` : `低于基线 0.16.0（完整 SemVer ${kilnVersion}）`;
  const ffReady = Boolean(ffRt?.valid ?? hsFfmpeg?.ready);
  return (
    <div className="diagnostics-tab" data-testid="settings-diagnostics-section">
      <section className="diagnostics-grid" aria-label="服务握手与能力诊断">
        <div className="diag-card">
          <div className="diag-card-head">
            <span className="diag-card-title"><Wifi size={15} /> Studio 服务</span>
            <span className="status-pill"><span className={`status-dot ${studioCap?.ready ? 'ok' : 'warn'}`} />{studioCap?.ready ? '就绪' : '未就绪'}</span>
          </div>
          <div className="diag-kv"><span>产品版本</span><strong>{hs?.product_version || info?.version || '—'}</strong></div>
          <div className="diag-kv"><span>API / 托盘协议</span><strong>{hs?.api_protocol || '—'} · {hs?.tray_protocol || '—'}</strong></div>
          <div className="diag-kv"><span>Build / PID</span><strong className="mono-wrap">{hs?.build_id || '—'} · {hs?.pid ?? '—'}</strong></div>
          <div className="diag-kv"><span>端口</span><strong>{studioCap?.port ?? '—'}</strong></div>
          <div className="diag-kv"><span>配置文件</span><strong className="mono-wrap">{configPath || '—'}</strong></div>
          <div className="diag-kv"><span>工作区</span><strong className="mono-wrap">{hs?.workspace_path || info?.workspace_path || '—'}</strong></div>
          <div className="diag-kv"><span>能力</span><strong>材质台 {materialCap?.ready ? '就绪' : '未就绪'} · 审片 {reviewCap?.ready ? `就绪 :${reviewCap.port}` : (reviewCap?.error || '未就绪')}</strong></div>
        </div>

        <div className="diag-card">
          <div className="diag-card-head">
            <span className="diag-card-title"><Cpu size={15} /> Kiln 渲染引擎</span>
            <span className={`badge ${kilnMeets ? 'tone-ok' : kilnReady ? 'tone-warn' : 'tone-danger'}`}>{kilnReady ? '就绪' : '未就绪'}</span>
          </div>
          <div className="diag-kv"><span>路径</span><strong className="mono-wrap">{kilnRt?.path || hsKiln?.path || '—'}</strong></div>
          <div className="diag-kv"><span>完整 SemVer</span><strong>{kilnVersion || '—'}</strong></div>
          <div className="diag-kv"><span>基线状态</span><strong>{kilnStatusText}</strong></div>
          <div className="diag-kv"><span>解析来源</span><strong>{SOURCE_LABEL[kilnRt?.source || hsKiln?.source || 'missing'] || '—'}</strong></div>
          <div className="diag-kv"><span>FFprobe / FFmpeg</span><strong>{ffReady ? (ffRt?.version || '就绪') : '未就绪'}</strong></div>
          {kilnRt?.error && <div className="diag-error">Kiln：{kilnRt.error}</div>}
        </div>

        <div className="diag-card">
          <div className="diag-card-head">
            <span className="diag-card-title"><HardDrive size={15} /> FFmpeg 与托盘</span>
            <span className="status-pill"><span className={`status-dot ${ffReady ? 'ok' : 'warn'}`} />{ffReady ? 'FFmpeg 就绪' : 'FFmpeg 未就绪'}</span>
          </div>
          <div className="diag-kv"><span>FFmpeg 路径</span><strong className="mono-wrap">{ffRt?.path || hsFfmpeg?.path || '—'}</strong></div>
          <div className="diag-kv"><span>FFmpeg 版本</span><strong>{ffRt?.version || hsFfmpeg?.version || '—'}</strong></div>
          <div className="diag-kv"><span>同目录 FFprobe</span><strong>{ffRt?.ffprobe_ok ? (ffRt?.ffprobe_version || '就绪') : '未检测到'}</strong></div>
          <div className="diag-kv"><span>解析来源</span><strong>{SOURCE_LABEL[ffRt?.source || hsFfmpeg?.source || 'missing'] || '—'}</strong></div>
          {ffRt?.error && <div className="diag-error">FFmpeg：{ffRt.error}</div>}
          <div className="diag-kv"><span>托盘在线状态</span><strong>{hub?.tray.online ? '在线' : (hub?.tray.binary_exists ? '已编译未启动' : '待构建')}</strong></div>
          <div className="diag-kv"><span>托盘路径</span><strong className="mono-wrap">{hub?.tray.binary_path || '—'}</strong></div>
          <div className="diag-kv"><span>MCP / 扩展</span><strong>{hub?.mcp.enabled ? 'MCP 已开启' : 'MCP 关闭'} · 扩展 {hub?.browser_bridge.online ? '已连通' : '待唤醒'}</strong></div>
        </div>

        <div className="diag-card">
          <div className="diag-card-head">
            <span className="diag-card-title"><AlertTriangle size={15} /> 最近错误</span>
            <span className={`badge ${recentErrors.length ? 'tone-warn' : 'tone-ok'}`}>{recentErrors.length ? `${recentErrors.length} 条` : '无错误'}</span>
          </div>
          {recentErrors.length === 0 ? (
            <div className="empty-inline">握手报告未记录最近错误。</div>
          ) : (
            <div className="error-list">
              {recentErrors.map((err, idx) => (
                <div key={`${err.ts || idx}`} className="error-row">
                  <span className="badge">{err.scope || 'studio'} · {err.code || 'ERROR'}</span>
                  <span>{err.message || ''}</span>
                </div>
              ))}
            </div>
          )}
          {hub && <div className="diag-kv"><span>Studio 在线</span><strong>{hub.studio.online ? `:${hub.studio.port}` : '离线'}</strong></div>}
          <div className="diag-kv"><span>环境覆盖字段</span><strong>{Object.values(runtime).filter((r) => r.source === 'env').length} 项（环境变量优先）</strong></div>
        </div>
      </section>

      <section className="card settings-card paste-card" data-testid="settings-paste-card">
        <div className="settings-card-head">
          <ClipboardPaste size={16} />
          <h2>粘贴配置</h2>
          <span className="toolbar-spacer" />
          <span className="badge">JSON / 多行 key=value · 先预览再写入</span>
        </div>
        <textarea ref={pasteRef} className="textarea settings-paste-area" rows={5} value={pasteText}
          onChange={(e) => onPasteText(e.target.value)} data-testid="settings-paste-input"
          placeholder={'支持 JSON 或多行 key=value，例如：\nbridge_port=0\nproxy_enabled=false\n或 {"mcp_enabled": true, "bridge_port": 0}'} />
        <div className="paste-actions">
          <button type="button" className="btn btn-secondary btn-sm" disabled={pasteBusy || !pasteText.trim()} onClick={onPreviewPaste} data-testid="settings-paste-preview-btn">
            <Eye size={14} /> {pasteBusy ? '解析中…' : '预览待更新字段'}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={!pastePreview || pasteBusy} onClick={onFillForm} data-testid="settings-paste-fill-btn">
            填入表单
          </button>
          <button type="button" className="btn btn-primary btn-sm" disabled={pasteBusy || !pasteText.trim()} onClick={onApplyPaste} data-testid="settings-paste-apply-btn">
            <Save size={14} /> 应用并保存
          </button>
          <span className="field-hint">密钥字段只预览「将写入 / 保持原值」，绝不回显明文。</span>
        </div>
        {pasteError && <div className="inline-error" role="alert" data-testid="settings-paste-error">{pasteError}</div>}
        {pastePreview && (
          <div className="paste-preview" data-testid="settings-paste-preview">
            <div className="paste-preview-head">
              <strong>待更新 {pastePreview.count} 项</strong>
              <span className="muted-sm">预览阶段不写入配置；点击「应用并保存」后生效。</span>
            </div>
            {pastePreview.preview.map((item: PastePreviewItem) => (
              <div key={item.key} className={`paste-row ${item.will_change ? 'will-change' : ''}`}>
                <span className="badge">{item.label}</span>
                <code>{String(item.current)}</code>
                <span className="paste-arrow">→</span>
                <code>{item.is_secret ? (item.next || '—') : String(item.next)}</code>
                <span className={`badge ${item.will_change ? 'tone-warn' : ''}`}>{item.will_change ? '将更新' : '无变化'}</span>
              </div>
            ))}
            {pastePreview.secret_keys?.length > 0 && (
              <div className="field-hint">含 {pastePreview.secret_keys.length} 个密钥字段：为防回显，不使用「填入表单」，请直接点击「应用并保存」。</div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

const normPathKey = (value: string): string => String(value || '').trim().replace(/\//g, '\\').toLowerCase();

export const SettingsView = forwardRef<SettingsHandle, Props>(({ info, onRefreshInfo, onNotify }, ref) => {
  const [schema, setSchema] = useState<SettingField[]>([]);
  const [values, setValues] = useState<Record<string, string | number | boolean>>({});
  const [extraWorkspaces, setExtraWorkspaces] = useState<string[]>([]);
  const [toolJobs, setToolJobs] = useState<Record<string, ToolInstallJobState>>({});
  const [runtime, setRuntime] = useState<Record<string, SettingRuntime>>({});
  const [validations, setValidations] = useState<Record<string, PathValidation | null>>({});
  const [validationBusy, setValidationBusy] = useState<Record<string, boolean>>({});
  const [configPath, setConfigPath] = useState('');
  const [hub, setHub] = useState<HubStatus | null>(null);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [configError, setConfigError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>('paths');
  const [clearKeys, setClearKeys] = useState<Set<string>>(new Set());
  const [detecting, setDetecting] = useState(false);
  const [detection, setDetection] = useState<SettingsDetectResponse | null>(null);
  const [probe, setProbe] = useState<OmniSvgProbe | null>(null);
  const [probing, setProbing] = useState(false);
  const [pasteText, setPasteText] = useState('');
  const [pastePreview, setPastePreview] = useState<PastePreviewResponse | null>(null);
  const [pasteError, setPasteError] = useState<string | null>(null);
  const [pasteBusy, setPasteBusy] = useState(false);
  const pasteRef = useRef<HTMLTextAreaElement>(null);

  const seedValidations = (rt: Record<string, SettingRuntime>) => {
    const next: Record<string, PathValidation | null> = {};
    for (const key of [...PATH_FIELDS, ...OMNISVG_PATH_KEYS]) {
      next[key] = { ok: true, ...(rt[key] || { source: 'missing' }) } as PathValidation;
    }
    setValidations(next);
  };

  const applySettingsPayload = (payload: SettingsPayload, resetClear = true) => {
    setSchema([...(payload.schema || []), ...(payload.vector_ai?.fields || [])]);
    const rawValues = payload.values || {};
    const scalarValues: Record<string, string | number | boolean> = {};
    for (const [k, v] of Object.entries(rawValues)) {
      if (!Array.isArray(v)) scalarValues[k] = v;
    }
    setValues(scalarValues);
    const rawExtra = rawValues.extra_workspaces;
    setExtraWorkspaces(Array.isArray(rawExtra) ? rawExtra.map(String).filter(Boolean) : []);
    setRuntime(payload.runtime || {});
    setConfigPath(payload.config_path || '');
    setProbe(payload.omnisvg || payload.vector_ai?.omnisvg || null);
    seedValidations(payload.runtime || {});
    if (resetClear) setClearKeys(new Set());
    setDirty(false);
    setConfigError(null);
  };

  const loadAll = async () => {
    const settingsTask = api.getSettings().then((s) => {
      if (s.ok) applySettingsPayload(s);
      else setConfigError(s.error || '配置接口返回失败');
    }).catch((err) => {
      setConfigError(errorText(err, '读取配置失败'));
    });
    const hubTask = api.getHubStatus().then((h) => {
      if (h.ok) setHub(h);
    }).catch(() => {
      // Hub 诊断失败不影响握手诊断与配置状态展示。
    });
    await Promise.all([settingsTask, hubTask]);
  };

  useEffect(() => { loadAll().catch(() => {}); }, []);

  const save = async () => {
    if (saving) return;
    setSaving(true);
    try {
      const payloadValues: Record<string, string | number | boolean | string[]> = {};
      for (const f of schema) {
        if (f.key === 'extra_workspaces') continue;
        if (f.kind === 'secret') {
          const typed = String(values[f.key] ?? '');
          if (typed) payloadValues[f.key] = typed;
        } else {
          payloadValues[f.key] = values[f.key] ?? '';
        }
      }
      payloadValues.extra_workspaces = extraWorkspaces;
      const res = await api.saveSettings(payloadValues, Array.from(clearKeys));
      if (res.ok) {
        applySettingsPayload(res);
        onNotify(`Artboard 设置已保存${res.saved ? `（${res.saved} 项更新）` : ''}，运行时探测已刷新`, 'success');
        await onRefreshInfo().catch(() => {});
      } else {
        onNotify(`保存失败：${res.error || '未知错误'}`, 'danger');
      }
    } catch (err) {
      onNotify(errorText(err, '保存设置失败'), 'danger');
    } finally {
      setSaving(false);
    }
  };

  useImperativeHandle(ref, () => ({ save }));

  const handleChange = (key: string, value: string | number | boolean) => {
    setValues((prev) => ({ ...prev, [key]: value }));
    setDirty(true);
    if (clearKeys.has(key) && String(value) !== '') {
      setClearKeys((prev) => {
        const next = new Set(prev);
        next.delete(key);
        return next;
      });
    }
    if ((PATH_FIELDS as readonly string[]).includes(key) || (OMNISVG_PATH_KEYS as readonly string[]).includes(key)) {
      setValidations((prev) => ({ ...prev, [key]: null }));
    }
  };

  const toggleClear = (key: string) => {
    setClearKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
    setValues((prev) => ({ ...prev, [key]: '' }));
    setDirty(true);
  };

  const validatePath = async (key: string, override?: string) => {
    const raw = override !== undefined ? override : String(values[key] ?? '');
    const pathValue = raw.trim();
    if (!pathValue) {
      setValidations((prev) => ({ ...prev, [key]: null }));
      onNotify('请先填写或选择路径', 'warn');
      return;
    }
    setValidationBusy((prev) => ({ ...prev, [key]: true }));
    try {
      const res = await api.validateSettingPath(key, pathValue);
      setValidations((prev) => ({ ...prev, [key]: { ...res, ok: true } }));
    } catch (err) {
      setValidations((prev) => ({
        ...prev,
        [key]: { ok: false, valid: false, source: 'input', path: pathValue, error: String((err as { message?: string })?.message || 'VALIDATION_FAILED') },
      }));
      onNotify(errorText(err, '路径校验失败'), 'danger');
    } finally {
      setValidationBusy((prev) => ({ ...prev, [key]: false }));
    }
  };

  const handlePathBlur = (key: string) => {
    const current = String(values[key] ?? '').trim();
    const existing = validations[key];
    if (!current) return;
    if (existing && existing.path && normPathKey(existing.path) === normPathKey(current)) return;
    validatePath(key).catch(() => {});
  };

  const browsePath = async (key: string) => {
    const field = schema.find((f) => f.key === key);
    const kind = PATH_KINDS[key] === 'dir' ? 'dir' : 'file';
    try {
      const res = await api.browseSettingPath(kind, `选择${field?.label || key}`, PATH_FILTERS[key]);
      if (!res.ok) {
        if (res.error === 'BROWSE_REQUIRES_INTERACTIVE') onNotify('请通过设置页的「浏览」按钮打开选择器', 'warn');
        else onNotify(`文件选择器不可用：${res.error || '未知原因'}${res.detail ? ` · ${res.detail}` : ''}`, 'warn');
        return;
      }
      if (res.cancelled || !res.path) return;
      handleChange(key, res.path);
      await validatePath(key, res.path);
    } catch (err) {
      onNotify(errorText(err, '无法打开本机文件选择器'), 'warn');
    }
  };

  const applyRecommended = (key: PathKey) => {
    const rec = String(detection?.recommended?.[key] || '').trim();
    if (!rec) return;
    handleChange(key, rec);
    validatePath(key, rec).catch(() => {});
  };

  const saveExtraWorkspaces = async (nextList: string[], msg: string) => {
    try {
      const res = await api.saveSettings({ extra_workspaces: nextList }, []);
      if (res.ok) {
        applySettingsPayload(res, false);
        onNotify(msg, 'success');
        await onRefreshInfo().catch(() => {});
      } else {
        onNotify(`保存工作区失败：${res.error || '未知错误'}`, 'danger');
      }
    } catch (err) {
      onNotify(errorText(err, '保存工作区失败'), 'danger');
    }
  };

  const addExtraWorkspace = async () => {
    try {
      const res = await api.browseSettingPath('dir', '选择附加工作区文件夹');
      if (!res.ok || res.cancelled || !res.path) return;
      const target = res.path.trim();
      if (!target) return;
      if (extraWorkspaces.some((d) => normPathKey(d) === normPathKey(target))) {
        onNotify('该文件夹已在附加工作区列表中', 'info');
        return;
      }
      await saveExtraWorkspaces([...extraWorkspaces, target], `已添加附加工作区：${target}`);
    } catch (err) {
      onNotify(errorText(err, '无法打开文件夹选择器'), 'warn');
    }
  };

  const removeExtraWorkspace = async (dir: string) => {
    const nextList = extraWorkspaces.filter((d) => d !== dir);
    await saveExtraWorkspaces(nextList, `已移除附加工作区：${dir}`);
  };

  const triggerInstallTool = async (tool: 'kiln' | 'ffmpeg' | 'arachne', force: boolean) => {
    const label = tool === 'kiln' ? 'Kiln 引擎' : tool === 'ffmpeg' ? 'FFmpeg 工具链' : 'Arachne 3D CLI';
    setToolJobs((prev) => ({ ...prev, [tool]: { status: 'running', message: `正在启动 ${label} 安装…` } }));
    try {
      const res = await api.installTool(tool, force);
      if (!res.ok) {
        setToolJobs((prev) => ({ ...prev, [tool]: { status: 'error', message: res.detail || res.error || '启动失败' } }));
        onNotify(`${label}启动失败：${res.detail || res.error || '未知错误'}`, 'danger');
        return;
      }
      onNotify(`已开始后台下载/更新 ${label}，完成后将自动刷新`, 'info');
      const poll = async () => {
        try {
          const st = await api.getToolInstallStatus(tool);
          const job = st.job;
          if (!job) return;
          setToolJobs((prev) => ({ ...prev, [tool]: { status: job.status, message: job.message } }));
          if (job.status === 'running') {
            window.setTimeout(() => { poll().catch(() => {}); }, 2000);
          } else if (job.status === 'ok' || job.status === 'done') {
            onNotify(`${label}已就绪！`, 'success');
            await loadAll().catch(() => {});
            await onRefreshInfo().catch(() => {});
          } else if (job.status === 'error') {
            onNotify(`${label}安装失败：${job.message}`, 'danger');
          }
        } catch {
          // 忽略单次轮询网络波动
        }
      };
      window.setTimeout(() => { poll().catch(() => {}); }, 1500);
    } catch (err) {
      setToolJobs((prev) => ({ ...prev, [tool]: { status: 'error', message: errorText(err, '安装失败') } }));
      onNotify(errorText(err, `${label}下载失败`), 'danger');
    }
  };

  const runDetect = async () => {
    if (detecting) return;
    setDetecting(true);
    try {
      const res = await api.detectSettings();
      if (!res.ok) {
        onNotify(`重新检测失败：${res.error || '未知错误'}`, 'danger');
        return;
      }
      setDetection(res);
      const filled: PathKey[] = [];
      for (const key of PATH_FIELDS) {
        const current = String(values[key] ?? '').trim();
        const rec = String(res.recommended?.[key] || '').trim();
        if (!current && rec) {
          handleChange(key, rec);
          filled.push(key);
        }
      }
      await Promise.all(filled.map((key) => validatePath(key, String(res.recommended?.[key] || ''))));
      const kv = res.versions?.kiln_cli_exe || '未检测到';
      const fv = res.versions?.ffmpeg || '未检测到';
      onNotify(`重新检测完成：Kiln ${kv} · FFmpeg ${fv}${filled.length ? ` · 自动填入 ${filled.length} 项空路径` : ''}`, 'success');
    } catch (err) {
      onNotify(errorText(err, '重新检测失败'), 'danger');
    } finally {
      setDetecting(false);
    }
  };

  const runProbe = async () => {
    if (probing) return;
    setProbing(true);
    try {
      const res = await api.probeOmniSvg(true);
      setProbe(res);
      if (res.ok) {
        const label = res.status_label || (res.available ? '就绪可用' : res.enabled ? '需配置 / 回退' : '默认关闭');
        onNotify(`OmniSVG 检测：${label} · ${res.ready_reason || ''}`, res.available ? 'success' : 'info');
      } else {
        onNotify(`OmniSVG 检测失败：${res.error || res.ready_reason || '未知错误'}`, 'warn');
      }
      await onRefreshInfo().catch(() => {});
    } catch (err) {
      onNotify(errorText(err, '检测 OmniSVG 状态失败'), 'danger');
    } finally {
      setProbing(false);
    }
  };

  const previewPaste = async () => {
    if (!pasteText.trim() || pasteBusy) return;
    setPasteBusy(true);
    setPasteError(null);
    try {
      const res = await api.previewPasteSettings(pasteText);
      if (res.ok) {
        setPastePreview(res);
        onNotify(`已解析 ${res.count} 项配置（仅预览，未写入）`, 'info');
      } else {
        setPasteError(res.error || '解析配置失败');
        setPastePreview(null);
      }
    } catch (err) {
      setPasteError(errorText(err, '解析配置失败'));
      setPastePreview(null);
    } finally {
      setPasteBusy(false);
    }
  };

  const applyPaste = async () => {
    if (!pasteText.trim() || pasteBusy) return;
    setPasteBusy(true);
    setPasteError(null);
    try {
      const res = await api.applyPasteSettings(pasteText);
      if (res.ok && res.values && res.schema) {
        applySettingsPayload(res as SettingsPayload);
        setPasteText('');
        setPastePreview(null);
        onNotify(`粘贴配置已写入并保存（${res.count ?? res.preview?.length ?? 0} 项），运行时探测已刷新`, 'success');
        await onRefreshInfo().catch(() => {});
      } else {
        setPasteError(res.error || '应用配置失败');
      }
    } catch (err) {
      setPasteError(errorText(err, '应用配置失败'));
    } finally {
      setPasteBusy(false);
    }
  };

  const fillPasteForm = () => {
    if (!pastePreview) return;
    const secretKeys = new Set(pastePreview.secret_keys || []);
    const updates = pastePreview.updates || {};
    const next = { ...values };
    let count = 0;
    for (const [key, value] of Object.entries(updates)) {
      if (secretKeys.has(key)) continue;
      next[key] = value;
      count += 1;
      if ((PATH_FIELDS as readonly string[]).includes(key) || (OMNISVG_PATH_KEYS as readonly string[]).includes(key)) {
        setValidations((vs) => ({ ...vs, [key]: null }));
      }
    }
    if (count > 0) {
      setValues(next);
      setDirty(true);
    }
    onNotify(
      count > 0
        ? `已把 ${count} 项非密钥字段填入表单${secretKeys.size ? `；${secretKeys.size} 个密钥字段请直接「应用并保存」` : '，请核对后点「保存设置」'}`
        : '没有可填入的非密钥字段，请点击「应用并保存」直接写入密钥。',
      count > 0 ? 'success' : 'warn',
    );
  };

  const openPaste = () => {
    setActiveTab('diagnostics');
    window.setTimeout(() => {
      pasteRef.current?.focus();
      pasteRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }, 60);
  };

  const pendingKeys = useMemo(() => {
    const out = new Set<string>();
    for (const [key, val] of Object.entries(validations)) {
      if (val === null) out.add(key);
    }
    return out;
  }, [validations]);
  const envOverrideCount = useMemo(
    () => Object.values(runtime).filter((r) => r.source === 'env').length,
    [runtime],
  );

  return (
    <div className="page settings-page" data-testid="settings-view">
      <div className="compact-toolbar settings-toolbar" role="toolbar" aria-label="设置工具栏">
        <span className="toolbar-note">Artboard 设置 · 路径重定向 / AI 矢量引擎 / 私有字体 / 密钥与诊断</span>
        <span className="toolbar-spacer" />
        <button type="button" className="btn btn-secondary btn-sm" disabled={detecting} onClick={() => { runDetect().catch(() => {}); }} data-testid="settings-detect-btn">
          <RefreshCw size={14} className={detecting ? 'spin' : ''} /> {detecting ? '检测中…' : '重新检测'}
        </button>
        <button type="button" className="btn btn-secondary btn-sm" onClick={openPaste} data-testid="settings-paste-btn">
          <ClipboardPaste size={14} /> 粘贴配置
        </button>
        <button type="button" className="btn btn-primary btn-sm" disabled={saving} onClick={() => { save().catch(() => {}); }} data-testid="settings-save-btn">
          <Save size={14} /> {saving ? '保存中…' : '保存设置'}
        </button>
      </div>

      <div className="settings-subnav" role="tablist" aria-label="设置分区">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={activeTab === t.id} aria-controls={`settings-panel-${t.id}`}
            className={`settings-tab ${activeTab === t.id ? 'active' : ''}`} onClick={() => setActiveTab(t.id)} data-testid={`settings-tab-${t.id}`}>
            {t.icon}<span>{t.label}</span>
            {(t.id === 'paths' || t.id === 'vector') && dirty && <span className="tab-dirty-dot" aria-label="有未保存变更" />}
          </button>
        ))}
        <span className="toolbar-spacer" />
        {envOverrideCount > 0 && <span className="badge tone-warn" title="环境变量优先于本地 config.json">环境变量覆盖 {envOverrideCount} 项</span>}
        {dirty && <span className="badge tone-warn" data-testid="settings-dirty-badge">有未保存变更</span>}
      </div>

      {configError && (
        <div className="notice-banner tone-warn" role="status" data-testid="settings-config-error">
          <span>配置文件接口暂不可用：{configError}。握手与能力诊断仍可正常查看；配置表单待后端修复后恢复。</span>
        </div>
      )}
      {!configError && configPath && (
        <div className="notice-banner settings-config-banner" role="status">
          <span>配置文件 <code>{configPath}</code> · 密钥绝不回显，留空保留原值；保存后实时刷新运行时探测。</span>
          <span className="badge">Studio 设置 · 统一入口</span>
        </div>
      )}

      <div id="settings-panel-paths" role="tabpanel" hidden={activeTab !== 'paths'}>
        {activeTab === 'paths' && (
          <PathsSection
            schema={schema}
            values={values}
            extraWorkspaces={extraWorkspaces}
            toolJobs={toolJobs}
            runtime={runtime}
            validations={validations}
            validationBusy={validationBusy}
            pendingKeys={pendingKeys}
            detecting={detecting}
            detection={detection}
            onDetectApply={applyRecommended}
            onChange={handleChange}
            onBlur={handlePathBlur}
            onValidate={(key) => { validatePath(key).catch(() => {}); }}
            onBrowse={(key) => { browsePath(key).catch(() => {}); }}
            onAddWorkspace={() => { addExtraWorkspace().catch(() => {}); }}
            onRemoveWorkspace={(dir) => { removeExtraWorkspace(dir).catch(() => {}); }}
            onInstallTool={(tool, force) => { triggerInstallTool(tool, force).catch(() => {}); }}
          />
        )}
      </div>
      <div id="settings-panel-vector" role="tabpanel" hidden={activeTab !== 'vector'}>
        {activeTab === 'vector' && (
          <VectorAiSection
            fields={schema.filter((f) => f.group === 'vector_ai')}
            values={values}
            runtime={runtime}
            probe={probe}
            validations={validations}
            validationBusy={validationBusy}
            probing={probing}
            onChange={handleChange}
            onBlurPath={handlePathBlur}
            onValidatePath={(key) => { validatePath(key).catch(() => {}); }}
            onBrowsePath={(key) => { browsePath(key).catch(() => {}); }}
            onProbe={() => { runProbe().catch(() => {}); }}
          />
        )}
      </div>
      <div id="settings-panel-fonts" role="tabpanel" hidden={activeTab !== 'fonts'}>
        {activeTab === 'fonts' && <FontsSection onNotify={onNotify} />}
      </div>
      <div id="settings-panel-secrets" role="tabpanel" hidden={activeTab !== 'secrets'}>
        {activeTab === 'secrets' && (
          <SecretsSection
            schema={schema}
            values={values}
            runtime={runtime}
            clearKeys={clearKeys}
            onChange={handleChange}
            onToggleClear={toggleClear}
          />
        )}
      </div>
      <div id="settings-panel-diagnostics" role="tabpanel" hidden={activeTab !== 'diagnostics'}>
        {activeTab === 'diagnostics' && (
          <DiagnosticsSection
            info={info}
            hub={hub}
            runtime={runtime}
            configPath={configPath}
            pasteText={pasteText}
            onPasteText={setPasteText}
            pastePreview={pastePreview}
            pasteError={pasteError}
            pasteBusy={pasteBusy}
            onPreviewPaste={() => { previewPaste().catch(() => {}); }}
            onApplyPaste={() => { applyPaste().catch(() => {}); }}
            onFillForm={fillPasteForm}
            pasteRef={pasteRef}
          />
        )}
      </div>

      <div className="settings-save-hint">
        <Save size={13} />
        {saving ? '正在保存设置并刷新运行时探测…' : dirty ? '有未保存设置，点击工具栏或顶栏主操作「保存设置」。' : '设置已同步；所有密钥字段仅显示配置状态。'}
      </div>
      <span className="sr-only">{configPath}</span>
      {hub && <span className="sr-only">{hub.studio.root}</span>}
      <span className="sr-only"><CheckCircle2 size={1} /></span>
    </div>
  );
});
SettingsView.displayName = 'SettingsView';
