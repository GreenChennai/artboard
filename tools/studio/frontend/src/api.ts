import type {
  BrowsePathResponse,
  FontMutationResponse,
  FontsPayload,
  HubStatus,
  OmniSvgProbe,
  PastePreviewResponse,
  PatchConflictPayload,
  PathValidation,
  ProjectsResponse,
  ReviewStatus,
  SettingsDetectResponse,
  SettingsPayload,
  StudioInfo,
  VisualAnnotation,
  WeChatArticle,
} from './types';

export interface ApiResult<T> {
  status: number;
  data: T;
}

export class ApiError extends Error {
  status: number;
  data: Record<string, unknown>;
  constructor(message: string, status: number, data: Record<string, unknown> = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<ApiResult<T>> {
  const res = await fetch(url, { cache: 'no-store', ...init });
  const text = await res.text();
  let data: Record<string, unknown> = {};
  try {
    data = text ? (JSON.parse(text) as Record<string, unknown>) : {};
  } catch {
    data = { error: 'BAD_JSON_RESPONSE', raw: text.slice(0, 500) };
  }
  if (!res.ok) {
    const err = String(data.error || `HTTP_${res.status}`);
    throw new ApiError(err, res.status, data);
  }
  return { status: res.status, data: data as T };
}

function jsonInit(method: string, body?: unknown): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  };
}

