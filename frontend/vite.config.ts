import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    // Makes planx installable on phone home screens and caches the app shell for fast, offline-friendly loads.
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
      manifest: {
        name: 'planx: yearly goals, daily steps',
        short_name: 'planx',
        description: 'Turn your yearly goals into small daily tasks, and keep your streak alive.',
        theme_color: '#0D0C14',
        background_color: '#0D0C14',
        display: 'standalone',
        start_url: '/',
        icons: [
          { src: 'pwa-192.png', sizes: '192x192', type: 'image/png' },
          { src: 'pwa-512.png', sizes: '512x512', type: 'image/png' },
          { src: 'pwa-512-maskable.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // Never cache API answers in the service worker: they're personal and change often.
        navigateFallbackDenylist: [/^\/api\//],
        // Adds the push notification handlers (public/push-sw.js) to the generated service worker.
        importScripts: ['push-sw.js'],
      },
    }),
  ],
  server: {
    // In development, send /api calls to the FastAPI server so cookies work like in production.
    proxy: { '/api': 'http://localhost:8000' },
  },
})
