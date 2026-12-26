// Reads everything an FBX stores on its geometry, by name, and shows it on the model.
//
// The 3D loader keeps only what it needs to draw. This reads the same file again and finds every layer:
// normals, UVs, colours, creases and so on, and the user data layer where programs such as Houdini put
// their own attributes. geometry.userData.source (added to FBXLoader.js) links triangles to FBX corners.
import * as THREE from 'three';
import * as fflate from 'three/addons/libs/fflate.module.js';

// ================================================================ the file as a tree of { name, props, kids }
export function parse(buffer) {
  const head = new Uint8Array(buffer, 0, Math.min(18, buffer.byteLength));
  return String.fromCharCode(...head) === 'Kaydara FBX Binary' ? parseBinary(buffer) : parseText(new TextDecoder().decode(buffer));
}

const isList = (v) => v && typeof v === 'object' && (Array.isArray(v) || ArrayBuffer.isView(v) || v.lazy);
const open = (v) => (v?.lazy ? v.get() : v);
const first = (node, name) => node.kids.find((k) => k.name === name);
const all = (node, name) => node.kids.filter((k) => k.name === name);
const prop = (node, name) => first(node, name)?.props[0];

function parseBinary(buffer) {
  const view = new DataView(buffer), bytes = new Uint8Array(buffer), text = new TextDecoder();
  const wide = view.getUint32(23, true) >= 7500; // later versions use 64-bit sizes
  const big = (p) => Number(view.getBigInt64(p, true));
  const size = (p) => (wide ? big(p) : view.getUint32(p, true));
  const w = wide ? 8 : 4;

  function list(p, type) {
    const count = view.getUint32(p, true), packed = view.getUint32(p + 4, true), length = view.getUint32(p + 8, true);
    let ready = null; // unpacked only when somebody asks
    return { lazy: true, count, end: p + 12 + length, get() {
      if (ready) return ready;
      const raw = bytes.subarray(p + 12, p + 12 + length);
      const data = (packed ? fflate.unzlibSync(raw) : raw).slice().buffer;
      if (type === 'l') ready = Float64Array.from(new BigInt64Array(data), Number);
      else ready = new { f: Float32Array, d: Float64Array, i: Int32Array, b: Uint8Array, c: Uint8Array }[type](data);
      return ready;
    } };
  }

  function node(p) {
    const end = size(p), count = size(p + w), length = view.getUint8(p + 3 * w);
    if (!end) return null;
    const out = { name: text.decode(bytes.subarray(p + 3 * w + 1, p + 3 * w + 1 + length)), props: [], kids: [], end };
    p += 3 * w + 1 + length;
    for (let i = 0; i < count; i++) {
      const t = String.fromCharCode(bytes[p++]);
      if (t === 'Y') { out.props.push(view.getInt16(p, true)); p += 2; }
      else if (t === 'C' || t === 'B') { out.props.push(bytes[p] & 1); p += 1; }
      else if (t === 'I') { out.props.push(view.getInt32(p, true)); p += 4; }
      else if (t === 'F') { out.props.push(view.getFloat32(p, true)); p += 4; }
      else if (t === 'D') { out.props.push(view.getFloat64(p, true)); p += 8; }
      else if (t === 'L') { out.props.push(big(p)); p += 8; }
      else if (t === 'S' || t === 'R') {
        const n = view.getUint32(p, true);
        out.props.push(t === 'S' ? text.decode(bytes.subarray(p + 4, p + 4 + n)) : null); // raw blobs (images) are not needed
        p += 4 + n;
      } else if ('fdlibc'.includes(t)) { const a = list(p, t); out.props.push(a); p = a.end; }
      else throw new Error('Unknown FBX value ' + t);
    }
    while (p < end) {
      const kid = node(p);
      if (!kid) break;
      out.kids.push(kid);
      p = kid.end;
    }
    return out;
  }

  const root = { name: '', props: [], kids: [] };
  for (let p = 27; p < buffer.byteLength - 3 * w;) {
    const kid = node(p);
    if (!kid) break;
    root.kids.push(kid);
    p = kid.end;
  }
  return root;
}

