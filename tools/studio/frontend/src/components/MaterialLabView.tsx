import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Box, Download, Eye, EyeOff, Maximize2, Minimize2, Orbit, RefreshCw, RotateCcw, Save, Sparkles, Zap,
} from 'lucide-react';
import type { Notify, ProjectSummary, StudioInfo, ThemeMode } from '../types';

interface Props {
  theme: ThemeMode;
  info: StudioInfo | null;
  activeProject: ProjectSummary | null;
  initialImageUrl: string;
  initialTitle: string;
  onToast: Notify;
  onActiveWorkChange: (name: string) => void;
}

const ACG_CARRIERS: Array<[string, string]> = [
  ['laser_ticket', '镭射票'], ['badge', '吧唧'], ['clear_card', '透卡'], ['acrylic_standee', '亚克力立牌'],
  ['quicksand_block', '流麻砖'], ['parallax_holo_card', '3D 视差闪卡'],
];
const PRINT_CARRIERS: Array<[string, string]> = [
  ['poster_print', '铜版纸海报'], ['folding_box', '折叠彩盒'], ['gift_box', '礼盒'], ['pouch', '自立袋'], ['bottle_label', '瓶贴'],
];
const ALL_CARRIERS = [...ACG_CARRIERS, ...PRINT_CARRIERS];
const ACG_QUICK_ACTIONS: Record<string, { label: string; action: 'shake' | 'flip' }> = {
  quicksand_block: { label: '摇一摇流沙', action: 'shake' },
  parallax_holo_card: { label: '翻面', action: 'flip' },
};

export const MaterialLabView: React.FC<Props> = (props) => (
  <MaterialSession key={props.activeProject?.project_id || 'none'} {...props} />
);

