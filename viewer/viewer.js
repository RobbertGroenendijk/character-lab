import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const $ = (id) => document.getElementById(id);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const CHARACTERS = 'characters/';
const VERSION = new URL(import.meta.url).search; // ?v=..., added by tools/build_site.py
const { AttributeView, visualisers, tidy: brief, RAMP: SCALE } = await import('./attributes.js' + VERSION);
const { displayOptions } = await import('./display.js' + VERSION);
const { windows } = await import('./windows.js' + VERSION);
const { openModel, kindOf, FORMATS } = await import('./formats.js' + VERSION);

function say(text) {
  $('message').textContent = text || '';
  $('message').hidden = !text;
}

// ---------------------------------------------------------------- stage
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas: $('stage'), antialias: true });
} catch (e) {
  $('title').textContent = 'Not loaded';
  $('timeline').hidden = $('view-bar').hidden = $('app-bar').hidden = true;
  say('This browser has 3D graphics (WebGL) turned off. Turn on hardware acceleration or open the page in another browser.');
  throw e;
}
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();
// Two cameras: one with perspective, one without for the views along an axis.
const lens = new THREE.PerspectiveCamera(28, 1, 0.01, 200), flat = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.01, 200);
let camera = lens;
let W = 1, H = 1; // the viewport in CSS pixels
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;

const key = new THREE.DirectionalLight('#ffffff', 2.4);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
key.shadow.bias = -0.0005;
key.shadow.normalBias = 0.03;
const floor = new THREE.Mesh(new THREE.CircleGeometry(1, 48), new THREE.ShadowMaterial({ opacity: 0.45, depthWrite: false }));
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;

// Floor grid in real units: a bold line every `step` metres, a fine one every tenth of that.
// Lines are drawn about one pixel wide at any distance, and fade before they turn to noise.
const grid = new THREE.Mesh(new THREE.CircleGeometry(1, 64).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, side: THREE.DoubleSide,
  uniforms: { ink: { value: new THREE.Color(css('--ink')) }, every: { value: 1 }, gridOn: { value: 1 }, axesOn: { value: 1 }, u: { value: new THREE.Vector3(1, 0, 0) }, v: { value: new THREE.Vector3(0, 0, 1) }, inkU: { value: new THREE.Color() }, inkV: { value: new THREE.Color() }, middle: { value: new THREE.Vector2() }, reach: { value: 1 } },
  vertexShader: `
    uniform vec3 u; uniform vec3 v;
    varying vec2 at;
    void main() {
      vec4 world = modelMatrix * vec4(position, 1.0);
      at = vec2(dot(world.xyz, u), dot(world.xyz, v));
      gl_Position = projectionMatrix * viewMatrix * world;
    }`,
  fragmentShader: `
    uniform vec3 ink; uniform float every; uniform vec2 middle; uniform float reach; uniform float gridOn; uniform float axesOn; uniform vec3 inkU; uniform vec3 inkV;
    varying vec2 at;
    float lines(float size, float width) {
      vec2 cell = at / size, wide = fwidth(cell);
      vec2 near = abs(fract(cell - 0.5) - 0.5) / max(wide, vec2(1e-6));
      vec2 line = (1.0 - smoothstep(width - 0.5, width + 0.5, near)) * (1.0 - smoothstep(0.15, 0.5, wide));
      return max(line.x, line.y);
    }
    void main() {
      float fade = 1.0 - smoothstep(0.25, 1.0, distance(at, middle) / reach);
      float strength = max(lines(every, 0.9) * 0.5, lines(every * 0.1, 0.5) * 0.16) * gridOn;
      // the two world axes that lie in this plane
      vec2 axis = (1.0 - smoothstep(0.6, 1.6, abs(at) / max(fwidth(at), vec2(1e-6)))) * axesOn * 0.9;
      vec3 c = mix(ink, inkV, step(0.01, axis.x));
      c = mix(c, inkU, step(0.01, axis.y));
      gl_FragColor = vec4(c, max(strength, max(axis.x, axis.y)) * fade);
      #include <colorspace_fragment>
    }`,
}));
floor.renderOrder = 1;
scene.add(key, key.target, grid, floor);

// ---------------------------------------------------------------- state
let model = null;      // { group, meshes, bones, clips, mixer, action, size, overlay }
let view = 'shaded';
let selected = null;   // the highlighted bone
let playing = !matchMedia('(prefers-reduced-motion: reduce)').matches;
let request = 0;
const clock = new THREE.Clock();

