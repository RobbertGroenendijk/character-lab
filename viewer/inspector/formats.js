// Opens a model of any format the viewer knows. Every reader is fetched when a file first needs it.
import * as THREE from 'three';

const addons = (name) => import('three/addons/' + name);
const near = (path) => new URL('../vendor/three/addons/libs/' + path, import.meta.url).href;

/** What can be opened. unit: metres per unit, or null when the format does not say. up: the axis that points up. */
export const FORMATS = {
  fbx: { name: 'FBX' }, glb: { name: 'glTF' }, gltf: { name: 'glTF' }, dae: { name: 'Collada' },
  obj: { name: 'OBJ', unit: null }, ply: { name: 'PLY', unit: null }, stl: { name: 'STL', unit: null, up: 'z' }, '3mf': { name: '3MF', unit: 0.001, up: 'z' },
};
export const kindOf = (name) => { const k = name.split(/[?#]/)[0].split('.').pop().toLowerCase(); return FORMATS[k] ? k : null; };

const READ = {
  async fbx({ buffer, base, manager }) {
    const { FBXLoader } = await addons('loaders/FBXLoader.js'), group = new FBXLoader(manager).parse(buffer, base);
    group.scale.multiplyScalar((group.userData.unitScaleFactor ?? 1) / 100);
    return group;
  },
  async glb({ buffer, base, manager, renderer }) {
    const [{ GLTFLoader }, { DRACOLoader }, { KTX2Loader }, { MeshoptDecoder }] = await Promise.all(['loaders/GLTFLoader.js', 'loaders/DRACOLoader.js', 'loaders/KTX2Loader.js', 'libs/meshopt_decoder.module.js'].map(addons));
    // the unpackers come from this site, so they skip the list of files the reader brought
    const draco = new DRACOLoader().setDecoderPath(near('draco/gltf/')), ktx = new KTX2Loader().setTranscoderPath(near('basis/')).detectSupport(renderer);
    try {
      const { scene, animations } = await new GLTFLoader(manager).setDRACOLoader(draco).setKTX2Loader(ktx).setMeshoptDecoder(MeshoptDecoder).parseAsync(buffer, base);
      scene.animations = animations;
      return scene;
    } finally { draco.dispose(); ktx.dispose(); }
  },
  async dae({ text, base, manager }) {
    const { ColladaLoader } = await addons('loaders/ColladaLoader.js'), got = new ColladaLoader(manager).parse(text(), base);
    if (!got?.scene) throw new Error('No scene');
    return got.scene;
  },
  async obj({ text, base, manager, sibling }) {
    const [{ OBJLoader }, { MTLLoader }] = await Promise.all(['loaders/OBJLoader.js', 'loaders/MTLLoader.js'].map(addons));
    const body = text(), loader = new OBJLoader(manager);
    for (const [, name] of body.matchAll(/^mtllib\s+(.+?)\s*$/gm)) {
      const file = await sibling(name);
      if (!file) continue;
      const set = new MTLLoader(manager).setMaterialOptions({ side: THREE.DoubleSide }).parse(new TextDecoder().decode(file), base);
      set.preload();
      loader.setMaterials(set);
      break;
    }
    return loader.parse(body);
  },
  async stl({ buffer }) {
    const { STLLoader } = await addons('loaders/STLLoader.js');
    return solo(new STLLoader().parse(buffer));
  },
  async ply({ buffer }) {
    const { PLYLoader } = await addons('loaders/PLYLoader.js'), loader = new PLYLoader();
    // Any property the format does not know by itself is kept under its own name.
    const head = new TextDecoder().decode(new Uint8Array(buffer, 0, Math.min(buffer.byteLength, 20000))).split('end_header')[0], own = {};
    const vertex = head.split(/^element\s+/m).find((e) => e.startsWith('vertex')) ?? '';
    for (const [, name] of vertex.matchAll(/^property\s+(?!list)\S+\s+(\S+)/gm)) if (!/^(x|y|z|p[xyz]|pos[xyz]|n[xyz]|normal[xyz]|s|t|u|v|texture_[uv]|t[xy]|red|green|blue|r|g|b|diffuse_(red|green|blue))$/.test(name)) own[name] = [name];
    loader.setCustomPropertyNameMapping(own);
    const g = loader.parse(buffer);
    if (/^element\s+face\s+[1-9]/m.test(head)) return solo(g);
    const colours = !!g.attributes.color;
    return new THREE.Group().add(new THREE.Points(g, new THREE.PointsMaterial({ size: 2, sizeAttenuation: false, vertexColors: colours, color: colours ? '#ffffff' : '#c8c8c8' })));
  },
  async '3mf'({ buffer, manager }) {
    const { ThreeMFLoader } = await addons('loaders/3MFLoader.js');
    return new ThreeMFLoader(manager).parse(buffer);
  },
};
READ.gltf = READ.glb;

function solo(geometry) {
  const colours = !!geometry.attributes.color;
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: colours ? '#ffffff' : '#a8a8a8', vertexColors: colours, roughness: 0.7, side: THREE.DoubleSide }));
  mesh.name = 'Mesh';
  return new THREE.Group().add(mesh);
}

