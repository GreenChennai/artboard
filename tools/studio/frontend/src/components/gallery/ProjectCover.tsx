import React, { useEffect, useState } from 'react';
import { Image as ImageIcon, Sparkles } from 'lucide-react';
import type { ProjectSummary } from '../../types';
import { coverBadge, thumbUrl } from '../../lib/gallery';

interface Props {
  project: ProjectSummary;
  onDesignateCover?: () => void;
  compact?: boolean;
}

export const ProjectCover: React.FC<Props> = ({ project, onDesignateCover, compact }) => {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [project.project_id, project.cover?.rel_path]);
  const cover = project.cover;
  const badge = coverBadge(project.cover_status || 'none');
  if (!cover) {
    return (
      <div className={`cover-placeholder ${compact ? 'compact' : ''}`} data-testid="cover-placeholder">
        <div className="cover-placeholder-art" aria-hidden="true">
          <span className="placeholder-orb orb-a" />
          <span className="placeholder-orb orb-b" />
          <ImageIcon size={22} />
        </div>
        <div className="cover-placeholder-copy">
          <strong>暂无可靠封面</strong>
          <span>请指定一张成品作为项目封面</span>
        </div>
        {onDesignateCover && (
          <button
            type="button"
            className="btn btn-secondary btn-xs cover-designate-btn"
            onClick={(e) => {
              e.stopPropagation();
              onDesignateCover();
            }}
          >
            指定封面
          </button>
        )}
      </div>
    );
  }
  const src = failed ? cover.url : thumbUrl(project, cover.rel_path, 560);
  return (
    <div className={`cover-frame ${compact ? 'compact' : ''}`}>
      <img
        src={src}
        alt={`${project.name} 封面`}
        loading="lazy"
        className="cover-image"
        onError={() => setFailed(true)}
        data-testid="project-cover-image"
      />
      <span className={`cover-badge tone-${badge.tone}`}>
        {badge.tone === 'ok' && <Sparkles size={11} />}
        {badge.text}
      </span>
      <span className="cover-count-badge">{project.final_count > 0 ? `${project.final_count} 成品` : '待出图'}</span>
    </div>
  );
};