// ---------------------------------------------------------------- loading
async function show(row, source) {
  const id = ++request;
  say('Loading ' + row.Title);
  let opened;
  try {
    opened = await openModel(source, { renderer, late: () => { if (id === request) showMissing(opened?.missing); } });
  } catch (e) {
    console.error(e);
    if (id === request) {
      if (!model) $('title').textContent = 'Not loaded';
      // without its pictures a model still opens, so those are not what it needs
      const lost = [...(e.missing ?? [])].filter((n) => !/\.(png|jpe?g|webp|ktx2|tga|avif)$/i.test(n)), format = FORMATS[kindOf(source.main?.name ?? source.url)]?.name;
      say(lost.length ? `${row.Title} needs ${lost.slice(0, 3).join(', ')}${lost.length > 3 ? ' and more' : ''}. Choose those files together with it.` : `${row.Title} could not be opened as ${format}. Export it again and try once more.`);
    }
    return false;
  }
  if (id !== request) return false;
  const { group, buffer, kind } = opened;

  const meshes = [];
  let points = 0;
  group.traverse((o) => { if (o.isMesh) meshes.push(o); else if (o.isPoints || o.isLine) points += o.geometry.attributes.position?.count ?? 0; });
  if (!meshes.length && !points) {
    say(`${row.Title} has nothing in it to show.`);
    return false;
  }

  clear();
  // FBXLoader makes a copy of a bone for every mesh that uses it, nested inside the first. Keep one of each.
  const outer = (b) => { while (b.ID !== undefined && b.parent?.isBone && b.parent.ID === b.ID) b = b.parent; return b; };
  for (const { skeleton } of meshes) if (skeleton) skeleton.bones = skeleton.bones.map(outer);
  const bones = [];
  group.traverse((o) => { if (o.isBone && outer(o) === o) bones.push(o); });
  const copies = [];
  group.traverse((o) => { if (o.isBone && outer(o) !== o) copies.push(o); });
  for (const o of copies) o.removeFromParent();
  for (const mesh of meshes) {
    mesh.castShadow = mesh.receiveShadow = true;
    mesh.frustumCulled = false;
    mesh.userData.shaded = each(mesh.material, standard);
    mesh.userData.colors = mesh.geometry.getAttribute('color') ?? null;
    mesh.material = mesh.userData.shaded;
  }
  scene.add(group);

  const clips = opened.clips.filter((c) => c.duration > 0.01);
  selected = null;
  model = { title: row.Title, kind, file: (source.main?.name ?? source.url).split('/').pop().split('?')[0], unitless: opened.unitless, group, buffer, meshes, bones, clips, mixer: new THREE.AnimationMixer(group), action: null, overlay: overlayFor(bones) };
  scene.add(model.overlay.group);
  group.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(group);
  frame(box);
  model.fps = rateOf(clips);

  let tris = 0;
  for (const { geometry: g } of meshes) tris += (g.index ? g.index.count : g.attributes.position.count) / 3;
  $('title').textContent = row.Title;
  $('grid').textContent = model.grid;
  $('facts').textContent = `${+model.extent.y.toPrecision(3)} ${model.unitless ? 'units' : 'm'} tall, ` +
    `${tris || !points ? Math.round(tris).toLocaleString('en') + ' triangles' : points.toLocaleString('en') + ' points'}, ${bones.length ? bones.length + (bones.length > 1 ? ' bones' : ' bone') : 'no skeleton'}`;
  showMissing(opened.missing);
  document.title = `${row.Title} in the character viewer`;

  fillLabels();
  fillClips(row.DefaultClip);
  ghost.opacity = meshes.length > 20 ? 0.07 : 0.35; // many separate plates overlap
  for (const b of $('views').children) {
    if (/bones|weights/.test(b.dataset.view)) b.hidden = !bones.length;
    if (b.hidden && b.dataset.view === view) view = 'shaded';
  }
  setView(view);
  say('');
  return true;
}

function showMissing(names) {
  $('missing').hidden = !names?.size;
  if (names?.size) $('missing').textContent = `Not found: ${[...names].slice(0, 3).join(', ')}${names.size > 3 ? ` and ${names.size - 3} more` : ''}`;
}

const each = (m, fn) => (Array.isArray(m) ? m.map(fn) : fn(m));

function standard(m) {
  for (const t of [m.map, m.normalMap]) if (t) t.anisotropy = 8; // keeps fine lines sharp at an angle
  if (m.isMeshStandardMaterial) return Object.assign(m, { polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }); // glTF brings the real thing
  return new THREE.MeshStandardMaterial({
    name: m.name, color: m.color, map: m.map, normalMap: m.normalMap, vertexColors: m.vertexColors,
    polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, // room for wires on top
    emissive: m.emissive, emissiveIntensity: m.emissiveIntensity, emissiveMap: m.emissiveMap,
    transparent: m.transparent, opacity: m.opacity, alphaTest: m.alphaTest, side: m.side, flatShading: m.flatShading,
    metalness: /metal/i.test(m.name) ? 0.85 : 0, // these formats have no field for it, so it goes by the name
    roughness: m.shininess ? THREE.MathUtils.clamp(1 - Math.sqrt(m.shininess) / 10, 0.05, 1) : 0.8,
  });
}

function clear() {
  if (!model) return;
  model.mixer.stopAllAction();
  scene.remove(model.group, model.overlay.group);
  const drop = (m) => { for (const v of Object.values(m)) if (v?.isTexture) v.dispose(); m.dispose(); };
  for (const mesh of model.meshes) { mesh.userData.wire?.geometry.dispose(); mesh.userData.lines?.geometry.dispose(); mesh.geometry.dispose(); mesh.skeleton?.dispose(); each(mesh.userData.shaded, drop); if (mesh.userData.unlit) each(mesh.userData.unlit, (m) => m.dispose()); }
  model.overlay.group.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
  model = null;
}

const metres = (m) => (m >= 1 ? `${+m.toFixed(2)} m` : m >= 0.01 ? `${+(m * 100).toFixed(1)} cm` : `${+(m * 1000).toFixed(2)} mm`);

function frame(box) {
  const size = box.getSize(new THREE.Vector3());
  const mid = box.getCenter(new THREE.Vector3());
  const r = Math.max(size.x, size.y, size.z);
  Object.assign(model, { size: r, mid, box, extent: size });
  floor.position.set(mid.x, box.min.y, mid.z);
  floor.scale.setScalar(r * 4);
  // One metre suits anything from a child to a horse; go up or down tenfold beyond that.
  const step = 10 ** Math.round(Math.log10(r / 1.8));
  grid.material.uniforms.every.value = step;
  const length = model.unitless ? (n) => `${+n.toPrecision(2)} unit` : metres;
  model.grid = `${length(step)} grid, fine lines ${length(step / 10)}`;
  key.position.set(mid.x + r * 1.1, mid.y + r * 2, mid.z + r * 1.5);
  key.target.position.copy(mid);
  Object.assign(key.shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: r * 0.1, far: r * 6 });
  key.shadow.camera.updateProjectionMatrix();
  setCamera(cam);
}

// ---------------------------------------------------------------- cameras
// Each view along an axis looks from that side, without perspective.
const SIDES = { top: [0, 1, 0], bottom: [0, -1, 0], front: [0, 0, 1], back: [0, 0, -1], right: [1, 0, 0], left: [-1, 0, 0] };
const AXES = { x: '#f0556a', y: '#8ccf3f', z: '#4c96f5' };
let cam = 'persp', half = 1;
let moved = false; // once the reader has moved the camera, a resize leaves it alone
orbit.addEventListener('start', () => { moved = true; });

function setCamera(next) {
  cam = next;
  const side = SIDES[cam];
  camera = side ? flat : lens;
  orbit.object = camera;
  // Turning would leave the axis, so in these views a drag moves instead.
  orbit.enableRotate = !side;
  orbit.mouseButtons.LEFT = side ? THREE.MOUSE.PAN : THREE.MOUSE.ROTATE;
  orbit.touches.ONE = side ? THREE.TOUCH.PAN : THREE.TOUCH.ROTATE;
  for (const b of $('cams').querySelectorAll('button')) {
    const on = b.dataset.cam === cam;
    b.setAttribute('aria-checked', on);
    if (on) $('cam').firstElementChild.textContent = b.firstChild.textContent;
  }
  layGrid(side);
  home();
}

