"""Building blocks for the mechanical characters: cable bundles, small parts and armour of flat, overlapping sheets.

Work in metres, Y up, +Z forward, with the character's left at +X. A Mech collects everything and exports it.
Every armour piece becomes its own mesh, bound to one bone, so it can be moved, swapped or removed on its own.
Inside a piece the sheets are loose parts too: flat polygons that lap over each other and only read as round together.
"""
import re
import zlib
import numpy as np
from scipy.interpolate import PchipInterpolator

LOW = True  # game-ready density; Mech(low=False) builds the same model with full detail

norm = lambda v: np.asarray(v, float) / max(np.linalg.norm(v), 1e-12)
vec = lambda *a: np.array(a, float)

MATERIALS = {
    # armour
    'Armor_White': dict(color=(.68, .675, .665), shininess=28, specular=.3),
    'Armor_Navy': dict(color=(.018, .024, .042), shininess=48, specular=.5),
    'Line': dict(color=(.13, .115, .105), shininess=8, specular=.1),
    'Accent_Orange': dict(color=(.90, .24, .02), shininess=20, specular=.2, emissive=(.30, .07, .0)),
    'Armor_Dark': dict(color=(.075, .082, .098), shininess=26, specular=.4),
    'Mark_Black': dict(color=(.010, .010, .012), shininess=8, specular=.1),
    'Armor_Shade': dict(color=(.55, .545, .535), shininess=24, specular=.3),
    'Armor_Grey': dict(color=(.33, .34, .355), shininess=36, specular=.35),
    'Steel_Dark': dict(color=(.035, .038, .043), shininess=45, specular=.5),
    # cables
    'Cable_Black': dict(color=(.008, .008, .009), shininess=22, specular=.4),
    'Cable_Dark': dict(color=(.028, .03, .033), shininess=20, specular=.4),
    'Cable_Grey': dict(color=(.10, .105, .11), shininess=14, specular=.3),
    'Cable_Light': dict(color=(.24, .25, .26), shininess=14, specular=.3),
    # small parts
    'Part_Steel': dict(color=(.36, .37, .39), shininess=50, specular=.6),
    'Part_Brass': dict(color=(.50, .30, .07), shininess=45, specular=.6),
    'Part_Orange': dict(color=(.80, .16, .01), shininess=25, specular=.3),
    'Part_Yellow': dict(color=(.80, .47, .02), shininess=25, specular=.3),
    'Part_Red': dict(color=(.50, .02, .02), shininess=25, specular=.3),
    'Part_Blue': dict(color=(.02, .13, .50), shininess=25, specular=.3),
    'Part_Teal': dict(color=(.01, .30, .28), shininess=25, specular=.3),
    'Glow_Blue': dict(color=(.02, .12, .40), shininess=20, specular=.2, emissive=(.05, .42, 1.0)),
    'Glow': dict(color=(.02, .25, .10), shininess=10, specular=.1, emissive=(.06, 1.0, .32)),
}


CAGES = False  # tools/cages.py turns this on before it loads a character


class Shape:
    """Geometry being collected. Faces keep their own corner normals, so hard and soft edges can mix."""

    def __init__(self):
        self.V, self.F, self.N, self.UV, self.M, self.W = [], [], [], [], [], []

    def flat(self, V, F, mat, w):
        """Faces with hard edges. w is a list of (bone, weight), the same for all points."""
        base = len(self.V)
        V = np.asarray(V, float)
        self.V.extend(V)
        self.W.extend([w] * len(V))
        for f in F:
            p = V[list(f)]
            n = np.zeros(3)
            for i in range(1, len(f) - 1):
                n += np.cross(p[i] - p[0], p[i + 1] - p[0])
            n = norm(n)
            ax = int(np.argmax(np.abs(n)))
            u, v = [(2, 1), (0, 2), (0, 1)][ax]
            self.F.append([base + i for i in f])
            self.N.extend([n] * len(f))
            self.UV.extend((q[u], q[v]) for q in p)
            self.M.append(mat)

    def compact(self):
        """Drop points that no face uses."""
        used = np.zeros(len(self.V), bool)
        used[np.concatenate([np.asarray(f) for f in self.F])] = True
        new = np.cumsum(used) - 1
        self.V = [v for v, u in zip(self.V, used) if u]
        self.W = [w for w, u in zip(self.W, used) if u]
        self.F = [[int(new[i]) for i in f] for f in self.F]

    def tube(self, P, R, mat, W, sides=6, up=None):
        """A round tube through points P with radius R (number or one per point) and weights W per point."""
        P = np.asarray(P, float)
        n = len(P)
        R = np.broadcast_to(R, n)
        T = np.gradient(P, axis=0)
        T /= np.maximum(np.linalg.norm(T, axis=1), 1e-9)[:, None]
        a = norm(np.cross(T[0], up if up is not None else ([0, 1, 0] if abs(T[0][1]) < .9 else [1, 0, 0])))
        ang = np.arange(sides) * 2 * np.pi / sides
        base = len(self.V)
        rings = []
        for i in range(n):
            a = norm(a - T[i] * a.dot(T[i]))
            b = np.cross(T[i], a)
            d = np.cos(ang)[:, None] * a + np.sin(ang)[:, None] * b
            rings.append(d)
            self.V.extend(P[i] + R[i] * d)
            self.W.extend([W[i]] * sides)
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        for i in range(n - 1):
            for j in range(sides):
                k = (j + 1) % sides
                self.F.append([base + i * sides + j, base + i * sides + k, base + (i + 1) * sides + k, base + (i + 1) * sides + j])
                self.N.extend([rings[i][j], rings[i][k], rings[i + 1][k], rings[i + 1][j]])
                self.UV.extend([(j / sides, run[i]), ((j + 1) / sides, run[i]), ((j + 1) / sides, run[i + 1]), (j / sides, run[i + 1])])
                self.M.append(mat)
        for i, s in ((0, -1), (n - 1, 1)):
            ring = [base + i * sides + j for j in range(sides)]
            self.F.append(ring if s > 0 else ring[::-1])
            self.N.extend([T[i] * s] * sides)
            self.UV.extend([(0, 0)] * sides)
            self.M.append(mat)


def keep_points(P, tolerance):
    """Which points of a path are needed to stay within tolerance of it (Douglas-Peucker, any dimension)."""
    P = np.asarray(P, float)
    keep, todo = {0, len(P) - 1}, [(0, len(P) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d = P[b] - P[a]
        t = np.clip((P[a + 1:b] - P[a]) @ d / max(d @ d, 1e-12), 0, 1)
        off = np.linalg.norm(P[a + 1:b] - P[a] - t[:, None] * d, axis=1)
        if off.max() > tolerance:
            k = a + 1 + int(off.argmax())
            keep.add(k)
            todo += [(a, k), (k, b)]
    return sorted(keep)


def is_right(name):
    return re.search(r'_R(_|$)', name) is not None


def basis(x, hint=(0, 1, 0)):
    """Right-handed axes with the first along x and the second as close to hint as possible."""
    x = norm(x)
    y = np.asarray(hint, float) - x * np.dot(hint, x)
    if np.linalg.norm(y) < 1e-6:
        y = np.cross(x, [0, 0, 1] if abs(x[2]) < .9 else [1, 0, 0])
    y = norm(y)
    return np.array([x, y, np.cross(x, y)])


def prism(shape, at, axes, length, r0, r1, sides, mat, w, start=0.0):
    """Faceted cylinder or cone along axes[0], centred lengthwise on `at` when start is 0."""
    if LOW:
        sides = {6: 4, 7: 5, 8: 5, 10: 6, 12: 7, 14: 8, 16: 9, 24: 12}.get(sides, sides)
    sides = int(sides)
    ang = (np.arange(sides) + .5) * 2 * np.pi / sides
    ring = lambda x, r: at + axes[0] * x + r * (np.cos(ang)[:, None] * axes[1] + np.sin(ang)[:, None] * axes[2])
    x0, x1 = start - length / 2, start + length / 2
    V = np.vstack([ring(x0, r0), ring(x1, r1)])
    F = [[j, (j + 1) % sides, sides + (j + 1) % sides, sides + j] for j in range(sides)]
    F += [list(range(sides))[::-1], list(range(sides, 2 * sides))]
    shape.flat(V, F, mat, w)


def box(shape, at, axes, size, mat, w, bevel=.18):
    """A block with cut corners along its length."""
    sx, sy, sz = np.asarray(size, float) / 2
    b = min(sy, sz) * bevel * 2
    if LOW:
        prism(shape, np.asarray(at, float), np.array([axes[0], axes[1] * sy, axes[2] * sz]), sx * 2, 2 ** .5, 2 ** .5, 4.0, mat, w)
        return
    outline = [(sy, sz - b), (sy - b, sz), (b - sy, sz), (-sy, sz - b), (-sy, b - sz), (b - sy, -sz), (sy - b, -sz), (sy, b - sz)]
    V = [at + axes[0] * x + axes[1] * y + axes[2] * z for x in (-sx, sx) for y, z in outline]
    F = [[j, (j + 1) % 8, 8 + (j + 1) % 8, 8 + j] for j in range(8)] + [list(range(8))[::-1], list(range(8, 16))]
    c = np.mean(V, axis=0)
    V = np.array(V)
    F = [f if np.dot(np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[1]]), V[f].mean(0) - c) > 0 else f[::-1] for f in F]
    shape.flat(V, F, mat, w)