/**
 * Opens a model. source: { url } for a file on this site, or { main, files } for files the reader chose, where
 * files holds everything picked with it: textures, .bin and .mtl files, found by name.
 * Gives { group, clips, buffer, kind, unitless, missing, names }. names: address of a chosen file -> its name. missing fills up while textures load; late() runs when it does,
 * and loaded() when they are all there. signal stops it.
 */
export async function openModel(source, { renderer, late, loaded, signal }) {
  const name = source.main?.name ?? source.url, kind = kindOf(name), format = FORMATS[kind];
  if (!format) throw new Error('Unknown format');
  const missing = new Set(), links = [], names = new Map(), manager = new THREE.LoadingManager();
  const plain = (path) => { let p = path.split(/[?#]/)[0]; try { p = decodeURIComponent(p); } catch { /* a % that means itself */ } return p.split(/[\\/]/).pop(); };
  const chosen = (path) => files.get(plain(path).toLowerCase());
  const files = new Map((source.files ?? []).map((f) => [f.name.toLowerCase(), f]));
  let base = '';
  if (source.url) base = THREE.LoaderUtils.extractUrlBase(source.url);
  manager.setURLModifier((url) => {
    if (url.startsWith('blob:')) links.push(url); // a picture from inside the model: let go of it once it is read
    if (source.url || /^(blob|data):/.test(url)) return url;
    const file = chosen(url);
    if (!file) { missing.add(plain(url)); late?.(); return 'data:,'; }
    const link = URL.createObjectURL(file);
    links.push(link);
    names.set(link, file.name);
    return link;
  });
  manager.onError = (url) => { if (url !== 'data:,' && !url.startsWith('blob:')) { missing.add(plain(url)); late?.(); } };
  manager.onLoad = () => { for (const l of links.splice(0)) URL.revokeObjectURL(l); loaded?.(); };

  const [answer] = await Promise.all([
    source.url ? fetch(source.url, { signal }) : source.main,
    /^gl/.test(kind) ? null : addons('loaders/TGALoader.js').then(({ TGALoader }) => manager.addHandler(/\.tga$/i, new TGALoader(manager))),
    kind === 'fbx' && addons('loaders/FBXLoader.js'), // the reader comes in along with the file
  ]);
  if (answer.ok === false) throw new Error(answer.status);
  const buffer = await answer.arrayBuffer(); // kept: its attributes are read later, and it can be saved again
  signal?.throwIfAborted(); // reading takes a while, so not for a model nobody waits for
  const sibling = async (path) => {
    if (source.url) { const r = await fetch(base + path); if (r.ok) return r.arrayBuffer(); } else if (chosen(path)) return chosen(path).arrayBuffer();
    missing.add(plain(path));
    return null;
  };
  let group;
  try { group = await READ[kind]({ buffer, text: () => new TextDecoder().decode(buffer), base, manager, sibling, renderer }); } catch (e) { e.missing = missing; throw e; }
  const clips = group.animations ?? [];
  if (format.unit) group.scale.multiplyScalar(format.unit);
  if (format.up === 'z') { // stand it up, whatever turn it had itself
    group = Object.assign(new THREE.Group(), { name: group.name }).add(group);
    group.rotation.x = -Math.PI / 2;
  }
  // a glow whose picture is missing would light up the whole surface
  if (missing.size) group.traverse((o) => { for (const m of [o.material ?? []].flat()) if (m.emissive && !m.emissiveMap) m.emissive.set(0); });
  group.traverse((o) => {
    if (o.isLight) o.visible = false; // the display options light the scene
    if (o.isMesh && !o.geometry.attributes.normal && ![o.material].flat().some((m) => m.flatShading)) o.geometry.computeVertexNormals();
  });
  return { group, clips, buffer, kind, unitless: format.unit === null, missing, names };
}