function layGrid(side) {
  const { u, v, inkU, inkV } = grid.material.uniforms;
  const n = side ? side.findIndex((x) => x) : 1, [a, b] = [[2, 1], [0, 2], [0, 1]][n]; // the two axes in the plane
  u.value.set(0, 0, 0).setComponent(a, 1);
  v.value.set(0, 0, 0).setComponent(b, 1);
  inkU.value.set(AXES['xyz'[a]]);
  inkV.value.set(AXES['xyz'[b]]);
  if (!model) return;
  const { mid, box, size: r } = model;
  grid.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...(side ?? [0, 1, 0])));
  grid.position.set(mid.x, box.min.y, mid.z);
  if (side && cam !== 'top') { grid.position.copy(mid); grid.position.setComponent(n, side[n] > 0 ? box.min.getComponent(n) - r * 0.02 : box.max.getComponent(n) + r * 0.02); }
  grid.scale.setScalar(r * (side ? 8 : 5));
  grid.material.uniforms.reach.value = grid.scale.x;
  grid.material.uniforms.middle.value.set(mid.getComponent(a), mid.getComponent(b));
}

/** Puts the whole model in view. */
function home() {
  moved = false;
  if (!model) return shape();
  const { mid, extent: e, size: r } = model, side = SIDES[cam];
  orbit.target.copy(mid);
  const room = H / Math.max(H - 104, H * 0.6); // stay between the buttons and the text
  if (side) {
    const n = side.findIndex((x) => x), wide = n === 0 ? e.z : e.x, tall = n === 1 ? e.z : e.y;
    half = Math.max(tall * room, wide * H / W * 1.1) * 0.5;
    flat.zoom = 1;
    flat.near = r * 0.01; flat.far = r * 20;
    flat.position.set(...side).multiplyScalar(r * 5).add(mid);
    orbit.minDistance = 0; orbit.maxDistance = Infinity;
    orbit.minZoom = 0.2; orbit.maxZoom = 60;
  } else {
    const tan = Math.tan(THREE.MathUtils.degToRad(lens.fov / 2));
    const wide = e.x * 0.92 + e.z * 0.38; // as seen from the starting angle
    const d = Math.max(e.y * 0.5 / tan * room, wide * 0.5 / (tan * W / H) * 1.12) + e.z * 0.45;
    lens.position.set(mid.x + d * 0.38, mid.y + d * 0.14, mid.z + d * 0.92);
    lens.near = d / 100; lens.far = d * 20 + r * 10;
    orbit.minDistance = d * 0.08; orbit.maxDistance = d * 4;
  }
  shape();
  orbit.update();
}
function shape() {
  lens.aspect = W / H;
  lens.updateProjectionMatrix();
  Object.assign(flat, { left: -half * W / H, right: half * W / H, top: half, bottom: -half });
  flat.updateProjectionMatrix();
}

// The small axis cross. Its ends open the view from that side.
const balls = Object.entries({ x: 'right', y: 'top', z: 'front', '-x': 'left', '-y': 'bottom', '-z': 'back' }).map(([name, side]) => {
  const NS = 'http://www.w3.org/2000/svg', letter = name.at(-1), g = document.createElementNS(NS, 'g');
  const make = (tag, set) => { const o = document.createElementNS(NS, tag); for (const k in set) o.setAttribute(k, set[k]); g.append(o); return o; };
  const minus = name.length > 1;
  const line = minus ? null : make('line', { stroke: AXES[letter], 'stroke-width': 2 });
  const ball = make('circle', { r: minus ? 5 : 8, fill: AXES[letter], 'fill-opacity': minus ? 0.35 : 1 });
  const text = minus ? null : make('text', {});
  if (text) text.textContent = letter.toUpperCase();
  g.onclick = () => setCamera(cam === side ? 'persp' : side);
  return { g, line, ball, text, dir: new THREE.Vector3(...SIDES[side]) };
});
const facing = new THREE.Quaternion();
function updateGnomon() {
  if (camera.quaternion.equals(facing) && $('gnomon').childElementCount) return;
  facing.copy(camera.quaternion);
  const back = facing.clone().invert();
  for (const b of balls) {
    const v = b.at = b.dir.clone().applyQuaternion(back), x = v.x * 29, y = -v.y * 29;
    for (const [k, n] of [['cx', x], ['cy', y]]) b.ball.setAttribute(k, n);
    b.line?.setAttribute('x2', x); b.line?.setAttribute('y2', y);
    b.text?.setAttribute('x', x); b.text?.setAttribute('y', y);
  }
  $('gnomon').replaceChildren(...[...balls].sort((a, b) => a.at.z - b.at.z).map((b) => b.g));
}

// ---------------------------------------------------------------- skeleton overlay
const disc = (() => {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  g.fillStyle = '#fff';
  g.arc(32, 32, 31, 0, Math.PI * 2);
  g.fill();
  return new THREE.CanvasTexture(c);
})();
function overlayFor(bones) {
  const pairs = bones.filter((b) => bones.includes(b.parent)).map((b) => [b.parent, b]);
  const attr = (n) => new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  const flat = { depthTest: false, transparent: true };
  const round = { ...flat, map: disc, alphaTest: 0.3, sizeAttenuation: false };
  const lines = new THREE.LineSegments(attr(pairs.length * 2), new THREE.LineBasicMaterial(flat));
  const dots = new THREE.Points(attr(bones.length), new THREE.PointsMaterial({ ...round, size: 11 }));
  const accent = css('--accent');
  const picked = new THREE.Points(attr(1), new THREE.PointsMaterial({ ...round, color: accent, size: 18 }));
  // The highlighted bone is drawn as a solid shape towards each of its children.
  const most = Math.max(0, ...bones.map((b) => b.children.filter((c) => c.isBone).length));
  const shapes = new THREE.InstancedMesh(boneShape(), new THREE.MeshBasicMaterial({ ...flat, color: accent, opacity: 0.9 }), Math.max(most, 1));
  const group = new THREE.Group();
  group.add(lines, shapes, dots, picked);
  group.children.forEach((o, i) => { o.renderOrder = 10 + i; o.frustumCulled = false; });
  return { group, lines, dots, picked, shapes, pairs };
}

