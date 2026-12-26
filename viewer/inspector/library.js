// The list of characters from a catalog, as a menu with the folders they are in.
import { el, events } from '../shell/dom.js';

const tidy = (folder) => { const t = folder.replace(/[-_]+/g, ' '); return t[0].toUpperCase() + t.slice(1); };
// Folders in the menu are the folders on disk: everything before <name>/export/SK_<Name>.fbx.
const foldersOf = (row) => row.Fbx.split('/').slice(0, -3);

/** catalog: address of catalog.json. Files in it are found from there. */
export function createLibrary(shell, catalog) {
  const stage = shell.use('stage'), bus = events(), base = catalog.split('?')[0].replace(/[^/]*$/, ''), version = catalog.split('?')[1];
  let rows = [], current = null;

  const ready = fetch(catalog).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((list) => { rows = list; bus.emit('rows'); });
  stage.on('model', (m) => { current = m.name; });

  return {
    on: bus.on, ready,
    get rows() { return rows; }, get current() { return current; },
    /** Opens a character by name, or the first when there is none by that name. */
    async open(name) {
      await ready;
      const row = rows.find((r) => r.Name === name) ?? rows[0];
      if (!row) return stage.say('The catalog is empty. Add a character to characters/catalog.json.');
      current = row.Name;
      return stage.openUrl(base + row.Fbx + (row.Version ? '?v=' + row.Version : version ? '?' + version : ''), { title: row.Title, name: row.Name, clip: row.DefaultClip });
    },
    /** The menu: folders that open, with the current character marked. pick(name) runs on a choice. */
    items(pick) {
      const root = { folders: new Map(), rows: [] };
      for (const row of rows) {
        let at = root;
        for (const name of foldersOf(row)) {
          if (!at.folders.has(name)) at.folders.set(name, { folders: new Map(), rows: [] });
          at = at.folders.get(name);
        }
        at.rows.push(row);
      }
      const has = (n) => n.rows.some((r) => r.Name === current) || [...n.folders.values()].some(has);
      const build = (node) => [
        ...[...node.folders].sort(([a], [b]) => a.localeCompare(b)).map(([name, inner]) => el('details', { open: has(inner) }, el('summary', { textContent: tidy(name) }), ...build(inner))),
        ...node.rows.sort((a, b) => a.Title.localeCompare(b.Title)).map((row) => {
          const b = el('button', { textContent: row.Title, role: 'menuitemradio', 'aria-checked': row.Name === current });
          b.onclick = () => pick(row.Name);
          return b;
        }),
      ];
      return build(root);
    },
  };
}
