// The program: which modes, modules and services there are. Start here to add one.
//
//   import { createApp } from './viewer/app.js';
//   const app = await createApp(document.querySelector('#here'), { catalog: 'characters/catalog.json' });
//   app.model.openUrl('robot.glb');
//
// The page needs an import map for 'three' and 'three/addons/', see index.html.
import { createShell } from './shell/shell.js';
import { el } from './shell/dom.js';
import { createStage } from './inspector/stage.js';
import { createLibrary } from './inspector/library.js';
import { viewport } from './inspector/viewport.js';
import { attributes } from './inspector/attributes-window.js';
import { options, loadHdri } from './inspector/options.js';
import { timeline } from './inspector/timeline.js';
import * as textures from './textures/index.js';

const SOURCE = 'https://github.com/RobbertGroenendijk/character-lab';

// ---------------------------------------------------------------- shared by the modes
const openModel = (shell) => shell.pickFiles({ multiple: true }, (files) => shell.use('stage').openFiles(files));
const fileMenu = (shell) => ({
  title: 'File',
  items() {
    const stage = shell.use('stage'), { model } = stage;
    return [
      { label: 'Open model…', key: 'O', do: () => openModel(shell) },
      { label: 'Load HDRI…', do: () => loadHdri(shell) },
      null,
      { label: 'Save image', disabled: !shell.isOpen('viewport'), do: () => stage.picture((blob) => shell.saveFile(blob, (model?.title ?? 'viewport') + '.png')) },
      { label: 'Download this model', disabled: !model, do: () => shell.saveFile(new Blob([model.buffer]), model.file) },
    ];
  },
});
const helpMenu = { title: 'Help', items: () => [{ label: 'Source on GitHub', do: () => window.open(SOURCE, '_blank', 'noopener') }] };

/** A button with the name of the model on show, which opens the list of characters if there is one. */
function modelPicker(shell) {
  const stage = shell.use('stage'), library = shell.use('library'), name = el('span', { textContent: stage.model?.title ?? (library ? 'Loading' : 'No model') });
  const button = el('button', { className: 'pick' }, name), lead = el('h1', {}, button);
  stage.on('model', (m) => { name.textContent = m.title; });
  stage.on('failed', () => { name.textContent = 'Not loaded'; });
  library?.ready.catch(() => { if (!stage.model) name.textContent = 'Not loaded'; });
  if (library) { button.classList.add('drop'); shell.menu(button, () => library.items((n) => { button.click(); library.open(n); }), { wide: true }); } else button.disabled = true;
  return lead;
}
const parts = (shell) => ({
  lead: modelPicker(shell), menus: [fileMenu(shell), helpMenu],
  keys: [{ keys: ['o'], show: 'O', label: 'Open model', do: () => openModel(shell) }],
});

// ---------------------------------------------------------------- modes
const inspector = {
  id: 'inspector', title: 'Model inspector', main: 'viewport', footer: 'timeline', create: parts,
  layout: {
    tree: { dir: 'row', kids: [{ tabs: ['viewport'] }, { dir: 'col', size: 290, kids: [{ tabs: ['attributes'] }, { tabs: ['options'] }] }] },
    shut: ['attributes', 'options'],
  },
};
// Starts empty: open the windows you need and put them where you like.
const workspace = { id: 'workspace', title: 'Workspace', main: 'viewport', create: parts, layout: {} };

/**
 * Puts the program in an element. Takes the options of createShell too, such as mode, modeBar, store and keys.
 * catalog: address of a catalog.json with characters, or null.
 * modes, modules, services: more of your own, next to these.
 */
export async function createApp(host, { catalog = null, modes = [], modules = [], services = {}, ...rest } = {}) {
  const version = new URL(import.meta.url).search;
  const shell = await createShell(host, {
    modes: [inspector, textures.textureMode(parts), workspace, ...modes], modules: [viewport, attributes, options, timeline, ...textures.modules, ...modules],
    services: { stage: createStage, library: (s) => (catalog ? createLibrary(s, catalog) : null), ...textures.services, ...services },
    styles: [new URL('inspector/inspector.css' + version, import.meta.url).href, ...textures.styles], ...rest,
  });
  return Object.defineProperties(shell, { model: { get: () => shell.use('stage') }, library: { get: () => shell.use('library') } });
}
