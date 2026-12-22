import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const distDir = path.resolve(__dirname, '..', '..', 'dist');
const indexFile = path.join(distDir, 'index.html');
if (!fs.existsSync(indexFile)) {
  console.error('[inline-dist] dist/index.html not found');
  process.exit(1);
}
let html = fs.readFileSync(indexFile, 'utf8');
const assetsDir = path.join(distDir, 'assets');

function readAsset(rel) {
  const p = path.join(distDir, 'assets', rel);
  if (!fs.existsSync(p)) {
    console.error('[inline-dist] missing asset: ' + p);
    process.exit(1);
  }
  return fs.readFileSync(p, 'utf8');
}

html = html.replace(/<link\s+rel="stylesheet"[^>]*href="\.\/assets\/([^"]+)"[^>]*>/g, (_m, rel) => {
  const css = readAsset(rel);
  return `<style>\n${css}\n</style>`;
});

html = html.replace(/<script\s+type="module"[^>]*src="\.\/assets\/([^"]+)"[^>]*><\/script>/g, (_m, rel) => {
  const js = readAsset(rel).replace(/<\/script/gi, '<\\/script');
  return `<script type="module">\n${js}\n</script>`;
});

if (/src="\.\/assets\//.test(html) || /href="\.\/assets\//.test(html)) {
  console.error('[inline-dist] unresolved asset references remain');
  process.exit(1);
}
fs.writeFileSync(indexFile, html, 'utf8');
if (fs.existsSync(assetsDir)) fs.rmSync(assetsDir, { recursive: true, force: true });
const bytes = Buffer.byteLength(html, 'utf8');
console.log(`[inline-dist] self-contained index.html written (${bytes} bytes)`);
