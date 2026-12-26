"""Write a skinned, animated character to a binary FBX 7.4 file. Needs numpy only.

Used by characters that are generated in code. The layout follows what Blender's exporter writes.
Units are centimetres, Y up, +Z forward.

    write(path, bones, meshes, materials, clips)

bones      list of dicts: name, parent (index or -1), t (3), pre (3x3 rest rotation relative to the parent)
meshes     list of Mesh
materials  dict name -> dict(color, shininess, specular, emissive, textures)
           textures is optional: {'DiffuseColor' | 'NormalMap' | 'EmissiveColor': path of a png or jpg}; the files are embedded
clips      list of dicts: name, fps, rot {bone index: (frames, 3) euler degrees}, pos {bone index: (frames, 3)}
           The rotation is relative to the rest pose, which is stored as pre-rotation: at rest every bone reads 0, 0, 0.
"""
import os, struct, zlib
import numpy as np

TICKS = 46186158000  # FBX time units per second
FOOT_ID = bytes.fromhex('fabcab09d0c8d466b176fb831cf7267e')
FOOT_END = bytes.fromhex('f85a8c6adef5d97eece90ce3758f290b')
FILE_ID = bytes.fromhex('28b32aebb624ccc2bfc8b02aa92bfcf1')


class Mesh:
    """name, V (n,3), polys [vertex indices], normals and uvs per polygon corner, mats (one name per polygon),
    weights {bone index: (vertex indices, weights)}

    user    attributes of your own: {name: (type, mapping, values)}, such as {'density': ('Float', 'ByVertice', array)}.
            mapping is ByVertice (points), ByPolygonVertex (corners) or ByPolygon (faces); values may be text
    colors  {name: (corners, 4)}
    props   custom properties on the object: {name: number or text}"""

    def __init__(self, name, V, polys, normals, uvs, mats, weights, user=None, colors=None, props=None):
        self.user, self.colors, self.props = user or {}, colors or {}, props or {}
        self.name, self.V, self.polys, self.normals = name, V, polys, normals
        self.uvs, self.mats, self.weights = uvs, mats, weights


class Long(int):
    """An integer stored as 64 bits."""


class N:
    """One FBX node."""

    def __init__(self, name, *props):
        self.name, self.props, self.kids = name, props, []

    def add(self, name, *props):
        k = N(name, *props)
        self.kids.append(k)
        return k

    def p70(self, *rows):
        block = self.add('Properties70')
        for row in rows:
            block.add('P', *row)
        return block


def _prop(v):
    if isinstance(v, (bool, np.bool_)):
        return b'C' + struct.pack('<?', v)
    if isinstance(v, Long):
        return b'L' + struct.pack('<q', v)
    if isinstance(v, (int, np.integer)):
        return b'I' + struct.pack('<i', v)
    if isinstance(v, (float, np.floating)):
        return b'D' + struct.pack('<d', v)
    if isinstance(v, str):
        raw = v.encode()
        return b'S' + struct.pack('<I', len(raw)) + raw
    if isinstance(v, bytes):
        return b'R' + struct.pack('<I', len(v)) + v
    code = {'f8': b'd', 'f4': b'f', 'i4': b'i', 'i8': b'l'}[v.dtype.str[1:]]
    raw, n, packed = v.tobytes(), v.size, 0
    if len(raw) > 128:
        raw, packed = zlib.compress(raw, 6), 1
    return code + struct.pack('<III', n, packed, len(raw)) + raw


def _node(node, start, last=False):
    props = b''.join(map(_prop, node.props))
    name = node.name.encode()
    out = [props]
    at = start + 13 + len(name) + len(props)
    for i, k in enumerate(node.kids):
        raw = _node(k, at, i == len(node.kids) - 1)
        out.append(raw)
        at += len(raw)
    if node.kids or (not node.props and not last) or node.name in ('AnimationStack', 'AnimationLayer'):
        out.append(b'\0' * 13)
        at += 13
    return struct.pack('<IIIB', at, len(node.props), len(props), len(name)) + name + b''.join(out)


