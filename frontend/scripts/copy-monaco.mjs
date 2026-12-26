// Serve the Monaco editor from this app instead of a CDN, so the editor
// works offline and on hosts that block third-party scripts.
import { copyFileSync, cpSync, existsSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const monaco = join(root, 'node_modules', 'monaco-editor');
const from = join(monaco, 'min', 'vs');
const to = join(root, 'public', 'monaco', 'vs');

if (!existsSync(from)) {
  console.warn('[copy-monaco] monaco-editor is not installed; run npm install first.');
  process.exit(0);
}
if (!existsSync(join(to, 'loader.js'))) {
  mkdirSync(dirname(to), { recursive: true });
  cpSync(from, to, { recursive: true });
  console.log('[copy-monaco] copied Monaco into public/monaco/vs');
}
for (const file of ['LICENSE', 'ThirdPartyNotices.txt']) copyFileSync(join(monaco, file), join(to, '..', file));
