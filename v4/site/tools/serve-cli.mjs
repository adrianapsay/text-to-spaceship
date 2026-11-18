// Serves the repository root so the page's relative links (video, README, docs) resolve: node serve-cli.mjs [port]
// then open http://127.0.0.1:<port>/v4/site/
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { serve } from './serve.mjs';
const port = Number(process.argv[2] || process.env.T2S_SITE_PORT || 8791);
await serve(resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', '..'), port);
console.log(`http://127.0.0.1:${port}/v4/site/`);
