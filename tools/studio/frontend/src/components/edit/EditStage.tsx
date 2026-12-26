import React, { useEffect, useRef, useState } from 'react';
import type { EditController } from '../../lib/editController';
import type { MoveSession, SnapGuide } from '../../lib/editMove';
import type { EditTool } from './ToolStrip';
import { CanvasMeasure, CanvasRulers } from './CanvasGuides';

export interface TextEditorState {
  uid: string;
  node: Text;
  value: string;
  rect: { x: number; y: number; width: number; height: number };
}

interface Props {
  controller: EditController;
  tick: number;
  zoom: number;
  canvasW: number;
  canvasH: number;
  iframeRef: React.RefObject<HTMLIFrameElement>;
  iframeSrc: string;
  onIframeLoad: () => void;
  stageViewportRef: React.RefObject<HTMLDivElement>;
  textEditor: TextEditorState | null;
  onTextEditorChange: (value: string) => void;
  onCommitText: () => void;
  onCancelText: () => void;
  onRequestTextEdit: (uid: string) => void;
  tool: EditTool;
  spaceHeld: boolean;
  snapEnabled: boolean;
  pan: { x: number; y: number };
  onPanChange: (pan: { x: number; y: number }) => void;
  onZoomAt: (clientX: number, clientY: number, factor: number) => void;
  onZoomWheel: (clientX: number, clientY: number, deltaY: number) => void;
}

interface DragRef {
  session: MoveSession;
  startClientX: number;
  startClientY: number;
  moved: boolean;
}

interface PanRef {
  startClientX: number;
  startClientY: number;
  originX: number;
  originY: number;
}

