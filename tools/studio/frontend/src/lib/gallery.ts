import type { ProjectArtifact, ProjectFileEntry, ProjectSummary } from '../types';

export function thumbUrl(project: ProjectSummary, relPath: string, width = 560): string {
  return `/api/thumb?project_id=${encodeURIComponent(project.project_id)}&rel=${encodeURIComponent(relPath)}&w=${width}`;
}

export function coverBadge(status: string, label?: string): { text: string; tone: 'ok' | 'warn' | 'neutral' } {
  if (status === 'approved_hero' || status === 'approved') return { text: label || '已验收', tone: 'ok' };
  if (status === 'trusted_export' || status === 'quality_pass') return { text: label || '质量通过', tone: 'ok' };
  if (status === 'legacy_unverified') return { text: '遗留未核验', tone: 'warn' };
  if (status === 'user_selected') return { text: '指定封面', tone: 'neutral' };
  return { text: '未核验', tone: 'neutral' };
}

export function fileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function artifactForFile(project: ProjectSummary, file: ProjectFileEntry): ProjectArtifact | undefined {
  return (project.artifacts || []).find(
    (a) => a.rel_path === file.rel_path || a.name === file.name,
  );
}

export interface DeliveryGroup {
  key: string;
  title: string;
  subtitle: string;
  items: ProjectFileEntry[];
}

const GROUP_META: Record<string, { title: string; subtitle: string }> = {
  hero: { title: '主视觉', subtitle: '主 KV / Hero' },
  cover: { title: '封面', subtitle: '封面与头图' },
  derived: { title: '衍生版式', subtitle: 'Derived / 尺寸衍生' },
  article: { title: '图文页面', subtitle: 'Article' },
  video: { title: '动态视频', subtitle: 'Video' },
  unknown: { title: '成品交付', subtitle: 'Final Delivery' },
};

export function groupFinals(project: ProjectSummary): DeliveryGroup[] {
  const buckets = new Map<string, ProjectFileEntry[]>();
  for (const file of project.finals) {
    const art = artifactForFile(project, file);
    let key = art?.purpose || 'unknown';
    if (key === 'board_contact') key = 'unknown';
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key)!.push(file);
  }
  const order = ['hero', 'derived', 'cover', 'article', 'video', 'unknown'];
  return order
    .filter((key) => buckets.has(key))
    .map((key) => ({
      key,
      title: GROUP_META[key]?.title || '成品交付',
      subtitle: GROUP_META[key]?.subtitle || '',
      items: buckets.get(key)!,
    }));
}

export function verificationLabel(status: string): string {
  if (status === 'approved') return '已验收';
  if (status === 'quality_pass') return '质量通过';
  if (status === 'legacy_unverified') return '遗留未核验';
  if (status === 'unverified') return '未核验';
  if (status === 'rejected') return '已拒绝';
  if (status === 'awaiting_asset') return '等待素材';
  if (status === 'rendered') return '已渲染';
  return status;
}

export function diagnosticLine(d: { dir_name?: string; code?: string; message?: string; reason?: string; scope?: string }): string {
  const head = [d.dir_name, d.code || d.reason].filter(Boolean).join(' · ');
  return head ? `${head}${d.message ? ` — ${d.message}` : ''}` : String(d.message || '');
}