// A four-sided spike from y = 0 to y = 1, widest near its start.
function boneShape() {
  const w = 0.07, y = 0.14;
  const ring = [[w, y, 0], [0, y, w], [-w, y, 0], [0, y, -w]];
  const points = ring.flatMap((a, i) => { const b = ring[(i + 1) % 4]; return [0, 0, 0, ...a, ...b, 0, 1, 0, ...b, ...a]; });
  return new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(points, 3));
}

const p = new THREE.Vector3(), q = new THREE.Vector3();
const UP = new THREE.Vector3(0, 1, 0), turn = new THREE.Quaternion(), size = new THREE.Vector3(), place = new THREE.Matrix4();
function updateOverlay() {
  const { group, lines, dots, picked, shapes, pairs } = model.overlay;
  if (!group.visible) return;
  const put = (o, i, bone) => { p.setFromMatrixPosition(bone.matrixWorld); o.geometry.attributes.position.setXYZ(i, p.x, p.y, p.z); };
  pairs.forEach(([a, b], i) => { put(lines, i * 2, a); put(lines, i * 2 + 1, b); });
  model.bones.forEach((b, i) => put(dots, i, b));
  picked.visible = !!selected;
  if (selected) put(picked, 0, selected);
  for (const o of [lines, dots, picked]) o.geometry.attributes.position.needsUpdate = true;

  shapes.count = 0;
  if (selected && view === 'bones') {
    p.setFromMatrixPosition(selected.matrixWorld);
    for (const child of selected.children) {
      if (!child.isBone) continue;
      q.setFromMatrixPosition(child.matrixWorld).sub(p);
      const length = q.length();
      if (length < 1e-6) continue;
      turn.setFromUnitVectors(UP, q.divideScalar(length));
      shapes.setMatrixAt(shapes.count++, place.compose(p, turn, size.setScalar(length)));
    }
    shapes.instanceMatrix.needsUpdate = true;
  }
}

// ---------------------------------------------------------------- bone names
// Each name sits beside its joint. When names would overlap, one moves to a row
// above or below, or further out, and gets a line back to its joint. It returns once there
// is room again. A name with no free spot hides until you zoom in.
const ROW = 22, GAP = 12;
const SPOTS = [[0, 0], [1, 0], [-1, 0], [0, 60], [1, 60], [-1, 60], [0, 110], [2, 0], [-2, 0], [2, 60], [-2, 60], [3, 60], [-3, 60]]
  .map(([row, out]) => ({ row, out }));
let labels = [];

function fillLabels() {
  labels = model.bones.map((bone) => {
    const el = document.createElement('button');
    el.textContent = bone.name;
    el.onclick = () => select(selected === bone ? null : bone);
    return { bone, el, side: 0, spot: SPOTS[0], wait: 0, dx: 0, dy: 0, shown: false };
  });
  $('labels').replaceChildren(...labels.map((l) => l.el));
}

function updateLabels() {
  const on = !!model?.overlay.group.visible;
  const named = on && display.opt.names;
  $('labels').hidden = !named;
  $('leads').toggleAttribute('hidden', !named);
  if (!named) { for (const l of labels) l.shown = false; return; }
  // Sizes can only be read while the names are on the page.
  if (labels.length && !labels[0].width) for (const l of labels) l.width = l.el.offsetWidth;
  const top = 2, bottom = H - 2;
  p.copy(model.mid).project(camera);
  const middle = (p.x + 1) / 2 * W;
  // Names stay clear of the text and the axis cross in the corners.
  const taken = [];
  if (display.opt.info) taken.push({ left: $('info').offsetLeft - 4, up: $('info').offsetTop - 2, right: W, down: H });
  for (const { offsetLeft: x, offsetWidth: w, offsetHeight: h } of $('view-bar').querySelectorAll('.holder')) taken.push({ left: x + 8, up: 0, right: x + w + 8, down: h + 10 });
  if (display.opt.gnomon) taken.push({ left: 0, up: H - 88, right: 88, down: H });
  let leads = '';
  // The highlighted bone picks its place first.
  const order = selected ? [...labels].sort((a, b) => (b.bone === selected) - (a.bone === selected)) : labels;
  for (const l of order) {
    p.setFromMatrixPosition(l.bone.matrixWorld).project(camera);
    const x = (p.x + 1) / 2 * W, y = (1 - p.y) / 2 * H;
    const wasShown = l.shown;
    l.shown = false;
    if (p.z < 1 && x > 0 && x < W && (view === 'bones' || l.bone === selected)) {
      const outward = x < middle - 6 ? -1 : 1;
      const box = (side, spot) => {
        const left = side > 0 ? x + GAP + spot.out : x - GAP - spot.out - l.width, up = y + spot.row * ROW - ROW / 2;
        return { left, up, right: left + l.width, down: up + ROW, side, spot };
      };
      const free = (b) => b.left > 2 && b.right < W - 2 && b.up > top && b.down < bottom &&
        !taken.some((t) => b.left < t.right + 3 && b.right + 3 > t.left && b.up < t.down && b.down > t.up);
      // Keep last frame's spot while it is free, so names do not jump about during an animation.
      let b = wasShown && l.side === outward ? box(l.side, l.spot) : null;
      if (b && l.spot !== SPOTS[0]) {
        const home = box(outward, SPOTS[0]);
        l.wait = free(home) ? l.wait + 1 : 0;
        if (l.wait > 20) b = home;
      }
      if (!b || !free(b)) {
        b = null;
        for (const side of [outward, -outward]) for (const spot of SPOTS) if (!b) { const c = box(side, spot); if (free(c)) b = c; }
      }
      if (b) {
        taken.push(b);
        const dx = b.left - x, dy = b.up - y, ease = wasShown ? 0.25 : 1;
        l.dx += (dx - l.dx) * ease;
        l.dy += (dy - l.dy) * ease;
        if (b.spot !== l.spot) l.wait = 0;
        Object.assign(l, { shown: true, side: b.side, spot: b.spot });
        l.el.style.transform = `translate(${(x + l.dx).toFixed(1)}px, ${(y + l.dy).toFixed(1)}px)`;
        l.rect = { left: x + l.dx, up: y + l.dy, right: x + l.dx + l.width, down: y + l.dy + ROW };
        const near = l.dx + l.width / 2 > 0 ? x + l.dx : x + l.dx + l.width;
        if (l.spot !== SPOTS[0]) leads += `M${x.toFixed(1)} ${y.toFixed(1)}L${near.toFixed(1)} ${(y + l.dy + ROW / 2).toFixed(1)}`;
      }
    }
    if (l.shown !== wasShown) l.el.classList.toggle('shown', l.shown);
  }
  $('leads').firstElementChild.setAttribute('d', leads);
}

