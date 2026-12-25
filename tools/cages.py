#!/usr/bin/env python3
"""Turn a character's design into clean quad cages, for tools/model_blend.py to build a proper Blender model from.

    python3 tools/cages.py Vigil out/Vigil.json      # also Harrow, Auroch

A cage is what you would model by hand: few quads, edge loops on the creases, one side only where a part is symmetric.
Thickness, bevels, smoothing, cut-outs and the other half are left to modifiers. Metres, Y up, +Z forward.
"""
import heapq, importlib.util, itertools, json, os, re, sys
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tools', 'mech')]
OUT, COLORS = [], {}


def norm(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


# ================================================================ on a volume
def slope(f, P, e=.0015):
    P = np.asarray(P, np.float32)
    return norm(np.stack([f(P + d) - f(P - d) for d in np.eye(3, dtype=np.float32) * e], 1))


def stick(f, P, turns=4, reach=.02):
    """Bring points onto the surface of a volume."""
    P = np.array(P, float)
    for _ in range(turns):
        P -= slope(f, P) * np.clip(f(P.astype(np.float32)), -reach, reach)[:, None]
    return P


def shoot(f, O, D, far=.36, steps=110):
    """The outermost surface along rays. Returns the distance (nan for a miss) and how squarely the ray meets it."""
    O, D = np.broadcast_arrays(np.asarray(O, float), np.asarray(D, float))
    t = np.linspace(0, far, steps)
    v = np.concatenate([f((o[:, None] + d[:, None] * t[None, :, None]).reshape(-1, 3).astype(np.float32)) for o, d in zip(np.array_split(O, max(1, len(O) // 1500)), np.array_split(D, max(1, len(O) // 1500)))]).reshape(len(O), steps)
    inside = v < 0
    k = np.where(inside.any(1), steps - 1 - inside[:, ::-1].argmax(1), -1)
    ok = (k >= 0) & (k < steps - 1)
    k0 = np.clip(k, 0, steps - 2)
    i = np.arange(len(O))
    a, b = v[i, k0], v[i, k0 + 1]
    r = np.where(ok, t[k0] + (t[1] - t[0]) * a / np.where(a - b == 0, -1, a - b), np.nan)
    facing = np.zeros(len(O))
    if ok.any():
        facing[ok] = (slope(f, (O + D * r[:, None])[ok]) * D[ok]).sum(1)
    return r, facing


def axes(a, b, front):
    x = norm(np.subtract(b, a))
    f = np.asarray(front, float)
    f = norm(f - x * (f @ x))
    return x, f, np.cross(f, x)  # along, front, side


def longest(ok):
    """First and last index of the longest run of True."""
    best, start = (0, -1), None
    for i, x in enumerate([*ok, False]):
        if x and start is None:
            start = i
        if not x and start is not None:
            if i - start > best[1] - best[0] + 1:
                best = (start, i - 1)
            start = None
    return best


def smooth(x, s, wrap):
    return gaussian_filter1d(np.asarray(x, float), s, mode='wrap' if wrap else 'nearest')


# ================================================================ grids
def sleeve(f, a, b, rows, segs, front=(0, 0, 1), t=(-.25, 1.25), arc=None, square=.42, soft=1.0, side=1, whole=False):
    """Rings of quads around the line a to b, each column as long as the surface goes on there.
    arc limits it to a range of angles, in degrees from `front` towards `side`. whole keeps every ring that hits."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    x, fr, sd = axes(a, b, front)
    sd = sd * side
    closed = arc is None
    ang = np.radians(np.arange(segs) * 360 / segs if closed else np.linspace(*arc, segs + 1))
    T = np.linspace(*t, 130)
    D = np.cos(ang)[:, None] * fr + np.sin(ang)[:, None] * sd
    O = a + np.outer(T, b - a)
    oo, dd = np.repeat(O, len(ang), 0), np.tile(D, (len(T), 1))
    r, face = shoot(f, oo, dd)
    ok = (np.isfinite(r) & ((face > square) | whole)).reshape(len(T), len(ang))
    if whole:
        ok[:] = ok.all(1)[:, None]
    lim = np.array([longest(ok[:, j]) for j in range(len(ang))], float)
    if not closed and not whole:  # leave out the angles where there is nothing
        i, j = longest(lim[:, 1] - lim[:, 0] >= 3)
        if (i, j) != (0, len(ang) - 1):
            deg = np.linspace(*arc, segs + 1)
            return sleeve(f, a, b, rows, segs, front, t, (deg[i], deg[j]), square, soft, side, whole)
    size = lim[:, 1] - lim[:, 0]
    lim[size < 3] = np.median(lim[size >= 3], 0) if (size >= 3).any() else (0, len(T) - 1)
    lim = np.stack([smooth(lim[:, k], soft, closed) for k in (0, 1)], 1)
    rr = np.where(ok, r.reshape(ok.shape), np.nan)
    P = np.zeros((rows + 1, len(ang), 3))
    for j in range(len(ang)):
        at = np.interp(np.linspace(lim[j, 0], lim[j, 1], rows + 1), np.arange(len(T)), T)
        good = np.isfinite(rr[:, j])
        if not good.any():
            good, rr[:, j] = np.isfinite(rr[:, j - 1]), rr[:, j - 1]
        P[:, j] = a + np.outer(at, b - a) + np.interp(at, T[good], rr[good, j])[:, None] * D[j]
    return P, closed


def band(f, a, b, rows, cols, front, t=(-.2, 1.2), square=.40, side=1, soft=2.0):
    """A plate that wraps part of the way round the line a to b: every row as wide as the surface goes on there."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    x, fr, sd = axes(a, b, front)
    sd = sd * side
    ang = np.radians(np.linspace(-175, 175, 141))
    T = np.linspace(*t, 100)
    D = np.cos(ang)[:, None] * fr + np.sin(ang)[:, None] * sd
    O = a + np.outer(T, b - a)
    r, face = shoot(f, np.repeat(O, len(ang), 0), np.tile(D, (len(T), 1)))
    ok = (np.isfinite(r) & (face > square)).reshape(len(T), len(ang))
    keep = np.flatnonzero([longest(o)[1] - longest(o)[0] > 14 for o in ok])
    lo, hi = longest(np.isin(np.arange(len(T)), keep))
    lim = np.array([longest(ok[i]) for i in range(lo, hi + 1)], float)
    lim = np.stack([smooth(lim[:, k], soft, False) for k in (0, 1)], 1)
    P = np.zeros((rows + 1, cols + 1, 3))
    for i, at in enumerate(np.linspace(lo, hi, rows + 1)):
        e = [np.interp(at - lo, np.arange(len(lim)), lim[:, k]) for k in (0, 1)]
        th = np.interp(np.linspace(*e, cols + 1), np.arange(len(ang)), ang)
        o = a + (b - a) * np.interp(at, np.arange(len(T)), T)
        d = np.cos(th)[:, None] * fr + np.sin(th)[:, None] * sd
        q, _ = shoot(f, np.repeat(o[None], len(th), 0), d)
        q = np.interp(np.arange(len(q)), np.flatnonzero(np.isfinite(q)), q[np.isfinite(q)])
        P[i] = o + q[:, None] * d
    return P, False


def disk_grid(R):
    """A square grid of quads inside a ring of 4n points, given as (n+1, n+1, k)."""
    n = len(R) // 4
    G = np.zeros((n + 1, n + 1, R.shape[1]))
    G[0, :], G[:, n], G[n, ::-1], G[::-1, 0] = R[:n + 1], R[n:2 * n + 1], R[2 * n:3 * n + 1], np.vstack([R[3 * n:], R[:1]])
    return coons(G)


def coons(G):
    m, n = G.shape[0] - 1, G.shape[1] - 1
    u, v = np.linspace(0, 1, m + 1)[:, None, None], np.linspace(0, 1, n + 1)[None, :, None]
    return (1 - u) * G[:1] + u * G[-1:] + (1 - v) * G[:, :1] + v * G[:, -1:] - (1 - u) * (1 - v) * G[0, 0] - (1 - u) * v * G[0, -1] - u * (1 - v) * G[-1, 0] - u * v * G[-1, -1]


def shell_cap(f, centre, axis, n, up=(0, 1, 0), square=.35, soft=2.0, widest=150):
    """A dome seen from its middle outwards, as a square grid of 2n x 2n quads whose rim follows the edge of the surface."""
    c = np.asarray(centre, float)
    x, u, s = axes((0, 0, 0), axis, up)
    psi = np.linspace(0, 2 * np.pi, 97)[:-1]
    g = np.radians(np.linspace(1, widest, 100))
    ray = lambda g, p: np.cos(g)[..., None] * x + np.sin(g)[..., None] * (np.cos(p)[..., None] * u + np.sin(p)[..., None] * s)
    gg, pp = np.meshgrid(g, psi, indexing='ij')
    D = ray(gg.ravel(), pp.ravel())
    r, face = shoot(f, np.repeat(c[None], len(D), 0), D)
    ok = (np.isfinite(r) & (face > square)).reshape(gg.shape)
    lim = np.array([longest(ok[:, j])[1] for j in range(len(psi))], float)
    lim = np.interp(smooth(lim, soft, True), np.arange(len(g)), g)
    k = 8 * n
    a = np.radians(45) + np.arange(k) * 2 * np.pi / k
    R = np.interp(a % (2 * np.pi), np.r_[psi, 2 * np.pi], np.r_[lim, lim[0]])
    G = disk_grid(np.stack([R * np.cos(a), R * np.sin(a)], 1))
    q = np.hypot(G[..., 0], G[..., 1]).ravel()
    D = ray(q, np.arctan2(G[..., 1], G[..., 0]).ravel())
    r, _ = shoot(f, np.repeat(c[None], len(D), 0), D)
    r = np.where(np.isfinite(r), r, np.nanmedian(r))
    return (c + D * r[:, None]).reshape(*G.shape[:2], 3), False


# ================================================================ a quad patch inside an outline
def clip_half(q, x0=0.0):
    out = []
    for a, b in zip(q, np.roll(q, -1, 0)):
        if a[0] >= x0:
            out.append(a)
        if (a[0] - x0) * (b[0] - x0) < 0:
            out.append(a + (b - a) * (x0 - a[0]) / (b[0] - a[0]))
    return np.array(out)


def quality(G):
    """Worst corner of all quads: 1 is square, below 0 is folded over."""
    a, b, c, d = G[:-1, :-1], G[1:, :-1], G[1:, 1:], G[:-1, 1:]
    w = []
    for p, q, r in ((a, b, d), (b, c, a), (c, d, b), (d, a, c)):
        e, f = norm(q - p), norm(r - p)
        w.append(e[..., 0] * f[..., 1] - e[..., 1] * f[..., 0])
    w = np.stack(w)
    return w if w.mean() > 0 else -w


def patch(q, cell):
    """Fill an outline with a grid of quads: finds the four corners that give the squarest result."""
    q = np.asarray(q, float)
    keep = [i for i in range(len(q)) if np.linalg.norm(q[i] - q[i - 1]) > 1e-6]
    q = q[keep]
    n = len(q)
    best = None
    for c in itertools.combinations(range(n), 4):
        sides = []
        for k in range(4):
            i, j = c[k], c[(k + 1) % 4]
            sides.append(q[[x % n for x in range(i, (j if j > i else j + n) + 1)]])
        far = [np.r_[0, np.cumsum(np.linalg.norm(np.diff(s, axis=0), axis=1))] for s in sides]
        l = [x[-1] for x in far]
        nu, nv = (max(2, max(len(sides[i]), len(sides[i + 2])) - 1, int(round((l[i] + l[i + 2]) / 2 / cell))) for i in (0, 1))
        if min(l) < .25 * cell or max(l[0] / l[2], l[2] / l[0], l[1] / l[3], l[3] / l[1]) > 5:
            continue
        edge = []
        for s, x, m in zip(sides, far, (nu, nv, nu, nv)):
            t = np.linspace(0, x[-1], m + 1)
            last = 0
            for z, k in enumerate(x[1:-1]):  # a vertex on every corner of the outline
                i = min(max(int(np.abs(t - k).argmin()), last + 1), m - (len(x) - 2 - z))
                t[last:i + 1] = np.linspace(t[last], k, i - last + 1)
                t[i:] = np.linspace(k, x[-1], m - i + 1)
                last = i
            edge.append(np.stack([np.interp(t, x, s[:, k]) for k in (0, 1)], 1))
        G = np.zeros((nu + 1, nv + 1, 2))
        G[:, 0], G[-1, :], G[::-1, -1], G[0, ::-1] = edge
        G = coons(G)
        for _ in range(25):
            G[1:-1, 1:-1] = (G[:-2, 1:-1] + G[2:, 1:-1] + G[1:-1, :-2] + G[1:-1, 2:]) / 4
        w = quality(G)
        score = w.min() + .5 * w.mean() - .004 * G.shape[0] * G.shape[1] / 10
        if best is None or score > best[0]:
            best = (score, G, w.min())
    return best[1], best[2]


def crease(P, closed, f, ops, amount=.55):
    """Move the nearest loop of the grid onto every crest line and mark it as a crease."""
    m, n = P.shape[:2]
    Q = P.reshape(-1, 3).copy()
    at = lambda i, j: i * n + j % n
    near = {k: [] for k in range(m * n)}
    for i in range(m):
        for j in range(n):
            for a, b in ((i + 1, j), (i, j + 1)):
                if a < m and (b < n or closed):
                    near[at(i, j)].append(at(a, b))
                    near[at(a, b)].append(at(i, j))
    rim = {at(i, j) for i in range(m) for j in range(n) if i in (0, m - 1) or (not closed and j in (0, n - 1))}
    cell = np.median([np.linalg.norm(Q[a] - Q[b]) for a in near for b in near[a]])
    marks, fixed = [], set(rim)
    for op in ops:
        k = getattr(op, 'crest', None)
        if k is None:
            continue
        look = slope(f, Q) @ k.n > .15
        q = Q @ k.M.T
        far = np.where(look, k.far(Q.astype(np.float32)), 9)
        ends = []
        inside = [p for p in np.vstack([a + (b - a) * np.linspace(0, 1, 12)[:, None] for a, b in zip(k.pts, k.pts[1:])]) if np.where(look, np.linalg.norm(q - p, axis=1), 9).min() < cell * .75]
        if len(inside) < 2:
            continue
        for p in (inside[0], inside[-1]):
            ends.append(int(np.where(look, np.linalg.norm(q - p, axis=1), 9).argmin()))
        cost, back, todo = {ends[0]: 0.0}, {}, [(0.0, ends[0])]
        while todo:
            c, a = heapq.heappop(todo)
            if a == ends[1]:
                break
            if c > cost[a]:
                continue
            for b in near[a]:
                d = c + np.linalg.norm(Q[a] - Q[b]) * (1 + (far[b] / (.35 * cell)) ** 2)
                if d < cost.get(b, 1e9):
                    cost[b], back[b] = d, a
                    heapq.heappush(todo, (d, b))
        path = [ends[1]]
        while path[-1] != ends[0] and path[-1] in back:
            path.append(back[path[-1]])
        if path[-1] != ends[0] or len(path) < 3:
            continue
        for v in path:
            if v in fixed or far[v] > cell * .9:
                continue
            best = min((np.linalg.norm(q[v] - (z := a + (b - a) * np.clip((q[v] - a) @ (b - a) / max((b - a) @ (b - a), 1e-12), 0, 1))), tuple(z)) for a, b in zip(k.pts.astype(float), k.pts[1:].astype(float)))
            to = Q[v] + (np.array(best[1]) - q[v]) @ k.M
            if min(np.linalg.norm(Q[b] - to) for b in near[v]) < .35 * cell:
                continue  # too close to the next loop
            Q[v] = to
            fixed.add(v)
        marks += [(int(a), int(b), amount) for a, b in zip(path, path[1:]) if far[a] < cell and far[b] < cell]
    Q = stick(f, Q)
    free = np.array([v for v in near if v not in fixed], int)
    for _ in range(6):
        if len(free):
            Q[free] = .5 * Q[free] + .5 * np.array([Q[near[v]].mean(0) for v in free])
            Q[free] = stick(f, Q[free], 2)
    return Q.reshape(P.shape), marks


# ================================================================ collecting parts
def quads(m, n, closed=False, flip=False):
    F = [[i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n] for i in range(m - 1) for j in range(n if closed else n - 1)]
    return [f[::-1] for f in F] if flip else F


def outwards(V, F, f=None, facing=None):
    """Turn all faces the right way round, judged by the volume or a direction."""
    V = np.asarray(V, float)
    s = 0
    N = slope(f, V) if f is not None else None
    for q in F:
        n = np.cross(V[q[2]] - V[q[0]], V[q[3 % len(q)]] - V[q[1]])
        s += n @ (N[q].mean(0) if N is not None else facing)
    return F if s > 0 else [q[::-1] for q in F]


def add(name, V, F, weights, group='Armour', mat='Armour', mirror=False, half=False, thick=0, bevel=0, smooth=2, creases=(), corners=(), marks=(), cutters=(), face_mats=None, flat=False, note=''):
    OUT.append(dict(name=name, V=np.round(np.asarray(V, float), 6).tolist(), F=[[int(i) for i in f] for f in F], W=weights, group=group, mat=mat, mirror=bool(mirror), half=bool(half), thick=thick, bevel=bevel, smooth=smooth,
                    creases=[(int(a), int(b), c) for a, b, c in creases], corners=[(int(a), c) for a, c in corners], marks=list(marks), cutters=list(cutters), face_mats=face_mats, flat=flat, note=note))
    return OUT[-1]


def grid(name, P, closed, f, weights, caps=(), snap=None, **k):
    """Add a grid of points as a part. caps closes the first (0) or last (1) ring with quads."""
    V, F = P.reshape(-1, 3), quads(*P.shape[:2], closed)
    if k.get('half'):  # the middle is exactly in the middle
        V = V.copy()
        n = P.shape[1]
        for j in (0, n - 1):
            if np.median(np.abs(V[j::n, 0])) < .004:
                V[j::n, 0] = 0
    F = outwards(V, F, f)
    n = P.shape[1]
    for c in caps:
        ring = np.arange(n) + (0 if c == 0 else (P.shape[0] - 1) * n)
        G = disk_grid(V[ring])
        s = n // 4
        ids = np.full((s + 1, s + 1), -1)
        ids[0, :], ids[:, s], ids[s, ::-1], ids[::-1, 0] = ring[:s + 1], ring[s:2 * s + 1], ring[2 * s:3 * s + 1], np.r_[ring[3 * s:], ring[:1]]
        new = [(i, j) for i in range(1, s) for j in range(1, s)]
        for z, (i, j) in enumerate(new):
            ids[i, j] = len(V) + z
        extra = np.array([G[i, j] for i, j in new])
        V = np.vstack([V, extra])
        q = [[ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]] for i in range(s) for j in range(s)]
        away = V[ring].mean(0) - P[1 if c == 0 else -2].mean(0)
        F = F + outwards(V, q, facing=away)
    return add(name, V, F, weights(V) if callable(weights) else weights, **k)


# ---------------------------------------------------------------- simple bodies, all quads
def block(c, half, ax=None):
    ax = np.eye(3) if ax is None else np.asarray(ax, float)
    V = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * half @ ax + c
    F = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    if np.linalg.det(ax) < 0:
        F = [f[::-1] for f in F]
    return V, F


def drum(a, b, r, n=16, inner=None, sink=0.0):
    """A cylinder with quad caps. inner and sink make a recessed face on the b side."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    x, u, s = axes(a, b, (0, 1, .01))
    t = np.arange(n) * 2 * np.pi / n + np.pi / 4
    c = np.cos(t)[:, None] * u + np.sin(t)[:, None] * s
    rings = [a + c * r, b + c * r]
    if inner:
        rings += [b + c * inner, b + c * inner - x * sink]
    V, F = np.vstack(rings), []
    k = len(rings)
    for i in range(k - 1):
        F += [[i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j] for j in range(n)]
    m = n // 4
    for ring, away in ((np.arange(n), -x), (np.arange(n) + (k - 1) * n, x)):
        ids = np.full((m + 1, m + 1), -1)
        ids[0, :], ids[:, m], ids[m, ::-1], ids[::-1, 0] = ring[:m + 1], ring[m:2 * m + 1], ring[2 * m:3 * m + 1], np.r_[ring[3 * m:], ring[:1]]
        G = disk_grid(V[ring])
        for i in range(1, m):
            for j in range(1, m):
                ids[i, j] = len(V)
                V = np.vstack([V, G[i, j]])
        F += outwards(V, [[ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]] for i in range(m) for j in range(m)], facing=away)
    side = F[:n]
    F[:(k - 1) * n] = F[:(k - 1) * n] if np.cross(V[side[0][1]] - V[side[0][0]], V[side[0][3]] - V[side[0][0]]) @ c[0] > 0 else [f[::-1] for f in F[:(k - 1) * n]]
    return V, F


def pipe(P, R, n=8, ends=True):
    """A quad tube through points."""
    P = np.asarray(P, float)
    R = np.broadcast_to(np.asarray(R, float), len(P))
    T = norm(np.gradient(P, axis=0))
    a = norm(np.cross(T[0], (0, 1, 0) if abs(T[0][1]) < .9 else (1, 0, 0)))
    t = np.arange(n) * 2 * np.pi / n
    V = []
    for p, r, d in zip(P, R, T):
        a = norm(a - d * (a @ d))
        V.append(p + r * (np.cos(t)[:, None] * a + np.sin(t)[:, None] * np.cross(d, a)))
    m = len(P)
    F = [[i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j] for i in range(m - 1) for j in range(n)]
    V = np.vstack(V)
    if ends and n % 4 == 0:
        for ring, d in ((np.arange(n), -T[0]), (np.arange(n) + (m - 1) * n, T[-1])):
            if n == 8:
                V = np.vstack([V, V[ring].mean(0)])
                c = len(V) - 1
                F += outwards(V, [[c, ring[i], ring[i + 1], ring[(i + 2) % 8]] for i in (0, 2, 4, 6)], facing=d)
            elif n == 4:
                F += outwards(V, [list(ring)], facing=d)
            else:
                k = n // 4
                ids = np.full((k + 1, k + 1), -1)
                ids[0, :], ids[:, k], ids[k, ::-1], ids[::-1, 0] = ring[:k + 1], ring[k:2 * k + 1], ring[2 * k:3 * k + 1], np.r_[ring[3 * k:], ring[:1]]
                G = disk_grid(V[ring])
                for i in range(1, k):
                    for j in range(1, k):
                        ids[i, j] = len(V)
                        V = np.vstack([V, G[i, j]])
                F += outwards(V, [[ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]] for i in range(k) for j in range(k)], facing=d)
    return V, F


def ringed(c, axis, R, r, n=24, m=8):
    """A torus."""
    x, u, s = axes((0, 0, 0), axis, (0, 1, .01))
    t, q = np.arange(n) * 2 * np.pi / n, np.arange(m) * 2 * np.pi / m
    V = np.array([np.asarray(c) + (np.cos(a) * u + np.sin(a) * s) * (R + r * np.cos(b)) + x * r * np.sin(b) for a in t for b in q])
    F = [[i * m + j, ((i + 1) % n) * m + j, ((i + 1) % n) * m + (j + 1) % m, i * m + (j + 1) % m] for i in range(n) for j in range(m)]
    c = np.asarray(c)
    k = V[F[0]].mean(0) - (c + (np.cos(np.pi / n) * u + np.sin(np.pi / n) * s) * R)
    return V, F if np.cross(V[F[0][1]] - V[F[0][0]], V[F[0][3]] - V[F[0][0]]) @ k > 0 else [f[::-1] for f in F]


def join(*parts):
    V, F, k = [], [], 0
    for v, f in parts:
        V.append(np.asarray(v, float))
        F += [[i + k for i in q] for q in f]
        k += len(v)
    return np.vstack(V), F


def report():
    q = sum(len(f) == 4 for o in OUT for f in o['F'])
    n = sum(len(o['F']) for o in OUT)
    print('%d parts, %d faces, %.1f%% quads' % (len(OUT), n, 100 * q / n))


# ================================================================ characters from tools/mech/kit.py
def from_kit(path):
    import kit
    kit.CAGES = True

    def tubes(self, *a, **k):  # cables stay separate tubes here; melting them together is a modifier
        for Q, R, mat, W, core in self.strands:
            i = kit.keep_points(np.c_[Q, R], .014 if core else .008)  # rings only where the cable bends
            self.cables.tube(Q[i], R[i], mat, [W[k] for k in i], 10 if core else 6)
    kit.Mech.fuse = tubes
    full = kit.Shape.tube

    def lean(self, P, R, mat, W, sides=6, up=None):  # rings only where a cable bends or changes thickness
        P, R = np.asarray(P, float), np.broadcast_to(R, len(P))
        i = kit.keep_points(np.c_[P, R * 1.5], .010)
        full(self, P[i], R[i], mat, [W[k] for k in i], min(sides, 6), up)
    kit.Shape.tube = lean
    m = load(path).m
    m.scatter()
    bone = [b['name'] for b in m.bones]
    left = lambda n: re.sub(r'_R(?=_|$)', '_L', n)
    names = {c['name'] for c in m.cages}
    look = {'Armor_White': 'Armour', 'Armor_Shade': 'Armour_Shade', 'Armor_Navy': 'Armour_Navy', 'Armor_Grey': 'Armour_Grey', 'Armor_Dark': 'Armour_Dark'}

    def twin(P, Q):
        return P.shape == Q.shape and min(np.abs(P * (-1, 1, 1) - Q).max(), np.abs((P * (-1, 1, 1))[:, ::-1] - Q).max() if P.ndim == 3 else 9) < .004
    by = {}
    for c in m.cages:
        by.setdefault(c['name'], []).append(c)
    mirrored = {n for n in by if left(n) != n and left(n) in by and len(by[n]) == len(by[left(n)]) and all(twin(a['P'], b['P']) for a, b in zip(by[left(n)], by[n]))}
    for n, group in by.items():
        if n in mirrored:
            continue
        both = any(left(x) == n and x in mirrored for x in by if x != n)
        for i, c in enumerate(group):
            P = c['P'].copy()
            P[..., 1] = np.maximum(P[..., 1], .004)
            r, k = P.shape[:2]
            V = P.reshape(-1, 3)
            F = outwards(V, quads(r, k), facing=c['facing'])
            folds = [(a * k + j, (a + 1) * k + j, .6) for j in c['folds'] for a in range(r - 1)]
            rim = [(a * k + j, .55) for a in sorted({0, r - 1, *c['kinks']}) for j in (0, k - 1)]
            add(n + ('' if len(group) == 1 else '_' + 'abcdefgh'[i]), V, F, [[(bone[c['bone']], 1.0)]] * len(V), mat=look.get(c['mat'], 'Armour'), mirror=both, thick=float(c['thick']), bevel=float(c['bevel']), creases=folds, corners=rim)
    COLORS.update({k: dict(color=v['color'], glow=v.get('emissive')) for k, v in kit.MATERIALS.items()})
    for n, S in m.shapes().items():
        if not S.V:
            continue
        short = n[6:] if n.startswith('Armor_') else n
        skin = getattr(S, 'skin', [])
        keep = [i for i in range(len(S.F)) if not any(a <= i < b for a, b in skin)]
        if not keep:
            continue
        skinless = lambda q: np.unique(np.array([q.V[v] for i, f in enumerate(q.F) if not any(a <= i < b for a, b in getattr(q, 'skin', [])) for v in f] or [[0, 0, 0]]).round(4), axis=0)
        same = True  # numbers and prints that differ left and right are not mirrored
        for x in mirrored:
            if x == short or left(x) == short:
                p, q = skinless(m.armor[left(x)]) * (-1, 1, 1), skinless(m.armor[x])
                same = same and cKDTree(q).query(p)[0].max() < .004 and cKDTree(p).query(q)[0].max() < .004
        if short in mirrored and same:
            continue
        F = [S.F[i] for i in keep]
        used = sorted({v for f in F for v in f})
        new = {v: i for i, v in enumerate(used)}
        V = np.array([S.V[v] for v in used])
        W = [[(bone[b], float(x)) for b, x in S.W[v]] for v in used]
        mats = [S.M[i] for i in keep]
        inside, detail = n.startswith('Inner'), short in names
        both = same and detail and left(short) == short and any(left(x) == short for x in mirrored)
        add(short + ('_Details' if detail else ''), V, [[new[v] for v in f] for f in F], W, group='Inside' if inside else 'Details' if detail else 'Armour', mirror=both, face_mats=mats,
            bevel=0 if detail or n == 'Inner_Cables' else .004, smooth=1 if n == 'Inner_Cables' else 0, flat=detail, note='cables' if n == 'Inner_Cables' else '')


def load(path):
    spec = importlib.util.spec_from_file_location('design', path)
    mod = importlib.util.module_from_spec(spec)
    old, sys.argv = sys.argv, [path]
    spec.loader.exec_module(mod)
    sys.argv = old
    return mod


if __name__ == '__main__':
    name, out = sys.argv[1:3]
    row = next(r for r in json.load(open(os.path.join(ROOT, 'characters', 'catalog.json'))) if r['Name'] == name)
    home = os.path.join(ROOT, 'characters', os.path.dirname(os.path.dirname(row['Fbx'])), 'build')
    own = os.path.join(home, 'cages.py')
    if os.path.exists(own):  # characters made with tools/sculpt.py list their parts themselves
        sys.modules['cages'] = sys.modules['__main__']
        load(own)
    else:
        from_kit(os.path.join(home, 'build.py'))
    report()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(dict(name=name, parts=OUT, colors=COLORS), open(out, 'w'))
