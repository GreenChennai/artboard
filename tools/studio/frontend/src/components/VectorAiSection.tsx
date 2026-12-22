import React from 'react';
import {
  AlertTriangle, CheckCircle2, Cpu, EyeOff, FolderOpen, RefreshCw, SearchCheck, Shield, Sparkles, XCircle,
} from 'lucide-react';
import type { OmniSvgProbe, PathValidation, SettingField, SettingRuntime } from '../types';

interface Props {
  fields: SettingField[];
  values: Record<string, string | number | boolean>;
  runtime: Record<string, SettingRuntime>;
  probe: OmniSvgProbe | null;
  validations: Record<string, PathValidation | null>;
  validationBusy: Record<string, boolean>;
  probing: boolean;
  onChange: (key: string, value: string | number | boolean) => void;
  onBlurPath: (key: string) => void;
  onValidatePath: (key: string) => void;
  onBrowsePath: (key: string) => void;
  onProbe: () => void;
}

export const OMNISVG_PATH_KEYS = ['omnisvg_repo_dir', 'omnisvg_weight_path', 'omnisvg_python'] as const;
export type OmniSvgPathKey = typeof OMNISVG_PATH_KEYS[number];

const PATH_KIND: Record<OmniSvgPathKey, 'file' | 'dir'> = {
  omnisvg_repo_dir: 'dir',
  omnisvg_weight_path: 'dir',
  omnisvg_python: 'file',
};

const PATH_PLACEHOLDER: Record<OmniSvgPathKey, string> = {
  omnisvg_repo_dir: '例如 D:\\OmniSVG（目录内须有 inference.py）',
  omnisvg_weight_path: '例如 D:\\models\\OmniSVG1.1_4B（含 config.json / *.safetensors）',
  omnisvg_python: '例如 D:\\conda\\envs\\omnisvg\\python.exe',
};

const SOURCE_LABEL: Record<string, string> = {
  config: '本地设置', auto: '自动识别', env: '环境覆盖', missing: '未配置',
};

const ERROR_TEXT: Record<string, string> = {
  MISSING_PATH: '路径不存在',
  NOT_FOUND: '路径不存在',
  NOT_A_DIRECTORY: '目标不是目录',
  NOT_A_FILE: '目标不是文件',
  INFERENCE_PY_MISSING: '目录存在，但缺少 inference.py',
  WEIGHT_DIR_EMPTY: '权重目录为空',
  MODEL_CONFIG_NOT_FOUND: '目录非空，但未发现模型配置文件（如 config.json / *.safetensors）',
  NOT_EXECUTABLE: '文件不可执行（需 python.exe 等解释器）',
  PATH_NOT_ABSOLUTE: '请填写本机绝对路径',
  INVALID_PATH: '路径包含非法字符',
};

const STATUS_META: Record<string, { label: string; tone: string }> = {
  disabled: { label: '默认关闭', tone: '' },
  ready: { label: '就绪可用', tone: 'tone-ok' },
  needs_config: { label: '需配置路径', tone: 'tone-warn' },
  fallback: { label: '自动回退原生引擎', tone: 'tone-warn' },
};

function statusText(key: OmniSvgPathKey, info: (PathValidation | SettingRuntime | undefined), typed: string) {
  if (!info) return { tone: 'muted', text: '等待校验…' };
  const effective = typed || String(info.path || '').trim();
  if (!effective && !info.path) {
    return { tone: 'muted', text: '未配置；本地推理前请填写并校验路径。' };
  }
  if (info.valid === false || info.exists === false) {
    const code = String(info.error || 'NOT_FOUND');
    const reason = ERROR_TEXT[code] || code;
    return { tone: 'danger', text: `${reason}${typed ? `：${effective}` : ''}` };
  }
  if (key === 'omnisvg_repo_dir') {
    return { tone: 'ok', text: `仓库有效 · 已找到 inference.py${info.path && typed && info.path !== typed ? `（${info.path}）` : ''}` };
  }
  if (key === 'omnisvg_weight_path') {
    const files = Array.isArray((info as { model_files?: string[] }).model_files)
      ? ((info as { model_files?: string[] }).model_files || []).slice(0, 3).join('、') : '';
    return { tone: 'ok', text: `权重目录有效 · 模型文件 ${files || '已发现'} · 条目 ${String(info.entry_count ?? '—')}` };
  }
  return { tone: 'ok', text: 'Python 解释器可执行' };
}

