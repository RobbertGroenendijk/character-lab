#!/usr/bin/env python3
"""Check that character FBX files are ready for the viewer and for Unreal.

    python3 tools/validate_fbx.py                      # every character in the catalog
    python3 tools/validate_fbx.py path/to/SK_Name.fbx  # specific files

Standard library only, so it also runs in Blender's Python and Houdini's hython.
Exits with 1 if any file has an error. Warnings do not fail the run.
"""
import json, os, re, struct, sys, zlib
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_INFLUENCES = 8      # error above this
VIEWER_INFLUENCES = 4   # warning above this: three.js keeps only 4 per vertex


class Node:
    __slots__ = ('name', 'props', 'kids')

    def __init__(self, name, props, kids):
        self.name, self.props, self.kids = name, props, kids

    def all(self, name):
        return [k for k in self.kids if k.name == name]

    def get(self, name):
        return next((k for k in self.kids if k.name == name), None)

    def value(self, name, default=None):
        k = self.get(name)
        return k.props[0] if k and k.props else default


def parse(path):
    data = open(path, 'rb').read()
    if data[:18] != b'Kaydara FBX Binary':
        raise ValueError('not a binary FBX (export as binary, not ASCII)')
    version = struct.unpack_from('<I', data, 23)[0]
    head, head_size = ('<QQQB', 25) if version >= 7500 else ('<IIIB', 13)
    scalars = {'Y': '<h', 'C': '<?', 'I': '<i', 'F': '<f', 'D': '<d', 'L': '<q', 'B': '<b'}
    arrays = {'f': 'f', 'd': 'd', 'l': 'q', 'i': 'i', 'b': 'b', 'c': 'b'}

    def prop(p):
        t = chr(data[p]); p += 1
        if t in scalars:
            return struct.unpack_from(scalars[t], data, p)[0], p + struct.calcsize(scalars[t])
        if t in 'SR':
            n = struct.unpack_from('<I', data, p)[0]; raw = data[p + 4:p + 4 + n]
            return (raw.decode('utf8', 'replace') if t == 'S' else raw), p + 4 + n
        if t in arrays:
            n, enc, size = struct.unpack_from('<III', data, p); p += 12
            raw = data[p:p + size]
            if enc:
                raw = zlib.decompress(raw)
            return struct.unpack('<%d%s' % (n, arrays[t]), raw), p + size
        raise ValueError('unknown FBX property type %r' % t)

    def node(p):
        end, count, _, name_len = struct.unpack_from(head, data, p)
        if end == 0:
            return None, p + head_size
        p += head_size
        name = data[p:p + name_len].decode(); p += name_len
        props, kids = [], []
        for _ in range(count):
            v, p = prop(p); props.append(v)
        while p < end:
            k, p = node(p)
            if k is None:
                break
            kids.append(k)
        return Node(name, props, kids), end

    p, kids = 27, []
    while p < len(data) - head_size:
        k, p = node(p)
        if k is None:
            break
        kids.append(k)
    return version, Node('', [], kids)


def p70(node):
    block = node.get('Properties70') if node else None
    return {p.props[0]: p.props[4:] for p in block.all('P')} if block else {}


def clean(name):
    return name.split('\x00')[0]


