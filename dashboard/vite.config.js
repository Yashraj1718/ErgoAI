import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The browser only ever talks to one origin. In development, Vite forwards
// /api to FastAPI, so the session cookie is first-party and no CORS is needed.
const API_TARGET = process.env.ERGOAI_API ?? 'http://127.0.0.1:8000'

// Content-Security-Policy: the browser-enforced half of the privacy rule.
// connect-src 'self' means page code cannot send anything (a frame, an image)
// to any other origin, even if a bug or injected script tried.
// 'wasm-unsafe-eval' lets MediaPipe compile its WebAssembly.
const CSP = [
  "default-src 'self'",
  "script-src 'self' 'wasm-unsafe-eval'",
  "worker-src 'self' blob:",
  "connect-src 'self'",
  "img-src 'self' blob: data:",
  "media-src 'self' blob: mediastream:",
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self'",
  "object-src 'none'",
  "base-uri 'none'",
  "frame-ancestors 'none'",
  "form-action 'self'",
].join('; ')

const securityHeaders = {
  'Content-Security-Policy': CSP,
  'Permissions-Policy': 'camera=(self), microphone=(), geolocation=()',
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
}

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': { target: API_TARGET, changeOrigin: false } },
    // The CSP is not applied to the dev server: Vite's hot reload injects
    // inline scripts that it would block. `npm run preview` (the production
    // build) and the production proxy config both send it.
    headers: { 'Permissions-Policy': securityHeaders['Permissions-Policy'] },
  },
  preview: {
    proxy: { '/api': { target: API_TARGET, changeOrigin: false } },
    headers: securityHeaders,
  },
})