export const EditStage: React.FC<Props> = ({
  controller, tick, zoom, canvasW, canvasH, iframeRef, iframeSrc, onIframeLoad,
  stageViewportRef, textEditor, onTextEditorChange, onCommitText, onCancelText, onRequestTextEdit,
  tool, spaceHeld, snapEnabled, pan, onPanChange, onZoomAt, onZoomWheel,
}) => {
  const canvasRef = useRef<HTMLDivElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<DragRef | null>(null);
  const panRef = useRef<PanRef | null>(null);
  const [hoverUid, setHoverUid] = useState<string | null>(null);
  const [guides, setGuides] = useState<SnapGuide[]>([]);
  const [panning, setPanning] = useState(false);
  const [altHeld, setAltHeld] = useState(false);
  const [overBoard, setOverBoard] = useState(false);
  useEffect(() => {
    const onAlt = (event: KeyboardEvent) => {
      if (event.key === 'Alt') setAltHeld(event.type === 'keydown');
    };
    const reset = () => setAltHeld(false);
    window.addEventListener('keydown', onAlt);
    window.addEventListener('keyup', onAlt);
    window.addEventListener('blur', reset);
    return () => {
      window.removeEventListener('keydown', onAlt);
      window.removeEventListener('keyup', onAlt);
      window.removeEventListener('blur', reset);
    };
  }, []);
  const [, setPreviewTick] = useState(0);
  const effectiveTool: EditTool = spaceHeld ? 'hand' : tool;

  useEffect(() => {
    const el = stageViewportRef.current;
    if (!el) return;
    const onWheel = (ev: WheelEvent) => {
      if (!ev.ctrlKey && !ev.metaKey) return;
      ev.preventDefault();
      onZoomWheel(ev.clientX, ev.clientY, ev.deltaY);
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [stageViewportRef, onZoomWheel]);

  const toIframePoint = (clientX: number, clientY: number) => {
    const rect = canvasRef.current?.getBoundingClientRect();
    if (!rect) return { x: 0, y: 0 };
    return { x: (clientX - rect.left) / zoom, y: (clientY - rect.top) / zoom };
  };

  const cursor = useRef<{ x: number; y: number } | null>(null);
  useEffect(() => {
    if (!cursor.current || !overBoard || panning || dragRef.current) return;
    if (effectiveTool !== 'select' && effectiveTool !== 'text') { setHoverUid(null); return; }
    const point = toIframePoint(cursor.current.x, cursor.current.y);
    setHoverUid(controller.findLayerAtPoint(point.x, point.y)?.uid ?? null);
  }, [zoom, pan, effectiveTool, controller, tick, overBoard, panning]);

  const beginPan = (e: React.PointerEvent<HTMLDivElement>) => {
    panRef.current = { startClientX: e.clientX, startClientY: e.clientY, originX: pan.x, originY: pan.y };
    setPanning(true);
    try { e.currentTarget.setPointerCapture(e.pointerId); } catch { /* ignore */ }
    e.preventDefault();
  };

  const onStagePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest('.edit-text-editor')) return;
    if (effectiveTool === 'hand' || e.button === 1) {
      beginPan(e);
    }
  };

  const onStagePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const pr = panRef.current;
    if (!pr) return;
    onPanChange({
      x: pr.originX + (e.clientX - pr.startClientX),
      y: pr.originY + (e.clientY - pr.startClientY),
    });
  };

  const onStagePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!panRef.current) return;
    panRef.current = null;
    setPanning(false);
    try { e.currentTarget.releasePointerCapture(e.pointerId); } catch { /* ignore */ }
  };

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest('.edit-text-editor')) return;
    e.currentTarget.focus({ preventScroll: true });
    if (effectiveTool === 'hand' || e.button === 1) {
      beginPan(e);
      e.stopPropagation();
      return;
    }
    if (effectiveTool === 'zoom') {
      onZoomAt(e.clientX, e.clientY, e.altKey ? 1 / 1.25 : 1.25);
      return;
    }
    const pt = toIframePoint(e.clientX, e.clientY);
    const hit = controller.findLayerAtPoint(pt.x, pt.y);
    if (!hit) {
      controller.select(null);
      return;
    }
    if (effectiveTool === 'text') {
      e.preventDefault();
      controller.select(hit.uid, false);
      onRequestTextEdit(hit.uid);
      return;
    }
    if (e.shiftKey) {
      controller.select(hit.uid, true);
      return;
    }
    if (!controller.selectedUids.includes(hit.uid)) controller.select(hit.uid, false);
    const session = controller.beginMove();
    if (!session) return;
    dragRef.current = { session, startClientX: e.clientX, startClientY: e.clientY, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
    e.preventDefault();
  };

  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    cursor.current = { x: e.clientX, y: e.clientY };
    setAltHeld(e.altKey);
    const pr = panRef.current;
    if (pr) {
      onPanChange({
        x: pr.originX + (e.clientX - pr.startClientX),
        y: pr.originY + (e.clientY - pr.startClientY),
      });
      return;
    }
    const drag = dragRef.current;
    if (drag) {
      const dxScreen = e.clientX - drag.startClientX;
      const dyScreen = e.clientY - drag.startClientY;
      if (Math.abs(dxScreen) > 0.5 || Math.abs(dyScreen) > 0.5) drag.moved = true;
      const threshold = 6 / zoom;
      const res = controller.previewMove(
        drag.session, dxScreen / zoom, dyScreen / zoom, snapEnabled && !e.altKey, threshold,
      );
      setGuides(res.guides);
      setPreviewTick((v) => v + 1);
      return;
    }
    if (effectiveTool === 'hand' || effectiveTool === 'zoom') {
      if (hoverUid) setHoverUid(null);
      return;
    }
    const pt = toIframePoint(e.clientX, e.clientY);
    const hit = controller.findLayerAtPoint(pt.x, pt.y);
    const next = hit ? hit.uid : null;
    if (next !== hoverUid) setHoverUid(next);
  };

  const finishPointer = (e: React.PointerEvent<HTMLDivElement>) => {
    if (panRef.current) {
      panRef.current = null;
      setPanning(false);
      try { e.currentTarget.releasePointerCapture(e.pointerId); } catch { /* ignore */ }
      return;
    }
    const drag = dragRef.current;
    if (!drag) return;
    dragRef.current = null;
    setGuides([]);
    try { e.currentTarget.releasePointerCapture(e.pointerId); } catch { /* ignore */ }
    if (drag.moved) {
      const changed = controller.commitMove(drag.session);
      if (!changed) controller.cancelMove(drag.session);
    } else {
      controller.cancelMove(drag.session);
    }
    setPreviewTick((v) => v + 1);
  };

  const onDoubleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest('.edit-text-editor')) return;
    if (effectiveTool === 'hand' || effectiveTool === 'zoom') return;
    const pt = toIframePoint(e.clientX, e.clientY);
    const hit = controller.findLayerAtPoint(pt.x, pt.y);
    if (hit) {
      controller.select(hit.uid, false);
      onRequestTextEdit(hit.uid);
    }
  };

  const selected = controller.selectedUids
    .map((uid) => controller.layerFor(uid))
    .filter((l): l is NonNullable<typeof l> => Boolean(l));
  const hovered = controller.hoverUid ?? hoverUid;
  const hoverLayer = hovered && !controller.selectedUids.includes(hovered) ? controller.layerFor(hovered) : null;
  const measure = altHeld && effectiveTool === 'select' && (overBoard || controller.hoverUid) &&
    !textEditor && !dragRef.current && selected.length === 1 && selected[0].visible && controller.inView(selected[0].uid)
    ? controller.getRect(selected[0].uid) : null;
  const target = measure && hoverLayer?.visible && controller.inView(hoverLayer.uid) ? controller.getRect(hoverLayer.uid) : null;
  const isBoard = target && target.x <= 0 && target.y <= 0 && target.x + target.width >= canvasW && target.y + target.height >= canvasH;
  const displayW = canvasW * zoom;
  const displayH = canvasH * zoom;
  const boxStyle = (uid: string) => {
    const r = controller.getRect(uid);
    if (!r) return null;
    return { left: r.x * zoom, top: r.y * zoom, width: Math.max(1, r.width * zoom), height: Math.max(1, r.height * zoom) };
  };
  const hoverBox = hoverLayer?.visible && controller.inView(hoverLayer.uid) && !isBoard ? boxStyle(hoverLayer.uid) : null;
  const stageClass = `edit-stage-viewport tool-${effectiveTool} ${spaceHeld ? 'is-space-pan' : ''} ${panning ? 'is-panning' : ''} ${altHeld ? 'is-alt' : ''}`;

  return (
    <div
      className={stageClass}
      ref={stageViewportRef}
      data-testid="edit-stage"
      data-tool={effectiveTool}
      onPointerDown={onStagePointerDown}
      onPointerMove={onStagePointerMove}
      onPointerUp={onStagePointerUp}
      onPointerCancel={onStagePointerUp}
      onAuxClick={(e) => { if (e.button === 1) e.preventDefault(); }}
    >
      <CanvasRulers viewport={stageViewportRef} zoom={zoom} pan={pan} width={canvasW} height={canvasH} />
      <div className="canvas-pan-layer" data-testid="canvas-pan-layer" style={{ transform: `translate(${pan.x}px, ${pan.y}px)` }}>
        <div
          ref={canvasRef}
          className="canvas-viewport"
          style={{ width: displayW, height: displayH }}
          data-testid="edit-canvas-viewport"
        >
          <iframe
            ref={iframeRef}
            className="canvas-iframe"
            src={iframeSrc}
            title="Artboard 轻编辑画布"
            onLoad={onIframeLoad}
            style={{ width: canvasW, height: canvasH, transform: `scale(${zoom})` }}
            scrolling="no"
          />
          <div
            ref={overlayRef}
            className="edit-overlay"
            data-testid="edit-overlay"
            tabIndex={0}
            aria-label="画布编辑覆盖层"
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={finishPointer}
            onPointerCancel={finishPointer}
            onPointerEnter={() => setOverBoard(true)}
            onPointerLeave={() => { setOverBoard(false); setHoverUid(null); }}
            onDoubleClick={onDoubleClick}
          >
            {hoverLayer && hoverBox && (
              <div className="hover-box" data-testid="hover-box" data-hover-uid={hoverLayer.uid} style={hoverBox}>
                <span className="hover-label">{hoverLayer.label}</span>
              </div>
            )}
            {selected.map((layer) => {
              if (!layer.visible || !controller.inView(layer.uid)) return null;
              const box = boxStyle(layer.uid);
              if (!box) return null;
              return (
                <div
                  key={layer.uid}
                  className={`selection-box ${layer.readonlyReason ? 'is-readonly' : ''}`}
                  style={box}
                  data-testid="selection-box"
                  data-selected-uid={layer.uid}
                  data-selected-ab-id={layer.abId || undefined}
                >
                  <span className="selection-label">
                    {layer.label}{layer.readonlyReason ? ' · 只读' : ''}
                  </span>
                </div>
              );
            })}
            {measure && <CanvasMeasure selected={measure} target={isBoard ? null : target} zoom={zoom} width={canvasW} height={canvasH} />}
            {guides.map((g, idx) => (
              <div
                key={`${g.axis}-${idx}`}
                className={`snap-guide ${g.axis === 'x' ? 'vertical' : 'horizontal'}`}
                style={g.axis === 'x' ? { left: g.pos * zoom } : { top: g.pos * zoom }}
              />
            ))}
            {textEditor && (
              <textarea
                className="edit-text-editor"
                autoFocus
                aria-label="编辑目标文本节点"
                data-testid="text-editor"
                value={textEditor.value}
                style={{
                  left: Math.max(0, Math.min(textEditor.rect.x * zoom, Math.max(0, displayW - 180))),
                  top: Math.max(0, Math.min(textEditor.rect.y * zoom, Math.max(0, displayH - 40))),
                  width: Math.max(140, textEditor.rect.width * zoom),
                  minHeight: Math.max(32, textEditor.rect.height * zoom),
                }}
                onChange={(e) => onTextEditorChange(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onCancelText(); }
                  else if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); onCommitText(); }
                }}
                onBlur={onCommitText}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
