import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const apiOrigin = process.env.STUDIO_API || ['http:', '', 'localhost:8890'].join('/');

export default defineConfig({
  plugins: [react()],
  base: './',
  build: {
    outDir: '../dist',
    emptyOutDir: true,
    sourcemap: false,
  },
  server: {
    proxy: {
      '/api': apiOrigin,
      '/project': apiOrigin,
      '/archive': apiOrigin,
      '/material-viewer': apiOrigin,
      '/vendor': apiOrigin,
    },
  },
});
