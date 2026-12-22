import React, { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react';
import { Layers, X } from 'lucide-react';
import type { Notify, StudioInfo } from '../types';
import { EditController } from '../lib/editController';
import type { LayerInfo } from '../lib/layers';
import { clamp } from '../lib/transform';
import { EditStage, type TextEditorState } from './edit/EditStage';
import { LayerPanel } from './edit/LayerPanel';
import { InspectorPanel } from './edit/InspectorPanel';
import { ConflictBanner } from './edit/ConflictBanner';
import { ToolStrip, type EditTool } from './edit/ToolStrip';
import { OptionsBar } from './edit/OptionsBar';
import { useEditActions } from './edit/useEditActions';
import { useEditHotkeys } from './edit/useEditHotkeys';

export interface MicroEditHandle {
  save: (render?: boolean) => Promise<void>;
}

interface Props {
  info: StudioInfo | null;
  onRefreshInfo: () => Promise<void>;
  onToast: Notify;
  onActiveWorkChange: (name: string) => void;
  onSaveStatusChange: (dirty: boolean, status: string) => void;
}

type MobilePanel = 'none' | 'layers' | 'inspector';

export const MicroEditView = forwardRef<MicroEditHandle, Props>(({
  info, onRefreshInfo, onToast, onActiveWorkChange, onSaveStatusChange,
}, ref) => {
  const [tick, setTick] = useState(0);
  const toastRef = useRef(onToast);
  toastRef.current = onToast;
  const controllerRef = useRef<EditController | null>(null);
  if (!controllerRef.current) {
    controllerRef.current = new EditController({
      onChange: () => setTick((v) => v + 1),
      onToast: (message, tone) => toastRef.current(message, tone),
    });
  }
  const ctrl = controllerRef.current;
  const [zoom, setZoom] = useState(0.55);
  const [autoFit, setAutoFit] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  const [mobilePanel, setMobilePanel] = useState<MobilePanel>('none');
  const [textEditor, setTextEditorStateRaw] = useState<TextEditorState | null>(null);
  const [tool, setTool] = useState<EditTool>('select');
  const [spaceHeld, setSpaceHeld] = useState(false);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [cleanMode, setCleanMode] = useState(false);
  const [dockRatio, setDockRatio] = useState(0.46);
  const textEditorRef = useRef<TextEditorState | null>(null);
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const stageViewportRef = useRef<HTMLDivElement>(null);
  const dockRef = useRef<HTMLDivElement>(null);
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;
  const panStateRef = useRef(pan);
  panStateRef.current = pan;

  const canvasW = info?.canvas?.width || 1080;
  const canvasH = info?.canvas?.height || 1440;

  const setTextEditorState = (next: TextEditorState | null) => {
    textEditorRef.current = next;
    setTextEditorStateRaw(next);
  };

  const actions = useEditActions({
    controller: ctrl, info, canvasW, canvasH, onRefreshInfo, onToast,
    onReloadRequest: () => {
      setTextEditorState(null);
      setReloadKey((v) => v + 1);
    },
  });

  const commitTextNow = () => {
    const ed = textEditorRef.current;
    if (!ed) return;
    setTextEditorState(null);
    ctrl.commitText(ed.uid, ed.node, ed.value);
  };
  const cancelText = () => setTextEditorState(null);

  const saveRef = useRef<(render?: boolean) => Promise<void>>(async () => {});
  saveRef.current = async (render = false) => {
    await actions.save(render, commitTextNow);
  };
  useImperativeHandle(ref, () => ({ save: (render = false) => saveRef.current(render) }), []);

  const computeFit = useCallback(() => {
    const el = stageViewportRef.current;
    if (!el) return;
    const availW = Math.max(260, el.clientWidth - 64);
    const availH = Math.max(240, el.clientHeight - 64);
    const next = clamp(Math.min(availW / canvasW, availH / canvasH, 1), 0.15, 1.5);
    setZoom(Math.round(next * 100) / 100);
  }, [canvasW, canvasH]);

  useEffect(() => {
    if (!autoFit) return;
    setPan({ x: 0, y: 0 });
    computeFit();
    const el = stageViewportRef.current;
    const ro = new ResizeObserver(computeFit);
    if (el) ro.observe(el);
    window.addEventListener('resize', computeFit);
    return () => {
      ro.disconnect();
      window.removeEventListener('resize', computeFit);
    };
  }, [autoFit, computeFit]);

  useEffect(() => () => { ctrl.detach(); }, [ctrl]);
  useEffect(() => { onActiveWorkChange(info?.entry_html || '画布源稿'); }, [info?.project_id, info?.entry_html, onActiveWorkChange]);

  useEffect(() => {
    const dirty = ctrl.dirty();
    const status = actions.conflict ? '冲突待处理' : actions.saving ? '保存中…' : dirty
      ? `未保存 · ${ctrl.undoStack.length} 步`
      : info?.revision != null ? '已保存' : '状态未知';
    onSaveStatusChange(dirty, status);
  }, [tick, actions.conflict, actions.saving, info?.revision, onSaveStatusChange, ctrl]);

  const zoomFit = useCallback(() => { setAutoFit(true); setPan({ x: 0, y: 0 }); computeFit(); }, [computeFit]);
  const zoomActual = useCallback(() => { setAutoFit(false); setPan({ x: 0, y: 0 }); setZoom(1); }, []);
  const zoomStep = useCallback((dir: 1 | -1) => {
    setAutoFit(false);
    setZoom((z) => clamp(Math.round(z * (dir > 0 ? 1.2 : 1 / 1.2) * 100) / 100, 0.15, 3));
  }, []);
  const zoomSet = useCallback((value: number) => {
    setAutoFit(false); setPan({ x: 0, y: 0 });
    setZoom(clamp(Math.round(value * 100) / 100, 0.15, 3));
  }, []);
  const zoomAt = useCallback((clientX: number, clientY: number, factor: number) => {
    const vp = stageViewportRef.current;
    if (!vp) return;
    const rect = vp.getBoundingClientRect();
    const curZoom = zoomRef.current;
    const curPan = panStateRef.current;
    const nextZoom = clamp(Math.round(curZoom * factor * 100) / 100, 0.15, 3);
    if (nextZoom === curZoom) return;
    const cx = clientX - rect.left - rect.width / 2;
    const cy = clientY - rect.top - rect.height / 2;
    const ratio = nextZoom / curZoom;
    setAutoFit(false);
    setZoom(nextZoom);
    setPan({ x: cx - (cx - curPan.x) * ratio, y: cy - (cy - curPan.y) * ratio });
  }, []);
  const zoomWheel = useCallback((clientX: number, clientY: number, deltaY: number) => {
    zoomAt(clientX, clientY, deltaY < 0 ? 1.12 : 1 / 1.12);
  }, [zoomAt]);

  const handleSave = useCallback(() => { saveRef.current(false).catch(() => {}); }, []);
  const handleSaveRender = useCallback(() => { saveRef.current(true).catch(() => {}); }, []);

  useEditHotkeys({
    controller: ctrl,
    spaceHeld,
    setSpaceHeld,
    setTool,
    mobilePanel,
    setMobilePanel,
    isTextEditing: () => Boolean(textEditorRef.current),
    onToggleClean: () => setCleanMode((v) => !v),
    onSave: handleSave,
    onZoomFit: zoomFit,
    onZoomActual: zoomActual,
    onZoomStep: zoomStep,
    toast: (message, tone) => toastRef.current(message, tone),
  });
  const layers: LayerInfo[] = ctrl.layers;
  const selectedUids = ctrl.selectedUids;
  const selectedLayers = selectedUids
    .map((uid) => ctrl.layerFor(uid))
    .filter((l): l is LayerInfo => Boolean(l));
  const primary = selectedLayers[0] || null;
  const primaryRect = tick >= 0 && primary && selectedLayers.length === 1 ? ctrl.getRect(primary.uid) : null;

  const handleIframeLoad = () => {
    const doc = iframeRef.current?.contentDocument;
    const win = iframeRef.current?.contentWindow;
    if (!doc || !win) {
      onToast('无法访问画布文档，请检查同源服务状态', 'danger');
      return;
    }
    setTextEditorState(null);
    ctrl.attach(doc, win);
    setTick((v) => v + 1);
  };

  const startTextEdit = (uid: string) => {
    const found = ctrl.getTextInfo(uid);
    if (found) {
      ctrl.select(uid, false);
      setTextEditorState({ uid, node: found.node, value: found.value, rect: found.rect });
    }
  };

  const handleMoveTo = (field: 'x' | 'y', value: number) => {
    if (!primary) return;
    const r = ctrl.getRect(primary.uid);
    if (!r) return;
    if (field === 'x') ctrl.moveSelectionTo(primary.uid, value, r.y);
    else ctrl.moveSelectionTo(primary.uid, r.x, value);
  };

  const handleSize = (field: 'w' | 'h', value: number) => {
    if (!primary) return;
    ctrl.setBoxProp(primary.uid, field === 'w' ? 'width' : 'height', value);
  };

  const startDockDrag = (e: React.PointerEvent<HTMLDivElement>) => {
    const dock = dockRef.current;
    if (!dock) return;
    e.preventDefault();
    const rect = dock.getBoundingClientRect();
    const startY = e.clientY;
    const startRatio = dockRatio;
    const onMove = (ev: PointerEvent) => {
      setDockRatio(clamp(startRatio + (ev.clientY - startY) / Math.max(1, rect.height), 0.22, 0.72));
    };
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  if (!info?.has_index_html || !info.index_url) {
    return (
      <div className="page edit-page is-empty" data-testid="edit-view">
        <div className="state-panel">
          <div className="state-icon"><Layers size={24} /></div>
          <h2>当前项目没有可编辑的 HTML 源稿</h2>
          <p>请使用顶栏项目选择器切换到包含 src/index.html 的项目，或返回成品画廊。</p>
        </div>
      </div>
    );
  }

  const iframeSrc = `${info.index_url}?_k=${reloadKey}&p=${encodeURIComponent(info.project_id || info.root)}`;
  const dirty = ctrl.dirty();

  return (
    <div className="page edit-page" data-testid="edit-view">
      <div className="edit-workspace">
        <div
          className={`edit-body ${cleanMode ? 'is-clean' : ''} mobile-panel-${mobilePanel}`}
          data-dirty={dirty ? 'true' : 'false'}
          data-clean={cleanMode ? 'true' : 'false'}
          data-active-tool={spaceHeld ? 'hand' : tool}
        >
          {mobilePanel !== 'none' && (
            <button type="button" className="drawer-backdrop narrow-only" aria-label="关闭面板" onClick={() => setMobilePanel('none')} />
          )}
          <ToolStrip
            tool={tool}
            spaceHeld={spaceHeld}
            snapEnabled={ctrl.snapEnabled}
            showFullDom={ctrl.showFullDom}
            onTool={(next) => setTool(next)}
            onToggleSnap={() => { ctrl.snapEnabled = !ctrl.snapEnabled; setTick((v) => v + 1); }}
            onToggleFullDom={() => ctrl.setShowFullDom(!ctrl.showFullDom)}
            onResetView={zoomFit}
          />
          <div className="edit-center" data-testid="edit-center">
            <OptionsBar
              selectedLayer={primary}
              selectedCount={selectedLayers.length}
              rect={primaryRect}
              zoom={zoom}
              autoFit={autoFit}
              canUndo={ctrl.canUndo()}
              canRedo={ctrl.canRedo()}
              saving={actions.saving}
              cleanMode={cleanMode}
              mobilePanel={mobilePanel}
              onMoveTo={handleMoveTo}
              onSize={handleSize}
              onZoomFit={zoomFit}
              onZoomActual={zoomActual}
              onZoomStep={zoomStep}
              onZoomSet={zoomSet}
              onUndo={() => ctrl.stepUndo()}
              onRedo={() => ctrl.stepRedo()}
              onSave={handleSave}
              onSaveRender={handleSaveRender}
              onToggleClean={() => setCleanMode((v) => !v)}
              onOpenDrawer={(panel) => setMobilePanel((cur) => (cur === panel ? 'none' : panel))}
            />
            {actions.conflict && (
              <ConflictBanner
                conflict={actions.conflict}
                busy={actions.saving}
                onCompare={actions.compareConflict}
                onReload={actions.reloadAfterConflict}
                onForceSave={actions.forceSaveConflict}
              />
            )}
            {actions.notice && (
              <div className="edit-notice-slot">
                <div className={`notice-banner tone-${actions.notice.tone}`} role="status" data-testid="edit-notice">
                  <span>{actions.notice.text}</span>
                  <button type="button" className="btn btn-ghost btn-icon btn-xs" aria-label="关闭提示" onClick={() => actions.setNotice(null)}>
                    <X size={15} />
                  </button>
                </div>
              </div>
            )}
            {info.revision_error && (
              <div className="edit-notice-slot">
                <div className="notice-banner tone-danger" role="alert">状态读取失败：{info.revision_error}</div>
              </div>
            )}
            <EditStage
              controller={ctrl}
              tick={tick}
              zoom={zoom}
              canvasW={canvasW}
              canvasH={canvasH}
              iframeRef={iframeRef}
              iframeSrc={iframeSrc}
              onIframeLoad={handleIframeLoad}
              stageViewportRef={stageViewportRef}
              textEditor={textEditor}
              onTextEditorChange={(value) => {
                const cur = textEditorRef.current;
                if (cur) setTextEditorState({ ...cur, value });
              }}
              onCommitText={commitTextNow}
              onCancelText={cancelText}
              onRequestTextEdit={startTextEdit}
              tool={tool}
              spaceHeld={spaceHeld}
              snapEnabled={ctrl.snapEnabled}
              pan={pan}
              onPanChange={setPan}
              onZoomAt={zoomAt}
              onZoomWheel={zoomWheel}
            />
          </div>
          <div
            className="edit-dock"
            ref={dockRef}
            style={{ '--dock-top': `${Math.round(dockRatio * 100)}%` } as React.CSSProperties}
            data-testid="edit-dock"
          >
            <InspectorPanel
              selectedLayers={selectedLayers}
              formatTransform={(uid) => ctrl.formatTransformSummary(ctrl.elementFor(uid))}
              getRect={(uid) => ctrl.getRect(uid)}
              onStartTextEdit={startTextEdit}
              onReorder={(uid, dir) => ctrl.reorder(uid, dir)}
              onToggleVisible={(uid, visible) => ctrl.setVisibility(uid, visible)}
              onToggleLocked={(uid, locked) => ctrl.setLocked(uid, locked)}
              onMoveTo={handleMoveTo}
              onSize={handleSize}
              onServerUndo={actions.serverUndo}
              serverUndoBusy={actions.serverUndoBusy}
            />
            <div className="dock-resizer" data-testid="dock-resizer" title="拖拽调整属性 / 图层面板高度" onPointerDown={startDockDrag} />
            <LayerPanel
              key={iframeSrc}
              controller={ctrl}
              layers={layers}
              selectedUids={selectedUids}
              showFullDom={ctrl.showFullDom}
              onToggleFullDom={(v) => ctrl.setShowFullDom(v)}
              onSelect={(uid, additive) => ctrl.select(uid, additive)}
              onReorder={(uid, dir) => ctrl.reorder(uid, dir)}
              onToggleVisible={(uid, visible) => ctrl.setVisibility(uid, visible)}
              onToggleLocked={(uid, locked) => ctrl.setLocked(uid, locked)}
            />
          </div>
        </div>
      </div>
    </div>
  );
});
MicroEditView.displayName = 'MicroEditView';