function select(bone) {
  selected = bone;
  for (const l of labels) l.el.setAttribute('aria-pressed', l.bone === bone);
  setView(view);
}

// ---------------------------------------------------------------- views
// The wireframe sits on a dark body, so only the lines on the near side show.
const wire = new THREE.MeshBasicMaterial({ toneMapped: false, wireframe: true, transparent: true, opacity: 0.55 });
const solid = new THREE.MeshStandardMaterial({ color: '#3a3b3e', roughness: 0.9, polygonOffset: true, polygonOffsetFactor: 1.5, polygonOffsetUnits: 2 });
function wireOver(mesh) {
  if (!mesh.userData.wire) {
    const g = mesh.geometry, plain = new THREE.BufferGeometry();
    for (const k of ['position', 'skinIndex', 'skinWeight']) if (g.attributes[k]) plain.setAttribute(k, g.attributes[k]);
    plain.setIndex(g.index);
    Object.assign(plain, { morphAttributes: g.morphAttributes, morphTargetsRelative: g.morphTargetsRelative });
    const w = mesh.userData.wire = mesh.isSkinnedMesh ? new THREE.SkinnedMesh(plain, wire) : new THREE.Mesh(plain, wire);
    if (mesh.isSkinnedMesh) w.bind(mesh.skeleton, mesh.bindMatrix);
    w.morphTargetInfluences = mesh.morphTargetInfluences;
    w.frustumCulled = false;
    mesh.add(w);
  }
  return mesh.userData.wire;
}
const ghost = new THREE.MeshStandardMaterial({ color: '#ffffff', transparent: true, opacity: 0.35, depthWrite: false, roughness: 1 });
const heat = new THREE.MeshBasicMaterial({ vertexColors: true, toneMapped: false });
const clay = new THREE.MeshStandardMaterial({ color: '#b5b2ae', roughness: 0.75, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
const unlit = (m) => new THREE.MeshBasicMaterial({ color: m.color, map: m.map ?? m.emissiveMap, vertexColors: m.vertexColors, transparent: m.transparent, opacity: m.opacity, side: m.side });

function setView(next) {
  if (view === 'attr' && next !== 'attr') attributes.hide();
  view = next;
  for (const b of $('views').querySelectorAll('button')) {
    const on = b.dataset.view === view;
    b.setAttribute('aria-checked', on);
    if (on) $('view').firstElementChild.textContent = b.firstChild.textContent;
  }
  if (view === 'attr') panels.open('attributes'); else panels.close('attributes');
  if (!model) return;
  const ink = display.ink();
  wire.color.set(css('--ink'));
  wire.opacity = view === 'wire' ? 0.55 : 0.16;
  ghost.color.set(ink);
  // The all-bones weight view is pale, so its joints are drawn dark.
  const { lines, dots, group } = model.overlay;
  lines.material.color.set(ink);
  dots.material.color.set(view === 'weights' && !selected ? '#2e2e2e' : ink);
  group.visible = view === 'bones' || view === 'weights';
  lines.visible = view === 'bones';
  dots.material.opacity = view === 'weights' ? 0.75 : 1;
  $('hint').hidden = view !== 'weights' || !!selected;
  if (view === 'attr') showAttributes();
  for (const mesh of model.meshes) {
    const g = mesh.geometry;
    if (view === 'weights') g.setAttribute('color', weightColors(mesh));
    else if (mesh.userData.colors) g.setAttribute('color', mesh.userData.colors);
    else g.deleteAttribute('color');
    if (view === 'unlit') mesh.userData.unlit ??= each(mesh.userData.shaded, unlit);
    const wired = view === 'wire' || view === 'shadedwire';
    const m = { wire: solid, clay, bones: ghost, weights: heat, attr: attributes.lines ? solid : attributes.skin }[view];
    if (wired || mesh.userData.wire) wireOver(mesh).visible = wired;
    // A mesh with several materials needs one entry per material slot.
    if (view === 'unlit') mesh.material = mesh.userData.unlit;
    else mesh.material = !m ? mesh.userData.shaded : Array.isArray(mesh.userData.shaded) ? mesh.userData.shaded.map(() => m) : m;
    mesh.castShadow = view !== 'wire';
  }
}

// ---------------------------------------------------------------- attributes
// The menu is filled from the file: standard layers and whatever a program stored under its own name.
const attributes = new AttributeView();
let legend = null;
function showAttributes() {
  if (attributes.model !== model) {
    try { attributes.load(model); } catch (e) { console.error(e); attributes.list = []; attributes.attr = null; }
    const groups = new Map();
    attributes.list.forEach((a, i) => {
      if (!groups.has(a.group)) groups.set(a.group, Object.assign(document.createElement('optgroup'), { label: a.group }));
      groups.get(a.group).append(new Option(a.name, i));
    });
    $('attr').replaceChildren(...groups.values());
  }
  if (!attributes.attr) { $('readout').textContent = 'This file has no attributes to show.'; return; }
  if (!attributes.how) fillVisualisers();
  drawAttribute();
}
function fillVisualisers() {
  const ways = visualisers(attributes.attr);
  $('vis').replaceChildren(...ways.map(([id, label]) => new Option(label, id)));
  $('vis').disabled = ways.length < 2;
  attributes.how = ways[0][0];
}
function drawAttribute() {
  legend = attributes.show(attributes.attr, attributes.how);
  $('range').hidden = legend.kind !== 'range';
  $('values').hidden = legend.kind !== 'values';
  if (legend.kind === 'range') fitRange();
  if (legend.kind === 'values') {
    const most = 60;
    $('values').replaceChildren(...legend.items.slice(0, most).map(({ value, colour }) => {
      const li = document.createElement('li'), chip = document.createElement('i');
      chip.style.background = `rgb(${colour.map((c) => Math.round(c * 255)).join()})`;
      li.append(chip, brief(value) || '(empty)');
      return li;
    }));
    if (legend.items.length > most) $('values').append(Object.assign(document.createElement('li'), { textContent: `and ${(legend.items.length - most).toLocaleString('en')} more` }));
  }
  $('readout').textContent = attributes.about(attributes.attr) + '. Tap the model to read a value.';
}
function fitRange() {
  $('low').value = brief(legend.low);
  $('high').value = brief(legend.high);
  attributes.range(legend.low, legend.high);
}
$('ramp').style.background = `linear-gradient(to right, ${SCALE.join()})`;
$('attr').onchange = (e) => { attributes.attr = attributes.list[e.target.value]; fillVisualisers(); setView('attr'); };
$('vis').onchange = (e) => { attributes.how = e.target.value; setView('attr'); };
$('low').oninput = $('high').oninput = () => {
  const low = $('low').valueAsNumber, high = $('high').valueAsNumber;
  if (low <= high) attributes.range(low, high);
};
$('fit').onclick = fitRange;

const caster = new THREE.Raycaster();
function readValue(e) {
  if (!attributes.attr) return;
  caster.setFromCamera(new THREE.Vector2(e.offsetX / W * 2 - 1, 1 - e.offsetY / H * 2), camera);
  for (const mesh of model.meshes) if (mesh.isSkinnedMesh) mesh.boundingSphere = null; // the pose may have changed
  const hit = caster.intersectObjects(model.meshes.filter((m) => m.visible), false)[0];
  $('readout').textContent = hit ? attributes.probe(hit) : attributes.about(attributes.attr) + '. Tap the model to read a value.';
}

// One bone picked: cold to hot by its weight. None picked: every bone gets its own
// colour, blended by weight, so hard edges and stray vertices stand out.
const RAMP = ['#27348b', '#1f9fb4', '#7ccf5a', '#ffd23f', '#e5322d'].map((c) => new THREE.Color(c));
function weightColors(mesh) {
  const { skinIndex, skinWeight, position } = mesh.geometry.attributes;
  const chosen = selected;
  const at = mesh.skeleton.bones.indexOf(chosen);
  const own = mesh.skeleton.bones.map((b) => model.bones.indexOf(b)).map((i) => new THREE.Color().setHSL((i * 0.618) % 1, 0.7, i % 2 ? 0.45 : 0.65));
  const out = new Float32Array(position.count * 3);
  const c = new THREE.Color();
  for (let v = 0; v < position.count; v++) {
    if (chosen) {
      let w = 0;
      for (let k = 0; k < 4; k++) if (skinIndex.getComponent(v, k) === at) w += skinWeight.getComponent(v, k);
      const x = THREE.MathUtils.clamp(w, 0, 1) * (RAMP.length - 1), i = Math.min(Math.floor(x), RAMP.length - 2);
      c.copy(RAMP[i]).lerp(RAMP[i + 1], x - i);
    } else {
      c.setRGB(0, 0, 0);
      for (let k = 0; k < 4; k++) {
        const o = own[skinIndex.getComponent(v, k)], w = skinWeight.getComponent(v, k);
        if (o) { c.r += o.r * w; c.g += o.g * w; c.b += o.b * w; }
      }
    }
    c.toArray(out, v * 3);
  }
  return new THREE.BufferAttribute(out, 3);
}

// Tap a name or a joint to highlight its bone, tap it again or tap elsewhere to clear.
// Names let the pointer through, so dragging across them still turns the character.
let down = null;
renderer.domElement.addEventListener('pointerdown', (e) => { down = e.isPrimary ? [e.clientX, e.clientY] : null; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!model || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
  if (view === 'attr') return readValue(e);
  if (!model.overlay.group.visible) return;
  const hit = labels.find((l) => l.shown && e.offsetX > l.rect.left - 4 && e.offsetX < l.rect.right + 4 && e.offsetY > l.rect.up && e.offsetY < l.rect.down);
  let best = hit?.bone ?? null, near = 26;
  if (!hit) for (const b of model.bones) {
    p.setFromMatrixPosition(b.matrixWorld).project(camera);
    const d = Math.hypot((p.x + 1) / 2 * W - e.offsetX, (1 - p.y) / 2 * H - e.offsetY);
    if (d < near) { near = d; best = b; }
  }
  select(best === selected ? null : best);
});

// ---------------------------------------------------------------- animation
const clipName = (c) => c.name.split('|').pop();

// Frames per second the file was made at, from the distance between its keys.
function rateOf(clips) {
  let gap = Infinity;
  for (const c of clips) for (const { times: t } of c.tracks) for (let i = 1; i < Math.min(t.length, 50); i++) if (t[i] - t[i - 1] > 1e-3) gap = Math.min(gap, t[i] - t[i - 1]);
  return [24, 25, 30, 48, 50, 60, 120].find((f) => Math.abs(1 / gap - f) < 0.3) ?? 30;
}

function fillClips(preferred) {
  const { clips } = model, none = !clips.length;
  $('clips').replaceChildren(...(none ? [new Option('No animation', '')] : clips.map((c, i) => new Option(clipName(c), i))));
  for (const el of $('timeline').querySelectorAll('button, input, select')) el.disabled = none;
  const first = clips.find((c) => clipName(c) === preferred) ?? clips[0];
  if (first) playClip(first, 0); else { frames = 0; $('time').value = $('frame').value = 0; $('length').textContent = ''; drawRuler(); }
}
$('clips').onchange = (e) => { setPlaying(true); playClip(model.clips[e.target.value]); };

let frames = 0; // the last frame of the clip on show
function playClip(clip, fade = 0.25) {
  const next = model.mixer.clipAction(clip);
  if (next !== model.action) {
    next.reset().play();
    if (model.action && fade) next.crossFadeFrom(model.action, fade); else model.action?.stop();
    model.action = next;
  }
  frames = Math.max(1, Math.round(clip.duration * model.fps));
  $('time').max = $('frame').max = frames;
  $('length').textContent = `of ${frames}, ${model.fps} fps`;
  $('clips').value = model.clips.indexOf(clip);
  drawRuler();
  showTime();
}
function showTime() {
  const at = model.action.time * model.fps;
  $('time').value = at;
  if (document.activeElement !== $('frame')) $('frame').value = Math.round(at);
}

function setPlaying(on) {
  playing = on;
  $('play').classList.toggle('on', on);
  $('play').setAttribute('aria-label', on ? 'Pause' : 'Play');
}

/** Stops on a frame. */
function goTo(frame) {
  if (!model?.action) return;
  setPlaying(false);
  // Finish any crossfade so scrubbing shows only the chosen clip.
  for (const c of model.clips) { const a = model.mixer.clipAction(c); if (a !== model.action) a.stop(); }
  model.action.stopFading().setEffectiveWeight(1);
  frame = THREE.MathUtils.clamp(Math.round(frame) || 0, 0, frames);
  model.action.time = Math.min(frame / model.fps, model.action.getClip().duration * 0.99999);
  model.mixer.update(0);
  showTime();
}
const step = (by) => goTo((Math.round($('time').valueAsNumber) + by + frames + 1) % (frames + 1));
$('play').onclick = () => setPlaying(!playing);
$('first').onclick = () => goTo(0);
$('last').onclick = () => goTo(frames);
$('back').onclick = () => step(-1);
$('next').onclick = () => step(1);
$('time').oninput = (e) => goTo(e.target.valueAsNumber);
$('frame').onchange = (e) => { const f = e.target.valueAsNumber; e.target.blur(); goTo(f); };
$('frame').onkeydown = (e) => { if (e.key === 'Enter') e.target.blur(); };

// Frame numbers along the timeline, as many as fit.
function drawRuler() {
  const c = $('ruler'), g = c.getContext('2d'), k = Math.min(devicePixelRatio, 2), w = c.clientWidth, h = c.clientHeight;
  c.width = w * k; c.height = h * k;
  g.scale(k, k);
  if (!frames) return;
  const inset = (matchMedia('(pointer: coarse)').matches ? 14 : 8) / 2; // half the playhead
  const x = (f) => inset + f / frames * (w - inset * 2);
  const by = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find((n) => n / frames * w > 44) ?? frames;
  const fine = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].find((n) => n / frames * w > 5 && by % n === 0) ?? by;
  g.font = '11px system-ui, sans-serif';
  g.strokeStyle = g.fillStyle = css('--soft');
  for (let f = 0; f <= frames; f += fine) {
    const big = f % by === 0, px = Math.round(x(f)) + 0.5;
    g.globalAlpha = big ? 0.9 : 0.35;
    g.beginPath(); g.moveTo(px, h); g.lineTo(px, h - (big ? 11 : 6)); g.stroke();
    if (big) { g.textAlign = f === 0 ? 'left' : x(f) > w - 16 ? 'right' : 'center'; g.fillText(f, f === 0 ? 3 : x(f) > w - 16 ? w - 3 : px, h - 15); }
  }
}

// ---------------------------------------------------------------- characters
let cast = [];

// Folders in the menu are the folders on disk: everything before <name>/export/SK_<Name>.fbx.
const foldersOf = (row) => row.Fbx.split('/').slice(0, -3);
const tidy = (folder) => { const t = folder.replace(/[-_]+/g, ' '); return t[0].toUpperCase() + t.slice(1); };

function fillMenu() {
  const root = { folders: new Map(), rows: [] };
  for (const row of cast) {
    let at = root;
    for (const name of foldersOf(row)) {
      if (!at.folders.has(name)) at.folders.set(name, { folders: new Map(), rows: [] });
      at = at.folders.get(name);
    }
    at.rows.push(row);
  }
  const build = (node) => [
    ...[...node.folders].sort(([a], [b]) => a.localeCompare(b)).map(([name, inner]) => {
      const folder = document.createElement('details'), label = document.createElement('summary');
      label.textContent = tidy(name);
      folder.append(label, ...build(inner));
      return folder;
    }),
    ...node.rows.sort((a, b) => a.Title.localeCompare(b.Title)).map((row) => {
      const b = document.createElement('button');
      b.textContent = row.Title;
      b.dataset.name = row.Name;
      b.onclick = () => {
        openMenu(false);
        if (location.hash.slice(1) === encodeURIComponent(row.Name)) pick(row.Name); else location.hash = encodeURIComponent(row.Name);
      };
      return b;
    }),
  ];
  $('menu').replaceChildren(...build(root));
}

function markCurrent(name) {
  for (const b of $('menu').querySelectorAll('button')) {
    const on = b.dataset.name === name;
    b.toggleAttribute('aria-current', on);
    // Open the folders that lead to the character on show.
    if (on) for (let f = b.parentElement; f !== $('menu'); f = f.parentElement) f.open = true;
  }
}

const lists = [...document.querySelectorAll('.drop')].map((button) => ({ button, list: $(button.getAttribute('aria-controls')) }));
function openList(which) { // a list, or null to close all
  for (const { button, list } of lists) {
    list.hidden = list !== which;
    button.setAttribute('aria-expanded', list === which);
  }
  const box = which?.getBoundingClientRect();
  if (box) which.style.maxHeight = `${innerHeight - box.top - 12}px`;
}
for (const { button, list } of lists) {
  button.onclick = () => openList(list.hidden ? list : null);
  button.onpointerenter = (e) => { if (e.pointerType === 'mouse' && lists.some((l) => !l.list.hidden && l.button.closest('header') && button.closest('header'))) openList(list); };
  list.addEventListener('keydown', (e) => {
    const by = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!by) return;
    e.preventDefault();
    const all = [...list.querySelectorAll('button, summary')].filter((b) => b.offsetParent);
    all[(all.indexOf(document.activeElement) + by + all.length) % all.length].focus();
  });
}
const openMenu = (on) => openList(on ? $('menu') : null);
$('views').onclick = (e) => { const b = e.target.closest('[data-view]'); if (b) { openList(null); setView(b.dataset.view); } };
$('cams').onclick = (e) => { const b = e.target.closest('[data-cam]'); if (b) { openList(null); setCamera(b.dataset.cam); } };
addEventListener('pointerdown', (e) => { if (!e.target.closest('.list, .drop')) openList(null); });

