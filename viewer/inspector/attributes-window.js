// The Attributes window: what is stored on the model, and how to show it.
import { html, el } from '../shell/dom.js';
import { tidy, RAMP } from './attributes.js';

const PAGE = `
<section class="form" aria-label="Attributes">
  <div class="pair">
    <select id="attr" aria-label="Attribute"></select>
    <select id="vis" aria-label="Visualiser"></select>
  </div>
  <div id="range">
    <input id="low" type="number" step="any" aria-label="Lowest value"><span id="ramp" aria-hidden="true"></span>
    <input id="high" type="number" step="any" aria-label="Highest value"><button id="fit" class="solid">Fit</button>
  </div>
  <ul id="values" aria-label="Values"></ul>
  <p id="readout" role="status"></p>
</section>`;
const MOST = 60; // values in the legend

export const attributes = {
  id: 'attributes', title: 'Attributes',
  create(shell) {
    const stage = shell.use('stage'), [root, $] = html(PAGE), { attributes: data } = stage;
    let listed = null; // the model the menu was filled for
    $('ramp').style.background = `linear-gradient(to right, ${RAMP.join()})`;

    function draw() {
      const { legend } = stage;
      if (listed !== data.model) { // the names come from the file
        listed = data.model;
        const groups = new Map();
        data.list.forEach((a, i) => {
          if (!groups.has(a.group)) groups.set(a.group, el('optgroup', { label: a.group }));
          groups.get(a.group).append(new Option(a.name, i));
        });
        $('attr').replaceChildren(...groups.values());
      }
      $('attr').disabled = !data.attr;
      if (data.attr) {
        const ways = stage.visualisers(data.attr);
        $('attr').value = data.list.indexOf(data.attr);
        $('vis').replaceChildren(...ways.map(([id, label]) => new Option(label, id)));
        $('vis').value = data.how;
        $('vis').disabled = ways.length < 2;
      }
      $('range').hidden = legend?.kind !== 'range';
      $('values').hidden = legend?.kind !== 'values';
      if (legend?.kind === 'range') fit();
      if (legend?.kind === 'values') {
        $('values').replaceChildren(...legend.items.slice(0, MOST).map(({ value, colour }) => {
          const chip = el('i');
          chip.style.background = `rgb(${colour.map((c) => Math.round(c * 255)).join()})`;
          return el('li', {}, chip, tidy(value) || '(empty)');
        }));
        if (legend.items.length > MOST) $('values').append(el('li', { textContent: `and ${(legend.items.length - MOST).toLocaleString('en')} more` }));
      }
      about();
    }
    const range = (low, high) => { data.range(low, high); stage.redraw(); };
    const about = () => { $('readout').textContent = data.attr ? data.about(data.attr) + '. Tap the model to read a value.' : stage.model ? 'This file has no attributes to show.' : 'Open a model to see its attributes.'; };
    function fit() {
      const { low, high } = stage.legend;
      $('low').value = tidy(low);
      $('high').value = tidy(high);
      range(low, high);
    }
    $('attr').onchange = (e) => stage.showAttribute(data.list[e.target.value]);
    $('vis').onchange = (e) => stage.showAttribute(data.attr, e.target.value);
    $('low').oninput = $('high').oninput = () => {
      const low = $('low').valueAsNumber, high = $('high').valueAsNumber;
      if (low <= high) range(low, high);
    };
    $('fit').onclick = fit;
    const off = [stage.on('attribute', draw), stage.on('read', (text) => { if (text) $('readout').textContent = text; else about(); })];
    $('range').hidden = $('values').hidden = true;
    about();
    return {
      el: root,
      // the window and the shading go together
      opened() { if (stage.view !== 'attr') stage.setView('attr'); },
      closed() { if (stage.view === 'attr') stage.setView('shaded'); },
      dispose() { off.forEach((f) => f()); },
    };
  },
};
