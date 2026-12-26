import * as THREE from 'three';
import { FBXLoader } from 'three/addons/loaders/FBXLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const $ = (id) => document.getElementById(id);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const CHARACTERS = 'characters/';
const VERSION = new URL(import.meta.url).search; // ?v=..., added by tools/build_site.py
const { AttributeView, visualisers, tidy: brief, RAMP: SCALE } = await import('./attributes.js' + VERSION);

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
  $('controls').hidden = true;
  say('This browser has 3D graphics (WebGL) turned off. Turn on hardware acceleration or open the page in another browser.');
  throw e;
}
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();
scene.background = new THREE.Color(css('--paper'));
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.45;

const camera = new THREE.PerspectiveCamera(28, 1, 0.01, 200);
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;
orbit.maxPolarAngle = Math.PI * 0.52;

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
  uniforms: { ink: { value: new THREE.Color(css('--ink')) }, step: { value: 1 }, middle: { value: new THREE.Vector2() }, reach: { value: 1 } },
  vertexShader: `
    varying vec2 at;
    void main() {
      vec4 world = modelMatrix * vec4(position, 1.0);
      at = world.xz;
      gl_Position = projectionMatrix * viewMatrix * world;
    }`,
  fragmentShader: `
    uniform vec3 ink; uniform float step; uniform vec2 middle; uniform float reach;
    varying vec2 at;
    float lines(float size, float width) {
      vec2 cell = at / size, wide = fwidth(cell);
      vec2 near = abs(fract(cell - 0.5) - 0.5) / max(wide, vec2(1e-6));
      vec2 line = (1.0 - smoothstep(width - 0.5, width + 0.5, near)) * (1.0 - smoothstep(0.15, 0.5, wide));
      return max(line.x, line.y);
    }
    void main() {
      float fade = 1.0 - smoothstep(0.25, 1.0, distance(at, middle) / reach);
      float strength = max(lines(step, 0.9) * 0.5, lines(step * 0.1, 0.5) * 0.16);
      gl_FragColor = vec4(ink, strength * fade);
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
const loader = new FBXLoader();

// ---------------------------------------------------------------- loading
async function show(row, url) {
  const id = ++request;
  say('Loading ' + row.Title);
  let group, buffer;
  try {
    const answer = await fetch(url);
    if (!answer.ok) throw new Error(answer.status);
    buffer = await answer.arrayBuffer(); // kept, so its attributes can be read later
    group = loader.parse(buffer, THREE.LoaderUtils.extractUrlBase(url));
  } catch (e) {
    console.error(e);
    if (id === request) {
      if (!model) $('title').textContent = 'Not loaded';
      say(`${row.Title} could not be opened. Export it again as an FBX of version 7 or later.`);
    }
    return false;
  }
  if (id !== request) return false;

  const meshes = [];
  group.traverse((o) => { if (o.isMesh) meshes.push(o); });
  if (!meshes.length) {
    say(`${row.Title} has no mesh in it.`);
    return false;
  }

  clear();
  // Show every file at real size in metres, whatever unit it was exported in.
  group.scale.multiplyScalar((group.userData.unitScaleFactor ?? 1) / 100);
  // FBXLoader makes a copy of a bone for every mesh that uses it, nested inside the first. Keep one of each.
  const outer = (b) => { while (b.parent?.isBone && b.parent.ID === b.ID) b = b.parent; return b; };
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

  const clips = group.animations.filter((c) => c.duration > 0.01);
  selected = null;
  model = { group, buffer, meshes, bones, clips, mixer: new THREE.AnimationMixer(group), action: null, overlay: overlayFor(bones) };
  scene.add(model.overlay.group);
  group.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(group);
  frame(box);

  let tris = 0;
  for (const { geometry: g } of meshes) tris += (g.index ? g.index.count : g.attributes.position.count) / 3;
  $('title').textContent = row.Title;
  $('grid').textContent = model.grid;
  $('facts').textContent = `${box.getSize(new THREE.Vector3()).y.toFixed(2)} m tall, ` +
    `${Math.round(tris).toLocaleString('en')} triangles, ${bones.length ? bones.length + (bones.length > 1 ? ' bones' : ' bone') : 'no skeleton'}`;
  document.title = `${row.Title} in the character viewer`;

  fillLabels();
  $('armor').hidden = !meshes.some(isArmor);
  setArmor(true);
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

const each = (m, fn) => (Array.isArray(m) ? m.map(fn) : fn(m));

function standard(m) {
  for (const t of [m.map, m.normalMap]) if (t) t.anisotropy = 8; // keeps fine lines sharp at an angle
  return new THREE.MeshStandardMaterial({
    name: m.name, color: m.color, map: m.map, normalMap: m.normalMap, vertexColors: m.vertexColors,
    emissive: m.emissive, emissiveIntensity: m.emissiveIntensity, emissiveMap: m.emissiveMap,
    transparent: m.transparent, opacity: m.opacity, side: m.side,
    metalness: /metal/i.test(m.name) ? 0.85 : 0, // FBX has no field for it, so it goes by the name
    roughness: m.shininess ? THREE.MathUtils.clamp(1 - Math.sqrt(m.shininess) / 10, 0.05, 1) : 0.8,
  });
}

function clear() {
  if (!model) return;
  model.mixer.stopAllAction();
  scene.remove(model.group, model.overlay.group);
  const drop = (m) => { for (const v of Object.values(m)) if (v?.isTexture) v.dispose(); m.dispose(); };
  for (const mesh of model.meshes) { mesh.userData.wire?.geometry.dispose(); mesh.userData.lines?.geometry.dispose(); mesh.geometry.dispose(); mesh.skeleton?.dispose(); each(mesh.userData.shaded, drop); }
  model.overlay.group.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
  model = null;
}

const metres = (m) => (m >= 1 ? `${+m.toFixed(2)} m` : m >= 0.01 ? `${+(m * 100).toFixed(1)} cm` : `${+(m * 1000).toFixed(2)} mm`);

function frame(box) {
  const size = box.getSize(new THREE.Vector3());
  const mid = box.getCenter(new THREE.Vector3());
  const r = Math.max(size.x, size.y, size.z);
  model.size = r;
  model.mid = mid;
  floor.position.set(mid.x, box.min.y, mid.z);
  floor.scale.setScalar(r * 4);
  // One metre suits anything from a child to a horse; go up or down tenfold beyond that.
  const step = 10 ** Math.round(Math.log10(r / 1.8));
  grid.position.copy(floor.position);
  grid.scale.setScalar(r * 5);
  grid.material.uniforms.step.value = step;
  grid.material.uniforms.middle.value.set(mid.x, mid.z);
  grid.material.uniforms.reach.value = r * 5;
  model.grid = `${metres(step)} grid, fine lines ${metres(step / 10)}`;
  key.position.set(mid.x + r * 1.1, mid.y + r * 2, mid.z + r * 1.5);
  key.target.position.copy(mid);
  Object.assign(key.shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: r * 0.1, far: r * 6 });
  key.shadow.camera.updateProjectionMatrix();
  const half = THREE.MathUtils.degToRad(camera.fov / 2);
  // Leave room for the title and controls; on narrow screens fit the width too.
  const wide = size.x * 0.92 + size.z * 0.38; // as seen from the starting angle
  const d = Math.max((size.y * 0.5) / Math.tan(half) * (innerWidth < 900 ? 2 : 1.75), (wide * 0.5) / (Math.tan(half) * camera.aspect) * 1.12 + size.z * 0.3);
  camera.position.set(mid.x + d * 0.38, mid.y + d * 0.14, mid.z + d * 0.92);
  camera.near = d / 100; camera.far = d * 20;
  camera.updateProjectionMatrix();
  orbit.target.copy(mid);
  orbit.minDistance = d * 0.15; orbit.maxDistance = d * 3;
  orbit.update();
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
  const dots = new THREE.Points(attr(bones.length), new THREE.PointsMaterial({ ...round, size: 10 * renderer.getPixelRatio() }));
  const accent = css('--accent');
  const picked = new THREE.Points(attr(1), new THREE.PointsMaterial({ ...round, color: accent, size: 18 * renderer.getPixelRatio() }));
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
  $('labels').hidden = !on;
  $('leads').toggleAttribute('hidden', !on);
  if (!on) return;
  // Sizes can only be read while the names are on the page.
  if (labels.length && !labels[0].width) for (const l of labels) l.width = l.el.offsetWidth;
  const top = document.querySelector('header').getBoundingClientRect().bottom;
  const bottom = $('controls').getBoundingClientRect().top;
  p.copy(model.mid).project(camera);
  const middle = (p.x + 1) / 2 * innerWidth;
  const taken = [];
  let leads = '';
  // The highlighted bone picks its place first.
  const order = selected ? [...labels].sort((a, b) => (b.bone === selected) - (a.bone === selected)) : labels;
  for (const l of order) {
    p.setFromMatrixPosition(l.bone.matrixWorld).project(camera);
    const x = (p.x + 1) / 2 * innerWidth, y = (1 - p.y) / 2 * innerHeight;
    const wasShown = l.shown;
    l.shown = false;
    if (p.z < 1 && x > 0 && x < innerWidth && (view === 'bones' || l.bone === selected)) {
      const outward = x < middle - 6 ? -1 : 1;
      const box = (side, spot) => {
        const left = side > 0 ? x + GAP + spot.out : x - GAP - spot.out - l.width, up = y + spot.row * ROW - ROW / 2;
        return { left, up, right: left + l.width, down: up + ROW, side, spot };
      };
      const free = (b) => b.left > 2 && b.right < innerWidth - 2 && b.up > top && b.down < bottom &&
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
const wire = new THREE.MeshBasicMaterial({ wireframe: true, transparent: true, opacity: 0.55 });
const solid = new THREE.MeshStandardMaterial({ color: '#3a3b3e', roughness: 0.9, polygonOffset: true, polygonOffsetFactor: 1.5, polygonOffsetUnits: 2 });
function wireOver(mesh) {
  if (!mesh.userData.wire) {
    const g = mesh.geometry, plain = new THREE.BufferGeometry();
    for (const k of ['position', 'skinIndex', 'skinWeight']) if (g.attributes[k]) plain.setAttribute(k, g.attributes[k]);
    plain.setIndex(g.index);
    const w = mesh.userData.wire = mesh.isSkinnedMesh ? new THREE.SkinnedMesh(plain, wire) : new THREE.Mesh(plain, wire);
    if (mesh.isSkinnedMesh) w.bind(mesh.skeleton, mesh.bindMatrix);
    w.frustumCulled = false;
    mesh.add(w);
  }
  return mesh.userData.wire;
}
const ghost = new THREE.MeshStandardMaterial({ color: '#ffffff', transparent: true, opacity: 0.35, depthWrite: false, roughness: 1 });
const heat = new THREE.MeshBasicMaterial({ vertexColors: true });

// Characters with separate armour (meshes named Armor_...) get a button to take it off.
const isArmor = (mesh) => mesh.name.startsWith('Armor_');
function setArmor(on) {
  $('armor').setAttribute('aria-pressed', on);
  for (const mesh of model?.meshes ?? []) if (isArmor(mesh)) mesh.visible = on;
}
$('armor').onclick = () => setArmor($('armor').getAttribute('aria-pressed') !== 'true');

function setView(next) {
  if (view === 'attr' && next !== 'attr') attributes.hide();
  view = next;
  for (const b of $('views').children) b.setAttribute('aria-pressed', b.dataset.view === view);
  if (!model) return;
  const ink = css('--ink');
  wire.color.set(ink);
  // The all-bones weight view is pale, so its joints are drawn dark.
  const { lines, dots, group } = model.overlay;
  lines.material.color.set(ink);
  dots.material.color.set(view === 'weights' && !selected ? css('--paper') : ink);
  group.visible = view === 'bones' || view === 'weights';
  lines.visible = view === 'bones';
  dots.material.opacity = view === 'weights' ? 0.75 : 1;
  $('hint').hidden = view !== 'weights' || !!selected;
  $('attributes').hidden = view !== 'attr';
  if (view === 'attr') showAttributes();
  for (const mesh of model.meshes) {
    const g = mesh.geometry;
    if (view === 'weights') g.setAttribute('color', weightColors(mesh));
    else if (mesh.userData.colors) g.setAttribute('color', mesh.userData.colors);
    else g.deleteAttribute('color');
    const m = { wire: solid, bones: ghost, weights: heat, attr: attributes.lines ? solid : attributes.skin }[view];
    if (view === 'wire' || mesh.userData.wire) wireOver(mesh).visible = view === 'wire';
    // A mesh with several materials needs one entry per material slot.
    mesh.material = !m ? mesh.userData.shaded : Array.isArray(mesh.userData.shaded) ? mesh.userData.shaded.map(() => m) : m;
    mesh.castShadow = view !== 'wire';
  }
  liftView();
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
  caster.setFromCamera(new THREE.Vector2(e.clientX / innerWidth * 2 - 1, 1 - e.clientY / innerHeight * 2), camera);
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
  const hit = labels.find((l) => l.shown && e.clientX > l.rect.left - 4 && e.clientX < l.rect.right + 4 && e.clientY > l.rect.up && e.clientY < l.rect.down);
  let best = hit?.bone ?? null, near = 26;
  if (!hit) for (const b of model.bones) {
    p.setFromMatrixPosition(b.matrixWorld).project(camera);
    const d = Math.hypot((p.x + 1) / 2 * innerWidth - e.clientX, (1 - p.y) / 2 * innerHeight - e.clientY);
    if (d < near) { near = d; best = b; }
  }
  select(best === selected ? null : best);
});

// ---------------------------------------------------------------- animation
const clipName = (c) => c.name.split('|').pop();

function fillClips(preferred) {
  $('motion').hidden = !model.clips.length;
  $('clips').replaceChildren(...model.clips.map((clip) => {
    const b = document.createElement('button');
    b.textContent = clipName(clip);
    b.onclick = () => { setPlaying(true); playClip(clip); };
    return b;
  }));
  const first = model.clips.find((c) => clipName(c) === preferred) ?? model.clips[0];
  if (first) playClip(first, 0);
}

function playClip(clip, fade = 0.25) {
  const next = model.mixer.clipAction(clip);
  if (next !== model.action) {
    next.reset().play();
    if (model.action && fade) next.crossFadeFrom(model.action, fade); else model.action?.stop();
    model.action = next;
  }
  $('time').value = model.action.time / clip.duration;
  model.clips.forEach((c, i) => $('clips').children[i].setAttribute('aria-pressed', c === clip));
}

function setPlaying(on) {
  playing = on;
  $('play').textContent = on ? 'Pause' : 'Play';
}

$('play').onclick = () => setPlaying(!playing);
$('time').oninput = (e) => {
  if (!model?.action) return;
  setPlaying(false);
  // Finish any crossfade so scrubbing shows only the chosen clip.
  for (const c of model.clips) { const a = model.mixer.clipAction(c); if (a !== model.action) a.stop(); }
  model.action.stopFading().setEffectiveWeight(1);
  model.action.time = e.target.value * model.action.getClip().duration * 0.9999;
  model.mixer.update(0);
};
$('views').onclick = (e) => { const b = e.target.closest('[data-view]'); if (b) setView(b.dataset.view); };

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

function openMenu(on) {
  $('menu').hidden = !on;
  $('pick').setAttribute('aria-expanded', on);
}
$('pick').onclick = () => openMenu($('menu').hidden);
addEventListener('pointerdown', (e) => { if (!e.target.closest('#menu, #pick')) openMenu(false); });
addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('menu').hidden) { openMenu(false); $('pick').focus(); } });

function pick(name) {
  const row = cast.find((r) => r.Name === name) ?? cast[0];
  if (!row) return say('The catalog is empty. Add a character to characters/catalog.json.');
  markCurrent(row.Name);
  return show(row, CHARACTERS + row.Fbx + VERSION);
}

$('file').onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  const url = URL.createObjectURL(file);
  const title = file.name.replace(/\.fbx$/i, '').replace(/^SK_/, '');
  const ok = await show({ Title: title }, url);
  URL.revokeObjectURL(url);
  if (ok) markCurrent(null);
};
addEventListener('hashchange', () => pick(decodeURIComponent(location.hash.slice(1))));

// ---------------------------------------------------------------- loop
function resize() {
  renderer.setSize(innerWidth, innerHeight, false);
  liftView();
}
function liftView() {
  // Lift the character clear of the controls: on phones, and above the attribute panel.
  const lift = (innerWidth < 900 ? Math.round(innerHeight * 0.05) : 0) + (view === 'attr' ? 60 : 0);
  camera.setViewOffset(innerWidth, innerHeight, 0, lift, innerWidth, innerHeight);
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
}
addEventListener('resize', resize);
resize();
setPlaying(playing);

renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.1);
  orbit.update();
  if (model) {
    if (playing) model.mixer.update(dt * Number($('speed').value));
    if (model.action && playing) $('time').value = model.action.time / model.action.getClip().duration;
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
