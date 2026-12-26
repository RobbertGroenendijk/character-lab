// Windows around the viewport. Drag one by its tab: to an edge to dock it there, onto another window to share
// its place, or over the middle of the viewport to let it float. The arrangement is kept in the browser.
//
// The layout is a tree. A node is the viewport { view: true }, a stack of windows { tabs, on }, or a split
// { dir: 'row' | 'col', kids }. Beside the viewport a size is in pixels, elsewhere it is a share.
// Closing a window only hides it, so it comes back in the same place.
const KEY = 'character-lab windows';
const el = (tag, set = {}, ...kids) => { const e = Object.assign(document.createElement(tag), set); e.append(...kids); return e; };
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/**
 * area: the element to fill. view: the viewport. panels: [{ id, title, el }]. start: () => the first layout.
 * changed(id, open) runs when a window opens or closes.
 */
export function windows({ area, view, panels, start, changed }) {
  const by = new Map(panels.map((p) => [p.id, p]));
  const narrow = matchMedia('(max-width: 700px)');
  let state = load() ?? fresh();
  const nodeOf = new WeakMap(); // element -> node
  const hint = el('div', { id: 'drop-hint', hidden: true });
  document.body.append(hint);
  const store = panels[0].el.parentElement; // holds the closed ones, so the page can still find what is in them

  function fresh() { return { tree: start(), floats: [], shut: [...by.keys()], sheet: 0.4, front: null }; }
  function load() {
    try {
      const s = JSON.parse(localStorage.getItem(KEY)), seen = [];
      let views = 0;
      const walk = (n) => { if (n.view) views++; else if (n.tabs) seen.push(...n.tabs); else if (Array.isArray(n.kids) && /^(row|col)$/.test(n.dir)) n.kids.forEach(walk); else throw 0; };
      walk(s.tree); s.floats.forEach(walk);
      if (views === 1 && seen.length === by.size && seen.every((id) => by.has(id)) && new Set(seen).size === by.size) return s;
    } catch { /* none kept, or from an older version */ }
    return null;
  }
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* still works, not kept */ } };

  // ---- the tree
  const shown = (n) => n.view || (n.tabs ? n.tabs.some((id) => !state.shut.includes(id)) : n.kids.some(shown));
  const hasView = (n) => n.view || !!n.kids?.some(hasView);
  const parentOf = (n, at = state.tree) => { for (const k of at.kids ?? []) { if (k === n) return at; const p = parentOf(n, k); if (p) return p; } return null; };
  const groupOf = (id) => { let out; const walk = (n) => { if (n.tabs?.includes(id)) out = n; n.kids?.forEach(walk); }; walk(state.tree); state.floats.forEach(walk); return out; };
  function swap(old, next) {
    if (old === state.tree) { state.tree = next; return; }
    const p = parentOf(old);
    p.kids[p.kids.indexOf(old)] = next;
  }
  function take(id) { // out of where it is, tidying up after it
    const g = groupOf(id);
    g.tabs = g.tabs.filter((t) => t !== id);
    if (g.on === id) g.on = g.tabs[0];
    if (g.tabs.length) return;
    if (state.floats.includes(g)) { state.floats = state.floats.filter((f) => f !== g); return; }
    const p = parentOf(g);
    p.kids = p.kids.filter((k) => k !== g);
    if (p.kids.length === 1) { const [last] = p.kids; last.size = p.size; swap(p, last); }
  }
  function beside(node, edge, id) { // splits a node and puts a window at one side
    const dir = edge === 'left' || edge === 'right' ? 'row' : 'col', first = edge === 'left' || edge === 'top';
    const g = { tabs: [id], on: id, size: hasView(node) ? (dir === 'row' ? 290 : 240) : 1 };
    const inner = { ...node, size: 1 }, split = { dir, kids: first ? [g, inner] : [inner, g], size: node.size };
    swap(node, split);
  }

  // ---- drawing
  function group(node) {
    const ids = node.tabs.filter((id) => !state.shut.includes(id));
    if (!ids.includes(node.on)) node.on = ids[0];
    const bar = el('div', { className: 'tabbar' }), body = el('div', { className: 'body' }), box = el('div', { className: 'window' }, bar, body);
    bar.setAttribute('role', 'tablist');
    for (const id of ids) {
      const on = id === node.on, tab = el('button', { className: 'tab', textContent: by.get(id).title });
      tab.setAttribute('role', 'tab');
      tab.setAttribute('aria-selected', on);
      tab.onclick = () => { if (node.on !== id) { node.on = id; draw(); } };
      if (!narrow.matches) tab.onpointerdown = (e) => drag(e, id, tab);
      bar.append(tab);
    }
    const shut = el('button', { className: 'square shut', title: `Close ${by.get(node.on).title}`, innerHTML: '<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M4.5 4.5l7 7M11.5 4.5l-7 7"/></svg>' });
    shut.setAttribute('aria-label', shut.title);
    shut.onclick = () => close(node.on);
    bar.append(el('span', { className: 'space' }), shut);
    body.append(by.get(node.on).el);
    nodeOf.set(box, node);
    return box;
  }
  function build(node) {
    if (!shown(node)) return null;
    if (node.view) return view;
    if (node.tabs) return group(node);
    const kids = node.kids.filter(shown);
    if (kids.length === 1) { const only = build(kids[0]); return only; }
    const box = el('div', { className: 'split along-' + node.dir }), px = hasView(node);
    kids.forEach((k, i) => {
      const e = build(k);
      if (i) box.append(splitter(node.dir, kids[i - 1], k, px));
      e.style.flex = hasView(k) ? '1 1 0' : px ? `0 1 ${k.size ?? 290}px` : `${k.size ?? 1} 1 0`;
      box.append(e);
    });
    return box;
  }
  function splitter(dir, a, b, px) {
    const bar = el('div', { className: 'splitter along-' + dir });
    bar.onpointerdown = (e) => {
      e.preventDefault();
      bar.setPointerCapture(e.pointerId);
      const axis = dir === 'row' ? 'clientX' : 'clientY', long = dir === 'row' ? 'offsetWidth' : 'offsetHeight';
      const A = bar.previousElementSibling, B = bar.nextElementSibling, from = e[axis], sa = A[long], sb = B[long], total = sa + sb, share = (a.size ?? 1) + (b.size ?? 1);
      const least = Math.min(120, total / 3);
      bar.onpointermove = (m) => {
        const next = clamp(sa + m[axis] - from, least, total - least);
        if (px) for (const [n, box, size] of [[a, A, next], [b, B, total - next]]) { if (!hasView(n)) { n.size = Math.round(size); box.style.flexBasis = n.size + 'px'; } }
        else { a.size = share * next / total; b.size = share - a.size; A.style.flexGrow = a.size; B.style.flexGrow = b.size; }
      };
      bar.onpointerup = bar.onpointercancel = () => { bar.onpointermove = null; keep(); };
    };
    return bar;
  }

  function draw() {
    // Moving an element that holds the focus or a scroll position loses both.
    const scroll = new Map([...by.values()].map((p) => [p.el, p.el.parentElement?.scrollTop ?? 0]));
    view.style.flex = '';
    const open = [...by.keys()].filter((id) => !state.shut.includes(id));
    const parts = [];
    if (narrow.matches) { // a phone has room for one stack, under the viewport
      parts.push(view);
      if (open.length) {
        const box = group({ tabs: open, on: open.includes(state.front) ? state.front : open.at(-1) });
        box.querySelectorAll('.tab').forEach((t, i) => { t.onclick = () => { state.front = open[i]; draw(); }; });
        box.classList.add('sheet');
        box.style.height = state.sheet * 100 + '%';
        const grip = el('div', { className: 'splitter along-col' });
        grip.onpointerdown = (e) => {
          grip.setPointerCapture(e.pointerId);
          grip.onpointermove = (m) => { const r = area.getBoundingClientRect(); state.sheet = clamp((r.bottom - m.clientY) / r.height, 0.2, 0.7); box.style.height = state.sheet * 100 + '%'; };
          grip.onpointerup = grip.onpointercancel = () => { grip.onpointermove = null; keep(); };
        };
        parts.push(grip, box);
      }
    } else {
      parts.push(build(state.tree));
      for (const f of state.floats) if (shown(f)) {
        const box = group(f);
        box.classList.add('float');
        Object.assign(box.style, { width: f.w + 'px', height: f.h + 'px' });
        const place = () => { const r = area.getBoundingClientRect(); f.x = clamp(f.x, 80 - f.w, Math.max(0, r.width - 80)); f.y = clamp(f.y, 0, Math.max(0, r.height - 30)); box.style.left = f.x + 'px'; box.style.top = f.y + 'px'; };
        place();
        box.addEventListener('pointerdown', () => { if (state.floats.at(-1) !== f) { state.floats = [...state.floats.filter((o) => o !== f), f]; [...area.querySelectorAll('.float')].forEach((b) => { b.style.zIndex = b === box ? 5 : 4; }); keep(); } });
        const bar = box.firstElementChild;
        bar.onpointerdown = (e) => { // the empty part of the title bar moves the window without docking it
          if (e.target.closest('button')) return;
          e.preventDefault();
          bar.setPointerCapture(e.pointerId);
          const dx = f.x - e.clientX, dy = f.y - e.clientY;
          bar.onpointermove = (m) => { f.x = m.clientX + dx; f.y = m.clientY + dy; place(); };
          bar.onpointerup = bar.onpointercancel = () => { bar.onpointermove = null; keep(); };
        };
        const corner = el('div', { className: 'corner' });
        corner.onpointerdown = (e) => {
          e.preventDefault();
          corner.setPointerCapture(e.pointerId);
          const w = f.w - e.clientX, h = f.h - e.clientY;
          corner.onpointermove = (m) => { f.w = clamp(w + m.clientX, 220, area.clientWidth); f.h = clamp(h + m.clientY, 120, area.clientHeight); box.style.width = f.w + 'px'; box.style.height = f.h + 'px'; };
          corner.onpointerup = corner.onpointercancel = () => { corner.onpointermove = null; keep(); };
        };
        box.append(corner);
        parts.push(box);
      }
    }
    area.replaceChildren(...parts);
    for (const id of state.shut) store.append(by.get(id).el);
    if (narrow.matches) for (const id of open) if (!area.contains(by.get(id).el)) store.append(by.get(id).el);
    for (const p of panels) if (!p.el.isConnected) store.append(p.el); // under another tab
    for (const [e, top] of scroll) if (e.parentElement) e.parentElement.scrollTop = top;
    keep();
  }

  // ---- dragging a window
  function drag(e, id, tab) {
    if (e.button) return;
    const from = [e.clientX, e.clientY], tag = el('div', { id: 'drag-tag', textContent: by.get(id).title });
    let going = false, spot = null;
    const move = (m) => {
      if (!going && Math.hypot(m.clientX - from[0], m.clientY - from[1]) < 6) return;
      if (!going) { going = true; document.body.append(tag); document.body.classList.add('dragging'); }
      m.preventDefault();
      tag.style.transform = `translate(${m.clientX + 12}px, ${m.clientY + 10}px)`;
      spot = find(m.clientX, m.clientY, id);
      hint.hidden = !spot;
      if (spot) Object.assign(hint.style, { left: spot.box[0] + 'px', top: spot.box[1] + 'px', width: spot.box[2] + 'px', height: spot.box[3] + 'px' });
    };
    const end = (drop) => {
      removeEventListener('pointermove', move); removeEventListener('pointerup', up); removeEventListener('pointercancel', cancel); removeEventListener('keydown', esc, true);
      tag.remove(); hint.hidden = true; document.body.classList.remove('dragging');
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

    const box = document.elementsFromPoint(x, y).map((e) => e.closest('.window, #viewport')).find((e) => e && area.contains(e));
    if (!box) return null;
    const overBar = box !== view && y < box.getBoundingClientRect().top + box.firstElementChild.offsetHeight; // a tab bar comes first
    const outer = !overBar && edgeOf(all, () => 16); // the very edge: along the whole side
    if (outer) return { box: side(all, outer, (n) => Math.min(290, n / 3)), go() { take(id); beside(state.tree, outer, id); } };

    const r = box.getBoundingClientRect(), edge = edgeOf(r, (k) => (k === 'left' || k === 'right' ? r.width : r.height) * 0.22);
    if (box === view) {
      const v = () => { let out; const walk = (n) => { if (n.view) out = n; n.kids?.forEach(walk); }; walk(state.tree); return out; };
      if (edge) return { box: side(r, edge, (n) => Math.min(290, n / 2)), go() { take(id); beside(v(), edge, id); } };
      const w = 290, h = Math.min(420, all.height - 40), at = [clamp(x - 40, all.left, all.right - w), clamp(y - 12, all.top, all.bottom - h)];
      return { box: [...at, w, h], go() { take(id); state.floats.push({ tabs: [id], on: id, x: at[0] - all.left, y: at[1] - all.top, w, h }); } };
    }
    const node = nodeOf.get(box), alone = node.tabs.length === 1 && node.tabs[0] === id;
    if (alone) return null;
    if (edge && !overBar && !state.floats.includes(node)) return { box: side(r, edge, (n) => n / 2), go() { take(id); beside(node, edge, id); } };
    return { box: [r.left, r.top, r.width, r.height], go() { if (!node.tabs.includes(id)) { take(id); node.tabs.push(id); } node.on = id; } };
  }

  // ---- for the rest of the viewer
  const isOpen = (id) => !state.shut.includes(id);
  function open(id) {
    state.front = id;
    if (!isOpen(id)) { state.shut = state.shut.filter((s) => s !== id); groupOf(id).on = id; draw(); changed(id, true); } else if (groupOf(id).on !== id) { groupOf(id).on = id; draw(); }
  }
  function close(id) {
    if (!isOpen(id)) return;
    state.shut.push(id);
    draw();
    changed(id, false);
  }
  /** Everything back to its first place. What is open stays open. */
  function reset() { const { shut } = state; state = fresh(); state.shut = shut; draw(); }
  narrow.addEventListener('change', draw);
  draw();
  return { open, close, isOpen, reset, toggle: (id) => (isOpen(id) ? close(id) : open(id)) };
}
