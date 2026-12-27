import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// In dev, the API is proxied to the FastAPI service so the browser sees one origin.
// In production the FastAPI service serves `dist/` itself, so relative URLs just work.
const apiTarget = process.env.VITE_DEV_API_TARGET || 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    target: 'es2020',
  },
});
