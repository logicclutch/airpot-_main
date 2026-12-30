// Simulated airport food court seen by one fixed CCTV camera. Units: metres. Deterministic (seeded).
import * as THREE from 'three';
import { FBXLoader } from 'three/addons/loaders/FBXLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { clone as cloneRig } from 'three/addons/utils/SkeletonUtils.js';

const W = 1920, H = 1080, STEP = 1 / 30;
let seed = 7; const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
const V = (x, z) => ({ x, z });

// ---------- renderer, camera, light
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setSize(W, H); renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 0.72;
document.body.append(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color('#b9bcbd');
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture; scene.environmentIntensity = 0.22;
const camera = new THREE.PerspectiveCamera(43, W / H, 0.1, 80);
camera.position.set(-6.8, 6.0, 12.2); camera.lookAt(0.35, 0.35, -1.2);
const sun = new THREE.DirectionalLight('#fff4e2', 2.7); sun.position.set(-5, 13, 7); sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096); sun.shadow.radius = 5; sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.03;
Object.assign(sun.shadow.camera, { left: -15, right: 15, top: 15, bottom: -15, near: 1, far: 40 });
scene.add(sun, new THREE.HemisphereLight('#ffffff', '#8d8577', 0.3));

// ---------- set
const mat = (color, roughness = 0.7, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness, ...extra });
function box(w, h, d, x, y, z, m) { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; scene.add(o); return o; }
function cyl(r, h, x, y, z, m) { const o = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 28), m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; scene.add(o); return o; }
function canvasTex(w, h, draw) { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; }
function buildSet() {
  const floorTex = canvasTex(1024, 1024, (g, w) => {
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
      const v = 158 + rnd() * 12; g.fillStyle = `rgb(${v},${v - 4},${v - 12})`; g.fillRect(i * 256, j * 256, 256, 256);
      for (let k = 0; k < 900; k++) { const s = 115 + rnd() * 85; g.fillStyle = `rgba(${s},${s - 5},${s - 14},.35)`; g.fillRect(i * 256 + rnd() * 254, j * 256 + rnd() * 254, 2, 2); }
      g.strokeStyle = 'rgba(120,115,105,.55)'; g.lineWidth = 2; g.strokeRect(i * 256, j * 256, 256, 256);
    }
  });
  floorTex.wrapS = floorTex.wrapT = THREE.RepeatWrapping; floorTex.repeat.set(12, 10);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(48, 40), new THREE.MeshStandardMaterial({ map: floorTex, roughness: 0.42 }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);
  box(60, 9, 0.3, 6, 4.5, -10, mat('#a89f90', 0.95)); box(60, 0.18, 0.06, 6, 0.09, -9.82, mat('#5d574e')); box(0.3, 9, 40, 15.5, 4.5, 8, mat('#9c9486', 0.95));
  const outlets = [['CORNER CAFE', -6, '#5b3a29', '#f3e3c3'], ['BURGER STOP', 0, '#a3261f', '#fff1d6'], ['FRESH JUICE', 6, '#2f6b3c', '#f2f8e4']];
  for (const [name, x, dark, light] of outlets) {
    box(5, 1.05, 0.8, x, 0.525, -6.6, mat(dark, 0.55)); box(5.2, 0.06, 0.95, x, 1.08, -6.6, mat('#e9e4da', 0.25));
    box(5.2, 0.7, 0.3, x, 3.15, -6.9, mat(dark, 0.5));
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(4.6, 0.58), new THREE.MeshBasicMaterial({ map: canvasTex(1024, 128, (g, w, h) => { g.fillStyle = dark; g.fillRect(0, 0, w, h); g.fillStyle = light; g.font = 'bold 92px Helvetica'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(name, w / 2, h / 2 + 4); }) }));
    sign.position.set(x, 3.15, -6.74); scene.add(sign);
    for (const s of [-2.55, 2.55]) box(0.14, 3.5, 0.3, x + s, 1.75, -6.9, mat(dark, 0.5));
    for (let i = -1; i <= 1; i++) {
      const menu = new THREE.Mesh(new THREE.PlaneGeometry(1.4, 0.85), new THREE.MeshBasicMaterial({ map: canvasTex(280, 170, (g, w, h) => { g.fillStyle = '#26221f'; g.fillRect(0, 0, w, h); g.fillStyle = light; for (let r = 0; r < 6; r++) { g.fillRect(16, 20 + r * 24, 90 + rnd() * 70, 8); g.fillRect(222, 20 + r * 24, 38, 8); } }) }));
      menu.position.set(x + i * 1.6, 2.25, -9.8); scene.add(menu);
    }
    box(4.6, 0.95, 0.6, x, 0.475, -9.4, mat('#9ba0a3', 0.35, { metalness: 0.5 }));
    box(0.34, 0.3, 0.28, x + 0.75, 1.26, -6.65, mat('#1e2022', 0.4)); box(0.9, 0.42, 0.5, x - 1.6, 1.32, -6.6, mat('#cfe0e4', 0.1, { transparent: true, opacity: 0.55 }));
  }
  const wood = mat('#b58a5c', 0.5), steel = mat('#5a5e61', 0.35, { metalness: 0.7 });
  for (const [x, z] of TABLES) { cyl(0.45, 0.05, x, 0.74, z, wood); cyl(0.04, 0.72, x, 0.36, z, steel); cyl(0.25, 0.03, x, 0.015, z, steel); }
  for (const [x, z, a] of CHAIRS) {
    const g = new THREE.Group(), m = mat('#3c4a57', 0.6); g.position.set(x, 0, z); g.rotation.y = a; scene.add(g);
    const add = (w, h, d, px, py, pz, mm) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mm); o.position.set(px, py, pz); o.castShadow = o.receiveShadow = true; g.add(o); };
    add(0.42, 0.04, 0.42, 0, 0.43, 0, m); add(0.42, 0.4, 0.04, 0, 0.68, -0.21, m);
    for (const sx of [-0.18, 0.18]) for (const sz of [-0.18, 0.18]) add(0.03, 0.42, 0.03, sx, 0.21, sz, steel);
  }
  for (const [x, z] of [[-10, -4.5], [10.6, 1.6], [2.9, -5.4]]) {
    cyl(0.28, 0.55, x, 0.275, z, mat('#e4e0d8', 0.6));
    for (let i = 0; i < 46; i++) { const l = new THREE.Mesh(new THREE.SphereGeometry(0.14, 6, 5), mat(i % 2 ? '#3f6b3a' : '#56844a', 0.9)); l.scale.set(1, 0.25, 0.5); l.position.set(x + (rnd() - .5) * 0.75, 0.7 + rnd() * 0.75, z + (rnd() - .5) * 0.75); l.rotation.set(rnd() * 3, rnd() * 3, rnd() * 3); l.castShadow = true; scene.add(l); }
  }
}
const TABLES = [[5, -2.6], [8, -2.9], [5.3, 0.3], [8.3, 0.1]];
const CHAIRS = TABLES.flatMap(([x, z]) => [[x - 0.78, z, Math.PI / 2], [x + 0.78, z, -Math.PI / 2]]);

