// Copies the two bundled faces (Archivo variable weight, IBM Plex Mono 400/500/600, Latin subset) and their licences
// into ../assets/fonts, so the page loads no font from the network.  node fonts.mjs
import { copyFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, '..', 'assets', 'fonts');
mkdirSync(out, { recursive: true });
const nm = join(here, 'node_modules');
const files = [
  ['@fontsource-variable/archivo/files/archivo-latin-wght-normal.woff2', 'archivo-latin-wght-normal.woff2'],
  ['@fontsource-variable/archivo/LICENSE', 'Archivo-OFL.txt'],
  ['@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2', 'ibm-plex-mono-latin-400-normal.woff2'],
  ['@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2', 'ibm-plex-mono-latin-500-normal.woff2'],
  ['@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-600-normal.woff2', 'ibm-plex-mono-latin-600-normal.woff2'],
  ['@fontsource/ibm-plex-mono/LICENSE', 'IBMPlexMono-OFL.txt'],
];
for (const [src, dst] of files) copyFileSync(join(nm, src), join(out, dst));
console.log(`copied ${files.length} files to ${out}`);