function parseText(s) {
  let p = 0;
  const skip = (lines) => {
    for (;;) {
      const c = s[p];
      if (c === ' ' || c === '\t' || c === '\r' || (lines && c === '\n')) p++;
      else if (c === ';') while (p < s.length && s[p] !== '\n') p++;
      else return;
    }
  };
  function kids() {
    const out = [];
    for (;;) {
      skip(true);
      if (p >= s.length || s[p] === '}') { p++; return out; }
      const colon = s.indexOf(':', p);
      if (colon < 0) { p = s.length; return out; }
      const node = { name: s.slice(p, colon).trim(), props: [], kids: [] };
      p = colon + 1;
      let more = true, size = false;
      while (more) {
        skip(false);
        more = false;
        const c = s[p];
        if (c === '"') { const e = s.indexOf('"', p + 1); node.props.push(s.slice(p + 1, e)); p = e + 1; }
        else if (c === '*') { size = true; p++; while (/\d/.test(s[p])) p++; }
        else if (c !== '{' && c !== '\n' && c !== '}' && c !== ',' && p < s.length) {
          const from = p;
          while (p < s.length && !' \t\r\n,{}'.includes(s[p])) p++;
          const word = s.slice(from, p);
          node.props.push(word !== '' && !isNaN(word) ? Number(word) : word);
        }
        skip(false);
        if (s[p] === ',') { p++; skip(true); more = true; }
        else if (s[p] === '{') { p++; node.kids = kids(); }
      }
      if (size) node.props = [first(node, 'a')?.props ?? []];
      out.push(node);
    }
  }
  return { name: '', props: [], kids: kids() };
}

// ================================================================ what is stored on every mesh
// Field names per layer: values, index, numbers per value, how to show it.
const LAYERS = {
  Normal: ['Normals', 'NormalsIndex', 3, 'Normals', 'Normal'],
  Tangent: ['Tangents', 'TangentsIndex', 3, 'Normals', 'Tangent'],
  Binormal: ['Binormals', 'BinormalsIndex', 3, 'Normals', 'Binormal'],
  UV: ['UV', 'UVIndex', 2, 'UVs', 'UV'],
  Color: ['Colors', 'ColorIndex', 4, 'Colours', 'Colour'],
  Material: ['Materials', null, 1, 'Surface', 'Material'],
  Smoothing: ['Smoothing', null, 1, 'Surface', 'Smoothing'],
  EdgeCrease: ['EdgeCrease', 'EdgeCreaseIndex', 1, 'Surface', 'Edge crease'],
  VertexCrease: ['VertexCrease', 'VertexCreaseIndex', 1, 'Surface', 'Vertex crease'],
  Visibility: ['Visibility', null, 1, 'Surface', 'Visibility'],
  Hole: ['Hole', 'HoleIndex', 1, 'Surface', 'Hole'],
  PolygonGroup: ['PolygonGroup', null, 1, 'Surface', 'Polygon group'],
};
const DOMAINS = { ByPolygonVertex: 'corner', ByVertice: 'point', ByVertex: 'point', ByControlPoint: 'point', ByPolygon: 'face', ByEdge: 'edge', AllSame: 'object' };
const GROUPS = ['User data', 'Colours', 'UVs', 'Normals', 'Surface', 'Skin', 'Blend shapes', 'Object properties', 'Structure'];
const clean = (name) => String(name ?? '').split('\0')[0].replace(/^\w+::/, '');