export const api = {
  getInfo: async () => (await requestJson<StudioInfo>('/api/info')).data,
  getProjects: async () => (await requestJson<ProjectsResponse>('/api/projects')).data,

  selectProject: async (payload: { project_id?: string; root_path?: string }) =>
    (await requestJson<{ ok: boolean; root?: string; project_id?: string; project_name?: string }>(
      '/api/projects/select',
      jsonInit('POST', payload),
    )).data,

  setProjectCover: async (project_id: string, rel_path: string) =>
    (await requestJson<{ ok: boolean; project_id: string; user_cover_rel_path: string }>(
      '/api/projects/cover',
      jsonInit('POST', { project_id, rel_path }),
    )).data,

  getAnnotations: async (project_id: string) =>
    (await requestJson<{
      ok: boolean;
      count: number;
      base_version: number;
      table_version: number;
      annotations: VisualAnnotation[];
    }>(`/api/annotations?project_id=${encodeURIComponent(project_id)}`)).data,

  upsertAnnotation: async (project_id: string, annotation: Record<string, unknown>) =>
    (await requestJson<{
      ok: boolean;
      base_version: number;
      count: number;
      annotations: VisualAnnotation[];
      annotation: VisualAnnotation;
    }>('/api/annotations/upsert', jsonInit('POST', { project_id, annotation }))).data,

  patchAnnotation: async (project_id: string, id: string, updates: Record<string, unknown>) =>
    (await requestJson<{
      ok: boolean;
      base_version: number;
      count: number;
      annotations: VisualAnnotation[];
      annotation: VisualAnnotation;
    }>(`/api/annotations/${encodeURIComponent(id)}`, jsonInit('PATCH', { project_id, ...updates }))).data,

  deleteAnnotation: async (project_id: string, id: string) =>
    (await requestJson<{
      ok: boolean;
      base_version: number;
      count: number;
      annotations: VisualAnnotation[];
      deleted?: VisualAnnotation;
    }>(`/api/annotations/${encodeURIComponent(id)}?project_id=${encodeURIComponent(project_id)}`, {
      method: 'DELETE',
    })).data,

  reconcileAnnotations: async (project_id: string, artifact_id: string, render_revision: number) =>
    (await requestJson<{ ok: boolean; changed: number; annotations: VisualAnnotation[] }>(
      '/api/annotations/reconcile',
      jsonInit('POST', { project_id, artifact_id, render_revision }),
    )).data,

  getPatchStatus: async (project_id: string, entry_html: string) =>
    (await requestJson<{
      ok: boolean;
      revision: number;
      source_digest: string;
      entry_html: string;
      htmlPath?: string;
      anchors?: Array<{ id: string; tag: string }>;
      tokens?: Record<string, string>;
    }>(`/api/patch/status?project_id=${encodeURIComponent(project_id)}&entry_html=${encodeURIComponent(entry_html)}`)).data,

  applyPatch: async (payload: Record<string, unknown>) =>
    (await requestJson<Record<string, unknown>>('/api/patch/apply', jsonInit('POST', payload))).data,

  undoPatch: async (payload: Record<string, unknown>) =>
    (await requestJson<Record<string, unknown>>('/api/patch/undo', jsonInit('POST', payload))).data,

  renderCanvas: async (payload: Record<string, unknown>) =>
    (await requestJson<Record<string, unknown>>('/api/render', jsonInit('POST', payload))).data,

  copyToClipboard: async (url: string) =>
    (await requestJson<{ ok: boolean; path?: string; error?: string }>(
      '/api/export/clipboard',
      jsonInit('POST', { url }),
    )).data,

  openTrayDrag: async (url: string, art: import('./types').ProjectArtifact) =>
    (await requestJson<{ ok: boolean; fallback?: string; path?: string; message?: string; error?: string }>(
      '/api/export/tray-drag',
      jsonInit('POST', { url, project_id: art.project_id, artifact_id: art.artifact_id, revision: art.render_revision, format: art.format }),
    )).data,

  getWeChatArticles: async () =>
    (await requestJson<{ ok: boolean; count: number; articles: WeChatArticle[] }>('/api/wechat-oa/articles')).data,

  inspectWeChatHtml: async (html: string) =>
    (await requestJson<{ ok: boolean; warnings?: string[] }>(
      '/api/wechat-oa/inspect',
      jsonInit('POST', { html }),
    )).data,

  getReviewStatus: async () => (await requestJson<ReviewStatus>('/api/review/status')).data,
  getSettings: async () => (await requestJson<SettingsPayload>('/api/settings')).data,
  saveSettings: async (values: Record<string, string | number | boolean>, clearKeys: string[] = []) =>
    (await requestJson<SettingsPayload>(
      '/api/settings',
      jsonInit('POST', { values, clear_keys: clearKeys }),
    )).data,
  detectSettings: async () =>
    (await requestJson<SettingsDetectResponse>('/api/settings/detect', jsonInit('POST', {}))).data,
  validateSettingPath: async (key: string, path: string, kind?: 'file' | 'dir') =>
    (await requestJson<PathValidation>(
      '/api/settings/validate-path',
      jsonInit('POST', { key, path, kind }),
    )).data,
  previewPasteSettings: async (text: string) =>
    (await requestJson<PastePreviewResponse>('/api/settings/paste', jsonInit('POST', { text }))).data,
  applyPasteSettings: async (text: string) =>
    (await requestJson<PastePreviewResponse & SettingsPayload>('/api/settings/paste', jsonInit('POST', { text, apply: true }))).data,
  browseSettingPath: async (kind: 'file' | 'dir', title?: string, filters?: Array<[string, string]>) =>
    (await requestJson<BrowsePathResponse>(
      '/api/settings/browse',
      jsonInit('POST', { interactive: true, kind, title, filters }),
    )).data,
  probeOmniSvg: async (testConnection = true) =>
    (await requestJson<OmniSvgProbe>(
      '/api/omnisvg/probe',
      jsonInit('POST', { test_connection: testConnection }),
    )).data,
  getFonts: async () => (await requestJson<FontsPayload>('/api/fonts')).data,
  uploadFont: async (file: File, alias = '', notes = '') => {
    const form = new FormData();
    form.append('file', file, file.name);
    if (alias) form.append('alias', alias);
    if (notes) form.append('notes', notes);
    return (await requestJson<FontMutationResponse>('/api/fonts/upload', {
      method: 'POST',
      body: form,
    })).data;
  },
  importFontPath: async (payload: { path: string; copy: boolean; alias?: string; notes?: string }) =>
    (await requestJson<FontMutationResponse>('/api/fonts/import-path', jsonInit('POST', payload))).data,
  patchFont: async (id: string, updates: { alias?: string; enabled?: boolean; notes?: string }) =>
    (await requestJson<FontMutationResponse>(
      `/api/fonts/${encodeURIComponent(id)}`,
      jsonInit('PATCH', updates),
    )).data,
  deleteFont: async (id: string) =>
    (await requestJson<FontMutationResponse>(
      `/api/fonts/${encodeURIComponent(id)}`,
      { method: 'DELETE' },
    )).data,
  getHubStatus: async () => (await requestJson<HubStatus>('/api/hub/status')).data,
};

export function isConflict(err: unknown): err is ApiError & { data: PatchConflictPayload } {
  return err instanceof ApiError && err.status === 409 && Boolean(err.data && (err.data as Record<string, unknown>).conflict);
}

export function errorMessage(err: unknown, fallback = '请求失败'): string {
  if (err instanceof ApiError) {
    const detail = String(err.data.detail || err.data.hint || '');
    return detail ? `${err.message} · ${detail}` : err.message;
  }
  if (err instanceof Error) return err.message || fallback;
  return fallback;
}
