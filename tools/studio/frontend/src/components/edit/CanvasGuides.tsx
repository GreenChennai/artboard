import React, { useEffect, useState } from 'react';
import type { LayerRect } from '../../lib/layers';

interface RulerProps {
  viewport: React.RefObject<HTMLDivElement>;
  zoom: number;
  pan: { x: number; y: number };
  width: number;
  height: number;
}

// The four scales share the exact center and CSS-pixel pan of the canvas.
// Generate only visible ticks, even for very large off-screen boards.
export const CanvasRulers = React.memo(function CanvasRulers({ viewport, zoom, pan, width, height }: RulerProps) {
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const root = viewport.current;
    if (!root) return;
    const observer = new ResizeObserver(([entry]) => setSize(entry.contentRect));
    observer.observe(root);
    return () => observer.disconnect();
  }, [viewport]);
  const base = 10 ** Math.floor(Math.log10(64 / zoom));
  const step = base * ([1, 2, 5, 10].find(n => n * base * zoom >= 64) ?? 10);
  return <div className="canvas-rulers" aria-hidden="true">
    {(['top', 'bottom', 'left', 'right'] as const).map(side => {
      const horizontal = side === 'top' || side === 'bottom';
      const length = horizontal ? size.width : size.height;
      const span = (horizontal ? width : height) * zoom;
      const origin = (length - span) / 2 + (horizontal ? pan.x : pan.y);
      const start = Math.floor(-origin / (step * zoom));
      const end = Math.floor((length - origin) / (step * zoom));
      return <div key={side} className={`edit-ruler ruler-${side}`} data-testid={`edit-ruler-${side}`} data-origin={origin} data-step={step}>
        <div className="ruler-axis" style={{ width: length, transform: horizontal ? undefined : 'rotate(90deg)' }}>
          <div className="ruler-span" style={{ left: origin, width: span }} />
          {Array.from({ length: end - start + 1 }, (_, i) => {
            const value = (start + i) * step;
            return <span className="ruler-tick" key={value} data-value={value} style={{ left: origin + value * zoom, width: step * zoom }}>{value}</span>;
          })}
        </div>
      </div>;
    })}
    <span className="ruler-unit">px</span>
  </div>;
});

interface Segment { axis: 'x' | 'y'; from: number; to: number; cross: number }

function between(a: LayerRect, b: LayerRect): Segment[] {
  const segments: Segment[] = [];
  // Where projections overlap only measure the free axis. For fully overlapping
  // boxes show the offsets of the two leading edges instead of negative gaps.
  const bounds = (axis: 'x' | 'y') => {
    const dim = axis === 'x' ? 'width' : 'height';
    const lo = Math.max(a[axis], b[axis]);
    const hi = Math.min(a[axis] + a[dim], b[axis] + b[dim]);
    return { lo, hi, center: (lo + hi) / 2 };
  };
  const x = bounds('x'), y = bounds('y');
  // Diagonal separation forms a continuous elbow between nearest corners.
  const crossY = y.lo <= y.hi ? y.center : a.y < b.y ? y.hi : y.lo;
  const crossX = x.lo <= x.hi ? x.center : a.x < b.x ? x.lo : x.hi;
  if (x.lo >= x.hi) segments.push({ axis: 'x', from: x.hi, to: x.lo, cross: crossY });
  if (y.lo >= y.hi) segments.push({ axis: 'y', from: y.hi, to: y.lo, cross: crossX });
  if (!segments.length) {
    segments.push({ axis: 'x', from: a.x, to: b.x, cross: y.center });
    segments.push({ axis: 'y', from: a.y, to: b.y, cross: x.center });
  }
  return segments;
}

export function CanvasMeasure({ selected: a, target, zoom, width, height }: {
  selected: LayerRect; target: LayerRect | null; zoom: number; width: number; height: number;
}) {
  const midX = a.x + a.width / 2, midY = a.y + a.height / 2;
  const lines: Segment[] = target ? between(a, target) : [
    { axis: 'x', from: 0, to: a.x, cross: midY },
    { axis: 'x', from: a.x + a.width, to: width, cross: midY },
    { axis: 'y', from: 0, to: a.y, cross: midX },
    { axis: 'y', from: a.y + a.height, to: height, cross: midX },
  ];
  return <div className="edit-measure" data-testid="edit-measure" data-mode={target ? 'layer' : 'board'}>
    {lines.map(({ axis, from, to, cross }, i) => {
      const start = Math.min(from, to) * zoom, length = Math.abs(to - from) * zoom;
      const px = Math.round((target ? Math.abs(to - from) : to - from) * 100) / 100;
      const horizontal = axis === 'x';
      return <div key={i} className={`measure-line measure-${axis}`} style={horizontal
        ? { left: start, top: cross * zoom, width: length }
        : { top: start, left: cross * zoom, height: length }}>
        <span className="measure-label" data-axis={axis} data-px={px}>{px} px</span>
      </div>;
    })}
  </div>;
}
