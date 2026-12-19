import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ProjectSummary, ThemeMode } from '../types';

interface Props {
  theme: ThemeMode;
  projects: ProjectSummary[];
  initialImageUrl: string;
  initialTitle: string;
  onToast: (msg: string) => void;
}

const CARRIER_GROUPS = [
  {
    group: '二次元周边 / 谷子',
    items: [
      { id: 'ticket', label: '激光票 / 色纸' },
      { id: 'badge', label: '马口铁吧唧' },
      { id: 'poster', label: '立绘透卡' },
      { id: 'acrylic', label: '亚克力立牌' },
    ],
  },
  {
    group: '商业海报 / 印刷包装',
    items: [
      { id: 'poster_print', label: '铜版纸海报' },
      { id: 'folding_box', label: '立体折叠彩盒' },
      { id: 'gift_box', label: '硬壳天地礼盒' },
      { id: 'pouch', label: '铝箔自立袋' },
      { id: 'bottle_label', label: '柱面瓶贴包装' },
    ],
  },
];

export const MaterialLabView: React.FC<Props> = ({
  theme,
  projects,
  initialImageUrl,
  initialTitle,
  onToast,
}) => {
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const [selectedImage, setSelectedImage] = useState(initialImageUrl);
  const [selectedTitle, setSelectedTitle] = useState(initialTitle);
  const [selectedCarrier, setSelectedCarrier] = useState('poster_print');
  const [iframeReady, setIframeReady] = useState(false);

  // Build stable initial URL ONCE so switching carriers/images never reloads the WebGL context
  const initialSrc = useMemo(() => {
    const q = new URLSearchParams({ embed: '1', theme });
    if (initialImageUrl) {
      q.set('image', initialImageUrl);
      q.set('carrier', 'poster_print');
      if (initialTitle) q.set('title', initialTitle);
    }
    return `/material-viewer/?${q.toString()}`;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const allFinals = useMemo(() => {
    const list: Array<{ url: string; name: string; project: string }> = [];
    for (const p of projects) {
      for (const f of p.finals) {
        list.push({ url: f.url, name: f.name, project: p.name });
      }
    }
    return list;
  }, [projects]);

  useEffect(() => {
    if (initialImageUrl && initialImageUrl !== selectedImage) {
      setSelectedImage(initialImageUrl);
      setSelectedTitle(initialTitle);
      if (iframeReady) {
        iframeRef.current?.contentWindow?.postMessage(
          { type: 'studio:loadImage', image: initialImageUrl, carrier: selectedCarrier, title: initialTitle },
          '*'
        );
      }
    }
  }, [initialImageUrl, initialTitle, iframeReady, selectedCarrier, selectedImage]);

  useEffect(() => {
    if (!iframeReady) return;
    iframeRef.current?.contentWindow?.postMessage({ type: 'studio:setTheme', theme }, '*');
  }, [theme, iframeReady]);

  const handleCarrierChange = (carrier: string) => {
    setSelectedCarrier(carrier);
    iframeRef.current?.contentWindow?.postMessage({ type: 'studio:setCarrier', carrier }, '*');
  };

  const handleImageChange = (url: string) => {
    setSelectedImage(url);
    const hit = allFinals.find((x) => x.url === url);
    const title = hit ? `${hit.project} · ${hit.name}` : '3D 材质演示';
    setSelectedTitle(title);
    if (url) {
      iframeRef.current?.contentWindow?.postMessage(
        { type: 'studio:loadImage', image: url, carrier: selectedCarrier, title },
        '*'
      );
      onToast(`已热切换材质贴图：${hit?.name || '成品图'}`);
    } else {
      // Reload built-in multi-layer demo
      iframeRef.current?.contentWindow?.location.reload();
    }
  };

  return (
    <div className="material-shell">
      <div className="material-toolbar">
        <div className="material-toolbar-left">
          <div className="material-picker-group">
            <label className="material-label">成品贴图</label>
            <select
              className="select-input"
              value={selectedImage}
              onChange={(e) => handleImageChange(e.target.value)}
            >
              <option value="">内置分层 Demo（支持烫金 / 镭射 / 局部 UV）</option>
              {allFinals.map((f) => (
                <option key={f.url} value={f.url}>
                  [{f.project}] {f.name}
                </option>
              ))}
            </select>
          </div>

          <div className="material-picker-group">
            <label className="material-label">3D 载体</label>
            <select
              className="select-input"
              value={selectedCarrier}
              onChange={(e) => handleCarrierChange(e.target.value)}
            >
              {CARRIER_GROUPS.map((g) => (
                <optgroup key={g.group} label={g.group}>
                  {g.items.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>
        </div>

        <div className="material-toolbar-right">
          <div className="material-quick-pills">
            {[
              { id: 'ticket', label: '激光票' },
              { id: 'badge', label: '吧唧' },
              { id: 'acrylic', label: '立牌' },
              { id: 'poster_print', label: '海报' },
              { id: 'folding_box', label: '彩盒' },
              { id: 'gift_box', label: '礼盒' },
              { id: 'pouch', label: '自立袋' },
              { id: 'bottle_label', label: '瓶贴' },
            ].map((c) => (
              <button
                key={c.id}
                className={`pill-btn ${selectedCarrier === c.id ? 'active' : ''}`}
                onClick={() => handleCarrierChange(c.id)}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="material-stage">
        <iframe
          ref={iframeRef}
          className="material-frame"
          src={initialSrc}
          title={selectedTitle || '3D 材质工作台'}
          onLoad={() => {
            setIframeReady(true);
            iframeRef.current?.contentWindow?.postMessage({ type: 'studio:setTheme', theme }, '*');
          }}
        />
      </div>
    </div>
  );
};
