# Character lab

Rigged characters made in Blender and Houdini, exported as FBX for Unreal Engine, with a web viewer to check them.

## Layout

```
characters/
  catalog.json            list of characters the viewer shows
  <name>/source/          .blend and .hip files
  <name>/export/          SK_<Name>.fbx, plus textures if any
  <name>/build/           scripts that generate the character, if any
viewer/                   web viewer (Three.js, no build step, no install)
  app.js                  which modes, windows and services there are
  shell/                  modes, menus, docking windows and shortcuts; knows nothing about 3D
  inspector/              the model inspector: stage, viewport, attributes, display options, timeline
  textures/               the texture inspector: images, texture, list, details
  page.js, index.html     this website; embed.html shows the viewer inside another page
tools/
  validate_fbx.py         checks skeleton, skin weights and names
  build_site.py           assembles the site
  attribute_sample.py     makes the test shape for the Attributes view
  export_from_blender.py  .blend to FBX with the right settings
  game_fbx.py             .blend to a light FBX for the engine
```

## Run the viewer

```bash
python3 tools/build_site.py --serve
```

Open http://localhost:8000. **File > Open model** loads a file from your computer without adding it to the repo.

## The viewport

Laid out like Houdini and Unreal: the mode, the character list and the File, Window and Help menus in the top bar, camera
and shading buttons in the viewport, the timeline at the bottom.

| Key | Does | Key | Does |
|---|---|---|---|
| 1, 2, 3, 4 | Perspective, top, front, right | Space or Up | Play, pause |
| W | Wireframe on or off | Left, Right | One frame back or on |
| G | Grid on or off | F or H | Frame the model |
| D | Display options | O | Open model |
| ? | List of shortcuts | | |

Display options hold the background (colour, gradient or HDRI), the environment light, key light, exposure, tone mapping, shadows,
guides and field of view. The browser remembers them. Load your own panorama as `.hdr`, `.exr`, `.jpg` or `.png`, or drop
it on the viewport. The code is in `viewer/inspector/display.js`.

### Windows

**+** in a tab bar or the Window menu opens a window. Drag it by its tab: to an edge to dock it, on another tab bar to share its place, or
over the middle of the viewport to let it float. Pull the lines between windows to resize them. The browser remembers the arrangement of
every mode, and **Window > Reset layout** restores the first one. In a narrow space, such as a phone, windows share one stack under the viewport.

### File formats

**File > Open model** or a drop on the viewport opens FBX, glTF and GLB (also with Draco, Meshopt or KTX2 compression), OBJ, Collada, STL,
PLY (meshes and point clouds) and 3MF. Choose or drop textures, `.bin` and `.mtl` files together with the model; a whole folder can be dropped.
OBJ, STL and PLY do not say what unit they use, so sizes are given in units. Readers load when first needed, from `viewer/inspector/formats.js`.

## Attributes

The Attributes view lists everything stored on the geometry and shows it on the model. Files you open stay in the browser. FBX is read
completely, as below. For the other formats it shows what the reader passes on, including custom glTF attributes and PLY properties by name.

- User data: attributes a program wrote itself, listed first under the names in the file (`UserDataName`)
- Colours, UVs, normals, tangents, materials, smoothing, creases, holes, polygon groups and any other layer
- Skin weights, blend shapes, custom object properties, and point, corner and face numbers

Visualisers are ramp (with a range you can set), by value, colour, lines, checker, length and single parts. Tap the model to
read the stored value. `v.x`, `v.y`, `v.z` written as three attributes are also offered as one vector `v`.

What ends up in the file depends on the program that exports it. "Test shape" in the menu carries one attribute of every sort,
made by `tools/attribute_sample.py`. The reader is `viewer/inspector/attributes.js`.

## Texture inspector

Lists every image on the model with its slots and materials, and opens image files by themselves: PNG, JPEG, WebP, AVIF, BMP, GIF, TGA, HDR, EXR and KTX2.

- **Texture**: pan, zoom to single pixels, look at one channel or at transparency, repeat the image, and lay the UVs of the model over it.
  Point at or tap a pixel to read its value, as stored in the file: 0 to 255, or the real number for HDR and EXR. HDR images get an exposure slider