/** Every attribute in the file: [{ name, group, kind, size, domain, on: Map(geometry id -> source) }] */
export function collect(root, meshes) {
  const objects = new Map(), up = new Map(), down = new Map();
  for (const o of first(root, 'Objects')?.kids ?? []) objects.set(o.props[0], o);
  for (const { props: [, a, b] } of first(root, 'Connections')?.kids ?? []) {
    (up.get(a) ?? up.set(a, []).get(a)).push(b);
    (down.get(b) ?? down.set(b, []).get(b)).push(a);
  }
  const near = (map, id, type) => (map.get(id) ?? []).map((i) => objects.get(i)).filter((o) => o?.name === type);
  const found = new Map();
  const shapes = new Map(); // geometry id -> layout of its corners

  const add = (id, group, name, source) => {
    if (!source.values.length) return;
    const text = typeof source.values[0] === 'string';
    const kind = source.kind ?? (text ? 'text' : source.size === 1 ? 'number' : source.size === 2 ? 'uv' : source.size === 3 ? 'vector' : 'list');
    // meshes may store the same thing per point or per corner: one entry. Edges are drawn apart.
    const key = [group, name, kind, source.size, source.domain === 'edge'].join('|');
    if (!found.has(key)) found.set(key, { name, group, kind, size: source.size, domain: source.domain, domains: new Set(), type: source.type, on: new Map() });
    found.get(key).on.set(id, source);
    found.get(key).domains.add(source.domain);
  };

  for (const id of new Set(meshes.map((m) => m.geometry.userData.source?.id))) {
    const geo = objects.get(id);
    if (!geo) continue;
    const signed = open(prop(geo, 'PolygonVertexIndex')) ?? [];
    const count = signed.length, point = new Uint32Array(count), face = new Uint32Array(count), sides = [];
    let f = 0, start = 0;
    for (let i = 0; i < count; i++) {
      const last = signed[i] < 0;
      point[i] = last ? ~signed[i] : signed[i];
      face[i] = f;
      if (last) { sides.push(i + 1 - start); start = i + 1; f++; }
    }
    const places = open(prop(geo, 'Vertices')) ?? [];
    const edges = open(prop(geo, 'Edges')) ?? [];
    const layout = { point, face, edges, sizes: { corner: count, point: places.length / 3, face: f, edge: edges.length, object: 1 } };
    shapes.set(id, layout);

    const read = (layer, values, index, size) => {
      const domain = DOMAINS[prop(layer, 'MappingInformationType')] ?? 'corner';
      values = open(values);
      index = /^Index/.test(prop(layer, 'ReferenceInformationType') ?? '') ? open(index) : null;
      if (!values || !isList(values) || (domain === 'edge' && !edges.length)) return null;
      if (!size) { // user data does not say how many numbers belong together, so count them
        let n = layout.sizes[domain];
        if (index) { n = 1; for (const i of index) if (i >= n) n = i + 1; }
        size = Math.max(1, Math.round(values.length / Math.max(n, 1)));
      }
      return { values, index: index?.length ? index : null, size, domain };
    };
    const model = near(up, id, 'Model')[0];
    for (const layer of geo.kids) {
      const type = /^LayerElement(\w+)$/.exec(layer.name)?.[1];
      if (!type) continue;
      const set = prop(layer, 'Name');
      if (type === 'UserData') {
        const parts = [];
        for (const a of all(layer, 'UserDataArray')) {
          const data = first(a, 'UserData') ?? a.kids.find((k) => isList(k.props[0]) && !/Index/.test(k.name));
          if (!data) continue;
          const values = isList(data.props[0]) ? data.props[0] : data.props; // text is stored as separate values
          const source = read(layer, values, prop(layer, 'UserDataIndex') ?? prop(a, 'UserDataIndex'), 0);
          if (!source) continue;
          source.type = prop(a, 'UserDataType');
          const name = String(prop(a, 'UserDataName') ?? set ?? 'user data');
          if (source.size >= 3 && source.size <= 4 && (/colou?r/i.test(source.type ?? '') || /^cd$|colou?r/i.test(name))) source.kind = 'color';
          parts.push([name, source]);
        }
        for (const [name, source] of joined(parts)) add(id, 'User data', name, source);
        for (const [name, source] of parts) add(id, 'User data', name, source);
        continue;
      }
      let [field, index, size, group, label] = LAYERS[type] ?? [layer.kids.find((k) => isList(k.props[0]) && !/Index$/.test(k.name))?.name, null, 0, 'Surface', type];
      const source = field && read(layer, prop(layer, field), index && prop(layer, index), size);
      if (!source) continue;
      if (type === 'Color') source.kind = 'color';
      if (type === 'Smoothing' && source.domain === 'edge') label = 'Smooth edges';
      if (type === 'Material') {
        const names = model ? near(down, model.props[0], 'Material').map((m) => clean(m.props[1])) : [];
        source.values = Array.from(source.values, (i) => names[i] ?? 'slot ' + i);
        source.index = null; // here the "index" is the value itself
      }
      add(id, group, set && set !== label ? `${label}: ${set}` : LAYERS[type] || !set ? label : set, source);
    }

    // skin, from the file itself, so more than four bones per point still show
    const total = new Float32Array(layout.sizes.point), bones = new Uint8Array(layout.sizes.point), most = new Float32Array(layout.sizes.point), who = new Array(layout.sizes.point).fill('none');
    let skinned = false;
    for (const skin of near(down, id, 'Deformer')) for (const cluster of near(down, skin.props[0], 'Deformer')) {
      const points = open(prop(cluster, 'Indexes')), weights = open(prop(cluster, 'Weights'));
      if (!points || !weights || !weights.length) continue;
      const bone = near(down, cluster.props[0], 'Model')[0];
      skinned = true;
      for (let i = 0; i < points.length; i++) {
        const v = points[i], x = weights[i];
        if (x <= 0) continue;
        total[v] += x; bones[v]++;
        if (x > most[v]) { most[v] = x; who[v] = clean((bone ?? cluster).props[1]); }
      }
    }
    if (skinned) {
      add(id, 'Skin', 'Strongest bone', { values: who, size: 1, domain: 'point' });
      add(id, 'Skin', 'Bones per point', { values: bones, size: 1, domain: 'point' });
      add(id, 'Skin', 'Total weight', { values: total, size: 1, domain: 'point' });
    }
    for (const blend of near(down, id, 'Deformer')) for (const channel of near(down, blend.props[0], 'Deformer')) for (const shape of near(down, channel.props[0], 'Geometry')) {
      const points = open(prop(shape, 'Indexes')) ?? [], moves = open(prop(shape, 'Vertices')) ?? [], values = new Float32Array(places.length);
      for (let i = 0; i < points.length; i++) for (let k = 0; k < 3; k++) values[points[i] * 3 + k] = moves[i * 3 + k];
      add(id, 'Blend shapes', clean(shape.props[1]) || 'Shape', { values, size: 3, domain: 'point' });
    }
    // custom properties on the object or its mesh are marked with a U
    for (const holder of [model, geo]) for (const { props: [name, type, , flags, ...values] } of (holder && first(holder, 'Properties70')?.kids) ?? []) {
      if (!String(flags ?? '').includes('U') || !values.length || values[0] === null || /^UDP3DSMAX$/.test(name)) continue;
      add(id, 'Object properties', name, { values, size: values.length, domain: 'object', type, kind: /colou?r/i.test(type) && values.length === 3 ? 'color' : undefined });
    }
    const steps = (n) => Uint32Array.from({ length: n }, (_, i) => i);
    add(id, 'Structure', 'Position', { values: places, size: 3, domain: 'point' });
    add(id, 'Structure', 'Point number', { values: steps(layout.sizes.point), size: 1, domain: 'point' });
    add(id, 'Structure', 'Corner number', { values: steps(count), size: 1, domain: 'corner' });
    add(id, 'Structure', 'Face number', { values: steps(f), size: 1, domain: 'face' });
    add(id, 'Structure', 'Sides per face', { values: sides, size: 1, domain: 'face' });
    add(id, 'Structure', 'Object', { values: [clean((model ?? geo).props[1])], size: 1, domain: 'object' });
  }
  const list = [...found.values()].sort((a, b) => GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group));
  return { list, shapes };
}

