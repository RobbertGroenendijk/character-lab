// Small helpers for building the interface.

/** el('button', { className: 'tab', title: 'Close', 'aria-label': 'Close' }, ...children) */
export function el(tag, set = {}, ...kids) {
  const e = document.createElement(tag);
  for (const k in set) if (k.includes('-') || k === 'role') e.setAttribute(k, set[k]); else e[k] = set[k];
  e.append(...kids);
  return e;
}
/** The elements of a piece of HTML, and a way to find one by its id. */
export function html(text) {
  const t = document.createElement('template');
  t.innerHTML = text.trim();
  const root = t.content.firstElementChild, byId = new Map([root, ...root.querySelectorAll('[id]')].map((e) => [e.id, e]));
  return [root, (id) => byId.get(id)];
}
export const icon = (path) => `<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="${path}"/></svg>`;
export const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/** Lets others follow what happens. on() gives back a function that stops it. */
export function events() {
  const all = new Map();
  return {
    on(name, run) { (all.get(name) ?? all.set(name, new Set()).get(name)).add(run); return () => all.get(name)?.delete(run); },
    emit(name, ...what) { for (const run of [...(all.get(name) ?? [])]) run(...what); },
    clear() { all.clear(); },
  };
}