const MaterialSession: React.FC<Props> = ({
  theme, info, activeProject, initialImageUrl, initialTitle, onToast, onActiveWorkChange,
}) => {
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const seq = useRef(0);
  const [loaded, setLoaded] = useState(false);
  const [ready, setReady] = useState(false);
  const [status, setStatus] = useState('正在载入材质台…');
  const [carrier, setCarrier] = useState('laser_ticket');
  const [fitMode, setFitMode] = useState<'contain' | 'cover'>('contain');
  const [effects, setEffects] = useState(true);
  const [orbit, setOrbit] = useState(true);
  const [sweep, setSweep] = useState(false);
  const finals = [...(activeProject?.finals || [])];
  const cover = activeProject?.cover;
  if (cover && !finals.some(f => f.url === cover.url)) finals.unshift(cover);
  const [image, setImage] = useState(() => finals.find(f => f.url === initialImageUrl)?.url || cover?.url || finals[0]?.url || '');
  const selected = finals.find(f => f.url === image);
  const title = selected?.name || (image ? initialTitle : '默认分层工程');
  const artifact = activeProject?.artifacts?.find(a => a.rel_path === selected?.rel_path);
  const projectId = activeProject?.project_id || '';
  const artifactId = artifact?.artifact_id || '';
  const revision = artifact?.render_revision ?? info?.revision ?? 0;
  const previewUrl = selected?.url || cover?.url || finals[0]?.url || '';
  const [frameSrc] = useState(() => {
    const q = new URLSearchParams({ embed: '1', carrier, project_id: projectId });
    if (image) {
      q.set('image', image);
      q.set('artifact_id', artifactId);
      q.set('revision', String(revision));
      q.set('title', title);
    }
    return `/material-viewer/?${q}`;
  });
  const post = useCallback((payload: Record<string, unknown>) => {
    iframeRef.current?.contentWindow?.postMessage({ ...payload, request_seq: ++seq.current }, location.origin);
  }, []);

  useEffect(() => {
    const onMsg = (ev: MessageEvent) => {
      if (!iframeRef.current || ev.origin !== location.origin || ev.source !== iframeRef.current.contentWindow) return;
      const msg = ev.data;
      if (!msg || !Number.isSafeInteger(msg.request_seq) || msg.request_seq !== seq.current) return;
      if (msg.type === 'material:error') {
        setReady(false);
        setStatus('载入失败');
        onToast(`材质台错误：${String(msg.error || '未知错误')}`, 'danger');
      } else if (msg.type === 'material:ready' || msg.type === 'material:state') {
        if (msg.source?.project_id && msg.source.project_id !== projectId) return;
        setReady(msg.ready === true);
        setStatus(msg.ready ? (msg.fallback2d ? '嵌入就绪 · 二维预览' : '嵌入就绪') : '正在载入…');
        if (msg.carrier && ALL_CARRIERS.some(([id]) => id === msg.carrier)) setCarrier(msg.carrier);
        if (msg.fit_mode === 'contain' || msg.fit_mode === 'cover') setFitMode(msg.fit_mode);
        if (typeof msg.effects === 'boolean') setEffects(msg.effects);
        if (typeof msg.auto_orbit === 'boolean') setOrbit(msg.auto_orbit);
        if (typeof msg.sweep === 'boolean') setSweep(msg.sweep);
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [onToast, projectId]);

  useEffect(() => {
    if (loaded) post({ type: 'studio:setTheme', theme });
  }, [theme, loaded, post]);
  useEffect(() => { onActiveWorkChange(title); }, [title, onActiveWorkChange]);

  const changeImage = (url: string) => {
    setReady(false);
    setStatus('正在载入…');
    setImage(url);
    const file = finals.find(f => f.url === url);
    if (!file) {
      setLoaded(false);
      post({ type: 'studio:loadImage', image: '', title: '', carrier, project_id: projectId, demo: String(++seq.current) });
      return;
    }
    const item = activeProject?.artifacts?.find(a => a.rel_path === file.rel_path);
    post({ type: 'studio:loadImage', image: url, title: file.name, carrier, project_id: projectId,
      artifact_id: item?.artifact_id || '', revision: item?.render_revision ?? info?.revision ?? 0 });
  };
  const changeCarrier = (id: string) => {
    setCarrier(id);
    post({ type: 'studio:setCarrier', carrier: id });
  };
  const toggleFit = () => {
    const next: 'contain' | 'cover' = fitMode === 'cover' ? 'contain' : 'cover';
    setFitMode(next);
    post({ type: 'studio:set_fit', mode: next });
  };
  const toggleEffects = () => {
    const next = !effects;
    setEffects(next);
    post({ type: 'studio:set_effects', effects: next });
  };
  const toggleOrbit = () => {
    const next = !orbit;
    setOrbit(next);
    post({ type: 'studio:setOrbit', enabled: next });
  };
  const toggleSweep = () => {
    const next = !sweep;
    setSweep(next);
    post({ type: 'studio:setSweep', enabled: next });
  };
  const exportPng = () => post({ type: 'studio:exportPng' });
  const resetView = () => post({ type: 'studio:resetView' });
  const savePreset = () => post({ type: 'studio:savePreset' });
  const triggerAcgQuickAction = () => {
    const act = ACG_QUICK_ACTIONS[carrier];
    if (!act) return;
    const win = iframeRef.current?.contentWindow as (Window & {
      MaterialViewer?: { shakeQuicksand?: () => unknown; flipCard?: () => unknown };
    }) | null;
    try {
      const mv = win?.MaterialViewer;
      if (act.action === 'shake' && typeof mv?.shakeQuicksand === 'function') {
        mv.shakeQuicksand();
        return;
      }
      if (act.action === 'flip' && typeof mv?.flipCard === 'function') {
        mv.flipCard();
        return;
      }
    } catch {
      // 回退到 postMessage 动作协议（若材质台暴露新的处理分支）。
    }
    post({ type: 'studio:carrierAction', carrier, action: act.action });
  };

  if (info?.has_material_viewer === false) return (
    <div className="page embed-page is-state" data-testid="material-view">
      <div className="state-panel"><div className="state-icon"><Box size={22} /></div>
        <h2>3D 材质台服务文件缺失</h2><p>未找到 tools/material-viewer/index.html，请检查安装完整性后重试。</p>
      </div>
    </div>
  );
  const carrierLabel = ALL_CARRIERS.find(([id]) => id === carrier)?.[1] || '镭射票';
  return (
    <div className="page embed-page material-page" data-testid="material-view">
      <aside className="material-sidebar" data-testid="material-sidebar" aria-label="3D 材质台侧栏">
        <section className="ms-section">
          <div className="ms-label">当前作品</div>
          <select id="material-work-select" className="select-input ms-select" aria-label="当前项目作品" value={image} disabled={!loaded}
            onChange={(e) => changeImage(e.target.value)} data-testid="material-work-select">
            <option value="">默认分层工程</option>
            {finals.map(f => <option key={f.url} value={f.url}>{f.name}</option>)}
          </select>
          <div className="ms-preview">
            {previewUrl
              ? <img className="ms-thumb" src={previewUrl} alt={title} />
              : <div className="ms-thumb ms-thumb-empty"><Box size={20} /></div>}
            <div className="ms-preview-meta">
              <strong title={title}>{title}</strong>
              <span className="embed-status ms-status" role="status"><span className={`status-dot ${ready ? 'ok' : 'warn'}`} />{status}</span>
            </div>
          </div>
        </section>

        <section className="ms-section">
          <div className="ms-label">载体 · ACG 谷子</div>
          <div className="carrier-chips ms-carrier-list" role="group" aria-label="ACG 谷子载体">
            {ACG_CARRIERS.map(([id, label]) => (
              <button key={id} type="button" disabled={!loaded} className={`carrier-chip ms-carrier ${carrier === id ? 'active' : ''}`}
                aria-pressed={carrier === id} data-testid={`carrier-${id}`} onClick={() => changeCarrier(id)}>
                <span>{label}</span><span className="ms-carrier-check" aria-hidden="true">{carrier === id ? '●' : ''}</span>
              </button>
            ))}
          </div>
          <button type="button" disabled={!loaded || !ACG_QUICK_ACTIONS[carrier]}
            className="btn btn-secondary btn-xs ms-acg-action" onClick={triggerAcgQuickAction}
            data-testid="material-acg-action"
            title={ACG_QUICK_ACTIONS[carrier] ? `${ACG_QUICK_ACTIONS[carrier].label}（当前载体快捷动作）` : '选择流麻砖或 3D 视差闪卡后可用'}>
            <Zap size={14} />
            <span>{ACG_QUICK_ACTIONS[carrier]?.label || '摇一摇流沙 / 翻面'}</span>
          </button>
          <div className="ms-label ms-label-gap">载体 · 商业印刷与包装</div>
          <div className="carrier-chips ms-carrier-list" role="group" aria-label="商业印刷与包装载体">
            {PRINT_CARRIERS.map(([id, label]) => (
              <button key={id} type="button" disabled={!loaded} className={`carrier-chip ms-carrier ${carrier === id ? 'active' : ''}`}
                aria-pressed={carrier === id} data-testid={`carrier-${id}`} onClick={() => changeCarrier(id)}>
                <span>{label}</span><span className="ms-carrier-check" aria-hidden="true">{carrier === id ? '●' : ''}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="ms-section">
          <div className="ms-label">视图与导出</div>
          <div className="ms-action-grid">
            <button type="button" disabled={!loaded} className={`btn btn-secondary btn-xs ms-action`} onClick={toggleFit}
              aria-pressed={fitMode === 'cover'} data-testid="material-fit-toggle"
              title={fitMode === 'cover' ? '当前：填满预览裁切，点击切换完整适配' : '当前：完整适配，点击切换填满裁切'}>
              {fitMode === 'cover' ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
              <span>{fitMode === 'cover' ? '填满' : '适配'}</span>
            </button>
            <button type="button" disabled={!loaded} className={`btn btn-secondary btn-xs ms-action ${effects ? 'is-active' : ''}`} onClick={toggleEffects}
              aria-pressed={effects} data-testid="material-effects-toggle" title="特效 / 原始底图">
              {effects ? <Eye size={14} /> : <EyeOff size={14} />}
              <span>特效</span>
            </button>
            <button type="button" disabled={!loaded} className={`btn btn-secondary btn-xs ms-action ${orbit ? 'is-active' : ''}`} onClick={toggleOrbit}
              aria-pressed={orbit} data-testid="material-orbit-toggle" title="自动巡航视角">
              <Orbit size={14} /> <span>巡航</span>
            </button>
            <button type="button" disabled={!loaded} className={`btn btn-secondary btn-xs ms-action ${sweep ? 'is-active' : ''}`} onClick={toggleSweep}
              aria-pressed={sweep} data-testid="material-sweep-toggle" title="自动扫光">
              <Zap size={14} /> <span>扫光</span>
            </button>
            <button type="button" disabled={!loaded} className="btn btn-secondary btn-xs ms-action" onClick={exportPng} data-testid="material-export-png" title="导出当前 3D 预览 PNG">
              <Download size={14} /> <span>导出 PNG</span>
            </button>
            <button type="button" disabled={!loaded} className="btn btn-secondary btn-xs ms-action" onClick={resetView} data-testid="material-reset-view" title="复位相机视角">
              <RotateCcw size={14} /> <span>复位视角</span>
            </button>
          </div>
        </section>

        <details className="ms-details" data-testid="material-details">
          <summary><Sparkles size={13} /> 材质参数 / 技术提示</summary>
          <div className="ms-details-body">
            <div className="ms-kv"><span>当前载体</span><strong>{carrierLabel}</strong></div>
            <div className="ms-kv"><span>适配模式</span><strong>{fitMode === 'cover' ? '填满裁切' : '完整适配'}</strong></div>
            <div className="ms-kv"><span>舞台状态</span><strong>{status}</strong></div>
            <p>左侧切换作品与载体；右侧材质面板调整灯光环境、分层材质与舞台参数。横版镭射票按原图比例自适应几何，不变形。</p>
            <button type="button" disabled={!loaded} className="btn btn-secondary btn-xs ms-save-btn" onClick={savePreset} data-testid="material-save-preset">
              <Save size={14} /> 保存材质与灯光预设
            </button>
          </div>
        </details>
      </aside>
      <div className="material-stage" data-testid="material-stage">
        <iframe key={frameSrc} ref={iframeRef} className="embed-frame material-embed" src={frameSrc}
          title={title || '3D 材质台'} onLoad={() => { setLoaded(true); post({ type: 'studio:setCarrier', carrier }); }} />
      </div>
    </div>
  );
};
