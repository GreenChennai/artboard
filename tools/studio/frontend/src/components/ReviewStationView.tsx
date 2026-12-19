import React, { useEffect, useRef, useState } from 'react';
import { ProjectSummary, ReviewStatus, ThemeMode } from '../types';

interface Props {
  theme: ThemeMode;
  projects: ProjectSummary[];
  activeRoot: string;
  onSelectProject: (proj: ProjectSummary) => Promise<void>;
  onToast: (msg: string) => void;
}

export const ReviewStationView: React.FC<Props> = ({
  theme,
  projects,
  activeRoot,
  onSelectProject,
  onToast,
}) => {
  const [status, setStatus] = useState<ReviewStatus | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const iframeRef = useRef<HTMLIFrameElement>(null);

  const loadStatus = async () => {
    try {
      const res = await fetch('/api/review/status', { cache: 'no-store' });
      const data = await res.json();
      if (data.ok) setStatus(data);
    } catch {
      onToast('无法获取动画审片台服务状态');
    }
  };

  useEffect(() => {
    loadStatus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeRoot]);

  useEffect(() => {
    iframeRef.current?.contentWindow?.postMessage({ type: 'studio:setTheme', theme }, '*');
  }, [theme]);

  const handleProjectSwitch = async (rootPath: string) => {
    const target = projects.find((p) => p.root_path === rootPath);
    if (!target) return;
    await onSelectProject(target);
    await loadStatus();
    setReloadKey((k) => k + 1);
  };

  const stationBaseUrl = status?.review_station_url || '';
  const iframeSrc = stationBaseUrl
    ? `${stationBaseUrl}?embed=1&theme=${theme}&_k=${reloadKey}`
    : '';

  return (
    <div className="review-shell">
      <div className="review-topbar">
        <div className="review-topbar-left">
          <span className="review-badge">原生审片台</span>
          <select
            className="select-input"
            value={activeRoot}
            onChange={(e) => handleProjectSwitch(e.target.value)}
            title="切换审片项目"
          >
            {projects.map((p) => (
              <option key={p.root_path} value={p.root_path}>
                {p.name}
                {p.video_count > 0 ? ` (${p.video_count} 视频)` : p.has_index_html ? ' (HTML 动效)' : ''}
              </option>
            ))}
          </select>
          <span className="review-meta-chip">
            视频 {status?.videos.length ?? 0} · 字幕 {status?.subtitles.length ?? 0} · 意见 {status?.notes_count ?? 0}
          </span>
        </div>

        <div className="review-topbar-right">
          <button
            className="btn btn-sm"
            onClick={() => {
              loadStatus();
              setReloadKey((k) => k + 1);
            }}
          >
            刷新审片台
          </button>
          {stationBaseUrl && (
            <button
              className="btn btn-sm"
              onClick={() => window.open(`${stationBaseUrl}?theme=${theme}`, '_blank', 'noopener,noreferrer')}
            >
              独立窗口打开
            </button>
          )}
        </div>
      </div>

      {iframeSrc ? (
        <div className="review-embed-stage">
          <iframe
            ref={iframeRef}
            key={reloadKey}
            className="review-embed-frame"
            src={iframeSrc}
            title="Artboard 动画审片台"
            onLoad={() => {
              iframeRef.current?.contentWindow?.postMessage({ type: 'studio:setTheme', theme }, '*');
            }}
          />
        </div>
      ) : (
        <div className="empty-card">
          <h3>审片台服务未就绪</h3>
          <p>请确认 tools/review-station/review_server.py 存在并重试刷新。</p>
          <button className="btn btn-primary" onClick={loadStatus}>
            重新检测
          </button>
        </div>
      )}
    </div>
  );
};
