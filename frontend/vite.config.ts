import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 15173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:18420',
        changeOrigin: true,
      },
      '/media': {
        target: 'http://127.0.0.1:18420',
        changeOrigin: true,
      },
      '/ws': {
        target: 'ws://127.0.0.1:18420',
        ws: true,
      },
    },
  },
});
