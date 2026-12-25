"""Melts many cables into one closed, solid mesh that still shows them as ridges on its surface.

The cables are drawn into a distance field, holes inside are filled, and the outer surface is taken off, simplified and
given smooth normals and skin weights. Everything is plain numpy and scipy.
"""
import numpy as np
from scipy import ndimage, sparse
from scipy.spatial import cKDTree


def field(strands, voxel):
    """Distance to the nearest cable on a grid. A strand is (points, radii). Returns the grid and its corner."""
    pad = 4.5 * voxel
    lo = np.min([(Q - R[:, None]).min(0) for Q, R in strands], axis=0) - 2 * pad
    hi = np.max([(Q + R[:, None]).max(0) for Q, R in strands], axis=0) + 2 * pad
    D = np.full(np.ceil((hi - lo) / voxel).astype(int) + 1, pad, np.float32)
    for Q, R in strands:
        for a, b, r, s in zip(Q, Q[1:], R, R[1:]):
            grow = max(r, s) + pad
            i0 = np.maximum(((np.minimum(a, b) - grow - lo) / voxel).astype(int), 0)
            i1 = np.minimum(((np.maximum(a, b) + grow - lo) / voxel).astype(int) + 2, D.shape)
            g = [(np.arange(p, q) * voxel + o - c).astype(np.float32) for p, q, o, c in zip(i0, i1, lo, a)]
            x, y, z = g[0][:, None, None], g[1][None, :, None], g[2][None, None, :]
            d = (b - a).astype(np.float32)
            t = np.clip((x * d[0] + y * d[1] + z * d[2]) / max(d @ d, 1e-12), 0, 1)
            here = np.sqrt((x - t * d[0]) ** 2 + (y - t * d[1]) ** 2 + (z - t * d[2]) ** 2) - (r + (s - r) * t)
            box = D[tuple(slice(p, q) for p, q in zip(i0, i1))]
            np.minimum(box, here, out=box)
    D = ndimage.gaussian_filter(D, .55)
    # one body: fill every hole that is shut off from the outside, drop every loose crumb
    out, _ = ndimage.label(D > 0)
    D[(D > 0) & (out != out[0, 0, 0])] = -voxel
    body, n = ndimage.label(D <= 0)
    if n > 1:
        D[(D <= 0) & (body != np.bincount(body.ravel())[1:].argmax() + 1)] = voxel
    return settle(D, voxel), lo


def settle(D, voxel):
    # where two bodies only touch along an edge or in a corner, close the gap, so every edge ends up with two faces
    for _ in range(30):
        s, fill = D <= 0, np.zeros(D.shape, bool)
        for u, v in ((0, 1), (1, 2), (0, 2)):
            at = lambda i, j: tuple(slice(i, D.shape[n] - 1 + i) if n == u else slice(j, D.shape[n] - 1 + j) if n == v else slice(None) for n in range(3))
            A, B, C, E = s[at(0, 0)], s[at(1, 0)], s[at(0, 1)], s[at(1, 1)]
            for mine, two, three, other in (((0, 0), B, C, (1, 1)), ((1, 0), A, E, (0, 1))):
                x = two & three & ~s[at(*mine)] & ~s[at(*other)]
                fill[at(*mine)] |= x
                fill[at(*other)] |= x
        at = lambda c: tuple(slice(o, D.shape[n] - 1 + o) for n, o in enumerate(c))
        for c in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)):  # two opposite corners of a cell with nothing between them
            o = tuple(1 - x for x in c)
            rest = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1) if (i, j, k) not in (c, o)]
            for want in (True, False):
                x = (s[at(c)] == want) & (s[at(o)] == want)
                for q in rest:
                    x &= s[at(q)] != want
                for q in rest if want else (c, o):
                    fill[at(q)] |= x
        fill &= ~s
        if not fill.any():
            break
        D[fill] = -.15 * voxel
    return D