/** The same for the other formats, from what their reader put on each mesh. There every vertex is a point. */
export function collectBuffers(meshes) {
  const found = new Map(), shapes = new Map(), steps = (n) => Uint32Array.from({ length: n }, (_, i) => i);
  const add = (id, group, name, source) => {
    const text = typeof source.values[0] === 'string';
    source.kind ??= text ? 'text' : source.size === 1 ? 'number' : source.size === 2 ? 'uv' : source.size === 3 ? 'vector' : 'list';
    const key = [group, name, source.kind, source.size].join('|');
    if (!found.has(key)) found.set(key, { name, group, kind: source.kind, size: source.size, domain: source.domain, domains: new Set(), on: new Map() });
    found.get(key).on.set(id, source);
    found.get(key).domains.add(source.domain);
  };
  for (const mesh of meshes) {
    const g = mesh.geometry, n = g.attributes.position.count, id = mesh.uuid, all = steps(n), skin = {};
    // a mesh of its own even where two share their points: object properties differ
    if (g.userData.source) { mesh.geometry = g.clone(); mesh.geometry.userData = {}; }
    mesh.geometry.userData.source = { id, corners: all, transform: new THREE.Matrix4() };
    shapes.set(id, { point: all, face: g.index ? null : all.map((v) => Math.floor(v / 3)), edges: [], sizes: { corner: n, point: n, object: 1 } });
    for (const [name, a] of Object.entries(g.attributes)) {
      if (name === 'shown' || a.count !== n) continue;
      const size = a.itemSize, direct = !a.isInterleavedBufferAttribute && !a.normalized;
      const values = direct ? a.array : Float32Array.from({ length: n * size }, (_, i) => a.getComponent(Math.floor(i / size), i % size));
      const source = { values, index: null, size, domain: 'point' };
      if (/^skin(Index|Weight)$/.test(name)) skin[name] = values;
      else if (name === 'position') add(id, 'Structure', 'Position', source);
      else if (name === 'normal') add(id, 'Normals', 'Normal', source);
      else if (name === 'tangent') add(id, 'Normals', 'Tangent', { ...source, values: Float32Array.from({ length: n * 3 }, (_, i) => a.getComponent(Math.floor(i / 3), i % 3)), size: 3 });
      else if (/^uv\d?$/.test(name)) add(id, 'UVs', 'UV ' + (+(name[2] ?? 0) + 1), source);
      else if (/^texcoord_\d$/.test(name)) add(id, 'UVs', 'UV ' + (+name[9] + 1), source);
      else if (/^color(_\d)?$/.test(name)) add(id, 'Colours', 'Colour ' + (+(name[6] ?? 0) + 1), { ...source, kind: 'color' });
      else add(id, 'User data', name, source);
    }
    if (skin.skinIndex && skin.skinWeight) {
      const who = new Array(n), total = new Float32Array(n), many = new Uint8Array(n);
      for (let v = 0; v < n; v++) {
        let most = 0;
        who[v] = 'none';
        for (let k = v * 4; k < v * 4 + 4; k++) { const w = skin.skinWeight[k]; if (w <= 0) continue; total[v] += w; many[v]++; if (w > most) { most = w; who[v] = mesh.skeleton?.bones[skin.skinIndex[k]]?.name || 'bone ' + skin.skinIndex[k]; } }
      }
      add(id, 'Skin', 'Strongest bone', { values: who, size: 1, domain: 'point' });
      add(id, 'Skin', 'Bones per point', { values: many, size: 1, domain: 'point' });
      add(id, 'Skin', 'Total weight', { values: total, size: 1, domain: 'point' });
    }
    const m = mesh.userData.shaded ?? mesh.material;
    if (!Array.isArray(m)) add(id, 'Surface', 'Material', { values: [m.name || 'no name'], size: 1, domain: 'object' });
    // extras on the object, or on the group right above it
    for (const holder of [mesh.parent, mesh]) for (const [name, v] of Object.entries(holder?.userData ?? {})) {
      const values = Array.isArray(v) ? v : [v];
      if (/^(shaded|colors|wire|lines|unlit|heat|name)$/.test(name) || !values.length || values.length > 4 || !(values.every(Number.isFinite) || (values.length === 1 && /^(string|boolean)$/.test(typeof v)))) continue;
      add(id, 'Object properties', name, { values: values.map((x) => (typeof x === 'boolean' ? String(x) : x)), size: values.length, domain: 'object' });
    }
    add(id, 'Structure', 'Point number', { values: all, size: 1, domain: 'point' });
    add(id, 'Structure', 'Object', { values: [mesh.name || mesh.parent?.name || 'no name'], size: 1, domain: 'object' });
  }
  return { list: [...found.values()].sort((a, b) => GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group)), shapes };
}

