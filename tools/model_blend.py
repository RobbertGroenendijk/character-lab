"""Build a properly modelled .blend from quad cages (tools/cages.py). Runs in Blender 4.2 or newer.

    blender -b characters/<...>/source/<name>.blend -P tools/model_blend.py -- cages.json [--test out]

Takes the rig, idle, lights and camera from the .blend it opens, replaces all meshes and saves over it.
Every part is a low quad mesh with live modifiers:
    plates    Subdivision > Solidify > Bevel > Boolean (cut-outs) > Mirror > Armature
    centre    Mirror comes first, so the two halves are one surface
    details   panel lines, bolts and prints as small meshes of their own, following the plate they sit on
"""
import bpy, bmesh, json, math, os, sys, time
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

args = sys.argv[sys.argv.index('--') + 1:]
data = json.load(open(args[0]))
test = args[args.index('--test') + 1] if '--test' in args else None
name, parts = data['name'], data['parts']
scene = bpy.context.scene
Z = lambda v: Vector((v[0], -v[2], v[1]))  # Y up to Z up

# ---------------------------------------------------------------- keep the rig and the stage, drop the old meshes
rig = next(o for o in scene.objects if o.type == 'ARMATURE')
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    bpy.data.objects.remove(o, do_unlink=True)
for c in [c for c in bpy.data.collections if c.name not in (name, 'Stage') and not c.name.endswith(' Rig')]:
    bpy.data.collections.remove(c)
bpy.ops.outliner.orphans_purge(do_recursive=True)
for m in list(bpy.data.materials):
    bpy.data.materials.remove(m)
top = bpy.data.collections[name]
rig.data.pose_position = 'REST'
bone_names = {b.name for b in rig.data.bones}


def collection(kind):
    key = '%s %s' % (name, kind)
    if key not in bpy.data.collections:
        top.children.link(bpy.data.collections.new(key))
    return bpy.data.collections[key]


# ---------------------------------------------------------------- materials
LOOK = {'Armour': (.70, .705, .70), 'Armour_Shade': (.56, .56, .55), 'Armour_Navy': (.018, .024, .042), 'Armour_Grey': (.33, .34, .355), 'Armour_Dark': (.075, .082, .098), 'Machine': (.030, .032, .036), 'Rubber': (.016, .016, .018),
        'Cable': (.022, .023, .026), 'Recess': (.010, .010, .012), 'Line': (.012, .012, .013), 'Print': (.015, .015, .017), 'Glow': (1, .30, .03)}


def material(key, rgb=None):
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    c = data['colors'].get(key, {})
    rgb = tuple(rgb or LOOK.get(key) or c.get('color') or (.5, .5, .5))
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    t = m.node_tree
    p = next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED')
    p.inputs['Base Color'].default_value = (*rgb, 1)
    p.inputs['Roughness'].default_value = .46 if key.startswith('Armour') else .62 if key in ('Rubber', 'Recess', 'Line') else .42
    if key in ('Machine',) or key.startswith(('Part_', 'Steel')):
        p.inputs['Metallic'].default_value = .55
    glow = rgb if key.startswith('Glow') and not c else c.get('glow')
    if glow and max(glow) > .2:
        p.inputs['Emission Color'].default_value = (*glow, 1)
        p.inputs['Emission Strength'].default_value = 5
    if key.startswith('Armour'):  # a little life in the paint
        n = t.nodes.new('ShaderNodeTexNoise'); n.location = (-700, -100); n.inputs['Scale'].default_value = 9; n.inputs['Detail'].default_value = 8
        g = t.nodes.new('ShaderNodeTexCoord'); g.location = (-900, -100)
        r = t.nodes.new('ShaderNodeMapRange'); r.location = (-450, -100)
        r.inputs['To Min'].default_value, r.inputs['To Max'].default_value = .38, .56
        t.links.new(g.outputs['Object'], n.inputs['Vector']); t.links.new(n.outputs['Fac'], r.inputs['Value']); t.links.new(r.outputs['Result'], p.inputs['Roughness'])
    m.diffuse_color = (*rgb, 1)
    return m


