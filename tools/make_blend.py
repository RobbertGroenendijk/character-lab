"""Build an editable .blend from a character's FBX. Runs in Blender 4.2 or newer.

    blender -b --factory-startup -P tools/make_blend.py -- Vigil            # one character from characters/catalog.json
    blender -b --factory-startup -P tools/make_blend.py -- Vigil --test out # also writes test renders and numbers to out/

Writes characters/<...>/source/<name>.blend: one object per part, sorted into collections, skinned to one armature,
with the idle as an action, node materials, packed textures, lights and a camera. Metres, Z up.
Rebuilding overwrites the file, so save your own edits under another name.
"""
import bpy, json, math, os, sys
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
name = args[0]
test = args[args.index('--test') + 1] if '--test' in args else None
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
row = next(r for r in json.load(open(os.path.join(ROOT, 'characters', 'catalog.json'))) if r['Name'] == name)
fbx = os.path.abspath(os.path.join(ROOT, 'characters', row['Fbx']))
home = os.path.dirname(os.path.dirname(fbx))

# ---------------------------------------------------------------- import
bpy.ops.wm.read_factory_settings(use_empty=False)
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
scene = bpy.context.scene
scene.render.fps = 30
bpy.ops.import_scene.fbx(filepath=fbx, automatic_bone_orientation=True, ignore_leaf_bones=False, use_custom_normals=True)
rigs = [o for o in scene.objects if o.type == 'ARMATURE']
meshes = [o for o in scene.objects if o.type == 'MESH']
assert len(rigs) == 1 and meshes, 'expected one armature, found %d' % len(rigs)
rig = rigs[0]
print('import: rig scale', tuple(rig.scale), 'parent', rig.parent, 'meshes', len(meshes))

# The importer joins a bone to its parent when they touch, and a joined bone ignores its own movement: undo that
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
joined = [b.name for b in rig.data.edit_bones if b.use_connect]
for b in rig.data.edit_bones:
    b.use_connect = False
bpy.ops.object.mode_set(mode='OBJECT')
print('bones set free:', joined)

# ---------------------------------------------------------------- real metres: move the scale out of the objects
def motion():
    """Where every bone is in the world, at nine moments of the clip."""
    a, b = rig.animation_data.action.frame_range
    rows = []
    for i in range(9):
        scene.frame_set(int(round(a + (b - a) * i / 8)))
        bpy.context.view_layer.update()
        rows.append([rig.matrix_world @ p.head for p in rig.pose.bones])
    return rows


def apart(x, y):
    return max((p - q).length for u, v in zip(x, y) for p, q in zip(u, v))


before = motion()
scene.frame_set(0)
bpy.ops.object.select_all(action='DESELECT')
for o in [rig, *meshes]:
    o.select_set(True)
bpy.context.view_layer.objects.active = rig
s = rig.matrix_world.to_scale().x
rig.data.pose_position = 'REST'
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
rig.data.pose_position = 'POSE'


def curves(action):
    if hasattr(action, 'fcurves'):
        return list(action.fcurves)
    return [f for l in action.layers for st in l.strips for b in st.channelbags for f in b.fcurves]


if apart(before, motion()) > 1e-4:  # some versions leave the keys in the old scale
    for f in [f for a in bpy.data.actions for f in curves(a)]:
        if f.data_path.startswith('pose.bones') and f.data_path.endswith('.location'):
            for k in f.keyframe_points:
                k.co.y *= s
                k.handle_left.y *= s
                k.handle_right.y *= s
error = apart(before, motion())
print('motion differs from the FBX by at most %.6f m' % error)
assert error < 1e-4, 'the animation changed while converting to metres'
for a in bpy.data.actions:
    a.name = 'Idle' if 'idle' in a.name.lower() else a.name
    a.use_fake_user = True
