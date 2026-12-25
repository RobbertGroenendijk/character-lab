"""Optimised, game-ready FBX from a character .blend made by tools/model_blend.py. Never saves the .blend.

    blender -b characters/<...>/source/<name>.blend -P tools/game_fbx.py -- out/SK_Name.fbx [--budget 60000]

What it does, in this order:
    even density    every part as light as it can be; Subdivision only where the outline would visibly change
    cut-outs        flat dark shapes on the plate instead of openings, which would shred the quads around them
    details         laid back onto the lighter plate and merged into it, so a plate is one mesh
    hidden faces    whatever cannot be seen from any side goes: plate backs, buried cables. The inside is judged
                    without the armour, so it is still whole when the armour is taken off
    bones           four per point at most
Quads stay quads.
"""
import bpy, math, os, random, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

args = sys.argv[sys.argv.index('--') + 1:]
out = os.path.abspath(args[0])
budget = int(args[args.index('--budget') + 1]) if '--budget' in args else 60000
scene = bpy.context.scene
rig = next(o for o in scene.objects if o.type == 'ARMATURE')
rig.name = 'Armature'
rig.data.pose_position = 'REST'
group = lambda o: next((c.name.rsplit(' ', 1)[-1] for c in o.users_collection), '')
parts = [o for o in scene.objects if o.type == 'MESH' and any(m.type == 'ARMATURE' for m in o.modifiers)]
tris = lambda me: sum(len(p.vertices) - 2 for p in me.polygons)
for o in parts:
    o.hide_viewport = True


def plain(o):
    o.hide_viewport = False
    dep = bpy.context.evaluated_depsgraph_get()
    dep.update()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dep), preserve_all_data_layers=True, depsgraph=dep)
    o.hide_viewport = True
    return me


def tree(me):
    return BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [list(p.vertices) for p in me.polygons])


def density(o, level, bevel, skin=False):
    """The part at a Subdivision level. At 0 the points sit on the smooth surface, so nothing grows or shrinks."""
    sub = next((m for m in o.modifiers if m.type == 'SUBSURF'), None)
    stack = [m for m in o.modifiers if m.type in ('SOLIDIFY', 'BEVEL', 'VERTEX_WEIGHT_EDIT')]
    old = None
    for m in o.modifiers:  # skin: only the outer surface, without thickness
        m.show_viewport = m.type in ('MIRROR', 'SUBSURF') or (m.type == 'SOLIDIFY' and not skin) or (m.type == 'BEVEL' and bevel)
        if m.type == 'BEVEL':
            m.segments = 1
    if sub:
        sub.levels = level
        if level == 0:
            sub.levels, on = 1, [m for m in stack if m.show_viewport]
            for m in on:
                m.show_viewport = False
            me = plain(o)
            for m in on:
                m.show_viewport = True
            old = [v.co.copy() for v in o.data.vertices]
            for v, w in zip(o.data.vertices, me.vertices):
                v.co = w.co
            o.data.update()
            sub.levels = 0
    me = plain(o)
    if old:
        for v, c in zip(o.data.vertices, old):
            v.co = c
        o.data.update()
    return me


