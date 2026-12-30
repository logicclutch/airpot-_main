// node still.mjs <out-dir> <t1> <t2> ...   quick look at single moments
import fs from 'node:fs'; import { open } from './browser.mjs';
const [dir, ...ts] = process.argv.slice(2); const { page, close } = await open('scene.html');
for (const t of ts) { const s = Date.now(); const r = await page.evaluate(x => window.frameAt(x), +t); fs.writeFileSync(`${dir}/still_${t}.jpg`, Buffer.from(r.jpg, 'base64')); console.log(t, 'queue', r.truth.queue, 'people', r.truth.people.length, (Date.now() - s) + 'ms'); }
await close();