act = rig.animation_data.action
a, b = act.frame_range
scene.frame_start, scene.frame_end = int(round(a)), int(round(b)) - 1  # the last key equals the first
rig.name = 'Armature'  # Unreal skips a parent with this name instead of adding a bone
rig.data.name = name + '_Rig'
rig.data.display_type = 'STICK'
rig.show_in_front = True

# ---------------------------------------------------------------- materials
images = {}
folder = os.path.join(home, 'export', 'textures')
for key, suffix in (('color', 'BaseColor'), ('normal', 'Normal'), ('glow', 'Emissive')):
    p = os.path.join(folder, 'T_%s_%s.jpg' % (name, suffix))
    if os.path.exists(p):
        im = bpy.data.images.load(p)
        if key == 'normal':
            im.colorspace_settings.name = 'Non-Color'
        im.pack()
        images[key] = im
palette = os.path.join(folder, 'T_%s_Machinery.png' % name)  # machine parts have a small texture of their own
palette = bpy.data.images.load(palette) if os.path.exists(palette) else None
if palette:
    palette.pack()
for mat in {x.material for o in meshes for x in o.material_slots if x.material}:
    old = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    color = tuple(old.inputs['Base Color'].default_value)
    rough = old.inputs['Roughness'].default_value
    had = any(n.type == 'TEX_IMAGE' for n in mat.node_tree.nodes)
    ec = tuple(old.inputs['Emission Color'].default_value)
    es = old.inputs['Emission Strength'].default_value if max(ec[:3]) > 0 else 0
    t = mat.node_tree
    t.nodes.clear()
    out = t.nodes.new('ShaderNodeOutputMaterial'); out.location = (500, 0)
    p = t.nodes.new('ShaderNodeBsdfPrincipled'); p.location = (200, 0)
    t.links.new(p.outputs['BSDF'], out.inputs['Surface'])
    p.inputs['Base Color'].default_value = color
    p.inputs['Roughness'].default_value = min(max(rough, .28), .85)
    glowing = 'glow' in mat.name.lower()
    if glowing:
        p.inputs['Emission Color'].default_value = ec if max(ec[:3]) > 0 else color
        p.inputs['Emission Strength'].default_value = 4
    if had and images:
        p.inputs['Roughness'].default_value = .5 if 'Armor' in mat.name else .6
        p.inputs['Metallic'].default_value = .85 if 'Metal' in mat.name else 0
        mine = {'color': palette} if palette and 'Machinery' in mat.name else images
        for i, (key, im) in enumerate(mine.items()):
            n = t.nodes.new('ShaderNodeTexImage'); n.image = im; n.location = (-420, 300 - 300 * i)
            if key == 'color':
                t.links.new(n.outputs['Color'], p.inputs['Base Color'])
            elif key == 'normal':
                nm = t.nodes.new('ShaderNodeNormalMap'); nm.location = (-100, -100)
                t.links.new(n.outputs['Color'], nm.inputs['Color'])
                t.links.new(nm.outputs['Normal'], p.inputs['Normal'])
            else:
                t.links.new(n.outputs['Color'], p.inputs['Emission Color'])
                p.inputs['Emission Strength'].default_value = 3
    mat.diffuse_color = color
for im in list(bpy.data.images):
    if im.users == 0 or (images and im not in images.values() and im != palette and im.type == 'IMAGE'):
        bpy.data.images.remove(im)

# ---------------------------------------------------------------- collections
top = bpy.data.collections.new(name)
scene.collection.children.link(top)
groups = {}


def put(o, group):
    if group not in groups:
        groups[group] = bpy.data.collections.new('%s %s' % (name, group))
        top.children.link(groups[group])
    for c in list(o.users_collection):
        c.objects.unlink(o)
    groups[group].objects.link(o)


put(rig, 'Rig')
for o in meshes:
    o.data.name = o.name
    put(o, 'Armour' if o.name.startswith('Armor') else 'Body')
for o in list(scene.objects):
    if o.type == 'EMPTY' and not o.children:
        bpy.data.objects.remove(o)

