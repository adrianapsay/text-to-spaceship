// Makes the page's QR code at build time (nothing is generated or fetched when the page loads).
//
//   node qr.mjs                      uses PAGE_URL below
//   node qr.mjs https://your/link    or pass the real link once the page has one
//
// Writes ../assets/qr.svg and puts the same link into index.html, between the qr-url markers.
import QRCode from 'qrcode';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

// The one place the page's public link is set. A placeholder until the page is hosted: .invalid never resolves.
export const PAGE_URL = 'https://example.invalid/t2s';

const here = dirname(fileURLToPath(import.meta.url));
const url = process.argv[2] || PAGE_URL;
const svg = await QRCode.toString(url, {
  type: 'svg', errorCorrectionLevel: 'M', margin: 4, color: { dark: '#18213dff', light: '#00000000' },
});
const titled = svg.replace('<svg ', '<svg role="img" aria-label="QR code for this page" ')
  .replace(/(<svg[^>]*>)/, `$1<title>${url}</title>`);
writeFileSync(join(here, '..', 'assets', 'qr.svg'), titled + '\n');

const indexPath = join(here, '..', 'index.html');
const html = readFileSync(indexPath, 'utf8');
const next = html.replace(/(<!-- qr-url -->)[\s\S]*?(<!-- \/qr-url -->)/, `$1${url}$2`);
if (next === html && !html.includes(`<!-- qr-url -->${url}<!-- /qr-url -->`)) throw new Error('qr-url markers not found in index.html');
writeFileSync(indexPath, next);
console.log(`QR code for ${url} written to assets/qr.svg`);