# ---------------------------------------------------------------- objects
def mesh_object(key, V, F, group, mats, face_mats=None, smooth=True):
    me = bpy.data.meshes.new(key)
    me.from_pydata(V, [], F)
    for m in mats:
        me.materials.append(m)
    if face_mats:
        me.polygons.foreach_set('material_index', face_mats)
    me.polygons.foreach_set('use_smooth', [smooth] * len(me.polygons))
    me.update()
    o = bpy.data.objects.new(key, me)
    collection(group).objects.link(o)
    return o


def weights(o, W):
    used = {b for w in W for b, x in w}
    for b in sorted(used | {b[:-2] + '_R' for b in used if b.endswith('_L')}):  # the mirror fills the right side
        if b in bone_names:
            o.vertex_groups.new(name=b)
    for i, w in enumerate(W):
        for b, x in w:
            o.vertex_groups[b].add([i], x, 'REPLACE')


def mod(o, kind, label, **k):
    m = o.modifiers.new(label, kind)
    for a, v in k.items():
        setattr(m, a, v)
    return m


def mirror(o, merge):
    return mod(o, 'MIRROR', 'Mirror', use_clip=merge, use_mirror_merge=merge, merge_threshold=.0005, use_mirror_vertex_groups=True)


def follow(o):
    m = mod(o, 'ARMATURE', 'Armature', object=rig)
    m.show_in_editmode = m.show_on_cage = True
    o.parent = rig


def sharp(o):
    """Smooth shading that stays crisp on every edge over 35 degrees, the cut-outs included."""
    g = bpy.data.node_groups.get('Smooth by Angle')
    if g is None:  # the one behind Object > Shade Auto Smooth
        import glob
        for f in glob.glob(os.path.join(bpy.utils.system_resource('DATAFILES'), 'assets', '**', '*smooth_by_angle*.blend'), recursive=True):
            with bpy.data.libraries.load(f) as (src, dst):
                dst.node_groups = [n for n in src.node_groups if n == 'Smooth by Angle']
            g = bpy.data.node_groups.get('Smooth by Angle')
    if g is None:
        m = mod(o, 'EDGE_SPLIT', 'Sharp edges', split_angle=math.radians(35), use_edge_sharp=False)
    else:
        m = mod(o, 'NODES', 'Smooth by Angle', node_group=g)
        for x in g.interface.items_tree:
            if x.item_type == 'SOCKET' and x.in_out == 'INPUT' and x.name == 'Angle':
                m[x.identifier] = math.radians(35)


def cut(o, label, cutter, deep, transfer):
    """A Boolean that is checked: nothing may stick out and most of the plate must still be there. Tries the solver's options in turn."""
    e = baked(o)
    m = e.to_mesh()
    area = sum(p.area for p in m.polygons)
    tree = BVHTree.FromPolygons([v.co.copy() for v in m.vertices], [list(p.vertices) for p in m.polygons])
    e.to_mesh_clear()
    b = mod(o, 'BOOLEAN', label, object=cutter, operation='DIFFERENCE', solver='EXACT')
    if transfer:
        b.material_mode = 'TRANSFER'
    for own, tolerant, solver in ((False, False, 'EXACT'), (True, False, 'EXACT'), (False, True, 'EXACT'), (True, True, 'EXACT'), (False, False, 'FAST')):
        b.solver = solver
        if solver == 'EXACT':
            b.use_self, b.use_hole_tolerant = own, tolerant
        e = baked(o)
        m = e.to_mesh()
        now = sum(p.area for p in m.polygons)
        out = max([tree.find_nearest(v.co)[3] for v in m.vertices] or [9])
        same = len(m.vertices) and abs(now - area) < 1e-9
        e.to_mesh_clear()
        if .35 * area < now < 1.6 * area and out < deep and not same:
            print('  cut', o.name, label, solver, own, tolerant, 'area %.2f' % (now / area))
            return b
    print('  CUT FAILED', o.name, label)
    failed.append(o.name + ' ' + label)
    o.modifiers.remove(b)


