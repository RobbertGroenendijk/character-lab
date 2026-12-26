// The Timeline: playing, scrubbing and choosing an animation. It works along the bottom and as a window.
import { html } from '../shell/dom.js';

const PAGE = `
<div id="timeline" role="group" aria-label="Timeline">
  <div id="track"><canvas id="ruler" aria-hidden="true"></canvas><input id="time" type="range" min="0" max="1" step="any" value="0" aria-label="Frame"></div>
  <div class="bar" id="transport">
    <button id="first" class="square" title="First frame" aria-label="First frame"><svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 3v10M13 3v10L6 8z"/></svg></button>
    <button id="back" class="square" title="Previous frame (Left arrow)" aria-label="Previous frame"><svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M11 3v10L4 8z"/></svg></button>
    <button id="play" class="square" title="Play (Space)" aria-label="Play"><svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path class="go" d="M4 2.5v11L13 8z"/><path class="halt" d="M4 3h3v10H4zM9 3h3v10H9z"/></svg></button>
    <button id="next" class="square" title="Next frame (Right arrow)" aria-label="Next frame"><svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3v10l7-5z"/></svg></button>
    <button id="last" class="square" title="Last frame" aria-label="Last frame"><svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M12 3v10M3 3v10l7-5z"/></svg></button>
    <input id="frame" type="number" min="0" step="1" value="0" aria-label="Current frame">
    <span id="length"></span>
    <span class="space"></span>
    <select id="clips" aria-label="Animation"></select>
    <select id="speed" aria-label="Playback speed">
      <option value="0.25">0.25×</option><option value="0.5">0.5×</option>
      <option value="1" selected>1×</option><option value="2">2×</option>
    </select>
  </div>
</div>`;

export const timeline = {
  id: 'timeline', title: 'Timeline',
  create(shell) {
    const stage = shell.use('stage'), [root, $] = html(PAGE);
    const toggle = () => stage.setPlaying(!stage.playing);

    function fill() { // another model
      const clips = stage.model?.clips ?? [], none = !clips.length;
      $('clips').replaceChildren(...(none ? [new Option('No animation', '')] : clips.map((c, i) => new Option(stage.clipName(c), i))));
      for (const e of root.querySelectorAll('button, input, select')) e.disabled = none;
      clip();
    }
    function clip() { // another animation
      const { model, frames } = stage;
      $('time').max = $('frame').max = frames || 1;
      $('length').textContent = frames ? `of ${frames}, ${model.fps} fps` : '';
      if (model?.action) $('clips').value = model.clips.indexOf(model.action.getClip());
      drawRuler();
      time();
    }
    function time() {
      $('time').value = stage.frame;
      if (shell.scope.activeElement !== $('frame')) $('frame').value = Math.round(stage.frame);
    }
    function play() {
      $('play').classList.toggle('on', stage.playing);
      $('play').setAttribute('aria-label', stage.playing ? 'Pause' : 'Play');
    }
    $('play').onclick = toggle;
    $('first').onclick = () => stage.goTo(0);
    $('last').onclick = () => stage.goTo(stage.frames);
    $('back').onclick = () => stage.step(-1);
    $('next').onclick = () => stage.step(1);
    $('time').oninput = (e) => stage.goTo(e.target.valueAsNumber);
    $('frame').onchange = (e) => { const f = e.target.valueAsNumber; e.target.blur(); stage.goTo(f); };
    $('frame').onkeydown = (e) => { if (e.key === 'Enter') e.target.blur(); };
    $('clips').onchange = (e) => { stage.setPlaying(true); stage.playClip(stage.model.clips[e.target.value]); };
    $('speed').onchange = (e) => { stage.speed = +e.target.value; };

    // Frame numbers along the timeline, as many as fit.
    function drawRuler() {
      const { frames } = stage, c = $('ruler'), g = c.getContext('2d'), k = Math.min(devicePixelRatio, 2), w = c.clientWidth, h = c.clientHeight;
      c.width = w * k; c.height = h * k;
      g.scale(k, k);
      if (!frames) return;
      const inset = (matchMedia('(pointer: coarse)').matches ? 15 : 11) / 2; // half the playhead
      const x = (f) => inset + f / frames * (w - inset * 2);
      const by = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find((n) => n / frames * w > 44) ?? frames;
      const fine = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].find((n) => n / frames * w > 5 && by % n === 0) ?? by;
      g.font = '11px system-ui, sans-serif';
      g.strokeStyle = g.fillStyle = getComputedStyle(root).getPropertyValue('--soft');
      for (let f = 0; f <= frames; f += fine) {
        const big = f % by === 0, px = Math.round(x(f)) + 0.5;
        g.globalAlpha = big ? 0.9 : 0.35;
        g.beginPath(); g.moveTo(px, h); g.lineTo(px, h - (big ? 9 : 5)); g.stroke();
        if (big) { g.textAlign = f === 0 ? 'left' : x(f) > w - 16 ? 'right' : 'center'; g.fillText(f, f === 0 ? 3 : x(f) > w - 16 ? w - 3 : px, h - 13); }
      }
    }
    const off = [stage.on('model', fill), stage.on('clip', () => { if ($('clips').options.length === stage.model.clips.length) clip(); }), stage.on('time', time), stage.on('play', play)];
    const watch = new ResizeObserver(drawRuler);
    watch.observe($('track'));
    $('speed').value = stage.speed;
    fill();
    play();
    return {
      el: root,
      shown() { stage.attend('time', true); time(); }, hidden: () => stage.attend('time', false),
      keys: [
        { keys: [' ', 'ArrowUp'], show: 'Space', label: 'Play or pause', do: toggle },
        { keys: ['ArrowLeft'], show: 'Left', label: 'One frame back', do: () => stage.step(-1) },
        { keys: ['ArrowRight'], show: 'Right', label: 'One frame on', do: () => stage.step(1) },
      ],
      dispose() { off.forEach((f) => f()); watch.disconnect(); },
    };
  },
};
