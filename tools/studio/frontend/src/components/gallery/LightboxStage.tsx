import React, { useCallback, useEffect, useRef, useState } from 'react';
import { MapPin, Move, Square } from 'lucide-react';
import type { VisualAnnotation } from '../../types';
import { getAnnotationShape } from '../../lib/annotations';
import { clamp } from '../../lib/transform';
import type { AnnDraft, AnnTool } from './lightboxTypes';

interface Props {
  file: { url: string; name: string; rel_path: string };
  zoomMode: 'fit' | 'actual';
  tool: AnnTool;
  annotations?: VisualAnnotation[];
  activeAnnId?: string | null;
  draft?: AnnDraft;
  onDraftChange?: (draft: AnnDraft) => void;
  onMarkerClick?: (id: string) => void;
  markerRef?: (id: string, el: HTMLButtonElement | null) => void;
  scrollRef?: React.RefObject<HTMLDivElement>;
  onScroll?: (source: HTMLDivElement) => void;
  onNaturalSize?: (w: number, h: number) => void;
  stageLabel?: string;
}

interface DragState {
  startX: number;
  startY: number;
  kind: 'box' | 'move';
}

function normPoint(overlay: HTMLElement, clientX: number, clientY: number) {
  const r = overlay.getBoundingClientRect();
  return {
    x: clamp((clientX - r.left) / Math.max(1, r.width), 0, 1),
    y: clamp((clientY - r.top) / Math.max(1, r.height), 0, 1),
  };
}