- **Texture details**: size, format, colour space, memory, the materials that use it, and the range and spread of every channel
- **Show on the model** puts the image on the model without light. An image you opened yourself goes on the whole model

| Key | Does | Key | Does |
|---|---|---|---|
| R, G, B, A | One channel | C | All colours |
| U | UVs of the model | T | Repeat |
| M | Show on the model | F | Fit in the window |
| I | Open image | | |

When two windows use the same key, the one under the mouse gets it.

## Modes, modules and services

The program is built like Houdini's desktops and panes.

- A **mode** is a task with a layout to start from, menus and shortcuts. There are two: *Model inspector* and *Texture inspector*.
- A **module** is a kind of window. Every mode can open every module.
- A **service** is something modules share. The `stage` service holds the model, camera and playback, so all windows follow the same model. `images` holds the textures.

Only what is on show works. The 3D view draws when something changes, an animation plays only while a timeline is on show, and a service
sleeps when no open window of the current mode needs it: outside the texture inspector `images` stops and frees its graphics memory.

To add a module, make an object and list it in `viewer/app.js`:

```js
export const notes = {
  id: 'notes', title: 'Notes',
  many: true,                              // optional: allow more than one
  create(shell) {
    const stage = shell.use('stage'), box = document.createElement('div');
    const off = stage.on('model', (m) => { box.textContent = m.title; });
    return {
      el: box,                             // the only part that is needed
      keys: [{ keys: ['n'], show: 'N', label: 'Say hello', do() {} }],
      opened() {}, closed() {},            // the window opened or closed
      shown() {}, hidden() {},             // it came into sight or left it: do work only in between
      dispose: off,                        // the window is gone for good
    };
  },
};
```

A mode is as short. `layout` is plain data, described at the top of `viewer/shell/windows.js`:

```js
const review = {
  id: 'review', title: 'Review',
  main: 'viewport',                        // fills the space the others leave
  footer: 'timeline',                      // stays along the bottom
  layout: { tree: { dir: 'row', kids: [{ tabs: ['viewport'] }, { tabs: ['notes'], size: 290 }] } },
  create: (shell) => ({ menus: [], keys: [] }),
};
```

## Embed it in another program

The viewer fills any element, also a small one, and lives in a shadow root: its styles and ids do not touch the page around it, and theirs
do not touch it. Shortcuts work only while it has the focus. More than one can be on a page. `viewer/embed.html` is a working example.

```html
<script type="importmap">
{ "imports": { "three": "./viewer/vendor/three/build/three.module.min.js", "three/addons/": "./viewer/vendor/three/addons/" } }
</script>
<div id="here" style="width: 800px; height: 600px"></div>
<script type="module">
  import { createApp } from './viewer/app.js';
  const app = await createApp(document.querySelector('#here'), { mode: 'inspector', modules: [], modes: [] });
  app.model.on('model', (m) => console.log(m.title));
  await app.model.openUrl('robot.glb');    // or openFiles([...]) with File objects
  app.open('attributes');                  // close, toggle, setMode, dispose
  app.model.redraw();                      // after changing the 3D scene yourself
</script>
```

| Option | Does |
| --- | --- |
| `catalog` | Address of a `catalog.json`, for the list of characters |
| `modes`, `modules`, `services` | Your own, next to the ones here |
| `mode`, `modeMenu` | The first mode; whether the menu with modes shows |
| `store` | A name under which the browser remembers layouts and settings. Left out, nothing is kept |
| `keys` | `'page'` lets shortcuts work when nothing has the focus, for a page of its own |

Set `--accent`, `--bar`, `--panel`, `--raised`, `--field`, `--lift`, `--well`, `--line`, `--ink` or `--soft` on the element to match your own colours.
A desktop program can show `index.html` in a web view and drive it through `window.app`, which is the same object. The files have to come
from a web server or the program's own scheme: browsers do not load modules from `file://`.

## Which tool for what

