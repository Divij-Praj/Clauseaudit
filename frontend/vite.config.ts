import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icon.svg'],
      workbox: {
        skipWaiting: true,
        clientsClaim: true,
        cleanupOutdatedCaches: true,
        navigateFallbackDenylist: [/^\/v1/, /^\/docs/, /^\/openapi\.json/],
      },
      manifest: {
        name: 'ClauseAudit — Autonomous Contract-to-Code Forensic Auditor',
        short_name: 'ClauseAudit',
        description: 'Compiles vendor & freight rate contracts into executable pricing rules to recover hidden overbilling.',
        theme_color: '#1F4D3F',
        background_color: '#F7F5F0',
        display: 'standalone',
        start_url: '/',
        icons: [
          {
            src: '/icon.svg',
            sizes: 'any',
            type: 'image/svg+xml',
            purpose: 'any maskable'
          }
        ]
      }
    })
  ],
  server: {
    proxy: {
      '/v1': 'http://127.0.0.1:8000'
    }
  }
})
