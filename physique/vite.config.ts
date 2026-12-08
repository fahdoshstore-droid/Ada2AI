import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // "/" by default (Vercel). Build with VITE_BASE_PATH=/physique/ to serve under ada2ai.com/physique.
  base: process.env.VITE_BASE_PATH || '/',
  resolve: { dedupe: ['react', 'react-dom'] },
  server: { port: 5174, proxy: { '/physique': 'http://localhost:8080' } },
})