def error(fine, coarse):
    """How far the lighter version strays from the smooth one."""
    t = tree(coarse)
    v = fine.vertices
    d = sorted(t.find_nearest(v[i].co)[3] for i in range(0, len(v), max(1, len(v) // 220)))
    return d[int(len(d) * .97)] if d else 0


# ---------------------------------------------------------------- density
plates = [o for o in parts if group(o) == 'Armour']
inside = [o for o in parts if group(o) == 'Inside']
extra = [o for o in parts if group(o) in ('Details', 'Lights')]
size = max(max(o.dimensions) for o in parts) if parts else 2
size = max(size, 2)
flat, smooth, up = {}, {}, []
for o in plates + inside:
    sub = next((m for m in o.modifiers if m.type == 'SUBSURF'), None)
    a = density(o, 0, False)
    if group(o) == 'Armour' or sub:
        smooth[o] = density(o, 2 if sub and sub.render_levels > 1 else 1, False)
    flat[o] = a
    if sub and group(o) == 'Armour':
        b = density(o, 1, False)
        e = error(smooth[o], a) - error(smooth[o], b)
        up.append((e, o, b))
total = sum(tris(m) for m in flat.values())
print('lightest: %d triangles' % total)

# ---------------------------------------------------------------- details and cut-outs follow the plate they belong to
names = {o.name: o for o in plates + inside}


def owner(o):
    base = o.name.split('_Details')[0].split('_Lights')[0].split('_Cuts')[0]
    if base in names:
        return [names[base]]
    return [q for n, q in names.items() if n.startswith(base + '_') and len(n) == len(base) + 2] or None


def settle(me, homes, lift=.0006):
    """Move points from the smooth plate onto the light one, at the same height above it."""
    A, B = [tree(density(h, 2, False, True)) if h['solid'] else tree(smooth[h]) for h in homes if h in smooth], [tree(flat[h]) for h in homes]
    if not A:
        return
    for v in me.vertices:
        co, no, _, d = min((t.find_nearest(v.co) for t in A), key=lambda x: x[3])
        if d > .03:
            continue
        h = (v.co - co).dot(no)
        best = None
        for t in B:
            hit = t.ray_cast(co + no * .02, -no, .06)
            if hit[0] is not None and hit[1].dot(no) > .2 and (best is None or hit[3] < best[3]):
                best = hit
        if best:
            v.co = best[0] + no * (max(h, .0004) + lift)
    me.update()


def recess(o, homes):
    """The openings of a plate as flat shapes: the floor of every cutter, laid on the surface."""
    piles = []
    for m in o.modifiers:
        if m.type != 'BOOLEAN' or not m.object:
            continue
        c = m.object
        V, F = [v.co.copy() for v in c.data.vertices], []
        for p in c.data.polygons:
            if len(p.vertices) >= 3 and p.index % 1 == 0:
                F.append(list(p.vertices))
        # every cutter is floor, top, then the walls: floor and top are the faces that share no point
        seen, floors, i = 0, [], 0
        while i < len(F):
            n = len(F[i])
            mid = lambda f: sum((V[k] for k in f), Vector()) / len(f)
            floors.append((F[i], (mid(F[i + 1]) - mid(F[i])).normalized()))  # the top lies outside the plate
            i += 2 + n
        both = any(x.type == 'MIRROR' for x in c.modifiers) or (any(x.type == 'MIRROR' for x in o.modifiers) and not o['half'])
        piles.append((V, floors, both))
    return piles


for o in plates + inside:  # is the mirror first (a centre part) or last?
    kinds = [m.type for m in o.modifiers if m.type in ('MIRROR', 'SOLIDIFY', 'SUBSURF')]
    o['half'] = bool(kinds) and kinds[0] == 'MIRROR' and len(kinds) > 1
    o['mirror'] = 'MIRROR' in kinds
    o['solid'] = 'SOLIDIFY' in kinds
B = bpy.data.materials.get('Recess')
finer = set()
limit = sum(tris(plain(o)) for o in extra)
for e, o, b in sorted(up, key=lambda x: -x[0] * max(x[1].dimensions)):  # more loops where the shape gains most
    more = tris(b) - tris(flat[o])
    if e > .0015 * size and total + limit + more < budget * 1.5:  # about a third of it goes again below
        flat[o], total = b, total + more
        finer.add(o)


def tuck(me, over, gap=.0045):
    """A light plate is a little flatter than a smooth one: press whatever lies under it back below its surface."""
    moved = 0
    for _ in range(2):
        for v in me.vertices:
            for t in over:
                co, no, _, d = t.find_nearest(v.co, .03)
                if co is None:
                    continue
                w = v.co - co
                h = w.dot(no)
                if -gap < h < .016 and (w - no * h).length < .0035:  # right behind or just through it, not beside its rim
                    v.co -= no * (h + gap)
                    moved += 1
        me.update()
    return moved


skins = {o: tree(density(o, 1 if o in finer else 0, False, True)) for o in plates if o['solid'] and '_Under' not in o.name}
n = 0
for o in inside + [o for o in plates if '_Under' in o.name]:
    n += tuck(flat[o], list(skins.values()))
print('points pressed back under the armour:', n)
loose = {}
for o in extra:
    homes = owner(o)
    me = plain(o)
    if homes:
        settle(me, homes, .0036 if group(o) == 'Lights' else .0016)  # lights over the dark openings
    loose[o] = (me, homes)
for o in plates:
    for V, floors, both in recess(o, [o]):
        T = tree(flat[o])
        P, F = [], []
        for f, away in floors:
            c = [V[i] for i in f]
            quad = len(c) == 4
            if not quad:  # points along long edges, so it bends with the plate
                e = []
                for a, b in zip(c, c[1:] + c[:1]):
                    k = max(1, round((b - a).length / .012))
                    e += [a.lerp(b, t / k) for t in range(k)]
                x = away.orthogonal().normalized()
                y, o0 = away.cross(x), sum(e, Vector()) / len(e)
                flat2 = [Vector(((v - o0).dot(x), (v - o0).dot(y))) for v in e]
                lo, hi = [min(v[k] for v in flat2) for k in (0, 1)], [max(v[k] for v in flat2) for k in (0, 1)]
                fill = [Vector((lo[0] + a * .010, lo[1] + b * .010)) for a in range(1, int((hi[0] - lo[0]) / .010) + 1) for b in range(1, int((hi[1] - lo[1]) / .010) + 1)]
                W2, _, shape, _, _, _ = delaunay_2d_cdt(flat2 + fill, [], [list(range(len(e)))], 1, 1e-6)
                deep = sum((v - o0).dot(away) for v in e) / len(e)
                c = [o0 + x * v[0] + y * v[1] + away * deep for v in W2]
            q = []
            if quad:  # split long ones, so they follow the curve
                nu, nv = max(1, round((c[1] - c[0]).length / .009)), max(1, round((c[2] - c[1]).length / .009))
                c = [(c[0].lerp(c[1], a / nu)).lerp(c[3].lerp(c[2], a / nu), b / nv) for b in range(nv + 1) for a in range(nu + 1)]
                shape = [[b * (nu + 1) + a, b * (nu + 1) + a + 1, (b + 1) * (nu + 1) + a + 1, (b + 1) * (nu + 1) + a] for b in range(nv) for a in range(nu)]
            for x in c:
                hit = T.ray_cast(x + away * .04, -away, .08)
                if hit[0] is None or hit[1].dot(away) < .1:
                    break
                q.append(hit[0] + hit[1] * .0022)
            if len(q) == len(c):
                k = len(P)
                P += q
                for g in shape:
                    z = [q[i] for i in g]
                    no = sum((z[i].cross(z[(i + 1) % len(z)]) for i in range(len(z))), Vector())
                    ring = [i + k for i in g]
                    F.append(ring if no.dot(away) > 0 else ring[::-1])
        if not F:
            continue
        if both:
            k = len(P)
            F += [[i + k for i in f][::-1] for f in F]
            P += [Vector((-p.x, p.y, p.z)) for p in P]
        me = bpy.data.meshes.new('cuts')
        me.from_pydata(P, [], F)
        me.materials.append(B)
        q = bpy.data.objects.new(o.name + '_Openings', me)
        scene.collection.objects.link(q)
        for g in o.vertex_groups:
            q.vertex_groups.new(name=g.name)
        near = tree(flat[o])
        for v in me.vertices:
            _, _, i, _ = near.find_nearest(v.co)
            w = flat[o].vertices[flat[o].polygons[i].vertices[0]].groups
            for g in w:
                q.vertex_groups[g.group].add([v.index], g.weight, 'REPLACE')
        loose[q] = (me, [o])

# ---------------------------------------------------------------- what can be seen
random.seed(4)
DIRS = []
for i in range(110):  # even directions over a sphere
    z = 1 - 2 * (i + .5) / 110
    a = i * 2.399963
    DIRS.append(Vector((math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z)))


def whole(meshes):
    V, F = [], []
    for me in meshes:
        k = len(V)
        V += [v.co.copy() for v in me.vertices]
        F += [[i + k for i in p.vertices] for p in me.polygons]
    return BVHTree.FromPolygons(V, F)


def strip(o, me, scenery):
    """Remove the faces that no direction reaches."""
    gone = []
    for p in me.polygons:
        n = p.normal
        c = p.center
        spots = [c] + [c.lerp(me.vertices[i].co, .72) for i in p.vertices]
        bend = max(abs((me.vertices[i].co - c).dot(n)) for i in p.vertices)  # a bent quad must not hide itself
        seen = 0
        for s in spots:
            s = s + n * (.0008 + bend * 1.2)
            for d in DIRS:
                if d.dot(n) > .08 and scenery.ray_cast(s, d, 12)[0] is None:
                    seen += 1
                    if seen >= 2:
                        break
            if seen >= 2:
                break
        if seen < 2:
            gone.append(p.index)
    if gone:
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in gone], context='FACES')
        bm.to_mesh(me)
        bm.free()
    return len(gone)


shown = {o: me for o, me in flat.items() if group(o) == 'Armour'}
core = {o: me for o, me in flat.items() if group(o) == 'Inside'}
all_, bare = whole(list(flat.values())), whole(list(core.values()))
before = sum(tris(m) for m in flat.values()) + sum(tris(m) for m, _ in loose.values())
for o, me in shown.items():
    strip(o, me, all_)
for o, me in core.items():
    strip(o, me, bare)
for o, (me, homes) in loose.items():
    strip(o, me, all_ if not homes or group(homes[0]) == 'Armour' else bare)
print('with details: %d, without hidden faces: %d' % (before, sum(tris(m) for m in flat.values()) + sum(tris(m) for m, _ in loose.values())))

# ---------------------------------------------------------------- put it back into objects and merge
final = []
for o, me in {**flat, **{o: m for o, (m, _) in loose.items()}}.items():
    o.hide_viewport = False
    if not len(me.polygons):
        continue
    for m in list(o.modifiers):
        o.modifiers.remove(m)
    o.data = me
    final.append(o)
for o, (me, homes) in loose.items():
    if o in final and homes and homes[0] in final:
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        homes[0].select_set(True)
        bpy.context.view_layer.objects.active = homes[0]
        bpy.ops.object.join()
        final.remove(o)
final = [o for o in final]
rig.data.pose_position = 'POSE'
for o in final:
    me = o.data
    if len(me.polygons):
        me.set_sharp_from_angle(angle=math.radians(42))
    for v in me.vertices:
        w = sorted(((g.weight, g.group) for g in v.groups if g.weight > 0), reverse=True)
        if len(w) > 4:
            for x, g in w[4:]:
                o.vertex_groups[g].remove([v.index])
            t = sum(x for x, g in w[:4])
            for x, g in w[:4]:
                o.vertex_groups[g].add([v.index], x / t, 'REPLACE')
    used = {g.group for v in me.vertices for g in v.groups}
    for g in [g for g in o.vertex_groups if g.index not in used]:
        o.vertex_groups.remove(g)
    m = o.modifiers.new('Armature', 'ARMATURE')
    m.object = rig
    o.parent = rig
    kind = 'Body_' if o in core else 'Armor_'
    o.name = kind + o.name
    me.name = o.name
faces = [len(p.vertices) for o in final for p in o.data.polygons]
print('game mesh: %d triangles, %d faces, %.0f%% quads, %d meshes' % (sum(n - 2 for n in faces), len(faces), 100 * sum(n == 4 for n in faces) / len(faces), len(final)))
print('per kind:', {k: sum(tris(o.data) for o in final if o.name.startswith(k)) for k in ('Armor_', 'Body_')})
bpy.ops.object.select_all(action='DESELECT')
for o in [rig, *final]:
    o.hide_set(False)
    o.select_set(True)
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.export_scene.fbx(
    filepath=out, use_selection=True, object_types={'ARMATURE', 'MESH'},
    apply_scale_options='FBX_SCALE_ALL', axis_forward='-Z', axis_up='Y',
    mesh_smooth_type='FACE', colors_type='SRGB', add_leaf_bones=False,
    primary_bone_axis='Y', secondary_bone_axis='X', armature_nodetype='NULL',
    bake_anim=True, bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
    bake_anim_use_all_actions=True, bake_anim_force_startend_keying=True,
    bake_anim_step=1.0, bake_anim_simplify_factor=.01)
print('exported', out)