| Work | Tool |
| --- | --- |
| Sculpting, hand-made shapes, retopology | Blender |
| Anything procedural: generated shapes, variations, scattering, simulated detail | Houdini |
| Rigging and weights | Blender for simple hand-placed rigs, Houdini KineFX for procedural or reusable ones |

When a character uses both, pass the model from Blender to Houdini as FBX or USD, and export the final FBX from
whichever tool holds the final rig. Keep both source files in `source/`.

Houdini Apprentice cannot export FBX. Indie, Core and FX can.

## Add a character

1. Save the source files in `characters/<name>/source/`.
2. Export `characters/<name>/export/SK_<Name>.fbx` as binary FBX, containing mesh, skeleton and animations.
3. Run `python3 tools/validate_fbx.py characters/<name>/export/SK_<Name>.fbx`.
4. Add a row to `characters/catalog.json`. `Name` must be unique.

### Folders

Characters can sit in folders, as deep as you like: `characters/creatures/small/<name>/export/SK_<Name>.fbx`.
The viewer's character menu shows the same folders. To move a character, move its folder and update `Fbx` in the catalog.

### Rules the checker enforces

- One root bone, unique bone names
- Every vertex weighted, at most 8 bones per vertex (the web viewer shows the strongest 4)
- Every mesh skinned

It also warns about missing UVs, leftover scale and weights that do not add up to 1.

### Characters generated in code

`characters/mechanical/` holds a family of mechanical characters: cable insides, separate white armour.
Each is built by its own script and needs only Python with numpy and scipy:

```bash
python3 characters/mechanical/harrow/build/build.py
python3 characters/mechanical/auroch/build/build.py
python3 characters/mechanical/vigil/build/build.py      # also needs Pillow; bakes textures, takes about two minutes
```

The normal build is light enough for games (Harrow: under 100,000 triangles). Add `--high` for the same model at full
detail, written next to it as `SK_<Name>_High.fbx` and kept out of Git.

- `tools/mech/kit.py` has the building blocks: cable bundles, small parts, hoses, curved shells, flat sheets, fins
- `tools/sculpt.py` sculpts a character from solid volumes and bakes colour, normal and emissive textures (used by Vigil).
  Armour is made with `plate()`, `ridge()`, `raised()` and `Mark('cut', ...)`; dark machinery with `greeble()`.
  Textures are inside the FBX and also in `export/textures`. The normal map is OpenGL style: in Unreal, tick Flip Green Channel on it
- `tools/mech/fuse.py` melts a character's cables into one solid mesh (used by Auroch)
- `tools/mech/motion.py` bakes a looping animation and keeps the feet planted
- `tools/fbx_writer.py` writes the FBX (centimetres, Y up, +Z forward)

Every armour piece is its own mesh, named `Armor_...`, bound to one bone. The kit has two kinds: `shell` makes thick curved
plates with crisp edges, panel gaps and slits, and `layers` covers a surface with several of them over each other (Harrow uses these), `skin` makes thin flat sheets that lap over each other. The insides are `Inner_Cables` and
`Inner_Parts`. That keeps armour and inside apart in Unreal.

**In Houdini:** use the FBX Character Import SOP and keep Convert Units on. It gives the mesh, the rest skeleton and
the animated skeleton; feed those to a Joint Deform SOP to see it move. **In Unreal:** these files are already in
centimetres, so leave Convert Scene Unit off.

## Publish

In the GitHub repo, set **Settings > Pages > Source** to **GitHub Actions**. Every push to `main` then checks the
characters and publishes the viewer. A file that fails the check stops the publish.

GitHub refuses files over 100 MB. If a source scene gets close, move that file type to Git LFS.

## Blender files

Every character has a `.blend` in its `source` folder (Blender 4.5 or newer). Harrow, Auroch and Vigil are modelled as low
quad meshes with live modifiers:

- plates: Subdivision, Solidify, Bevel, Boolean (cut-outs), Mirror, Armature. Loops follow the crests and carry creases
- limbs, neck and cables: rings of quads
- panel lines, prints, bolts and lights: small meshes in the Details and Lights collections, next to their plate
- the shapes that cut the openings are in the hidden Cutters collection: move one and the opening moves along