// ---------- people
const manager = new THREE.LoadingManager();
manager.setURLModifier(u => /\.(tga|bmp)$/i.test(u) || (/\.(png|jpe?g)$/i.test(u) && !u.startsWith('assets/')) ? 'data:image/gif;base64,R0lGODlhAQABAAAAACw=' : u);
const fbx = new FBXLoader(manager), texLoader = new THREE.TextureLoader();
const rigs = {}, clips = {};
async function loadRig(name, texNames) {
  const o = await fbx.loadAsync(`assets/people/${name}.fbx`); const tex = {};
  for (const t of texNames) { const op = t.includes('opacity'); const x = await texLoader.loadAsync(`assets/people/${name}_${t}.${op ? 'png' : 'jpg'}`); x.colorSpace = THREE.SRGBColorSpace; x.anisotropy = 4; tex[t.replace('_color', '')] = x; }
  const conv = m => { const key = m.name in tex ? m.name : Object.keys(tex).find(k => m.name.toLowerCase().includes(k.split('_').slice(1).join('_'))) ?? Object.keys(tex)[0]; const op = key.includes('opacity');
    return new THREE.MeshStandardMaterial({ name: m.name, map: tex[key], roughness: 0.85, alphaTest: op ? 0.45 : 0, side: op ? THREE.DoubleSide : THREE.FrontSide }); };
  o.traverse(n => { if (n.isMesh) { n.material = Array.isArray(n.material) ? n.material.map(conv) : conv(n.material); n.castShadow = n.receiveShadow = true; n.frustumCulled = false; } });
  rigs[name] = o;
}
async function loadClip(name) {
  const c = (await fbx.loadAsync(`assets/anim/${name}.fbx`)).animations[0];
  c.tracks = c.tracks.filter(t => t.name.endsWith('.quaternion') || t.name === 'Bip01.position');
  const p = c.tracks.find(t => t.name === 'Bip01.position'), n = p.times.length, dist = p.values[(n - 1) * 3 + 2] - p.values[2];
  if (name.includes('walk')) for (let i = 0; i < n; i++) p.values[i * 3 + 2] -= dist * p.times[i] / p.times[n - 1];   // walk on the spot; we move the body
  clips[name] = { clip: c, speed: dist / 100 / c.duration };
}
const people = []; let nextId = 1;
class Person {
  constructor(rig, kind, pos, { speed = 1.2, idle, face = 0 } = {}) {
    this.id = nextId++; this.kind = kind; this.pos = { ...pos }; this.speed = speed; this.yaw = face; this.face = face; this.path = []; this.moving = 0; this.gone = false;
    this.obj = cloneRig(rigs[rig]); this.obj.scale.setScalar(0.01 * (0.97 + rnd() * 0.06)); scene.add(this.obj);
    const s = /Female/.test(rig) ? 'f' : 'm'; this.mixer = new THREE.AnimationMixer(this.obj);
    const play = n => { const a = this.mixer.clipAction(clips[n].clip); a.play(); a.time = rnd() * clips[n].clip.duration; return a; };
    this.idle = play(idle ?? `${s}_${['idle_neutral_01', 'idle_neutral_03', 'cell_phone_textmessage'][Math.floor(rnd() * 3)]}`);
    const w = `${s}_walk_${speed < 1.05 ? 'slow' : 'neutral'}_01`; this.walk = play(w); this.walkSpeed = clips[w].speed; this.walk.setEffectiveWeight(0);
    people.push(this); this.sync();
  }
  step(dt) {
    let want = this.face, go = false; const t = this.path[0];
    if (t) { const dx = t.x - this.pos.x, dz = t.z - this.pos.z, d = Math.hypot(dx, dz), m = this.speed * dt;
      if (d <= m) { this.pos.x = t.x; this.pos.z = t.z; this.path.shift(); t.then?.(); go = this.path.length > 0; } else { this.pos.x += dx / d * m; this.pos.z += dz / d * m; go = true; }
      if (d > 0.02) want = Math.atan2(dx, dz); }
    const turn = Math.atan2(Math.sin(want - this.yaw), Math.cos(want - this.yaw)); this.yaw += turn * Math.min(1, dt * 6);
    this.moving += ((go ? 1 : 0) - this.moving) * Math.min(1, dt * 7);
    this.walk.setEffectiveWeight(this.moving); this.idle.setEffectiveWeight(1 - this.moving); this.walk.timeScale = this.speed / this.walkSpeed;
    this.mixer.update(dt); this.sync();
  }
  sync() { this.obj.position.set(this.pos.x, 0, this.pos.z); this.obj.rotation.y = this.yaw; }
  leave() { this.gone = true; scene.remove(this.obj); this.mixer.stopAllAction(); }
}