# ---------------------------------------------------------------- stage
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo, hi = (Vector([f(p[i] for p in pts) for i in range(3)]) for f in (min, max))
mid, tall = (lo + hi) / 2, hi.z - lo.z
stage = bpy.data.collections.new('Stage')
scene.collection.children.link(stage)


def aim(o, at, target):
    o.location = at
    o.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
    stage.objects.link(o)


size = max(tall, hi.x - lo.x, hi.y - lo.y)
cam = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera'))
cam.data.lens = 60
aim(cam, mid + Vector((.55, -2.3, .25)) * size, mid)
scene.camera = cam
for n, at, w, e in (('Key', (-1.0, -1.4, 1.3), .9, 95), ('Fill', (1.6, -1.0, .5), 1.2, 32), ('Rim', (.6, 1.6, 1.2), .8, 110)):
    l = bpy.data.lights.new(n, 'AREA')
    l.size, l.energy = w * size, e * size * size
    aim(bpy.data.objects.new(n, l), mid + Vector(at) * size, mid)
world = scene.world or bpy.data.worlds.new('World')
scene.world = world
world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
bg.inputs[0].default_value, bg.inputs[1].default_value = (.05, .05, .055, 1), 1
scene.unit_settings.system, scene.unit_settings.scale_length = 'METRIC', 1
for screen in bpy.data.screens:
    for area in screen.areas:
        for sp in area.spaces:
            if sp.type == 'VIEW_3D':
                sp.shading.type = 'MATERIAL'
                sp.region_3d.view_location = mid
                sp.region_3d.view_distance = 2.6 * size
bpy.ops.object.select_all(action='DESELECT')
scene.frame_set(scene.frame_start)
bpy.ops.outliner.orphans_purge(do_recursive=True)
out = os.path.join(home, 'source', name.lower() + '.blend')
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out), compress=True)
print('saved', out, round(os.path.getsize(out) / 1e6, 1), 'MB')

# ---------------------------------------------------------------- test, from the saved file
if test:
    os.makedirs(test, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(out))
    scene = bpy.context.scene
    dep = bpy.context.evaluated_depsgraph_get()
    parts = [o for o in scene.objects if o.type == 'MESH']
    rig = next(o for o in scene.objects if o.type == 'ARMATURE')
    info = dict(blender=bpy.app.version_string, meshes=len(parts), triangles=sum(len(p.vertices) - 2 for o in parts for p in o.data.polygons), bones=len(rig.data.bones),
                actions=[x.name for x in bpy.data.actions], frames=[scene.frame_start, scene.frame_end], fps=scene.render.fps, rig_scale=list(rig.scale),
                unskinned=[o.name for o in parts if not any(m.type == 'ARMATURE' and m.object for m in o.modifiers)], images=[(i.name, list(i.size), bool(i.packed_file)) for i in bpy.data.images if i.type == 'IMAGE'], poses={})
    n = scene.frame_end + 1 - scene.frame_start
    for f in (0, n // 4, n // 2, 3 * n // 4, n):
        scene.frame_set(scene.frame_start + f)
        dep.update()
        rows = {}
        for o in parts:
            e = o.evaluated_get(dep)
            m = e.to_mesh()
            q = [e.matrix_world @ v.co for v in m.vertices]
            rows[o.name] = [round(g(v[i] for v in q), 4) for g in (min, max) for i in range(3)]
            e.to_mesh_clear()
        info['poses'][f] = rows
        info.setdefault('joints', {})[f] = {b.name: [round(x, 5) for x in rig.matrix_world @ b.head] for b in rig.pose.bones}
    json.dump(info, open(os.path.join(test, name + '.json'), 'w'))
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 24, True
    scene.render.resolution_x, scene.render.resolution_y = 640, 800
    for tag, f in (('a', 0), ('b', n // 3)):
        scene.frame_set(scene.frame_start + f)
        scene.render.filepath = os.path.abspath(os.path.join(test, '%s_%s.png' % (name, tag)))
        bpy.ops.render.render(write_still=True)
