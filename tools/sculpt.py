"""Sculpt a character from solid volumes and bake its fine detail into textures. Needs numpy, scipy and Pillow.

A Piece is a volume: a function that gives the distance to its surface for many points at once. Pieces are turned into
closed low-poly meshes; panel lines, holes, prints, ribs, dirt and soft shadows go into one set of textures:
base colour, normal (OpenGL, green up) and emissive. Pieces with mirror=True are built once, for the left side.
Units are metres, Y up, +Z forward, +X the character's left.
"""
import os, sys, zlib
import numpy as np
from scipy import ndimage, sparse
from scipy.interpolate import PchipInterpolator
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mech'))
from fuse import settle, simplify, surface

A = lambda *v: np.array(v, np.float32)
unit = lambda v: np.asarray(v, np.float32) / np.linalg.norm(v)


# ================================================================ volumes
def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k / 4


def smax(a, b, k):
    return -smin(-a, -b, k)


def ball(P, c, r):
    """Ellipsoid."""
    c, r = A(*c), A(*np.broadcast_to(r, 3))
    q = (P - c) / r
    k0 = np.linalg.norm(q, axis=1)
    return k0 * (k0 - 1) / np.maximum(np.linalg.norm(q / r, axis=1), 1e-6)


def frame(x, hint=(0, 1, 0)):
    x = unit(x)
    y = np.asarray(hint, np.float32) - x * np.dot(hint, x)
    y = unit(y) if np.linalg.norm(y) > 1e-4 else unit(np.cross(x, [0, 0, 1] if abs(x[2]) < .9 else [1, 0, 0]))
    return np.array([x, y, np.cross(x, y)], np.float32)


def brick(P, c, half, r=.01, axes=None):
    """Box with rounded edges. axes: rows are its own x, y and z direction."""
    q = P - A(*c)
    if axes is not None:
        q = q @ np.asarray(axes, np.float32).T
    q = np.abs(q) - (A(*half) - r)
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - r


def rod(P, a, b, ra, rb=None):
    """Capsule, or a rounded cone when rb is given."""
    a, d = A(*a), A(*b) - A(*a)
    t = np.clip((P - a) @ d / (d @ d), 0, 1)
    return np.linalg.norm(P - a - t[:, None] * d, axis=1) - (ra + ((ra if rb is None else rb) - ra) * t)


def disc(P, a, b, r, edge=.004):
    """Cylinder from a to b with rounded edges."""
    a, d = A(*a), A(*b) - A(*a)
    l = np.linalg.norm(d)
    x = (P - a) @ (d / l)
    q = np.stack([np.linalg.norm(P - a - x[:, None] * (d / l), axis=1) - r + edge, np.abs(x - l / 2) - l / 2 + edge], 1)
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - edge


class Loft:
    """A limb-like body around the line a to b. rows: (t, left, right, front, back) radii at t (0 at a, 1 at b).
    left is towards `side`. power 2 is an ellipse, higher is squarer."""

    def __init__(self, a, b, rows, side=(1, 0, 0), front=(0, 0, 1), power=2.3, end=.02):
        self.a, d = A(*a), A(*b) - A(*a)
        self.l, self.x = float(np.linalg.norm(d)), unit(d)
        s = np.asarray(side, np.float32) - self.x * np.dot(side, self.x)
        self.s = unit(s)
        f = np.cross(self.x, self.s)
        self.f = f if f @ A(*front) > 0 else -f
        rows = np.array(rows, float)
        self.t = np.linspace(rows[0, 0], rows[-1, 0], 97)
        self.r = PchipInterpolator(rows[:, 0], rows[:, 1:])(self.t).astype(np.float32)
        self.power, self.end = power, end

    def local(self, P):
        q = P - self.a
        return q @ self.x / self.l, q @ self.s, q @ self.f

    def at(self, t, s, f):
        return self.a + self.x * self.l * t + self.s * s + self.f * f

    def __call__(self, P):
        t, u, w = self.local(P)
        R = [np.interp(t, self.t, self.r[:, k]) for k in range(4)]
        ru, rw = np.where(u > 0, R[0], R[1]), np.where(w > 0, R[2], R[3])
        r = np.maximum(np.hypot(u, w), 1e-5)
        n = self.power
        rho = (np.abs(u / ru) ** n + np.abs(w / rw) ** n) ** (1 / n)
        d = np.maximum((r - r / rho) * .93, -np.minimum(ru, rw))
        return smax(d, np.maximum(self.t[0] - t, t - self.t[-1]) * self.l, self.end).astype(np.float32)