def surface(D):
    """Surface nets: one point in every cell the surface passes through. Points are in grid units."""
    s = D <= 0
    corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    cut = lambda A, c: A[tuple(slice(o, A.shape[n] - 1 + o) for n, o in enumerate(c))]
    count = sum(cut(s, c).astype(np.int8) for c in corners)
    cells = np.argwhere((count > 0) & (count < 8))
    ids = np.full(np.array(D.shape) - 1, -1, np.int64)
    ids[tuple(cells.T)] = np.arange(len(cells))
    total, hits = np.zeros((len(cells), 3)), np.zeros(len(cells))
    for a in corners:
        for ax in range(3):
            if a[ax]:
                continue
            b = tuple(1 if n == ax else x for n, x in enumerate(a))
            p, q = D[tuple((cells + a).T)], D[tuple((cells + b).T)]
            on = (p <= 0) != (q <= 0)
            t = np.where(on, p / np.where(on, p - q, 1), 0)
            at = np.array(a) + t[:, None] * np.eye(3)[ax]
            total[on] += at[on]
            hits[on] += 1
    V = cells + total / hits[:, None]
    F = []
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3
        p, q = (s[tuple(slice(o, D.shape[n] - 1 + o) if n == ax else slice(1, -1) for n in range(3))] for o in (0, 1))
        for inside_first in (True, False):
            e = np.argwhere((p & ~q) if inside_first else (~p & q))
            e[:, u] += 1
            e[:, v] += 1
            ring = []
            for du, dv in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
                c = e.copy()
                c[:, u] += du
                c[:, v] += dv
                ring.append(ids[tuple(c.T)])
            ring = np.stack(ring if inside_first else ring[::-1], 1)
            F += [ring[:, [0, 1, 2]], ring[:, [0, 2, 3]]]
    return V, np.vstack(F)


def simplify(V, F, target):
    """Quadric edge collapse, many far-apart edges at a time."""
    V, F = V.copy(), F.copy()
    n = len(V)

    def cross(F, P=None):
        a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
        return np.cross(b - a, c - a)
    N = cross(F)
    area = np.linalg.norm(N, axis=1)
    N /= np.maximum(area, 1e-20)[:, None]
    plane = np.c_[N, -(N * V[F[:, 0]]).sum(1)]
    K = plane[:, :, None] * plane[:, None, :] * area[:, None, None]
    Q = np.zeros((n, 4, 4))
    for c in range(3):
        np.add.at(Q, F[:, c], K)
    blocked = np.zeros(0, np.int64)
    for turn in range(400):
        if len(F) <= target:
            break
        E = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
        key, uses = np.unique(E[:, 0] * n + E[:, 1], return_counts=True)
        a, b = key // n, key % n
        A = sparse.csr_matrix((np.ones(2 * len(a), np.int32), (np.r_[a, b], np.r_[b, a])), (n, n))
        q = Q[a] + Q[b]
        mid = (V[a] + V[b]) / 2
        far = ((V[a] - V[b]) ** 2).sum(1)
        soft = 1e-3 * np.trace(q[:, :3, :3], axis1=1, axis2=2)[:, None, None] * np.eye(3) + 1e-12 * np.eye(3)
        at = np.linalg.solve(q[:, :3, :3] + soft, (-q[:, :3, 3] + np.einsum('nij,nj->ni', soft, mid))[:, :, None])[:, :, 0]
        wild = ((at - mid) ** 2).sum(1) > far
        at[wild] = mid[wild]
        h = np.c_[at, np.ones(len(at))]
        cost = np.maximum(np.einsum('ni,nij,nj->n', h, q, h), 0) + 1e-7 * far * np.trace(q[:, :3, :3], axis1=1, axis2=2)
        cost *= 1 + 1e-6 * ((key * 2654435761) % 1000)
        cost[uses != 2] = np.inf
        if len(blocked):
            cost[np.isin(key, blocked)] = np.inf
        # an edge goes when it is the cheapest one within two steps around it
        least = np.full(n, np.inf)
        np.minimum.at(least, a, cost)
        np.minimum.at(least, b, cost)
        ring = least.copy()
        np.minimum.at(ring, a, least[b])
        np.minimum.at(ring, b, least[a])
        limit = np.quantile(cost[np.isfinite(cost)], .35)
        go = np.flatnonzero((cost <= ring[a]) & (cost <= ring[b]) & np.isfinite(cost) & (cost <= limit))
        fits = np.asarray((A[a[go]].multiply(A[b[go]]) > 0).sum(1)).ravel() == 2
        pinched, go = key[go[~fits]], go[fits]
        if not len(go):
            blocked = blocked[:0]
            if turn > 300:
                break
        go = go[np.argsort(cost[go])][:max(1, (len(F) - target + 1) // 2)]
        # leave out the ones that would flip a face
        to, new = np.arange(n), V.copy()
        to[b[go]] = a[go]
        new[a[go]] = at[go]
        G = to[F]
        alive = (G[:, 0] != G[:, 1]) & (G[:, 1] != G[:, 2]) & (G[:, 2] != G[:, 0])
        before = cross(F)
        after = np.cross(new[G[:, 1]] - new[G[:, 0]], new[G[:, 2]] - new[G[:, 0]])
        turned = alive & ((before * after).sum(1) < .25 * np.linalg.norm(before, axis=1) * np.linalg.norm(after, axis=1))
        spoiled = np.zeros(n, bool)
        spoiled[G[turned].ravel()] = True
        bad = spoiled[a[go]]
        bad_keys = np.r_[pinched, key[go[bad]]]
        blocked = np.union1d(blocked, bad_keys) if turn % 12 else bad_keys
        go = go[~bad]
        to = np.arange(n)
        to[b[go]] = a[go]
        V[a[go]] = at[go]
        Q[a[go]] += Q[b[go]]
        F = to[F]
        F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])]
    used, F = np.unique(F, return_inverse=True)
    return V[used], F.reshape(-1, 3)


