import React, { useEffect } from 'react';
import { Trash2, X } from 'lucide-react';

interface Props {
  title: string;
  targetName: string;
  targetSub?: string;
  description: string;
  confirmLabel?: string;
  busy?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export const ConfirmDialog: React.FC<Props> = ({
  title, targetName, targetSub, description, confirmLabel = '确认删除', busy = false, onCancel, onConfirm,
}) => {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !busy) onCancel();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [busy, onCancel]);

  return (
    <div
      className="confirm-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
      onClick={() => { if (!busy) onCancel(); }}
    >
      <div className="confirm-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="confirm-head">
          <div className="confirm-title-row">
            <span className="confirm-icon-danger" aria-hidden="true"><Trash2 size={18} /></span>
            <h2 id="confirm-dialog-title" className="confirm-title">{title}</h2>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-icon btn-xs"
            onClick={onCancel}
            disabled={busy}
            aria-label="关闭"
          >
            <X size={15} />
          </button>
        </div>
        <div className="confirm-body">
          <div className="confirm-target">
            <div className="confirm-target-name" title={targetName}>{targetName}</div>
            {targetSub && <div className="confirm-target-sub" title={targetSub}>{targetSub}</div>}
          </div>
          <p className="confirm-desc">{description}</p>
        </div>
        <div className="confirm-foot">
          <button type="button" className="btn btn-secondary btn-sm" onClick={onCancel} disabled={busy}>
            取消
          </button>
          <button type="button" className="btn btn-danger btn-sm" onClick={onConfirm} disabled={busy}>
            <Trash2 size={14} /> {busy ? '正在删除…' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};
