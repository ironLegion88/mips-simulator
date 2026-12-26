import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

// Tests of the code that needs no page: lib/ and the decoder. Pages are checked in Chrome (scripts/check-site.mjs).
export default defineConfig({
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  oxc: { jsx: { runtime: 'automatic' } }, // tsconfig.json leaves JSX to Next.js
  test: { include: ['tests/unit/**/*.test.ts'], unstubGlobals: true, restoreMocks: true },
});