// ---------- story: queue at BURGER STOP builds to a peak, then a faster service clears it
const FRONT = -5.75, GAP = 0.85, queue = []; const events = [];
const at = (t, f) => events.push({ t, f });
const slot = i => V(0.06 * Math.sin(i * 2.1), FRONT + i * GAP);
const requeue = () => queue.forEach((p, i) => { p.face = Math.PI; p.path = [slot(i)]; });
const pick = list => list[Math.floor(rnd() * list.length)];
function story() {
  const all = Object.keys(rigs).filter(n => !n.startsWith('Chef')); const bags = {};
  const any = (k = 'other') => { if (!bags[k]?.length) { bags[k] = [...all]; for (let i = all.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [bags[k][i], bags[k][j]] = [bags[k][j], bags[k][i]]; } } return bags[k].pop(); };
  new Person('Chef_Female_01', 'staff', V(0.9, -7.6)); new Person('Female_Adult_08', 'staff', V(-5.4, -7.6)); new Person('Male_Adult_12', 'staff', V(6.5, -7.6));
  [0, 1, 3, 4, 6].forEach(i => { const [x, z, a] = CHAIRS[i], r = any(); new Person(r, 'seated', V(x, z), { face: a, idle: `${/Female/.test(r) ? 'f' : 'm'}_sit_chair_idle_neutral_01` }); });
  for (let i = 0; i < 3; i++) { const p = new Person(any('queue'), 'queue', slot(i), { face: Math.PI }); queue.push(p); }
  for (const t of [1, 5, 9, 14, 18, 22, 27, 33, 41, 58, 74]) at(t, () => { const p = new Person(any('queue'), 'queue', V(-13, 2.5), { speed: 1.15 + rnd() * 0.2, face: Math.PI / 2 }); p.path = [{ ...V(-1.9, 2.5), then: () => { queue.push(p); requeue(); } }]; });
  for (const t of [11, 24, 37, 49, 56, 61, 66, 71, 76, 81, 86]) at(t, () => { const p = queue.shift(); if (!p) return; p.path = [V(1.3, FRONT + 0.25), V(1.5, 3.1), { ...V(14, 3.1), then: () => p.leave() }]; at(now + 1.2, requeue); });
  // cafe browsers: walk in, dwell, walk out
  [[0, -6.6, 21], [12, -5.3, 26], [30, -7.4, 18], [46, -6.2, 24], [63, -5.2, 20]].forEach(([t, x, stay]) => at(t, () => { const p = new Person(any(), 'browse', V(-13, 0.6), { speed: 1.1, face: Math.PI / 2 });
    p.path = [V(x, 0.6), { ...V(x, -5.7), then: () => { p.face = Math.PI; at(now + stay, () => { p.path = [V(x - 0.7, -0.4), { ...V(-14, -0.4), then: () => p.leave() }]; }); } }]; }));
  // passing traffic on the concourse: two lanes each way
  for (let t = -9, i = 0; t < 92; t += 2.6 + rnd() * 2.4, i++) { const lane = i % 4, right = lane < 2, z = [3.9, 4.6, 5.4, 6.1][lane];
    const spawn = adv => { const p = new Person(any('passing'), 'passing', V(right ? -14 + adv : 14 - adv, z), { speed: 1.22, face: right ? Math.PI / 2 : -Math.PI / 2 }); p.path = [{ ...V(right ? 15 : -15, z), then: () => p.leave() }]; };
    if (t < 0) spawn(-t * 1.22); else at(t, () => spawn(0)); }
}

