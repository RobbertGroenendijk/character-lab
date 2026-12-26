// The Texture window: one image, to move around in and zoom, by channel, tiled, or with the UVs of the model on it.
import * as THREE from 'three';
import { el, html, icon } from '../shell/dom.js';
import { CHANNELS, READ, tryOpen } from './images.js';

const PAGE = `
<div class="texture">
  <div class="tools" role="toolbar" aria-label="Texture">
    <div class="set" id="channels" role="group" aria-label="Channel"></div>
    <div class="set">
      <button id="uv" title="UVs of the model (U)" aria-pressed="false">UV</button>
      <button id="tile" class="square" title="Repeat (T)" aria-label="Repeat" aria-pressed="false">${icon('M2 2h5v5H2zM9 2h5v5H9zM2 9h5v5H2zM9 9h5v5H9z')}</button>
      <button id="wear" class="square" title="Show on the model (M)" aria-label="Show on the model" aria-pressed="false">${icon('M8 1.8l5.5 3v6.4L8 14.2l-5.5-3V4.8zM2.5 4.8L8 8l5.5-3.2M8 8v6.2')}</button>
      <button id="whole" class="square" title="Fit in the window (F)" aria-label="Fit in the window">${icon('M2 5V2h3M11 2h3v3M14 11v3h-3M5 14H2v-3')}</button>
    </div>
    <label class="set light" id="light" hidden><span>Exposure</span><input type="range" min="-8" max="8" step="0.25" value="0"></label>
  </div>
  <p id="pixel" aria-live="off"></p>
  <p id="scale"></p>
  <p id="note" role="status"></p>
</div>`;

