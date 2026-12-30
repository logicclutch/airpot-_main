// Serves this folder on a local port and opens a page in headless Chromium with GPU rendering.
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
import { fileURLToPath } from 'node:url'; import { chromium } from 'playwright-core';
const ROOT = path.dirname(fileURLToPath(import.meta.url));
const T = { '.html':'text/html', '.js':'text/javascript', '.mjs':'text/javascript', '.json':'application/json', '.jpg':'image/jpeg', '.png':'image/png' };
function chrome() {
  const base = path.join(os.homedir(), 'Library/Caches/ms-playwright');
  const hits = fs.globSync(base + '/chromium-*/chrome-mac*/*.app/Contents/MacOS/*').filter(f => !/Helper/.test(f));
  return hits[0] ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
}
export async function open(file, viewport = { width: 1920, height: 1080 }) {
  const srv = http.createServer((q, r) => {
    const f = path.normalize(path.join(ROOT, decodeURIComponent(q.url.split('?')[0])));
    if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); return r.end(); }
    r.writeHead(200, { 'content-type': T[path.extname(f)] ?? 'application/octet-stream' }); fs.createReadStream(f).pipe(r);
  });
  await new Promise(ok => srv.listen(0, '127.0.0.1', ok));
  const browser = await chromium.launch({ executablePath: chrome(), headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu'] });
  const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
  page.on('console', m => { if (m.type() === 'error') console.error('[page]', m.text()); });
  page.on('pageerror', e => console.error('[pageerror]', e.message));
  await page.goto(`http://127.0.0.1:${srv.address().port}/${file}`);
  await page.waitForFunction(() => window.ready, null, { timeout: 180000 });
  return { page, close: async () => { await browser.close(); srv.close(); } };
}
