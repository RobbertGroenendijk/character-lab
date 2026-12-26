// The display options: background, environment, lights and guides. Choices are kept in the browser.
import * as THREE from 'three';
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js';
import { EXRLoader } from 'three/addons/loaders/EXRLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const $ = (id) => document.getElementById(id);
const KEY = 'character-lab display';
const START = {
  back: 'colour', colour: '#2e2e2e', top: '#8f9ba6', bottom: '#2b2f33', blur: 0,
  env: 'studio', turn: 0, ambient: 1, key: 1, exposure: 0, tone: 'linear', shadows: true,
  grid: true, axes: true, gnomon: true, info: true, names: true, fov: 28,
};
const COLOURS = { Dark: '#2e2e2e', Black: '#000000', Grey: '#5a5a5a', Light: '#b4b4b4', White: '#ffffff', Blue: '#3d4f63' };
// All four are CC0 from polyhaven.com.
const HDRIS = { royal_esplanade: 'Royal Esplanade (hall)', venice_sunset: 'Venice Sunset', quarry_01: 'Quarry (daylight)', moonless_golf: 'Moonless Golf (night)' };
const TONES = { linear: THREE.LinearToneMapping, aces: THREE.ACESFilmicToneMapping, agx: THREE.AgXToneMapping, neutral: THREE.NeutralToneMapping };

