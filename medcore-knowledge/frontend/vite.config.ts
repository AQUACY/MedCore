import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    port: 5175,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8011', changeOrigin: true, timeout: 180_000 },
      '/health': { target: 'http://127.0.0.1:8011', changeOrigin: true },
      '/ai-api': {
        target: 'http://127.0.0.1:8004',
        changeOrigin: true,
        timeout: 180_000,
        rewrite: (path) => path.replace(/^\/ai-api/, ''),
      },
    },
  },
})