// Some programs split a vector into v.x, v.y, v.z or v[0], v[1], v[2]. Offer the whole as well.
function joined(parts) {
  const sets = new Map(), out = [];
  for (const [name, source] of parts) {
    const m = /^(.+?)(?:[._]([xyzwrgba0-3])|\[([0-3])\]|([xyzXYZ]))$/.exec(name);
    if (!m || source.size !== 1 || typeof source.values[0] === 'string') continue;
    const part = (m[2] ?? m[3] ?? m[4]).toLowerCase(), at = 'xyzw'.includes(part) ? 'xyzw'.indexOf(part) : 'rgba'.includes(part) ? 'rgba'.indexOf(part) : +part;
    (sets.get(m[1]) ?? sets.set(m[1], []).get(m[1]))[at] = [source, 'rgba'.includes(part)];
  }
  for (const [name, set] of sets) {
    if (set.length < 3 || Array.from(set).some((s) => !s || s[0].values.length !== set[0][0].values.length)) continue;
    const n = set.length, values = new Float32Array(set[0][0].values.length * n);
    set.forEach(([s], k) => { for (let i = 0; i < s.values.length; i++) values[i * n + k] = s.values[i]; });
    out.push([name, { ...set[0][0], values, size: n, kind: set[0][1] || /^cd$|colou?r/i.test(name) ? 'color' : undefined }]);
  }
  return out;
}

// ================================================================ reading one value
/** Gives a function from a corner to where its value starts. */
function finder(layout, { domain, index, size }) {
  const via = { point: layout.point, face: layout.face }[domain], one = domain === 'object';
  return (corner) => { const i = one ? 0 : via ? via[corner] : corner; return (index ? index[i] : i) * size; };
}

// ================================================================ showing it
const PARTS = { uv: 'UV', vector: 'XYZ', color: 'RGBA' };
/** The ways to look at an attribute: [[id, label]], best first. */
export function visualisers(attr) {
  if (attr.kind === 'text') return [['values', 'By value']];
  if (attr.domain === 'edge') return [['edges', 'Lines']];
  const parts = Array.from({ length: attr.size }, (_, i) => ['ramp:' + i, PARTS[attr.kind]?.[i] ?? 'Part ' + (i + 1)]);
  if (attr.size === 1) return whole(attr) && attr.group !== 'Structure' || attr.name === 'Sides per face' ? [['values', 'By value'], ['ramp:0', 'Ramp']] : [['ramp:0', 'Ramp'], ['values', 'By value']];
  if (attr.kind === 'uv') return [['checker', 'Checker'], ['colour', 'As colour'], ...parts];
  if (attr.kind === 'color') return [['colour', 'Colour'], ...parts];
  if (attr.kind === 'vector') return [['colour', 'As colour'], ['arrows', 'Lines'], ['length', 'Length'], ...parts];
  return [...parts, ['length', 'Length']];
}
function whole(attr) {
  for (const { values } of attr.on.values()) for (let i = 0; i < Math.min(values.length, 4000); i++) if (values[i] !== Math.round(values[i])) return false;
  return true;
}

