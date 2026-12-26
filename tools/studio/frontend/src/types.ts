export type ThemeMode = 'light' | 'dark';

export type StudioTab = 'gallery' | 'edit' | 'material' | 'review' | 'wechat' | 'settings';

export interface ProjectFileEntry {
  id: string;
  name: string;
  rel_path: string;
  abs_path?: string;
  url: string;
  role: 'final' | 'asset' | 'engineering' | 'video';
  size_bytes: number;
  mtime: number;
  ext: string;
}

export interface ProjectArtifact {
  artifact_id: string;
  project_id: string;
  name: string;
  rel_path: string;
  role: 'final' | 'preview' | 'unverified' | 'asset' | 'video' | 'article' | 'engineering';
  purpose: 'hero' | 'derived' | 'cover' | 'article' | 'video' | 'board_contact' | 'unknown';
  entry_html: string;
  source_revision: number;
  render_revision: number;
  format: string;
  width: number | null;
  height: number | null;
  size_bytes: number;
  mtime: number;
  sha256: string;
  verification_status:
    | 'approved'
    | 'quality_pass'
    | 'rendered'
    | 'unverified'
    | 'rejected'
    | 'awaiting_asset'
    | 'legacy_unverified';
  media_id: string;
}

export interface ScanDiagnostic {
  scope?: string;
  dir_name?: string;
  code?: string;
  message?: string;
  reason?: string;
}

export interface ProjectSummary {
  id: string;
  project_id: string;
  identity_source?: string;
  name: string;
  dir_name: string;
  scope: 'active' | 'workspace' | 'archive';
  root_path: string;
  canonical_path?: string;
  cover: ProjectFileEntry | null;
  cover_status: string;
  cover_artifact_id?: string;
  cover_reason?: string;
  final_count: number;
  asset_count: number;
  engineering_count: number;
  video_count: number;
  has_index_html: boolean;
  html_files?: Array<{ rel_path: string; name: string; url: string; size_bytes: number }>;
  has_layers_json: boolean;
  has_gzh_html: boolean;
  mtime: number;
  finals: ProjectFileEntry[];
  assets: ProjectFileEntry[];
  engineering: ProjectFileEntry[];
  videos: ProjectFileEntry[];
  artifacts: ProjectArtifact[];
  warnings?: ScanDiagnostic[];
}

export interface ProjectsResponse {
  ok: boolean;
  workspace_state: 'ok' | 'empty' | 'partial_error' | 'root_unreadable' | string;
  count: number;
  active_root?: string;
  projects: ProjectSummary[];
  warnings: ScanDiagnostic[];
  errors: ScanDiagnostic[];
  ignored: ScanDiagnostic[];
}

export interface HandshakeCapability {
  ready?: boolean;
  port?: number;
  url?: string;
  version?: string;
  path?: string;
  source?: string;
  sha256?: string;
  error?: string;
  enabled?: boolean;
  available?: boolean;
  mode?: string;
  status?: string;
  status_label?: string;
  ready_reason?: string;
  model_size?: string;
  fallback?: string;
  hardware_hint?: string;
}

export interface StudioHandshake {
  product_version: string;
  build_id: string;
  api_protocol: string;
  tray_protocol: string;
  pid: number;
  workspace_path: string;
  capabilities: {
    studio?: HandshakeCapability;
    material_viewer?: HandshakeCapability;
    review_station?: HandshakeCapability;
    kiln?: HandshakeCapability;
    ffmpeg?: HandshakeCapability;
    omnisvg?: HandshakeCapability;
  };
  recent_errors?: Array<{ scope?: string; code?: string; message?: string; ts?: string }>;
  workspace_alignment?: {
    actual?: string;
    discovered_studio_dir?: string;
    aligned?: boolean;
  };
}

