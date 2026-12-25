"""Puts Rampart together: mirrors the left half, adds the idle and writes the FBX."""
import os
import numpy as np
import fbx_writer
from motion import bake as bake_motion
from hard import vec

SIDES = ((1, 'L'), (-1, 'R'))
FING = ('index', 'middle', 'ring', 'pinky')
COLOURS = {'white': (.50, .515, .54), 'black': (.024, .026, .030), 'dark': (.052, .055, .062), 'steel': (.24, .25, .27), 'chrome': (.52, .54, .57), 'orange': (.60, .165, .012), 'grey': (.26, .275, .30), 'glow': (1, .42, .08)}


def move(p):
    wave = lambda n=1, off=0.0: np.sin(n * p - off)
    look = 12 * np.tanh(2.2 * wave(1, .5)) / np.tanh(2.2)
    out = {'pelvis': (.3 * wave(2, .3), .7 * wave(1, .2), .6 * wave(1)), 'spine_01': (.5 * wave(2), .4 * wave(1, .3), -.4 * wave(1)), 'spine_02': (.7 * wave(2, .1), .5 * wave(1, .4), -.4 * wave(1)),
           'chest': (-1.3 * wave(2, .3), .5 * wave(1, .5), 0), 'neck': (.8 * wave(2, .6), look * .4, 0), 'head': (1.2 * wave(1, 1.6), look * .6, 1.0 * wave(1, .9))}
    for s, S in SIDES:
        out['clavicle_' + S] = (0, 0, 1.2 * s * wave(2, .45))
        out['upperarm_' + S] = (1.4 * wave(1, .9 + .5 * s), 0, s * (.8 + .8 * wave(2, .8)))
        out['lowerarm_' + S] = (-1.6 - 1.6 * wave(1, 1.4 + .5 * s), 0, 0)
        out['hand_' + S] = (1.5 * wave(1, 1.9 + .5 * s), 0, 0)
        for k, f in enumerate(FING):
            for i in (1, 2, 3):
                out['%s_%02d_%s' % (f, i, S)] = (0, 0, -s * (3 + 3 * wave(2, 1.2 + .4 * k + .3 * s)))
    return out


def shift(p):
    return vec(.014 * np.sin(p), .006 * np.sin(2 * p) - .009, .005 * np.sin(p - .9))


def export(m, K, here, preview):
    cm, bones = 100.0, []
    for b in m.bones:
        if b['parent'] < 0:
            pre, at = b['rot'], b['at']
        else:
            q = m.bones[b['parent']]
            pre, at = q['rot'].T @ b['rot'], q['rot'].T @ (b['at'] - q['at'])
        bones.append(dict(name=b['name'], parent=b['parent'], t=at * cm, pre=pre))
    out = os.path.join(here, '..', 'export')
    if preview:
        look = {k: dict(color=c, shininess=30, specular=.4) for k, c in COLOURS.items()}
        look['plate'] = look['white']; look['plate_dark'] = look['grey']
        for p in K.plates:
            p.st, p.mat = p.D[np.concatenate(p.F)], 'plate' if p.tint > .7 else 'plate_dark'
        for b in [p.parts for p in K.plates] + list(K.body.values()):
            b.st, b.mats = np.zeros((len(b.N), 2)), b.M
    else:
        import paint
        look = paint.paint(K, COLOURS, os.path.join(out, 'textures'), 'T_Rampart')
    other = lambda b: b[:-2] + '_R' if b.endswith('_L') else b
    meshes = []

    def add(name, V, F, N, st, mats, W, s):
        V, w = np.asarray(V) * (s * cm, cm, cm), {}
        N, st = np.asarray(N) * (s, 1, 1), np.asarray(st)
        if s < 0:
            ends = np.r_[0, np.cumsum([len(f) for f in F])]
            order = np.concatenate([np.arange(b - 1, a - 1, -1) for a, b in zip(ends, ends[1:])])
            F, N, st = [f[::-1] for f in F], N[order], st[order]
        for i, pairs in enumerate(W):
            for b, x in pairs:
                k = w.setdefault(m.index[other(b) if s < 0 else b], ([], []))
                k[0].append(i); k[1].append(x)
        meshes.append(fbx_writer.Mesh(name, V, [list(map(int, f)) for f in F], N, st, mats, w))
    for p in K.plates:
        for s, tag in ((1, '_L'), (-1, '_R')) if p.mirror else ((1, ''),):
            q, n = p.parts, len(p.V)
            V, F = np.vstack([p.V] + ([q.V] if q.F else [])), list(p.F) + [[n + i for i in f] for f in q.F]
            N, st = np.vstack([p.N] + ([q.N] if q.F else [])), np.vstack([p.st] + ([q.st] if q.F else []))
            add('Armor_' + p.name + tag, V, F, N, st, [p.mat] * len(p.F) + list(q.mats if q.F else []), [[(p.bone, 1.0)]] * len(V), s)
    for k, b in K.body.items():
        for s, tag in ((1, ''),) if k == 'C' else ((1, '_L'), (-1, '_R')):
            add('Body_Machinery' + tag, b.V, b.F, b.N, b.st, b.mats, b.W, s)
    clip = bake_motion(m, move, shift, [('thigh_' + S, 'calf_' + S, 'foot_' + S) for _, S in SIDES])
    clip['pos'] = {k: v * cm for k, v in clip['pos'].items()}
    used = {x for q in meshes for x in q.mats}
    path = os.path.join(out, 'SK_Rampart.fbx')
    fbx_writer.write(path, bones, meshes, {k: v for k, v in look.items() if k in used}, [clip])
    t = lambda q: sum(len(f) - 2 for f in q.polys)
    a, b = sum(t(q) for q in meshes if q.name.startswith('Armor')), sum(t(q) for q in meshes if q.name.startswith('Body'))
    print('%d meshes, %d bones, %d triangles (%d armour, %d machinery), %.1f MB' % (len(meshes), len(bones), a + b, a, b, os.path.getsize(path) / 1e6))