failed = []


def baked(o):
    dep = bpy.context.evaluated_depsgraph_get()
    dep.update()
    return o.evaluated_get(dep)


def hit_the_design(o, V, rounds=4):
    """Subdivision pulls a cage inwards. Push the points out until the smooth surface runs through the design."""
    me = o.data
    goal = [v.copy() for v in V]
    best = (1e9, None)
    for _ in range(rounds + 1):
        e = baked(o)
        m = e.to_mesh()
        now = [m.vertices[i].co.copy() for i in range(len(goal))]
        e.to_mesh_clear()
        off = sum((a - b).length for a, b in zip(now, goal))
        if off < best[0]:
            best = (off, [v.co.copy() for v in me.vertices])
        else:  # it got worse: keep the best so far
            break
        for v, a, b in zip(me.vertices, now, goal):
            d = b - a
            v.co += d * min(.8, .008 / max(d.length, 1e-9))
        me.update()
    for v, c in zip(me.vertices, best[1]):
        v.co = c
    me.update()


class Lay:
    """Drops drawn marks onto the finished surface of a plate."""

    def __init__(self, o):
        e = baked(o)
        m = e.to_mesh()
        self.tree = BVHTree.FromPolygons([v.co.copy() for v in m.vertices], [list(p.vertices) for p in m.polygons])
        e.to_mesh_clear()

    def __call__(self, k, q):
        n = Vector(k['n'])
        p = Vector(k['M'][0]) * q[0] + Vector(k['M'][1]) * q[1]
        co, no, _, _ = self.tree.ray_cast(Z(p + n * 1.2), -Z(n), 2.4)
        if co is None or co.dot(Z(n)) < k['past'] - .002:
            return None
        return co, (no if no.dot(Z(n)) > 0 else -no)


class Pile:
    def __init__(self):
        self.V, self.F, self.M, self.mats = [], [], [], []

    def put(self, V, F, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        k = len(self.V)
        self.V += V
        self.F += [[i + k for i in f] for f in F]
        self.M += [self.mats.index(mat)] * len(F)


def needed(pts, tolerance=.0007):
    """Leave out the points that a straight piece of line does not need."""
    keep, todo = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        p, q = pts[a][0], pts[b][0]
        d = q - p
        far = [(x[0] - p - d * max(0, min(1, (x[0] - p).dot(d) / max(d.dot(d), 1e-12)))).length for x in pts[a + 1:b]]
        if max(far) > tolerance:
            k = a + 1 + far.index(max(far))
            keep.add(k)
            todo += [(a, k), (k, b)]
    return [pts[i] for i in sorted(keep)]


def line(pile, pts, r, mat, closed=False):
    """A thin flat ribbon just above the surface: one quad per straight piece."""
    if not closed:
        pts = needed(pts) if len(pts) > 2 else pts
    n = len(pts)
    if n < 2:
        return
    V, F = [], []
    for i, (p, no) in enumerate(pts):
        a = pts[(i - 1) % n if closed else max(i - 1, 0)][0]
        b = pts[(i + 1) % n if closed else min(i + 1, n - 1)][0]
        t = (b - a).normalized() if (b - a).length > 1e-7 else Vector((1, 0, 0))
        s = t.cross(no).normalized()
        V += [p - s * r + no * .0009, p + s * r + no * .0009]
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        F.append([i * 2, i * 2 + 1, j * 2 + 1, j * 2])
    a = (V[F[0][1]] - V[F[0][0]]).cross(V[F[0][3]] - V[F[0][0]])
    pile.put(V, F if a.dot(pts[0][1]) > 0 else [f[::-1] for f in F], mat)


def steps(pts, gap=.012):
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.ceil(math.dist(a, b) / gap)))
        out += [[a[i] + (b[i] - a[i]) * t / n for i in (0, 1)] for t in range(1, n + 1)]
    return out


