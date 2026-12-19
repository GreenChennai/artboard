import type {
  HubStatus,
  ProjectSummary,
  ReviewStatus,
  SettingsPayload,
  StudioInfo,
  VisualAnnotation,
  WeChatArticle,
} from './types';

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url, { cache: 'no-store' });
  return (await res.json()) as T;
}

async function postJson<T>(url: string, body: Record<string, unknown>): Promise<T> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return (await res.json()) as T;
}

export const api = {
  getInfo: () => getJson<StudioInfo>('/api/info'),

  getProjects: () =>
    getJson<{ ok: boolean; count: number; active_root: string; projects: ProjectSummary[] }>('/api/projects'),

  selectProject: (root_path: string) =>
    postJson<{ ok: boolean; root?: string; project_name?: string; error?: string }>('/api/projects/select', { root_path }),

  getAnnotations: () =>
    getJson<{ ok: boolean; count: number; annotations: VisualAnnotation[] }>('/api/annotations'),

  addAnnotation: (payload: Omit<VisualAnnotation, 'id' | 'created_at'>) =>
    postJson<{ ok: boolean; count: number; annotations: VisualAnnotation[] }>('/api/annotations', payload as Record<string, unknown>),

  resolveAnnotation: (id: string) =>
    postJson<{ ok: boolean; count: number; annotations: VisualAnnotation[] }>('/api/annotations', { action: 'resolve', id }),

  replaceAnnotations: (annotations: VisualAnnotation[]) =>
    postJson<{ ok: boolean; count: number; annotations: VisualAnnotation[] }>('/api/annotations', { replace_all: true, annotations }),

  copyToClipboard: (url: string) =>
    postJson<{ ok: boolean; path?: string; error?: string }>('/api/export/clipboard', { url }),

  openTrayDrag: (url: string) =>
    postJson<{ ok: boolean; fallback?: string; path?: string; message?: string; error?: string }>('/api/export/tray-drag', { url }),

  applyPatch: (payload: {
    ab_id?: string;
    html?: string;
    text?: string;
    full_html?: string;
    if_revision?: number;
    summary?: string;
  }) => postJson<{ ok: boolean; revision?: number; error?: string }>('/api/patch/apply', payload),

  undoPatch: (steps = 1) =>
    postJson<{ ok: boolean; revision?: number; error?: string }>('/api/patch/undo', { steps }),

  agentAction: (action: 'keep' | 'undo', steps = 1) =>
    postJson<{ ok: boolean; revision?: number; error?: string }>('/api/agent-action', { action, steps }),

  renderCanvas: (width?: number, height?: number, scale = 2) =>
    postJson<{ ok: boolean; output_url?: string; error?: string }>('/api/render', { width, height, scale }),

  getWeChatArticles: () =>
    getJson<{ ok: boolean; count: number; articles: WeChatArticle[] }>('/api/wechat-oa/articles'),

  getReviewStatus: () => getJson<ReviewStatus>('/api/review/status'),

  getSettings: () => getJson<SettingsPayload>('/api/settings'),

  saveSettings: (values: Record<string, string | number | boolean>) =>
    postJson<{ ok: boolean; values?: Record<string, string | number | boolean>; error?: string }>('/api/settings', { values }),

  getHubStatus: () => getJson<HubStatus>('/api/hub/status'),
};
