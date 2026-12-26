// The images of the texture inspector: those on the model, and files opened by themselves. It reads them on the
// graphics card, so compressed and high dynamic range textures work like any other.
//
// Follow it with images.on(name, run): 'list' the images changed, 'pick' another one is chosen, 'look' how it is shown changed.
import * as THREE from 'three';
import { el, events } from '../shell/dom.js';

export const SLOTS = {
  map: 'Base colour', normalMap: 'Normal', roughnessMap: 'Roughness', metalnessMap: 'Metalness', aoMap: 'Ambient occlusion', emissiveMap: 'Emissive',
  alphaMap: 'Opacity', bumpMap: 'Bump', displacementMap: 'Displacement', specularMap: 'Specular', lightMap: 'Light map', envMap: 'Environment', gradientMap: 'Gradient',
  clearcoatMap: 'Clear coat', clearcoatNormalMap: 'Clear coat normal', clearcoatRoughnessMap: 'Clear coat roughness', sheenColorMap: 'Sheen colour', sheenRoughnessMap: 'Sheen roughness',
  specularColorMap: 'Specular colour', specularIntensityMap: 'Specular strength', transmissionMap: 'Transmission', thicknessMap: 'Thickness', iridescenceMap: 'Iridescence', anisotropyMap: 'Anisotropy',
};
export const CHANNELS = [['rgb', 'RGB', 'Colour'], ['rgba', 'RGBA', 'Colour with transparency'], ['r', 'R', 'Red'], ['g', 'G', 'Green'], ['b', 'B', 'Blue'], ['a', 'A', 'Alpha']];
export const OPENS = ['png', 'jpg', 'jpeg', 'webp', 'avif', 'bmp', 'gif', 'tga', 'hdr', 'exr', 'ktx2'];
export const endOf = (name) => name.split('.').pop().toLowerCase();

// Values as they are in the file. A colour texture is made linear when it is read, so that is undone.
export const READ = `
  uniform sampler2D map; uniform vec2 size; uniform bool up; uniform bool srgb;
  vec3 encode(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, vec3(0.0)), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
  vec2 place(vec2 q) { return vec2(q.x, up ? 1.0 - q.y : q.y); } // q counts from the top left, like the pixels of the image
  vec4 stored(vec4 c) { if (srgb) c.rgb = encode(c.rgb); return c; }`;