def print_on(pile, lay, k, mat, up):
    """A flat shape on the surface, split up so that it follows the curve."""
    q = k['pts']
    if len(q) == 4:
        nu, nv = max(1, round(math.dist(q[0], q[1]) / .022)), max(1, round(math.dist(q[1], q[2]) / .022))
        g = [[[(q[0][i] * (1 - u) + q[1][i] * u) * (1 - v) + (q[3][i] * (1 - u) + q[2][i] * u) * v for i in (0, 1)] for u in [a / nu for a in range(nu + 1)]] for v in [b / nv for b in range(nv + 1)]]
        P = [lay(k, x) for row in g for x in row]
        F = [[b * (nu + 1) + a, b * (nu + 1) + a + 1, (b + 1) * (nu + 1) + a + 1, (b + 1) * (nu + 1) + a] for b in range(nv) for a in range(nu)]
    else:
        P, F = [lay(k, x) for x in q], [list(range(len(q)))]
    if all(P):
        c = Z(k['n'])
        V = [p + n * up for p, n in P]
        a = (V[F[0][1]] - V[F[0][0]]).cross(V[F[0][-1]] - V[F[0][0]])
        pile.put(V, F if a.dot(c) > 0 else [f[::-1] for f in F], mat)


def detail_object(key, pile, group, near, W, both):
    o = mesh_object(key, pile.V, pile.F, group, [material(m) for m in pile.mats], pile.M, smooth=False)
    weights(o, [W[near.find(v)[1]] for v in pile.V])
    if both:
        mirror(o, False)
    follow(o)
    return o


