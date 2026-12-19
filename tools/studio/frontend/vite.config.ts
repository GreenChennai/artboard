import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const apiOrigin = process.env.STUDIO_API || ['http:', '', 'localhost:8890'].join('/');

export default defineConfig({
  plugins: [react()],
  base: './',
  resolve: {
    preserveSymlinks: true,
  },
  build: {
    outDir: '../dist',
    emptyOutDir: true,
    sourcemap: false,
  },
  server: {
    proxy: {
      '/api': apiOrigin,
      '/project': apiOrigin,
      '/workspace': apiOrigin,
      '/archive': apiOrigin,
      '/material-viewer': apiOrigin,
      '/demo': apiOrigin,
      '/static': apiOrigin,
      '/presets': apiOrigin,
      '/vendor': apiOrigin,
    },
  },
});
