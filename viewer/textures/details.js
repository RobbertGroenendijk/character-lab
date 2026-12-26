// The Texture details window: what an image is, where it is used, and what is in each channel.
import * as THREE from 'three';
import { el } from '../shell/dom.js';
import { SLOTS } from './images.js';

const nameOf = (value, ...names) => names.find((n) => THREE[n] === value);
const size = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} kB`);
const WRAP = { RepeatWrapping: 'Repeat', ClampToEdgeWrapping: 'Clamp', MirroredRepeatWrapping: 'Mirror' };

export const details = {
  id: 'texture-details', title: 'Texture details',
  create(shell) {
    const images = shell.use('images'), root = el('div', { className: 'form details' });

    function facts(image) {
      const t = image.texture, { width: w, height: h } = image, two = (n) => (n & (n - 1)) === 0;
      const packed = t.isCompressedTexture, per = packed ? 0 : 4 * (t.type === THREE.FloatType ? 4 : t.type === THREE.HalfFloatType ? 2 : 1);
      const mips = packed ? t.mipmaps.length > 1 : t.generateMipmaps && ![THREE.LinearFilter, THREE.NearestFilter].includes(t.minFilter);
      const memory = packed ? t.mipmaps.reduce((a, m) => a + m.data.byteLength, 0) : w * h * per * (mips ? 4 / 3 : 1);
      const wrap = (v) => WRAP[nameOf(v, ...Object.keys(WRAP))];
      return [
        ['Size', `${w} × ${h}${two(w) && two(h) ? '' : ', not a power of two'}`],
        ['Pixels', packed ? `Compressed (${(nameOf(t.format, ...Object.keys(THREE).filter((k) => /_Format$/.test(k))) ?? 'unknown').replace(/_Format$/, '').replace(/_/g, ' ')})` : t.type === THREE.FloatType ? '32-bit float' : t.type === THREE.HalfFloatType ? '16-bit float' : '8-bit'],
        ...(image.from === 'model' ? [['Read as', t.colorSpace === THREE.SRGBColorSpace ? 'Colour (sRGB)' : 'Data (linear)'], ['Edges', t.wrapS === t.wrapT ? wrap(t.wrapS) : `${wrap(t.wrapS)} across, ${wrap(t.wrapT)} down`], ...(t.channel ? [['UV set', t.channel + 1]] : [])] : []),
        ...(image.bytes ? [['File', size(image.bytes)]] : []),
        ['In memory', `${size(memory)}${mips ? ', with mipmaps' : ''}`],
      ];
    }
    const INK = ['#f0556a', '#8ccf3f', '#4c96f5', '#c8c8c8'];
    function graph({ bins }, ink) {
      const most = Math.max(...bins), n = bins.length, path = [...bins].map((b, i) => `L${i} ${(30 - (b ? Math.max(1, Math.sqrt(b / most) * 30) : 0)).toFixed(1)}H${i + 1}`).join('');
      const box = el('div');
      box.innerHTML = `<svg viewBox="0 0 ${n} 30" preserveAspectRatio="none" aria-hidden="true"><path d="M0 30${path}V30Z" fill="${ink}"/></svg>`;
      return box.firstChild;
    }
    let visible = false;
    function fill() {
      if (!visible) return; // measuring takes a moment, so only when somebody looks
      const image = images.chosen;
      if (!image?.ready) { root.replaceChildren(el('p', { textContent: image ? 'This image is not there yet.' : 'Choose a texture to see its details.' })); return; }
      const say = (x) => (image.hdr ? String(Math.abs(x) < 0.0005 ? 0 : +x.toPrecision(3)) : String(Math.round(x * 255)));
      const list = el('dl', {}, ...facts(image).flatMap(([k, v]) => [el('dt', { textContent: k }), el('dd', { textContent: v })]));
      const uses = [...new Map(image.uses.map((u) => [`${u.material.name}|${u.slot}`, u])).values()];
      const { channels, whole } = images.measure(image);
      const rows = channels.map((c, i) => {
        const flat = say(c.low) === say(c.high), name = ['Red', 'Green', 'Blue', 'Alpha'][i];
        return el('div', { className: 'channel' }, el('span', { textContent: name }), el('span', { textContent: flat ? `All ${say(c.low)}` : `${say(c.low)} to ${say(c.high)}, average ${say(c.mean)}` }), ...(flat ? [] : [graph(c, INK[i])]));
      });
      const same = [0, 1].every((i) => channels[i].bins.every((b, k) => b === channels[i + 1].bins[k]));
      root.replaceChildren(el('h2', { textContent: image.name }), list,
        ...(uses.length ? [el('h3', { textContent: 'Used by' }), el('ul', {}, ...uses.slice(0, 20).map((u) => el('li', { textContent: `${u.material.name || 'Material'}: ${(SLOTS[u.slot] ?? u.slot).toLowerCase()}` })), ...(uses.length > 20 ? [el('li', { textContent: `and ${uses.length - 20} more` })] : []))] : []),
        el('h3', { textContent: 'Channels' }), ...rows,
        ...(same ? [el('p', { textContent: 'Red, green and blue look the same, so one channel would do.' })] : []),
        ...(whole ? [] : [el('p', { textContent: 'Measured on 512 samples each way.' })]), ...(image.hdr ? [el('p', { textContent: 'The graphs run in stops, up to the brightest value.' })] : []));
    }
    const off = images.on('pick', fill);
    return { el: root, shown() { visible = true; fill(); }, hidden() { visible = false; }, dispose: off };
  },
};
