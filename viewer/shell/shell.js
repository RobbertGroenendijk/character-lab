// The program around the windows: a menu to switch modes, menus, docking windows and shortcuts.
// It knows nothing about 3D. What it shows comes from three kinds of parts:
//
//   mode     a task, such as inspecting a model: which windows start open and where, and which menus there are
//   module   a window you can open in any mode
//   service  something several modules share, such as the model on show; made when first asked for
//
// Only what is on show works. A window hears when it comes into sight and leaves it, and a service sleeps while no open
// window of the current mode needs it.
//
// Everything sits in a shadow root on the host element, so its styles and ids stay apart from the page around it.
import { windows } from './windows.js';
import { el, events, icon } from './dom.js';

const VERSION = new URL(import.meta.url).search;
const sheet = (url) => el('link', { rel: 'stylesheet', href: url });

/**
 * host: the element to fill.
 * modes: [{ id, title, layout, main, footer, create(shell) }]
 *   layout: { tree, floats, shut }, see windows.js. main: the module that fills what others leave. footer: a module that
 *   stays along the bottom. create gives { lead, menus, keys }, all optional.
 * modules: [{ id, title, many, create(shell, id) }]
 *   create gives { el, keys, opened(), closed(), shown(), hidden(), dispose() }. Only el is needed. many: allow more than one.
 *   opened and closed: the window itself. shown and hidden: whether it can be seen, so not under another tab. Do work only then.
 * services: { name: (shell) => service }. A service may have sleep(), wake() and dispose().
 * styles: addresses of extra style sheets.
 * mode: the first one. modeMenu: 'auto' hides it when there is one mode, or true or false.
 * store: a name for what the browser remembers, or null to remember nothing.
 * keys: 'host' listens while the program has the focus, 'page' also while nothing has.
 */
