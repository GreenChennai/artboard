import React, { useMemo } from 'react';
import { AlertTriangle, Columns2, RefreshCw, Save } from 'lucide-react';

export interface ConflictState {
  error: string;
  detail?: string;
  current_revision?: number;
  current_digest?: string;
  expected_digest?: string;
  localBaseRevision?: number | null;
  serverHtml?: string;
  draftHtml?: string;
}

interface Props {
  conflict: ConflictState;
  busy: boolean;
  onCompare: () => void;
  onReload: () => void;
  onForceSave: () => void;
}

function diffSummary(serverHtml: string, draftHtml: string): string[] {
  const a = serverHtml.split(/\r?\n/);
  const b = draftHtml.split(/\r?\n/);
  const out: string[] = [];
  const max = Math.max(a.length, b.length);
  for (let i = 0; i < max && out.length < 60; i += 1) {
    if ((a[i] || '') !== (b[i] || '')) {
      if (a[i] !== undefined) out.push(`- 服务端 L${i + 1}: ${a[i].slice(0, 220)}`);
      if (b[i] !== undefined) out.push(`+ 本地草稿 L${i + 1}: ${b[i].slice(0, 220)}`);
    }
  }
  return out.length ? out : ['文本行级对比未发现差异，可能仅空白/换行或二进制摘要不同。'];
}

export const ConflictBanner: React.FC<Props> = ({ conflict, busy, onCompare, onReload, onForceSave }) => {
  const diffLines = useMemo(
    () => (conflict.serverHtml !== undefined && conflict.draftHtml !== undefined
      ? diffSummary(conflict.serverHtml, conflict.draftHtml) : null),
    [conflict.serverHtml, conflict.draftHtml],
  );
  return (
    <div className="conflict-banner" role="alert" data-testid="conflict-banner">
      <div className="conflict-main">
        <AlertTriangle size={18} />
        <div className="conflict-copy">
          <strong>检测到同稿冲突：本地草稿已保留</strong>
          <span>
            本地基于 rev {conflict.localBaseRevision ?? '?'}，当前服务端 rev {conflict.current_revision ?? '?'} · {conflict.error}
            {conflict.detail ? ` — ${conflict.detail}` : ''}
          </span>
        </div>
        <div className="conflict-actions">
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={onCompare}>
            <Columns2 size={13} /> 对比差异
          </button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={onReload}>
            <RefreshCw size={13} /> 刷新重载
          </button>
          <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={onForceSave} data-testid="conflict-force-save">
            <Save size={13} /> 保留草稿另存
          </button>
        </div>
      </div>
      {diffLines && (
        <pre className="conflict-diff" aria-label="服务端与本地草稿差异">{diffLines.join('\n')}</pre>
      )}
    </div>
  );
};
