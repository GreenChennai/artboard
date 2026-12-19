import React, { useEffect, useState } from 'react';
import { CheckCircle2, Cpu, Globe, HardDrive, RefreshCw, Save, Shield, Wifi } from 'lucide-react';
import { api } from '../api';
import type { HubStatus, SettingField } from '../types';

interface Props {
  onNotify: (msg: string) => void;
  onSettingsSaved: () => Promise<void>;
}

const GROUP_LABELS: Record<string, string> = {
  paths: '本地路径与工作区',
  vision: '视觉检查与 OCR',
  network: '网络与代理',
  integration: 'MCP / 浏览器扩展联动',
  assets: '图库与参考源密钥',
};

export const SettingsView: React.FC<Props> = ({ onNotify, onSettingsSaved }) => {
  const [schema, setSchema] = useState<SettingField[]>([]);
  const [values, setValues] = useState<Record<string, string | number | boolean>>({});
  const [configPath, setConfigPath] = useState('');
  const [hub, setHub] = useState<HubStatus | null>(null);
  const [saving, setSaving] = useState(false);

  const loadAll = async () => {
    const [s, h] = await Promise.all([api.getSettings(), api.getHubStatus()]);
    if (s.ok) {
      setSchema(s.schema);
      setValues(s.values);
      setConfigPath(s.config_path);
    }
    if (h.ok) setHub(h);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const handleSave = async () => {
    setSaving(true);
    try {
      const res = await api.saveSettings(values);
      if (res.ok) {
        onNotify('Artboard 设置已保存并即时生效');
        await onSettingsSaved();
        await loadAll();
      } else {
        onNotify(`保存失败：${res.error || '未知错误'}`);
      }
    } finally {
      setSaving(false);
    }
  };

  const groups = ['paths', 'integration', 'vision', 'network', 'assets'];

  return (
    <div className="gallery-wrap">
      <div className="gallery-toolbar">
        <div>
          <h1 className="section-title">Artboard 设置与全链路连通中心</h1>
          <p className="section-sub">统一管理全部 18 项配置（{configPath || 'config.json'}）及 Studio / 托盘 / MCP / 浏览器扩展连通状态</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button className="btn btn-sm" onClick={() => loadAll()}>
            <RefreshCw size={13} /> 刷新状态
          </button>
          <button className="btn btn-sm btn-primary" disabled={saving} onClick={handleSave}>
            <Save size={13} /> {saving ? '保存中…' : '保存全部设置'}
          </button>
        </div>
      </div>

      {/* ── Live Hub Connectivity Dashboard ─────────────────────────────── */}
      {hub && (
        <div className="settings-grid" style={{ marginBottom: 20 }}>
          <div className="card-box">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
                <Wifi size={15} /> Studio 统一服务
              </span>
              <span className="status-pill"><span className="dot ok" /> 在线 · :{hub.studio.port}</span>
            </div>
            <div style={{ fontSize: 12, color: 'var(--muted)', fontFamily: 'var(--font-mono)' }}>{hub.studio.root}</div>
          </div>

          <div className="card-box">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
                <HardDrive size={15} /> 原生托盘与拖出助手 (Go)
              </span>
              <span className="status-pill">
                <span className={`dot ${hub.tray.online ? 'ok' : 'warn'}`} />
                {hub.tray.online ? '已连接' : hub.tray.binary_exists ? '已编译未启动' : '待编译'}
              </span>
            </div>
            <div style={{ fontSize: 12, color: 'var(--muted)', fontFamily: 'var(--font-mono)' }}>{hub.tray.binary_path}</div>
          </div>

          <div className="card-box">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
                <Cpu size={15} /> MCP / Agent 协议通道
              </span>
              <span className="status-pill">
                <span className={`dot ${hub.mcp.enabled ? 'ok' : 'warn'}`} />
                {hub.mcp.enabled ? '已开启' : '未开启'}
              </span>
            </div>
            <div style={{ fontSize: 12, color: 'var(--muted)' }}>
              {hub.mcp.script_exists ? 'MCP 服务端就绪，可在下方开启 mcp_enabled' : 'MCP 桥接模块已内置'}
            </div>
          </div>

          <div className="card-box">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
                <Globe size={15} /> 浏览器素材扩展 (asset-bridge)
              </span>
              <span className="status-pill">
                <span className={`dot ${hub.browser_bridge.online ? 'ok' : 'warn'}`} />
                v{hub.browser_bridge.extension_version || '2.2'} · {hub.browser_bridge.online ? '已连通' : '待唤醒'}
              </span>
            </div>
            <div style={{ fontSize: 12, color: 'var(--muted)', fontFamily: 'var(--font-mono)' }}>
              {hub.browser_bridge.extension_dir}
            </div>
          </div>
        </div>
      )}

      {/* ── Grouped Config Forms ────────────────────────────────────────── */}
      <div className="settings-grid">
        {groups.map((grp) => {
          const fields = schema.filter((f) => f.group === grp);
          if (fields.length === 0) return null;
          return (
            <div key={grp} className="card-box">
              <div style={{ fontWeight: 700, fontSize: 14, display: 'flex', alignItems: 'center', gap: 6 }}>
                {grp === 'assets' ? <Shield size={14} /> : <CheckCircle2 size={14} />}
                {GROUP_LABELS[grp] || grp}
              </div>
              {fields.map((f) => (
                <div key={f.key} className="field-row">
                  <label className="field-label">
                    <span>{f.label}</span>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--muted)' }}>{f.key}</span>
                  </label>
                  {f.kind === 'bool' ? (
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        checked={Boolean(values[f.key])}
                        onChange={(e) => setValues((prev) => ({ ...prev, [f.key]: e.target.checked }))}
                      />
                      <span className="field-hint">{f.hint}</span>
                    </label>
                  ) : f.kind === 'select' ? (
                    <>
                      <select
                        className="select"
                        value={String(values[f.key] ?? 'auto')}
                        onChange={(e) => setValues((prev) => ({ ...prev, [f.key]: e.target.value }))}
                      >
                        <option value="auto">auto（自动）</option>
                        <option value="local">local（本地）</option>
                        <option value="off">off（关闭）</option>
                      </select>
                      <span className="field-hint">{f.hint}</span>
                    </>
                  ) : (
                    <>
                      <input
                        className="input"
                        type={f.kind === 'secret' ? 'password' : f.kind === 'number' ? 'number' : 'text'}
                        value={String(values[f.key] ?? '')}
                        onChange={(e) =>
                          setValues((prev) => ({
                            ...prev,
                            [f.key]: f.kind === 'number' ? Number(e.target.value) : e.target.value,
                          }))
                        }
                      />
                      <span className="field-hint">{f.hint}</span>
                    </>
                  )}
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
};