// ---------------------------------------------------------------- windows
// To add one: a <section> in #panels, a line here, and a place in the first layout.
const panels = windows({
  area: $('area'), view: $('viewport'),
  panels: [{ id: 'attributes', title: 'Attributes', el: $('attributes') }, { id: 'options', title: 'Display options', el: $('options') }],
  start: () => ({ dir: 'row', kids: [{ view: true }, { dir: 'col', size: 290, kids: [{ tabs: ['attributes'] }, { tabs: ['options'] }] }] }),
  changed(id, on) {
    tick(id, on);
    if (id === 'options') $('display').setAttribute('aria-expanded', on);
    if (id === 'attributes' && on !== (view === 'attr')) setView(on ? 'attr' : 'shaded'); // the window and the view go together
  },
});
$('display').onclick = () => panels.toggle('options');
$('home').onclick = home;
$('grid-toggle').onclick = () => display.set('grid', !display.opt.grid);

// A clicked button gives the keyboard back, so Space plays instead of pressing it again.
addEventListener('click', (e) => { if (e.detail) e.target.closest?.('button')?.blur(); });

// ---------------------------------------------------------------- application menus
function tick(item, on) { document.querySelector(`[data-do="${item}"]`).setAttribute('aria-checked', on); }
for (const id of ['attributes', 'options']) tick(id, panels.isOpen(id));
if (panels.isOpen('attributes')) view = 'attr';
$('display').setAttribute('aria-expanded', panels.isOpen('options'));
function save(blob, name) {
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
const DO = {
  open: () => $('file').click(),
  hdri: () => $('hdri').click(),
  image() { // the picture has to be taken right after it is drawn
    renderer.render(scene, camera);
    renderer.domElement.toBlob((b) => save(b, (model?.title ?? 'viewport') + '.png'));
  },
  model: () => model && save(new Blob([model.buffer]), model.file),
  options: () => panels.toggle('options'),
  attributes: () => panels.toggle('attributes'),
  reset: () => panels.reset(),
  full: () => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()),
  keys: () => $('keys').showModal(),
  source: () => window.open('https://github.com/RobbertGroenendijk/character-lab', '_blank', 'noopener'),
};
$('app-bar').addEventListener('click', (e) => { const b = e.target.closest('[data-do]'); if (b) { openList(null); DO[b.dataset.do](); } });
tick('full', false);
if (!document.fullscreenEnabled) document.querySelector('[data-do="full"]').hidden = true; // iPhones
document.addEventListener('fullscreenchange', () => tick('full', !!document.fullscreenElement));

