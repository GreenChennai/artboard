import React from 'react';
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';
import type { ToastMessage } from '../../types';

interface Props {
  toasts: ToastMessage[];
  onDismiss: (id: number) => void;
}

export const ToastHost: React.FC<Props> = ({ toasts, onDismiss }) => {
  if (!toasts.length) return null;
  return (
    <div className="toast-stack" aria-live="polite" aria-label="操作通知">
      {toasts.map((t) => {
        const tone = t.tone || 'info';
        const Icon = tone === 'success' ? CheckCircle2 : tone === 'danger' ? XCircle : tone === 'warn' ? AlertTriangle : Info;
        return (
          <div key={t.id} className={`toast-item tone-${tone}`} role={tone === 'danger' ? 'alert' : 'status'} data-testid="toast" data-toast-tone={tone}>
            <Icon size={15} />
            <span className="toast-message">{t.message}</span>
            {t.actionLabel && t.onAction && (
              <button type="button" className="toast-action" onClick={() => { void t.onAction?.(); onDismiss(t.id); }}>
                {t.actionLabel}
              </button>
            )}
            <button type="button" className="toast-close" aria-label="关闭通知" onClick={() => onDismiss(t.id)}>
              <X size={13} />
            </button>
          </div>
        );
      })}
    </div>
  );
};
