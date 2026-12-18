export type StudioTab = 'gallery' | 'edit' | 'material';
export type ThemeMode = 'light' | 'dark';

export interface StudioInfo {
  ok: boolean;
  version: string;
  root: string;
  project_name: string;
  has_index_html: boolean;
  index_url: string | null;
  canvas: { width: number; height: number };
  revision: number;
  checkpoints: Array<{ revision: number; file: string; note?: string }>;
  has_archive: boolean;
  archive_path: string | null;
  has_material_viewer: boolean;
  ledger_entries: number;
}

export interface GalleryItem {
  id: string;
  name: string;
  rel_path: string;
  scope: 'project' | 'archive';
  tag: string;
  url: string;
  size_bytes: number;
  mtime: number;
  ext: string;
}

export interface AnnotationBox {
  x: number; // 0..1 normalized
  y: number;
  w: number;
  h: number;
}

export interface ReviewNote {
  id: string;
  image: string;
  target_id?: string;
  box?: AnnotationBox | null;
  text: string;
  kind?: string;
  status?: string;
  created_at?: string;
}

export interface AgentEvent {
  type: string;
  action?: string;
  target_id?: string;
  summary?: string;
  revision?: number;
  output_url?: string;
  ts?: string;
}

export interface ArachneProbe {
  ok: boolean;
  available?: boolean;
  binary?: string | null;
  version?: string | null;
  fallback?: string;
  message?: string;
}