/** changed(options, name, ink) runs after every change. ink: a colour that reads on the background. */
export function displayOptions({ renderer, scene, key, floor, say, changed }) {
  const opt = { ...START };
  try { Object.assign(opt, JSON.parse(localStorage.getItem(KEY)) ?? {}); } catch { /* private window: start fresh */ }
  if (opt.env !== 'studio' && !HDRIS[opt.env]) opt.env = 'studio';

  const maker = new THREE.PMREMGenerator(renderer);
  const studio = maker.fromScene(new RoomEnvironment(), 0.04).texture;
  let hdri = null, held = null, own = null, asked = 0; // the panorama on show, which one it is, the reader's own file

  const strip = Object.assign(document.createElement('canvas'), { width: 2, height: 256 });
  const gradient = new THREE.CanvasTexture(strip);
  gradient.colorSpace = THREE.SRGBColorSpace;

  function backdrop() {
    if (opt.back === 'gradient') {
      const g = strip.getContext('2d'), fill = g.createLinearGradient(0, 0, 0, 256);
      fill.addColorStop(0, opt.top); fill.addColorStop(1, opt.bottom);
      g.fillStyle = fill; g.fillRect(0, 0, 2, 256);
      gradient.needsUpdate = true;
      scene.background = gradient;
    } else scene.background = opt.back === 'env' ? hdri ?? studio : new THREE.Color(opt.colour);
  }
  function ink() {
    if (opt.back === 'env') return '#e4e4e4';
    const light = (hex) => { const c = new THREE.Color(hex).getRGB({}, THREE.SRGBColorSpace); return c.r * 0.3 + c.g * 0.59 + c.b * 0.11; };
    // the floor covers the lower part, so that end of a gradient counts most
    return (opt.back === 'gradient' ? light(opt.bottom) * 0.7 + light(opt.top) * 0.3 : light(opt.colour)) > 0.5 ? '#1c1c1c' : '#e4e4e4';
  }

  function apply(name) {
    const lit = !!hdri; // a panorama brings its own light, so the lamps step back
    scene.environment = hdri ?? studio;
    scene.environmentIntensity = (lit ? 1 : 0.45) * opt.ambient;
    scene.backgroundIntensity = opt.ambient;
    scene.backgroundBlurriness = opt.back === 'env' ? opt.blur : 0;
    scene.environmentRotation.y = scene.backgroundRotation.y = THREE.MathUtils.degToRad(opt.turn);
    key.intensity = (lit ? 1.2 : 2.4) * opt.key;
    key.castShadow = floor.visible = opt.shadows;
    renderer.toneMapping = TONES[opt.tone] ?? TONES.linear;
    renderer.toneMappingExposure = 2 ** opt.exposure;
    backdrop();
    const over = ink(), box = $('viewport');
    box.style.setProperty('--over', over);
    box.style.setProperty('--halo', over === '#e4e4e4' ? 'rgb(0 0 0 / .6)' : 'rgb(255 255 255 / .6)');
    box.classList.toggle('busy', opt.back !== 'colour');
    $('info').hidden = !opt.info;
    $('gnomon').toggleAttribute('hidden', !opt.gnomon);
    $('grid-toggle').setAttribute('aria-pressed', opt.grid);
    fill();
    try { localStorage.setItem(KEY, JSON.stringify(opt)); } catch { /* not kept, still works */ }
    changed(opt, name, over);
  }

  // ---- the panel
  const words = {
    turn: (v) => v + '°', fov: (v) => v + '°', exposure: (v) => (v > 0 ? '+' : '') + (+v).toFixed(1),
    blur: (v) => Math.round(v * 100) + '%', ambient: (v) => (+v).toFixed(2), key: (v) => (+v).toFixed(2),
  };
  const fields = [...document.querySelectorAll('[data-opt]')];
  function fill() {
    for (const f of fields) {
      const k = f.dataset.opt;
      if (f.type === 'checkbox') f.checked = opt[k]; else if (f.value !== String(opt[k])) f.value = opt[k];
      if (f.nextElementSibling?.tagName === 'OUTPUT') f.nextElementSibling.textContent = words[k](opt[k]);
    }
    for (const b of document.querySelectorAll('[data-back]')) b.setAttribute('aria-pressed', b.dataset.back === opt.back);
    for (const d of document.querySelectorAll('[data-for]')) d.hidden = d.dataset.for !== opt.back;
    for (const b of $('swatches').children) b.setAttribute('aria-pressed', b.dataset.colour === opt.colour);
    $('env').replaceChildren(new Option('Studio', 'studio'), ...Object.entries(HDRIS).map(([k, l]) => new Option(l, k)), ...(own ? [new Option(own.name, 'own')] : []));
    $('env').value = opt.env;
  }
  for (const f of fields) f.addEventListener('input', () => {
    set(f.dataset.opt, f.type === 'checkbox' ? f.checked : f.type === 'range' ? f.valueAsNumber : f.value);
  });
  $('swatches').append(...Object.entries(COLOURS).map(([name, colour]) => {
    const b = document.createElement('button');
    b.style.background = b.dataset.colour = colour;
    b.title = name;
    b.setAttribute('aria-label', name);
    b.onclick = () => set('colour', colour);
    return b;
  }));
  for (const b of document.querySelectorAll('[data-back]')) b.onclick = () => {
    opt.back = b.dataset.back;
    if (opt.back === 'env' && opt.env === 'studio') environment(own ? 'own' : Object.keys(HDRIS)[0]); else apply('back');
  };
  $('env').onchange = (e) => environment(e.target.value);
  $('load').onclick = () => $('hdri').click();
  $('hdri').onchange = (e) => { const f = e.target.files[0]; e.target.value = ''; if (f) open(f); };
  $('reset').onclick = () => { Object.assign(opt, START); environment('studio', 'all'); };

  function set(name, value) { opt[name] = value; apply(name); }

  // ---- panoramas
  async function read(url, name) {
    const kind = name.split('.').pop().toLowerCase();
    const t = await (kind === 'hdr' ? new RGBELoader() : kind === 'exr' ? new EXRLoader() : new THREE.TextureLoader()).loadAsync(url);
    if (kind !== 'hdr' && kind !== 'exr') t.colorSpace = THREE.SRGBColorSpace;
    t.mapping = THREE.EquirectangularReflectionMapping;
    return t;
  }
  async function environment(which, name = 'env') {
    const id = ++asked, before = held ?? 'studio';
    opt.env = which;
    if (which !== held) {
      let next = null;
      if (which === 'own') next = own.texture;
      else if (which !== 'studio') {
        say('Loading ' + HDRIS[which]);
        try { next = await read(`hdri/${which}_1k.hdr`, 'a.hdr'); } catch (e) {
          console.error(e);
          if (id !== asked) return;
          opt.env = before;
          if (opt.back === 'env' && before === 'studio') opt.back = 'colour';
          say('The environment could not be loaded. Check your connection and choose it again.');
          return apply(name);
        }
        if (id !== asked) return next.dispose();
        say('');
      }
      if (hdri && held !== 'own') hdri.dispose();
      hdri = next;
      held = which === 'studio' ? null : which;
    }
    apply(name);
  }
  /** Shows a panorama of the reader's own. */
  async function open(file) {
    const url = URL.createObjectURL(file);
    say('Loading ' + file.name);
    try {
      const texture = await read(url, file.name);
      const old = own?.texture;
      own = { name: file.name.replace(/\.\w+$/, ''), texture };
      if (held === 'own') { hdri = null; held = null; }
      opt.back = 'env';
      await environment('own');
      old?.dispose();
      say('');
    } catch (e) {
      console.error(e);
      say(`${file.name} could not be opened. Use a 360° image as .hdr, .exr, .jpg or .png.`);
    } finally { URL.revokeObjectURL(url); }
  }

  const ready = opt.env === 'studio' ? null : opt.env;
  if (ready) { opt.env = 'studio'; }
  return { opt, set, open, ink, start() { apply('all'); if (ready) environment(ready); } };
}