# ================================================================ noise
_noise = None


def noise(P, size):
    """Smooth random values, about -1 to 1, with features of `size` metres."""
    global _noise
    if _noise is None:
        n = ndimage.gaussian_filter(np.random.default_rng(3).normal(size=(96,) * 3), 1.2, mode='wrap')
        _noise = (n / n.std() / 2).astype(np.float32)
    q = (P / size * 3) % 96
    return ndimage.map_coordinates(_noise, np.asarray(q, np.float32).T, order=1, mode='grid-wrap')


# ================================================================ drawing on pieces
VIEWS = {'F': ((1, 0, 0), (0, 1, 0), (0, 0, 1)), 'B': ((-1, 0, 0), (0, 1, 0), (0, 0, -1)), 'S': ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
         'I': ((0, 0, 1), (0, 1, 0), (-1, 0, 0)), 'T': ((1, 0, 0), (0, 0, -1), (0, 1, 0))}


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


class Mark:
    """Something drawn on a piece, as seen from one side. kind: line, dot, ring, fill, glow, bump, cut.
    A cut is a closed shape that is taken out of the volume, dark inside."""

    def __init__(self, kind, view, pts, w=.0022, depth=.0035, color=None, curve=False, closed=False, geo=False, past=None):
        u, v, n = VIEWS[view] if isinstance(view, str) else view
        self.M, self.n = np.array([u, v], np.float32), A(*n)
        pts = np.array(pts, float).reshape(-1, 2)
        if kind == 'cut':
            geo, w = True, 0
        if closed and kind in ('line',):
            pts = np.vstack([pts, pts[:1]])
        if curve and len(pts) > 2:
            far = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
            x = np.linspace(0, far[-1], 6 * len(pts))
            from scipy.interpolate import CubicSpline
            pts = CubicSpline(far, pts, bc_type='periodic' if closed else 'natural')(x)
        self.kind, self.pts, self.w, self.color, self.past = kind, pts.astype(np.float32), w, color, past
        self.geo = geo and (w >= .0038 or kind == 'cut')  # thinner gaps only exist in the textures
        if kind == 'cut':  # small cut-outs are painted, with relief; only wide ones change the shape
            q = np.roll(pts, -1, 0)
            area = abs((pts[:, 0] * q[:, 1] - q[:, 0] * pts[:, 1]).sum()) / 2
            self.geo = 2 * area / np.linalg.norm(q - pts, axis=1).sum() > .0085
        self.depth = depth if self.geo else min(depth, .0045)

    def far(self, P):
        q = P @ self.M.T
        if self.kind in ('dot', 'bump'):
            return np.linalg.norm(q - self.pts[0], axis=1)
        if self.kind == 'ring':
            return np.abs(np.linalg.norm(q - self.pts[0], axis=1) - self.pts[1, 0])
        if self.kind in ('fill', 'glow', 'cut'):
            inside, d = np.zeros(len(q), bool), np.full(len(q), 9, np.float32)
            for a, b in zip(self.pts, np.roll(self.pts, -1, 0)):
                if a[1] != b[1]:
                    hit = (a[1] > q[:, 1]) != (b[1] > q[:, 1])
                    inside ^= hit & (q[:, 0] < (b[0] - a[0]) * (q[:, 1] - a[1]) / (b[1] - a[1]) + a[0])
                e = b - a
                t = np.clip((q - a) @ e / max(e @ e, 1e-9), 0, 1)
                d = np.minimum(d, np.linalg.norm(q - a - t[:, None] * e, axis=1))
            return np.where(inside, -d, d)
        d = np.full(len(q), 9, np.float32)
        for a, b in zip(self.pts, self.pts[1:]):
            e = b - a
            t = np.clip((q - a) @ e / max(e @ e, 1e-9), 0, 1)
            d = np.minimum(d, np.linalg.norm(q - a - t[:, None] * e, axis=1))
        return d

    def here(self, P, centre):
        """Only on the side that faces the viewer."""
        return (P @ self.n) > (centre @ self.n if self.past is None else self.past)