made, report = {}, []
for p in sorted(parts, key=lambda p: p['group'] != 'Cutters'):
    V, clock = [Z(v) for v in p['V']], time.time()
    if p['group'] == 'Cutters':
        o = mesh_object(p['name'], V, p['F'], 'Cutters', [material('Armour' if p['name'] == 'Arm_Hole' else 'Rubber')])
        made[p['name']] = o
        continue
    keys = sorted(set(p['face_mats'])) if p['face_mats'] else [p['mat']]
    o = mesh_object(p['name'], V, p['F'], p['group'], [material(k) for k in keys], [keys.index(k) for k in p['face_mats']] if p['face_mats'] else None, smooth=not p['flat'])
    made[p['name']] = o
    me = o.data
    weights(o, p['W'])
    if p['creases']:
        at = me.attributes.new('crease_edge', 'FLOAT', 'EDGE')
        edges = {tuple(sorted(e.vertices)): e.index for e in me.edges}
        for a, b, c in p['creases']:
            if tuple(sorted((a, b))) in edges:
                at.data[edges[tuple(sorted((a, b)))]].value = c
    if p['corners']:
        at = me.attributes.new('crease_vert', 'FLOAT', 'POINT')
        for a, c in p['corners']:
            at.data[a].value = c
    # ---- the modifier stack
    if p['half']:
        mirror(o, True)
    if p['smooth']:
        s = mod(o, 'SUBSURF', 'Subdivision', levels=p['smooth'], render_levels=p['smooth'], boundary_smooth='PRESERVE_CORNERS')
        if p['smooth'] == 2:
            hit_the_design(o, V)
    if p['thick']:
        mod(o, 'SOLIDIFY', 'Solidify', thickness=p['thick'], offset=-1, use_even_offset=False)
    if p['bevel']:
        mod(o, 'BEVEL', 'Bevel', width=p['bevel'], segments=1 if p['group'] == 'Inside' else 2, limit_method='ANGLE', angle_limit=math.radians(38), use_clamp_overlap=True)
    for c in p['cutters']:
        if c in made:
            cut(o, c.replace('_', ' '), made[c], .12, False)
    near = KDTree(len(V))
    for i, v in enumerate(V):
        near.insert(v, i)
    near.balance()
    if p['marks']:
        lay = Lay(o)
        cutter = {True: Pile(), False: Pile()}
        lines = {True: Pile(), False: Pile()}
        lights = {True: Pile(), False: Pile()}
        for k in p['marks']:
            both = k['twin'] or (p['mirror'] and not p['half'])
            if k['kind'] == 'cut':
                P = [lay(k, q) for q in k['pts']]
                got = [x for x in P if x]
                if len(got) * 2 < len(P) or len(got) < 3:
                    continue
                n = Z(k['n'])
                h = sum(x[0].dot(n) for x in got) / len(got)
                base = [Z(Vector(k['M'][0]) * q[0] + Vector(k['M'][1]) * q[1]) for q in k['pts']]
                P = [x[0] if x else b + n * h for x, b in zip(P, base)]
                m = len(P)
                deep = max(min(k['depth'], .62 * (p['thick'] or .02)), .003)
                W3 = [x - n * deep for x in P] + [x + n * .025 for x in P]
                F = [list(range(m)), list(range(2 * m - 1, m - 1, -1))] + [[i, m + i, m + (i + 1) % m, (i + 1) % m] for i in range(m)]
                turn = (P[1] - P[0]).cross(P[2] - P[1])
                area = sum((P[i].cross(P[(i + 1) % m]) for i in range(m)), Vector()).dot(n)
                cutter[both].put(W3, F if area < 0 else [f[::-1] for f in F], 'Recess')
            elif k['kind'] in ('line', 'ring'):
                r = max(.0007, k['w'] * .55)
                if k['kind'] == 'ring':
                    (cx, cy), (rad, _) = k['pts']
                    P = [lay(k, (cx + rad * math.cos(a), cy + rad * math.sin(a))) for a in [i * math.tau / 12 for i in range(12)]]
                    if all(P):
                        line(lines[both], P, r, 'Glow' if k['color'] and k['color'][0] > .9 else 'Line', True)
                    continue
                run = []
                for x in [lay(k, q) for q in steps(k['pts'])] + [None]:
                    if x and (not run or (x[0] - run[-1][0]).length < .04):
                        run.append(x)
                    else:
                        line(lines[both], run, r, 'Line')
                        run = [x] if x else []
            elif k['kind'] == 'dot':
                x = lay(k, k['pts'][0])
                if x:
                    c, n = x
                    s = n.orthogonal().normalized()
                    t = n.cross(s)
                    ring = [c + n * .0007 + (s * math.cos(a) + t * math.sin(a)) * k['w'] for a in [i * math.tau / 6 for i in range(6)]]
                    lines[both].put(ring, [[0, 1, 2, 3], [0, 3, 4, 5]], 'Line')
            elif k['kind'] == 'fill':
                c = k['color']
                key = 'Print' if not c or max(c) < .1 else 'Paint_Gold' if c[1] > .3 else 'Paint_Red'
                if key != 'Print':
                    material(key, c)
                print_on(lines[both], lay, k, key, .0009)
        for both, pile in cutter.items():
            if pile.V:
                key = p['name'] + ('_Cuts' if both or not cutter[True].V else '_Cuts_Middle')
                c = mesh_object(key, pile.V, pile.F, 'Cutters', [material('Recess')], smooth=False)
                if both and p['half']:
                    mirror(c, False)
                cut(o, 'Cut-outs' + ('' if both else ' middle'), c, .024, True)
        glows = [k for k in p['marks'] if k['kind'] == 'glow']
        if glows:
            lay = Lay(o)
            for k in glows:
                print_on(lights[k['twin'] or (p['mirror'] and not p['half'])], lay, k, 'Glow', .0012)
        for table, tag, group in ((lines, 'Details', 'Details'), (lights, 'Lights', 'Lights')):
            for both, pile in table.items():
                if pile.V:
                    detail_object('%s_%s%s' % (p['name'], tag, '' if both or not table[True].V else '_Middle'), pile, group, near, p['W'], both)
    if any(m.type == 'BOOLEAN' for m in o.modifiers):  # the walls of a cut-out get the bone of their plate
        bone = max(p['W'][0], key=lambda x: x[1])[0]
        assert all(len(w) == 1 and w[0][0] == bone for w in p['W']), p['name'] + ' has cut-outs, so it needs a single bone'
        mod(o, 'VERTEX_WEIGHT_EDIT', 'Weight of the cut walls', vertex_group=bone, use_add=True, add_threshold=0, default_weight=1)
    if p['mirror'] and not p['half']:
        mirror(o, False)
    follow(o)
    if not p['flat'] and not (p['group'] == 'Inside' and p['smooth']):
        sharp(o)
    # finished parts sit out while the rest is built, or Blender works through all of them again and again
    for q in [o, *[x for x in bpy.data.objects if x.type == 'MESH' and x.name.startswith(p['name'] + '_')]]:
        q.hide_viewport = True
    print('built %s in %.1f s' % (p['name'], time.time() - clock), flush=True)
    if p['note'] == 'cables':
        mod(o, 'REMESH', 'Fuse cables (switch on to melt together)', mode='VOXEL', voxel_size=.008, use_smooth_shade=True, show_viewport=False, show_render=False)