// Keys follow Houdini where it has one.
const KEYS = {
  ' ': () => $('play').click(), ArrowUp: () => $('play').click(), ArrowLeft: () => step(-1), ArrowRight: () => step(1),
  w: () => setView(view === 'wire' ? 'shaded' : 'wire'), d: () => $('display').click(), g: () => $('grid-toggle').click(), f: home, h: home,
  o: DO.open, '?': DO.keys,
  1: () => setCamera('persp'), 2: () => setCamera('top'), 3: () => setCamera('front'), 4: () => setCamera('right'),
};
addEventListener('keydown', (e) => {
  const open = lists.find(({ list }) => !list.hidden);
  if (e.key === 'Escape' && open) { openList(null); open.button.focus(); return; }
  if ($('keys').open || e.ctrlKey || e.metaKey || e.altKey || open || e.target.closest('input, select, summary') || (e.key === ' ' && e.target.closest('button'))) return;
  const act = KEYS[e.key.length === 1 ? e.key.toLowerCase() : e.key];
  if (act) { e.preventDefault(); act(); }
});

function pick(name) {
  const row = cast.find((r) => r.Name === name) ?? cast[0];
  if (!row) return say('The catalog is empty. Add a character to characters/catalog.json.');
  markCurrent(row.Name);
  return show(row, { url: CHARACTERS + row.Fbx + VERSION });
}