// ---------- clock and output
let now = 0;
const overlay = document.createElement('canvas'); overlay.width = W; overlay.height = H; const og = overlay.getContext('2d');
const head = new THREE.Vector3();
const px = (x, y, z) => { head.set(x, y, z).project(camera); return [Math.round((head.x + 1) / 2 * W), Math.round((1 - head.y) / 2 * H)]; };
window.frameAt = (t, quality = 0.93) => {
  while (now < t - 1e-6) { now += STEP; for (const e of events.filter(e => e.t <= now)) { events.splice(events.indexOf(e), 1); e.f(); } for (const p of people) if (!p.gone) p.step(STEP); }
  for (let i = people.length - 1; i >= 0; i--) if (people[i].gone) people.splice(i, 1);
  renderer.render(scene, camera); og.drawImage(renderer.domElement, 0, 0);
  og.font = '600 30px Menlo, monospace'; og.fillStyle = '#fff'; og.strokeStyle = 'rgba(0,0,0,.75)'; og.lineWidth = 5; og.lineJoin = 'round';
  const s = Math.floor(t), clock = `12:${String(30 + Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
  for (const [txt, x, al] of [['CAM 03  FOOD COURT  (SIMULATED)', 32, 'left'], [clock, W - 32, 'right']]) { og.textAlign = al; og.strokeText(txt, x, 52); og.fillText(txt, x, 52); }
  return { jpg: overlay.toDataURL('image/jpeg', quality).split(',')[1], truth: { t: +t.toFixed(3), queue: queue.length, people: people.map(p => ({ id: p.id, kind: p.kind, x: +p.pos.x.toFixed(2), z: +p.pos.z.toFixed(2), foot: px(p.pos.x, 0, p.pos.z), head: px(p.pos.x, 1.72, p.pos.z) })) } };
};
window.project = px;
const list = await (await fetch('assets/people.json')).json();
await Promise.all([...Object.entries(list).map(([n, t]) => loadRig(n, t)), ...['m_idle_neutral_01', 'm_idle_neutral_03', 'f_idle_neutral_01', 'f_idle_neutral_03', 'm_cell_phone_textmessage', 'f_cell_phone_textmessage', 'm_sit_chair_idle_neutral_01', 'f_sit_chair_idle_neutral_01', 'm_walk_neutral_01', 'm_walk_slow_01', 'f_walk_neutral_01', 'f_walk_slow_01'].map(loadClip)]);
buildSet(); story(); window.ready = true;
