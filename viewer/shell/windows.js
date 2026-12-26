// Docking windows. Drag one by its tab: to an edge to dock it there, onto another window to share its place, or
// over the middle of the main window to let it float.
//
// An arrangement is plain data, so it can be kept and swapped:
//   { tree, floats, shut, sheet, front }
// A node of the tree is a stack of windows { tabs, on } or a split { dir: 'row' | 'col', kids }. One window can be the
// main one: it fills what the others leave. Beside it a size is in pixels, elsewhere it is a share.
// A closed window keeps its place in the tree and is listed in shut.
import { el, icon, clamp } from './dom.js';

/**
 * root: the element everything is inside. area: the element to fill. scope: the shadow root or document.
 * title(id), body(id): name and element of a window. main(): the id of the main window, or null.
 * add(node, button): asked for a new window in a stack. empty(): what to show when nothing is open.
 * drawn(): runs after every change.
 */
export function windows({ root, area, scope, title, body, main, narrow, add, empty, drawn }) {
  let state = null;
  const nodeOf = new WeakMap(); // element -> node
  const hint = el('div', { className: 'drop-hint', hidden: true });
  root.append(hint);

  // ---- the tree
  const shown = (n) => !!n && (n.tabs ? n.tabs.some((id) => !state.shut.includes(id)) : n.kids.some(shown));
  const hasMain = (n) => !!n && (n.tabs ? n.tabs.includes(main()) : n.kids.some(hasMain));
  const parentOf = (n, at = state.tree) => { for (const k of at?.kids ?? []) { if (k === n) return at; const p = parentOf(n, k); if (p) return p; } return null; };
  const groupOf = (id) => { let out; const walk = (n) => { if (n.tabs?.includes(id)) out = n; n.kids?.forEach(walk); }; if (state.tree) walk(state.tree); state.floats.forEach(walk); return out; };
  function swap(old, next) {
    if (old === state.tree) { state.tree = next; return; }
    const p = parentOf(old);
    p.kids[p.kids.indexOf(old)] = next;
  }
  function take(id) { // out of where it is, tidying up after it
    const g = groupOf(id);
    if (!g) return;
    g.tabs = g.tabs.filter((t) => t !== id);
    if (g.on === id) g.on = g.tabs[0];
    if (g.tabs.length) return;
    if (state.floats.includes(g)) { state.floats = state.floats.filter((f) => f !== g); return; }
    if (g === state.tree) { state.tree = null; return; }
    const p = parentOf(g);
    p.kids = p.kids.filter((k) => k !== g);
    if (p.kids.length === 1) { const [last] = p.kids; last.size = p.size; swap(p, last); }
  }
  function beside(node, edge, id) { // splits a node and puts a window at one side
    if (!state.tree) { state.tree = { tabs: [id], on: id }; return; }
    const dir = edge === 'left' || edge === 'right' ? 'row' : 'col', first = edge === 'left' || edge === 'top';
    const g = { tabs: [id], on: id, size: hasMain(node) || id === main() ? (dir === 'row' ? 290 : 240) : 1 };
    const inner = { ...node, size: 1 }, split = { dir, kids: first ? [g, inner] : [inner, g], size: node.size };
    swap(node, split);
  }
  // Pixels beside the main window, shares elsewhere: put right whatever moved from one to the other.
  function settle(n) {
    if (!n?.kids) return;
    n.kids.forEach(settle);
    if (hasMain(n)) { for (const k of n.kids) if (!hasMain(k) && !(k.size > 20)) k.size = n.dir === 'row' ? 290 : 240; return; }
    const sizes = n.kids.map((k) => k.size ?? 1);
    if (Math.max(...sizes) > 20 * Math.min(...sizes)) for (const k of n.kids) k.size = 1;
  }

  // ---- drawing
  function group(node) {
    const ids = node.tabs.filter((id) => !state.shut.includes(id));
    if (!ids.includes(node.on)) node.on = ids[0];
    const bar = el('div', { className: 'tabbar', role: 'tablist' }), inner = el('div', { className: 'body' }, body(node.on)), box = el('div', { className: 'window' }, bar, inner);
    for (const id of ids) {
      const tab = el('button', { className: 'tab', textContent: title(id), role: 'tab', 'aria-selected': id === node.on });
      tab.onclick = () => { if (node.on !== id) { node.on = state.front = id; draw(); } };
      if (!narrow()) tab.onpointerdown = (e) => drag(e, id, tab);
      bar.append(tab);
    }
    const more = el('button', { className: 'square plain', title: 'Add a window here', 'aria-label': 'Add a window here', innerHTML: icon('M8 3.5v9M3.5 8h9') });
    more.onclick = () => add(node, more);
    const shut = el('button', { className: 'square plain', title: `Close ${title(node.on)}`, 'aria-label': `Close ${title(node.on)}`, innerHTML: icon('M4.5 4.5l7 7M11.5 4.5l-7 7') });
    shut.onclick = () => close(node.on);
    bar.append(more, el('span', { className: 'space' }), shut);
    nodeOf.set(box, node);
    return box;
  }
  function build(node) {
    if (!shown(node)) return null;
    if (node.tabs) return group(node);
    const kids = node.kids.filter(shown);
    if (kids.length === 1) return build(kids[0]);
    const box = el('div', { className: 'split along-' + node.dir }), fill = kids.find(hasMain);
    kids.forEach((k, i) => {
      const e = build(k);
      if (i) box.append(splitter(node.dir, kids[i - 1], k, fill));
      e.style.flex = k === fill ? '1 1 0' : fill ? `0 1 ${k.size}px` : `${k.size ?? 1} 1 0`;
      box.append(e);
    });
    return box;
  }
  function splitter(dir, a, b, fill) {
    const bar = el('div', { className: 'splitter along-' + dir });
    bar.onpointerdown = (e) => {
      e.preventDefault();
      bar.setPointerCapture(e.pointerId);
      const axis = dir === 'row' ? 'clientX' : 'clientY', long = dir === 'row' ? 'offsetWidth' : 'offsetHeight';
      const A = bar.previousElementSibling, B = bar.nextElementSibling, from = e[axis], sa = A[long], sb = B[long], total = sa + sb, share = (a.size ?? 1) + (b.size ?? 1);
      const least = Math.min(120, total / 3);
      bar.onpointermove = (m) => {
        const next = clamp(sa + m[axis] - from, least, total - least);
        if (fill) for (const [n, box, size] of [[a, A, next], [b, B, total - next]]) { if (n !== fill) { n.size = Math.round(size); box.style.flexBasis = n.size + 'px'; } }
        else { a.size = share * next / total; b.size = share - a.size; A.style.flexGrow = a.size; B.style.flexGrow = b.size; }
      };
      bar.onpointerup = bar.onpointercancel = () => { bar.onpointermove = null; drawn(); };
    };
    return bar;
  }

  const list = () => { const out = []; const walk = (n) => { if (n.tabs) out.push(...n.tabs.filter((id) => !state.shut.includes(id))); n.kids?.forEach(walk); }; if (state.tree) walk(state.tree); state.floats.forEach(walk); return out; };

  function draw() {
    const open = list(), scroll = new Map(open.map((id) => [body(id), body(id).parentElement?.scrollTop ?? 0])); // moving an element loses it
    const parts = [];
    settle(state.tree);
    if (!open.length) parts.push(empty());
    else if (narrow()) { // little room: the main window, and one stack for the rest
      const top = open.includes(main()) ? main() : null, rest = open.filter((id) => id !== top);
      if (top) parts.push(el('div', { className: 'window' }, el('div', { className: 'body' }, body(top))));
      if (rest.length) {
        const box = group({ tabs: rest, on: rest.includes(state.front) ? state.front : rest.at(-1) });
        box.querySelectorAll('.tab').forEach((t, i) => { t.onclick = () => { state.front = rest[i]; draw(); }; });
        if (top) {
          box.classList.add('sheet');
          box.style.height = state.sheet * 100 + '%';
          const grip = el('div', { className: 'splitter along-col' });
          grip.onpointerdown = (e) => {
            grip.setPointerCapture(e.pointerId);
            grip.onpointermove = (m) => { const r = area.getBoundingClientRect(); state.sheet = clamp((r.bottom - m.clientY) / r.height, 0.2, 0.7); box.style.height = state.sheet * 100 + '%'; };
            grip.onpointerup = grip.onpointercancel = () => { grip.onpointermove = null; drawn(); };
          };
          parts.push(grip);
        }
        parts.push(box);
      }
    } else {
      if (shown(state.tree)) parts.push(build(state.tree));
      for (const f of state.floats) if (shown(f)) {
        const box = group(f);
        box.classList.add('float');
        Object.assign(box.style, { width: f.w + 'px', height: f.h + 'px' });
        const place = () => { const r = area.getBoundingClientRect(); f.x = clamp(f.x, 80 - f.w, Math.max(0, r.width - 80)); f.y = clamp(f.y, 0, Math.max(0, r.height - 30)); box.style.left = f.x + 'px'; box.style.top = f.y + 'px'; };
        place();
        box.addEventListener('pointerdown', () => { if (state.floats.at(-1) !== f) { state.floats = [...state.floats.filter((o) => o !== f), f]; [...area.querySelectorAll('.float')].forEach((b) => { b.style.zIndex = b === box ? 5 : 4; }); drawn(); } });
        const bar = box.firstElementChild;
        bar.onpointerdown = (e) => { // the empty part of the title bar moves the window without docking it
          if (e.target.closest('button')) return;
          e.preventDefault();
          bar.setPointerCapture(e.pointerId);
          const dx = f.x - e.clientX, dy = f.y - e.clientY;
          bar.onpointermove = (m) => { f.x = m.clientX + dx; f.y = m.clientY + dy; place(); };
          bar.onpointerup = bar.onpointercancel = () => { bar.onpointermove = null; drawn(); };
        };
        const corner = el('div', { className: 'corner' });
        corner.onpointerdown = (e) => {
          e.preventDefault();
          corner.setPointerCapture(e.pointerId);
          const w = f.w - e.clientX, h = f.h - e.clientY;
          corner.onpointermove = (m) => { f.w = clamp(w + m.clientX, 220, area.clientWidth); f.h = clamp(h + m.clientY, 120, area.clientHeight); box.style.width = f.w + 'px'; box.style.height = f.h + 'px'; };
          corner.onpointerup = corner.onpointercancel = () => { corner.onpointermove = null; drawn(); };
        };
        box.append(corner);
        parts.push(box);
      }
    }
    area.replaceChildren(...parts);
    for (const [e, top] of scroll) if (e.parentElement) e.parentElement.scrollTop = top;
    drawn();
  }

  // ---- dragging a window
  function drag(e, id, tab) {
    if (e.button) return;
    const from = [e.clientX, e.clientY], tag = el('div', { className: 'drag-tag', textContent: title(id) });
    let going = false, spot = null;
    const move = (m) => {
      if (!going && Math.hypot(m.clientX - from[0], m.clientY - from[1]) < 6) return;
      if (!going) { going = true; root.append(tag); root.classList.add('dragging'); }
      m.preventDefault();
      const at = root.getBoundingClientRect();
      tag.style.transform = `translate(${m.clientX - at.left + 12}px, ${m.clientY - at.top + 10}px)`;
      spot = find(m.clientX, m.clientY, id);
      hint.hidden = !spot;
      if (spot) Object.assign(hint.style, { left: spot.box[0] - at.left + 'px', top: spot.box[1] - at.top + 'px', width: spot.box[2] + 'px', height: spot.box[3] + 'px' });
    };
    const end = (drop) => {
      removeEventListener('pointermove', move); removeEventListener('pointerup', up); removeEventListener('pointercancel', cancel); removeEventListener('keydown', esc, true);
      tag.remove(); hint.hidden = true; root.classList.remove('dragging');
      if (going) tab.onclick = null; // this was no click
      if (drop && going && spot) { spot.go(); draw(); } else if (going) draw();
    };
    const up = () => end(true), cancel = () => end(false), esc = (k) => { if (k.key === 'Escape') { k.stopPropagation(); end(false); } };
    addEventListener('pointermove', move); addEventListener('pointerup', up); addEventListener('pointercancel', cancel); addEventListener('keydown', esc, true);
  }
  /** Where a window would land: { box to show, go() to do it }. */
  function find(x, y, id) {
    const all = area.getBoundingClientRect();
    if (x < all.left - 60 || x > all.right + 60 || y < all.top - 60 || y > all.bottom + 60) return null;
    x = clamp(x, all.left + 1, all.right - 1); y = clamp(y, all.top + 1, all.bottom - 1); // just past an edge is still that edge
    const side = (r, edge, part) => { // the strip along one edge
      const w = part(r.width), h = part(r.height);
      return { left: [r.left, r.top, w, r.height], right: [r.right - w, r.top, w, r.height], top: [r.left, r.top, r.width, h], bottom: [r.left, r.bottom - h, r.width, h] }[edge];
    };
    const edgeOf = (r, near) => { const d = { left: x - r.left, right: r.right - x, top: y - r.top, bottom: r.bottom - y }, best = Object.keys(d).reduce((a, b) => (d[b] < d[a] ? b : a)); return d[best] < near(best) ? best : null; };

    const box = scope.elementsFromPoint(x, y).map((e) => e.closest('.window')).find((e) => e && area.contains(e));
    if (!box) return { box: [all.left, all.top, all.width, all.height], go() { take(id); beside(state.tree, 'right', id); } };
    const node = nodeOf.get(box), alone = node.tabs.length === 1 && node.tabs[0] === id;
    const overBar = y < box.getBoundingClientRect().top + box.firstElementChild.offsetHeight; // a tab bar comes first
    const outer = !overBar && edgeOf(all, () => 16); // the very edge: along the whole side
    if (outer) return { box: side(all, outer, (n) => Math.min(290, n / 3)), go() { take(id); beside(state.tree, outer, id); } };

    const r = box.getBoundingClientRect(), edge = edgeOf(r, (k) => (k === 'left' || k === 'right' ? r.width : r.height) * 0.22);
    if (alone) return null;
    if (node.tabs.includes(main()) && !edge && !overBar && id !== main()) { // over the middle of the main window: float
      const w = 290, h = Math.min(420, all.height - 40), at = [clamp(x - 40, all.left, all.right - w), clamp(y - 12, all.top, all.bottom - h)];
      return { box: [...at, w, h], go() { take(id); state.floats.push({ tabs: [id], on: id, x: at[0] - all.left, y: at[1] - all.top, w, h }); } };
    }
    if (edge && !overBar && !state.floats.includes(node)) return { box: side(r, edge, (n) => (hasMain(node) ? Math.min(290, n / 2) : n / 2)), go() { take(id); beside(node, edge, id); } };
    return { box: [r.left, r.top, r.width, r.height], go() { if (!node.tabs.includes(id)) { take(id); node.tabs.push(id); } node.on = id; } };
  }

  // ---- for the rest of the program
  const isOpen = (id) => !!groupOf(id) && !state.shut.includes(id);
  /** Opens a window: in the stack that is given, else where it was, else at the right. */
  function open(id, node) {
    state.front = id;
    if (node && groupOf(id) !== node) { take(id); node.tabs.push(id); } else if (!groupOf(id)) beside(state.tree, 'right', id);
    else if (isOpen(id) && groupOf(id).on === id && !narrow()) return;
    state.shut = state.shut.filter((s) => s !== id);
    groupOf(id).on = id;
    draw();
  }
  /** Closes a window. forget: do not keep its place. */
  function close(id, forget) {
    if (!isOpen(id)) return;
    if (forget) take(id); else state.shut.push(id);
    draw();
  }
  return {
    open, close, isOpen, draw, list,
    get state() { return state; },
    /** Shows another arrangement. Windows it names that no longer exist are left out. */
    use(next, known) {
      state = { tree: null, floats: [], shut: [], sheet: 0.4, front: null, ...next };
      const all = []; const walk = (n) => { if (n.tabs) all.push(...n.tabs); n.kids?.forEach(walk); };
      if (state.tree) walk(state.tree);
      state.floats.forEach(walk);
      for (const id of all) if (!known(id)) take(id);
      draw();
    },
  };
}
