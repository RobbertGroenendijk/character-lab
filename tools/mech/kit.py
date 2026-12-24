"""Building blocks for the mechanical characters: cable bundles, small parts and armour of flat, overlapping sheets.

Work in metres, Y up, +Z forward, with the character's left at +X. A Mech collects everything and exports it.
Every armour piece becomes its own mesh, bound to one bone, so it can be moved, swapped or removed on its own.
Inside a piece the sheets are loose parts too: flat polygons that lap over each other and only read as round together.
"""
import zlib
import numpy as np
from scipy.interpolate import PchipInterpolator

norm = lambda v: np.asarray(v, float) / max(np.linalg.norm(v), 1e-12)
vec = lambda *a: np.array(a, float)

MATERIALS = {
    # armour
    'Armor_White': dict(color=(.68, .69, .70), shininess=36, specular=.35),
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
    'Glow': dict(color=(.02, .25, .10), shininess=10, specular=.1, emissive=(.06, 1.0, .32)),
}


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


class Mech:
    def __init__(self, name, seed=1):
        self.name, self.rng = name, np.random.default_rng(seed)
        self.bones, self.index = [], {}
        self.cables, self.parts, self.armor = Shape(), Shape(), {}
        self.extra = {}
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
    def bundle(self, points, radii, bones, strands, thick=(.012, .026), parts=0, step=.05, loose=.12, twist=2.0, size=(.03, .07)):
        """A muscle of entwined cables through `points`. bones[i] drives the stretch from points[i] to points[i + 1];
        around each joint the cables blend between the two bones."""
        rng, P = self.rng, np.asarray(points, float)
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

        # one thick core, so no light shows through the middle
        self.cables.tube(C, R * .5, 'Cable_Black', W, 7)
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
            if rng.random() < .16 and r > thick[0] * 1.2:  # ribbed hose
                m = (i1 - i0) * 3
                g = np.linspace(i0, i1 - 1, m)
                QQ = np.stack([np.interp(g, np.arange(n), Q[:, c]) for c in range(3)], 1)
                rad = r * np.where(np.arange(m) % 2, 1.25, .92)
                self.cables.tube(QQ, rad, mat, [W[int(round(v))] for v in g], 6)
            else:
                self.cables.tube(Q[i0:i1], r, mat, W[i0:i1], 6 if r > .02 else 5)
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
        return self.rng.choice(['Part_Steel', 'Part_Brass', 'Part_Orange', 'Part_Yellow', 'Part_Red', 'Part_Blue', 'Part_Teal', 'Cable_Light'],
                               p=[.30, .15, .13, .10, .08, .08, .08, .08])

    def part(self, at, along, out, r, w, size):
        """One small mechanical part threaded on a cable of radius r."""
        rng, S = self.rng, self.parts
        axes = basis(along, out)
        kind = rng.choice(['collar', 'box', 'can', 'gear', 'nut', 'piston'], p=[.26, .2, .18, .1, .14, .12])
        c, d = self.colour(), self.colour()
        if kind == 'collar':
            prism(S, at, axes, size * .9, r * 1.7, r * 1.7, 8, c, w)
            for s in (-1, 1):
                prism(S, at, axes, size * .22, r * 2.2, r * 2.2, 8, 'Part_Steel', w, s * size * .5)
        elif kind == 'box':
            q = at + axes[1] * r * .8
            box(S, q, axes, (size * 1.3, size * .6, size * .85), c, w)
            box(S, q + axes[1] * size * .34, axes, (size * .7, size * .16, size * .5), d, w)
            for s in (-1, 1):
                prism(S, q + axes[0] * s * size * .5 + axes[1] * size * .33, axes[[1, 2, 0]], size * .12, size * .09, size * .09, 6, 'Part_Steel', w)
        elif kind == 'can':
            q = at + axes[1] * (r + size * .28)
            prism(S, q, axes, size * 1.5, size * .33, size * .33, 10, c, w)
            prism(S, q, axes, size * .25, size * .37, size * .37, 10, d, w, size * .35)
            prism(S, q, axes, size * .22, size * .2, size * .14, 8, 'Part_Steel', w, size * .85)
        elif kind == 'gear':
            q, ax = at + axes[1] * r, axes[[1, 2, 0]]
            prism(S, q, ax, size * .22, size * .52, size * .52, 12, c, w)
            for j in range(9):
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
            prism(self.parts, at, ax, width * .10, r * .8, r * .62, 14, 'Cable_Dark', w, s * width * .47)
            prism(self.parts, at, ax, width * .14, r * .3, r * .3, 6, self.colour(), w, s * width * .54)
            for j in range(6):
                a = j * np.pi / 3
                q = at + r * .8 * (np.cos(a) * ax[1] + np.sin(a) * ax[2])
                prism(self.parts, q, ax, width * .06, r * .09, r * .09, 6, 'Part_Brass', w, s * width * .44)

    def rod(self, a, b, r, bone, collar=True):
        """A small hydraulic piston from a to b."""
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

    def wrap(self, name, bone, on, xs, rs, start, stop, twist=0, ridge=(), tip=None, notch=None, **kw):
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
        return self.skin(name, bone, G, O, **kw)

    def leaf(self, name, bone, points, facing, width, fold=.45, **kw):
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
            side = np.cross(t, f) * (-1 if '_R' in name else 1)
            wd = width[i] * self.grow
            row = np.linspace(-1, 1, 13)
            G.append([P[i] + side * x * wd - f * wd * fold * abs(x) ** 1.9 for x in row])
            O.append([norm(f + side * x * fold * 1.6) for x in row])
        return self.skin(name, bone, G, O, **kw)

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