def validate(path):
    errors, warnings, info = [], [], {}
    version, root = parse(path)
    objects, conns = root.get('Objects'), root.get('Connections')
    if not objects or not conns:
        return ['file has no objects'], [], {}

    parent_of, children_of = {}, {}
    for c in conns.all('C'):
        child, parent = c.props[1], c.props[2]
        parent_of.setdefault(child, []).append(parent)
        children_of.setdefault(parent, []).append(child)

    models = {m.props[0]: m for m in objects.all('Model')}
    bones = {i: m for i, m in models.items() if m.props[2] in ('LimbNode', 'Root')}
    geos = {g.props[0]: g for g in objects.all('Geometry') if g.props[2] == 'Mesh'}
    deformers = {d.props[0]: d for d in objects.all('Deformer')}
    settings = p70(root.get('GlobalSettings'))

    # --- skeleton
    names = [clean(b.props[1]) for b in bones.values()]
    roots = [i for i in bones if not any(p in bones for p in parent_of.get(i, []))]
    if not bones:
        errors.append('no skeleton: the file contains no bones')
    elif len(roots) != 1:
        errors.append('skeleton needs exactly one root bone, found %d: %s'
                      % (len(roots), ', '.join(clean(bones[i].props[1]) for i in roots)))
    dupes = [n for n, c in Counter(n.lower() for n in names).items() if c > 1]
    if dupes:
        errors.append('duplicate bone names (Unreal ignores case): ' + ', '.join(dupes))
    odd = [n for n in names if not re.fullmatch(r'[A-Za-z0-9_\-]+', n)]
    if odd:
        warnings.append('bone names should use only letters, digits, _ and -: ' + ', '.join(odd))
    for i in roots:
        for p in parent_of.get(i, []):
            if p in models and models[p].props[2] == 'Null' and clean(models[p].props[1]) != 'Armature':
                warnings.append('the skeleton sits under a null called "%s"; Unreal may import that as an extra '
                                'root bone. In Blender, name the armature object "Armature"'
                                % clean(models[p].props[1]))

    # --- meshes and skin weights
    tris = verts = 0
    top_influences = 0
    if not geos:
        errors.append('no mesh in the file')
    for gid, g in geos.items():
        owner = next((clean(models[p].props[1]) for p in parent_of.get(gid, []) if p in models), clean(g.props[1]))
        n = len(g.value('Vertices', ())) // 3
        size = 0
        for idx in g.value('PolygonVertexIndex', ()):
            size += 1
            if idx < 0:
                tris += max(size - 2, 0); size = 0
        verts += n
        if not g.get('LayerElementUV'):
            warnings.append('mesh "%s" has no UVs; it needs them before it can use textures' % owner)
        if not g.get('LayerElementNormal'):
            warnings.append('mesh "%s" has no normals' % owner)

        skins = [d for d in children_of.get(gid, []) if d in deformers and deformers[d].props[2] == 'Skin']
        if not skins:
            errors.append('mesh "%s" is not skinned to a skeleton' % owner)
            continue
        total, count = [0.0] * n, [0] * n
        for s in skins:
            for cid in children_of.get(s, []):
                cluster = deformers.get(cid)
                if cluster is None or cluster.props[2] != 'Cluster':
                    continue
                if not any(b in bones for b in children_of.get(cid, [])):
                    errors.append('mesh "%s" has a weight group with no bone' % owner)
                for v, w in zip(cluster.value('Indexes', ()), cluster.value('Weights', ())):
                    if w > 1e-5:
                        total[v] += w; count[v] += 1
        loose = sum(c == 0 for c in count)
        off = sum(c > 0 and abs(t - 1) > 0.01 for c, t in zip(count, total))
        high = max(count, default=0)
        top_influences = max(top_influences, high)
        if loose:
            errors.append('mesh "%s": %d of %d vertices have no weights' % (owner, loose, n))
        if off:
            warnings.append('mesh "%s": weights are not normalised on %d vertices' % (owner, off))
        if high > MAX_INFLUENCES:
            errors.append('mesh "%s": up to %d bones per vertex, limit is %d' % (owner, high, MAX_INFLUENCES))
        elif high > VIEWER_INFLUENCES:
            warnings.append('mesh "%s": up to %d bones per vertex; the web viewer uses the strongest %d'
                            % (owner, high, VIEWER_INFLUENCES))

    # --- transforms: leftover scale is a common cause of tiny or huge characters in Unreal
    for m in models.values():
        s = p70(m).get('Lcl Scaling')
        if s and any(abs(v - 1) > 1e-3 for v in s[:3]):
            warnings.append('"%s" has scale %s; apply scale before export'
                            % (clean(m.props[1]), tuple(round(v, 4) for v in s[:3])))

    info.update(
        fbx_version=version, triangles=tris, vertices=verts, bones=len(bones),
        root=', '.join(clean(bones[i].props[1]) for i in roots), max_influences=top_influences,
        unit_cm=settings.get('UnitScaleFactor', [None])[0], up='XYZ'[settings.get('UpAxis', [1])[0]],
        clips=[clean(a.props[1]) for a in objects.all('AnimationStack')])
    return errors, warnings, info


def main(paths):
    if not paths:
        with open(os.path.join(ROOT, 'characters', 'catalog.json')) as f:
            rows = json.load(f)
        paths = [os.path.join(ROOT, 'characters', r['Fbx']) for r in rows]
    failed = False
    for path in paths:
        print('\n' + os.path.relpath(path))
        try:
            errors, warnings, info = validate(path)
        except (OSError, ValueError, struct.error, zlib.error) as e:
            errors, warnings, info = [str(e)], [], {}
        for k, v in info.items():
            print('  %-15s %s' % (k, ', '.join(v) if isinstance(v, list) else v))
        for w in warnings:
            print('  warning: ' + w)
        for e in errors:
            print('  ERROR: ' + e)
        print('  ' + ('FAILED' if errors else 'ok'))
        failed |= bool(errors)
    return int(failed)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
