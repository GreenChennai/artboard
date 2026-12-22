import type { ProjectArtifact, ProjectFileEntry, VisualAnnotation } from '../types';

export interface NormPin {
  x: number;
  y: number;
}
export interface NormBox {
  x: number;
  y: number;
  w: number;
  h: number;
}
export interface NormMove {
  fromX: number;
  fromY: number;
  toX: number;
  toY: number;
}
export interface AnnotationShape {
  pin?: NormPin;
  box?: NormBox;
  move?: NormMove;
}

function clamp01(v: number): number {
  if (!Number.isFinite(v)) return 0;
  return Math.max(0, Math.min(1, v));
}

function normalizeUnitArray(values: unknown, expected: number): number[] | null {
  if (!Array.isArray(values) || values.length < expected) return null;
  const nums = values.slice(0, expected).map((v) => Number(v));
  if (nums.some((v) => !Number.isFinite(v))) return null;
  const scale = nums.some((v) => Math.abs(v) > 1.000001) ? 100 : 1;
  return nums.map((v) => clamp01(v / scale));
}

function boxObjectToArray(raw: unknown): number[] | null {
  if (!raw) return null;
  if (Array.isArray(raw)) return normalizeUnitArray(raw, 4);
  if (typeof raw === 'object') {
    const o = raw as Record<string, unknown>;
    const arr = ['x', 'y', 'w', 'h'].map((k) => Number(o[k]));
    if (arr.some((v) => !Number.isFinite(v))) return null;
    const scale = arr.some((v) => Math.abs(v) > 1.000001) ? 100 : 1;
    return arr.map((v) => clamp01(v / scale));
  }
  return null;
}

export function getAnnotationShape(a: VisualAnnotation): AnnotationShape {
  if (a.kind === 'pin') {
    const p = normalizeUnitArray(a.point, 2) || normalizeUnitArray(a.coords, 2);
    if (p) return { pin: { x: p[0], y: p[1] } };
    if (a.x != null && a.y != null) {
      const legacy = normalizeUnitArray([a.x, a.y], 2);
      if (legacy) return { pin: { x: legacy[0], y: legacy[1] } };
    }
    return {};
  }
  if (a.kind === 'box') {
    const arr = normalizeUnitArray(a.box, 4) || boxObjectToArray(a.box) || normalizeUnitArray(a.coords, 4);
    if (arr) return { box: { x: arr[0], y: arr[1], w: arr[2], h: arr[3] } };
    return {};
  }
  const mv = normalizeUnitArray(a.move, 4) || normalizeUnitArray(a.coords, 4);
  if (mv) return { move: { fromX: mv[0], fromY: mv[1], toX: mv[2], toY: mv[3] } };
  const from = boxObjectToArray(a.from_box);
  const to = boxObjectToArray(a.to_box);
  if (from && to) {
    return {
      move: {
        fromX: from[0] + from[2] / 2,
        fromY: from[1] + from[3] / 2,
        toX: to[0] + to[2] / 2,
        toY: to[1] + to[3] / 2,
      },
    };
  }
  if (from) {
    const dx = a.dx != null ? Number(a.dx) / (Math.abs(Number(a.dx)) > 1 ? 100 : 1) : 0;
    const dy = a.dy != null ? Number(a.dy) / (Math.abs(Number(a.dy)) > 1 ? 100 : 1) : 0;
    return {
      move: {
        fromX: from[0] + from[2] / 2,
        fromY: from[1] + from[3] / 2,
        toX: clamp01(from[0] + from[2] / 2 + dx),
        toY: clamp01(from[1] + from[3] / 2 + dy),
      },
    };
  }
  return {};
}

export function annotationMatchesFile(
  a: VisualAnnotation,
  file: Pick<ProjectFileEntry, 'rel_path' | 'name' | 'url'>,
  artifactId?: string,
): boolean {
  if (artifactId && a.artifact_id) return a.artifact_id === artifactId;
  const img = String(a.image || '');
  if (!img) return Boolean(artifactId && a.artifact_id === artifactId);
  return img === file.rel_path || img === file.name || img === file.url;
}

export function annotationNote(a: VisualAnnotation): string {
  return String(a.note ?? a.text ?? '').trim();
}

export function kindLabel(kind: VisualAnnotation['kind']): string {
  if (kind === 'box') return '框选';
  if (kind === 'move') return '位移';
  return '点标';
}

export function statusLabel(status: VisualAnnotation['status']): string {
  if (status === 'resolved') return '已解决';
  if (status === 'needs_review') return '待复核';
  return '未解决';
}

export function createAnnotationPayload(opts: {
  projectId: string;
  artifact: ProjectArtifact | undefined;
  file: ProjectFileEntry;
  kind: VisualAnnotation['kind'];
  shape: AnnotationShape;
  note: string;
  imageWidth: number;
  imageHeight: number;
  revision: number | null;
}): Record<string, unknown> {
  const a = opts.artifact;
  const payload: Record<string, unknown> = {
    id: `ann_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
    project_id: opts.projectId,
    artifact_id: a?.artifact_id || '',
    render_revision: a?.render_revision ?? opts.revision ?? 0,
    image: opts.file.rel_path,
    image_width: opts.imageWidth || a?.width || 0,
    image_height: opts.imageHeight || a?.height || 0,
    kind: opts.kind,
    note: opts.note,
    status: 'open',
  };
  if (opts.kind === 'pin' && opts.shape.pin) {
    payload.point = [opts.shape.pin.x, opts.shape.pin.y];
  } else if (opts.kind === 'box' && opts.shape.box) {
    payload.box = [opts.shape.box.x, opts.shape.box.y, opts.shape.box.w, opts.shape.box.h];
  } else if (opts.kind === 'move' && opts.shape.move) {
    payload.move = [opts.shape.move.fromX, opts.shape.move.fromY, opts.shape.move.toX, opts.shape.move.toY];
  }
  return payload;
}
