"""Export a character .blend to an Unreal-ready FBX.

    blender -b characters/<name>/source/<name>.blend -P tools/export_from_blender.py -- characters/<name>/export/SK_<Name>.fbx

Exports the armature and the meshes skinned to it, with all actions. All modifiers are applied in the FBX only, never
in the .blend. Faces stay as they are, quads included. Add --level 1 (or 0) for a lighter mesh: it caps Subdivision.
--budget 98000 stays under a number of triangles and gives the large plates the most; --viewer names parts for the web viewer.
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

option = lambda key: int(sys.argv[sys.argv.index(key) + 1]) if key in sys.argv else None
level, budget = option('--level'), option('--budget')
scene = bpy.context.scene
scene.frame_set(scene.frame_start)
group = lambda o: next((c.name.rsplit(' ', 1)[-1] for c in o.users_collection), '')
for o in skinned:
    for m in o.modifiers:
        if m.type in ('ARMATURE', 'EDGE_SPLIT', 'NODES'):  # keep the surface welded; sharp edges are marked below
            m.show_viewport = False


def plain(o):
    """The object with its modifiers applied, as a new mesh."""
    dep = bpy.context.evaluated_depsgraph_get()
    dep.update()
    return bpy.data.meshes.new_from_object(o.evaluated_get(dep), preserve_all_data_layers=True, depsgraph=dep)


tris = lambda me: sum(len(p.vertices) - 2 for p in me.polygons)


def variant(o, smooth, bevel):
    """One density of an object. Without Subdivision the points move onto the smooth surface, so it keeps its size."""
    sub = next((m for m in o.modifiers if m.type == 'SUBSURF'), None)
    old = None
    if sub:
        sub.levels = smooth
        if smooth == 0:
            sub.levels, rest = 1, [m for m in o.modifiers if m.show_viewport and m.type not in ('SUBSURF', 'MIRROR')]
            for m in rest:
                m.show_viewport = False
            me = plain(o)
            for m in rest:
                m.show_viewport = True
            old = [v.co.copy() for v in o.data.vertices]
            for v, w in zip(o.data.vertices, me.vertices):
                v.co = w.co
            o.data.update()
            bpy.data.meshes.remove(me)
            sub.levels = 0
    for m in o.modifiers:
        if m.type == 'BEVEL':
            m.show_viewport, m.segments = bevel, 1
    me = plain(o)
    if old:
        for v, c in zip(o.data.vertices, old):
            v.co = c
        o.data.update()
    return me


flat = {}
if budget:  # start with the lightest version of every part, then spend what is left where it shows most
    for o in skinned:
        o.hide_viewport = True
    options, use = {}, {}
    for o in skinned:
        o.hide_viewport = False
        kinds = {m.type for m in o.modifiers}
        list_ = [variant(o, 0, False)]
        if 'BEVEL' in kinds and group(o) == 'Armour':
            list_.append(variant(o, 0, True))
        if 'SUBSURF' in kinds:
            list_.append(variant(o, 1, False))
            if 'BEVEL' in kinds and group(o) == 'Armour':
                list_.append(variant(o, 1, True))
        o.hide_viewport = True
        options[o], use[o] = [(me, tris(me)) for me in list_], 0
    total = sum(x[0][1] for x in options.values())
    print('lightest version:', total, 'triangles', flush=True)
    weight = {'Armour': 1.0, 'Inside': .22}
    while True:
        best = None
        for o, x in options.items():
            for k in range(use[o] + 1, len(x)):
                cost = x[k][1] - x[use[o]][1]
                if cost > 0 and total + cost <= budget:
                    gain = max(o.dimensions) * weight.get(group(o), .3) * (k - use[o]) / cost
                    if best is None or gain > best[0]:
                        best = (gain, o, k, cost)
        if not best:
            break
        _, o, k, cost = best
        use[o], total = k, total + cost
    for o, x in options.items():
        flat[o] = x[use[o]][0]
    if total > budget:  # still too much: thin out the inside and the details
        soft = [o for o in skinned if group(o) in ('Inside', 'Details')]
        ratio = max(.15, 1 - (total - budget * .985) / sum(tris(flat[o]) for o in soft))
        for o in soft:
            t = bpy.data.objects.new('thin', flat[o])
            scene.collection.objects.link(t)
            t.modifiers.new('d', 'DECIMATE').ratio = ratio
            flat[o] = plain(t)
            bpy.data.objects.remove(t)
        print('thinned the inside and details to', round(ratio, 2))
    print('exported version:', sum(tris(me) for me in flat.values()), 'triangles;', 'steps used', [sum(u == k for u in use.values()) for k in range(4)])
    print('quads: %.0f%%' % (100 * sum(len(p.vertices) == 4 for me in flat.values() for p in me.polygons) / sum(len(me.polygons) for me in flat.values())))
    for o in skinned:
        o.hide_viewport = False
else:
    for o in skinned:
        for m in o.modifiers:
            if m.type == 'SUBSURF':
                m.levels = m.render_levels if level is None else min(level, m.render_levels)
    flat = {o: plain(o) for o in skinned}
for o, me in flat.items():  # one plain mesh each, so the animation exports quickly
    for m in list(o.modifiers):
        if m.type != 'ARMATURE':
            o.modifiers.remove(m)
        else:
            m.show_viewport = True
    if len(me.polygons) and me.polygons[0].use_smooth:
        me.set_sharp_from_angle(angle=math.radians(50 if budget else 35))
    o.data = me
    if budget:  # at most four bones on a point, as games expect
        for v in me.vertices:
            w = sorted(((g.weight, g.group) for g in v.groups if g.weight > 0), reverse=True)
            if len(w) > 4:
                for x, g in w[4:]:
                    o.vertex_groups[g].remove([v.index])
                t = sum(x for x, g in w[:4])
                for x, g in w[:4]:
                    o.vertex_groups[g].add([v.index], x / t, 'REPLACE')
    if '--viewer' in sys.argv:  # the viewer takes off everything that is called Armor_
        o.name = ('Body_' if group(o) == 'Inside' else 'Armor_') + o.name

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
    bake_anim_step=1.0,
    bake_anim_simplify_factor=.01 if budget else 0.0)  # leaves out channels that never move: far smaller with many parts
print('exported', out)
