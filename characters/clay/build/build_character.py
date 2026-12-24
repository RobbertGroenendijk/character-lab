"""
Builds the green clay character in Blender: mesh, armature, skin weights,
materials and four actions (Idle, Walk, Run, Blink). Exports FBX + saves .blend.

Run:
  python3 characters/clay/build/make_clay_mesh.py clay_dense.npz        # numpy + scikit-image
  blender -b --factory-startup -P characters/clay/build/build_character.py -- characters/clay clay_dense.npz
Tested with Blender 4.2 LTS.

Geometry/pose maths is written in a Y-up, +Z-forward frame (same as three.js)
and converted to Blender's Z-up, -Y-forward frame with C = Rx(90deg).
"""
import bpy, sys, os, math
from mathutils import Matrix, Vector

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else '.'
for d in ('source', 'export'):
    os.makedirs(os.path.join(OUT, d), exist_ok=True)
TAU = math.tau

def rx(a): return Matrix.Rotation(a, 3, 'X')
def ry(a): return Matrix.Rotation(a, 3, 'Y')
def rz(a): return Matrix.Rotation(a, 3, 'Z')
def euler3(x, y, z): return rx(x) @ ry(y) @ rz(z)  # three.js 'XYZ' order
C = rx(math.pi / 2)  # (x, y, z) -> (x, -z, y)

import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import character_def as cd

DENSE = sys.argv[sys.argv.index('--') + 2] if len(sys.argv) > sys.argv.index('--') + 2 else 'clay_dense.npz'
VOXEL_SIZE = 0.03  # ~ quad edge length in metres

def M3(a): return Matrix([list(r) for r in a])
def V(a): return Vector([float(x) for x in a])

BONES, NAMES, REST = cd.BONES, cd.NAMES, cd.REST
ARM_UP, ARM_LO = cd.ARM_UP, cd.ARM_LO

def js_frames(rots, hips_y=cd.HIPS_Y):
    F, P = cd.frames(rots, hips_y)
    return {k: M3(v) for k, v in F.items()}, {k: V(v) for k, v in P.items()}

F0, P0 = js_frames(REST)

# ---------------------------------------------------------------- small rigid parts (eyes, lids)
verts, faces, fmat, vweights = [], [], [], []
MAT_CLAY, MAT_EYE, MAT_PUPIL = 0, 1, 2