COLORS = {'armor': (.875, .88, .885), 'dark': (.085, .088, .095), 'rubber': (.33, .325, .315), 'cloth': (.875, .855, .815), 'steel': (.36, .37, .385)}


def ridge(view, line, height, wide, past=0.0):
    """A crest along a line: sharp on top, flowing out over `wide` metres. A negative height makes a valley."""
    k = Mark('line', view, line, past=past)

    def op(P):
        t = np.clip(1 - k.far(P) / wide, 0, 1)
        return height * t ** 1.45 * step(0, .035, P @ k.n - k.past)
    op.crest = k
    return op


def raised(view, shape, height, soft=.006, past=0.0):
    """A panel that stands out, or is sunk when height is negative."""
    k = Mark('cut', view, shape, past=past)
    return lambda P: height * (1 - step(-soft, 0, k.far(P))) * step(0, .012, P @ k.n - k.past)


def carved(fn, *ops):
    """A volume with crests and panels added."""
    out = lambda P: fn(P) - sum(op(P) for op in ops)
    out.ops = ops
    return out


PLATES = []  # every plate made so far, for tools/cages.py


def plate(base, view, outline, lift=.010, crown=.010, thick=.018, bevel=.006, ops=(), past=0.0, swell=.05):
    """One armour plate over a body: cut out by its outline, lifted off, domed towards its middle, with its own creases."""
    k = Mark('cut', view, outline, past=past)

    def fn(P):
        e, b = k.far(P), base(P)
        d = b - lift - crown * step(0, swell, -e) - sum(op(P) for op in ops)
        d = smax(d, e * .92, bevel)
        d = smax(d, -(b + thick), .004)
        return smax(d, past - P @ k.n, .008)
    # the same surface without its edges, plus what else is needed to model it by hand
    fn.parts = dict(top=lambda P: base(P) - lift - crown * step(0, swell, -k.far(P)) - sum(op(P) for op in ops), outline=k, thick=thick, bevel=bevel, ops=ops)
    PLATES.append(fn.parts)
    return fn


def greeble(u, v, size, seed=0, height=.0035):
    """Blocks of machinery: a pattern of small boxes at different heights with gaps between them."""
    u, v = np.asarray(u, float) / size, np.asarray(v, float) / size
    rnd = lambda a, b, k: np.mod(np.sin(a * 12.9898 + b * 78.233 + (k + seed) * 37.719) * 43758.5453, 1)
    row = np.floor(v)
    u = u / (.7 + 1.1 * rnd(row, 0, 1)) + rnd(row, 0, 2) * 7
    col = np.floor(u)
    x, y = u - col, v - row
    split = rnd(col, row, 3) > .55  # some boxes are cut in two
    y2 = np.where(split, np.mod(y * 2, 1), y)
    part = np.where(split, np.floor(y * 2), 0)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y2, 1 - y2) * np.where(split, .5, 1))
    ribs = (rnd(col, row + part * 9, 4) > .72) * .30 * np.sin(x * 2 * np.pi * 5)
    return (height * (step(.03, .10, edge) * (.35 + .65 * rnd(col, row + part * 9, 5) + ribs) - .35)).astype(np.float32)


