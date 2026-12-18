import React, { useCallback, useEffect, useState } from 'react';
import { Box, Images, Moon, SlidersHorizontal, Sparkles, Sun } from 'lucide-react';
import { api } from './api';
import type { AgentEvent, GalleryItem, ReviewNote, StudioInfo, StudioTab, ThemeMode } from './types';
import { GalleryView } from './components/GalleryView';
import { MicroEditView } from './components/MicroEditView';
import { MaterialLabView } from './components/MaterialLabView';

export default function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const saved = localStorage.getItem('artboard_studio_theme');
    return saved === 'dark' ? 'dark' : 'light';
  });
  const [tab, setTab] = useState<StudioTab>('gallery');
  const [info, setInfo] = useState<StudioInfo | null>(null);
  const [items, setItems] = useState<GalleryItem[]>([]);
  const [notes, setNotes] = useState<ReviewNote[]>([]);
  const [sseLive, setSseLive] = useState(false);
  const [latestEvent, setLatestEvent] = useState<AgentEvent | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const notify = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast((cur) => (cur === msg ? null : cur)), 2800);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('artboard_studio_theme', theme);
  }, [theme]);

  const refreshInfo = useCallback(async () => {
    const data = await api.getInfo();
    setInfo(data);
  }, []);

  const refreshGallery = useCallback(async () => {
    const res = await api.getGallery(200);
    if (res.ok) setItems(res.items);
  }, []);

  const refreshNotes = useCallback(async () => {
    const res = await api.getNotes();
    if (res.ok) setNotes(res.notes);
  }, []);

  useEffect(() => {
    refreshInfo().catch(() => {});
    refreshGallery().catch(() => {});
    refreshNotes().catch(() => {});
  }, [refreshInfo, refreshGallery, refreshNotes]);

  useEffect(() => {
    const es = new EventSource('/api/events');
    es.onopen = () => setSseLive(true);
    es.onerror = () => setSseLive(false);
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as AgentEvent;
        setLatestEvent(parsed);
        if (parsed.type === 'render_done') {
          refreshGallery().catch(() => {});
        }
        if (parsed.type === 'notes_updated') {
          refreshNotes().catch(() => {});
        }
      } catch {
        // ignore keepalive
      }
    };
    return () => es.close();
  }, [refreshGallery, refreshNotes]);

  const handleAddNote = async (payload: Omit<ReviewNote, 'id' | 'created_at'>) => {
    const res = await api.addNote(payload);
    if (res.ok) {
      setNotes(res.notes);
      notify('批注已落盘到 review/审片意见.json');
    }
  };

  const handleDeleteNote = async (id: string) => {
    const next = notes.filter((n) => n.id !== id);
    const res = await api.replaceNotes(next);
    if (res.ok) {
      setNotes(res.notes);
      notify('已删除该条批注');
    }
  };

  return (
    <div className="studio-shell">
      <header className="studio-header">
        <div className="brand-group">
          <div className="brand-spark" aria-hidden="true">
            <Sparkles size={13} />
          </div>
          <span className="brand-title">Artboard Studio</span>
          {info && <span className="brand-sub">{info.project_name} · v{info.version}</span>}
        </div>

        <nav className="nav-tabs" aria-label="主视图切换">
          <button className={`nav-tab ${tab === 'gallery' ? 'active' : ''}`} onClick={() => setTab('gallery')}>
            <Images size={14} />
            成品画廊
          </button>
          <button className={`nav-tab ${tab === 'edit' ? 'active' : ''}`} onClick={() => setTab('edit')}>
            <SlidersHorizontal size={14} />
            轻编辑台
          </button>
          <button className={`nav-tab ${tab === 'material' ? 'active' : ''}`} onClick={() => setTab('material')}>
            <Box size={14} />
            3D 材质台
          </button>
        </nav>

        <div className="header-actions">
          <div className="sse-pill" title="Agent SSE 实时联动状态">
            <span className={`sse-dot ${sseLive ? 'live' : ''}`} />
            <span>{sseLive ? 'Live' : '离线'}</span>
          </div>
          <button
            className="btn btn-icon"
            onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
            title={theme === 'light' ? '切换深色画廊模式' : '切换亮白简约模式'}
            aria-label="切换明暗主题"
          >
            {theme === 'light' ? <Moon size={15} /> : <Sun size={15} />}
          </button>
        </div>
      </header>

      <main className="studio-body">
        {tab === 'gallery' && (
          <GalleryView
            items={items}
            notes={notes}
            onAddNote={handleAddNote}
            onDeleteNote={handleDeleteNote}
            onOpenEdit={() => setTab('edit')}
            onOpenMaterial={() => setTab('material')}
          />
        )}
        {tab === 'edit' && (
          <MicroEditView
            info={info}
            latestEvent={latestEvent}
            onRefreshInfo={refreshInfo}
            onRefreshGallery={refreshGallery}
            onNotify={notify}
          />
        )}
        {tab === 'material' && <MaterialLabView info={info} />}
      </main>

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