/** Files the reader chose. One is the model; the others are what it asks for, such as textures. */
async function openFiles(files) {
  const main = files.find((f) => kindOf(f.name));
  if (!main) {
    const picture = files.find((f) => /\.(hdr|exr|jpe?g|png)$/i.test(f.name));
    if (picture) return display.open(picture);
    return say(`${files[0]?.name ?? 'That'} is not a model this viewer can open. It reads ${Object.keys(FORMATS).join(', ')}.`);
  }
  if (await show({ Title: main.name.replace(/\.\w+$/, '').replace(/^SK_/, '') }, { main, files })) markCurrent(null);
}
$('file').onchange = (e) => { const all = [...e.target.files]; e.target.value = ''; if (all.length) openFiles(all); };
// Files and whole folders can be dropped on the viewport too.
const field = $('viewport');
async function* within(entry) {
  if (entry.isFile) yield await new Promise((ok, no) => entry.file(ok, no));
  else for (const reader = entry.createReader(); ;) {
    const some = await new Promise((ok, no) => reader.readEntries(ok, no));
    if (!some.length) return;
    for (const e of some) yield* within(e);
  }
}
for (const kind of ['dragover', 'dragleave', 'drop']) field.addEventListener(kind, async (e) => {
  e.preventDefault();
  field.classList.toggle('dropping', kind === 'dragover');
  if (kind !== 'drop') return;
  const entries = [...e.dataTransfer.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean), all = [];
  if (!entries.length) all.push(...e.dataTransfer.files);
  for (const entry of entries) for await (const f of within(entry)) all.push(f);
  if (all.length) openFiles(all);
});
addEventListener('hashchange', () => pick(decodeURIComponent(location.hash.slice(1))));

// ---------------------------------------------------------------- loop
const display = displayOptions({
  renderer, scene, key, floor, say,
  changed(opt, name, ink) {
    const g = grid.material.uniforms;
    g.ink.value.set(ink);
    g.gridOn.value = +opt.grid;
    g.axesOn.value = +opt.axes;
    $('grid').hidden = !opt.grid;
    if (lens.fov !== opt.fov) { lens.fov = opt.fov; home(); }
    if (/back|colour|top|bottom|all/.test(name) && model) setView(view); // bones and lines take the ink colour
  },
});
display.start();

function resize() {
  const w = field.clientWidth, h = field.clientHeight;
  if (w === W && h === H || !w || !h) return;
  W = w; H = h;
  renderer.setSize(W, H, false);
  drawRuler();
  if (moved) shape(); else home();
}
resize();
setPlaying(playing);

renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.1);
  resize();
  orbit.update();
  camera.updateMatrixWorld();
  updateGnomon();
  if (model) {
    if (playing) model.mixer.update(dt * Number($('speed').value));
    if (model.action && playing) showTime();
    model.group.updateMatrixWorld(true);
    updateOverlay();
    updateLabels();
  }
  renderer.render(scene, camera);
});

try {
  const res = await fetch(CHARACTERS + 'catalog.json' + VERSION);
  if (!res.ok) throw new Error(res.status);
  cast = await res.json();
  fillMenu();
  await pick(decodeURIComponent(location.hash.slice(1)));
} catch (e) {
  console.error(e);
  $('title').textContent = 'Not loaded';
  say('The character list could not be loaded. Run tools/build_site.py and open the page it serves.');
}
