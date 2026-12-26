// The Viewport window: the stage on the page, with its shortcuts.
export const viewport = {
  id: 'viewport', title: 'Viewport',
  create(shell) {
    const stage = shell.use('stage'), key = (keys, show, label, run) => ({ keys, show, label, do: run });
    return {
      el: stage.el,
      shown: () => stage.attend('view', true), hidden: () => stage.attend('view', false),
      keys: [
        key(['1'], '1', 'Perspective', () => stage.setCamera('persp')), key(['2'], '2', 'Top', () => stage.setCamera('top')),
        key(['3'], '3', 'Front', () => stage.setCamera('front')), key(['4'], '4', 'Right', () => stage.setCamera('right')),
        key(['f', 'h'], 'F', 'Frame the model', stage.home),
        key(['w'], 'W', 'Wireframe on or off', () => stage.setView(stage.view === 'wire' ? 'shaded' : 'wire')),
        key(['g'], 'G', 'Grid on or off', () => stage.display.set('grid', !stage.display.opt.grid)),
        key(['d'], 'D', 'Display options', () => shell.toggle('options')),
      ],
    };
  },
};
