export type ThemeMode = 'light' | 'dark';

export type StudioTab = 'gallery' | 'edit' | 'material' | 'review' | 'wechat' | 'settings';

export interface ProjectFileEntry {
  id: string;
  name: string;
  rel_path: string;
  abs_path: string;
  url: string;
  role: 'final' | 'asset' | 'engineering' | 'video';
  size_bytes: number;
  mtime: number;
  ext: string;
}

export interface ProjectSummary {
  id: string;
  name: string;
  dir_name: string;
  scope: 'active' | 'workspace' | 'archive';
  root_path: string;
  cover: ProjectFileEntry | null;
  final_count: number;
  asset_count: number;
  engineering_count: number;
  video_count: number;
  has_index_html: boolean;
  has_layers_json: boolean;
  has_gzh_html: boolean;
  mtime: number;
  finals: ProjectFileEntry[];
  assets: ProjectFileEntry[];
  engineering: ProjectFileEntry[];
  videos: ProjectFileEntry[];
}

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
  has_workspace: boolean;
  workspace_path: string | null;
  has_archive: boolean;
  archive_path: string | null;
  has_material_viewer: boolean;
  has_review_station: boolean;
  review_station_url?: string;
  review_station_port?: number;
  ledger_entries: number;
}

export interface RectPct {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface VisualAnnotation {
  id: string;
  kind: 'pin' | 'box' | 'move';
  image: string;
  target_id?: string;
  selector?: string;
  x?: number;
  y?: number;
  box?: RectPct;
  from_box?: RectPct;
  to_box?: RectPct;
  dx?: number;
  dy?: number;
  text: string;
  status: 'open' | 'resolved';
  created_at: string;
}

export interface LayerItem {
  uid: string;
  tag: string;
  label: string;
  abId: string;
  zIndex: number;
  visible: boolean;
  locked: boolean;
  domIndex: number;
}

export interface WeChatArticle {
  id: string;
  title: string;
  project_name?: string;
  scope?: string;
  rel_path: string;
  base_url?: string;
  img_count?: number;
  local_images?: string[];
  warnings?: string[];
  char_count?: number;
  size_bytes: number;
  mtime: number;
  html: string;
}

export interface ReviewStatus {
  ok: boolean;
  project: string;
  root?: string;
  review_station_url?: string;
  review_station_port?: number;
  videos: Array<{ name: string; rel_path: string; url: string; size_bytes: number; mtime: number }>;
  subtitles: string[];
  notes_count: number;
}

export interface SettingField {
  key: string;
  label: string;
  group: string;
  kind: 'text' | 'secret' | 'bool' | 'number' | 'select';
  hint: string;
  value: string | number | boolean;
}

export interface SettingsPayload {
  ok: boolean;
  config_path: string;
  values: Record<string, string | number | boolean>;
  schema: SettingField[];
}

export interface HubStatus {
  ok: boolean;
  studio: { online: boolean; version: string; port: number; root: string };
  tray: { online: boolean; binary_exists: boolean; binary_path: string; detail: Record<string, unknown> };
  mcp: { enabled: boolean; script_exists: boolean };
  browser_bridge: { extension_version: string; extension_dir: string; port: number; online: boolean };
  arachne: Record<string, unknown>;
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
