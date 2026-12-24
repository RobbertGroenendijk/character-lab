"""Marching-cubes the clay SDF into a dense mesh (clay_dense.npz) for Blender to retopologise."""
import sys, os, time
import numpy as np
from skimage.measure import marching_cubes
sys.path.insert(0, os.path.dirname(__file__))
import character_def as cd

out = sys.argv[1] if len(sys.argv) > 1 else 'clay_dense.npz'
h = float(sys.argv[2]) if len(sys.argv) > 2 else 0.007
t0 = time.time()
nx = int(np.ceil(0.8 / h))
xs = np.arange(-nx, nx + 1) * h          # symmetric, includes x = 0
ys = np.arange(-0.03, 2.12, h)
zs = np.arange(-0.42, 0.48, h)
vol = np.empty((len(xs), len(ys), len(zs)), np.float32)
X, Z = np.meshgrid(xs, zs, indexing='ij')
for j, y in enumerate(ys):
    p = np.stack([X.ravel(), np.full(X.size, y), Z.ravel()], 1)
    vol[:, j, :] = cd.clay_sdf(p).reshape(X.shape)
verts, faces, _, _ = marching_cubes(vol, 0.0, spacing=(h, h, h))
verts += np.array([xs[0], ys[0], zs[0]])
np.savez_compressed(out, verts=verts.astype(np.float32), faces=faces.astype(np.int32))
print(f'{len(verts)} verts, {len(faces)} faces in {time.time() - t0:.1f}s -> {out}')