export interface StudioInfo {
  ok: boolean;
  version: string;
  root: string;
  project_name: string;
  project_id?: string;
  has_index_html: boolean;
  index_url: string | null;
  html_files?: Array<{ rel_path: string; name: string; url: string; size_bytes: number }>;
  canvas: { width: number; height: number };
  revision: number | null;
  revision_error?: string;
  source_digest?: string;
  entry_html?: string;
  checkpoints: Array<{ revision?: number; file?: string; note?: string } | string>;
  snapshots?: string[];
  history?: unknown[];
  has_workspace: boolean;
  workspace_path: string | null;
  has_archive: boolean;
  archive_path: string | null;
  has_material_viewer: boolean;
  has_review_station: boolean;
  review_station_url?: string;
  review_station_port?: number;
  ledger_entries?: number;
  handshake?: StudioHandshake;
}

export interface VisualAnnotation {
  id: string;
  annotation_id?: string;
  kind: 'pin' | 'box' | 'move';
  image?: string;
  artifact_id?: string;
  render_revision?: number | null;
  image_width?: number | null;
  image_height?: number | null;
  point?: [number, number];
  box?: [number, number, number, number] | { x: number; y: number; w: number; h: number };
  move?: [number, number, number, number];
  coords?: number[];
  x?: number;
  y?: number;
  from_box?: { x: number; y: number; w: number; h: number } | [number, number, number, number];
  to_box?: { x: number; y: number; w: number; h: number } | [number, number, number, number];
  element_id?: string;
  target_id?: string;
  note?: string;
  text?: string;
  status: 'open' | 'needs_review' | 'resolved';
  resolution_note?: string;
  resolution_meta?: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
  resolved_at?: string;
  needs_review_reason?: string;
  previous_status?: string;
  [key: string]: unknown;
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

export interface ReviewVideo {
  name: string;
  rel_path: string;
  url: string;
  size_bytes: number;
  mtime: number;
}

export interface ReviewStatus {
  ok: boolean;
  project: string;
  root?: string;
  review_station_url?: string;
  review_station_port?: number;
  videos: ReviewVideo[];
  subtitles: string[];
  notes_count: number;
}

export interface SettingRuntime {
  source: 'config' | 'auto' | 'env' | 'missing' | string;
  available?: boolean;
  has_value?: boolean;
  configured?: boolean;
  env_override?: boolean;
  missing?: boolean;
  path?: string;
  value?: string | number | boolean;
  version?: string;
  version_raw?: string;
  version_ok?: boolean;
  meets_baseline?: boolean;
  baseline_met?: boolean;
  below_baseline?: boolean;
  is_prerelease?: boolean;
  baseline?: string;
  probe_kind?: string;
  valid?: boolean;
  exists?: boolean;
  is_file?: boolean;
  is_dir?: boolean;
  browser?: string;
  ffprobe_path?: string;
  ffprobe_exists?: boolean;
  ffprobe_ok?: boolean;
  ffprobe_valid?: boolean;
  ffprobe_version?: string;
  recommended?: string;
  error?: string;
  [key: string]: unknown;
}

export interface SettingField {
  key: string;
  label: string;
  group: string;
  kind: 'text' | 'secret' | 'bool' | 'number' | 'select' | 'dir_list';
  field_type?: string;
  hint: string;
  value: string | number | boolean | string[];
  has_value?: boolean;
  configured?: boolean;
  source?: string;
  available?: boolean;
  runtime?: SettingRuntime;
  env_override?: boolean;
  options?: string[];
}

export interface OmniSvgProbe {
  ok: boolean;
  cmd?: string;
  enabled: boolean;
  mode: 'local' | 'endpoint' | string;
  available: boolean;
  ready?: boolean;
  status: 'disabled' | 'ready' | 'needs_config' | 'fallback' | string;
  status_label?: string;
  ready_reason: string;
  fallback: string;
  model_size: string;
  model_label?: string;
  repo_dir: string;
  weight_path: string;
  python: string;
  endpoint: string;
  hardware_hint: string;
  vram_min_gb?: number;
  vram_recommended_gb?: number;
  checks?: Record<string, unknown>;
  gpu?: { detected?: boolean; name?: string; vram_gb?: number | null; probe?: string };
  tested_connection?: boolean;
  error?: string;
}

export interface VectorAiGroup {
  group: string;
  title: string;
  fields: SettingField[];
  runtime: Record<string, SettingRuntime>;
  omnisvg: OmniSvgProbe;
}

export interface SettingsPayload {
  ok: boolean;
  error?: string;
  config_path: string;
  values: Record<string, string | number | boolean | string[]>;
  schema: SettingField[];
  runtime?: Record<string, SettingRuntime>;
  baseline?: string;
  saved?: number;
  cleared?: string[];
  omnisvg?: OmniSvgProbe;
  vector_ai?: VectorAiGroup;
}

export interface SettingsDetectResponse {
  ok: boolean;
  error?: string;
  detected: Record<string, SettingRuntime>;
  recommended: Record<string, string>;
  versions: Record<string, string>;
  baseline?: string;
}

export interface PathValidation extends SettingRuntime {
  ok: boolean;
  valid: boolean;
  error?: string;
  path?: string;
  key?: string;
  label?: string;
}

export interface PastePreviewItem {
  key: string;
  label: string;
  group: string;
  is_secret: boolean;
  current: string | number | boolean;
  next: string | number | boolean;
  has_value: boolean;
  will_change: boolean;
}

export interface PastePreviewResponse {
  ok: boolean;
  applied: boolean;
  config_path: string;
  preview: PastePreviewItem[];
  updates: Record<string, string | number | boolean>;
  secret_keys: string[];
  count: number;
  error?: string;
  detail?: string;
  values?: Record<string, string | number | boolean>;
  schema?: SettingField[];
  runtime?: Record<string, SettingRuntime>;
}

export interface BrowsePathResponse {
  ok: boolean;
  cancelled?: boolean;
  path?: string;
  error?: string;
  detail?: string;
}

export interface FontAxis {
  tag: string;
  min: number;
  default: number;
  max: number;
}

export interface FontItem {
  id: string;
  name: string;
  family: string;
  subfamily: string;
  full_name?: string;
  alias?: string;
  weight: number;
  weight_range?: number[];
  is_variable: boolean;
  axes: FontAxis[];
  cjk_count: number;
  latin_count: number;
  format: string;
  size_bytes: number;
  source: 'builtin' | 'user';
  license_label: string;
  enabled: boolean;
  preview_url: string;
  css_family: string;
  preview_family?: string;
  notes: string;
  filename?: string;
  sha256?: string;
  copied?: boolean;
  available?: boolean;
}

export interface FontsPayload {
  ok: boolean;
  error?: string;
  count: number;
  fonts: FontItem[];
  counts: { total: number; builtin: number; user: number; enabled: number };
  user_fonts_dir: string;
  manifest_path: string;
}

export interface FontMutationResponse {
  ok: boolean;
  font?: FontItem;
  deduplicated?: boolean;
  count?: number;
  error?: string;
  detail?: string;
  deleted?: string;
  deleted_file?: boolean;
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
  project_id?: string;
  ts?: string;
}

export type NotifyTone = 'info' | 'success' | 'warn' | 'danger';

export type Notify = (
  message: string,
  tone?: NotifyTone,
  options?: { actionLabel?: string; onAction?: () => void | Promise<void>; durationMs?: number },
) => void;

export interface ToastMessage {
  id: number;
  message: string;
  tone?: NotifyTone;
  actionLabel?: string;
  onAction?: () => void | Promise<void>;
  durationMs?: number;
}

export interface PatchConflictPayload {
  ok: false;
  conflict: true;
  error: string;
  detail?: string;
  current_revision?: number;
  current_digest?: string;
  current_source_digest?: string;
  expected_digest?: string;
  expected_revision?: number;
  draft_preserved?: boolean;
  hint?: string;
}