def sheet(shape, corners, outward, w, thick, mat='Armor_White', back='Armor_Grey', edge=.003):
    """One flat sheet of metal: a polygon pressed onto its best plane, with a fine cut edge that catches light."""
    C = np.asarray(corners, float)
    k = len(C)
    mid = C.mean(0)
    n = norm(sum(np.cross(C[i] - mid, C[(i + 1) % k] - mid) for i in range(k)))
    if np.dot(n, outward) < 0:
        C, n = C[::-1], -n
    C = C - np.outer((C - mid) @ n, n)
    e = min(edge, np.linalg.norm(C - mid, axis=1).min() * .2)
    top = C + np.array([norm(mid - c) for c in C]) * e
    V = np.vstack([top, C - n * e, C - n * thick])
    ring = range(k)
    shape.flat(V, [list(ring)] + [[i, k + i, k + (i + 1) % k, (i + 1) % k] for i in ring] +
               [[k + i, 2 * k + i, 2 * k + (i + 1) % k, k + (i + 1) % k] for i in ring], mat, w)
    shape.flat(V, [[2 * k + i for i in ring][::-1]], back, w)


class On:
    """Places along a bone: x runs from 0 to 1 along it, o is outward and s sideways, both in metres."""

    def __init__(self, a, b, out, side=1):
        self.a, self.d = np.asarray(a, float), np.subtract(b, a)
        ax = basis(self.d, out)
        self.x, self.o, self.s = ax[0], ax[1], ax[2] * side

    def p(self, *pts):
        return [self.a + self.d * x + self.o * o + self.s * s for x, o, s in pts]

    def n(self, x, o, s):
        return self.x * x + self.o * o + self.s * s


