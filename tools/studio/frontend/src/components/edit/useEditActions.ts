import { useRef, useState } from 'react';
import { api, errorMessage, isConflict } from '../../api';
import type { Notify, StudioInfo } from '../../types';
import type { EditController } from '../../lib/editController';
import { serializeCleanDocument } from '../../lib/editSerialize';
import type { ConflictState } from './ConflictBanner';

interface Params {
  controller: EditController;
  info: StudioInfo | null;
  canvasW: number;
  canvasH: number;
  onRefreshInfo: () => Promise<void>;
  onToast: Notify;
  onReloadRequest: () => void;
}

interface Notice {
  text: string;
  tone: 'info' | 'warn' | 'danger';
}

function makeOpId(prefix = 'op') {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

export function useEditActions({ controller, info, canvasW, canvasH, onRefreshInfo, onToast, onReloadRequest }: Params) {
  const [saving, setSaving] = useState(false);
  const [serverUndoBusy, setServerUndoBusy] = useState(false);
  const [conflict, setConflict] = useState<ConflictState | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const savingRef = useRef(false);
  const infoRef = useRef(info);
  infoRef.current = info;
  const toastRef = useRef(onToast);
  toastRef.current = onToast;
  const refreshRef = useRef(onRefreshInfo);
  refreshRef.current = onRefreshInfo;

  const identityFromInfo = () => {
    const cur = infoRef.current;
    const pid = cur?.project_id || '';
    const entry = cur?.entry_html || '';
    if (!pid || !entry || cur?.revision == null || !cur?.source_digest) {
      throw new Error('缺少五元身份（project_id / entry_html / revision / source_digest），请刷新项目状态');
    }
    return { pid, entry, revision: cur.revision, digest: cur.source_digest };
  };

  const save = async (render = false, beforeSave?: () => void) => {
    if (savingRef.current) return;
    beforeSave?.();
    let opsResult;
    try {
      opsResult = controller.buildOps();
    } catch (err) {
      toastRef.current(errorMessage(err, '构建补丁失败'), 'danger');
      return;
    }
    if (!opsResult.ops.length) {
      toastRef.current('没有未保存的修改', 'info');
      return;
    }
    savingRef.current = true;
    setSaving(true);
    setNotice(null);
    try {
      const id = identityFromInfo();
      const payload: Record<string, unknown> = {
        project_id: id.pid,
        entry_html: id.entry,
        base_revision: id.revision,
        source_digest: id.digest,
        operation_id: makeOpId(),
        ops: opsResult.ops,
        summary: `Studio 轻编辑（${opsResult.mode === 'anchors' ? '锚点定点补丁' : '受控整稿补丁'}）`,
        render: render ? { width: canvasW, height: canvasH, scale: 2 } : false,
      };
      const res = await api.applyPatch(payload);
      controller.resetHistory();
      setConflict(null);
      const wasRenderFail = render && res.rendered === false;
      if (wasRenderFail) {
        const text = String(res.status_message || '源稿已保存，成品未更新');
        setNotice({ text: res.render_error ? `${text} · ${String(res.render_error)}` : text, tone: 'warn' });
        toastRef.current(text, 'warn');
      } else {
        setNotice(null);
        toastRef.current(`已保存 rev ${res.revision}`, 'success');
      }
      try {
        await refreshRef.current();
      } catch {
        // 保存成功但状态刷新失败时，下一次操作会重新读取状态。
      }
    } catch (err) {
      if (isConflict(err)) {
        const cur = infoRef.current;
        setConflict({
          error: err.message,
          detail: String(err.data.detail || err.data.hint || ''),
          current_revision: err.data.current_revision,
          current_digest: err.data.current_digest || err.data.current_source_digest,
          expected_digest: err.data.expected_digest,
          localBaseRevision: cur?.revision ?? null,
        });
        toastRef.current('检测到同稿冲突，本地草稿已保留', 'warn');
      } else {
        toastRef.current(errorMessage(err, '保存失败，草稿已保留'), 'danger');
      }
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  };

  const compareConflict = async () => {
    if (!conflict) return;
    try {
      const infoCur = infoRef.current;
      const url = infoCur?.index_url || '/project/src/index.html';
      const resp = await fetch(url, { cache: 'no-store' });
      const serverHtml = await resp.text();
      const draftHtml = controller.doc ? serializeCleanDocument(controller.doc, controller.registry.dynamic) : '';
      setConflict({ ...conflict, serverHtml, draftHtml });
    } catch (err) {
      toastRef.current(errorMessage(err, '读取服务端版本失败'), 'danger');
    }
  };

  const reloadAfterConflict = () => {
    if (savingRef.current) return;
    controller.resetHistory();
    setConflict(null);
    setNotice(null);
    onReloadRequest();
    refreshRef.current().catch(() => {});
    toastRef.current('已重新载入服务端修订，本地草稿已放弃', 'info');
  };

  const forceSaveConflict = async () => {
    if (savingRef.current || !controller.doc) return;
    savingRef.current = true;
    setSaving(true);
    try {
      const cur = infoRef.current;
      const pid = cur?.project_id || '';
      const entry = cur?.entry_html || 'src/index.html';
      if (!pid) throw new Error('缺少 project_id，无法另存');
      const status = await api.getPatchStatus(pid, entry);
      const html = serializeCleanDocument(controller.doc, controller.registry.dynamic);
      const res = await api.applyPatch({
        project_id: pid,
        entry_html: status.entry_html || entry,
        base_revision: status.revision,
        source_digest: status.source_digest,
        operation_id: makeOpId('force'),
        ops: [{ op: 'write_html', html }],
        summary: 'Studio 冲突保护：保留本地草稿并另存',
        render: false,
      });
      controller.resetHistory();
      setConflict(null);
      setNotice(null);
      toastRef.current(`已保留草稿并另存为 rev ${res.revision}`, 'success');
      try { await refreshRef.current(); } catch { /* ignore */ }
    } catch (err) {
      if (isConflict(err)) {
        setConflict((prev) => prev ? {
          ...prev, error: err.message,
          current_revision: err.data.current_revision,
          current_digest: err.data.current_digest || err.data.current_source_digest,
        } : prev);
        toastRef.current('另存时再次发生冲突，草稿仍完整保留', 'warn');
      } else {
        toastRef.current(errorMessage(err, '另存失败，草稿仍保留'), 'danger');
      }
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  };

  const serverUndo = async () => {
    if (serverUndoBusy) return;
    setServerUndoBusy(true);
    try {
      const id = identityFromInfo();
      const res = await api.undoPatch({
        project_id: id.pid,
        entry_html: id.entry,
        base_revision: id.revision,
        source_digest: id.digest,
        operation_id: makeOpId('undo'),
        steps: 1,
      });
      controller.resetHistory();
      setConflict(null);
      setNotice(null);
      toastRef.current(res.status_message ? String(res.status_message) : `已撤销并保存为新修订 ${res.revision}`, 'success');
      onReloadRequest();
      try { await refreshRef.current(); } catch { /* ignore */ }
    } catch (err) {
      if (isConflict(err)) {
        const cur = infoRef.current;
        setConflict({
          error: err.message,
          detail: String(err.data.detail || ''),
          current_revision: err.data.current_revision,
          current_digest: err.data.current_digest || err.data.current_source_digest,
          localBaseRevision: cur?.revision ?? null,
        });
      } else {
        toastRef.current(errorMessage(err, '撤销失败'), 'danger');
      }
    } finally {
      setServerUndoBusy(false);
    }
  };

  return {
    saving, serverUndoBusy, conflict, notice, setNotice,
    save, compareConflict, reloadAfterConflict, forceSaveConflict, serverUndo,
  };
}
