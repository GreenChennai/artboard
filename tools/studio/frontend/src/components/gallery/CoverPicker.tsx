import React, { useEffect, useMemo, useRef } from 'react';
import { X } from 'lucide-react';
import type { ProjectSummary } from '../../types';
import { fileSize } from '../../lib/gallery';

interface Props {
  project: ProjectSummary;
  onClose: () => void;
  onSetCover: (projectId: string, relPath: string) => Promise<void>;
}

export const CoverPicker: React.FC<Props> = ({ project, onClose, onSetCover }) => {
  const dialogRef = useRef<HTMLDivElement>(null);
  const candidates = useMemo(
    () => [...project.finals, ...project.assets].filter((f) => ['png', 'jpg', 'jpeg', 'webp', 'gif', 'svg'].includes(f.ext)),
    [project],
  );
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    dialogRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      opener?.focus?.();
    };
  }, [onClose]);

  return (
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div
        ref={dialogRef}
        className="modal-card cover-picker"
        role="dialog"
        aria-modal="true"
        aria-label="指定项目封面"
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head">
          <div>
            <h2 className="modal-title">指定封面 · {project.name}</h2>
            <p className="modal-sub">选择一张图片作为项目画廊封面，仅记录在 Studio 本地索引，不修改旧工程文件。</p>
          </div>
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose} aria-label="关闭">
            <X size={16} />
          </button>
        </div>
        {candidates.length === 0 ? (
          <div className="empty-inline">该项目暂无可选图片，请先导出成品或加入素材图。</div>
        ) : (
          <div className="cover-picker-grid">
            {candidates.map((file) => (
              <button
                key={file.rel_path}
                type="button"
                className="cover-picker-item"
                onClick={async () => {
                  await onSetCover(project.project_id, file.rel_path);
                  onClose();
                }}
              >
                <div className="cover-picker-thumb">
                  <img src={file.url} alt={file.name} loading="lazy" />
                </div>
                <span className="cover-picker-name" title={file.rel_path}>{file.name}</span>
                <span className="cover-picker-meta">{file.rel_path} · {fileSize(file.size_bytes)}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