interface PathRowProps {
  field: SettingField | undefined;
  fieldKey: OmniSvgPathKey;
  value: string;
  runtime?: SettingRuntime;
  validation: PathValidation | null | undefined;
  busy: boolean;
  pending: boolean;
  onChange: (key: string, value: string | number | boolean) => void;
  onBlurPath: (key: string) => void;
  onValidatePath: (key: string) => void;
  onBrowsePath: (key: string) => void;
}

function OmniSvgPathRow({ field, fieldKey, value, runtime, validation, busy, pending, onChange, onBlurPath, onValidatePath, onBrowsePath }: PathRowProps) {
  const typed = String(value || '').trim();
  const info = validation || runtime;
  const st = busy
    ? { tone: 'pending', text: '正在实时校验路径…' }
    : (pending && !validation && typed ? { tone: 'pending', text: '已修改，失焦或点击「校验」后实时检查。' } : statusText(fieldKey, info, typed));
  return (
    <div className="omnisvg-path-row" data-testid={`omnisvg-row-${fieldKey}`}>
      <div className="path-row-head">
        <div className="path-label-wrap">
          <strong>{field?.label || fieldKey}</strong>
          <code>{fieldKey}</code>
        </div>
        <span className={`badge source-badge ${runtime?.source === 'config' ? 'tone-ok' : runtime?.source === 'env' ? 'tone-warn' : ''}`}>
          {SOURCE_LABEL[String(runtime?.source || field?.source || 'missing')] || '未配置'}
        </span>
      </div>
      <div className="path-input-row">
        <input className="input path-input" type="text" spellCheck={false} aria-label={field?.label || fieldKey}
          data-testid={`omnisvg-input-${fieldKey}`} value={value} placeholder={PATH_PLACEHOLDER[fieldKey]}
          onChange={(e) => onChange(fieldKey, e.target.value)} onBlur={() => onBlurPath(fieldKey)} />
        <button type="button" className="btn btn-secondary btn-xs path-btn" disabled={busy}
          onClick={() => onValidatePath(fieldKey)} data-testid={`omnisvg-validate-${fieldKey}`} title="实时校验路径">
          <SearchCheck size={14} /> {busy ? '校验中' : '校验'}
        </button>
        <button type="button" className="btn btn-secondary btn-xs path-btn" onClick={() => onBrowsePath(fieldKey)}
          data-testid={`omnisvg-browse-${fieldKey}`} title={PATH_KIND[fieldKey] === 'dir' ? '浏览目录' : '浏览文件'}>
          <FolderOpen size={14} /> 浏览
        </button>
      </div>
      <div className={`path-status ${st.tone}`} data-testid={`omnisvg-status-${fieldKey}`}>
        {st.tone === 'ok' ? <CheckCircle2 size={13} /> : st.tone === 'danger' ? <XCircle size={13} /> : st.tone === 'pending' ? null : <AlertTriangle size={13} />}
        <span>{st.text}</span>
      </div>
    </div>
  );
}

