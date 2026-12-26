// The texture inspector: a mode, its windows and the images they share.
import { createImages, openImages } from './images.js';
import { texture } from './view.js';
import { textures } from './list.js';
import { details } from './details.js';

export const modules = [texture, textures, details];
export const services = { images: createImages };
export const styles = [new URL('./textures.css' + new URL(import.meta.url).search, import.meta.url).href];

/** extra(shell) gives { lead, menus, keys } that this mode shares with others. */
export const textureMode = (extra) => ({
  id: 'textures', title: 'Texture inspector', main: 'texture',
  layout: {
    tree: { dir: 'row', kids: [{ tabs: ['textures'], size: 230 }, { tabs: ['texture'] }, { dir: 'col', size: 300, kids: [{ tabs: ['viewport'] }, { tabs: ['texture-details'] }] }] },
    front: 'textures',
  },
  create(shell) {
    const { menus, keys, ...rest } = extra(shell), [file, ...others] = menus;
    return {
      ...rest, keys: [{ keys: ['i'], show: 'I', label: 'Open image', do: () => openImages(shell) }, ...keys],
      menus: [{ title: 'File', items: () => {
        const images = shell.use('images'), { chosen } = images, base = chosen?.name.replace(/\.\w+$/, '');
        return [
          { label: 'Open image…', key: 'I', do: () => openImages(shell) },
          { label: 'Save this channel as PNG', disabled: !chosen?.ready, do: () => images.picture(chosen, (blob) => shell.saveFile(blob, `${base}${images.look.channel === 'rgb' ? '' : '_' + images.look.channel}.png`)) },
          null, ...file.items(),
        ];
      } }, ...others],
    };
  },
});
