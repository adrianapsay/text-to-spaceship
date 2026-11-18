/// <reference types="vitest/config" />
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev 5179, preview 5181 (T2S_V4_VITE_PORT moves the dev server, e.g. 5182 for a second checkout). /api goes to the V4 server on 8769, or to T2S_V4_API (e.g. http://127.0.0.1:8771) when
// another V4 server runs there. The fixture lives in v4/fixtures, one level up.
const api = process.env.T2S_V4_API || 'http://127.0.0.1:8769';
export default defineConfig({
  plugins: [react()],
  server: {
    port: Number(process.env.T2S_V4_VITE_PORT || 5179), strictPort: true, host: '127.0.0.1', fs: { allow: ['..', '../../benchmarks/briefs'] },
    proxy: { '/api': { target: api, changeOrigin: false } },
  },
  preview: { port: 5181, strictPort: true, host: '127.0.0.1', proxy: { '/api': api } },
  build: { target: 'es2022', chunkSizeWarningLimit: 4000 },
  test: { environment: 'node', include: ['src/**/*.test.ts', 'src/**/*.test.tsx'] },
});