export function VectorAiSection({
  fields, values, runtime, probe, validations, validationBusy, probing,
  onChange, onBlurPath, onValidatePath, onBrowsePath, onProbe,
}: Props) {
  const enabled = Boolean(values.omnisvg_enabled);
  const mode = String(values.omnisvg_mode || 'local') === 'endpoint' ? 'endpoint' : 'local';
  const modelSize = String(values.omnisvg_model_size || '4B') === '8B' ? '8B' : '4B';
  const fieldByKey = (key: string) => fields.find((f) => f.key === key);

  let statusKey = 'disabled';
  if (enabled) {
    if (probe?.enabled && probe.available) statusKey = 'ready';
    else if (probe?.enabled && probe.status === 'fallback') statusKey = 'fallback';
    else statusKey = 'needs_config';
  }
  const badge = STATUS_META[statusKey] || STATUS_META.disabled;
  const unsavedMode = Boolean(probe && probe.enabled !== enabled);
  const reason = unsavedMode
    ? '已修改开关，点击「保存设置」后生效并重新探测；未就绪时自动回退 Artboard 原生引擎。'
    : (probe?.ready_reason || (enabled ? '等待探测：点击「检测状态」' : '未启用（默认关闭）：矢量绘制走 Artboard 原生引擎'));
  const hardwareHint = probe?.hardware_hint
    || 'OmniSVG1.1-4B 建议 ≥17GB VRAM（舒适 24GB）；OmniSVG1.1-8B 建议 ≥26GB VRAM（舒适 32GB）；无独显请保持关闭。';

  const endpointValue = String(values.omnisvg_endpoint ?? '').trim();
  const endpointHint = !endpointValue
    ? { tone: 'muted', text: '未配置远端端点；填写 http:// 或 https:// 推理 / Gradio JSON 端点。' }
    : (/^https?:\/\/\S+$/i.test(endpointValue)
      ? { tone: 'ok', text: 'URL 格式有效（http/https）；generate 时 POST JSON 并提取返回的 <svg>，失败自动回退。' }
      : { tone: 'danger', text: '端点需为 http:// 或 https:// 开头的合法 URL（不含空白）。' });

  return (
    <section className="card settings-card vector-ai-card" data-testid="settings-vector-ai-section">
      <div className="settings-card-head vector-ai-head">
        <Sparkles size={16} />
        <h2>AI 矢量引擎 · OmniSVG（可选）</h2>
        <code className="vector-ai-group-code">vector_ai</code>
        <span className="toolbar-spacer" />
        <button type="button" className="btn btn-secondary btn-sm" disabled={probing} onClick={onProbe} data-testid="omnisvg-probe-btn">
          <RefreshCw size={14} className={probing ? 'spin' : ''} /> {probing ? '检测中…' : '检测状态'}
        </button>
      </div>
      <p className="settings-lead">
        默认关闭：零额外下载，绝不拖慢或阻断无独显设备。开启且探测就绪时，矢量图形 / 插画 / 图标优先调用 OmniSVG
        （本地 GPU 推理或远端 HTTP 端点）；未开启、未安装、推理失败或超时自动无缝回退至 Artboard 原生 Agent + 知识库 +{' '}
        <code>vector_ornaments.py</code> 确定性 SVG 工具。
      </p>

      <div className="omnisvg-toggle-row">
        <label className="omnisvg-switch">
          <input type="checkbox" checked={enabled} onChange={(e) => onChange('omnisvg_enabled', e.target.checked)} data-testid="omnisvg-toggle" />
          <span>开启 OmniSVG 优先矢量生成</span>
        </label>
        <span className="field-hint">开启后矢量绘制优先调用 OmniSVG，未就绪或关闭时自动回退至 Artboard 原生引擎</span>
      </div>

      <div className="omnisvg-mode-row">
        <span className="omnisvg-row-label">运行模式</span>
        <div className="segmented omnisvg-mode-seg" role="tablist" aria-label="OmniSVG 运行模式">
          <button type="button" role="tab" aria-selected={mode === 'local'} className={`segmented-btn ${mode === 'local' ? 'active' : ''}`}
            onClick={() => onChange('omnisvg_mode', 'local')} data-testid="omnisvg-mode-local">本地 GPU 推理</button>
          <button type="button" role="tab" aria-selected={mode === 'endpoint'} className={`segmented-btn ${mode === 'endpoint' ? 'active' : ''}`}
            onClick={() => onChange('omnisvg_mode', 'endpoint')} data-testid="omnisvg-mode-endpoint">远端推理端点</button>
        </div>
        <span className="field-hint">模式切换后点击「保存设置」生效。</span>
      </div>

      <div className="omnisvg-status-strip" data-testid="omnisvg-status-strip">
        <div className={`omnisvg-status-line is-${statusKey}`}>
          {statusKey === 'ready' ? <CheckCircle2 size={15} /> : statusKey === 'disabled' ? <EyeOff size={15} /> : <AlertTriangle size={15} />}
          <span className={`badge vector-ai-status ${badge.tone}`} data-testid="omnisvg-status-badge">{badge.label}</span>
          <strong data-testid="omnisvg-status-reason">{reason}</strong>
        </div>
        <div className="omnisvg-hardware-hint" data-testid="omnisvg-hardware-hint">
          <Cpu size={14} /> <span>{hardwareHint}</span>
        </div>
      </div>

      {mode === 'local' ? (
        <div className="omnisvg-panel" data-testid="omnisvg-local-panel">
          {OMNISVG_PATH_KEYS.map((key) => (
            <OmniSvgPathRow
              key={key}
              field={fieldByKey(key)}
              fieldKey={key}
              value={String(values[key] ?? '')}
              runtime={runtime[key]}
              validation={validations[key]}
              busy={Boolean(validationBusy[key])}
              pending={validations[key] === null}
              onChange={onChange}
              onBlurPath={onBlurPath}
              onValidatePath={onValidatePath}
              onBrowsePath={onBrowsePath}
            />
          ))}
          <div className="omnisvg-size-row">
            <span className="omnisvg-row-label">模型规格</span>
            <div className="omnisvg-size-grid" role="radiogroup" aria-label="OmniSVG 模型规格">
              <button type="button" role="radio" aria-checked={modelSize === '4B'} className={`omnisvg-size-option ${modelSize === '4B' ? 'active' : ''}`}
                onClick={() => onChange('omnisvg_model_size', '4B')} data-testid="omnisvg-size-4B">
                <strong>OmniSVG1.1-4B</strong>
                <span>~17GB VRAM · 默认首选</span>
              </button>
              <button type="button" role="radio" aria-checked={modelSize === '8B'} className={`omnisvg-size-option ${modelSize === '8B' ? 'active' : ''}`}
                onClick={() => onChange('omnisvg_model_size', '8B')} data-testid="omnisvg-size-8B">
                <strong>OmniSVG1.1-8B</strong>
                <span>~26GB VRAM · 更高画质</span>
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div className="omnisvg-panel" data-testid="omnisvg-endpoint-panel">
          <div className="omnisvg-path-row">
            <div className="path-row-head">
              <div className="path-label-wrap">
                <strong>{fieldByKey('omnisvg_endpoint')?.label || '远端推理端点'}</strong>
                <code>omnisvg_endpoint</code>
              </div>
            </div>
            <div className="path-input-row">
              <input className="input path-input" type="text" spellCheck={false} aria-label="推理端点 URL"
                data-testid="omnisvg-endpoint-input" value={String(values.omnisvg_endpoint ?? '')}
                placeholder="http://127.0.0.1:7860/api/predict 或 https://gpu.example.com/gradio/predict"
                onChange={(e) => onChange('omnisvg_endpoint', e.target.value)} />
            </div>
            <div className={`path-status ${endpointHint.tone}`} data-testid="omnisvg-endpoint-hint">{endpointHint.text}</div>
          </div>
          <div className="omnisvg-size-row">
            <span className="omnisvg-row-label">模型规格</span>
            <div className="omnisvg-size-grid" role="radiogroup" aria-label="OmniSVG 模型规格（远端）">
              <button type="button" role="radio" aria-checked={modelSize === '4B'} className={`omnisvg-size-option ${modelSize === '4B' ? 'active' : ''}`}
                onClick={() => onChange('omnisvg_model_size', '4B')} data-testid="omnisvg-size-4B-endpoint">
                <strong>OmniSVG1.1-4B</strong>
                <span>~17GB VRAM · 默认首选</span>
              </button>
              <button type="button" role="radio" aria-checked={modelSize === '8B'} className={`omnisvg-size-option ${modelSize === '8B' ? 'active' : ''}`}
                onClick={() => onChange('omnisvg_model_size', '8B')} data-testid="omnisvg-size-8B-endpoint">
                <strong>OmniSVG1.1-8B</strong>
                <span>~26GB VRAM · 更高画质</span>
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="omnisvg-fallback-line">
        <Shield size={14} />
        <span>回退链路：未启用 / 未安装 / 推理失败或超时 → <code>artboard_native</code>（Agent + 知识库 +{' '}
          <code>vector_ornaments.py</code>）。生成 SVG 统一经 XML 验真，剥离 <code>&lt;script&gt;</code> 与{' '}
          <code>on*</code> 事件属性后原子写入。</span>
      </div>
    </section>
  );
}