export const RAMP = ['#27348b', '#1f9fb4', '#7ccf5a', '#ffd23f', '#e5322d'];
const rgb = (hex) => { const n = parseInt(hex.slice(1), 16); return new THREE.Vector3(n >> 16, (n >> 8) & 255, n & 255).divideScalar(255); };
const swatch = (i) => { // far apart from its neighbours, and never too dark
  const h = (i * 0.618034) % 1, l = [0.62, 0.48, 0.74][i % 3], c = new THREE.Color().setHSL(h, 0.68, l, THREE.LinearSRGBColorSpace);
  return [c.r, c.g, c.b];
};

// Colours are drawn as they are, without lights or tone changes, so they match the legend.
const look = (more) => new THREE.ShaderMaterial({
  uniforms: { mode: { value: 0 }, low: { value: 0 }, high: { value: 1 }, ramp: { value: RAMP.map(rgb) }, form: { value: 1 } },
  vertexShader: `
    #include <common>
    #include <skinning_pars_vertex>
    attribute vec4 shown;
    varying vec4 value;
    varying vec3 at;
    void main() {
      value = shown;
      #include <skinbase_vertex>
      #include <begin_vertex>
      #include <skinning_vertex>
      #include <project_vertex>
      at = mvPosition.xyz;
    }`,
  fragmentShader: `
    uniform int mode; uniform float low; uniform float high; uniform vec3 ramp[5]; uniform float form;
    varying vec4 value;
    varying vec3 at;
    void main() {
      vec3 c = value.rgb;
      if (mode == 1) {
        float x = clamp((value.x - low) / max(high - low, 1e-12), 0.0, 1.0) * 4.0;
        c = ramp[0];
        for (int i = 0; i < 4; i++) c = mix(c, ramp[i + 1], clamp(x - float(i), 0.0, 1.0));
      } else if (mode == 2) {
        vec2 cell = value.xy * 16.0, w = max(fwidth(cell), vec2(1e-6));
        vec2 s = clamp((abs(fract(cell * 0.5) - 0.5) - 0.25) / w, -0.5, 0.5);
        float check = 0.5 - 2.0 * s.x * s.y;
        c = mix(vec3(0.20, 0.42, 0.62), vec3(0.93, 0.90, 0.82), check);
      }
      if (value.w < 0.5) c = vec3(0.23); // this mesh does not have the attribute
      // a soft shade by angle keeps the form readable
      if (form > 0.5) c *= 0.66 + 0.34 * abs(normalize(cross(dFdx(at), dFdy(at))).z);
      gl_FragColor = vec4(c, 1.0);
    }`,
  ...more,
});

export class AttributeView {
  constructor() {
    this.forget();
    this.skin = look({ side: THREE.DoubleSide });
    this.line = look({ wireframe: true });
    this.line.uniforms.form.value = 0;
  }

  /** Lets go of the model, which holds a lot of memory. */
  forget() { Object.assign(this, { model: null, list: [], shapes: new Map(), attr: null, how: null }); }

  /** Reads the file the first time its attributes are wanted. */
  load(model) {
    if (this.model === model) return;
    this.model = model;
    ({ list: this.list, shapes: this.shapes } = model.kind === 'fbx' ? collect(parse(model.buffer), model.meshes) : collectBuffers(model.meshes));
    this.attr = this.list[0] ?? null;
    this.how = null;
  }

  /** Prepares all meshes. Returns { kind: 'range', low, high } or { kind: 'values', items } or { kind: 'none' }. */
  show(attr, how) {
    this.attr = attr;
    this.how = how;
    const [mode, part] = how.split(':');
    const number = this.reader(attr, mode, +part);
    const lines = mode === 'arrows' || mode === 'edges';
    let low = Infinity, high = -Infinity;
    for (const s of attr.on.values()) for (let i = 0; i + s.size <= s.values.length; i += s.size) {
      const x = number(s.values, i);
      if (Number.isFinite(x)) { low = Math.min(low, x); high = Math.max(high, x); }
    }
    if (!(low <= high)) low = high = 0;
    if (high - low <= 1e-3 * Math.abs(high) || low === high) { low -= 0.5; high += 0.5; } // all the same: one colour, not noise
    const palette = mode === 'values' ? this.palette(attr) : null;
    const tint = mode === 'colour' ? this.tint(attr) : null;
    for (const mesh of this.model.meshes) {
      this.drop(mesh);
      const { corners } = mesh.geometry.userData.source ?? {}, id = mesh.geometry.userData.source?.id;
      const layout = this.shapes.get(id), source = attr.on.get(id);
      if (lines) { if (source && layout) this.draw(mesh, layout, source, mode, high); continue; }
      const out = new Float32Array(mesh.geometry.attributes.position.count * 4);
      const find = source && layout && finder(layout, source);
      if (find) for (let v = 0; v < corners.length; v++) {
        const i = find(corners[v]);
        if (!(i + source.size <= source.values.length)) continue;
        out[v * 4 + 3] = 1;
        if (palette) { const c = palette.colour.get(source.values[i]); out[v * 4] = c[0]; out[v * 4 + 1] = c[1]; out[v * 4 + 2] = c[2]; }
        else if (tint) for (let k = 0; k < 3; k++) out[v * 4 + k] = tint(source.values[i + k], k);
        else if (mode === 'checker') { out[v * 4] = source.values[i]; out[v * 4 + 1] = source.values[i + 1]; }
        else out[v * 4] = number(source.values, i);
      }
      mesh.geometry.setAttribute('shown', new THREE.BufferAttribute(out, 4));
    }
    this.lines = lines;
    this.skin.uniforms.mode.value = mode === 'checker' ? 2 : palette || tint ? 0 : 1;
    this.line.uniforms.mode.value = 1;
    this.range(low, high);
    if (palette) return { kind: 'values', items: palette.items };
    return tint || mode === 'checker' ? { kind: 'none' } : { kind: 'range', low, high };
  }