Subdivision shows level 1 while you work and renders at level 2. To build them again from the design (this overwrites the
`.blend`, so save your own edits under another name):

```
python3 tools/cages.py Vigil /tmp/Vigil.json
blender -b characters/mechanical/vigil/source/vigil.blend -P tools/model_blend.py -- /tmp/Vigil.json
```

FBX with quads for Houdini or Unreal. Modifiers are applied in the FBX only; `--level 0`, `1` or `2` sets the density:

```
blender -b characters/mechanical/vigil/source/vigil.blend -P tools/export_from_blender.py -- SK_Vigil.fbx --level 1
```

The `SK_<Name>_Quads.fbx` files in the viewer are the light version for the engine, made by `game_fbx.py`. It gives every plate
an even density, more only where the shape needs it, removes faces that can never be seen, and lays panel lines and openings
on the plates as flat dark shapes. In the .blend file the openings are still real cut-outs. `slim_fbx.py` then removes empty links.

```
blender -b characters/mechanical/vigil/source/vigil.blend -P tools/game_fbx.py -- characters/mechanical/vigil/export/SK_Vigil_Quads.fbx
python3 tools/slim_fbx.py characters/mechanical/vigil/export/SK_Vigil_Quads.fbx
```

`tools/make_blend.py` turns a finished FBX into a `.blend` as it is; the rigs come from there.

## Rampart

Rampart (283,000 triangles) has its own hard-surface kit. `tools/mech/hard.py` draws plates as polygons on a body volume and
gives them chamfers, sloping borders, seams, raised panels and recessed openings; it also makes pistons, joint discs and cables.
`tools/mech/paint.py` bakes contact shadows, bolts, engraved lines and wear into one colour and one normal map for the plates.
All machine parts share a small palette texture. The design is in `characters/mechanical/rampart/build/`:

```
python3 characters/mechanical/rampart/build/build.py             # full, about two minutes
python3 characters/mechanical/rampart/build/build.py --preview   # plain colours, seconds
```

In Unreal, tick **Flip Green Channel** on `T_Rampart_Normal`, and set Metallic to about 0.85 on `M_Machinery_Metal`.

## Citadel, Corvid and Warden

These three use Rampart's kit through `tools/mech/frame.py`, which adds the shared skeleton, hands, ribbed and cloth bodies,
cable work, idle and export. Each design is one file: `characters/mechanical/<name>/build/build.py` (add `--preview` for plain colours).
Citadel (213,000 triangles) has rounded shells, Corvid (214,000) stands in a crouch, Warden (149,000) wears plates over folded cloth.
In Unreal, treat their normal maps and the `M_Machinery_Metal` material as described for Rampart. Warden has no metal parts.

## Herald and Mastiff

Two new designs in one shared style, made from ideas of the others. Herald (181,000 triangles) walks on two spring-heeled legs and carries
a shield on its left shoulder only. Mastiff (203,000) walks on four. Its 30 bones include a jaw and a tail; the front legs are called
upperarm, lowerarm, hand and fingers, the hind legs thigh, calf, foot and toe. `Rig.chain()` in `tools/mech/frame.py` makes such a skeleton,
and `Rig.export(planted=...)` keeps any set of legs on the ground during the idle.

## Unreal

Import `SK_<Name>.fbx` as a skeletal mesh with a new skeleton, and turn on **Convert Scene Unit** for files from Blender, which
are in metres and Unreal works in centimetres.

`catalog.json` is an array of flat rows with a `Name` key, the shape Unreal's DataTable JSON import expects. For the Unreal version
of the viewer, make a struct with the same fields and import the file as a DataTable.
Weight and wireframe views already exist in Unreal's Skeletal Mesh editor, so the port mainly needs the character
picker, the animation controls and the stage.

## Third-party code

`viewer/vendor/three` is Three.js r177, MIT licence. `FBXLoader.js` has a few lines marked `character-lab`: it remembers which FBX corner
every vertex came from, for the Attributes view.

The panoramas in `viewer/hdri` (Royal Esplanade, Venice Sunset, Quarry 01 and Moonless Golf) are from [Poly Haven](https://polyhaven.com), CC0.
