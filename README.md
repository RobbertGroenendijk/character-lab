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
tools/
  validate_fbx.py         checks skeleton, skin weights and names
  build_site.py           assembles the site
  export_from_blender.py  .blend to FBX with the right settings
```

## Run the viewer

```bash
python3 tools/build_site.py --serve
```

Open http://localhost:8000. **Open FBX** loads a file from your computer without adding it to the repo.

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

## Publish

In the GitHub repo, set **Settings > Pages > Source** to **GitHub Actions**. Every push to `main` then checks the
characters and publishes the viewer. A file that fails the check stops the publish.

GitHub refuses files over 100 MB. If a source scene gets close, move that file type to Git LFS.

## Unreal

Import `SK_<Name>.fbx` as a skeletal mesh with a new skeleton, and turn on **Convert Scene Unit**: files from Blender
are in metres and Unreal works in centimetres.

`catalog.json` is an array of flat rows with a `Name` key, the shape Unreal's DataTable JSON import expects. For the Unreal version
of the viewer, make a struct with the same fields and import the file as a DataTable.
Weight and wireframe views already exist in Unreal's Skeletal Mesh editor, so the port mainly needs the character
picker, the animation controls and the stage.

## Third-party code

`viewer/vendor/three` is Three.js r177, MIT licence.