# ---------------------------------------------------------------- tidy up
for o in collection('Cutters').objects if name + ' Cutters' in bpy.data.collections else ():
    o.display_type, o.hide_render = 'WIRE', True
bpy.context.view_layer.update()


def layer(root, key):
    for c in root.children:
        if c.name == key:
            return c
        x = layer(c, key)
        if x:
            return x


c = layer(bpy.context.view_layer.layer_collection, name + ' Cutters')
if c:
    c.hide_viewport = True
for key, tag in (('Armour', 'COLOR_01'), ('Inside', 'COLOR_08'), ('Details', 'COLOR_05'), ('Lights', 'COLOR_02'), ('Cutters', 'COLOR_06'), ('Rig', 'COLOR_04')):
    if '%s %s' % (name, key) in bpy.data.collections:
        bpy.data.collections['%s %s' % (name, key)].color_tag = tag
print('all parts built', flush=True)
for o in scene.objects:
    o.hide_viewport = False
# clean UVs on the armour: flat patches unfold in one piece
for o in [o for o in scene.objects if o.type == 'MESH' and not o.hide_render]:
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    o.data.uv_layers.new(name='UVMap')
    stack = [m for m in o.modifiers if m.show_viewport]
    for m in stack:
        m.show_viewport = False
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(75), island_margin=.01)
    bpy.ops.object.mode_set(mode='OBJECT')
    for m in stack:
        m.show_viewport = True
    o.hide_viewport = True
for o in scene.objects:
    o.hide_viewport = False
bpy.ops.object.select_all(action='DESELECT')
for o in scene.objects:  # light to work with, full smoothness in renders
    for m in o.modifiers:
        if m.type == 'SUBSURF':
            m.levels = 1
rig.data.pose_position = 'POSE'
for screen in bpy.data.screens:
    for area in screen.areas:
        for sp in area.spaces:
            if sp.type == 'VIEW_3D':
                sp.overlay.show_bones = False
scene.frame_set(scene.frame_start)
bpy.ops.outliner.orphans_purge(do_recursive=True)
bpy.ops.wm.save_mainfile(compress=True)
print('saved', bpy.data.filepath, round(os.path.getsize(bpy.data.filepath) / 1e6, 1), 'MB')