export const texture = {
  id: 'texture', title: 'Texture',
  create(shell) {
    const stage = shell.use('stage'), images = shell.use('images'), { renderer, canvas, look } = images, [root, $] = html(PAGE);
    canvas.setAttribute('aria-label', 'Texture. Drag to move, pinch or scroll to zoom.');
    root.prepend(canvas);
    let W = 1, H = 1, ratio = 1, zoom = 1, x = 0, y = 0; // zoom: CSS pixels per texel. x, y: the top left corner of the image
    let frame = 0, visible = false, drawing = false, moved = false, spot = null, shownImage = null;

    // ---- drawing
    const eye = new THREE.Camera(), scene = new THREE.Scene();
    const paper = new THREE.ShaderMaterial({
      depthTest: false, depthWrite: false,
      uniforms: { map: { value: null }, size: { value: new THREE.Vector2(1, 1) }, up: { value: true }, srgb: { value: false }, hdr: { value: false }, gain: { value: 1 }, channel: { value: 0 }, tile: { value: false }, corner: { value: new THREE.Vector2() }, zoom: { value: 1 }, high: { value: 1 }, back: { value: new THREE.Color() }, edge: { value: 1 } },
      vertexShader: 'void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: READ + `
        uniform bool hdr; uniform float gain; uniform int channel; uniform bool tile; uniform vec2 corner; uniform float zoom; uniform float high; uniform vec3 back; uniform float edge;
        void main() {
          vec2 q = (vec2(gl_FragCoord.x, high - gl_FragCoord.y) - corner) / zoom / size;
          vec3 ground = back;
          vec2 past = max(-q, q - 1.0) * size * zoom;
          float out_ = max(past.x, past.y);
          if (!tile && out_ > 0.0) { gl_FragColor = vec4(out_ < edge ? vec3(0.42) : ground, 1.0); return; }
          vec2 f = fract(q);
          vec4 c = zoom >= 2.0 ? textureLod(map, place((floor(f * size) + 0.5) / size), 0.0) : textureGrad(map, place(f), dFdx(q), dFdy(q));
          c = stored(c);
          if (hdr) c.rgb = encode(max(c.rgb * gain, vec3(0.0)));
          if (channel > 1) c = vec4(vec3(channel == 2 ? c.r : channel == 3 ? c.g : channel == 4 ? c.b : c.a), 1.0);
          else if (channel == 1) {
            vec2 cell = floor(gl_FragCoord.xy / (8.0 * edge));
            c.rgb = mix(mod(cell.x + cell.y, 2.0) < 1.0 ? vec3(0.36) : vec3(0.52), c.rgb, clamp(c.a, 0.0, 1.0));
          }
          gl_FragColor = vec4(c.rgb, 1.0);
        }`,
    });
    const sheet = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), paper);
    sheet.frustumCulled = false;
    const wires = new THREE.ShaderMaterial({
      wireframe: true, transparent: true, depthTest: false, depthWrite: false,
      uniforms: { corner: paper.uniforms.corner, zoom: paper.uniforms.zoom, size: paper.uniforms.size, page: { value: new THREE.Vector2() }, ink: { value: new THREE.Color() }, thick: { value: 0.55 } },
      vertexShader: 'uniform vec2 corner; uniform float zoom; uniform vec2 size; uniform vec2 page; void main() { vec2 p = (corner + position.xy * size * zoom) / page; gl_Position = vec4(p.x * 2.0 - 1.0, 1.0 - p.y * 2.0, 0.0, 1.0); }',
      fragmentShader: 'uniform vec3 ink; uniform float thick; void main() { gl_FragColor = vec4(ink, thick); }',
    });
    const net = new THREE.Mesh(new THREE.BufferGeometry(), wires);
    net.frustumCulled = false;
    net.renderOrder = 1;
    scene.add(sheet, net);

    /** The UV triangles that use this image; for a file on its own, those of the whole model. */
    function layNet() {
      const image = images.chosen, p = new THREE.Vector2(), parts = [];
      let total = 0;
      net.geometry.dispose();
      net.geometry = new THREE.BufferGeometry();
      net.visible = false;
      if (!look.uv || !image?.ready) return;
      for (const mesh of stage.model?.meshes ?? []) {
        const g = mesh.geometry, many = Array.isArray(mesh.userData.shaded), count = g.index?.count ?? g.attributes.position.count;
        for (const { start, count: n, materialIndex } of many ? g.groups : [{ start: 0, count, materialIndex: 0 }]) {
          const m = [mesh.userData.shaded].flat()[materialIndex], use = image.uses.find((u) => u.material === m);
          if (image.from === 'model' && !use) continue;
          const t = use?.texture, uv = g.attributes[t?.channel ? 'uv' + t.channel : 'uv'];
          if (!uv) continue;
          t?.updateMatrix();
          const up = use ? image.up : !/^gl/.test(stage.model.kind);
          const end = Math.min(start + n, count), out = new Float32Array(Math.max(0, end - start) * 3);
          for (let i = start, k = 0; i < end; i++) {
            p.fromBufferAttribute(uv, g.index ? g.index.getX(i) : i);
            if (t) p.applyMatrix3(t.matrix);
            out[k++] = p.x; out[k++] = up ? 1 - p.y : p.y; k++;
          }
          parts.push(out);
          total += out.length;
        }
      }
      const out = new Float32Array(total);
      let at = 0;
      for (const part of parts) { out.set(part, at); at += part.length; }
      if (out.length) { net.geometry.setAttribute('position', new THREE.BufferAttribute(out, 3)); net.visible = true; wires.uniforms.thick.value = out.length > 5e5 ? 0.25 : 0.55; }
      note(out.length ? '' : 'The model has no UVs for this image.');
    }

    function draw() {
      const image = images.chosen, u = paper.uniforms, ready = !!image?.ready;
      renderer.setClearColor(shade('--well'));
      sheet.visible = ready;
      if (ready) {
        images.setUp(u, image);
        u.hdr.value = image.hdr;
        u.gain.value = 2 ** look.exposure;
        u.channel.value = CHANNELS.findIndex(([c]) => c === look.channel);
        u.tile.value = look.tile;
        u.zoom.value = zoom * ratio;
        u.corner.value.set(x * ratio, y * ratio);
        u.high.value = H * ratio;
        u.edge.value = ratio;
        u.back.value.set(shade('--well')).convertLinearToSRGB();
        wires.uniforms.page.value.set(W * ratio, H * ratio);
        wires.uniforms.ink.value.set(shade('--accent')).convertLinearToSRGB();
      }
      renderer.render(scene, eye);
      $('scale').textContent = ready ? `${image.name}, ${image.width} × ${image.height}, ${zoom >= 0.1 ? Math.round(zoom * ratio * 100) : (zoom * ratio * 100).toPrecision(2)}%` : '';
      tell();
    }
    const shade = (name) => getComputedStyle(shell.root).getPropertyValue(name).trim();

    function fit() {
      const image = images.chosen;
      moved = false;
      if (!image?.ready) return;
      const top = root.querySelector('.tools').offsetHeight + 16, low = shell.root.classList.contains('narrow') ? 64 : 34; // room for the buttons and the text
      zoom = Math.min((W - 32) / image.width, (H - top - low) / image.height) / (look.tile ? 3 : 1);
      x = (W - image.width * zoom) / 2;
      y = top + (H - top - low - image.height * zoom) / 2;
      ask();
    }
    function zoomAt(px, py, by) {
      const image = images.chosen;
      if (!image?.ready) return;
      const next = Math.min(64, Math.max(16 / Math.max(image.width, image.height), zoom * by));
      x = px - (px - x) * next / zoom;
      y = py - (py - y) * next / zoom;
      zoom = next;
      moved = true;
      ask();
    }

    // ---- the value under the pointer
    function tell() {
      const image = images.chosen;
      let text = '';
      if (spot && image?.ready) {
        let q = [(spot[0] - x) / zoom / image.width, (spot[1] - y) / zoom / image.height];
        if (look.tile) q = q.map((v) => v - Math.floor(v));
        if (q.every((v) => v >= 0 && v < 1)) {
          const v = images.read(image, 1, 1, { area: [...q, 0, 0] }), byte = !image.hdr;
          const say = (n) => (byte ? Math.round(n * 255) : +n.toPrecision(4));
          text = `${Math.floor(q[0] * image.width)}, ${Math.floor(q[1] * image.height)}:  R ${say(v[0])}  G ${say(v[1])}  B ${say(v[2])}  A ${say(v[3])}`;
          renderer.render(scene, eye);
        }
      }
      $('pixel').textContent = text;
    }

    // ---- moving about
    const fingers = new Map();
    let start = null;
    canvas.onpointerdown = (e) => { canvas.setPointerCapture(e.pointerId); fingers.set(e.pointerId, [e.offsetX, e.offsetY]); start = fingers.size === 1 ? [e.offsetX, e.offsetY] : null; };
    canvas.onpointermove = (e) => {
      const was = fingers.get(e.pointerId), now = [e.offsetX, e.offsetY];
      if (!was) { if (e.pointerType === 'mouse') { spot = now; ask(); } return; }
      const other = [...fingers].find(([id]) => id !== e.pointerId)?.[1];
      if (other) {
        const far = (a) => Math.hypot(a[0] - other[0], a[1] - other[1]);
        zoomAt((now[0] + other[0]) / 2, (now[1] + other[1]) / 2, far(now) / Math.max(far(was), 1));
        x += (now[0] - was[0]) / 2; y += (now[1] - was[1]) / 2;
      } else { x += now[0] - was[0]; y += now[1] - was[1]; }
      fingers.set(e.pointerId, now);
      if (e.pointerType === 'mouse') spot = now;
      moved = true;
      ask();
    };
    canvas.onpointerup = canvas.onpointercancel = (e) => {
      fingers.delete(e.pointerId);
      if (start && e.type === 'pointerup' && Math.hypot(e.offsetX - start[0], e.offsetY - start[1]) < 6) { spot = [e.offsetX, e.offsetY]; ask(); }
    };
    canvas.onpointerleave = (e) => { if (e.pointerType === 'mouse') { spot = null; ask(); } };
    canvas.addEventListener('wheel', (e) => { e.preventDefault(); zoomAt(e.offsetX, e.offsetY, Math.exp(-Math.max(-60, Math.min(60, e.deltaMode ? e.deltaY * 20 : e.deltaY)) * 0.005)); }, { passive: false });
    canvas.ondblclick = fit;
    canvas.addEventListener('webglcontextrestored', () => ask());

    // ---- buttons
    $('channels').append(...CHANNELS.map(([id, label, name]) => { const b = el('button', { textContent: label, title: name + (label.length === 1 ? ` (${label})` : id === 'rgb' ? ' (C)' : '') }); b.dataset.channel = id; b.onclick = () => images.set('channel', id); return b; }));
    const flip = (name) => images.set(name, !look[name]);
    $('uv').onclick = () => flip('uv');
    $('tile').onclick = () => { flip('tile'); fit(); };
    $('whole').onclick = fit;
    $('wear').onclick = () => images.onModel(stage.view !== 'texture');
    $('light').querySelector('input').oninput = (e) => images.set('exposure', e.target.valueAsNumber);
    function note(text) { $('note').textContent = text; }
    function dress() {
      for (const b of $('channels').children) b.setAttribute('aria-pressed', b.dataset.channel === look.channel);
      $('uv').setAttribute('aria-pressed', look.uv);
      $('tile').setAttribute('aria-pressed', look.tile);
      $('wear').setAttribute('aria-pressed', stage.view === 'texture');
      if ($('light').hidden === !!images.chosen?.hdr) { $('light').hidden = !images.chosen?.hdr; if (!moved) fit(); }
      ask();
    }
    let uvs = look.uv;
    function another() {
      const image = images.chosen;
      note(image ? (image.ready ? '' : image.lost ? `${image.name} did not load. Open the model together with its textures.` : `Loading ${image.name}`) : stage.model ? 'This model has no textures. Open an image, or drop one here.' : 'Open an image, or drop one here.');
      if (image !== shownImage || !moved) { shownImage = image?.ready ? image : null; spot = null; fit(); }
      layNet();
      dress();
    }

    // Images can be dropped here.
    for (const kind of ['dragover', 'dragleave', 'drop']) root.addEventListener(kind, (e) => {
      e.preventDefault();
      root.classList.toggle('dropping', kind === 'dragover');
      if (kind === 'drop' && e.dataTransfer.files.length) tryOpen(shell, [...e.dataTransfer.files]);
    });

    const off = [images.on('pick', another), images.on('look', () => { if (uvs !== look.uv) { uvs = look.uv; layNet(); } dress(); }), images.on('used', () => { if (!drawing) ask(); }), stage.on('view', dress), shell.on('image trouble', (text) => { if (text) note(text); })];
    another();

    // One frame for a change, and none while nothing changes or nobody can see it.
    function ask() { if (visible && !frame) frame = requestAnimationFrame(step); }
    function step() {
      frame = 0;
      if (!visible || !root.clientWidth) return;
      const k = Math.min(devicePixelRatio, 2);
      if (root.clientWidth !== W || root.clientHeight !== H || k !== ratio || canvas.width !== Math.floor(root.clientWidth * k)) {
        W = root.clientWidth; H = root.clientHeight; ratio = k;
        renderer.setPixelRatio(ratio);
        renderer.setSize(W, H, false);
        if (!moved) fit();
      }
      drawing = true;
      draw();
      drawing = false;
    }
    const watch = new ResizeObserver(ask);
    watch.observe(root);

    const key = (k, show, label, run) => ({ keys: [k], show, label, do: run });
    return {
      el: root,
      shown() { visible = true; ask(); }, hidden() { visible = false; cancelAnimationFrame(frame); frame = 0; },
      keys: [
        key('c', 'C', 'All colours', () => images.set('channel', 'rgb')), ...CHANNELS.slice(2).map(([id, label, name]) => key(id, label, name, () => images.set('channel', look.channel === id ? 'rgb' : id))),
        key('u', 'U', 'UVs of the model', () => flip('uv')), key('t', 'T', 'Repeat', () => $('tile').click()), key('m', 'M', 'Show on the model', () => $('wear').click()), key('f', 'F', 'Fit in the window', fit),
      ],
      dispose() { cancelAnimationFrame(frame); watch.disconnect(); off.forEach((f) => f()); net.geometry.dispose(); },
    };
  },
};