def fuse(strands, bones, voxel=.007, triangles=24000):
    """strands: (points, radii, material, weights per point, core). Returns V, F, normals per point, material per face, weights per point."""
    D, lo = field([(q[0], q[1]) for q in strands], voxel)
    V, F = surface(D)
    V, F = simplify(V, F, triangles)
    look = lambda A, P: ndimage.map_coordinates(A, P.T, order=1, mode='nearest')
    wide = ndimage.gaussian_filter(D, .6)
    N = np.stack([look(wide, V + e) - look(wide, V - e) for e in np.eye(3) * .8], 1)
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
    V = V * voxel + lo
    # which cable is on top where; the solid cores do not count
    P, R, M, W = [], [], [], []
    for Qp, r, mat, w, core in strands:
        if core:
            continue
        dense = np.zeros((len(Qp), len(bones)))
        for i, pairs in enumerate(w):
            for b, x in pairs:
                dense[i, b] += x
        far = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Qp, axis=0), axis=1))]
        t = np.linspace(0, far[-1], max(2, int(far[-1] / .010)))
        mix = lambda X: np.stack([np.interp(t, far, X[:, k]) for k in range(X.shape[1])], 1)
        P.append(mix(Qp))
        R.append(np.interp(t, far, r))
        W.append(mix(dense))
        M += [mat] * len(t)
    P, R, W, M = np.vstack(P), np.concatenate(R), np.vstack(W), np.array(M)
    tree = cKDTree(P)
    d, i = tree.query(V, k=16)
    d = d - R[i]
    share = np.exp(-(d - d.min(1, keepdims=True)) / .02)
    X = np.einsum('nk,nkb->nb', share, W[i])
    X /= X.sum(1, keepdims=True)
    e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    A = sparse.csr_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(V), len(V)))
    A = sparse.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    for _ in range(4):
        X = .5 * X + .5 * (A @ X)
    top = np.argsort(-X, axis=1)[:, :4]
    weights = []
    for x, k in zip(X, top):
        k = [b for b in k if x[b] > .02]
        weights.append([(int(b), float(x[b] / x[k].sum())) for b in k])
    d, i = tree.query(V[F].mean(1), k=16)
    return V, F, N, M[i[np.arange(len(F)), (d - R[i]).argmin(1)]], weights