class Piece:
    def __init__(self, name, fn, lo, hi, bone, base='armor', tris=2000, voxel=.004, mirror=False, marks=(), height=None, material=None, tint=None, worn=1.0):
        self.name, self.fn, self.lo, self.hi, self.bone = name, fn, A(*lo), A(*hi), bone
        self.base, self.tris, self.voxel, self.mirror, self.marks = base, tris, voxel, mirror, list(marks)
        self.height, self.tint, self.worn = height, tint, worn
        self.material = material or {'armor': 'Armor', 'cloth': 'Cloth'}.get(base, 'Body')
        self.centre = (self.lo + self.hi) / 2
        self.uv = None

    def solid(self, P):
        """The volume with its deep gaps cut out."""
        d = self.fn(P)
        for m in self.marks:
            if m.geo:
                x = np.maximum(m.far(P) - m.w, -(d + m.depth))
                d = np.where(m.here(P, self.centre), smax(d, -x, .004), d)
        return d

    def relief(self, P):
        """Height of the fine detail in metres, how dark it is there, and paint."""
        h, dark = np.zeros(len(P), np.float32), np.zeros(len(P), np.float32)
        for m in self.marks:
            if m.geo or m.kind in ('fill', 'glow'):
                continue
            on = np.flatnonzero(m.here(P, self.centre))
            if not len(on):
                continue
            f = m.far(P[on])
            s = 1 - (step(-.0011, .0007, f) if m.kind == 'cut' else step(m.w * .55, m.w * 1.15, f))
            if m.kind == 'bump':
                h[on] += m.depth * s
            else:
                h[on] -= m.depth * s
                if m.color is None:
                    dark[on] = np.maximum(dark[on], s)
        if self.height is not None:
            h = h + self.height(P)
        return h, dark

    def build(self):
        h = self.voxel
        n = np.ceil((self.hi - self.lo) / h / 8).astype(int) * 8
        D = np.empty(n, np.float32)
        c = np.stack(np.meshgrid(*[np.arange(k // 8) * 8 + 3.5 for k in n], indexing='ij'), -1).reshape(-1, 3).astype(np.float32)
        d = self.solid(self.lo + c * h)
        near = np.abs(d) < 8 * h * 1.25 + .012
        cell = np.stack(np.meshgrid(*[np.arange(8)] * 3, indexing='ij'), -1).reshape(-1, 3).astype(np.float32)
        B = np.repeat(np.where(d > 0, .1, -.1).astype(np.float32)[:, None], 512, 1)
        idx = np.flatnonzero(near)
        for k in range(0, len(idx), 1500):
            i = idx[k:k + 1500]
            P = self.lo + (c[i][:, None] - 3.5 + cell[None]).reshape(-1, 3) * h
            B[i] = self.solid(P).reshape(-1, 512)
        g = n // 8
        D = B.reshape(*g, 8, 8, 8).transpose(0, 3, 1, 4, 2, 5).reshape(n)
        D[[0, -1]] = np.maximum(D[[0, -1]], h); D[:, [0, -1]] = np.maximum(D[:, [0, -1]], h); D[:, :, [0, -1]] = np.maximum(D[:, :, [0, -1]], h)
        body, k = ndimage.label(D <= 0)  # drop crumbs
        if k > 1:
            size = np.bincount(body.ravel())
            D[np.isin(body, np.flatnonzero(size < max(60, .01 * size[1:].max())))  & (body > 0)] = h
        V, F = surface(settle(D, h))
        V, F = simplify(V, F, self.tris)
        self.V, self.F = (V * h + self.lo).astype(np.float32), F
        self.N = self.slope(self.solid, self.V, h * .8)
        return self

    @staticmethod
    def slope(f, P, e):
        g = np.stack([f(P + d) - f(P - d) for d in np.eye(3, dtype=np.float32) * e], 1)
        return g / np.maximum(np.linalg.norm(g, axis=1), 1e-9)[:, None]

    def unwrap(self):
        """Flat charts, one for each side a group of faces looks at. Sets uv (metres, per corner) and the chart of each face."""
        V, F = self.V, self.F
        n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None] * .5 + self.N[F].mean(1) * .5
        dirs = np.array([VIEWS['S'][2], VIEWS['I'][2], VIEWS['T'][2], (0, -1, 0), VIEWS['F'][2], VIEWS['B'][2]], float)
        axes = np.array([VIEWS['S'][:2], VIEWS['I'][:2], VIEWS['T'][:2], ((1, 0, 0), (0, 0, 1)), VIEWS['F'][:2], VIEWS['B'][:2]], float)
        e = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
        key = e[:, 0] * len(V) + e[:, 1]
        o = np.argsort(key, kind='stable')
        face = np.tile(np.arange(len(F)), 3)[o]
        same = key[o][1:] == key[o][:-1]
        a, b = face[:-1][same], face[1:][same]
        G = sparse.csr_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), (len(F),) * 2)
        fit = n @ dirs.T
        lab = fit.argmax(1)
        for _ in range(14):
            lab = (fit + .30 * (G @ np.eye(6)[lab]) - 9 * (fit < .22)).argmax(1)
        for _ in range(3):  # islands of a few faces join a neighbour
            k, comp = connected_components(sparse.csr_matrix((np.ones(len(a)) * (lab[a] == lab[b]), (a, b)), G.shape), directed=False)
            small = np.bincount(comp)[comp] < 8
            lab = np.where(small, (fit + 1.0 * (G @ np.eye(6)[lab]) - 9 * (fit < .05)).argmax(1), lab)
        on = lab[a] == lab[b]
        _, self.chart = connected_components(sparse.csr_matrix((np.ones(on.sum()), (a[on], b[on])), G.shape), directed=False)
        self.uv = np.einsum('fcx,fkx->fck', V[F], axes[lab]) * (1, -1)  # second axis runs down, like rows of pixels
        self.axes = axes[lab]


class Sheet:
    """Cloth: a grid of points (rows, columns, 3), given a thickness. uv in metres along the cloth."""

    def __init__(self, name, grid, size, bone, thick=.006, mirror=False, height=None, detail=1.0):
        self.name, self.bone, self.mirror, self.material, self.base, self.height, self.marks = name, bone, mirror, 'Cloth', 'cloth', height, []
        G = np.asarray(grid, np.float32)
        r, c = G.shape[:2]
        N = np.cross(np.gradient(G, axis=1), np.gradient(G, axis=0))
        N /= np.maximum(np.linalg.norm(N, axis=-1), 1e-9)[..., None]
        self.V = np.vstack([(G + N * thick / 2).reshape(-1, 3), (G - N * thick / 2).reshape(-1, 3)])
        self.N = np.vstack([N.reshape(-1, 3), -N.reshape(-1, 3)])
        i = np.arange(r * c).reshape(r, c)
        q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
        F = np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        # check which way round the front faces
        t = F[len(F) // 2]
        if np.cross(self.V[t[1]] - self.V[t[0]], self.V[t[2]] - self.V[t[0]]) @ self.N[t[0]] < 0:
            F = F[:, ::-1]
        back = F[:, ::-1] + r * c
        rim = np.r_[i[0, :-1], i[:-1, -1], i[-1, :0:-1], i[:0:-1, 0]]
        nxt = np.roll(rim, -1)
        W = np.vstack([np.stack([rim, nxt, nxt + r * c], 1), np.stack([rim, nxt + r * c, rim + r * c], 1)])
        d = {(x, y) for f in F for x, y in zip(f, np.roll(f, -1))}
        if (rim[0], nxt[0]) in d:
            W = W[:, ::-1]
        self.F = np.vstack([F, back, W])
        s, t = np.meshgrid(np.linspace(0, size[0], c), np.linspace(0, size[1], r))
        uv = np.stack([s, t], -1).reshape(-1, 2)
        self.uv = np.vstack([uv, uv])[self.F].astype(float) * detail  # detail below 1 takes less room in the texture
        self.detail = detail
        self.chart, self.axes, self.G = np.zeros(len(self.F), int), None, G

    def build(self):
        return self

    def unwrap(self):
        pass


# ================================================================ textures
def pack(pieces, size, pad=5):
    """Places all charts in a square. Sets piece.px: corner positions in pixels."""
    items = []
    for p in pieces:
        for c in range(p.chart.max() + 1):
            f = np.flatnonzero(p.chart == c)
            q = p.uv[f].reshape(-1, 2)
            items.append([p, f, q.min(0), np.ptp(q, axis=0) + 1e-5])

    def shelves(scale):
        wh = [np.ceil(i[3] * scale).astype(int) + 2 * pad for i in items]
        turn = [w[0] > w[1] and w[1] < size for w in wh]  # upright, so rows fill well
        wh = [w[::-1] if t else w for w, t in zip(wh, turn)]
        x = y = row = 0
        # skyline packing
        sky, out = np.zeros(size, int), [None] * len(wh)
        for k in sorted(range(len(wh)), key=lambda k: (-wh[k][1], -wh[k][0])):
            w, h = wh[k]
            if w > size:
                return None
            top = ndimage.maximum_filter1d(sky, w, origin=-(w // 2))[:size - w + 1]
            for x in np.argsort(top, kind='stable')[:1]:
                y = sky[x:x + w].max()
            if y + h > size:
                return None
            sky[x:x + w] = y + h
            out[k] = (x, y, turn[k])
        return out
    lo, hi = 50.0, 4000.0
    for _ in range(18):
        mid = (lo * hi) ** .5
        if shelves(mid) is None:
            hi = mid
        else:
            lo = mid
    place = shelves(lo)
    for p in pieces:
        p.px, p.turned = np.zeros(p.uv.shape), np.zeros(len(p.F), bool)
    for (p, f, at, wh), (x, y, turn) in zip(items, place):
        q = (p.uv[f] - at) * lo
        if turn:  # a quarter turn, not a flip
            q = np.stack([wh[1] * lo - q[..., 1], q[..., 0]], -1)
        p.px[f] = q + (x + pad, y + pad)
        p.turned[f] = turn
    return lo


def bake(pieces, size, out, prefix, grid=.012, log=print):
    """Paints the textures. Returns {FBX property: file}."""
    scale = pack(pieces, size)
    log('texture density: %.0f pixels per metre' % scale)
    # --- distance to the whole body, for soft shadows
    lo = np.min([p.V.min(0) for p in pieces], 0) - .2
    hi = np.max([p.V.max(0) for p in pieces], 0) + .2
    hi[0] = max(hi[0], -lo[0]); lo[0] = -hi[0]
    n = np.ceil((hi - lo) / grid).astype(int) + 1
    hi = lo + (n - 1) * grid
    lo[0] = -(n[0] - 1) * grid / 2
    room = np.full(n, .2, np.float32)
    from scipy.spatial import cKDTree
    for p in pieces:
        a = np.maximum(((p.V.min(0) - .19 - lo) / grid).astype(int), 0)
        b = np.minimum(((p.V.max(0) + .19 - lo) / grid).astype(int) + 1, n)
        g = np.stack(np.meshgrid(*[np.arange(i, j) for i, j in zip(a, b)], indexing='ij'), -1).reshape(-1, 3)
        P = (lo + g * grid).astype(np.float32)
        d = p.fn(P) if isinstance(p, Piece) else cKDTree(ndimage.zoom(p.G, (5, 5, 1), order=1).reshape(-1, 3)).query(P, distance_upper_bound=.2)[0].clip(0, .2) - .012
        s = tuple(slice(i, j) for i, j in zip(a, b))
        room[s] = np.minimum(room[s], d.reshape(b - a))
        if p.mirror:
            s = (slice(n[0] - b[0], n[0] - a[0]),) + s[1:]
            room[s] = np.minimum(room[s], d.reshape(b - a)[::-1])
    free = lambda P: ndimage.map_coordinates(room, ((P - lo) / grid).T, order=1, mode='nearest')

    # --- which triangle covers which texel
    who, bary = np.full((size, size), -1, np.int32), np.zeros((size, size, 2), np.float32)
    PX = np.concatenate([p.px for p in pieces])
    X, Y = np.arange(size) + .5, np.arange(size) + .5
    for grow in (.9, 1e-4):  # first with a margin, then exact, so exact always wins
        for i, (a, b, c) in enumerate(PX):
            x0, x1 = int(max(min(a[0], b[0], c[0]) - grow, 0)), int(max(a[0], b[0], c[0]) + grow) + 1
            y0, y1 = int(max(min(a[1], b[1], c[1]) - grow, 0)), int(max(a[1], b[1], c[1]) + grow) + 1
            det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if abs(det) < 1e-9:
                continue
            x, y = X[x0:x1][None] - a[0], Y[y0:y1][:, None] - a[1]
            u = (x * (c[1] - a[1]) - y * (c[0] - a[0])) / det
            v = (y * (b[0] - a[0]) - x * (b[1] - a[1])) / det
            e = grow * max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(b - c)) / abs(det)
            on = (u >= -e) & (v >= -e) & (u + v <= 1 + e)
            who[y0:y1, x0:x1][on] = i
            bary[y0:y1, x0:x1][on] = np.stack([u, v], -1)[on]
    color = np.zeros((size, size, 3), np.float32)
    normal = np.zeros((size, size, 3), np.float32); normal[..., 2] = 1
    glow = np.zeros((size, size, 3), np.float32)
    start = 0
    e = .7 / scale
    for p in pieces:
        yy, xx = np.nonzero((who >= start) & (who < start + len(p.F)))
        f, (u, v) = who[yy, xx] - start, bary[yy, xx].T
        start += len(p.F)
        B = np.stack([1 - u - v, u, v], 1)
        P = np.einsum('nk,nkx->nx', B, p.V[p.F[f]]).astype(np.float32)
        N = np.einsum('nk,nkx->nx', B, p.N[p.F[f]])
        N = (N / np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]).astype(np.float32)
        shape, rgb = Look(p, P, N, f, B, e, size)
        ao = 1 - np.clip(sum(w * np.clip(1 - free(P + N * h) / h, 0, 1.2) for h, w in ((.02, .16), (.05, .20), (.10, .22), (.17, .20))), 0, .92)
        rgb = rgb * (ao ** 1.15)[:, None]
        color[yy, xx] = np.clip(rgb, 0, 1)
        normal[yy, xx] = shape
        for m in p.marks:
            if m.kind == 'glow':
                s = (1 - step(-.0006, .0010, m.far(P))) * m.here(P, p.centre)
                halo = np.exp(-np.maximum(m.far(P), 0) / .007) * .16 * m.here(P, p.centre)
                c = np.array(m.color or (1, .36, .05), np.float32)
                glow[yy, xx] = np.maximum(glow[yy, xx], (s + halo)[:, None] * c)
                hot = s[:, None]
                color[yy, xx] = color[yy, xx] * (1 - hot) + hot * np.minimum(c * 1.0 + .05, 1)
        log('  painted', p.name, len(yy))
    # --- bleed over the edges of the charts
    empty = who < 0
    i, j = ndimage.distance_transform_edt(empty, return_distances=False, return_indices=True)
    from PIL import Image
    os.makedirs(out, exist_ok=True)
    files = {}
    for prop, name, img, q in (('DiffuseColor', 'BaseColor', color, 86), ('NormalMap', 'Normal', normal * .5 + .5, 92), ('EmissiveColor', 'Emissive', glow, 85)):
        img = (np.clip(img[i, j], 0, 1) * 255 + .5).astype(np.uint8)
        files[prop] = os.path.join(out, '%s_%s.jpg' % (prefix, name))
        img = Image.fromarray(img)
        small = {'NormalMap': size // 2, 'EmissiveColor': size // 4}.get(prop, size)  # colour carries the finest detail
        img = img.resize((small, small), Image.BOX) if small < size else img
        img.save(files[prop], quality=q, subsampling=0)
    for p in pieces:
        p.st = np.stack([p.px[..., 0] / size, 1 - p.px[..., 1] / size], -1)
    return files


def Look(p, P, N, f, B, e, size):
    """Tangent-space normal and colour for the texels of one piece."""
    base = np.array(p.tint if getattr(p, 'tint', None) else COLORS[p.base], np.float32)
    turned = p.turned[f]
    if isinstance(p, Sheet):
        uv = np.einsum('nk,nkx->nx', B, p.uv[f])
        uv, e = uv / p.detail, e / p.detail
        q = np.c_[uv, np.zeros(len(uv))].astype(np.float32)
        H = lambda q: noise(q * (1, .35, 1), .06) * .0030 + noise(q, .018) * .0007 + noise(q, .0035) * .00022
        d = np.stack([(H(q + s) - H(q - s)) / (2 * e) for s in np.eye(3, dtype=np.float32)[:2] * e], 1)
        t = np.c_[-d[:, 0], d[:, 1], np.ones(len(d))]  # rows run down, green runs up
        rgb = base * (1 + .05 * noise(q, .15) + .05 * noise(q, .004) + .03 * noise(q, .03))[:, None]
        low = np.clip(1 - P[:, 1] / .35, 0, 1) if P[:, 1].min() < .1 else 0
        rgb = rgb * (1 - (low * (.16 + .16 * noise(q, .05)))[:, None] * np.array([.8, 1, 1.25]))
    else:
        for _ in range(2):  # onto the true surface
            P = P - N * np.clip(p.solid(P), -.004, .004)[:, None]

        def full(Q):
            return p.solid(Q) - p.relief(Q)[0]
        D = np.stack([full(P + s) - full(P - s) for s in np.eye(3, dtype=np.float32) * e], 1)
        D /= np.maximum(np.linalg.norm(D, axis=1), 1e-9)[:, None]
        a, b = p.axes[f][:, 0], p.axes[f][:, 1]
        T = a - N * (a * N).sum(1, keepdims=True)
        T /= np.maximum(np.linalg.norm(T, axis=1), 1e-9)[:, None]
        U = np.cross(N, T)
        t = np.stack([(D * T).sum(1), (D * U).sum(1), np.maximum((D * N).sum(1), .15)], 1)
        # --- colour
        h, dark = p.relief(P)
        skin = p.fn(P)
        deep = step(-.0025, -.006, skin)  # inside a gap
        rgb = np.repeat(base[None], len(P), 0)
        if p.base == 'armor':  # a fine frosted grain
            rgb = rgb * (1 + .022 * noise(P, .0032))[:, None]
        rgb = rgb * (1 + .018 * noise(P, .20) + .014 * noise(P, .03))[:, None]
        if p.base == 'armor':
            for m in p.marks:
                if m.kind == 'line' or m.kind == 'ring':  # grime along the seams
                    near = np.exp(-np.maximum(m.far(P) - m.w, 0) / .006) * m.here(P, p.centre)
                    rgb = rgb * (1 - .16 * p.worn * near * np.clip(.6 + .8 * noise(P, .03), 0, 1))[:, None]
            stain = np.clip(noise(P * A(1, .30, 1), .035) - .75, 0, 1) * np.clip(noise(P, .16) + .3, 0, 1)
            rgb = rgb * (1 - .18 * p.worn * stain[:, None] * np.array([.8, 1, 1.15]))
            edge = np.clip((p.solid(P - N * .005) + .005) / .005, 0, 1)
            chip = step(.10, .35, edge + .30 * noise(P, .012) - .12) * step(.25, .55, noise(P, .022))
            speck = step(1.12, 1.22, noise(P, .0065)) * step(.25, .5, noise(P, .11))
            chip = np.maximum(chip * .75, speck * .8) * p.worn
            rgb = rgb * (1 - chip[:, None]) + chip[:, None] * .17
        for m in p.marks:
            if m.kind == 'fill' or (m.color is not None and m.kind not in ('glow', 'cut')):
                s = (1 - step(-.0005, .0006, m.far(P) - (0 if m.kind == 'fill' else m.w))) * m.here(P, p.centre)
                s = s * (1 - .8 * step(.55, .75, noise(P, .010)))
                rgb = rgb * (1 - s[:, None]) + s[:, None] * np.array(m.color or (.05, .05, .055))
        ink = np.maximum(dark * .93, deep)[:, None]
        rgb = rgb * (1 - ink) + ink * np.array([.030, .031, .034])
        if p.base != 'armor':  # rub marks on what stands out
            top = np.clip(h / max(np.abs(h).max(), 1e-5), 0, 1)
            rgb = rgb * (1 + .55 * top[:, None])
    t = t / np.linalg.norm(t, axis=1)[:, None]
    x, y = t[:, 0].copy(), t[:, 1].copy()
    t[:, 0], t[:, 1] = np.where(turned, y, x), np.where(turned, -x, y)
    return t, rgb


# ================================================================ skin weights
def weigh(P, bone, index):
    """One bone, or a list of (bone, from, to, spread) that share the points by how close they are."""
    if isinstance(bone, str):
        return [[(index[bone], 1.0)]] * len(P)
    D = []
    for name, a, b in bone:
        a, d = A(*a), A(*b) - A(*a)
        t = np.clip((P - a) @ d / (d @ d), 0, 1)
        D.append(np.linalg.norm(P - a - t[:, None] * d, axis=1))
    D = np.stack(D, 1)
    W = np.exp(-(D - D.min(1, keepdims=True)) / .022)
    W[W < .03] = 0
    for i in np.flatnonzero((W > 0).sum(1) > 4):
        W[i, np.argsort(W[i])[:-4]] = 0
    W /= W.sum(1, keepdims=True)
    ids = [index[b[0]] for b in bone]
    return [[(ids[k], float(w[k])) for k in np.flatnonzero(w)] for w in W]
