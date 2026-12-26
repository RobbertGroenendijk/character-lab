// How the stage looks: background, environment, lights and guides. The window for it is options.js.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const START = {
  back: 'colour', colour: '#2e2e2e', top: '#8f9ba6', bottom: '#2b2f33', blur: 0,
  env: 'studio', turn: 0, ambient: 1, key: 1, exposure: 0, tone: 'linear', shadows: true,
  grid: true, axes: true, gnomon: true, info: true, names: true, fov: 28,
};
export const COLOURS = { Dark: '#2e2e2e', Black: '#000000', Grey: '#5a5a5a', Light: '#b4b4b4', White: '#ffffff', Blue: '#3d4f63' };
// All four are CC0 from polyhaven.com.
export const HDRIS = { royal_esplanade: 'Royal Esplanade (hall)', venice_sunset: 'Venice Sunset', quarry_01: 'Quarry (daylight)', moonless_golf: 'Moonless Golf (night)' };
const TONES = { linear: THREE.LinearToneMapping, aces: THREE.ACESFilmicToneMapping, agx: THREE.AgXToneMapping, neutral: THREE.NeutralToneMapping };

/** changed(options, ink) runs after every change. ink: a colour that reads on the background. */
export function createDisplay({ renderer, scene, key, floor, say, memory, changed }) {
  const opt = { ...START, ...memory.get('display') };
  if (opt.env !== 'studio' && !HDRIS[opt.env]) opt.env = 'studio';

  function makeStudio() {
    const maker = new THREE.PMREMGenerator(renderer), room = new RoomEnvironment(), { texture } = maker.fromScene(room, 0.04);
    maker.dispose();
    room.dispose();
    return texture;
  }
  let studio = makeStudio();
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

  function apply() {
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
    memory.set('display', opt);
    changed(opt, ink());
  }

  /** 'colour', 'gradient' or 'env'. */
  function background(kind) {
    opt.back = kind;
    if (kind === 'env' && opt.env === 'studio') environment(own ? 'own' : Object.keys(HDRIS)[0]); else apply();
  }
  function reset() { Object.assign(opt, START); environment('studio'); }
  function set(name, value) { opt[name] = value; apply(); }

  // ---- panoramas
  async function read(url, name) {
    const kind = name.split('.').pop().toLowerCase();
    const addon = { hdr: 'RGBELoader', exr: 'EXRLoader' }[kind], Loader = addon ? (await import(`three/addons/loaders/${addon}.js`))[addon] : THREE.TextureLoader;
    const t = await new Loader().loadAsync(url);
    if (kind !== 'hdr' && kind !== 'exr') t.colorSpace = THREE.SRGBColorSpace;
    t.mapping = THREE.EquirectangularReflectionMapping;
    return t;
  }
  async function environment(which) {
    const id = ++asked, before = held ?? 'studio';
    opt.env = which;
    if (which !== held) {
      let next = null;
      if (which === 'own') next = own.texture;
      else if (which !== 'studio') {
        say('Loading ' + HDRIS[which]);
        try { next = await read(new URL(`../hdri/${which}_1k.hdr`, import.meta.url).href, 'a.hdr'); } catch (e) {
          console.error(e);
          if (id !== asked) return;
          opt.env = before;
          if (opt.back === 'env' && before === 'studio') opt.back = 'colour';
          say('The environment could not be loaded. Check your connection and choose it again.');
          return apply();
        }
        if (id !== asked) return next.dispose();
        say('');
      }
      if (hdri && held !== 'own') hdri.dispose();
      hdri = next;
      held = which === 'studio' ? null : which;
    }
    apply();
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
  /** The graphics card was reset. Three.js puts back what came from a file; this was drawn, so it is made again. */
  function restore() { studio = makeStudio(); apply(); }
  return { opt, set, open, restore, ink, background, environment, reset, get own() { return own?.name; }, start() { apply(); if (ready) environment(ready); } };
}