export function createImages(shell) {
  const stage = shell.use('stage'), bus = events();
  const canvas = el('canvas');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas }); } catch { throw new Error('The texture inspector needs a second 3D context, which this browser did not give. Close other 3D pages and open this window again.'); }
  renderer.toneMapping = THREE.NoToneMapping;
  let list = [], chosen = null, timer = 0;
  const look = { channel: 'rgb', tile: false, uv: false, exposure: 0 };

  // ---- reading pixels
  const eye = new THREE.Camera(), scene = new THREE.Scene();
  const reader = new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false,
    uniforms: { map: { value: null }, size: { value: new THREE.Vector2() }, up: { value: true }, srgb: { value: false }, area: { value: new THREE.Vector4() }, exact: { value: true } },
    vertexShader: 'varying vec2 at; void main() { at = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: READ + `
      uniform vec4 area; uniform bool exact; varying vec2 at;
      void main() {
        vec2 q = area.xy + at * area.zw;
        gl_FragColor = stored(exact ? textureLod(map, place((floor(q * size) + 0.5) / size), 0.0) : texture2D(map, place(q)));
      }`,
  });
  const sheet = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), reader);
  sheet.frustumCulled = false;
  scene.add(sheet);
  // The stage has its own copy on the graphics card. Large textures are heavy, so here only the chosen one is kept.
  function own(image) {
    if (!image.copy) { image.copy = image.texture.clone(); image.copy.needsUpdate = true; }
    return image.copy;
  }
  function free(image) { image?.copy?.dispose(); if (image) image.copy = null; }
  function setUp(uniforms, image) {
    uniforms.map.value = own(image);
    uniforms.size.value.set(image.width, image.height);
    uniforms.up.value = image.up;
    uniforms.srgb.value = image.texture.colorSpace === THREE.SRGBColorSpace;
  }
  /** Values of a part of an image, four per pixel, from the top left. area: [x, y, width, height], from 0 to 1. */
  function read(image, w, h, { area = [0, 0, 1, 1], exact = true, bytes = false } = {}) {
    const target = new THREE.WebGLRenderTarget(w, h, { type: bytes ? THREE.UnsignedByteType : THREE.HalfFloatType, depthBuffer: false });
    setUp(reader.uniforms, image);
    reader.uniforms.area.value.set(...area);
    reader.uniforms.exact.value = exact;
    renderer.setRenderTarget(target);
    renderer.render(scene, eye);
    renderer.setRenderTarget(null);
    const raw = new (bytes ? Uint8Array : Uint16Array)(w * h * 4);
    renderer.readRenderTargetPixels(target, 0, 0, w, h, raw);
    target.dispose();
    bus.emit('used'); // the canvas shows the view again after the next frame
    if (bytes) return raw;
    const out = new Float32Array(raw.length), { fromHalfFloat } = THREE.DataUtils;
    for (let i = 0; i < raw.length; i++) out[i] = fromHalfFloat(raw[i]);
    return out;
  }
  /** Turns values, or bytes, into what the current channel and exposure show. */
  function shown(image, data, channel) {
    const out = new Uint8ClampedArray(data.length), gain = 2 ** look.exposure, k = 'rgba'.indexOf(channel), one = data instanceof Uint8Array ? 1 : 255;
    const bend = (x) => (image.hdr ? (x *= gain, x <= 0.0031308 ? x * 12.92 : 1.055 * x ** (1 / 2.4) - 0.055) : x) * one;
    for (let i = 0; i < data.length; i += 4) {
      for (let c = 0; c < 3; c++) out[i + c] = channel.length === 1 ? (k === 3 ? data[i + 3] * one : bend(data[i + k])) : bend(data[i + c]);
      out[i + 3] = channel === 'rgba' ? data[i + 3] * one : 255;
    }
    return out;
  }
  const draw = (pixels, w, h) => { const c = el('canvas', { width: w, height: h }); c.getContext('2d').putImageData(new ImageData(pixels, w, h), 0, 0); return c; };

  // ---- the list
  function sizeOf(t) {
    const d = t.image ?? {}, w = d.width ?? d.videoWidth ?? 0, h = d.height ?? 0;
    return d.complete === false ? [0, 0] : [w, h];
  }
  function describe(image) { // once its pixels have arrived
    const [w, h] = sizeOf(image.texture);
    if (!w || !h) return false;
    const t = image.texture;
    Object.assign(image, { width: w, height: h, ready: true, hdr: (t.type === THREE.HalfFloatType || t.type === THREE.FloatType) && !t.isCompressedTexture });
    image.up ??= t.flipY; // which end of the file is at v = 1
    const s = 112 / Math.max(w, h), tw = Math.max(1, Math.round(w * s)), th = Math.max(1, Math.round(h * s));
    if (/^(HTMLImageElement|ImageBitmap|HTMLCanvasElement)$/.test(t.image.constructor.name)) {
      image.thumb = el('canvas', { width: tw, height: th });
      const pen = image.thumb.getContext('2d');
      pen.imageSmoothingQuality = 'high';
      pen.drawImage(t.image, 0, 0, tw, th);
    } else {
      image.thumb = draw(shown(image, read(image, tw, th, { exact: false }), 'rgb'), tw, th);
      if (image !== chosen) free(image);
    }
    return true;
  }
  const plain = (s) => { try { return decodeURIComponent(s); } catch { return s; } }; // a % that means itself
  const fileName = (t) => { const src = t.image?.currentSrc || t.image?.src || '', known = stage.model?.names.get(src); return known ? known : /^(blob|data):/.test(src) ? '' : plain(src.split(/[?#]/)[0].split('/').pop()); };
  function fromModel() {
    const by = new Map();
    for (const mesh of stage.model?.meshes ?? []) for (const m of [mesh.userData.shaded].flat()) {
      for (const [slot, t] of [...Object.entries(m), ...Object.entries(m.userData.unused ?? {})]) {
        if (!t?.isTexture || t.isCubeTexture) continue;
        const known = by.get(t.source) ?? { texture: t, uses: [], from: 'model' };
        by.set(t.source, known);
        if (!known.uses.some((u) => u.material === m && u.slot === slot)) known.uses.push({ material: m, slot, texture: t });
      }
    }
    for (const i of by.values()) i.name = nameOf(i);
    return [...by.values()].sort((a, b) => a.name.localeCompare(b.name, 'en', { numeric: true }));
  }
  const nameOf = (i) => (
    i.texture.name || fileName(i.texture) || `${i.uses[0].material.name || 'Material'} ${(SLOTS[i.uses[0].slot] ?? i.uses[0].slot).toLowerCase()}`).split(/[\\/]/).pop();
  /** Some readers load a file again for every material. Those become one image. */
  function merge(image) {
    image.file = fileName(image.texture);
    image.name = nameOf(image);
    const twin = image.file && list.find((o) => o !== image && o.ready && o.from === 'model' && o.file === image.file && o.texture.colorSpace === image.texture.colorSpace);
    if (!twin) return;
    twin.uses.push(...image.uses);
    list = list.filter((o) => o !== image);
    if (chosen === image) { free(image); chosen = twin; }
  }
  function refresh() { // the model changed
    const opened = list.filter((i) => i.from === 'file');
    for (const i of list) if (i.from === 'model') free(i);
    list = [...fromModel(), ...opened];
    if (!list.includes(chosen)) chosen = list[0] ?? null;
    wait();
  }
  /** Textures load after the model, so look again until they are all there. */
  function wait(tries = 0) {
    clearTimeout(timer);
    const before = list.filter((i) => i.ready).length;
    const late = list.filter((i) => !i.ready && !describe(i)), fresh = list.filter((i) => i.ready && i.from === 'model' && i.file === undefined);
    fresh.forEach(merge);
    // give up after 20 seconds, but not on one that is still coming in
    const more = late.length && (tries < 100 || late.some((i) => i.texture.image?.complete === false));
    if (more) timer = setTimeout(() => wait(tries + 1), tries < 100 ? 200 : 2000);
    else for (const i of late) i.lost = true;
    if (tries && more && !fresh.length && list.filter((i) => i.ready).length === before) return; // nothing new
    bus.emit('list', list);
    bus.emit('pick', chosen);
  }
  function pick(image) {
    if (image === chosen) return;
    free(chosen);
    chosen = image;
    if (stage.view === 'texture') wear(image);
    bus.emit('pick', image);
  }
  // A file on its own goes on the whole model. Formats differ in which end of an image is up, so it may need turning.
  function forModel(image) {
    if (!image?.ready || image.from === 'model') return image?.texture ?? null;
    if (image.dressed?.model !== stage.model) {
      image.dressed?.texture.dispose();
      const t = image.texture.clone();
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      if (image.up === /^gl/.test(stage.model?.kind)) { t.repeat.y = -1; t.offset.y = 1; }
      t.needsUpdate = true;
      image.dressed = { model: stage.model, texture: t };
    }
    return image.dressed.texture;
  }

  const wear = (image) => stage.showTexture(forModel(image), image?.from === 'model' ? image.uses.map((u) => u.texture.source) : undefined);

  // ---- files
  async function load(file) {
    const kind = endOf(file.name), url = URL.createObjectURL(file), at = (path) => new URL('../vendor/three/addons/libs/' + path, import.meta.url).href;
    let packed = null;
    try {
      const addon = { hdr: ['RGBELoader', 'RGBELoader'], exr: ['EXRLoader', 'EXRLoader'], tga: ['TGALoader', 'TGALoader'], ktx2: ['KTX2Loader', 'KTX2Loader'] }[kind];
      const Loader = addon ? (await import(`three/addons/loaders/${addon[0]}.js`))[addon[1]] : THREE.TextureLoader, loader = new Loader();
      if (kind === 'ktx2') packed = loader.setTranscoderPath(at('basis/')).detectSupport(renderer);
      const texture = await loader.loadAsync(url);
      if (!addon) texture.colorSpace = THREE.NoColorSpace; // show the numbers in the file
      return { texture, name: file.name, bytes: file.size, uses: [], from: 'file', up: kind === 'exr' ? true : undefined };
    } finally { URL.revokeObjectURL(url); packed?.dispose(); }
  }
  /** Opens image files. Gives the names of those that could not be read. */
  async function open(files) {
    const bad = [];
    let last = null;
    for (const f of files) try { last = await load(f); list.push(last); } catch (e) { console.error(e); bad.push(f.name); }
    if (last) { free(chosen); chosen = last; wait(); if (stage.view === 'texture') wear(last); }
    return bad;
  }
  function close(image) {
    if (image?.from !== 'file') return;
    const at = list.indexOf(image);
    list = list.filter((i) => i !== image);
    if (chosen === image) { chosen = list[Math.min(at, list.length - 1)] ?? null; if (stage.view === 'texture') wear(chosen); }
    free(image);
    image.texture.dispose();
    image.dressed?.texture.dispose();
    bus.emit('list', list);
    bus.emit('pick', chosen);
  }

  let sleeping = false, behind = false; // behind: another model came while asleep
  const off = stage.on('model', () => { if (sleeping) behind = true; else refresh(); });
  refresh();

  return {
    on: bus.on, canvas, renderer, look, open, close, pick, read, setUp,
    get list() { return list; }, get chosen() { return chosen; },
    set(name, value) { look[name] = value; bus.emit('look', look); },
    /** Shows the chosen image on the model, or the model as it was. */
    onModel(on) { if (on) wear(chosen); else stage.showTexture(null); },
    /** The image as the current channel shows it, in full size, given to done(blob). */
    picture(image, done) { const { width: w, height: h } = image; draw(shown(image, read(image, w, h, { bytes: !image.hdr }), look.channel), w, h).toBlob(done); },
    /** Lowest, highest and average value of every channel and how often each value occurs, from a grid of samples. */
    measure(image) {
      if (image.stats) return image.stats;
      const w = Math.min(image.width, 512), h = Math.min(image.height, 512), data = read(image, w, h, { bytes: !image.hdr }), unit = image.hdr ? 1 : 1 / 255, n = w * h, BINS = 64;
      const top = image.hdr ? data.reduce((a, x, i) => (i % 4 < 3 && x > a ? x : a), 1) : 1;
      return (image.stats = { top, whole: w === image.width && h === image.height, channels: [0, 1, 2, 3].map((c) => {
        // bright images reach far above 1, so those are counted in stops: from 10 below white up to the brightest
        const bins = new Uint32Array(BINS), stops = image.hdr && c < 3, reach = 10 + Math.log2(top), place = (x) => (stops ? (x > 0 ? (Math.log2(x) + 10) / reach : 0) : x);
        let low = Infinity, high = -Infinity, sum = 0;
        for (let i = c; i < data.length; i += 4) { const x = data[i] * unit; low = Math.min(low, x); high = Math.max(high, x); sum += x; bins[Math.min(BINS - 1, Math.max(0, Math.floor(place(x) * BINS)))]++; }
        return { low, high, mean: sum / n, bins };
      }) });
    },
    /** No window needs it: stop looking, and give the memory on the graphics card back. */
    sleep() {
      sleeping = true;
      clearTimeout(timer);
      if (stage.view === 'texture') stage.showTexture(null);
      list.forEach(free);
      renderer.setSize(1, 1, false);
      bus.emit('sleep');
    },
    wake() { sleeping = false; if (behind) { behind = false; refresh(); } else wait(); },
    dispose() { clearTimeout(timer); off(); list.forEach(free); for (const i of list) if (i.from === 'file') { i.texture.dispose(); i.dressed?.texture.dispose(); } renderer.dispose(); renderer.forceContextLoss(); bus.clear(); },
  };
}

export const openImages = (shell) => shell.pickFiles({ accept: OPENS.map((e) => '.' + e).join(), multiple: true }, (files) => tryOpen(shell, files));
export async function tryOpen(shell, files) {
  const images = shell.use('images'), fit = files.filter((f) => OPENS.includes(endOf(f.name)));
  const bad = [...files.filter((f) => !fit.includes(f)).map((f) => f.name), ...await images.open(fit)];
  shell.emit('image trouble', bad.length ? `${bad.slice(0, 3).join(', ')} could not be opened. The inspector reads ${OPENS.join(', ')}.` : '');
}