def add_grid(rows, centers, wfun, mat):
    ids = []
    for ring in rows:
        if all((p - ring[0]).length < 1e-7 for p in ring):
            i = len(verts); verts.append(ring[0]); vweights.append(wfun(ring[0]))
            ids.append([i] * len(ring))
        else:
            row = []
            for p in ring:
                row.append(len(verts)); verts.append(p); vweights.append(wfun(p))
            ids.append(row)
    n = len(rows[0])
    for r in range(len(rows) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            f = []
            for i in (ids[r][k], ids[r][k2], ids[r + 1][k2], ids[r + 1][k]):
                if i not in f: f.append(i)
            if len(f) < 3: continue
            a, b, c = (verts[i] for i in f[:3])
            ctr = sum((verts[i] for i in f), Vector()) / len(f)
            if (b - a).cross(c - a).dot(ctr - (centers[r] + centers[r + 1]) / 2) < 0: f.reverse()
            faces.append(f); fmat.append(mat)

def euler3(x, y, z): return M3(cd.euler3(x, y, z))

def add_ellipsoid(bone, pos, scale, rot=(0, 0, 0), mat=MAT_CLAY, radius=1.0, phi_max=math.pi, lat=12, lon=20):
    Fb, Pb = F0[bone], P0[bone]
    Rp = euler3(*rot)
    center = Pb + Fb @ Vector(pos)
    rows = []
    for i in range(lat + 1):
        phi = phi_max * i / lat
        ring = []
        for k in range(lon):
            th = TAU * k / lon
            d = Vector((math.sin(phi) * math.cos(th), math.cos(phi), math.sin(phi) * math.sin(th))) * radius
            ring.append(Pb + Fb @ (Vector(pos) + Rp @ Vector((d.x * scale[0], d.y * scale[1], d.z * scale[2]))))
        rows.append(ring)
    add_grid(rows, [center] * len(rows), lambda p: {bone: 1.0}, mat)

for s, sx in (('L', 1), ('R', -1)):
    # eyeball sits in a socket carved into the clay (see character_def.clay_sdf)
    add_ellipsoid('head', cd.EYE_POS(sx), (cd.EYE_R,) * 3, cd.EYE_EULER(sx), MAT_EYE, lat=14, lon=24)
    gaze = M3(cd.euler3(*cd.PUPIL_EULER(sx)))
    pupil_pos = Vector(cd.EYE_POS(sx)) + gaze @ Vector((0, 0, cd.EYE_R - 0.0105))
    add_ellipsoid('head', tuple(pupil_pos), (0.034, 0.031, 0.0145), cd.PUPIL_EULER(sx), MAT_PUPIL, lat=10, lon=28)
    # eyelid: a clay cap tucked inside the socket gap; the Blink action sweeps it over the eye
    add_ellipsoid(f'lid_{s}', (0, 0, 0), (1, 1, 1), radius=cd.EYE_R + 0.0065, phi_max=math.pi * 0.47, lat=6, lon=24)

# ---------------------------------------------------------------- Blender scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30

def material(name, color, rough, sheen=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = rough
    if sheen and 'Sheen Weight' in bsdf.inputs:
        bsdf.inputs['Sheen Weight'].default_value = sheen
    m.diffuse_color = (*color, 1)
    return m

def srgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

mats = [material('Clay', srgb('#14b478'), 0.72, 1.0),
        material('EyeWhite', srgb('#e9ecef'), 0.25),
        material('Pupil', srgb('#24323d'), 0.2)]

# armature
arm_data = bpy.data.armatures.new('Armature')
arm = bpy.data.objects.new('Armature', arm_data)
scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for name, parent, pos, eul, tail in BONES:
    eb = arm_data.edit_bones.new(name)
    eb.head = C @ P0[name]
    eb.tail = C @ (P0[name] + F0[name] @ Vector(tail))
    eb.roll = 0
    if parent: eb.parent = arm_data.edit_bones[parent]
bpy.ops.object.mode_set(mode='OBJECT')
arm_data.display_type = 'STICK'
R_REST = {n: arm_data.bones[n].matrix_local.to_3x3() for n in NAMES}
K = {n: (C @ F0[n]).inverted() @ R_REST[n] for n in NAMES}

# clay: dense marching-cubes mesh -> quad retopo -> snap to surface -> weights
data = np.load(DENSE)
dv, df = data['verts'], data['faces']
clay_me = bpy.data.meshes.new('ClayDense')
clay_me.from_pydata([C @ V(v) for v in dv], [], [list(map(int, f)) for f in df])
clay_me.update()
clay = bpy.data.objects.new('ClayDense', clay_me)
scene.collection.objects.link(clay)
for o in bpy.context.selected_objects: o.select_set(False)
bpy.context.view_layer.objects.active = clay
clay.select_set(True)
# Coarse voxel remesh -> even all-quad topology; relax; then snap onto the exact SDF surface below.
vox = clay.modifiers.new('vox', 'REMESH')
vox.mode = 'VOXEL'
vox.voxel_size = VOXEL_SIZE
vox.adaptivity = 0.0
bpy.ops.object.modifier_apply(modifier='vox')
relax = clay.modifiers.new('relax', 'SMOOTH')
relax.factor = 0.5
relax.iterations = 6
bpy.ops.object.modifier_apply(modifier='relax')
# extra density only where the face detail is (eye rims, sockets, mouth groove)
import bmesh
Cinv = C.inverted()
eye_cs = [np.array(cd.eye_frame(sx)[0]) for sx in (1, -1)]
def needs_detail(pj, eye_r, mouth_r):
    # only the ring where clay meets the eyeball + the rim; the dish behind the eyeball is hidden
    if any(0.07 < np.linalg.norm(pj - c) < eye_r for c in eye_cs): return True
    return np.min(np.linalg.norm(cd.MOUTH_PTS - pj, axis=1)) < mouth_r
for eye_r, mouth_r in ((0.125, 0.04), (0.11, 0.026)):
    bm = bmesh.new(); bm.from_mesh(clay.data)
    sel = [f for f in bm.faces if needs_detail(np.array(Cinv @ f.calc_center_median()), eye_r, mouth_r)]
    edges = list({e for f in sel for e in f.edges})
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
    bm.to_mesh(clay.data); bm.free()
clay_me = clay.data
print(f'retopo clay: {len(clay_me.vertices)} verts, {len(clay_me.polygons)} faces, '
      f'{sum(len(p.vertices) == 4 for p in clay_me.polygons)} quads')

Cinv = C.inverted()
cv = np.array([list(Cinv @ v.co) for v in clay_me.vertices])
# alternate: relax (even spacing) -> snap onto the exact clay surface (Newton steps along the SDF gradient)
E = np.array([list(e.vertices) for e in clay_me.edges])
deg = np.bincount(E.ravel(), minlength=len(cv)).astype(float)[:, None]
def snap(cv, steps):
    for _ in range(steps):
        d = cd.clay_sdf(cv)
        g = np.zeros_like(cv)
        for k in range(3):
            e = np.zeros(3); e[k] = 5e-4
            g[:, k] = (cd.clay_sdf(cv + e) - cd.clay_sdf(cv - e)) / 1e-3
        g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
        cv = cv - d[:, None] * g
    return cv
cv = snap(cv, 6)
for _ in range(4):
    acc = np.zeros_like(cv)
    np.add.at(acc, E[:, 0], cv[E[:, 1]])
    np.add.at(acc, E[:, 1], cv[E[:, 0]])
    cv = cv + 0.5 * (acc / np.maximum(deg, 1) - cv)
    cv = snap(cv, 4)
print('max surface error after snap:', float(np.abs(cd.clay_sdf(cv)).max()))
wnames, W = cd.skin_weights(cv)
clay_faces = [list(p.vertices) for p in clay_me.polygons]
bpy.data.objects.remove(clay)

n0 = len(cv)
all_verts = [C @ V(v) for v in cv] + [C @ v for v in verts]
all_faces = clay_faces + [[i + n0 for i in f] for f in faces]
all_mats = [MAT_CLAY] * len(clay_faces) + fmat

me = bpy.data.meshes.new('Character')
me.from_pydata(all_verts, [], all_faces)
me.update()
for m in mats: me.materials.append(m)
for poly, mi in zip(me.polygons, all_mats):
    poly.material_index = mi
    poly.use_smooth = True
obj = bpy.data.objects.new('Character', me)
scene.collection.objects.link(obj)
obj.parent = arm
groups = {n: obj.vertex_groups.new(name=n) for n in NAMES if n != 'root'}
for j, n in enumerate(wnames):
    col = W[:, j]
    for i in np.nonzero(col > 1e-4)[0]:
        groups[n].add([int(i)], float(col[i]), 'REPLACE')
for i, w in enumerate(vweights):
    for n, val in w.items():
        groups[n].add([i + n0], val, 'REPLACE')
# vertex colour: dark inside the mouth groove (multiplied with the clay colour)
dark = cd.mouth_darkness(cv)
col_attr = me.color_attributes.new('Col', 'BYTE_COLOR', 'POINT')
inside = (0.09, 0.03, 0.05)
for i in range(len(me.vertices)):
    k = float(dark[i]) if i < n0 else 0.0
    col_attr.data[i].color = (1 - k + k * inside[0], 1 - k + k * inside[1], 1 - k + k * inside[2], 1)
print('mouth-dark verts:', int((dark > 0.5).sum()))
mod = obj.modifiers.new('Armature', 'ARMATURE')
mod.object = arm
print(f'final mesh: {len(me.vertices)} verts, {len(me.polygons)} faces')

# ---------------------------------------------------------------- animation
def gait(phase, walk, run, t):
    """Port of the procedural walk; returns (euler offsets per bone, hips dy)."""
    s, c = math.sin(phase), math.cos(phase)
    idle = 1 - walk
    breathe = math.sin(TAU * t / 2.0)
    o = {}
    swing = 0.6 * walk + 0.28 * run
    knee = 0.75 * walk + 0.5 * run
    for side, sg, cc in (('L', -1, max(0, c)), ('R', 1, max(0, -c))):
        th = sg * swing * s
        sh = knee * cc + 0.06 * walk
        o[f'thigh_{side}'] = (th - 0.12 * run, 0, 0)
        o[f'shin_{side}'] = (sh + 0.1 * run, 0, 0)
        o[f'foot_{side}'] = (-(th + sh) * 0.7, 0, 0)
    dy = (0.025 * walk + 0.03 * run) * math.cos(2 * phase) - 0.05 * run + 0.006 * breathe * idle
    o['hips'] = (0, 0.1 * walk * s, 0.05 * walk * s)
    o['spine'] = (0.06 * walk + 0.14 * run + 0.015 * breathe * idle, 0, -0.04 * walk * s)
    o['chest'] = (0.01 * breathe * idle, -0.15 * walk * s, -0.02 * walk * s)
    o['head'] = (-(0.05 * walk + 0.12 * run) + 0.03 * math.sin(TAU * t / 4) * idle,
                 0.15 * math.sin(TAU * t / 4 + 1.0) * idle,
                 0.05 * walk * math.sin(phase + 0.6) + 0.04 * math.sin(TAU * t / 2 + 0.5) * idle)
    arm_swing = 0.45 * walk + 0.45 * run
    lagL, lagR = math.sin(phase - 0.7), math.sin(phase + math.pi - 0.7)
    o['upperArm_L'] = (arm_swing * s, 0, -cd.ARM_REST_DROP + 0.04 * breathe * idle + 0.12 * run)
    o['upperArm_R'] = (-arm_swing * s, 0, cd.ARM_REST_DROP - 0.04 * breathe * idle - 0.12 * run)
    o['foreArm_L'] = (-0.15 - (0.25 * walk + 0.7 * run) * (0.5 + 0.5 * lagL), 0, 0)
    o['foreArm_R'] = (-0.15 - (0.25 * walk + 0.7 * run) * (0.5 + 0.5 * lagR), 0, 0)
    o['hand_L'] = (-0.1 * walk * lagL, 0, 0)
    o['hand_R'] = (-0.1 * walk * lagR, 0, 0)
    return o, dy

prev_q = {}
def set_pose(offsets, locs, frame):
    """offsets: euler deltas per bone (three.js XYZ, parent frame);
    locs: translation per bone in its parent's frame (JS axes, metres)."""
    rots = {n: tuple(a + b for a, b in zip(REST[n], offsets.get(n, (0, 0, 0)))) for n in NAMES}
    Fp, _ = js_frames(rots)
    B = {}
    for name, parent, *_ in BONES:
        B[name] = C @ Fp[name] @ K[name]
        base = (B[parent] @ R_REST[parent].inverted() @ R_REST[name]) if parent else R_REST[name]
        q = (base.inverted() @ B[name]).to_quaternion()
        if name in prev_q and q.dot(prev_q[name]) < 0: q.negate()
        prev_q[name] = q
        pb = arm.pose.bones[name]
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = q
        d = locs.get(name)
        if d:
            pf = F0[parent] if parent else Matrix.Identity(3)
            pb.location = R_REST[name].inverted() @ (C @ pf @ Vector(d))
        else:
            pb.location = (0, 0, 0)
        pb.keyframe_insert('rotation_quaternion', frame=frame, group=name)
        pb.keyframe_insert('location', frame=frame, group=name)

arm.animation_data_create()
def make_action(name, frames, fn):
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data.action = act
    prev_q.clear()
    for f in range(frames + 1):
        offsets, locs = fn(f / frames, f / scene.render.fps)
        set_pose(offsets, locs, f)
    act.frame_range = (0, frames)
    for fc in act.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    print(f'action {name}: {frames} frames')
    return act

def loco(phase, walk, run, t):
    o, dy = gait(phase, walk, run, t)
    return o, {'hips': (0, dy, 0)}

# ---- helpers for the expressive actions
def ss(a, b, x):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)

def bump(u, a, b, c, d):
    """0 -> 1 between a..b, hold, 1 -> 0 between c..d"""
    return ss(a, b, u) * (1 - ss(c, d, u))

def add(o, bone, x=0, y=0, z=0):
    ox, oy, oz = o.get(bone, (0, 0, 0))
    o[bone] = (ox + x, oy + y, oz + z)

LID = cd.LID_CLOSED_X - cd.LID_OPEN_X
def lids(o, amount):
    add(o, 'lid_L', LID * amount); add(o, 'lid_R', LID * amount)

def mouth(locs, o, jaw=0.0, pucker=0.0, smile=0.0):
    o['jaw'] = (jaw, 0, 0)
    for side, sx in (('L', 1), ('R', -1)):
        locs[f'mouthCorner_{side}'] = (sx * (-0.055 * pucker + 0.012 * smile), 0.012 * smile - 0.006 * pucker, 0.016 * pucker)

def legs_bend(o, b, side=None):
    for s in (('L', 'R') if side is None else (side,)):
        add(o, f'thigh_{s}', -0.35 * b); add(o, f'shin_{s}', 0.7 * b); add(o, f'foot_{s}', -0.35 * b)

def yawn(u, t):
    o, dy = gait(0, 0, 0, t)
    e = bump(u, 0.08, 0.42, 0.72, 0.97)
    shiver = math.sin(t * 38) * 0.015 * bump(u, 0.4, 0.45, 0.65, 0.7)
    add(o, 'spine', -0.12 * e); add(o, 'chest', -0.1 * e + shiver); add(o, 'head', -0.28 * e)
    for s, sx in (('L', 1), ('R', -1)):
        add(o, f'upperArm_{s}', -0.15 * e, 0, sx * 2.35 * e)
        add(o, f'foreArm_{s}', -0.7 * e)
        add(o, f'hand_{s}', 0.4 * e)
    for s in ('L', 'R'): add(o, f'foot_{s}', 0.25 * e)  # up on toes a bit
    lids(o, 0.8 * e)
    locs = {'hips': (0, dy + 0.035 * e, 0)}
    mouth(locs, o, jaw=0.42 * e, pucker=0.25 * e)
    return o, locs

def whistle(u, t):
    o, dy = gait(0, 0, 0, t)
    e = bump(u, 0.0, 0.1, 0.9, 1.0)
    beat = u * 5 * 2  # 5 s, 2 beats per second
    sway = math.sin(math.pi * beat)
    add(o, 'head', 0.04 * e * math.sin(2 * math.pi * beat), 0.08 * e * sway, 0.12 * e * sway)
    add(o, 'chest', 0, 0, -0.04 * e * sway); add(o, 'hips', 0, 0, 0.03 * e * sway)
    for s, sx in (('L', 1), ('R', -1)):  # hands behind the back
        add(o, f'upperArm_{s}', 0.55 * e, 0, -sx * 0.18 * e)
        add(o, f'foreArm_{s}', -0.35 * e)
    tap = max(0, math.sin(2 * math.pi * beat)) * e
    add(o, 'foot_R', -0.35 * tap)
    lids(o, 0.3 * e)
    locs = {'hips': (0, dy, 0)}
    mouth(locs, o, jaw=0.16 * e, pucker=1.0 * e)
    return o, locs

def dance(u, t):
    o, dy = gait(0, 0, 0, t)
    e = bump(u, 0.0, 0.06, 0.94, 1.0)
    beat = u * 4 * 2  # 4 s, 2 beats per second
    b = abs(math.sin(math.pi * beat))           # bounce every beat
    sway = math.sin(math.pi * beat / 2)          # side-to-side every 2 beats
    legs_bend(o, 0.35 * (1 - b) * e)
    add(o, 'hips', 0, 0, -0.12 * sway * e); add(o, 'chest', 0, 0.2 * sway * e, 0.18 * sway * e)
    add(o, 'head', 0.12 * math.sin(2 * math.pi * beat) * e, 0, -0.1 * sway * e)
    for s, sx, ph in (('L', 1, 0), ('R', -1, math.pi)):
        up = 0.5 + 0.5 * math.sin(math.pi * beat / 2 + ph)
        add(o, f'upperArm_{s}', -0.2 * e, 0, sx * (0.4 + 1.5 * up) * e)
        add(o, f'foreArm_{s}', -(0.5 + 0.7 * up) * e)
        add(o, f'hand_{s}', 0, 0, sx * 0.5 * math.sin(2 * math.pi * beat) * e)
    spin = ss(0.72, 0.9, u)                      # a full spin near the end
    add(o, 'hips', 0, 2 * math.pi * spin, 0)
    locs = {'hips': (0.06 * sway * e, dy - 0.06 * (1 - b) * e, 0)}
    mouth(locs, o, jaw=0.12 * e, smile=1.0 * e)
    return o, locs

make_action('Walk', 24, lambda u, t: loco(TAU * u, 1, 0, 0))
make_action('Run', 18, lambda u, t: loco(TAU * u, 1, 1, 0))
def blink(u, t):
    b = math.sin(math.pi * u) * LID
    return {'lid_L': (b, 0, 0), 'lid_R': (b, 0, 0)}, {}
make_action('Blink', 8, blink)
make_action('Yawn', 96, yawn)
make_action('Whistle', 150, whistle)
make_action('Dance', 120, dance)
idle = make_action('Idle', 120, lambda u, t: loco(0, 0, 0, t))
arm.animation_data.action = idle
scene.frame_start, scene.frame_end = 0, 120

# ---------------------------------------------------------------- export
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(OUT, 'source', 'clay.blend')))
bpy.ops.export_scene.fbx(
    filepath=os.path.abspath(os.path.join(OUT, 'export', 'SK_Clay.fbx')),
    object_types={'ARMATURE', 'MESH'},
    use_selection=False,
    apply_scale_options='FBX_SCALE_ALL',
    axis_forward='-Z', axis_up='Y',
    mesh_smooth_type='FACE',
    colors_type='SRGB',
    add_leaf_bones=False,
    primary_bone_axis='Y', secondary_bone_axis='X',
    armature_nodetype='NULL',
    bake_anim=True,
    bake_anim_use_all_bones=True,
    bake_anim_use_nla_strips=False,
    bake_anim_use_all_actions=True,
    bake_anim_force_startend_keying=True,
    bake_anim_step=1.0,
    bake_anim_simplify_factor=0.0,
)
print('exported', os.listdir(OUT))
