import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ExternalLink, Film, RefreshCw } from 'lucide-react';
import { api, errorMessage } from '../api';
import type { Notify, ProjectSummary, ReviewStatus, StudioInfo, ThemeMode } from '../types';

interface Props {
  theme: ThemeMode;
  info: StudioInfo | null;
  activeProject: ProjectSummary | null;
  projects?: ProjectSummary[];
  refreshSignal?: number;
  onSelectMotionProject?: (project: ProjectSummary) => void;
  onToast: Notify;
  onGoGallery: () => void;
  onRefreshInfo: () => Promise<void>;
  onActiveWorkChange: (name: string) => void;
}

export const ReviewStationView: React.FC<Props> = ({
  theme, info, activeProject, projects, refreshSignal, onSelectMotionProject, onToast, onGoGallery, onRefreshInfo, onActiveWorkChange,
}) => {
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const [status, setStatus] = useState<ReviewStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [htmlAnimated, setHtmlAnimated] = useState<boolean | null>(null);
  const [showExampleHelp, setShowExampleHelp] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [embedReady, setEmbedReady] = useState(false);
  const [embedReply, setEmbedReply] = useState('');
  const seqRef = useRef(0);
  const statusSeq = useRef(0);
  const [frameLoaded, setFrameLoaded] = useState(false);
  const stationUrl = status?.review_station_url || info?.handshake?.capabilities?.review_station?.url || '';
  const stationOrigin = useMemo(() => {
    if (!stationUrl) return '';
    try {
      const url = new URL(stationUrl, window.location.origin);
      if (!['http:', 'https:'].includes(url.protocol) || !['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname)) return '';
      return url.origin;
    } catch { return ''; }
  }, [stationUrl]);

  const loadStatus = useCallback(async () => {
    const request = ++statusSeq.current;
    setLoading(true);
    setLoadError(null);
    try {
      const res = await api.getReviewStatus();
      if (request === statusSeq.current) setStatus(res);
    } catch (err) {
      if (request !== statusSeq.current) return;
      setLoadError(errorMessage(err, '无法获取审片服务状态'));
      setStatus(null);
    } finally {
      if (request === statusSeq.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStatus().catch(() => {});
  }, [loadStatus, activeProject?.project_id, refreshSignal]);

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      if (!activeProject) {
        setHtmlAnimated(false);
        return;
      }
      if (activeProject.video_count > 0) {
        setHtmlAnimated(true);
        return;
      }
      if (!info?.has_index_html || !info.index_url) {
        setHtmlAnimated(false);
        return;
      }
      setHtmlAnimated(null);
      try {
        const res = await fetch(info.index_url, { cache: 'no-store' });
        const text = await res.text();
        const animated = /\bSEEK\s*\(|window\.MV\s*=|window\.MQ\s*=|data-artboard-animation|__ab\.seek/i.test(text);
        if (!cancelled) setHtmlAnimated(animated);
      } catch {
        if (!cancelled) setHtmlAnimated(false);
      }
    };
    check().catch(() => {});
    return () => { cancelled = true; };
  }, [activeProject?.project_id, activeProject?.video_count, info?.has_index_html, info?.index_url]);

  const postToFrame = useCallback((payload: Record<string, unknown>) => {
    const win = iframeRef.current?.contentWindow;
    if (!win || !stationOrigin) return;
    seqRef.current += 1;
    win.postMessage({ ...payload, request_seq: seqRef.current }, stationOrigin);
  }, [stationOrigin]);

  useEffect(() => {
    const onMsg = (ev: MessageEvent) => {
      if (!stationOrigin || ev.origin !== stationOrigin) return;
      if (!iframeRef.current || ev.source !== iframeRef.current.contentWindow) return;
      const msg = ev.data;
      if (!msg || !Number.isSafeInteger(msg.request_seq) || msg.request_seq !== seqRef.current) return;
      if (msg.type === 'review:ready' || msg.type === 'review:state') {
        if (activeProject && msg.project_id !== activeProject.project_id) return;
        setEmbedReady(msg.ready === true);
        setEmbedReply(msg.ready ? String(msg.media_id || msg.mode || '') : '');
      } else if (msg.type === 'review:error') {
        setEmbedReady(false);
        setEmbedReply('载入失败');
        onToast(`审片台错误：${String(msg.error || '未知错误')}`, 'danger');
      } else if (msg.type === 'review:go-gallery') onGoGallery();
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [stationOrigin, onToast, activeProject, onGoGallery]);

  useEffect(() => {
    setFrameLoaded(false);
    setEmbedReady(false);
    setEmbedReply('');
  }, [activeProject?.project_id, stationUrl, reloadKey]);

  useEffect(() => {
    if (frameLoaded) postToFrame({ type: 'studio:setTheme', theme });
  }, [theme, frameLoaded, postToFrame]);

  useEffect(() => {
    onActiveWorkChange(activeProject?.name || '动画审片台');
  }, [activeProject?.name, onActiveWorkChange]);

  const handshakeError = info?.handshake?.capabilities?.review_station?.error || '';
  const serviceReady = Boolean(status?.ok && stationOrigin);
  const isMotion = Boolean(activeProject && activeProject.video_count > 0) || htmlAnimated === true;
  const motionPending = Boolean(activeProject && activeProject.video_count === 0 && htmlAnimated === null);
  const showStatic = Boolean(activeProject && htmlAnimated !== null && !isMotion);
  const motionCandidate = useMemo(
    () => (projects || []).find((p) => p.project_id !== activeProject?.project_id && p.video_count > 0) || null,
    [projects, activeProject?.project_id],
  );

  const refreshAll = () => {
    loadStatus().catch(() => {});
    onRefreshInfo().catch(() => {});
  };

  const openStandalone = () => {
    if (!stationUrl) return;
    window.open(`${stationUrl}?theme=${theme}`, '_blank', 'noopener,noreferrer');
  };

  if (loading && !status) {
    return (
      <div className="page embed-page is-state" data-testid="review-view">
        <div className="state-panel" role="status">
          <div className="state-icon spin-ring" />
          <h2>正在检查审片服务…</h2>
          <p>读取内嵌审片服务地址、视频清单与握手状态。</p>
        </div>
      </div>
    );
  }

  if (!serviceReady) {
    const reason = handshakeError || loadError || status?.review_station_url || 'REVIEW_STATION_UNAVAILABLE';
    return (
      <div className="page embed-page is-state" data-testid="review-view">
        <div className="state-panel" data-testid="review-service-unready" role="alert">
          <div className="state-icon danger"><Film size={22} /></div>
          <h2>审片服务未就绪</h2>
          <p>诊断原因：{reason}</p>
          <div className="diag-list">
            <div className="diag-line">脚本：tools/review-station/review_server.py {info?.has_review_station ? '存在' : '缺失'}</div>
            <div className="diag-line">握手状态：{info?.handshake?.capabilities?.review_station?.ready ? 'ready' : 'not ready'}</div>
            <div className="diag-line">端口：{info?.handshake?.capabilities?.review_station?.port || status?.review_station_port || 0}</div>
          </div>
          <div className="state-actions">
            <button type="button" className="btn btn-primary" onClick={refreshAll}>
              <RefreshCw size={14} /> 重试启动并刷新
            </button>
            <button type="button" className="btn btn-secondary" onClick={onGoGallery}>返回成品画廊</button>
          </div>
        </div>
      </div>
    );
  }

  const iframeSrc = `${stationUrl}?embed=1&project=${encodeURIComponent(activeProject?.project_id || '')}`;

  if (motionPending || showStatic) {
    return (
      <div className="page embed-page is-state" data-testid="review-view">
        {motionPending && (
          <div className="state-panel" role="status" data-testid="review-motion-checking">
            <div className="state-icon spin-ring" />
            <h2>正在检查项目动效能力…</h2>
            <p>确认视频清单与 SEEK(t) 入口后再加载审片服务，避免无效资源请求。</p>
          </div>
        )}
        {showStatic && (
          <div className="state-panel" data-testid="review-static-notice">
            <div className="state-icon"><Film size={22} /></div>
            <h2>当前项目只有平面作品</h2>
            <p>该项目没有视频成片，也没有检测到可逐帧定位的 SEEK(t) 动画源，已避免向审片服务发起无效资源请求（零 404）。</p>
            <div className="state-actions">
              <button type="button" className="btn btn-secondary" onClick={onGoGallery}>返回成品画廊</button>
              {motionCandidate && onSelectMotionProject ? (
                <button type="button" className="btn btn-primary" onClick={() => onSelectMotionProject(motionCandidate)}>
                  切换到示例项目：{motionCandidate.name}
                </button>
              ) : (
                <button type="button" className="btn btn-secondary" onClick={() => setShowExampleHelp((v) => !v)}>
                  示例说明
                </button>
              )}
              <button type="button" className="btn btn-secondary" onClick={refreshAll}><RefreshCw size={13} /> 刷新状态</button>
            </div>
            {showExampleHelp && !motionCandidate && (
              <div className="empty-inline review-example-help" data-testid="review-example-help">
                审片台直接挂载项目根 `/src` 下的影片源文件；当前工作区没有含视频或 SEEK(t) 动画源的项目。
                可在顶栏项目选择器切换到具备动效素材的工程，或先回到成品画廊选择带视频的项目。
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  const stateLabel = embedReply ? `嵌入就绪 · ${embedReply}` : embedReady ? '嵌入就绪 · 主题同步' : '正在载入审片台…';
  return (
    <div className="page embed-page is-full" data-testid="review-view">
      <div className="embed-frame-full review-frame-full">
        <iframe
          ref={iframeRef}
          key={`${activeProject?.project_id || 'none'}_${reloadKey}`}
          className="embed-frame review-embed"
          src={iframeSrc}
          title="Artboard 动画审片台"
          referrerPolicy="origin"
          onLoad={() => setFrameLoaded(true)}
        />
        <div className="review-float-actions" role="toolbar" aria-label="审片台快捷操作" data-testid="review-float-actions">
          <span className="review-float-status" title={stateLabel} data-testid="review-embed-status">
            <span className={`status-dot ${embedReady ? 'ok' : 'warn'}`} />
          </span>
          <button
            type="button"
            className="float-icon-btn"
            onClick={() => { setEmbedReady(false); setReloadKey((k) => k + 1); }}
            title="刷新审片台"
            aria-label="刷新审片台"
            data-testid="review-refresh"
          >
            <RefreshCw size={15} />
          </button>
          <button
            type="button"
            className="float-icon-btn"
            onClick={openStandalone}
            title="独立窗口诊断"
            aria-label="独立窗口打开"
            data-testid="review-standalone"
          >
            <ExternalLink size={15} />
          </button>
        </div>
      </div>
    </div>
  );
};
