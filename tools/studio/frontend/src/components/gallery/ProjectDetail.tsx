import React, { useMemo, useState } from 'react';
import {
  ArrowLeft, Box, ChevronDown, ChevronUp, Copy, Download, FileCode2, Images, LayoutGrid,
  Move, PanelRight, Send, SlidersHorizontal, Film, ShieldCheck,
} from 'lucide-react';
import type { ProjectFileEntry, ProjectSummary, VisualAnnotation } from '../../types';
import { artifactForFile, fileSize, groupFinals, verificationLabel } from '../../lib/gallery';
import { annotationMatchesFile } from '../../lib/annotations';

interface Props {
  project: ProjectSummary;
  annotations: VisualAnnotation[];
  onBack: () => void;
  onOpenLightbox: (file: ProjectFileEntry) => void;
  onOpenEdit: (project: ProjectSummary) => void;
  onOpenMaterial: (project: ProjectSummary, imageUrl?: string) => void;
  onOpenWeChat: (project: ProjectSummary) => void;
  onOpenReview: (project: ProjectSummary) => void;
  onDesignateCover: () => void;
  onCopyFile: (file: ProjectFileEntry) => void;
  onTrayDrag: (file: ProjectFileEntry) => void;
}

const Stat: React.FC<{ label: string; value: number }> = ({ label, value }) => (
  <span className="stat-chip"><strong>{value}</strong>{label}</span>
);

