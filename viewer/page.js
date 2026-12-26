// This web page: the program over the whole window, with the character on show in the address.
import { createApp } from './app.js';

const version = new URL(import.meta.url).search; // ?v=..., added by tools/build_site.py
const named = () => { const name = location.hash.slice(1); try { return decodeURIComponent(name); } catch { return name; } }; // a % that means itself

const app = await createApp(document.getElementById('app'), { catalog: 'characters/catalog.json' + version, store: 'character-lab', keys: 'page' });
window.app = app; // so a program that shows this page in a web view can drive it

app.model.on('model', (m) => {
  document.title = `${m.title} in the character viewer`;
  if (m.name && m.name !== named()) location.hash = encodeURIComponent(m.name);
});
addEventListener('hashchange', () => { if (named() !== app.library.current) app.library.open(named()).catch(console.error); });
try { await app.library.open(named()); } catch (e) {
  console.error(e);
  app.model.say('The character list could not be loaded. Run tools/build_site.py and open the page it serves.');
}