# ---------------------------------------------------------------- test, from the saved file
if test:
    os.makedirs(test, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath)
    scene = bpy.context.scene
    rig = next(o for o in scene.objects if o.type == 'ARMATURE')
    dep = bpy.context.evaluated_depsgraph_get()
    show = [o for o in scene.objects if o.type == 'MESH' and not o.hide_render]
    faces = [len(p.vertices) for o in show for p in o.data.polygons]
    info = dict(failed=failed, auto_smooth=sorted({m.type for o in show for m in o.modifiers if m.type in ('NODES', 'EDGE_SPLIT', 'VERTEX_WEIGHT_EDIT')}), unweighted={}, objects=len(show), base_faces=len(faces), quads=sum(n == 4 for n in faces) / len(faces), final_triangles=0, empty=[], loose=[], stats={}, bounds={}, feet={})
    for f in (scene.frame_start, scene.frame_start + 45, scene.frame_start + 90, scene.frame_start + 135):
        scene.frame_set(f)
        dep.update()
        lo, hi = [9] * 3, [-9] * 3
        for o in show:
            e = o.evaluated_get(dep)
            m = e.to_mesh()
            P = [e.matrix_world @ v.co for v in m.vertices]
            if not P:
                info['empty'].append(o.name)
                continue
            a, b = [min(q[i] for q in P) for i in range(3)], [max(q[i] for q in P) for i in range(3)]
            lo, hi = [min(x, y) for x, y in zip(lo, a)], [max(x, y) for x, y in zip(hi, b)]
            if any(k in o.name for k in ('Boot', 'Sole', 'Foot')):
                info['feet'].setdefault(o.name, []).append(a + b)
            if f == scene.frame_start:
                t = sum(len(p.vertices) - 2 for p in m.polygons)
                info['final_triangles'] += t
                bare = sum(not any(g.weight > 0 for g in v.groups) for v in m.vertices)
                if bare:
                    info['unweighted'][o.name] = bare
                bm = bmesh.new(); bm.from_mesh(m)
                info['stats'][o.name] = (len(o.data.polygons), t, [x.type for x in o.modifiers], sum(not x.is_manifold for x in bm.edges))
                bm.free()
            e.to_mesh_clear()
        info['bounds'][f] = (lo, hi)
    json.dump(info, open(os.path.join(test, name + '.json'), 'w'))
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 32, True
    scene.render.resolution_x, scene.render.resolution_y = 760, 950
    scene.frame_set(scene.frame_start)
    cam = scene.camera
    lo, hi = (Vector(x) for x in info['bounds'][scene.frame_start])
    mid, size = (lo + hi) / 2, max(hi - lo)
    up = lambda k: Vector((0, 0, lo.z + (hi.z - lo.z) * k))
    for tag, at, look, lens in (('full', (.55, -2.3, .25), mid, 60), ('bust', (.75, -1.9, .20), up(.80), 125), ('back', (-.9, 2.2, .35), up(.68), 95), ('legs', (.9, -2.0, .10), up(.22), 110), ('head', (.75, -1.9, .12), up(.93), 330)):
        cam.location = look + Vector(at) * size
        cam.rotation_euler = (look - cam.location).to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens = lens
        if tag == 'back':  # turn the key light along
            for l in [o for o in scene.objects if o.type == 'LIGHT']:
                l.location = mid + Vector((-(l.location - mid).x, -(l.location - mid).y, (l.location - mid).z))
                l.rotation_euler = (mid - l.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.abspath(os.path.join(test, '%s_%s.png' % (name, tag)))
        bpy.ops.render.render(write_still=True)
        if tag == 'back':
            for l in [o for o in scene.objects if o.type == 'LIGHT']:
                l.location = mid + Vector((-(l.location - mid).x, -(l.location - mid).y, (l.location - mid).z))
                l.rotation_euler = (mid - l.location).to_track_quat('-Z', 'Y').to_euler()
