import React, { useEffect, useState } from 'react';
import { Box, Cpu, Sparkles } from 'lucide-react';
import { api } from '../api';
import type { ArachneProbe, StudioInfo } from '../types';

interface Props {
  info: StudioInfo | null;
}

export const MaterialLabView: React.FC<Props> = ({ info }) => {
  const [arachne, setArachne] = useState<ArachneProbe | null>(null);

  useEffect(() => {
    api.probeArachne().then(setArachne).catch(() => setArachne(null));
  }, []);

  if (!info?.has_material_viewer) {
    return (
      <div className="empty-state" style={{ margin: 'auto' }}>
        <Box size={28} style={{ opacity: 0.45, marginBottom: 10 }} />
        <div>未检测到内置 3D 材质浏览器</div>
      </div>
    );
  }

  return (
    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
      <div className="edit-toolbar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <Sparkles size={15} style={{ color: 'var(--accent-violet)' }} />
          <span style={{ fontWeight: 500, fontSize: 13 }}>
            离线 Three.js r187 分层材质工作台（闪卡 / 镭射 / 炫彩 / 星点 / 拉丝 / 烫金 + 分区遮罩）
          </span>
        </div>
        <div className="sse-pill" title={arachne?.message || '进程外 Arachne 3D 材质桥接状态'}>
          <Cpu size={13} />
          <span>
            Arachne CLI：{arachne?.available ? `已就绪 (${arachne.version || 'local'})` : '未安装（自动使用 Three.js 离线渲染）'}
          </span>
        </div>
      </div>
      <div style={{ flex: 1, minHeight: 0 }}>
        <iframe className="material-iframe" src="/material-viewer/" title="Artboard 3D Material Lab" />
      </div>
    </div>
  );
};