export const ProjectDetail: React.FC<Props> = ({
  project, annotations, onBack, onOpenLightbox, onOpenEdit, onOpenMaterial, onOpenWeChat,
  onOpenReview, onDesignateCover, onCopyFile, onTrayDrag,
}) => {
  const [layout, setLayout] = useState<'grouped' | 'masonry'>('grouped');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [status, setStatus] = useState('');
  const [carrier, setCarrier] = useState('');
  const media = (f: ProjectFileEntry) => {
    const name = f.name.toLowerCase();
    return ['票券','徽章','立牌','卡片','海报','合板'][[/ticket|票/,/badge|徽章/,/standee|立牌/,/card|卡/,/poster|海报/,/board|合板/].findIndex(re => re.test(name))] || '其他';
  };
  const check = (f: ProjectFileEntry) => artifactForFile(project,f)?.verification_status || 'legacy_unverified';
  const finals = project.finals.filter(f => (!status || check(f) === status) && (!carrier || media(f) === carrier));
  const groups = groupFinals({...project, finals});
  const openCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const file of project.finals) {
      const art = artifactForFile(project, file);
      map.set(file.rel_path, annotations.filter((a) => a.status !== 'resolved' && annotationMatchesFile(a, file, art?.artifact_id)).length);
    }
    return map;
  }, [annotations, project]);
  const drawerCount = project.assets.length + project.engineering.length + project.videos.length;

  const renderCard = (item: ProjectFileEntry, masonry = false) => {
    const art = artifactForFile(project, item);
    const annCount = openCounts.get(item.rel_path) || 0;
    return (
      <article key={item.rel_path} className={`deliver-card ${masonry ? 'masonry-card' : ''}`} data-testid="deliver-card">
        <button
          type="button"
          className="deliver-media"
          onClick={() => onOpenLightbox(item)}
          aria-label={`打开高清灯箱查看 ${item.name}`}
          title="点击打开高清灯箱与批注"
        >
          <img src={item.url} alt={item.name} loading="lazy" className="deliver-image" />
          <span className="deliver-open-hint"><Images size={13} /> 灯箱 / 批注</span>
          {annCount > 0 && <span className="badge accent deliver-ann-count">{annCount} 条待改</span>}
          {art && (
            <span className={`badge deliver-verify status-${art.verification_status}`}>
              {art.verification_status === 'approved' && <ShieldCheck size={11} />}
              {verificationLabel(art.verification_status)}
            </span>
          )}
        </button>
        <div className="quick-tools">
          <button title="灯箱批注" onClick={() => onOpenLightbox(item)}><Images size={17}/></button>
          <button title="轻编辑项目主稿" disabled={!project.has_index_html} onClick={() => onOpenEdit(project)}><SlidersHorizontal size={17}/></button>
          <button title="3D 材质" onClick={() => onOpenMaterial(project,item.url)}><Box size={17}/></button>
          <button title="托盘直拖" onClick={() => onTrayDrag(item)}><Move size={17}/></button>
        </div>
        <div className="deliver-body">
          <div className="deliver-name" title={item.rel_path}>{item.name}</div>
          <div className="deliver-meta">
            {art?.width && art?.height ? `${art.width}×${art.height} · ` : ''}{fileSize(item.size_bytes)}
          </div>
          <div className="deliver-actions">
            <button type="button" className="btn btn-secondary btn-xs" onClick={() => onOpenMaterial(project, item.url)} title="送入 3D 材质台">
              <Box size={12} /> 3D
            </button>
            <button type="button" className="btn btn-secondary btn-xs" onClick={() => onCopyFile(item)} title="复制真实文件到剪贴板">
              <Copy size={12} /> 复制
            </button>
            <button type="button" className="btn btn-secondary btn-xs" onClick={() => onTrayDrag(item)} title="唤起托盘拖出浮窗">
              <Move size={12} /> 拖出
            </button>
            <a className="btn btn-ghost btn-icon btn-xs" href={item.url} download={item.name} title="下载原图" aria-label={`下载 ${item.name}`}>
              <Download size={13} />
            </a>
          </div>
        </div>
      </article>
    );
  };

  return (
    <div className="page project-detail-page" data-testid="project-detail">
      <div className="detail-head detail-head-compact">
        <div className="detail-title-wrap">
          <button type="button" className="btn btn-secondary btn-sm" onClick={onBack} data-testid="back-to-gallery">
            <ArrowLeft size={14} /> 返回画廊
          </button>
          <div className="detail-title-copy">
            <h1 className="detail-title" title={project.name}>{project.name}</h1>
            <span className="detail-meta-line">
              {project.cover_status !== 'none' ? '已有可靠封面' : '暂无可靠封面'} · {project.project_id}
            </span>
          </div>
        </div>
        <div className="detail-stats">
          <Stat label="成品" value={project.final_count} />
          <Stat label="素材" value={project.asset_count} />
          <Stat label="工程" value={project.engineering_count} />
          {project.video_count > 0 && <Stat label="视频" value={project.video_count} />}
        </div>
      </div>

      <div className="detail-toolbar detail-toolbar-compact" role="toolbar" aria-label="项目交付工具栏">
        <div className="detail-actions">
          <div className="segmented" role="group" aria-label="成品排布方式">
            <button type="button" className={`segmented-btn ${layout === 'grouped' ? 'active' : ''}`} aria-pressed={layout === 'grouped'} onClick={() => setLayout('grouped')}>
              <LayoutGrid size={13} /> 成品交付
            </button>
            <button type="button" className={`segmented-btn ${layout === 'masonry' ? 'active' : ''}`} aria-pressed={layout === 'masonry'} onClick={() => setLayout('masonry')}>
              自由瀑布流
            </button>
          </div>
          <select className="select-input detail-select" aria-label="载体" value={carrier} onChange={e => setCarrier(e.target.value)}>
            <option value="">全部载体</option>{Array.from(new Set(project.finals.map(media))).map(v => <option key={v}>{v}</option>)}
          </select>
          <select className="select-input detail-select" aria-label="校验状态" value={status} onChange={e => setStatus(e.target.value)}>
            <option value="">全部校验状态</option>{Array.from(new Set(project.finals.map(check))).map(v => <option key={v} value={v}>{verificationLabel(v)}</option>)}
          </select>
          <span className="toolbar-spacer" />
          {project.has_index_html && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => onOpenEdit(project)}>
              <SlidersHorizontal size={13} /> 轻编辑与图层
            </button>
          )}
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => onOpenMaterial(project, project.cover?.url)}>
            <Box size={13} /> 3D 材质台
          </button>
          {project.video_count > 0 && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => onOpenReview(project)}>
              <Film size={13} /> 审片台
            </button>
          )}
          {project.has_gzh_html && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => onOpenWeChat(project)}>
              <Send size={13} /> 公众号复制
            </button>
          )}
          <button type="button" className="btn btn-secondary btn-sm" onClick={onDesignateCover}>指定封面</button>
        </div>
      </div>
      {!finals.length && project.finals.length ? <div className="empty-inline">没有符合筛选条件的成品</div> : project.finals.length === 0 ? (
        <div className="state-panel">
          <div className="state-icon"><Images size={22} /></div>
          <h2>该项目暂无已导出成品</h2>
          <p>可以进入轻编辑重渲，或展开下方「素材与工程」查看源文件与素材。</p>
        </div>
      ) : layout === 'grouped' ? (
        <div className="delivery-groups">
          {groups.map((group) => (
            <section key={group.key} className="delivery-group" aria-label={group.title}>
              <div className="delivery-group-head">
                <div>
                  <h2 className="section-title">{group.title}</h2>
                  <span className="section-sub">{group.subtitle} · {group.items.length} 件</span>
                </div>
              </div>
              <div className="deliver-grid">{group.items.map((item) => renderCard(item))}</div>
            </section>
          ))}
        </div>
      ) : (
        <div className="deliver-masonry" data-testid="masonry-grid">
          {finals.map((item) => renderCard(item, true))}
        </div>
      )}

      <section className="asset-drawer">
        <button
          type="button"
          className="asset-drawer-toggle"
          onClick={() => setDrawerOpen((v) => !v)}
          aria-expanded={drawerOpen}
        >
          <span><PanelRight size={15} /> 素材与工程文件抽屉（{drawerCount}）</span>
          {drawerOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </button>
        {drawerOpen && (
          <div className="asset-drawer-body">
            <div className="asset-column">
              <h3 className="mini-title">原始素材（{project.assets.length}）</h3>
              {project.assets.length === 0 ? (
                <p className="muted-sm">暂无独立素材图</p>
              ) : (
                <div className="asset-grid">
                  {project.assets.map((a) => (
                    <button key={a.rel_path} type="button" className="asset-tile" onClick={() => onOpenLightbox(a)} title={a.rel_path}>
                      <img src={a.url} alt={a.name} loading="lazy" />
                      <span>{a.name}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div className="asset-column">
              <h3 className="mini-title">工程与配置文件（{project.engineering.length + project.videos.length}）</h3>
              <div className="eng-list">
                {[...project.videos, ...project.engineering].map((eng) => (
                  <div key={eng.rel_path} className="eng-row">
                    <FileCode2 size={13} />
                    <span className="eng-path" title={eng.rel_path}>{eng.rel_path}</span>
                    <span className="eng-size">{fileSize(eng.size_bytes)}</span>
                  </div>
                ))}
                {project.engineering.length + project.videos.length === 0 && <p className="muted-sm">无工程文件</p>}
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
};
