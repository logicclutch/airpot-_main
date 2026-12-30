// node render.mjs [seconds=90] [fps=15]   writes ../input/food_court_sim.mp4 and ../input/food_court_sim.truth.json
import fs from 'node:fs'; import path from 'node:path'; import { spawn } from 'node:child_process'; import { once } from 'node:events'; import { fileURLToPath } from 'node:url';
import { open } from './browser.mjs';
const secs = +(process.argv[2] ?? 90), fps = +(process.argv[3] ?? 15), out = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../input');
fs.mkdirSync(out, { recursive: true }); const name = path.join(out, 'food_court_sim');
const { page, close } = await open('scene.html');
const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', fps, '-i', '-', '-vf', 'gblur=sigma=0.5,noise=alls=2:allf=t,scale=in_range=full:out_range=tv,format=yuv420p', '-color_range', 'tv', '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', name + '.partial.mp4'], { stdio: ['pipe', 'inherit', 'inherit'] });
const done = once(ff, 'close'), truth = [], N = secs * fps, t0 = Date.now();
for (let i = 0; i < N; i++) {
  const r = await page.evaluate(t => window.frameAt(t), i / fps); truth.push(r.truth);
  if (!ff.stdin.write(Buffer.from(r.jpg, 'base64'))) await once(ff.stdin, 'drain');
  if (i % 75 === 0) console.log(`${i}/${N} frames, ${((Date.now() - t0) / 1000).toFixed(0)}s, queue ${r.truth.queue}`);
}
ff.stdin.end(); const [code] = await done; await close(); if (code === 0) fs.renameSync(name + '.partial.mp4', name + '.mp4');
fs.writeFileSync(name + '.truth.json', JSON.stringify({ fps, width: 1920, height: 1080, frames: truth })); console.log('done, ffmpeg exit', code, ((Date.now() - t0) / 1000).toFixed(0) + 's'); process.exit(code);