export const LightboxStage: React.FC<Props> = ({
  file, zoomMode, tool, annotations = [], activeAnnId, draft, onDraftChange, onMarkerClick,
  markerRef, scrollRef, onScroll, onNaturalSize, stageLabel,
}) => {
  const localScrollRef = useRef<HTMLDivElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<DragState | null>(null);
  const [natural, setNatural] = useState({ w: 0, h: 0 });
  const [viewport, setViewport] = useState({ w: 0, h: 0 });
  const activeScroll = scrollRef || localScrollRef;

  useEffect(() => {
    setNatural({ w: 0, h: 0 });
  }, [file.rel_path]);

  useEffect(() => {
    const el = activeScroll.current;
    if (!el) return;
    const update = () => setViewport({ w: el.clientWidth, h: el.clientHeight });
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, [activeScroll]);

  const display =
    natural.w > 0 && natural.h > 0
      ? zoomMode === 'actual'
        ? { w: natural.w, h: natural.h }
        : (() => {
            const availW = Math.max(80, viewport.w - 40);
            const availH = Math.max(80, viewport.h - 40);
            const s = Math.min(availW / natural.w, availH / natural.h, 1);
            return { w: Math.max(1, Math.round(natural.w * s)), h: Math.max(1, Math.round(natural.h * s)) };
          })()
      : { w: 0, h: 0 };

  const onImgLoad = useCallback((e: React.SyntheticEvent<HTMLImageElement>) => {
    const img = e.currentTarget;
    const w = img.naturalWidth || 1;
    const h = img.naturalHeight || 1;
    setNatural({ w, h });
    onNaturalSize?.(w, h);
  }, [onNaturalSize]);

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (tool === 'off' || !overlayRef.current) return;
    if ((e.target as HTMLElement).closest('.ann-marker')) return;
    e.preventDefault();
    const p = normPoint(overlayRef.current, e.clientX, e.clientY);
    if (tool === 'pin') {
      onDraftChange?.({ kind: 'pin', pin: p });
      return;
    }
    dragRef.current = { startX: p.x, startY: p.y, kind: tool };
    e.currentTarget.setPointerCapture(e.pointerId);
    if (tool === 'box') {
      onDraftChange?.({ kind: 'box', box: { x: p.x, y: p.y, w: 0, h: 0 } });
    } else if (tool === 'move') {
      onDraftChange?.({ kind: 'move', move: { fromX: p.x, fromY: p.y, toX: p.x, toY: p.y } });
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (!drag || !overlayRef.current) return;
    const p = normPoint(overlayRef.current, e.clientX, e.clientY);
    if (drag.kind === 'box') {
      onDraftChange?.({
        kind: 'box',
        box: {
          x: Math.min(drag.startX, p.x),
          y: Math.min(drag.startY, p.y),
          w: Math.abs(p.x - drag.startX),
          h: Math.abs(p.y - drag.startY),
        },
      });
    } else {
      onDraftChange?.({ kind: 'move', move: { fromX: drag.startX, fromY: drag.startY, toX: p.x, toY: p.y } });
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    dragRef.current = null;
    if (!drag || !overlayRef.current) return;
    const p = normPoint(overlayRef.current, e.clientX, e.clientY);
    const dist = Math.hypot(p.x - drag.startX, p.y - drag.startY);
    if (drag.kind === 'box' && dist < 0.008) onDraftChange?.(null);
    if (drag.kind === 'move' && dist < 0.012) onDraftChange?.(null);
  };

  const shapeDraft = draft?.kind === 'pin' ? draft.pin : null;
  const boxDraft = draft?.kind === 'box' ? draft.box : null;
  const moveDraft = draft?.kind === 'move' ? draft.move : null;
  const markerAnnotations = annotations;

  return (
    <div
      ref={activeScroll}
      className={`lb-scroll ${zoomMode === 'actual' ? 'is-actual' : 'is-fit'}`}
      onScroll={(e) => onScroll?.(e.currentTarget)}
      data-testid={stageLabel ? `lightbox-stage-${stageLabel}` : 'lightbox-stage'}
    >
      <div className="lb-scroll-inner">
        <div
          className="lb-image-wrap"
          style={{ width: display.w || 240, height: display.h || 160 }}
          data-testid="lightbox-image-wrap"
        >
          <img
            src={file.url}
            alt={file.name}
            className="lb-image"
            draggable={false}
            onLoad={onImgLoad}
            style={{ visibility: natural.w > 0 ? 'visible' : 'hidden' }}
          />
          {natural.w === 0 && <div className="lb-loading">加载图像…</div>}
          {natural.w > 0 && display.w > 0 && (
            <div
              ref={overlayRef}
              className={`lb-overlay tool-${tool}`}
              style={{ pointerEvents: tool === 'off' ? 'none' : 'auto' }}
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
            >
              {markerAnnotations.map((a, idx) => {
                const shape = getAnnotationShape(a);
                const active = a.id === activeAnnId;
                const cls = `ann-marker ann-${a.kind} status-${a.status} ${active ? 'active' : ''}`;
                if (shape.pin) {
                  return (
                    <button
                      key={a.id}
                      type="button"
                      ref={(el) => markerRef?.(a.id, el)}
                      className={cls}
                      style={{ left: `${shape.pin.x * 100}%`, top: `${shape.pin.y * 100}%` }}
                      onClick={(e) => { e.stopPropagation(); onMarkerClick?.(a.id); }}
                      title={a.note || a.text || `批注 ${idx + 1}`}
                    >
                      {idx + 1}
                    </button>
                  );
                }
                if (shape.box) {
                  return (
                    <button
                      key={a.id}
                      type="button"
                      ref={(el) => markerRef?.(a.id, el)}
                      className={cls}
                      style={{
                        left: `${shape.box.x * 100}%`, top: `${shape.box.y * 100}%`,
                        width: `${shape.box.w * 100}%`, height: `${shape.box.h * 100}%`,
                      }}
                      onClick={(e) => { e.stopPropagation(); onMarkerClick?.(a.id); }}
                      title={a.note || a.text || `批注 ${idx + 1}`}
                    >
                      <span className="ann-marker-tag">{idx + 1}</span>
                    </button>
                  );
                }
                if (shape.move) {
                  const m = shape.move;
                  return (
                    <React.Fragment key={a.id}>
                      <svg className={`ann-move-line ${active ? 'active' : ''} status-${a.status}`} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                        <line x1={m.fromX * 100} y1={m.fromY * 100} x2={m.toX * 100} y2={m.toY * 100} vectorEffect="non-scaling-stroke" />
                      </svg>
                      <button
                        type="button"
                        ref={(el) => markerRef?.(a.id, el)}
                        className={`${cls} ann-move-from`}
                        style={{ left: `${m.fromX * 100}%`, top: `${m.fromY * 100}%` }}
                        onClick={(e) => { e.stopPropagation(); onMarkerClick?.(a.id); }}
                        title={a.note || a.text || `位移批注 ${idx + 1}`}
                      >
                        <Move size={12} />
                      </button>
                      <button
                        type="button"
                        className={`${cls} ann-move-to`}
                        style={{ left: `${m.toX * 100}%`, top: `${m.toY * 100}%` }}
                        onClick={(e) => { e.stopPropagation(); onMarkerClick?.(a.id); }}
                        aria-label={`定位位移批注 ${idx + 1}`}
                      />
                    </React.Fragment>
                  );
                }
                return null;
              })}
              {shapeDraft && (
                <span className="ann-marker draft ann-pin" style={{ left: `${shapeDraft.x * 100}%`, top: `${shapeDraft.y * 100}%` }}>
                  <MapPin size={13} />
                </span>
              )}
              {boxDraft && (
                <span
                  className="ann-marker draft ann-box"
                  style={{ left: `${boxDraft.x * 100}%`, top: `${boxDraft.y * 100}%`, width: `${boxDraft.w * 100}%`, height: `${boxDraft.h * 100}%` }}
                >
                  <Square size={12} />
                </span>
              )}
              {moveDraft && (
                <>
                  <svg className="ann-move-line draft" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                    <line x1={moveDraft.fromX * 100} y1={moveDraft.fromY * 100} x2={moveDraft.toX * 100} y2={moveDraft.toY * 100} vectorEffect="non-scaling-stroke" />
                  </svg>
                  <span className="ann-marker draft ann-move-from" style={{ left: `${moveDraft.fromX * 100}%`, top: `${moveDraft.fromY * 100}%` }} />
                  <span className="ann-marker draft ann-move-to" style={{ left: `${moveDraft.toX * 100}%`, top: `${moveDraft.toY * 100}%` }} />
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
