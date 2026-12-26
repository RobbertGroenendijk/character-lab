// The Textures window: every image on the model, and the files that were opened.
import { el, icon } from '../shell/dom.js';
import { SLOTS, openImages } from './images.js';

export const slotsOf = (image) => [...new Set(image.uses.map((u) => SLOTS[u.slot] ?? u.slot))].join(', ');

export const textures = {
  id: 'textures', title: 'Textures',
  create(shell) {
    const images = shell.use('images'), rows = el('div', { className: 'images', role: 'listbox', 'aria-label': 'Textures' });
    const more = el('button', { className: 'framed', textContent: 'Open image' });
    more.onclick = () => openImages(shell);
    const root = el('div', { className: 'form' }, rows, more);

    function fill() {
      const part = (title, list) => (list.length ? [el('h2', { textContent: title }), ...list.map((image) => {
        const size = image.ready ? `${image.width} × ${image.height}` : image.lost ? 'Not found' : 'Loading';
        const b = el('button', { className: 'image', role: 'option', 'aria-selected': image === images.chosen, title: image.name },
          el('span', { className: 'thumb' }, ...(image.thumb ? [image.thumb] : [])), el('span', { className: 'words' }, el('b', { textContent: image.name }), el('small', { textContent: [slotsOf(image), size].filter(Boolean).join(', ') })));
        b.onclick = () => images.pick(image);
        if (image.from !== 'file') return b;
        const x = el('button', { className: 'square plain', title: `Close ${image.name}`, 'aria-label': `Close ${image.name}`, innerHTML: icon('M4.5 4.5l7 7M11.5 4.5l-7 7') });
        x.onclick = () => images.close(image);
        return el('div', { className: 'own' }, b, x);
      })] : []);
      const { list } = images, on = list.filter((i) => i.from === 'model'), files = list.filter((i) => i.from === 'file');
      rows.replaceChildren(...part('On the model', on), ...part('Opened', files), ...(list.length ? [] : [el('p', { textContent: 'This model has no textures.' })]));
    }
    const off = [images.on('list', fill), images.on('pick', fill)];
    fill();
    return { el: root, dispose() { off.forEach((f) => f()); } };
  },
};
