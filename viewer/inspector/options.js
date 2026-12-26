// The Display options window: background, environment, lights and guides.
import { html, el } from '../shell/dom.js';
import { COLOURS, HDRIS } from './display.js';

const PAGE = `
<section class="form" aria-label="Display options">
  <fieldset>
    <legend>Background</legend>
    <div class="tabs" role="group" aria-label="Background type">
      <button data-back="colour">Colour</button><button data-back="gradient">Gradient</button><button data-back="env">HDRI</button>
    </div>
    <div data-for="colour">
      <div id="swatches" role="group" aria-label="Background colours"></div>
      <label class="row"><span>Custom</span><input type="color" data-opt="colour"></label>
    </div>
    <div data-for="gradient">
      <label class="row"><span>Top</span><input type="color" data-opt="top"></label>
      <label class="row"><span>Bottom</span><input type="color" data-opt="bottom"></label>
    </div>
    <div data-for="env">
    <label class="row"><span>Blur</span><input type="range" data-opt="blur" min="0" max="1" step="0.01"><output></output></label>
    </div>
  </fieldset>
  <fieldset>
    <legend>Environment</legend>
    <div class="pair env"><select id="env" aria-label="Environment"></select>
      <button id="load" class="solid">Load HDRI</button></div>
    <label class="row"><span>Rotation</span><input type="range" data-opt="turn" min="0" max="360" step="1"><output></output></label>
    <label class="row"><span>Intensity</span><input type="range" data-opt="ambient" min="0" max="3" step="0.05"><output></output></label>
  </fieldset>
  <fieldset>
    <legend>Light</legend>
    <label class="row"><span>Key light</span><input type="range" data-opt="key" min="0" max="3" step="0.05"><output></output></label>
    <label class="row"><span>Exposure</span><input type="range" data-opt="exposure" min="-3" max="3" step="0.1"><output></output></label>
    <label class="row"><span>Tone mapping</span><select data-opt="tone"><option value="linear">None</option><option value="aces">ACES filmic</option><option value="agx">AgX</option><option value="neutral">Neutral</option></select></label>
    <label class="check"><input type="checkbox" data-opt="shadows">Shadows</label>
  </fieldset>
  <fieldset>
    <legend>Guides</legend>
    <label class="check"><input type="checkbox" data-opt="grid">Grid</label>
    <label class="check"><input type="checkbox" data-opt="axes">World axes</label>
    <label class="check"><input type="checkbox" data-opt="gnomon">Axis gnomon</label>
    <label class="check"><input type="checkbox" data-opt="info">Model info</label>
    <label class="check"><input type="checkbox" data-opt="names">Bone names</label>
  </fieldset>
  <fieldset>
    <legend>Camera</legend>
    <label class="row"><span>Field of view</span><input type="range" data-opt="fov" min="10" max="90" step="1"><output></output></label>
  </fieldset>
  <button id="reset" class="solid">Reset display options</button>
</section>`;
const WORDS = {
  turn: (v) => v + '°', fov: (v) => v + '°', exposure: (v) => (v > 0 ? '+' : '') + (+v).toFixed(1),
  blur: (v) => Math.round(v * 100) + '%', ambient: (v) => (+v).toFixed(2), key: (v) => (+v).toFixed(2),
};

export const options = {
  id: 'options', title: 'Display options',
  create(shell) {
    const stage = shell.use('stage'), [root, $] = html(PAGE), { display } = stage, all = (what) => [...root.querySelectorAll(what)];
    const fields = all('[data-opt]');
    for (const f of fields) f.addEventListener('input', () => display.set(f.dataset.opt, f.type === 'checkbox' ? f.checked : f.type === 'range' ? f.valueAsNumber : f.value));
    $('swatches').append(...Object.entries(COLOURS).map(([name, colour]) => {
      const b = el('button', { title: name, 'aria-label': name });
      b.style.background = b.dataset.colour = colour;
      b.onclick = () => display.set('colour', colour);
      return b;
    }));
    for (const b of all('[data-back]')) b.onclick = () => display.background(b.dataset.back);
    $('env').onchange = (e) => display.environment(e.target.value);
    $('load').onclick = () => loadHdri(shell);
    $('reset').onclick = display.reset;

    let listed = null; // the reader's own environment, when the menu was filled
    function fill() {
      const { opt, own = '' } = display;
      for (const f of fields) {
        const k = f.dataset.opt;
        if (f.type === 'checkbox') f.checked = opt[k]; else if (f.value !== String(opt[k])) f.value = opt[k];
        if (f.nextElementSibling?.tagName === 'OUTPUT') f.nextElementSibling.textContent = WORDS[k](opt[k]);
      }
      for (const b of all('[data-back]')) b.setAttribute('aria-pressed', b.dataset.back === opt.back);
      for (const d of all('[data-for]')) d.hidden = d.dataset.for !== opt.back;
      for (const b of $('swatches').children) b.setAttribute('aria-pressed', b.dataset.colour === opt.colour);
      if (listed !== own) $('env').replaceChildren(new Option('Studio', 'studio'), ...Object.entries(HDRIS).map(([k, l]) => new Option(l, k)), ...(own ? [new Option(own, 'own')] : []));
      listed = own;
      $('env').value = opt.env;
    }
    const off = stage.on('display', fill);
    fill();
    return { el: root, dispose: off };
  },
};

export const loadHdri = (shell) => shell.pickFiles({ accept: '.hdr,.exr,.jpg,.jpeg,.png' }, ([file]) => shell.use('stage').display.open(file));