  range(low, high) {
    for (const m of [this.skin, this.line]) { m.uniforms.low.value = low; m.uniforms.high.value = high; }
  }

  reader(attr, mode, part) {
    if (mode === 'values' && attr.kind === 'text') return () => NaN;
    if (mode === 'arrows' || mode === 'length') return (v, i) => { let s = 0; for (let k = 0; k < attr.size; k++) s += v[i + k] ** 2; return Math.sqrt(s); };
    return (v, i) => v[i + (part || 0)];
  }

  palette(attr) {
    const count = new Map();
    for (const { values } of attr.on.values()) for (let i = 0; i < values.length; i++) count.set(values[i], (count.get(values[i]) ?? 0) + 1);
    const keys = [...count.keys()].sort((a, b) => (typeof a === 'number' ? a - b : String(a).localeCompare(String(b), 'en', { numeric: true })));
    const colour = new Map(keys.map((k, i) => [k, swatch(i)]));
    return { colour, items: keys.map((k) => ({ value: k, colour: colour.get(k) })) };
  }

  tint(attr) {
    if (attr.kind === 'color') return (x) => x;
    // Directions run from -1 to 1. Anything larger is fitted per axis, so positions become a gradient.
    const low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity];
    for (const { values, size } of attr.on.values()) for (let i = 0; i < values.length; i++) { const k = i % size; if (k < 3) { low[k] = Math.min(low[k], values[i]); high[k] = Math.max(high[k], values[i]); } }
    const all = Math.max(...high.filter(Number.isFinite).map(Math.abs), ...low.filter(Number.isFinite).map(Math.abs));
    if (attr.kind === 'uv') return (x, k) => (k < 2 ? x - Math.floor(x === 1 ? 0 : x) : 0);
    if (all <= 1.001) return (x) => x * 0.5 + 0.5;
    return (x, k) => (high[k] > low[k] ? (x - low[k]) / (high[k] - low[k]) : 0.5);
  }

  /** Edges or arrows, as thin triangles that a wireframe draws as lines, so they follow the skin. */
  draw(mesh, layout, source, mode, longest) {
    const g = mesh.geometry, { corners, transform } = g.userData.source;
    const from = [], to = [], value = [];
    if (mode === 'edges') {
      const vertex = new Int32Array(layout.point.length).fill(-1);
      for (let v = corners.length - 1; v >= 0; v--) vertex[corners[v]] = v;
      for (let e = 0; e < layout.edges.length; e++) {
        const [a, b] = ends(layout, e), i = (source.index ? source.index[e] : e) * source.size;
        if (vertex[a] < 0 || vertex[b] < 0) continue;
        from.push(vertex[a]); to.push(vertex[b]); value.push(source.values[i]);
      }
    }
    const spots = [];
    if (mode === 'arrows') {
      const seen = new Set(), find = finder(layout, source);
      for (let v = 0; v < corners.length; v++) {
        const i = find(corners[v]), key = layout.point[corners[v]] + '|' + [0, 1, 2].map((k) => Math.round(source.values[i + k] * 50)).join();
        if (!seen.has(key)) { seen.add(key); spots.push([v, i]); }
      }
    }
    const most = Math.max(200, Math.ceil(24000 / this.model.meshes.length)), step = Math.max(1, Math.ceil(spots.length / most));
    const n = mode === 'edges' ? from.length : Math.ceil(spots.length / step);
    if (!n) return;
    const plain = new THREE.BufferGeometry(), place = new Float32Array(n * 6), shown = new Float32Array(n * 8), index = new Uint32Array(n * 3);
    const P = g.attributes.position, d = new THREE.Vector3(), turn = new THREE.Matrix3().getNormalMatrix(transform);
    // file units: the model is scaled to metres afterwards
    const reach = this.model.size * 0.035 / this.model.group.scale.x / Math.max(mesh.getWorldScale(new THREE.Vector3()).x / this.model.group.scale.x, 1e-9);
    const joints = ['skinIndex', 'skinWeight'].filter((k) => g.attributes[k]).map((k) => ({ k, from: g.attributes[k], to: new g.attributes[k].array.constructor(n * 8) }));
    for (let i = 0; i < n; i++) {
      const [a, at] = mode === 'edges' ? [from[i]] : spots[i * step], b = mode === 'edges' ? to[i] : a;
      place.set([P.getX(a), P.getY(a), P.getZ(a), P.getX(b), P.getY(b), P.getZ(b)], i * 6);
      let x = value[i];
      if (mode === 'arrows') {
        d.fromArray(source.values, at);
        x = d.length();
        d.applyMatrix3(turn).normalize().multiplyScalar(reach * x / Math.max(longest, 1e-12));
        for (let k = 0; k < 3; k++) place[i * 6 + 3 + k] += d.getComponent(k);
      }
      for (const [k, v] of [[0, a], [1, b]]) {
        shown[i * 8 + k * 4] = x; shown[i * 8 + k * 4 + 3] = 1;
        for (const j of joints) for (let c = 0; c < 4; c++) j.to[i * 8 + k * 4 + c] = j.from.getComponent(v, c);
      }
      index.set([i * 2, i * 2 + 1, i * 2 + 1], i * 3);
    }
    plain.setAttribute('position', new THREE.BufferAttribute(place, 3));
    plain.setAttribute('shown', new THREE.BufferAttribute(shown, 4));
    for (const j of joints) plain.setAttribute(j.k, new THREE.BufferAttribute(j.to, 4));
    plain.setIndex(new THREE.BufferAttribute(index, 1));
    const over = mesh.isSkinnedMesh ? new THREE.SkinnedMesh(plain, this.line) : new THREE.Mesh(plain, this.line);
    if (mesh.isSkinnedMesh) over.bind(mesh.skeleton, mesh.bindMatrix);
    over.frustumCulled = false;
    if (mesh.boundingSphere) over.boundingSphere = mesh.boundingSphere;
    mesh.add(over);
    mesh.userData.lines = over;
  }

  drop(mesh) {
    mesh.geometry.deleteAttribute('shown');
    if (!mesh.userData.lines) return;
    mesh.userData.lines.removeFromParent();
    mesh.userData.lines.geometry.dispose();
    mesh.userData.lines = null;
  }

  hide() { for (const mesh of this.model?.meshes ?? []) this.drop(mesh); }

  /** What is stored under a tap. hit: a raycast result. */
  probe(hit) {
    const { source: fbx } = hit.object.geometry.userData, layout = this.shapes.get(fbx?.id), source = this.attr.on.get(fbx?.id);
    if (!layout) return '';
    const vertex = [hit.face.a, hit.face.b, hit.face.c], near = [0, 1, 2].sort((a, b) => hit.barycoord.getComponent(b) - hit.barycoord.getComponent(a));
    const corner = fbx.corners[vertex[near[0]]], other = fbx.corners[vertex[near[1]]];
    let i = source && source.domain !== 'edge' ? finder(layout, source)(corner) : -1;
    let where = `point ${layout.point[corner]}${layout.face ? `, face ${layout.face[corner]}` : ''}`;
    if (source?.domain === 'edge') {
      const pair = [layout.point[corner], layout.point[other]].sort().join();
      for (let e = 0; e < layout.edges.length; e++) if (ends(layout, e).map((c) => layout.point[c]).sort().join() === pair) { i = (source.index ? source.index[e] : e) * source.size; where = `edge ${e}`; break; }
      if (i < 0) return 'No edge here. Tap closer to one.';
    }
    if (!source) return `${hit.object.name} does not have ${this.attr.name}`;
    const values = Array.from({ length: source.size }, (_, k) => tidy(source.values[i + k])).join(', ');
    return `${this.attr.name} = ${values} (${where}, ${hit.object.name})`;
  }

  /** A line about the attribute itself. */
  about(attr) {
    const type = attr.type ? String(attr.type) : attr.kind === 'text' ? 'Text' : attr.size === 1 ? 'Number' : attr.size + ' numbers';
    const on = attr.on.size, of = this.shapes.size;
    return `${type}${attr.type && attr.size > 1 ? ' × ' + attr.size : ''}, one value per ${[...attr.domains].join(' or ')}${of > 1 && on < of ? `, on ${on} of ${of} meshes` : ''}`;
  }
}

export const tidy = (x) => (typeof x === 'number' ? String(+x.toPrecision(5)) : String(x));

// An edge starts at a corner and runs to the next corner of the same face.
function ends(layout, e) {
  const a = layout.edges[e], f = layout.face[a];
  let b = a + 1;
  if (layout.face[b] !== f) { b = a; while (b > 0 && layout.face[b - 1] === f) b--; }
  return [a, b];
}