def dump(nodes, version=7400):
    out = [b'Kaydara FBX Binary  \0\x1a\0' + struct.pack('<I', version)]
    at = 27
    for n in nodes:
        raw = _node(n, at)
        out.append(raw)
        at += len(raw)
    pad = 16 - (at + 13 + 16 + 4) % 16
    out.append(b'\0' * 13 + FOOT_ID + b'\0' * 4 + b'\0' * pad + struct.pack('<I', version) + b'\0' * 120 + FOOT_END)
    return b''.join(out)


def write(path, bones, meshes, materials, clips):
    ids = iter(range(1000001, 10 ** 9))
    new = lambda: Long(next(ids))
    label = lambda name, kind: name + '\0\x01' + kind
    objects, links, count = N('Objects'), N('Connections'), {}

    def obj(kind, name, cls, sub):
        count[kind] = count.get(kind, 0) + 1
        i = new()
        return i, objects.add(kind, i, label(name, cls), sub)

    def link(child, parent, prop=None):
        links.add('C', 'OO', child, parent) if prop is None else links.add('C', 'OP', child, parent, prop)

    def model(name, sub, *props):
        i, m = obj('Model', name, 'Model', sub)
        m.add('Version', 232)
        m.p70(*props, ('DefaultAttributeIndex', 'int', 'Integer', '', 0), ('InheritType', 'enum', '', '', 1))
        m.add('MultiLayer', 0); m.add('MultiTake', 0); m.add('Shading', True); m.add('Culling', 'CullingOff')
        return i

    # --- skeleton
    world, bone_ids = [], []
    for b in bones:
        local = np.eye(4)
        local[:3, :3], local[:3, 3] = b['pre'], b['t']
        world.append(local if b['parent'] < 0 else world[b['parent']] @ local)
        r = np.asarray(b['pre'])  # R = Rz Ry Rx
        y = np.arcsin(np.clip(-r[2, 0], -1, 1))
        euler = np.degrees([np.arctan2(r[2, 1], r[2, 2]), y, np.arctan2(r[1, 0], r[0, 0])])
        zero = (0.0, 0.0, 0.0)
        i = model(b['name'], 'LimbNode',
                  ('RotationActive', 'bool', '', '', 1),
                  ('PreRotation', 'Vector3D', 'Vector', '', *map(float, euler)),
                  ('Lcl Translation', 'Lcl Translation', '', 'A+', *map(float, b['t'])),
                  ('Lcl Rotation', 'Lcl Rotation', '', 'A+', *zero),
                  ('Lcl Scaling', 'Lcl Scaling', '', 'A+', 1.0, 1.0, 1.0))
        a, attr = obj('NodeAttribute', b['name'], 'NodeAttribute', 'LimbNode')
        attr.add('TypeFlags', 'Skeleton')
        attr.p70(('Size', 'double', 'Number', '', 3.0))
        link(i, Long(0) if b['parent'] < 0 else bone_ids[b['parent']])
        link(a, i)
        bone_ids.append(i)
    flat = lambda m: np.asarray(m, 'f8').T.ravel()

    # --- materials
    mat_ids, images = {}, {}
    for name, m in materials.items():
        i, node = obj('Material', name, 'Material', '')
        node.add('Version', 102); node.add('ShadingModel', 'Phong'); node.add('MultiLayer', 0)
        c = tuple(map(float, m['color']))
        glow = m.get('emissive')
        spec = float(m.get('specular', 0.25))
        node.p70(('DiffuseColor', 'Color', '', 'A', *c),
                 ('EmissiveColor', 'Color', '', 'A', *map(float, glow or (0, 0, 0))),
                 ('EmissiveFactor', 'Number', '', 'A', 1.0 if glow else 0.0),
                 ('SpecularColor', 'Color', '', 'A', 1.0, 1.0, 1.0),
                 ('SpecularFactor', 'Number', '', 'A', spec),
                 ('Shininess', 'Number', '', 'A', float(m['shininess'])),
                 ('ShininessExponent', 'Number', '', 'A', float(m['shininess'])))
        mat_ids[name] = i
        for prop, file in m.get('textures', {}).items():
            if file not in images:
                short = os.path.basename(file)
                stem = os.path.splitext(short)[0]
                vi, video = obj('Video', stem, 'Video', 'Clip')
                video.add('Type', 'Clip')
                video.p70(('Path', 'KString', 'XRefUrl', '', 'textures/' + short))
                video.add('UseMipMap', 0); video.add('Filename', 'textures/' + short); video.add('RelativeFilename', 'textures/' + short)
                with open(file, 'rb') as f:
                    video.add('Content', f.read())
                ti, tex = obj('Texture', stem, 'Texture', '')
                tex.add('Type', 'TextureVideoClip'); tex.add('Version', 202); tex.add('TextureName', label(stem, 'Texture'))
                tex.p70(('UVSet', 'KString', '', '', 'UVMap'), ('UseMaterial', 'bool', '', '', 1))
                tex.add('Media', label(stem, 'Video')); tex.add('FileName', 'textures/' + short); tex.add('RelativeFilename', 'textures/' + short)
                tex.add('ModelUVTranslation', 0.0, 0.0); tex.add('ModelUVScaling', 1.0, 1.0)
                tex.add('Texture_Alpha_Source', 'None'); tex.add('Cropping', 0, 0, 0, 0)
                link(vi, ti)
                images[file] = ti
            link(images[file], i, prop)

    # --- meshes
    pose = [(bone_ids[i], flat(w)) for i, w in enumerate(world)]
    for mesh in meshes:
        used = list(dict.fromkeys(mesh.mats))
        mi = model(mesh.name, 'Mesh', ('Lcl Translation', 'Lcl Translation', '', 'A', 0.0, 0.0, 0.0),
                   *((k, 'KString', '', 'AU', v) if isinstance(v, str) else (k, 'double', 'Number', 'AU', float(v)) for k, v in mesh.props.items()))
        link(mi, Long(0))
        gi, g = obj('Geometry', mesh.name, 'Geometry', 'Mesh')
        link(gi, mi)
        for name in used:
            link(mat_ids[name], mi)
        g.add('Properties70')
        g.add('GeometryVersion', 124)
        g.add('Vertices', np.round(np.asarray(mesh.V, 'f8'), 4).ravel())
        idx = np.concatenate([np.asarray(p, 'i4') for p in mesh.polys])
        ends = np.cumsum([len(p) for p in mesh.polys]) - 1
        signed = idx.copy()
        signed[ends] = -signed[ends] - 1
        g.add('PolygonVertexIndex', signed)

        def layer(kind, version, mapping, reference, name='', at=0):
            e = g.add(kind, at)
            e.add('Version', version); e.add('Name', name)
            e.add('MappingInformationType', mapping); e.add('ReferenceInformationType', reference)
            return e
        layer('LayerElementNormal', 101, 'ByPolygonVertex', 'Direct').add('Normals', np.round(np.asarray(mesh.normals, 'f8'), 4).ravel())
        uv = layer('LayerElementUV', 101, 'ByPolygonVertex', 'IndexToDirect', 'UVMap')
        uv.add('UV', np.round(np.asarray(mesh.uvs, 'f8'), 6).ravel())
        uv.add('UVIndex', np.arange(len(idx), dtype='i4'))
        layer('LayerElementMaterial', 101, 'ByPolygon', 'IndexToDirect').add(
            'Materials', np.array([used.index(m) for m in mesh.mats], 'i4'))
        extra = []
        for k, (name, c) in enumerate(mesh.colors.items()):
            layer('LayerElementColor', 101, 'ByPolygonVertex', 'Direct', name, k).add('Colors', np.asarray(c, 'f8').ravel())
            extra.append(('LayerElementColor', k))
        # user data: one layer per mapping, one array per attribute, the way the FBX SDK and Houdini write it
        for k, mapping in enumerate(dict.fromkeys(m for _, m, _ in mesh.user.values())):
            e = layer('LayerElementUserData', 101, mapping, 'Direct', 'UserDataLayer%d' % k, k)
            e.add('UserDataId', k)
            for name, (kind, where, values) in mesh.user.items():
                if where == mapping:
                    a = e.add('UserDataArray')
                    a.add('UserDataType', kind); a.add('UserDataName', name)
                    if isinstance(values[0], str):
                        a.add('UserData', *values)
                    else:
                        values = np.asarray(values)
                        a.add('UserData', values.astype('i4' if values.dtype.kind == 'i' else 'f8').ravel())
            extra.append(('LayerElementUserData', k))
        for i in range(1 + max([k for _, k in extra], default=0)):
            la = g.add('Layer', i)
            la.add('Version', 100)
            for kind, k in [(n, 0) for n in ('LayerElementNormal', 'LayerElementUV', 'LayerElementMaterial')] + extra:
                if k == i:
                    e = la.add('LayerElement')
                    e.add('Type', kind); e.add('TypedIndex', k)

        if not mesh.weights:
            continue
        si, skin = obj('Deformer', mesh.name, 'Deformer', 'Skin')
        skin.add('Version', 101); skin.add('Link_DeformAcuracy', 50.0)
        link(si, gi)
        for b, (vi, w) in sorted(mesh.weights.items()):
            ci, cl = obj('Deformer', bones[b]['name'], 'SubDeformer', 'Cluster')
            cl.add('Version', 100); cl.add('UserData', '', '')
            cl.add('Indexes', np.asarray(vi, 'i4')); cl.add('Weights', np.asarray(w, 'f8'))
            cl.add('Transform', flat(np.linalg.inv(world[b])))
            cl.add('TransformLink', flat(world[b]))
            link(ci, si); link(bone_ids[b], ci)
        pose.append((mi, flat(np.eye(4))))

    pi, po = obj('Pose', 'BindPose', 'Pose', 'BindPose')
    po.add('Type', 'BindPose'); po.add('Version', 100); po.add('NbPoseNodes', len(pose))
    for i, m in pose:
        n = po.add('PoseNode')
        n.add('Node', i); n.add('Matrix', m)

    # --- animation
    takes = N('Takes')
    takes.add('Current', clips[0]['name'] if clips else '')
    stop = 0
    for clip in clips:
        frames = len(next(iter({**clip['rot'], **clip['pos']}.values())))
        times = np.round(np.arange(frames) * TICKS / clip['fps']).astype('i8')
        end = Long(times[-1])
        stop = max(stop, end)
        sti, st = obj('AnimationStack', clip['name'], 'AnimStack', '')
        st.p70(('LocalStop', 'KTime', 'Time', '', end), ('ReferenceStop', 'KTime', 'Time', '', end))
        li, _ = obj('AnimationLayer', clip['name'], 'AnimLayer', '')
        link(li, sti)
        for table, tag, prop in ((clip['pos'], 'T', 'Lcl Translation'), (clip['rot'], 'R', 'Lcl Rotation')):
            for b, values in table.items():
                ni, cn = obj('AnimationCurveNode', tag, 'AnimCurveNode', '')
                cn.p70(*(('d|' + ax, 'Number', '', 'A', float(values[0][k])) for k, ax in enumerate('XYZ')))
                link(ni, li); link(ni, bone_ids[b], prop)
                for k, ax in enumerate('XYZ'):
                    ci, cu = obj('AnimationCurve', '', 'AnimCurve', '')
                    cu.add('Default', 0.0); cu.add('KeyVer', 4008)
                    cu.add('KeyTime', times); cu.add('KeyValueFloat', np.asarray(values)[:, k].astype('f4'))
                    cu.add('KeyAttrFlags', np.array([24836], 'i4'))  # linear
                    cu.add('KeyAttrDataFloat', np.array([0, 0, 9.419963346924634e-30, 0], 'f4'))
                    cu.add('KeyAttrRefCount', np.array([frames], 'i4'))
                    link(ci, ni, 'd|' + ax)
        take = takes.add('Take', clip['name'])
        take.add('FileName', clip['name'] + '.tak')
        take.add('LocalTime', Long(0), end); take.add('ReferenceTime', Long(0), end)

    # --- document
    maker = 'character-lab fbx_writer'
    head = N('FBXHeaderExtension')
    head.add('FBXHeaderVersion', 1003); head.add('FBXVersion', 7400); head.add('EncryptionType', 0)
    stamp = head.add('CreationTimeStamp')
    for k, v in (('Version', 1000), ('Year', 2026), ('Month', 1), ('Day', 1), ('Hour', 0), ('Minute', 0), ('Second', 0), ('Millisecond', 0)):
        stamp.add(k, v)
    head.add('Creator', maker)
    info = head.add('SceneInfo', label('GlobalInfo', 'SceneInfo'), 'UserData')
    info.add('Type', 'UserData'); info.add('Version', 100)
    meta = info.add('MetaData')
    meta.add('Version', 100)
    for k in ('Title', 'Subject', 'Author', 'Keywords', 'Revision', 'Comment'):
        meta.add(k, '')
    info.p70(('DocumentUrl', 'KString', 'Url', '', '/' + maker), ('SrcDocumentUrl', 'KString', 'Url', '', '/' + maker),
             ('Original', 'Compound', '', ''), ('Original|ApplicationName', 'KString', '', '', maker),
             ('LastSaved', 'Compound', '', ''), ('LastSaved|ApplicationName', 'KString', '', '', maker))
    gs = N('GlobalSettings')
    gs.add('Version', 1000)
    whole = lambda k, v: (k, 'int', 'Integer', '', v)
    gs.p70(whole('UpAxis', 1), whole('UpAxisSign', 1), whole('FrontAxis', 2), whole('FrontAxisSign', 1),
           whole('CoordAxis', 0), whole('CoordAxisSign', 1), whole('OriginalUpAxis', -1), whole('OriginalUpAxisSign', 1),
           ('UnitScaleFactor', 'double', 'Number', '', 1.0), ('OriginalUnitScaleFactor', 'double', 'Number', '', 1.0),
           ('AmbientColor', 'ColorRGB', 'Color', '', 0.0, 0.0, 0.0),
           ('DefaultCamera', 'KString', '', '', 'Producer Perspective'), ('TimeMode', 'enum', '', '', 6),
           ('TimeSpanStart', 'KTime', 'Time', '', Long(0)), ('TimeSpanStop', 'KTime', 'Time', '', Long(stop or TICKS)),
           ('CustomFrameRate', 'double', 'Number', '', 30.0))
    docs = N('Documents')
    docs.add('Count', 1)
    doc = docs.add('Document', new(), 'Scene', 'Scene')
    doc.p70(('SourceObject', 'object', '', ''), ('ActiveAnimStackName', 'KString', '', '', clips[0]['name'] if clips else ''))
    doc.add('RootNode', Long(0))
    defs = N('Definitions')
    defs.add('Version', 100); defs.add('Count', 1 + sum(count.values()))
    defs.add('ObjectType', 'GlobalSettings').add('Count', 1)
    for kind, n in count.items():
        defs.add('ObjectType', kind).add('Count', n)
    data = dump([head, N('FileId', FILE_ID), N('CreationTime', '1970-01-01 10:00:00:000'), N('Creator', maker),
                 gs, docs, N('References'), defs, objects, links, takes])
    with open(path, 'wb') as f:
        f.write(data)
