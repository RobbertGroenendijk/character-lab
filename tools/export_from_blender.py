"""Export a character .blend to an Unreal-ready FBX.

    blender -b characters/<name>/source/<name>.blend -P tools/export_from_blender.py -- characters/<name>/export/SK_<Name>.fbx

Exports the armature and the meshes skinned to it, with all actions. All modifiers are applied in the FBX only, never
in the .blend. Faces stay as they are, quads included. Add --level 1 (or 0) for a lighter mesh: it caps Subdivision.
Same FBX settings as characters/clay/build/build_character.py.
"""
import bpy, math, os, sys

if '--' not in sys.argv:
    sys.exit('Give the output path after --')
out = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
os.makedirs(os.path.dirname(out), exist_ok=True)

rigs = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
if len(rigs) != 1:
    sys.exit('Expected one armature in the scene, found %d' % len(rigs))
rig = rigs[0]
rig.name = 'Armature'  # Unreal skips a parent with this exact name instead of adding a bone
skinned = [o for o in bpy.context.scene.objects if o.type == 'MESH'
           and any(m.type == 'ARMATURE' and m.object == rig for m in o.modifiers)]
if not skinned:
    sys.exit('No mesh has an Armature modifier pointing at the rig')

level = int(sys.argv[sys.argv.index('--level') + 1]) if '--level' in sys.argv else None
bpy.context.scene.frame_set(bpy.context.scene.frame_start)
for o in skinned:
    for m in o.modifiers:
        if m.type == 'SUBSURF':
            m.levels = m.render_levels if level is None else min(level, m.render_levels)
        if m.type in ('ARMATURE', 'EDGE_SPLIT'):  # keep the surface welded; sharp edges are marked below
            m.show_viewport = False
dep = bpy.context.evaluated_depsgraph_get()
dep.update()
flat = {o: bpy.data.meshes.new_from_object(o.evaluated_get(dep), preserve_all_data_layers=True, depsgraph=dep) for o in skinned}
for o, me in flat.items():  # one plain mesh each, so the animation exports quickly
    for m in list(o.modifiers):
        if m.type != 'ARMATURE':
            o.modifiers.remove(m)
    if any(m.type == 'NODES' for m in o.modifiers) is False and len(me.polygons) and me.polygons[0].use_smooth:
        me.set_sharp_from_angle(angle=math.radians(35))
    o.data = me

for o in bpy.context.scene.objects:
    o.select_set(False)
for o in [rig, *skinned]:
    o.hide_set(False)
    o.select_set(True)

bpy.ops.export_scene.fbx(
    filepath=out, use_selection=True, object_types={'ARMATURE', 'MESH'},
    apply_scale_options='FBX_SCALE_ALL', axis_forward='-Z', axis_up='Y',
    mesh_smooth_type='FACE', colors_type='SRGB', add_leaf_bones=False,
    primary_bone_axis='Y', secondary_bone_axis='X', armature_nodetype='NULL',
    bake_anim=True, bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
    bake_anim_use_all_actions=True, bake_anim_force_startend_keying=True,
    bake_anim_step=1.0, bake_anim_simplify_factor=0.0)
print('exported', out)
