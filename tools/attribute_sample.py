#!/usr/bin/env python3
"""Makes the attribute sample: a shape that carries one attribute of every sort, to try the Attributes view.

    python3 tools/attribute_sample.py
"""
import os
import numpy as np
import fbx_writer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'characters', 'tests', 'attribute_sample', 'export', 'SK_AttributeSample.fbx')


def ring(nu=64, nv=28):
    """A knobbly ring of quads in centimetres, with everything worked out per point."""
    u, v = np.meshgrid(np.arange(nu) * 2 * np.pi / nu, np.arange(nv) * 2 * np.pi / nv, indexing='ij')
    r = 24 + 5 * np.sin(3 * u) * np.cos(2 * v)
    P = np.stack([(58 + r * np.cos(v)) * np.cos(u), 85 + (58 + r * np.cos(v)) * np.sin(u), r * np.sin(v)], -1)
    at = lambda i, j: (i % nu) * nv + j % nv
    polys = [[at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)] for i in range(nu) for j in range(nv)]
    du, dv = (np.roll(P, -1, k) - np.roll(P, 1, k) for k in (0, 1))
    N = np.cross(du, dv)
    N /= np.linalg.norm(N, axis=-1, keepdims=True)
    uv = np.array([[(i + a) / nu * 6, (j + b) / nv * 2] for i in range(nu) for j in range(nv) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))])
    return P.reshape(-1, 3), polys, N.reshape(-1, 3), uv, u.ravel(), v.ravel(), nu, nv


def build():
    P, polys, N, uv, u, v, nu, nv = ring()
    flat = np.concatenate(polys)
    face = np.arange(len(polys))
    piece = (face // nv) // 8
    density = .5 + .5 * np.sin(3 * u) * np.cos(2 * v)
    flow = np.stack([-np.sin(u), np.cos(u), .6 * np.sin(2 * v)], 1) * (1 + density[:, None])
    colour = np.c_[.5 + .5 * np.cos(u), density, .5 + .5 * np.sin(v), np.ones(len(u))][flat]
    user = {'density': ('Float', 'ByVertice', density), 'flow': ('Vector', 'ByVertice', flow),
            'wind.x': ('Float', 'ByVertice', np.cos(u)), 'wind.y': ('Float', 'ByVertice', np.sin(u)), 'wind.z': ('Float', 'ByVertice', np.sin(v) * .5),
            'creaseweight': ('Float', 'ByPolygonVertex', np.where(flat % nv < 2, 5.0, 0.0)),
            'piece': ('Integer', 'ByPolygon', piece), 'name': ('KString', 'ByPolygon', ['shell' if (f % nv) < nv // 2 else 'core' for f in face])}
    q = 20.0
    B = np.array([[x, y, z] for x in (-q, q) for y in (0, 2 * q) for z in (-q, q)]) + (0, 65, 0)
    sides = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    nb = np.repeat([[-1, 0, 0], [1, 0, 0], [0, -1, 0], [0, 1, 0], [0, 0, -1], [0, 0, 1]], 4, 0)
    all_ = lambda n: {0: (np.arange(n), np.ones(n))}
    meshes = [fbx_writer.Mesh('Ring', P, polys, N[flat], uv, ['M_Sample'] * len(polys), all_(len(P)), user, {'Cd': colour}, {'mass': 12.5, 'lod_group': 'near'}),
              fbx_writer.Mesh('Box', B, sides, nb, np.tile([[0, 0], [1, 0], [1, 1], [0, 1]], (6, 1)), ['M_Sample'] * 6, all_(8), {'density': ('Float', 'ByVertice', np.arange(8) / 7)}, None, {'mass': 3.0, 'lod_group': 'far'})]
    return meshes


if __name__ == '__main__':
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bones = [dict(name='root', parent=-1, t=np.zeros(3), pre=np.eye(3))]
    fbx_writer.write(OUT, bones, build(), {'M_Sample': dict(color=(.6, .6, .6), shininess=20)}, [])
    print('saved', os.path.relpath(OUT, ROOT), os.path.getsize(OUT) // 1000, 'kB')