class Surface:
    """A smooth surface through a grid of points, with places given as (u, v)."""

    def __init__(self, grid, outward, outline):
        self.G, self.outline = np.asarray(grid, float), outline
        self.breaks, self.taken = None, []
        self.nu, self.nv = self.G.shape[:2]
        self.along = PchipInterpolator(np.arange(self.nu), self.G, axis=0) if self.nu > 1 else None
        self.facing = norm(np.asarray(outward, float).reshape(-1, 3).mean(0))
        mid = np.asarray(outward, float)[self.nu // 2, self.nv // 2]
        p, u, v = self.point(.5, .5), self.point(.52, .5) - self.point(.48, .5), self.point(.5, .52) - self.point(.5, .48)
        self.sign = 1 if np.dot(np.cross(u, v), mid) > 0 else -1

    def row(self, u, vs):
        line = self.along(np.clip(u, 0, 1) * (self.nu - 1))
        curve = PchipInterpolator(np.arange(self.nv), line, axis=0)
        if self.breaks is None:
            return curve(np.clip(vs, 0, 1) * (self.nv - 1))
        P = curve(self.breaks * (self.nv - 1))
        return np.stack([np.interp(vs, self.breaks, P[:, k]) for k in range(3)], 1)

    def point(self, u, v):
        return self.row(u, np.array([v]))[0]

    def span(self, u):
        o = np.array(self.outline, float)
        return np.interp(u, o[:, 0], o[:, 1]), np.interp(u, o[:, 0], o[:, 2])

    def width(self, u):
        return max(np.linalg.norm(np.diff(self.row(u, np.linspace(0, 1, 9)), axis=0), axis=1).sum(), .02)

    def tangents(self, u, v):
        h = .01
        a = (self.point(u + h, v) - self.point(u - h, v)) / (min(u + h, 1) - max(u - h, 0))
        b = (self.point(u, v + h) - self.point(u, v - h)) / (min(v + h, 1) - max(v - h, 0))
        return a, b

    def __call__(self, u, v):
        a, b = self.tangents(u, v)
        return self.point(u, v), norm(np.cross(a, b)) * self.sign

    def clear(self, u, v, room):
        """True when (u, v) is at least `room` metres from the outline and from every gap."""
        lo, hi = self.span(u)
        w, a = self.width(u), np.linalg.norm(self.tangents(u, v)[0])
        return lo + room / w < v < hi - room / w and all(abs(np.interp(u, c[:, 0], c[:, 1]) - v) * w > room for c in self.cuts) \
            and all(abs(c - u) * a > room for c in self.across)

    def draw(self, u, v, shapes, mat='Mark_Black', turn=0.0, up=.0035):
        """Paint flat shapes at (u, v). Their points are in metres: x along the part, y across it."""
        a, b = self.tangents(u, v)
        la, lb, c, s = np.linalg.norm(a), np.linalg.norm(b), np.cos(np.radians(turn)), np.sin(np.radians(turn))
        for P in shapes:
            V = []
            for x, y in P:
                x, y = x * c - y * s, (x * s + y * c) * self.sign
                p, n = self(u + x / la, v + y / lb)
                V.append(p + n * up)
            self.shape.flat(V, [list(range(len(V)))], mat, self.w)
            f = self.shape.F[-1]
            if np.dot(self.shape.N[-1], self(u, v)[1]) < 0:
                f.reverse()
                for k in range(1, len(f) + 1):
                    self.shape.N[-k] = -self.shape.N[-k]

    def slit(self, u, v, length, width, turn, mat='Mark_Black', shift=0.0):
        l, h, y = length / 2, width / 2, shift
        self.taken.append((self.point(u, v), l))
        n = max(1, int(np.ceil(length / (.045 if LOW else .018))))
        xs = np.linspace(-l, l, n + 1)
        lean = lambda x, side: x + (h if side else -h) * .9
        self.draw(u, v, [[(lean(p, 0), y - h), (lean(q, 0), y - h), (lean(q, 1), y + h), (lean(p, 1), y + h)] for p, q in zip(xs, xs[1:])], mat, turn)

    def vent(self, u, v, length, width, turn, core='Accent_Orange', limit=None):
        """A small recessed opening with cut corners and a bar inside."""
        l, h, c = length / 2, width / 2, width * .32
        ring = lambda l, h, c: [(-l + c, -h), (l - c, -h), (l, -h + c), (l, h - c), (l - c, h), (-l + c, h), (-l, h - c), (-l, -h + c)]
        self.taken.append((self.point(u, v), l))
        a, b = self.tangents(u, v)
        p, n = self(u, v)
        s, t = np.sin(np.radians(turn)), np.cos(np.radians(turn))
        x = norm(norm(a) * t + np.cross(n, norm(a)) * s)
        y = np.cross(n, x)
        # It is flat, so it has to clear the highest point of the curved plate beneath it.
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        rise = 0
        for i, j in ring(l + .006, h + .006, c):
            d = x * i + y * j
            rise = max(rise, (self.point(u + d @ a / la ** 2, v + d @ b / lb ** 2) - p) @ n)
        if limit is not None and rise > limit:
            return False
        bar = [(-l * .8, -h * .38), (l * .8, -h * .38), (l * .8, h * .38), (-l * .8, h * .38)]
        for k, (P, mat) in enumerate(((ring(l, h, c), 'Mark_Black'), (bar, core)) if LOW else ((ring(l + .007, h + .007, c), 'Line'), (ring(l, h, c), 'Mark_Black'), (ring(l * .80, h * .38, c * .3), core))):
            self.shape.flat([p + x * i + y * j + n * (rise + .003 + k * .0012) for i, j in P], [list(range(len(P)))], mat, self.w)
        return True

    def trace(self, path, width=.0055, mat='Line'):
        """A thin engraved line through (u, v) points."""
        for (u0, v0), (u1, v1) in zip(path, path[1:]):
            a, b = self.point(u0, v0), self.point(u1, v1)
            n = max(1, int(np.ceil(np.linalg.norm(b - a) / (.07 if LOW else .03))))
            at = [self(u0 + (u1 - u0) * t, v0 + (v1 - v0) * t) for t in np.linspace(0, 1, n + 1)]
            V = []
            for i, (p, up) in enumerate(at):
                d = norm(at[min(i + 1, n)][0] - at[max(i - 1, 0)][0])
                side = np.cross(up, d) * width / 2
                V += [p + up * .003 - side, p + up * .003 + side]
            self.shape.flat(V, [[2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1] for i in range(n)], mat, self.w)

    def panel_line(self, rng, across=False):
        """A line that follows one edge at a small distance, with a jog, like a seam between two panels."""
        side, jog = rng.random() < .5, rng.uniform(.38, .60)

        def at(u, far):
            lo, hi = self.span(u)
            d = min(far / self.width(u), (hi - lo) * .45)
            return (u, hi - d) if side else (u, lo + d)
        self.trace([at(.12, .040), at(jog, .040), at(jog + .07, .072), at(.88, .072)])
        if across:
            lo, hi = self.span(jog - .12)
            v = at(jog - .12, .040)[1]
            end = lo + (hi - lo) * (.12 if side else .88)
            self.trace([(jog - .12, v), (jog - .12, v + (end - v) * .55), (jog - .05, v + (end - v) * .72), (jog - .05, end)])

    def digits(self, u, v, text, height, turn=0.0, mat='Mark_Black'):
        """Stencil digits."""
        bars = {'a': (0, 1, 0), 'b': (1, .5, 1), 'c': (1, 0, 1), 'd': (0, 0, 0), 'e': (0, 0, 1), 'f': (0, .5, 1), 'g': (0, .5, 0)}
        lit = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg'}
        self.taken.append((self.point(u, v), height * .9))
        w, t = height * .5, height * .15
        for k, ch in enumerate(text):
            for seg in lit[ch]:
                x, y, tall = bars[seg]
                x0, y0 = x * w + k * height * .78 - len(text) * height * .36, (y - .5) * height
                P = [(x0 - t / 2, y0 + t * .15), (x0 + t / 2, y0 + t * .15), (x0 + t / 2, y0 + height * .5 - t * .15), (x0 - t / 2, y0 + height * .5 - t * .15)] if tall else \
                    [(x0 + t * .65, y0 - t / 2), (x0 + w - t * .65, y0 - t / 2), (x0 + w - t * .65, y0 + t / 2), (x0 + t * .65, y0 + t / 2)]
                self.draw(u, v, [P], mat, turn)


class Mech:
    def __init__(self, name, seed=1, low=True):
        global LOW
        LOW = low
        self.name, self.rng = name, np.random.default_rng(seed)
        self.bones, self.index = [], {}
        self.cables, self.parts, self.armor = Shape(), Shape(), {}
        self.extra = {}
        self.accent, self.dots = 'Accent_Orange', 0  # colour of the bars in vents; small round holes per shell
        self.soft = 0.0  # above 0, shells bulge in both directions by this share of their size, and lose their folds and sharp corners
        self.strands = []  # cables waiting to be melted into one body, see clump() and fuse()
        self.cages = [] if CAGES else None  # set to a list to also collect the shells as clean quad grids, see tools/cages.py
        self.pending = []  # shells that still get their random slits, once all fixed details are on
        self.grow = 1.0  # scales the width of plates and blades made from here on

    # ---------------------------------------------------------------- skeleton
    def bone(self, name, parent, at, to, hint=(0, 1, 0)):
        """A joint at `at` whose X axis points to `to`."""
        axes = basis(np.subtract(to, at), hint)
        self.index[name] = len(self.bones)
        self.bones.append(dict(name=name, parent=self.index[parent] if parent else -1, at=vec(*at), to=vec(*to), rot=axes.T))
        return name

    def at(self, name):
        return self.bones[self.index[name]]['at']

    def to(self, name):
        return self.bones[self.index[name]]['to']

    # ---------------------------------------------------------------- inside: cables and small parts
    def _path(self, points, radii, bones, step):
        """A rounded path through points: length at each point, count, places, centres, radii, two side axes, weights."""
        P = np.asarray(points, float)
        L = np.linalg.norm(np.diff(P, axis=0), axis=1)
        s = np.r_[0, np.cumsum(L)]
        n = max(int(s[-1] / step), 4)
        t = np.linspace(0, s[-1], n)
        C = np.stack([np.interp(t, s, P[:, k]) for k in range(3)], 1)
        for _ in range(3):  # round the corners a little
            C[1:-1] = (C[:-2] + 2 * C[1:-1] + C[2:]) / 4
        R = np.interp(t, s, radii)
        T = np.gradient(C, axis=0)
        T /= np.linalg.norm(T, axis=1)[:, None]
        A = np.empty_like(C)
        a = basis(T[0])[1]
        for i in range(n):
            a = norm(a - T[i] * a.dot(T[i]))
            A[i] = a
        B = np.cross(T, A)
        W = []
        for x in t:
            i = min(int(np.searchsorted(s, x, 'right')) - 1, len(L) - 1)
            f = (x - s[i]) / L[i]
            here = self.index[bones[i]]
            other, amount = here, 0.0
            if f < .3 and i > 0:
                other, amount = self.index[bones[i - 1]], .5 * (1 - f / .3)
            elif f > .7 and i < len(L) - 1:
                other, amount = self.index[bones[i + 1]], .5 * (f - .7) / .3
            W.append([(here, 1.0)] if other == here or amount < .02 else [(here, 1 - amount), (other, amount)])
        return s, n, t, C, R, A, B, W

    def clump(self, points, radii, bones, strands=18, thick=(.13, .22), twist=2.2, over=.25, step=.035):
        """Like bundle(), for a solid inside: a thick core with twisted cables lying in its surface. thick is relative to
        the radius of the clump, over is the share of cables that cross over the others. fuse() turns them into one mesh."""
        rng = self.rng
        s, n, t, C, R, A, B, W = self._path(points, radii, bones, step)
        self.strands.append((C, R * .74, 'Cable_Black', W, True))
        x = t / s[-1]
        for k in range(strands):
            top = rng.random() < over
            r = rng.uniform(*thick) * (.8 if top else 1)
            ang = (k + rng.uniform(-.2, .2)) * 2 * np.pi / strands + twist * x * (-.7 if top else 1) + rng.uniform(.15, .4) * np.sin(t * rng.uniform(5, 10) + rng.uniform(0, 6))
            rho = (.93 if top else .82) + .09 * np.sin(t * rng.uniform(8, 16) + rng.uniform(0, 6))
            Q = C + (R * rho * np.cos(ang))[:, None] * A + (R * rho * np.sin(ang))[:, None] * B
            self.strands.append((Q, np.maximum(R * r, .0085), rng.choice(['Cable_Black', 'Cable_Dark', 'Cable_Grey'], p=[.38, .34, .28]), W, False))

    def strand(self, a, bone_a, b, bone_b, r, out=(0, 0, 0), mat='Cable_Dark'):
        """One heavy cable between two bones that melts into the clump."""
        t = np.linspace(0, 1, 13)
        P = np.outer(1 - t, a) + np.outer(t, b) + (4 * t * (1 - t))[:, None] * np.asarray(out, float)
        x = t * t * (3 - 2 * t)
        self.strands.append((P, np.full(13, r), mat, [[(self.index[bone_a], 1 - q), (self.index[bone_b], q)] for q in x], False))

    def fuse(self, voxel=.007, triangles=24000):
        """Melt all clumps and strands into one closed mesh."""
        from fuse import fuse
        V, F, N, M, W = fuse(self.strands, self.bones, voxel, triangles)
        S = self.cables
        base = len(S.V)
        S.V.extend(V)
        S.W.extend(W)
        for f, mat in zip(F, M):
            S.F.append([base + int(i) for i in f])
            n = N[f]
            S.N.extend(n)
            u, v = [(2, 1), (0, 2), (0, 1)][int(np.argmax(np.abs(n.sum(0))))]
            S.UV.extend((V[i][u], V[i][v]) for i in f)
            S.M.append(str(mat))

    def bundle(self, points, radii, bones, strands, thick=(.012, .026), parts=0, step=.064, loose=.12, twist=2.0, size=(.03, .07)):
        """A muscle of entwined cables through `points`. bones[i] drives the stretch from points[i] to points[i + 1];
        around each joint the cables blend between the two bones."""
        rng = self.rng
        s, n, t, C, R, A, B, W = self._path(points, radii, bones, step)
        # one thick core, so no light shows through the middle
        order = {self.index[b]: k for k, b in reversed(list(enumerate(bones)))}
        flow = np.array([sum(order[b] * x for b, x in w) for w in W]) * .05  # keeps points where the weights change

        def cable(Q, r, mat, a, b, sides):
            if not LOW:
                return self.cables.tube(Q[a:b], r if np.isscalar(r) else r[a:b], mat, W[a:b], sides)
            k = [a + i for i in keep_points(np.c_[Q[a:b], flow[a:b]], .0145)]
            sides = sides if sides == 7 else 4 if r > .021 else 3
            fat = {3: 1.25, 4: 1.12, 7: 1.2}[sides]  # fewer sides look thinner
            self.cables.tube(Q[k], (r if np.isscalar(r) else r[k]) * fat, mat, [W[i] for i in k], 6 if sides == 7 else sides)
        cable(C, R * .5, 'Cable_Black', 0, n, 7)
        lines = []
        for k in range(strands):
            r = rng.uniform(*thick)
            rho = np.sqrt((k + .5) / strands) * .9
            wob = rng.uniform(.10, .28)
            x = t / s[-1]
            ang = k * 2.39996 + rng.choice([-1, 1]) * twist * x * rng.uniform(.4, 1.3) + .7 * np.sin(x * rng.uniform(5, 12) + rng.uniform(0, 6))
            rr = rho + wob * np.sin(t * rng.uniform(7, 15) + rng.uniform(0, 6))
            if rng.random() < loose:  # a slack cable that leaves the bundle
                rr += rng.uniform(.25, .6) * np.exp(-((x - rng.uniform(.2, .8)) / .13) ** 2)
            rr = np.clip(rr, .25, 1.7)
            Q = C + (R * rr * np.cos(ang))[:, None] * A + (R * rr * np.sin(ang))[:, None] * B
            i0 = int(rng.integers(0, max(1, n // 8))) if rng.random() < .3 else 0
            i1 = n - (int(rng.integers(0, max(1, n // 8))) if rng.random() < .3 else 0)
            mat = rng.choice(['Cable_Black', 'Cable_Dark', 'Cable_Grey', 'Cable_Light'], p=[.40, .30, .21, .09])
            ribbed = rng.random() < .16 and r > thick[0] * 1.2
            buried = LOW and rr[i0:i1].mean() < .52 and rr[i0:i1].max() < .85
            if buried:
                rr = rr * 0  # nothing to see, so no parts on it either
            elif ribbed and not LOW:  # ribbed hose
                m = (i1 - i0) * 3
                g = np.linspace(i0, i1 - 1, m)
                QQ = np.stack([np.interp(g, np.arange(n), Q[:, c]) for c in range(3)], 1)
                rad = r * np.where(np.arange(m) % 2, 1.25, .92)
                self.cables.tube(QQ, rad, mat, [W[int(round(v))] for v in g], 6)
            else:
                cable(Q, r, mat, i0, i1, 6 if r > .024 else 5)
            lines.append((Q, r, i0, i1, rr))
        for _ in range(parts):
            Q, r, i0, i1, rr = lines[int(rng.integers(len(lines)))]
            good = [i for i in range(i0 + 1, i1 - 1) if rr[i] > .62]
            if not good:
                continue
            i = int(rng.choice(good))
            out = Q[i] - C[i]
            self.part(Q[i], norm(Q[i + 1] - Q[i - 1]), out, r, W[i], rng.uniform(*size))

    def colour(self):
        return self.rng.choice(['Part_Steel', 'Steel_Dark', 'Cable_Light', 'Part_Brass', 'Part_Red', 'Part_Orange', 'Part_Yellow', 'Part_Blue', 'Part_Teal'],
                               p=[.27, .22, .12, .09, .12, .08, .04, .03, .03])

    def part(self, at, along, out, r, w, size):
        """One small mechanical part threaded on a cable of radius r."""
        rng, S = self.rng, self.parts
        axes = basis(along, out)
        if LOW and rng.random() < .42:
            return
        kind = rng.choice(['collar', 'box', 'can', 'gear', 'nut', 'piston'], p=[.26, .2, .18, .1, .14, .12])
        c, d = self.colour(), self.colour()
        if kind == 'collar':
            prism(S, at, axes, size * .9, r * 1.7, r * 1.7, 8, c, w)
            for s in (-1, 1)[LOW:]:
                prism(S, at, axes, size * .22, r * 2.2, r * 2.2, 8, 'Part_Steel', w, s * size * .5)
        elif kind == 'box':
            q = at + axes[1] * r * .8
            box(S, q, axes, (size * 1.3, size * .6, size * .85), c, w)
            box(S, q + axes[1] * size * .34, axes, (size * .7, size * .16, size * .5), d, w)
            for s in () if LOW else (-1, 1):
                prism(S, q + axes[0] * s * size * .5 + axes[1] * size * .33, axes[[1, 2, 0]], size * .12, size * .09, size * .09, 6, 'Part_Steel', w)
        elif kind == 'can':
            q = at + axes[1] * (r + size * .28)
            prism(S, q, axes, size * 1.5, size * .33, size * .33, 10, c, w)
            prism(S, q, axes, size * .25, size * .37, size * .37, 10, d, w, size * .35)
            if not LOW:
                prism(S, q, axes, size * .22, size * .2, size * .14, 8, 'Part_Steel', w, size * .85)
        elif kind == 'gear':
            q, ax = at + axes[1] * r, axes[[1, 2, 0]]
            prism(S, q, ax, size * .22, size * .52, size * .52, 12, c, w)
            for j in range(0 if LOW else 9):
                a = j * 2 * np.pi / 9
                rad = np.cos(a) * ax[1] + np.sin(a) * ax[2]
                box(S, q + rad * size * .55, np.array([rad, ax[0], np.cross(rad, ax[0])]), (size * .2, size * .2, size * .16), c, w, .05)
            prism(S, q, ax, size * .34, size * .2, size * .2, 6, d, w)
        elif kind == 'nut':
            prism(S, at, axes, size * .4, r * 2.3, r * 2.3, 6, c, w)
            prism(S, at, axes, size * .25, r * 1.8, r * 1.8, 10, 'Part_Steel', w, size * .3)
        else:
            q = at + axes[1] * (r + size * .2)
            prism(S, q, axes, size * 1.4, size * .22, size * .22, 8, c, w, -size * .4)
            prism(S, q, axes, size * 1.5, size * .1, size * .1, 6, 'Part_Steel', w, size * .8)
            prism(S, q, axes, size * .3, size * .2, size * .2, 6, d, w, size * 1.6)

    def hub(self, at, axis, r, bone, width=None):
        """A joint: a stack of small discs with a ring of bolts."""
        w, ax = [(self.index[bone], 1.0)], basis(axis)
        width = width or r * 1.5
        prism(self.parts, at, ax, width, r * .72, r * .72, 14, 'Steel_Dark', w)
        for s in (-1, 1):
            prism(self.parts, at, ax, width * .16, r, r, 14, 'Part_Steel', w, s * width * .34)
            if not LOW or r > .08:
                prism(self.parts, at, ax, width * .10, r * .8, r * .62, 14, 'Cable_Dark', w, s * width * .47)
            prism(self.parts, at, ax, width * .14, r * .3, r * .3, 4 if LOW else 6, 'Part_Orange' if self.strands else self.colour(), w, s * width * .54)
            for j in range(0 if LOW else 6):
                a = j * np.pi / 3
                q = at + r * .8 * (np.cos(a) * ax[1] + np.sin(a) * ax[2])
                prism(self.parts, q, ax, width * .06, r * .09, r * .09, 6, 'Part_Brass', w, s * width * .44)

    def rod(self, a, b, r, bone, collar=True):
        """A small hydraulic piston from a to b."""
        if self.strands:
            return  # a solid inside has no loose pistons
        w, ax, l = [(self.index[bone], 1.0)], basis(np.subtract(b, a)), np.linalg.norm(np.subtract(b, a))
        a = vec(*a)
        prism(self.parts, a, ax, l * .58, r, r, 8, 'Steel_Dark', w, l * .29)
        prism(self.parts, a, ax, l * .5, r * .55, r * .55, 8, 'Part_Steel', w, l * .75)
        if collar:
            prism(self.parts, a, ax, l * .07, r * 1.25, r * 1.25, 8, self.colour(), w, l * .57)

    # ---------------------------------------------------------------- outside: separate armour plates
    def skin(self, name, bone, grid, outward, strut=None, thick=.008, bend=20, longest=.42, smallest=.04, flat=12,
             split=.62, lap=1.0, loose=.5, mat='Armor_White'):
        """Cover a smooth surface with flat sheets that lap over each other like scales.

        grid (rows, columns, 3) are points the surface passes through; outward has the same shape. The sheets adapt
        to the surface: where it curves, a new one starts after every `bend` degrees, down to `smallest` metres;
        where it is flat, neighbours merge into one, as long as they stay within `flat` degrees and `longest` metres.
        split is the chance that a sheet is cut into two triangles, loose shifts the corners so edges run at odd
        angles, and lap scales the overlap."""
        G, O = np.asarray(grid, float), np.asarray(outward, float)
        rng = np.random.default_rng(zlib.crc32(name.replace('_R', '_L').encode()))  # left and right match
        FINE = 49

        def dense(X):
            for axis in (0, 1):
                n = X.shape[axis]
                X = PchipInterpolator(np.arange(n), X, axis=axis)(np.linspace(0, n - 1, FINE))
            return X
        D, Q = dense(G), dense(O)
        N = np.cross(np.gradient(D, axis=0), np.gradient(D, axis=1))
        N *= np.sign((N * Q).sum(-1, keepdims=True) + 1e-12)
        size = np.linalg.norm(N, axis=-1, keepdims=True)
        Q = Q / np.maximum(np.linalg.norm(Q, axis=-1, keepdims=True), 1e-9)
        N = np.where(size > 1e-7, N / np.maximum(size, 1e-12), Q)

        def lines(axis):
            """Where to cut: evenly spaced in turning angle where it curves, in length where it is flat."""
            P, M = np.moveaxis(D, axis, 0), np.moveaxis(N, axis, 0)
            far = np.linalg.norm(np.diff(P, axis=0), axis=-1)
            use = far.sum(0) > .35 * far.sum(0).max()
            turn = np.degrees(np.arccos(np.clip((M[1:] * M[:-1]).sum(-1), -1, 1)))[:, use].mean(1)
            far = far[:, use].mean(1)
            cost = np.maximum(np.minimum(turn / bend, far / smallest), far / longest)
            total = np.r_[0, np.cumsum(cost)]
            n = max(1, int(np.ceil(total[-1] - .15)))
            return np.interp(np.linspace(0, total[-1], n + 1), total, np.arange(FINE))
        U, V = lines(0), lines(1)
        rows, cols = len(U) - 1, len(V) - 1
        A, B = np.meshgrid(U, V, indexing='ij')
        slide = loose * rng.uniform(-1, 1, (rows + 1, cols + 1, 2)) * .5
        if rows > 1:
            A[1:-1] += slide[1:-1, :, 0] * np.minimum(np.diff(U)[:-1], np.diff(U)[1:])[:, None]
        if cols > 1:
            B[:, 1:-1] += slide[:, 1:-1, 1] * np.minimum(np.diff(V)[:-1], np.diff(V)[1:])[None]

        def look(X, a, b):
            i, j = min(int(a), FINE - 2), min(int(b), FINE - 2)
            f, g = a - i, b - j
            return (X[i, j] * (1 - f) + X[i + 1, j] * f) * (1 - g) + (X[i, j + 1] * (1 - f) + X[i + 1, j + 1] * f) * g
        P = np.array([[look(D, A[i, j], B[i, j]) for j in range(cols + 1)] for i in range(rows + 1)])
        M = np.array([[norm(look(N, A[i, j], B[i, j])) for j in range(cols + 1)] for i in range(rows + 1)])
        w = [(self.index[bone], 1.0)]
        assert name not in self.armor, name
        S = self.armor[name] = Shape()
        done = np.zeros((rows, cols), bool)

        def fits(i, j, i1, j1):
            if i1 > rows or j1 > cols or done[i:i1, j:j1].any():
                return False
            m = M[i:i1 + 1, j:j1 + 1].reshape(-1, 3)
            p = P[i:i1 + 1, j:j1 + 1]
            return (m @ norm(m.mean(0))).min() > np.cos(np.radians(flat)) and \
                max(np.linalg.norm(p[-1, 0] - p[0, 0]), np.linalg.norm(p[0, -1] - p[0, 0])) < longest * 1.3
        lean = rng.random() < .5  # diagonals mostly run the same way within a part
        for i in range(rows):
            for j in range(cols):
                roll = rng.random(3)
                if done[i, j]:
                    continue
                i1, j1 = i + 1, j + 1
                grew = True
                while grew:
                    grew = False
                    if fits(i, j, i1 + 1, j1):
                        i1, grew = i1 + 1, True
                    elif fits(i, j, i1, j1 + 1):
                        j1, grew = j1 + 1, True
                done[i:i1, j:j1] = True
                idx = [(i, j), (i, j1), (i1, j1), (i1, j)]
                pieces = [idx]
                if roll[0] < split:
                    pieces = [[idx[0], idx[1], idx[2]], [idx[0], idx[2], idx[3]]] if (roll[1] < .8) == lean else [[idx[0], idx[1], idx[3]], [idx[1], idx[2], idx[3]]]
                for c, piece in enumerate(pieces):
                    C, out = np.array([P[q] for q in piece]), norm(np.mean([M[q] for q in piece], axis=0))
                    keep = [q for q in range(len(C)) if np.linalg.norm(C[q] - C[q - 1]) > .004]
                    if len(keep) < 3:
                        continue
                    piece, C = [piece[q] for q in keep], C[keep]
                    mid = C.mean(0)
                    reach = np.linalg.norm(C - mid, axis=1)
                    small = np.sqrt(reach.mean() * reach.min())
                    push = np.clip(.11 * small, .002, .016) * lap
                    rise = np.clip(.09 * small, .0025, .013) * lap
                    # like scales: the far end of a sheet lies over the start of the next one
                    high = np.array([rise * (.1 + .9 * (q[0] - i) / (i1 - i)) for q in piece])
                    level = rise * (.6 * (j % 2) + .5 * c)
                    C = C + np.array([norm(p - mid) for p in C]) * push + np.outer(high + level, out)
                    sheet(S, C, out, w, thick, mat)
        if strut is not None:
            a = np.asarray(strut, float)
            for q in (.35, .65):  # brackets from the inside to the back of the sheets
                b = D[int(q * FINE), int((1 - q) * FINE)]
                if .08 < np.linalg.norm(b - a) < .7:
                    self.rod(a + (b - a) * .3, a + (b - a) * .9, .017, bone)
        return S

    def shell(self, name, bone, grid, outward, outline=None, cuts=(), across=(), folds=(), thick=.045, round_=.019, gap=.007,
              rows=10, cols=12, mat='Armor_White', slots=0, planes=3, line=True, strut=None):
        """A thick, smooth, curved plate with a rounded rim: the other kind of armour, next to skin().

        grid and outward as in skin(). The surface has coordinates u (0 to 1 along the rows) and v (0 to 1 across).
        outline cuts its silhouette: (u, lowest v, highest v) at every kink. cuts are panel gaps running along the part,
        each a list of (u, v); across are gaps at a given u. planes is how many broad flats make up the curve across the
        part: they meet in soft bevels, while the plate stays smoothly curved along its length. 0 keeps it fully round.
        line engraves a thin panel line along one edge.
        folds are extra v positions for such an edge.
        slots is the number of small dark slits. Returns a Surface, for placing more details."""
        outline = outline or [(0, 0, 1), (1, 0, 1)]
        plain = outline
        if self.soft:
            planes, folds, outline = 0, (), self.rounded(outline)
            if not name.endswith('_Under'):
                grid, outward = self.inflate(grid, outward)
        surf = Surface(grid, outward, outline)
        big = surf.width(.5) > .27  # small plates do with a single fold line
        if planes:
            # uneven on purpose: one or two broad planes next to narrow ones
            wide = np.random.default_rng(zlib.crc32(name.replace('_R', '_L').encode()) + 1).permutation(np.linspace(.45, 1.7, planes))
            at = np.r_[0, np.cumsum(wide)] / wide.sum()
            at = [x for x in at if all(abs(x - f) > .06 for f in folds) or x in (0, 1)]
            edges = [x for x in np.r_[at, folds] if .06 < x < .94]
            surf.breaks = np.unique(np.round(np.r_[0, 1, [x + d for x in edges for d in ((-.035, .035) if big or not LOW else (0,))]], 4))  # two cuts make a bevel
        rng = np.random.default_rng(zlib.crc32(name.replace('_R', '_L').encode()))  # left and right match
        w = [(self.index[bone], 1.0)]
        assert name not in self.armor, name
        S = surf.shape = self.armor[name] = Shape()
        surf.w = w
        size_u = np.linalg.norm(surf(.5, .5 * sum(surf.span(.5)))[0] - surf(.45, .5 * sum(surf.span(.5)))[0]) / .05
        lines = [None] + [np.array(c, float) for c in cuts] + [None]
        stops = [0.0] + sorted(across) + [1.0]
        for u0, u1 in zip(stops, stops[1:]):
            half = (gap / 2 + round_) / size_u
            a, b = u0 + (half if u0 > 0 else 0), u1 - (half if u1 < 1 else 0)
            kinks = [k[0] for k in surf.outline] + [q[0] for c in lines[1:-1] for q in c]
            us = np.unique(np.round(np.r_[np.linspace(a, b, max(3, int(rows * (b - a)) + 2)), [k for k in kinks if a < k < b]], 5))
            if LOW:  # rows only at the kinks, and where the plate bends
                fixed = [k for k in kinks if a < k < b]
                us = np.unique(np.round(np.r_[np.linspace(a, b, 15), fixed], 5))
                path = np.array([surf.row(u, np.array([.15, .5, .85])).ravel() for u in us])
                marks = sorted({0, len(us) - 1} | {int(np.abs(us - k).argmin()) for k in fixed})
                us = us[sorted({x + k for x, y in zip(marks, marks[1:]) for k in keep_points(path[x:y + 1], (.016 if name.endswith('_Under') else .009) if self.soft else .014)})]
            for lo, hi in zip(lines, lines[1:]):
                P = []
                for u in us:
                    v0, v1 = surf.span(u)
                    h = (gap / 2 + round_) / surf.width(u)
                    if lo is not None:
                        v0 = max(v0, np.interp(u, lo[:, 0], lo[:, 1]) + h)
                    if hi is not None:
                        v1 = min(v1, np.interp(u, hi[:, 0], hi[:, 1]) - h)
                    v1 = max(v0, v1)
                    P.append(surf.row(u, np.clip(surf.breaks if planes else np.unique(np.r_[np.linspace(0, 1, (int(np.clip(surf.width(.5) / .042, 4, 10)) if LOW and self.soft else min(cols, 10) if LOW else cols) + 1), folds]), v0, v1)))
                first = len(S.F)
                self._plate(S, np.array(P), surf.facing, w, thick, round_, mat)
                S.skin = getattr(S, 'skin', []) + [(first, len(S.F))]
                if self.cages is not None:
                    self.cages.append(self._cage(name, surf, plain, a, b, lo, hi, gap / 2 + round_ * .4, dict(bone=self.index[bone], thick=thick, bevel=round_ * .55, mat=mat)))
        surf.cuts, surf.across = lines[1:-1], across
        if line and surf.width(.5) > .15:
            surf.panel_line(rng, across=surf.width(.5) > .26)
        self.pending.append((surf, slots, rng))
        if strut is not None:
            a = np.asarray(strut, float)
            for u, v in ((.35, .4), (.65, .6)):
                b, n = surf(u, v)
                b = b - n * thick
                if .08 < np.linalg.norm(b - a) < .7:
                    self.rod(a + (b - a) * .3, b, .02, bone)
        return surf

    @staticmethod
    def _cage(name, surf, outline, a, b, lo, hi, room, rest):
        """The front of a shell as a small grid of quads: rows at the corners of the outline, columns at the folds."""
        o = np.array(outline, float)
        span = lambda u: (np.interp(u, o[:, 0], o[:, 1]), np.interp(u, o[:, 0], o[:, 2]))
        far = np.r_[0, np.cumsum([np.linalg.norm(surf.point(x, .5) - surf.point(y, .5)) for x, y in zip(np.linspace(a, b, 9), np.linspace(a, b, 9)[1:])])][-1]
        n = int(np.clip(round(far / .075), 3, 9))
        us = list(np.linspace(a, b, n + 1))
        for k in o[:, 0]:  # pull the nearest row onto every corner
            i = int(np.abs(np.array(us) - k).argmin())
            if 0 < i < n:
                us[i] = k
        folds = []
        if surf.breaks is not None:
            x = np.array(surf.breaks)
            folds = [x[i] if i + 1 >= len(x) or x[i + 1] - x[i] > .08 else (x[i] + x[i + 1]) / 2 for i in range(1, len(x) - 1) if x[i] - x[i - 1] > .08]
        cols = [0.0]
        for f in [*folds, 1.0]:
            m = max(1, int(round((f - cols[-1]) * surf.width(.5) / .075)))
            cols += list(np.linspace(cols[-1], f, m + 1)[1:])
        while len(cols) < 4:
            cols = sorted(cols + [(cols[0] + cols[1]) / 2])
        P = []
        for u in us:
            v0, v1 = span(u)
            h = room / surf.width(u)
            v0 = v0 if lo is None else max(v0, np.interp(u, lo[:, 0], lo[:, 1]) + h)
            v1 = v1 if hi is None else min(v1, np.interp(u, hi[:, 0], hi[:, 1]) - h)
            if v1 - v0 < .10:
                v0, v1 = (v0 + v1) / 2 - .05, (v0 + v1) / 2 + .05
            P.append(surf.row(u, np.clip(cols, v0, v1) if folds else np.linspace(v0, v1, len(cols))))
        P = np.array(P)
        for row, u in zip(P, us):  # columns that the outline cuts off share the rest of the width
            if folds:
                v0, v1 = max(span(u)[0], 0), min(span(u)[1], 1)
                c = np.clip(cols, v0, max(v1, v0 + .05))
                for i in range(1, len(c)):
                    c[i] = max(c[i], c[i - 1] + .012)
                row[:] = surf.row(u, np.minimum(c, 1))
        kinks = [int(np.abs(np.array(us) - k).argmin()) for k in o[1:-1, 0]]
        return dict(name=name, P=P, facing=surf.facing, folds=[i for i, c in enumerate(cols) if any(abs(c - f) < 1e-6 for f in folds)], kinks=kinks, **rest)

    @staticmethod
    def rounded(outline):
        """The same silhouette with its corners rounded off, as few points as that takes."""
        o = np.array(outline, float)
        u = np.linspace(0, 1, 81)
        P = np.stack([np.interp(u, o[:, 0], o[:, k]) for k in (1, 2)], 1)
        far = np.vstack([np.repeat(P[:1], 12, 0), P, np.repeat(P[-1:], 12, 0)])
        g = np.exp(-.5 * (np.arange(-12, 13) / 4.5) ** 2)
        P = np.stack([np.convolve(far[:, k], g / g.sum(), 'valid') for k in (0, 1)], 1)
        end = np.minimum(u, 1 - u)
        nip = .13 * np.sqrt(np.clip(1 - end / .09, 0, 1)) * (P[:, 1] - P[:, 0])  # round the two ends as well
        P = P + np.c_[nip, -nip]
        return [(u[i], *P[i]) for i in keep_points(np.c_[u * 0, P], .004)]

    def inflate(self, grid, outward):
        """Blow a surface up a little, like a muscle: highest in the middle, rolling over towards all its edges."""
        s = Surface(grid, outward, [(0, 0, 1), (1, 0, 1)])
        size = min(s.width(.5), sum(np.linalg.norm(s.point(b, .5) - s.point(b - .1, .5)) for b in np.linspace(.1, 1, 10)))
        size = min(size, .32)
        G, O = [], []
        for u in np.linspace(0, 1, 9):
            row = [s(u, v) for v in np.linspace(0, 1, 9)]
            up = [self.soft * size * ((1 - (2 * u - 1) ** 2) * .6 + (1 - (2 * v - 1) ** 2) * .4 - .32) for v in np.linspace(0, 1, 9)]
            G.append([p + n * h for (p, n), h in zip(row, up)])
            O.append([n for _, n in row])
        return G, O

    def layers(self, name, bone, grid, outward, plates=(2, 2), outline=None, lap=.14, lift=.046, thick=.040, slots=0, rows=6, planes=3, under=True,
               strut=None, folds=(), mat='Armor_White', **kw):
        """Cover a surface with several separate shells that sit over each other, each its own mesh.

        plates is (along, across). Along the part every plate rises towards its end and lies over the start of the
        next; across it, every second strip sits one layer higher, and the
        strips underneath are a shade darker.
        under puts one blue-black plate below all of them, which shows around their edges. lap is the overlap, lift the height of one layer.
        Returns the Surfaces, row by row."""
        whole = Surface(grid, outward, outline or [(0, 0, 1), (1, 0, 1)])
        rng = np.random.default_rng(zlib.crc32(name.replace('_R', '_L').encode()) + 5)
        nu, nv = plates
        split = lambda n: np.r_[0, np.cumsum(w := rng.permutation(np.linspace(.8, 1.25, n)))] / w.sum()
        U, V, out = split(nu), split(nv), []
        corner = lambda: rng.uniform(.10, .26)
        for i in range(nu):
            for j in range(nv):
                u0, u1 = U[i], min(1, U[i + 1] + (lap / nu if i < nu - 1 else 0))
                v0, v1 = max(0, V[j] - (lap / nv / 2 if j else 0)), min(1, V[j + 1] + (lap / nv / 2 if j < nv - 1 else 0))
                high = j % 2 if nv < 3 else 1 - abs(j - (nv - 1) / 2) / ((nv - 1) / 2)  # with three or more, the middle is on top
                G, O = [], []
                for a in np.linspace(0, 1, 7):
                    u = u0 + (u1 - u0) * a
                    lo, hi = whole.span(u)
                    P = [whole(u, lo + (hi - lo) * (v0 + (v1 - v0) * b)) for b in np.linspace(0, 1, 9)]
                    G.append([p + n * lift * (high + (a if nu > 1 else 0)) for p, n in P])
                    O.append([n for _, n in P])
                # each plate gets its own cut corners, and a step in one of its long sides
                a, b, c, d, e = corner(), corner(), corner(), corner(), rng.uniform(.08, .15)
                step, k = rng.uniform(.10, .19), rng.uniform(.40, .62)
                shape = [(0, a, 1 - b), (e, 0, 1), (k, 0, 1), (k + .09, step, 1), (.88, step * 1.1, 1), (1, min(.45, step + c), 1 - d)]
                if rng.random() < .5:
                    shape = [(u, 1 - hi, 1 - lo) for u, lo, hi in shape]
                k = i * nv + j
                out.append(self.shell('%s_%d' % (name, k + 1), bone, G, O, outline=shape, mat='Armor_Shade' if mat == 'Armor_White' and nv > 1 and high < .5 else mat, thick=thick, rows=rows, planes=planes, round_=kw.get('round_', min(.019, thick * .45)),
                                      slots=slots // (nu * nv) + (k < slots % (nu * nv)), strut=strut if k in (0, nu * nv - 1) else None, **{q: x for q, x in kw.items() if q != 'round_'}))
        if under:
            G, O = [], []
            for u in np.linspace(0, 1, 9):
                lo, hi = whole.span(u)
                P = [whole(u, lo + (hi - lo) * b) for b in np.linspace(0, 1, 11)]
                G.append([p - n * (.026 if self.soft else .012) for p, n in P])
                O.append([n for _, n in P])
            self.shell(name + '_Under', bone, G, O, outline=[(0, .16, .84), (.10, .02, .98), (.90, 0, 1), (1, .16, .84)], thick=.022, round_=.010,
                       rows=8, planes=4, line=False, mat='Armor_Navy')
        return out

    def repose(self, world):
        """Move the finished model into a new rest pose: one 4x4 world matrix per bone."""
        self.scatter()
        old = []
        for b in self.bones:
            q = np.eye(4)
            q[:3, :3], q[:3, 3] = b['rot'], b['at']
            old.append(q)
        M = np.array([w @ np.linalg.inv(q) for w, q in zip(world, old)])
        self.strands = [(np.array([sum(M[b] * x for b, x in w)[:3] @ np.r_[p, 1] for p, w in zip(Q, W)]), R, mat, W, core) for Q, R, mat, W, core in self.strands]
        for S in {id(x): x for x in self.shapes().values() if x.V}.values():
            V = np.c_[np.array(S.V), np.ones(len(S.V))]
            first = np.array([w[0][0] for w in S.W])
            second = np.array([w[-1][0] for w in S.W])
            share = np.array([w[-1][1] if len(w) > 1 else 0.0 for w in S.W])[:, None, None]
            T = M[first] * (1 - share) + M[second] * share
            S.V = list(np.einsum('nij,nj->ni', T, V)[:, :3])
            corner = np.concatenate([np.asarray(f) for f in S.F])
            N = np.einsum('nij,nj->ni', T[corner][:, :3, :3], np.array(S.N))
            S.N = list(N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None])
        for c in self.cages or ():
            q = M[c['bone']]
            c['P'], c['facing'] = c['P'] @ q[:3, :3].T + q[:3, 3], q[:3, :3] @ c['facing']
        for b, w, m in zip(self.bones, world, M):
            b['to'] = m[:3, :3] @ b['to'] + m[:3, 3]
            b['at'], b['rot'] = w[:3, 3].copy(), w[:3, :3].copy()

    def scatter(self):
        """Sprinkle the slits, clear of gaps, edges, fixed details and each other."""
        for surf, slots, rng in self.pending:
            for _ in range(slots):
                for _ in range(25):
                    u, v = rng.uniform(.08, .92), rng.uniform(.06, .94)
                    p = surf.point(u, v)
                    if surf.clear(u, v, .05) and all(np.linalg.norm(p - q) > d + .05 for q, d in surf.taken):
                        ang, l = rng.choice([25, 25, -65, 90]) + rng.uniform(-6, 6), rng.uniform(.035, .08)
                        if rng.random() < .55:
                            if not surf.vent(u, v, l * 1.15, .024, ang, self.accent if rng.random() < .5 else 'Steel_Dark', limit=.004):
                                surf.taken.pop()
                                continue  # too curved here, try another place
                        else:
                            surf.slit(u, v, l, .011, ang)
                        break
            for _ in range(int(self.dots * min(1.5, surf.width(.5) / .25) + .5)):
                for _ in range(12):
                    u, v, d = rng.uniform(.06, .94), rng.uniform(.06, .94), rng.uniform(.0045, .0085)
                    p = surf.point(u, v)
                    if surf.clear(u, v, .025) and all(np.linalg.norm(p - q) > x + .025 for q, x in surf.taken):
                        surf.draw(u, v, [[(d * np.cos(a), d * np.sin(a)) for a in np.arange(6) * np.pi / 3]])
                        surf.taken.append((p, d))
                        break
        self.pending = []

    def _plate(self, S, P, facing, w, thick, b, mat):
        """One closed panel from a grid of surface points; points may coincide where the outline cuts them off."""
        keys, V, ids = {}, [], np.zeros(P.shape[:2], int)
        for i in range(P.shape[0]):
            for j in range(P.shape[1]):
                k = tuple(np.round(P[i, j], 4))
                if k not in keys:
                    keys[k] = len(V)
                    V.append(P[i, j])
                ids[i, j] = keys[k]
        V, F = np.array(V), []
        for i in range(P.shape[0] - 1):
            for j in range(P.shape[1] - 1):
                q = [ids[i, j], ids[i, j + 1], ids[i + 1, j + 1], ids[i + 1, j]]
                q = [x for n, x in enumerate(q) if x != q[n - 1]]
                if len(set(q)) == len(q) >= 3:
                    F.append(q)
        if not F:
            return
        area = np.array([sum(np.cross(V[f[i]] - V[f[0]], V[f[i + 1]] - V[f[0]]) for i in range(1, len(f) - 1)) for f in F])
        if np.dot(area.sum(0), facing) < 0:
            F, area = [f[::-1] for f in F], -area
        unit = area / np.maximum(np.linalg.norm(area, axis=1), 1e-12)[:, None]
        around = [[] for _ in V]
        for n, f in enumerate(F):
            for x in f:
                around[x].append(n)
        mean = np.array([norm(area[a].sum(0)) if a else np.zeros(3) for a in around])
        edges = {(x, y) for f in F for x, y in zip(f, f[1:] + f[:1])}
        rim = [(x, y) for x, y in edges if (y, x) not in edges]
        # the outer face: smooth, except where it folds by more than 30 degrees
        base = len(S.V)

        def put(points):
            start = len(S.V)
            S.V.extend(points)
            S.W.extend([w] * len(points))
            return start

        def face(f, normals, m):
            S.F.append([int(x) for x in f])
            S.N.extend(normals)
            ax = int(np.argmax(np.abs(np.mean(normals, axis=0))))
            u, v = [(2, 1), (0, 2), (0, 1)][ax]
            S.UV.extend((S.V[x][u], S.V[x][v]) for x in f)
            S.M.append(m)
        put(V)
        for n, f in enumerate(F):
            face([base + x for x in f], [norm(sum(area[k] for k in around[x] if unit[k] @ unit[n] > (.5 if self.soft else .87))) for x in f], mat)
        # the rim: rounded, then a wall down to the back
        out = {}
        for x, y in rim:
            d = norm(np.cross(V[y] - V[x], mean[x] + mean[y]))
            out.setdefault(x, []).append(d)
            out.setdefault(y, []).append(d)
        on = list(out)
        slot = {x: k for k, x in enumerate(on)}
        n = mean[on]
        d = np.array([norm(sum(out[x])) / max(.5, norm(sum(out[x])) @ out[x][0]) for x in on])
        turns = np.radians([0, 90] if LOW and b < .012 else [0, 45, 90] if LOW else [0, 22, 45, 68, 90])
        last = len(turns) - 1
        rings, dirs = [], []
        for t in turns:
            rings.append(put(V[on] + d * b * np.sin(t) - n * b * (1 - np.cos(t))))
            dirs.append(np.array([norm(p) for p in n * np.cos(t) + d * np.sin(t)]))
        wall = put(V[on] + d * b - n * thick)
        back = put(V - mean * thick)
        for x, y in rim:
            p, q = slot[x], slot[y]
            for k in range(last):
                face([rings[k] + q, rings[k] + p, rings[k + 1] + p, rings[k + 1] + q], [dirs[k][q], dirs[k][p], dirs[k + 1][p], dirs[k + 1][q]], mat)
            e = norm(d[p] + d[q])
            face([rings[last] + q, rings[last] + p, wall + p, wall + q], [e] * 4, mat)
            if not LOW:
                face([wall + q, wall + p, back + x, back + y], [-mean[x]] * 4, 'Steel_Dark')
        under = (lambda x: wall + slot[x] if x in slot else back + x) if LOW else (lambda x: back + x)
        if LOW and self.soft:  # the back is hardly seen: half the columns will do
            j = sorted({0, *range(0, P.shape[1] - 1, 2), P.shape[1] - 1})
            back_faces = []
            for i in range(P.shape[0] - 1):
                for a, c in zip(j, j[1:]):
                    q = [ids[i, a], ids[i, c], ids[i + 1, c], ids[i + 1, a]]
                    q = [x for k, x in enumerate(q) if x != q[k - 1]]
                    if len(set(q)) == len(q) >= 3:
                        d = sum(np.cross(V[q[k]] - V[q[0]], V[q[k + 1]] - V[q[0]]) for k in range(1, len(q) - 1))
                        back_faces.append(q if d @ sum(mean[x] for x in q) > 0 else q[::-1])
            F = back_faces
        for f in F:
            face([under(x) for x in f[::-1]], [-mean[x] for x in f[::-1]], 'Steel_Dark')

    def port(self, surf, u, v, radius, mat='Armor_White'):
        """A round socket on a shell: a raised ring with a dark centre."""
        p, n = surf(u, v)
        surf.taken.append((p, radius * 1.2))
        ax = basis(n)
        prism(surf.shape, p, ax, .05, radius * 1.12, radius, 24, mat, surf.w)
        prism(surf.shape, p, ax, .056, radius * .80, radius * .80, 24, 'Mark_Black', surf.w)
        prism(surf.shape, p, ax, .072, radius * .52, radius * .46, 16, 'Steel_Dark', surf.w)
        prism(surf.shape, p, ax, .080, radius * .20, radius * .20, 6, 'Part_Steel', surf.w)

    def slab(self, name, bone, base, end, width_dir, profile, thick, bevel=.014, mat='Armor_White', slots=0, stripe=None):
        """A long flat fin. profile lists (position 0 to 1, front, back) in metres either side of the line base to end."""
        b, L = np.asarray(base, float), np.subtract(end, base)
        x = norm(L)
        e = norm(np.asarray(width_dir, float) - x * np.dot(width_dir, x))
        z = np.cross(x, e)
        ring = [(t, f) for t, f, _ in profile] + [(t, -k) for t, _, k in profile[::-1]]
        C = np.array([b + L * t + e * y for t, y in ring])
        mid = C.mean(0)
        inner = C + np.array([norm(mid - c) for c in C]) * bevel * 1.3
        h, k = thick / 2, len(C)
        V = np.vstack([inner + z * h, C + z * (h - bevel), C - z * (h - bevel), inner - z * h])
        F = [list(range(k)), list(range(3 * k, 4 * k))[::-1]]
        for a in range(3):
            F += [[a * k + i, (a + 1) * k + i, (a + 1) * k + (i + 1) % k, a * k + (i + 1) % k] for i in range(k)]
        vol = sum(np.dot(V[f[0]] - mid, np.cross(V[f[i]] - mid, V[f[i + 1]] - mid)) for f in F for i in range(1, len(f) - 1))
        if vol < 0:
            F = [f[::-1] for f in F]
        w = [(self.index[bone], 1.0)]
        assert name not in self.armor, name
        S = self.armor[name] = Shape()
        S.flat(V, F, mat, w)
        rng = np.random.default_rng(zlib.crc32(name.replace('_R', '_L').encode()))
        ts = [p[0] for p in profile]
        for side in (1, -1):
            for i in range(slots):
                t = rng.uniform(.18, .92)
                lo, hi = -np.interp(t, ts, [p[2] for p in profile]), np.interp(t, ts, [p[1] for p in profile])
                y = lo + (hi - lo) * rng.uniform(.25, .75)
                l, a = rng.uniform(.03, .07), np.radians(rng.choice([20, -60]))
                q = b + L * t + e * y + z * side * (h + .0015)
                p1, p2 = x * np.cos(a) + e * np.sin(a), e * np.cos(a) - x * np.sin(a)
                S.flat([q - p1 * l / 2 - p2 * .006, q + p1 * l / 2 - p2 * .006, q + p1 * l * .35 + p2 * .006, q - p1 * l * .65 + p2 * .006],
                       [[0, 1, 2, 3] if side * np.dot(np.cross(p1, p2), z) > 0 else [3, 2, 1, 0]], 'Mark_Black', w)
            if stripe:
                y0, y1 = (np.interp(stripe, ts, [p[1] for p in profile]) * .8, -np.interp(stripe, ts, [p[2] for p in profile]) * .8)
                q = b + L * stripe + z * side * (h + .0015)
                S.flat([q + e * y0 - x * .008, q + e * y0 + x * .008, q + e * y1 + x * .008, q + e * y1 - x * .008],
                       [[0, 1, 2, 3] if side * np.dot(np.cross(x, -e), z) > 0 else [3, 2, 1, 0]], 'Accent_Orange', w)

    def hose(self, a, bone_a, b, bone_b, sag, r, out=(0, 0, 0), mat='Cable_Black', ribs=0):
        """A heavy hose that hangs between two bones. ribs is the number of rings on a corrugated one."""
        t = np.linspace(0, 1, 2 * ribs + 1 if ribs else 13 if LOW else 26)
        k = (4 * t * (1 - t))[:, None]
        P = np.outer(1 - t, a) + np.outer(t, b) + k * (vec(0, -sag, 0) + np.asarray(out, float))
        i, j, x = self.index[bone_a], self.index[bone_b], t * t * (3 - 2 * t)
        self.cables.tube(P, r * np.where(np.arange(len(t)) % 2, 1.14, .84) if ribs else r, mat, [[(i, 1.0)] if q < .02 or i == j else [(j, 1.0)] if q > .98 else [(i, 1 - q), (j, q)] for q in x], 6 if LOW else 8)
        for p, c, bone in ((P[0], P[1], i), (P[-1], P[-2], j)):
            ax = basis(c - p)
            prism(self.parts, p, ax, r * 2.6, r * 1.5, r * 1.35, 12, 'Steel_Dark', [(bone, 1.0)])
            prism(self.parts, p, ax, r * .5, r * 1.65, r * 1.65, 12, 'Accent_Orange', [(bone, 1.0)], r * .6)

    def wrap(self, name, bone, on, xs, rs, start, stop, twist=0, ridge=(), tip=None, notch=None, style='skin', **kw):
        """Sheets around a limb. xs run along the bone (0 to 1), rs are radii in metres (or (out, side) pairs),
        and start to stop are degrees around it, where 0 is out and 90 is sideways. twist turns row after row.
        ridge lists hard folds as (angle, height, reach in degrees), with height relative to the radius.
        tip and notch, as (angle, amount), pull the far and the near end out to a point along the bone."""
        G, O = [], []
        for i, (x, r) in enumerate(zip(xs, rs)):
            ro, rs_ = r if isinstance(r, tuple) else (r, r)
            t = np.radians(np.linspace(start, stop, 25) + twist * (i - (len(xs) - 1) / 2))
            deg = np.linspace(start, stop, 25)
            grow = 1 + sum(h * np.maximum(0, 1 - np.abs(deg - a0) / wide) for a0, h, wide in ridge) if ridge else np.ones(25)
            xx = np.full(25, float(x))
            for end, point, sign in ((len(xs) - 1, tip, 1), (0, notch, -1)):
                if point and i == end:
                    xx += sign * point[1] * np.maximum(0, 1 - np.abs(deg - point[0]) / (.6 * abs(stop - start)))
            G.append([on.p((v, ro * g * np.cos(a), rs_ * g * np.sin(a)))[0] for v, g, a in zip(xx, grow, t)])
            O.append([on.n(0, np.cos(a), np.sin(a)) for a in t])
        if style == 'shell':
            kw.setdefault('folds', [(a0 - start) / (stop - start) for a0, _, _ in ridge])
        return getattr(self, style)(name, bone, G, O, **kw)

    def leaf(self, name, bone, points, facing, width, fold=.45, style='skin', **kw):
        """Sheets over a strip along a spine of points; width is the half width at each point, 0 makes a tip.
        fold is how far the sides bend back."""
        P, n = np.asarray(points, float), len(points)
        facing = np.asarray(facing, float)
        face = facing if facing.ndim == 2 else np.repeat(facing[None], n, 0)
        T = np.gradient(P, axis=0)
        G, O = [], []
        for i in range(n):
            t = norm(T[i])
            f = norm(norm(face[i]) - t * norm(face[i]).dot(t))
            side = np.cross(t, f) * (-1 if is_right(name) else 1)
            wd = width[i] * self.grow
            row = np.linspace(-1, 1, 13)
            G.append([P[i] + side * x * wd - f * wd * fold * abs(x) ** 1.9 for x in row])
            O.append([norm(f + side * x * fold * 1.6) for x in row])
        return getattr(self, style)(name, bone, G, O, **kw)

    def spike(self, name, bone, points, width_dir, width, thick):
        """A tall point folded from a few long triangles that lap over each other, from the first point to the last."""
        b, tip = np.asarray(points[0], float), np.asarray(points[-1], float)
        wide, deep = max(width) * 1.15 * self.grow, max(thick) * 1.7 * self.grow
        d = tip - b
        e = norm(np.asarray(width_dir, float) - norm(d) * np.dot(width_dir, norm(d)))
        n = np.cross(norm(d), e)
        if n[0] * (1 if b[0] >= 0 else -1) < 0:  # the ridge faces away from the body
            n = -n
        w = [(self.index[bone], 1.0)]
        assert name not in self.armor, name
        S = self.armor[name] = Shape()
        t = min(.008, wide * .10)
        A, B = b + d * .22 + e * wide, b + d * .10 - e * wide * .85
        ridge = b + d * .13 + n * deep
        sheet(S, [A, ridge - e * wide * .1, tip], n + e * .6, w, t)
        sheet(S, [ridge + e * wide * .16 + n * t * 1.4, B, b + d * .93 - e * wide * .05], n - e * .6, w, t)
        sheet(S, [A - n * deep * .3, B - n * deep * .3, b + d * .86], -n, w, t)
        sheet(S, [b + d * .02 + e * wide * .75 + n * deep * .55, b - d * .04 - e * wide * .5 + n * deep * .6, B + d * .16 + n * deep * .9,
                  b + d * .52 + e * wide * .28 + n * (deep * .75 + t * 2)], n, w, t)

    def blade(self, name, bone, points, width_dir, width, thick, mat='Armor_White'):
        """A solid folded spike with a sharp ridge on both faces. The last point is the tip."""
        P, n = np.asarray(points, float), len(points)
        width, thick = np.asarray(width, float) * self.grow, np.asarray(thick, float) * self.grow
        T = np.gradient(P, axis=0)
        V, F = [], []
        for i in range(n - 1):
            t = norm(T[i])
            d = norm(np.asarray(width_dir, float) - t * np.dot(width_dir, t))
            e = np.cross(t, d)
            V += [P[i] + d * width[i], P[i] + e * thick[i] + d * width[i] * .15, P[i] - d * width[i] * .8, P[i] - e * thick[i] + d * width[i] * .15]
        V.append(P[-1])
        tip = len(V) - 1
        for i in range(n - 2):
            for j in range(4):
                a, b = i * 4 + j, i * 4 + (j + 1) % 4
                F += [[a, b, b + 4], [a, b + 4, a + 4]] if (i + j) % 2 else [[a, b, a + 4], [b, b + 4, a + 4]]
        k = (n - 2) * 4
        F += [[k + j, k + (j + 1) % 4, tip] for j in range(4)] + [[3, 2, 1, 0]]
        V = np.array(V)
        vol = sum(np.dot(V[f[0]], np.cross(V[f[i]], V[f[i + 1]])) for f in F for i in range(1, len(f) - 1))
        if vol < 0:
            F = [f[::-1] for f in F]
        assert name not in self.armor, name
        self.armor[name] = S = Shape()
        S.flat(V, F, mat, [(self.index[bone], 1.0)])

    # ---------------------------------------------------------------- export
    def shapes(self):
        """All meshes by name, inside first."""
        out = {'Inner_Cables': self.cables, 'Inner_Parts': self.parts}
        out.update(self.extra)
        out.update({'Armor_' + k: v for k, v in self.armor.items()})
        return out

    def export(self, path, clips):
        import fbx_writer
        self.scatter()
        cm = 100.0
        bones = []
        for b in self.bones:
            if b['parent'] < 0:
                pre, t = b['rot'], b['at']
            else:
                q = self.bones[b['parent']]
                pre, t = q['rot'].T @ b['rot'], q['rot'].T @ (b['at'] - q['at'])
            bones.append(dict(name=b['name'], parent=b['parent'], t=t * cm, pre=pre))
        meshes = []
        for name, s in self.shapes().items():
            s.compact()
            w = {}
            for i, pairs in enumerate(s.W):
                for bone, x in pairs:
                    w.setdefault(bone, ([], []))
                    w[bone][0].append(i)
                    w[bone][1].append(x)
            meshes.append(fbx_writer.Mesh(name, np.array(s.V) * cm, s.F, s.N, s.UV, s.M, w))
        for c in clips:
            c['pos'] = {k: v * cm for k, v in c['pos'].items()}
        used = {m for s in self.shapes().values() for m in s.M}
        fbx_writer.write(path, bones, meshes, {k: v for k, v in MATERIALS.items() if k in used}, clips)
        tris = sum(len(f) - 2 for s in self.shapes().values() for f in s.F)
        print('%s: %d meshes (%d armour), %d bones, %d triangles' % (path, len(meshes), len(self.armor), len(bones), tris))
