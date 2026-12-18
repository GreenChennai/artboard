import type { ArachneProbe, GalleryItem, ReviewNote, StudioInfo } from './types';

async function jsonReq<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  return (await res.json()) as T;
}

export const api = {
  getInfo: () => jsonReq<StudioInfo>('/api/info'),
  getGallery: (limit = 160) =>
    jsonReq<{ ok: boolean; count: number; items: GalleryItem[] }>(`/api/gallery?limit=${limit}`),
  getNotes: () => jsonReq<{ ok: boolean; notes: ReviewNote[] }>('/api/notes'),
  addNote: (payload: Omit<ReviewNote, 'id' | 'created_at'>) =>
    jsonReq<{ ok: boolean; count: number; notes: ReviewNote[] }>('/api/notes', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  replaceNotes: (notes: ReviewNote[]) =>
    jsonReq<{ ok: boolean; count: number; notes: ReviewNote[] }>('/api/notes', {
      method: 'POST',
      body: JSON.stringify({ replace_all: true, notes }),
    }),
  applyPatch: (payload: {
    ab_id?: string;
    html?: string;
    text?: string;
    full_html?: string;
    if_revision?: number;
    summary?: string;
  }) =>
    jsonReq<{ ok: boolean; revision?: number; error?: string }>('/api/patch/apply', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  undoPatch: (steps = 1) =>
    jsonReq<{ ok: boolean; revision?: number; error?: string }>('/api/patch/undo', {
      method: 'POST',
      body: JSON.stringify({ steps }),
    }),
  agentAction: (action: 'keep' | 'undo', steps = 1) =>
    jsonReq<{ ok: boolean; revision?: number }>('/api/agent-action', {
      method: 'POST',
      body: JSON.stringify({ action, steps }),
    }),
  renderPng: (payload?: { width?: number; height?: number; scale?: number }) =>
    jsonReq<{ ok: boolean; output_url?: string; overflow_count?: number; error?: string }>(
      '/api/render',
      {
        method: 'POST',
        body: JSON.stringify(payload || {}),
      },
    ),
  probeArachne: () => jsonReq<ArachneProbe>('/api/arachne/probe'),
};