export async function createShell(host, { modes, modules, services = {}, styles = [], mode, modeMenu = 'auto', store = null, keys = 'host' }) {
  const scope = host.shadowRoot ?? host.attachShadow({ mode: 'open' }), off = new AbortController(), { signal } = off, bus = events();
  const menus = el('header', { className: 'bar menus' });
  const area = el('div', { className: 'area' }), foot = el('footer', { className: 'foot', hidden: true }), root = el('div', { className: 'shell', tabIndex: -1 }, menus, area, foot);
  const sheets = [new URL('shell.css' + VERSION, import.meta.url).href, ...styles].map(sheet);
  const loaded = Promise.all(sheets.map((s) => new Promise((done) => { s.onload = s.onerror = done; })));
  root.style.visibility = 'hidden'; // until its styles are there
  scope.append(...sheets, root);

  // ---- what the browser remembers
  const memory = {
    get(name) { try { return store && JSON.parse(localStorage.getItem(`${store} ${name}`)); } catch { return null; } },
    set(name, value) { try { if (store) localStorage.setItem(`${store} ${name}`, JSON.stringify(value)); } catch { /* not kept, still works */ } },
  };

  // ---- menus
  // Items: { label, key, checked, radio, disabled, do() }, null for a line, or an element.
  let up = null; // { button, list }
  function popup(button, items, { wide } = {}) {
    closePopup();
    const list = el('div', { className: 'list' + (wide ? ' wide' : ''), role: 'menu' });
    for (const it of items) {
      if (!it) list.append(el('hr'));
      else if (it instanceof Node) list.append(it);
      else {
        const b = el('button', { role: it.radio ? 'menuitemradio' : it.checked === undefined ? 'menuitem' : 'menuitemcheckbox', disabled: !!it.disabled }, it.label);
        if (it.checked !== undefined) b.setAttribute('aria-checked', it.checked);
        if (it.key) b.append(el('kbd', { textContent: it.key }));
        b.onclick = () => { closePopup(); it.do(); };
        list.append(b);
      }
    }
    root.append(list);
    const r = root.getBoundingClientRect(), b = button.getBoundingClientRect();
    list.style.left = Math.max(4, Math.min(b.left - r.left, r.width - list.offsetWidth - 4)) + 'px';
    list.style.top = b.bottom - r.top + 2 + 'px';
    list.style.maxHeight = r.bottom - b.bottom - 12 + 'px';
    button.setAttribute('aria-expanded', true);
    up = { button, list };
    list.addEventListener('keydown', (e) => {
      const by = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (!by) return;
      e.preventDefault();
      const all = [...list.querySelectorAll('button:not(:disabled), summary')].filter((x) => x.offsetParent);
      all[(all.indexOf(scope.activeElement) + by + all.length) % all.length]?.focus();
    });
    return list;
  }
  function closePopup() { up?.button.setAttribute('aria-expanded', false); up?.list.remove(); up = null; }
  /** Makes a button open a menu. items() is asked each time. */
  function menu(button, items, opts) {
    button.setAttribute('aria-haspopup', 'menu');
    button.setAttribute('aria-expanded', false);
    button.addEventListener('click', (e) => {
      if (up?.button === button) return closePopup();
      const list = popup(button, items(), opts);
      if (!e.detail) list.querySelector('button, summary')?.focus(); // opened from the keyboard
    });
    // with one menu of a bar open, moving along the bar opens the next
    button.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse' && up && up.button !== button && up.button.closest('.menus') && button.closest('.menus')) popup(button, items(), opts); });
    return button;
  }
  addEventListener('pointerdown', (e) => { if (up && !e.composedPath().some((n) => n === up.list || n === up.button)) closePopup(); }, { signal, capture: true });

  // ---- services and modules
  const made = new Map(), panes = new Map(); // service name -> service, window id -> pane
  const kind = (id) => modules.find((m) => m.id === id.split('#')[0]);
  // Who asked for what while it was being made, to know which services a window needs.
  const asking = [], needs = new Map(), asleep = new Set();
  function making(who, make) {
    const set = new Set();
    needs.set(who, set);
    asking.push(set);
    try { return make(); } finally { asking.pop(); }
  }
  function use(name) {
    asking.at(-1)?.add('service ' + name);
    if (!made.has(name)) made.set(name, making('service ' + name, () => services[name](shell)));
    return made.get(name);
  }
  function rest() { // services nobody here needs go to sleep
    const wanted = new Set(), want = (who) => { for (const n of needs.get(who) ?? []) if (!wanted.has(n)) { wanted.add(n); want(n); } };
    for (const id of [...open, current.footer]) want(id);
    for (const [name, s] of made) {
      const off = !wanted.has('service ' + name);
      if (off === asleep.has(name)) continue;
      if (off) { asleep.add(name); s?.sleep?.(); } else { asleep.delete(name); s?.wake?.(); }
    }
  }
  function pane(id) {
    if (!panes.has(id)) {
      let p;
      try { p = making(id, () => kind(id).create(shell, id)); } catch (e) {
        console.error(e);
        p = { el: el('p', { className: 'trouble', role: 'alert', textContent: e.message || 'This window could not be opened.' }) };
      }
      p.el.classList.add('pane');
      panes.set(id, p);
    }
    return panes.get(id);
  }
  const title = (id) => { const n = id.split('#')[1]; return kind(id).title + (n ? ' ' + n : ''); };
  function drop(id) { panes.get(id)?.dispose?.(); panes.delete(id); needs.delete(id); seen.delete(id); }

  // ---- windows
  let current = null, open = new Set(), seen = new Set(), size = null;
  const parts = new Map(); // mode -> what its create gave; here and not on the mode, as a page may hold two programs
  const offered = () => modules.filter((m) => m.id !== current.footer);
  const choices = (node) => offered().map((m) => ({ label: m.title, do: () => spawn(m.id, node) }));
  const docks = windows({
    root, area, scope, title, body: (id) => pane(id).el, main: () => current.main ?? null, narrow: () => root.classList.contains('narrow'),
    add: (node, button) => popup(button, choices(root.classList.contains('narrow') ? undefined : node)),
    empty: () => el('div', { className: 'empty' }, el('p', { textContent: 'No windows open. Add one to start.' }), el('div', { className: 'choices' }, ...offered().map((m) => { const b = el('button', { className: 'solid', textContent: m.title }); b.onclick = () => spawn(m.id); return b; }))),
    drawn() {
      const now = new Set(docks.list()), before = open, saw = seen;
      open = now;
      memory.set('layout ' + current.id, docks.state);
      for (const id of before) if (!now.has(id)) panes.get(id)?.closed?.();
      seen = new Set([...panes].filter(([, p]) => p.el.isConnected).map(([id]) => id));
      for (const id of saw) if (!seen.has(id)) panes.get(id)?.hidden?.();
      for (const id of now) if (!before.has(id)) pane(id).opened?.();
      rest();
      for (const id of seen) if (!saw.has(id)) panes.get(id)?.shown?.();
      bus.emit('windows', [...now]);
    },
  });
  /** Opens a module. A second one of a kind that allows many gets a number. */
  function spawn(id, node) {
    const m = kind(id);
    if (!m) return null;
    if (m.many && docks.isOpen(id)) { let n = 2; while (panes.has(`${m.id}#${n}`)) n++; id = `${m.id}#${n}`; }
    docks.open(id, node);
    return id;
  }
  function shut(id) { const many = id.includes('#'); docks.close(id, many); if (many) drop(id); }

  // ---- modes
  const modeName = el('span'), switcher = menu(el('button', { className: 'mode drop', title: 'Switch mode' }, modeName), () => modes.map((m) => ({ label: m.title, radio: true, checked: m === current, do: () => setMode(m.id) })));
  switcher.hidden = modeMenu === 'auto' ? modes.length < 2 : !modeMenu;
  function setMode(id) {
    const next = modes.find((m) => m.id === id);
    if (!next || next === current) return;
    closePopup();
    current = next;
    if (!parts.has(next)) parts.set(next, next.create?.(shell) ?? {});
    const { lead } = parts.get(next);
    modeName.textContent = next.title;
    menus.replaceChildren(...(switcher.hidden ? [] : [switcher]), ...(lead ? [lead] : []), ...menuButtons(next));
    foot.hidden = !next.footer;
    foot.replaceChildren(...(next.footer ? [pane(next.footer).el] : []));
    const known = (w) => !!kind(w) && w !== next.footer;
    try { docks.use(memory.get('layout ' + id) ?? structuredClone(next.layout ?? {}), known); } catch (e) { console.error(e); docks.use(structuredClone(next.layout ?? {}), known); } // kept by an older version
    memory.set('mode', id);
    bus.emit('mode', id);
  }
  function menuButtons(m) {
    const all = [...(parts.get(m).menus ?? [])], at = all.findIndex((x) => x.title === 'Help');
    all.splice(at < 0 ? all.length : at, 0, { title: 'Window', items: () => [
      ...offered().map((o) => ({ label: o.title, checked: docks.list().some((w) => w.split('#')[0] === o.id), do: () => (o.many ? spawn(o.id) : toggle(o.id)) })),
      null,
      ...(document.fullscreenEnabled ? [{ label: 'Full screen', checked: document.fullscreenElement === host, do: () => (document.fullscreenElement ? document.exitFullscreen() : host.requestFullscreen()) }] : []),
      { label: 'Reset layout', do: reset },
    ] });
    if (at < 0) all.push({ title: 'Help', items: () => [] });
    return all.map(({ title: t, items }) => menu(el('button', { textContent: t }), () => (t === 'Help' ? [{ label: 'Keyboard shortcuts', key: '?', do: showKeys }, ...items()] : items())));
  }
  function reset() { docks.use(structuredClone(current.layout ?? {}), (w) => !!kind(w) && w !== current.footer); }
  const toggle = (id) => (docks.isOpen(id) ? shut(id) : spawn(id));

  // ---- shortcuts: { keys: ['f'], show: 'F', label, do() }, from the mode and from every window on show
  // Two windows may use the same key: the one under the mouse goes first, as in Houdini.
  let near = null;
  root.addEventListener('pointerover', (e) => { const p = e.target.closest('.pane'); if (p) near = [...panes].find(([, x]) => x.el === p)?.[0] ?? null; });
  const holders = () => [...open, ...(current.footer ? [current.footer] : [])].filter((id) => panes.get(id)?.keys?.length).sort((a, b) => (b === near) - (a === near));
  const active = () => [...holders().flatMap((id) => panes.get(id).keys), ...(parts.get(current).keys ?? [])];
  const help = el('dialog', { 'aria-label': 'Keyboard shortcuts' });
  root.append(help);
  function showKeys() {
    const x = el('button', { className: 'square', 'aria-label': 'Close', innerHTML: icon('M4 4l8 8M12 4l-8 8') });
    x.onclick = () => help.close();
    help.replaceChildren(el('div', { className: 'head' }, el('h2', { textContent: 'Keyboard shortcuts' }), x), ...[[current.title, parts.get(current).keys ?? []], ...holders().map((id) => [title(id), panes.get(id).keys])].filter(([, list]) => list.length).map(([name, list]) => el('section', {}, el('h3', { textContent: name }), el('dl', {}, ...list.filter((k) => k.show).flatMap((k) => [el('dt', { textContent: k.show }), el('dd', { textContent: k.label })])))));
    help.showModal();
  }
  /** Does this control use the key itself? A slider needs the arrows and a tick box Space, a text field needs everything. */
  function takes(control, key) {
    const at = control.closest?.('input, select, textarea, summary, button, [contenteditable]');
    if (!at) return false;
    if (at.type === 'range') return /^(Arrow|Page|Home|End)/.test(key);
    if (at.type === 'checkbox' || at.tagName === 'BUTTON') return key === ' ';
    return true;
  }
  addEventListener('keydown', (e) => {
    const from = e.composedPath()[0], inside = e.composedPath().includes(host);
    if (!inside && !(keys === 'page' && (from === document.body || from === document.documentElement))) return;
    if (e.key === 'Escape' && up) { const { button } = up; closePopup(); button.focus(); return; }
    if (help.open || up || e.ctrlKey || e.metaKey || e.altKey || takes(from, e.key)) return;
    const pressed = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (pressed === '?') { e.preventDefault(); return showKeys(); }
    const hit = active().find((k) => k.keys.includes(pressed));
    if (!hit) return;
    e.preventDefault();
    if (!e.repeat || pressed.startsWith('Arrow')) hit.do(); // a key held down steps through frames, but does not flicker a switch
  }, { signal });
  // A clicked button gives the keyboard back, so Space plays instead of pressing it again.
  root.addEventListener('click', (e) => { if (e.detail && e.target.closest('button') && !help.open) root.focus({ preventScroll: true }); });

  // ---- files
  const picker = el('input', { type: 'file', className: 'picker', tabIndex: -1, 'aria-label': 'Choose files' }); // not display: none, so every browser lets a menu open it
  root.append(picker);
  /** Asks for files, then runs done(files). */
  function pickFiles({ accept = '', multiple = false }, done) {
    Object.assign(picker, { accept, multiple, value: '', onchange() { if (picker.files.length) done([...picker.files]); } });
    picker.click();
  }
  function saveFile(blob, name) {
    const a = el('a', { href: URL.createObjectURL(blob), download: name });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }

  const shell = {
    host, root, scope, signal, memory, menu, use, pickFiles, saveFile, reset, showKeys, setMode,
    on: bus.on, emit: bus.emit,
    open: spawn, close: shut, toggle, isOpen: docks.isOpen,
    get mode() { return current?.id; },
    dispose() {
      off.abort();
      watch.disconnect();
      for (const id of [...panes.keys()]) drop(id);
      for (const s of [...made.values()].reverse()) s?.dispose?.(); // the last one made may lean on the others
      bus.clear();
      scope.replaceChildren();
    },
  };

  // The layout follows the size of the host, not of the page: it may be a small part of one.
  const fit = () => { closePopup(); const small = host.clientWidth <= 700, was = size; size = small; root.classList.toggle('narrow', small); if (was !== null && was !== small) docks.draw(); };
  const watch = new ResizeObserver(fit);
  await loaded;
  fit();
  watch.observe(host);
  const last = memory.get('mode');
  setMode(modes.some((m) => m.id === (mode ?? last)) ? mode ?? last : modes[0].id);
  root.style.visibility = '';
  return shell;
}
