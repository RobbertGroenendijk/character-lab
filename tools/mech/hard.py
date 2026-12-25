"""Hard-surface kit: thick armour plates with chamfered edges, facets, seams and recessed windows, plus machine parts.

Metres, Y up, +Z forward, the character's left at +X. Plates are drawn as polygons on a Chart (a smooth body volume).
Every plate is flattened a little, bevelled and unwrapped on its own; tools/mech/paint.py bakes the texture from that.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator

norm = lambda v: np.asarray(v, float) / max(np.linalg.norm(v), 1e-12)
vec = lambda *a: np.array(a, float)
unit = lambda A: A / np.maximum(np.linalg.norm(A, axis=-1, keepdims=True), 1e-12)


# ================================================================ body volumes
class Chart:
    """A volume made of slices along an axis. Row: (t, side centre, front centre, outer, inner, front, back, n).

    axis 'y': slices lie flat, front is +Z. axis 'z': front is up (feet). axis 'x': front is up, side is +Z (crest)."""

    def __init__(self, rows, axis='y', scale=1.0, about=(0, 0, 0), move=(0, 0, 0), turn=None):
        self.turn = np.eye(3) if turn is None else np.asarray(turn, float)  # columns: side, up, front
        self.scale, self.off = scale, vec(*about) * (1 - scale) + vec(*move)  # drawn in place, then scaled and moved
        R = np.array(sorted(rows), float)
        self.lo, self.hi, self.axis = R[0, 0], R[-1, 0], axis
        self.f = PchipInterpolator(R[:, 0], R[:, 1:], axis=0)

    @classmethod
    def along(cls, a, b, rows, front=(0, 0, 1)):
        """Slices across the line from b (t = 0) up to a (t = its length). +side is the character's left for a limb that hangs down."""
        up = norm(np.subtract(a, b))
        f = norm(np.asarray(front, float) - up * np.dot(front, up))
        return cls(rows, 'y', move=b, turn=np.stack([np.cross(up, f), up, f], 1))

    def row(self, t):
        return self.f(np.clip(t, self.lo, self.hi))

    def at(self, A, T, grow=0.0):
        A, T = np.asarray(A, float), np.asarray(T, float)
        r = self.row(T)
        cs, cf, ro, ri, rf, rb, n = (r[..., k] for k in range(7))
        s, c = np.sin(A), np.cos(A)
        side = cs + np.sign(s) * np.abs(s) ** (2 / n) * (np.where(s > 0, ro, ri) + grow)
        front = cf + np.sign(c) * np.abs(c) ** (2 / n) * (np.where(c > 0, rf, rb) + grow)
        return np.stack({'y': (side, T, front), 'z': (side, front, T), 'x': (T, front, side)}[self.axis], -1) @ self.turn.T * self.scale + self.off

    def polar(self, A, T):
        """The same surface, by the true direction from the centre. Even everywhere, so plates are drawn in this."""
        A, T = np.asarray(A, float), np.asarray(T, float)
        r = self.row(T)
        cs, cf, ro, ri, rf, rb, n = (r[..., k] for k in range(7))
        s, c = np.sin(A), np.cos(A)
        k = (np.abs(s / np.where(s > 0, ro, ri)) ** n + np.abs(c / np.where(c > 0, rf, rb)) ** n) ** (-1 / n)
        side, front = cs + s * k, cf + c * k
        return np.stack({'y': (side, T, front), 'z': (side, front, T), 'x': (T, front, side)}[self.axis], -1) @ self.turn.T * self.scale + self.off

    def native(self, p, mode):
        """A drawn point to (true direction, t)."""
        a, t = self.angle(p, mode)
        cs, cf, ro, ri, rf, rb, n = self.row(t)
        s, c = np.sin(a), np.cos(a)
        b = np.arctan2(np.sign(s) * abs(s) ** (2 / n) * (ro if s > 0 else ri), np.sign(c) * abs(c) ** (2 / n) * (rf if c > 0 else rb))
        return b + 2 * np.pi * round((a - b) / (2 * np.pi)), t

    def angle(self, p, mode):
        """A drawn point to (angle, t). Modes: a = degrees, f/b = seen from the front/back (side offset from the centre),
        s/i = seen from the outside/inside (front offset from the centre)."""
        u, t = p[0], p[1]
        r = self.row(t)
        cs, cf, ro, ri, rf, rb, n = r
        if mode == 'a':
            return np.radians(u), t
        q = lambda v: np.sign(v) * min(abs(v), .9999) ** (n / 2)
        if mode in 'fb':
            a = np.arcsin(q(u / (ro if u > 0 else ri)))
            return (a if mode == 'f' else np.pi - a), t
        a = np.arccos(q(u / (rf if u > 0 else rb)))
        return (a if mode == 's' else -a), t


# ================================================================ polygons
def area(P):
    x, y = P[:, 0], P[:, 1]
    return .5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)


def inside(P, q):
    x, y, c = q[0], q[1], False
    for (x0, y0), (x1, y1) in zip(P, np.roll(P, -1, 0)):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            c = not c
    return c


def inset(P, w):
    """Every edge i (from corner i to i + 1) moved inward by w[i]."""
    n, out = len(P), []
    E = unit(np.roll(P, -1, 0) - P)
    N = np.stack([-E[:, 1], E[:, 0]], 1)
    for i in range(n):
        a, b = N[i - 1], N[i]
        d = a[0] * b[1] - a[1] * b[0]
        if abs(d) < .12:
            out.append(P[i] + norm(a + b) * (w[i - 1] + w[i]) / 2)
        else:
            out.append(P[i] + np.array([w[i - 1] * b[1] - w[i] * a[1], a[0] * w[i] - b[0] * w[i - 1]]) / d)
    return np.array(out)


def fits(P, Q):
    a, b = np.roll(P, -1, 0) - P, np.roll(Q, -1, 0) - Q
    return area(Q) > 0 and np.all(np.sum(a * b, 1) > .08 * np.sum(a * a, 1))


def cross(p, p2, q, q2):
    r, s = p2 - p, q2 - q
    d = r[0] * s[1] - r[1] * s[0]
    if abs(d) < 1e-14:
        return None
    t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / d
    u = ((q[0] - p[0]) * r[1] - (q[1] - p[1]) * r[0]) / d
    return (t, u) if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9 else None


def split(P, tag, line):
    """Cut polygon P (edge labels tag) along a polyline that runs right through it."""
    hits = []
    for k in range(len(line) - 1):
        for i in range(len(P)):
            h = cross(line[k], line[k + 1], P[i], P[(i + 1) % len(P)])
            if h:
                hits.append((k + h[0], i, h[1], line[k] + (line[k + 1] - line[k]) * h[0]))
    hits.sort(key=lambda h: h[0])
    if len(hits) < 2:
        return None
    a, b = hits[0], hits[-1]
    for i in range(len(hits) - 1):  # the first stretch that really lies inside
        m = (hits[i][3] + hits[i + 1][3]) / 2
        if hits[i + 1][0] - hits[i][0] > 1e-6 and inside(P, m):
            a, b = hits[i], hits[i + 1]
            break
    mid = [line[k] for k in range(len(line)) if a[0] + 1e-9 < k < b[0] - 1e-9]
    out = []
    for (s, e, path) in ((a, b, mid), (b, a, mid[::-1])):
        # start at e, walk the outline to s, then back along the cut
        pts, tags, i = [e[3]], [tag[e[1]]], (e[1] + 1) % len(P)
        if not (s[1] == e[1] and s[2] > e[2]):
            while True:
                pts.append(P[i]); tags.append(tag[i])
                if i == s[1]:
                    break
                i = (i + 1) % len(P)
        pts.append(s[3]); tags.append('cut')
        for q in path:
            pts.append(q); tags.append('cut')
        keep = [k for k in range(len(pts)) if np.linalg.norm(pts[k] - pts[(k + 1) % len(pts)]) > 1e-4]
        if len(keep) < 3:
            return None
        out.append((np.array([pts[k] for k in keep]), [tags[k] for k in keep]))
    return out


def fill(rings, extra=()):
    """Triangles over the first ring minus the others; extra points inside are used too. Indices run over all rings, then extra."""
    pts = [np.asarray(p, float) for r in rings for p in r]
    start = np.r_[0, np.cumsum([len(r) for r in rings])]
    loops = [list(range(start[k], start[k + 1])) for k in range(len(rings))]
    fixed = {frozenset((l[i - 1], l[i])) for l in loops for i in range(len(l))}
    outer = loops[0] if area(np.array(rings[0])) > 0 else loops[0][::-1]
    o2 = lambda a, b, c: (pts[b][0] - pts[a][0]) * (pts[c][1] - pts[a][1]) - (pts[b][1] - pts[a][1]) * (pts[c][0] - pts[a][0])
    todo = [l if area(np.array([pts[i] for i in l])) < 0 else l[::-1] for l in loops[1:]]
    while todo:
        best = None
        for h, l in enumerate(todo):
            for i, a in enumerate(l):
                for j, b in enumerate(outer):
                    d = np.sum((pts[a] - pts[b]) ** 2)
                    if best is None or d < best[0]:
                        ok = True
                        for e in fixed:
                            p, q = tuple(e)
                            if len({p, q, a, b}) == 4 and o2(a, b, p) * o2(a, b, q) < 0 and o2(p, q, a) * o2(p, q, b) < 0:
                                ok = False
                                break
                        if ok:
                            best = (d, h, i, j)
        _, h, i, j = best
        l = todo.pop(h)
        outer = outer[:j + 1] + l[i:] + l[:i + 1] + outer[j:]
    # ear clipping
    T, L = [], outer[:]
    guard = 0
    while len(L) > 3 and guard < 20000:
        best = None
        for k in range(len(L)):
            guard += 1
            a, b, c = L[k - 1], L[k], L[(k + 1) % len(L)]
            z = o2(a, b, c)
            if z <= 1e-13:
                continue
            bad = False
            for q in L:
                if q in (a, b, c):
                    continue
                if o2(a, b, q) >= -1e-14 and o2(b, c, q) >= -1e-14 and o2(c, a, q) >= -1e-14:
                    bad = True
                    break
            if bad:
                continue
            e = [np.linalg.norm(pts[x] - pts[y]) for x, y in ((a, b), (b, c), (c, a))]
            s = z / max(e) ** 2
            if best is None or s > best[0]:
                best = (s, k)
                if s > .5:
                    break
        if best is None:  # only slivers left
            k = min(range(len(L)), key=lambda k: abs(o2(L[k - 1], L[k], L[(k + 1) % len(L)])))
        else:
            k = best[1]
        T.append((L[k - 1], L[k], L[(k + 1) % len(L)]))
        L.pop(k)
    T.append(tuple(L))
    # Delaunay flips that respect the outlines, then the extra points
    E = {}
    for a, b, c in T:
        E[a, b], E[b, c], E[c, a] = c, a, b

    def flip(stack):
        n = 0
        while stack and n < 20000:
            n += 1
            a, b = stack.pop()
            if frozenset((a, b)) in fixed or (a, b) not in E or (b, a) not in E:
                continue
            c, d = E[a, b], E[b, a]
            pa, pb, pc, pd = pts[a], pts[b], pts[c], pts[d]
            u, v, x, y = pa - pc, pb - pc, pa - pd, pb - pd
            s = u @ v / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-18) + x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-18)
            s2 = np.arccos(np.clip(u @ v / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-18), -1, 1)) + np.arccos(np.clip(x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-18), -1, 1))
            if s2 > np.pi + 1e-6 and o2(c, a, d) > 1e-13 and o2(d, b, c) > 1e-13:
                for k in ((a, b), (b, a)):
                    del E[k]
                E[c, a], E[a, d], E[d, c] = d, c, a
                E[d, b], E[b, c], E[c, d] = c, d, b
                stack += [(c, a), (a, d), (d, b), (b, c)]
    flip(list(E))
    for q in extra:
        k = len(pts)
        pts.append(np.asarray(q, float))
        for (a, b), c in E.items():
            if a < b and a < c and False:
                pass
            if o2(a, b, k) > 1e-12 and o2(b, c, k) > 1e-12 and o2(c, a, k) > 1e-12:
                break
        else:
            continue
        E[a, b], E[b, k], E[k, a] = k, a, b
        E[b, c], E[c, k], E[k, b] = k, b, c
        E[c, a], E[a, k], E[k, c] = k, c, a
        flip([(a, b), (b, c), (c, a)])
    return [(a, b, c) for (a, b), c in E.items() if a < b and a < c]


# ================================================================ plates
class Plate:
    """One armour plate. Everything is drawn in D: a flat map of the plate in metres."""

    def __init__(self, name, bone, mirror):
        self.name, self.bone, self.mirror = name, bone, mirror
        self.V, self.D, self.N, self.F, self.K = [], [], [], [], []  # points, flat map, corner normals, faces, face kind
        self.edges, self.creases, self.bolts, self.lines, self.bars, self.holes = [], [], [], [], [], []
        self.steps = []
        self.parts = Parts()  # back, seam floor and openings
        self.tint = 1.0


KIND = {'cap': 0, 'facet': 1, 'wall': 2, 'bevel': 3}


class Maker:
    def __init__(self, seed=5):
        self.plates, self.rng = [], np.random.default_rng(seed)
        self.body = {'C': Parts(), 'L': Parts()}
        self.tol = .0011
        self.soft = False
        self.base = (.52, .535, .56)  # colour of the plates

    def plate(self, name, bone, chart, pts, mode='f', lift=.02, thick=.022, flat=.55, facet=(.016, .007), w=None, bevel=.0026, round_=.010,
              seams=(), holes=(), lines=(), bolts=None, bars=(), mirror=True, sym=False, half=False, tint=1.0, marks=1.0, bulge=0.0, back=True, text=(), steps=None, soft=None, colour=None, decals=()):
        """Draw a plate on a chart. sym: pts are the half with x >= 0 (from top to bottom) of a plate on the centre line.
        facet = (width, drop) of the sloping border, w = that width per edge. holes = [(kind, polygon, depth)]."""
        if sym or half:  # half: the same for a plate that is symmetrical but not on the centre line of the body
            c = 1 if chart.axis == 'x' else 0
            pts = list(pts) + [((-p[0], p[1]) if c == 0 else (p[0], -p[1])) for p in list(pts)[::-1] if abs(p[c]) > 1e-6]
            mirror = not sym
        nat = lambda P, md=mode: np.array([chart.native(p, md) for p in P])
        Q = nat(pts)
        mid = Q.mean(0)
        S = lambda q: chart.polar(q[..., 0], q[..., 1])
        h, k = .3 * np.ptp(Q, axis=0)
        J = np.stack([(S(mid + (h, 0)) - S(mid - (h, 0))) / (2 * h), (S(mid + (0, k)) - S(mid - (0, k))) / (2 * k)], 1)
        L = np.linalg.cholesky(J.T @ J).T  # native -> metres
        flipx = np.diag([-1.0 if np.cross(J[:, 0], J[:, 1]) @ (S(mid) - self.centre(chart, mid[1])) < 0 else 1.0, 1.0])
        M = flipx @ L
        Mi = np.linalg.inv(M)
        toD = lambda q: (q - mid) @ M.T
        P = toD(Q)
        tag = list(range(len(P)))
        if area(P) < 0:
            P, tag = P[::-1], [(len(P) - 2 - i) % len(P) for i in range(len(P))]
        # the plate: the body volume, pressed towards one flat plane
        ring = np.vstack([P + (np.roll(P, -1, 0) - P) * f for f in (0, .33, .66)] + [P * .5, P.mean(0)[None]])
        A, *_ = np.linalg.lstsq(np.c_[ring, np.ones(len(ring))], S(ring @ Mi.T + mid), rcond=None)
        lo, hi = Q[:, 1].min(), Q[:, 1].max()
        size = np.abs(P).max()

        def base(d):
            return S(d @ Mi.T + mid) * (1 - flat) + (np.c_[d.reshape(-1, 2), np.ones(d.size // 2)] @ A).reshape(d.shape[:-1] + (3,)) * flat

        def put(d, up):
            d = np.atleast_2d(np.asarray(d, float))
            e = .002
            a, b = base(d + (e, 0)) - base(d - (e, 0)), base(d + (0, e)) - base(d - (0, e))
            n = unit(np.cross(a, b))
            if np.ndim(lift):
                t = np.clip(((d @ Mi.T + mid)[:, 1] - lo) / (hi - lo), 0, 1)
                l = lift[0] + (lift[1] - lift[0]) * t
            else:
                l = lift
            r2 = np.sum((d - P.mean(0)) ** 2, 1) / size ** 2
            return base(d) + n * (l + up + bulge * (1 - r2))[:, None], n
        self.put_last = (put, toD, nat)
        pl = Plate(name, bone, mirror)
        pl.tint = tint
        pl.colour = colour
        soft = self.soft if soft is None else soft
        widths = {i: (facet[0] if w is None else w[i]) for i in range(len(P))}
        pieces = [(P, tag)]
        for s in seams:
            line = toD(nat(s))
            new = []
            for q in pieces:
                r = split(q[0], q[1], line)
                new += r if r and min(area(r[0][0]), area(r[1][0])) > 2e-5 else [q]
            pieces = new
        cut = [(k, toD(nat(p)), d) for k, p, d in holes]
        spots = []
        for C, tg in pieces:
            gap = np.array([.0014 if t == 'cut' else 0.0 for t in tg])
            C = inset(C, gap)
            W = np.array([0.0 if t == 'cut' else widths[t] for t in tg])
            mine = [(k, h if area(h) > 0 else h[::-1], d) for k, h, d in cut if inside(C, h.mean(0))]
            self._solid(pl, put, C, W, facet[1], thick, bevel, round_, mine, back, soft)
            spots.append(C)
            if (area(C) > .0045 and tint > .7 and self.rng.random() < .8) if steps is None else steps:
                self._step(pl, put, C, W, cut, round_)
        if len(pieces) > 1:  # a dark sheet closes the seams from below
            O = inset(P, np.full(len(P), .004))
            if fits(P, O):
                T = fill([O])
                v, n = put(O, -.011)
                pl.parts.add(v, [list(t) for t in T], n[np.array(T)], 'black', bone)
        pl.decals = [(toD(nat([d[:2]]))[0], *d[2:]) for d in decals]
        pl.text = [(toD(nat([t[:2]]))[0], t[2], t[3]) for t in text]
        for l in lines:
            pl.lines.append(toD(nat(l)))
        for b in bars:  # (x, y, length, width, angle)
            c = toD(nat([b[:2]]))[0]
            pl.bars.append((c, *b[2:]))
        if bolts is None:
            self._dress(pl, spots, cut, marks)
        else:
            pl.bolts += [(toD(nat([b[:2]]))[0], b[2] if len(b) > 2 else .006) for b in bolts]
        pl.outline = P
        self.plates.append(pl)
        return pl

    @staticmethod
    def centre(chart, t):
        r = chart.row(t)
        return np.array({'y': (r[0], t, r[1]), 'z': (r[0], r[1], t), 'x': (t, r[1], r[0])}[chart.axis]) @ chart.turn.T * chart.scale + chart.off

    def _ring(self, C, r, ks):
        out, n = [], len(C)
        E = np.roll(C, -1, 0) - C
        L = np.linalg.norm(E, axis=1)
        E = E / L[:, None]
        ends = []
        for i in range(n):
            q = min(r, .38 * L[i - 1], .38 * L[i])
            a, b = C[i] - E[i - 1] * q, C[i] + E[i] * q
            ends.append((a, (a + b) / 4 + C[i] / 2, b))
        for i in range(n):
            out += list(ends[i])
            a, b = ends[i][2], ends[(i + 1) % n][0]
            out += [a + (b - a) * t / ks[i] for t in range(1, ks[i])]
        return np.array(out)

    def _solid(self, pl, put, C, W, drop, thick, bevel, r, holes, back, soft=False):
        n = len(C)
        for _ in range(6):
            In = inset(C, W + bevel)
            if fits(C, In):
                break
            W = W * .62
        wide = W.max() > .002
        # how many steps an edge needs to follow the curve
        ks = []
        for i in range(n):
            a, b = C[i], C[(i + 1) % n]
            p = put(np.array([a, (a + b) / 2, b]), np.zeros(3))[0]
            ks.append(int(np.clip(np.ceil(np.sqrt(np.linalg.norm(p[1] - (p[0] + p[2]) / 2) / self.tol)), 1, 6)))
        lay = lambda d: self._ring(inset(C, d) if np.any(d) else C, r, ks)
        zero = np.zeros(n)
        rings = [(lay(zero), -drop - thick, None), (lay(zero), -drop - bevel, 'wall')]
        rings.append((lay(zero + bevel), -drop, 'bevel') if wide else (lay(zero + bevel), -drop * 0 - drop, 'bevel'))
        top = -drop
        if wide and soft:  # a quarter round in place of a slope
            rings.pop()
            for q in (.30, .62, 1.0):
                a = q * np.pi / 2
                rings.append((lay((W + bevel) * (1 - np.cos(a))), -drop * (1 - np.sin(a)), 'cap'))
            top = 0.0
        elif wide:
            rings.append((lay(W + bevel), 0.0, 'facet'))
            top = 0.0
        m = len(rings[0][0])
        base = len(pl.V)
        out = 0.0
        flatD = []
        for d, h, k in rings:  # flat map: the wall unfolds outwards
            v, _ = put(d, np.full(m, h))
            pl.V.extend(v)
        o1 = self._out(rings[1][0], .0026)
        o0 = self._out(rings[1][0], .0026 + min(thick, .016) * .45)
        for d in [o0, o1] + [q[0] for q in rings[2:]]:
            pl.D.extend(d)
        for k in range(1, len(rings)):
            for i in range(m):
                j = (i + 1) % m
                a, b = base + (k - 1) * m, base + k * m
                pl.F.append([a + i, a + j, b + j, b + i])
                pl.K.append(KIND[rings[k][2]])
        # openings
        inner = rings[-1][0]
        loops, idx = [inner], list(range(base + (len(rings) - 1) * m, base + len(rings) * m))
        for kind, H, depth in holes:
            rr = min(r, .006)
            hk = [1] * len(H)
            Hr = self._ring(H, rr, hk)
            grown = self._ring(inset(H, np.full(len(H), -.0018)), rr, hk)
            q = len(Hr)
            b0 = len(pl.V)
            v, _ = put(grown, np.full(q, top)); pl.V.extend(v); pl.D.extend(grown)
            v, _ = put(Hr, np.full(q, top - .0018)); pl.V.extend(v); pl.D.extend(Hr)
            for i in range(q):
                j = (i + 1) % q
                pl.F.append([b0 + i, b0 + j, b0 + q + j, b0 + q + i]); pl.K.append(KIND['bevel'])
            loops.append(grown); idx += list(range(b0, b0 + q))
            pl.holes.append(Hr)
            self._pocket(pl, put, H, Hr, kind, top - .0018, depth)
        # surface points where the plate is curved
        lo, hi = inner.min(0), inner.max(0)
        g = np.array([lo + (hi - lo) * (i / 4, j / 4) for i in range(5) for j in range(5)])
        g = np.array([q for q in g if inside(inner, q)] or [inner.mean(0)])
        e = .02
        z, nz = put(g, np.zeros(len(g)))
        bend = max(np.abs(np.sum((put(g + s, np.zeros(len(g)))[0] + put(g - s, np.zeros(len(g)))[0] - 2 * z) * nz, 1)).max() for s in ((e, 0), (0, e))) / e ** 2
        step = np.clip(np.sqrt(8 * self.tol * 1.5 / max(bend, 1e-3)), .024, .5)
        extra = []
        nx, ny = int((hi[0] - lo[0]) / step), int((hi[1] - lo[1]) / (step * .87))
        allp = np.vstack(loops)
        for j in range(1, ny + 1):
            for i in range(0, nx + 1):
                q = lo + ((i + .5 * (j % 2)) * (hi[0] - lo[0]) / (nx + .5) if nx else (hi[0] - lo[0]) / 2, j * (hi[1] - lo[1]) / (ny + 1))
                if inside(inner, q) and not any(inside(l, q) for l in loops[1:]) and np.linalg.norm(allp - q, axis=1).min() > step * .45:
                    extra.append(q)
        T = fill(loops, extra)
        if extra:
            b0 = len(pl.V)
            v, _ = put(np.array(extra), np.full(len(extra), top))
            pl.V.extend(v); pl.D.extend(extra)
            idx += list(range(b0, b0 + len(extra)))
        for t in T:
            pl.F.append([idx[i] for i in t]); pl.K.append(0)
        pl.edges.append(rings[2][0])
        if wide and not soft:
            pl.creases.append(rings[3][0])
        if back:
            Cb = inset(C, zero + .0005)
            d = self._ring(Cb, r, ks)
            v, nn = put(d, np.full(m, -drop - thick))
            T = [t[::-1] for t in fill([d])]
            pl.parts.add(v, [list(t) for t in T], -nn[np.array(T)], 'steel', pl.bone)

    def _step(self, pl, put, C, W, cut, r):
        """A second, slightly raised panel on part of a plate."""
        for _ in range(14):
            I = inset(C, W + self.rng.uniform(.012, .020))
            if not fits(C, I):
                continue
            lo, hi = I.min(0), I.max(0)
            t, a = self.rng.uniform(.34, .66), self.rng.choice([0, np.pi / 2, .6, -.6], p=[.4, .2, .2, .2])
            u, v = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
            c, l, j = lo + (hi - lo) * t, np.linalg.norm(hi - lo), self.rng.uniform(.006, .018) * self.rng.choice([-1, 1])
            q = self.rng.uniform(-.12, .12) * l
            R = split(I, list(range(len(I))), np.array([c - u * l, c + u * q, c + u * (q + abs(j)) + v * j, c + u * l + v * j]))
            if not R:
                continue
            for P, _ in sorted(R, key=lambda x: -area(x[0])):
                if len(P) < 3 or area(P) < .0012 or not fits(P, inset(P, np.full(len(P), .008))):
                    continue
                G = inset(P, np.full(len(P), -.007))
                if any(any(inside(G, q) for q in h) or any(inside(h, q) for q in G) for _, h, _ in cut):
                    continue
                up = .0048
                n0 = len(pl.creases)
                self._solid(pl, lambda d, z: put(d, np.asarray(z) + up), P, np.full(len(P), .0045), .0032, .004, .0011, min(r, .006), [], False)
                del pl.creases[n0:]
                pl.steps.append(P)
                return

    @staticmethod
    def _out(ring, d):
        e = unit(np.roll(ring, -1, 0) - np.roll(ring, 1, 0))
        return ring + np.stack([e[:, 1], -e[:, 0]], 1) * d

    def _pocket(self, pl, put, H, Hr, kind, top, depth):
        """Walls, floor and contents of an opening."""
        B, q = pl.parts, len(Hr)
        slope = min(depth * .25, .006)
        In = self._ring(inset(H, np.full(len(H), slope)), .006, [1] * len(H)) if fits(H, inset(H, np.full(len(H), slope))) else Hr
        a, _ = put(Hr, np.full(q, top)); b, nb = put(In, np.full(q, top - depth))
        wall = 'white' if kind in ('white', 'panel') else 'steel'
        B.add(np.vstack([a, b]), [[i, (i + 1) % q, q + (i + 1) % q, q + i] for i in range(q)], None, wall, pl.bone, group=1)
        T = fill([In])
        floor = {'white': 'white', 'panel': 'grey', 'orange': 'orange', 'hex': 'orange', 'grey': 'grey'}.get(kind, 'black')
        B.add(b, [list(t) for t in T], nb[np.array(T)], floor, pl.bone)
        # contents: bars across the long side
        c = In.mean(0)
        u, s, vt = np.linalg.svd(In - c)
        x, y = vt[0], vt[1]
        l, wd = np.abs((In - c) @ x).max(), np.abs((In - c) @ y).max()

        def clip(o, d):  # where the line o + t d leaves the opening
            ts = []
            for i in range(q):
                p, r = In[i], In[(i + 1) % q] - In[i]
                z = d[0] * r[1] - d[1] * r[0]
                if abs(z) > 1e-12:
                    t = ((p - o)[0] * r[1] - (p - o)[1] * r[0]) / z
                    k = ((p - o)[0] * d[1] - (p - o)[1] * d[0]) / z
                    if 0 <= k <= 1:
                        ts.append(t)
            return (min(ts), max(ts)) if len(ts) > 1 else None

        def bar(o, d, half, h0, h1, mat, cutoff=.0015):
            t = clip(o, d)
            if not t or t[1] - t[0] < .008:
                return
            e = np.array([-d[1], d[0]]) * half
            p0, p1 = o + d * (t[0] + cutoff), o + d * (t[1] - cutoff)
            n = max(1, int(np.linalg.norm(p1 - p0) / .08))
            P = [p0 + (p1 - p0) * k / n for k in range(n + 1)]
            low = np.array([z for p in P for z in (p - e, p + e)])
            high = np.array([z for p in P for z in (p - e * .6, p + e * .6)])
            v0, _ = put(low, np.full(len(low), h0)); v1, _ = put(high, np.full(len(high), h1))
            m, F = len(low), []
            for k in range(n):
                i = 2 * k
                F += [[m + i, m + i + 2, m + i + 3, m + i + 1][::-1], [i, m + i, m + i + 2, i + 2][::-1], [i + 1, i + 3, m + i + 3, m + i + 1][::-1]]
            F += [[0, 1, m + 1, m][::-1], [m - 2, 2 * m - 2, 2 * m - 1, m - 1][::-1]]
            if d[0] * e[1] - d[1] * e[0] < 0:
                F = [f[::-1] for f in F]
            B.add(np.vstack([v0, v1]), F, None, mat, pl.bone)
        fl = top - depth
        if kind == 'ribs':  # slats
            n = max(2, int(2 * l / .017))
            for k in range(n):
                bar(c + x * (-l + (k + .5) * 2 * l / n), y, l / n * .55, fl, fl + depth * .55, 'dark' if k % 4 else 'steel')
        elif kind == 'cables':
            n = max(2, int(2 * wd / .016))
            for k in range(n):
                bar(c + y * (-wd + (k + .5) * 2 * wd / n), x, wd / n * .7, fl, fl + depth * (.75 if k % 2 else .45), ('steel', 'orange', 'dark', 'chrome', 'orange', 'dark')[k % 6])
            bar(c + x * l * .45, y, .008, fl, fl + depth * .85, 'steel')
            bar(c - x * l * .35, y, .005, fl, fl + depth * .85, 'dark')
        elif kind == 'slot':
            bar(c, x, wd * .45, fl, fl + depth * .4, 'steel')
        elif kind == 'hex':
            H2 = c + (In - c) * .62
            v0, _ = put(In * .22 + H2 * .78, np.full(q, fl)); v1, n1 = put(H2, np.full(q, fl + depth * .5))
            T = fill([H2])
            B.add(np.vstack([v0, v1]), [[i, (i + 1) % q, q + (i + 1) % q, q + i] for i in range(q)], None, 'dark', pl.bone)
            B.add(v1, [list(t) for t in T], n1[np.array(T)], 'steel', pl.bone)
            bar0 = clip
            for o in (-.3, .0, .3):
                e = y * wd * o
                p = c + e
                w2 = x * l * .34
                s2 = y * wd * .07
                R = np.array([p - w2 - s2, p + w2 - s2 + y * wd * .12, p + w2 + s2 + y * wd * .12, p - w2 + s2])
                v, nn = put(R, np.full(4, fl + depth * .5 + .0015))
                f = [0, 1, 2, 3] if area(R) > 0 else [3, 2, 1, 0]
                B.add(v, [f], nn[f][None], 'orange', pl.bone)

    def _dress(self, pl, spots, cut, marks):
        """Bolts near the corners, thin seams and scratches."""
        rng = self.rng
        for C in spots:
            size = np.sqrt(area(C))
            if size < .035:
                continue
            for w in (.017,):
                I = inset(C, np.full(len(C), w))
                if not fits(C, I):
                    continue
                for i, q in enumerate(I):
                    if rng.random() < .62 * marks and inside(C, q) and not any(np.linalg.norm(h - q, axis=1).min() < .016 or inside(h, q) for _, h, _ in cut) and all(np.linalg.norm(q - b[0]) > .035 for b in pl.bolts):
                        pl.bolts.append((q, rng.choice([.0042, .0052, .0066], p=[.45, .35, .2])))
            lo, hi = C.min(0), C.max(0)
            for _ in range(int(rng.poisson(1.8 * marks * size / .09))):  # short engraved lines
                p = lo + (hi - lo) * rng.random(2)
                a = rng.choice([0, np.pi / 2, .9, -.9]) + rng.normal(0, .05)
                l = rng.uniform(.012, .05)
                q = p + l * np.array([np.cos(a), np.sin(a)])
                if inside(C, p) and inside(C, q):
                    path = [p, q]
                    if rng.random() < .5:
                        a += rng.choice([-.8, .8])
                        z = q + l * .6 * np.array([np.cos(a), np.sin(a)])
                        if inside(C, z):
                            path.append(z)
                    pl.lines.append(np.array(path))
            if size > .07 and rng.random() < .8 * marks:
                p = lo + (hi - lo) * rng.uniform(.25, .75, 2)
                if inside(C, p):
                    pl.bars.append((p, rng.uniform(.010, .018), .0045, rng.choice([0, 90, 35])))

    # ------------------------------------------------------------ finishing
    def finish(self):
        for p in self.plates:
            V, F, K = np.array(p.V), p.F, np.array(p.K)
            fn = np.array([np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]]) if len(f) == 3 else np.cross(V[f[2]] - V[f[0]], V[f[3]] - V[f[1]]) for f in F])
            around = {}
            for i, f in enumerate(F):
                for v in f:
                    around.setdefault(v, []).append(i)
            un = unit(fn)
            N = []
            for i, f in enumerate(F):
                for v in f:
                    if K[i] != 3:
                        s = [j for j in around[v] if K[j] == K[i] and un[j] @ un[i] > .6]
                        N.append(norm(sum(fn[j] for j in s)))
                    else:  # the bevel takes the direction of the large face it touches
                        s = [j for j in around[v] if K[j] != 3 and un[j] @ un[i] > .1]
                        N.append(norm(sum(fn[j] * max(un[j] @ un[i], 0) for j in s)) if s else un[i])
            p.V, p.D, p.N = V, np.array(p.D), np.array(N)


# ================================================================ machine parts
class Parts:
    """Everything that is not a plate. One colour name per face; tools/mech/paint.py adds the shading."""

    def __init__(self):
        self.V, self.F, self.N, self.M, self.W = [], [], [], [], []

    def add(self, V, F, N, mat, bone, group=0, smooth=.75):
        """bone: a name, or one list of (bone, weight) per point. N: a normal per corner, or None for automatic smoothing."""
        V = np.asarray(V, float)
        b = len(self.V)
        self.V.extend(V)
        self.W.extend([[(bone, 1.0)]] * len(V) if isinstance(bone, str) else bone)
        fn = []
        for f in F:
            n = np.zeros(3)
            for k in range(1, len(f) - 1):
                n += np.cross(V[f[k]] - V[f[0]], V[f[k + 1]] - V[f[0]])
            fn.append(n)
        fn = np.array(fn)
        if N is None:
            un, around = unit(fn), {}
            for i, f in enumerate(F):
                for v in f:
                    around.setdefault(v, []).append(i)
            for i, f in enumerate(F):
                for v in f:
                    self.N.append(norm(sum(fn[j] for j in around[v] if un[j] @ un[i] > smooth)))
        else:
            self.N.extend(np.asarray(N, float).reshape(-1, 3))
        self.F.extend([[b + int(i) for i in f] for f in F])
        self.M.extend([mat] * len(F) if isinstance(mat, str) else mat)

    def lathe(self, at, axis, profile, bone, sides=16, up=None):
        """Turned part. profile: (distance along axis, radius, colour of the stretch that starts here)."""
        ax = norm(axis)
        a = norm(np.cross(ax, up if up is not None else ([0, 1, 0] if abs(ax[1]) < .9 else [1, 0, 0])))
        b = np.cross(ax, a)
        t = (np.arange(sides) + .5) * 2 * np.pi / sides
        d = np.cos(t)[:, None] * a + np.sin(t)[:, None] * b
        V = np.vstack([at + ax * x + d * max(r, 1e-5) for x, r, *_ in profile])
        F, M = [], []
        for k in range(len(profile) - 1):
            if abs(profile[k][1]) < 1e-6 and abs(profile[k + 1][1]) < 1e-6:
                continue
            for i in range(sides):
                j = (i + 1) % sides
                if profile[k][1] < 1e-6:
                    f = [k * sides, (k + 1) * sides + j, (k + 1) * sides + i][::1]
                elif profile[k + 1][1] < 1e-6:
                    f = [k * sides + i, k * sides + j, (k + 1) * sides]
                else:
                    f = [k * sides + i, k * sides + j, (k + 1) * sides + j, (k + 1) * sides + i]
                F.append(f)
                M.append(profile[k][2])
        used = sorted({i for f in F for i in f})
        new = {o: n for n, o in enumerate(used)}
        self.add(V[used], [[new[i] for i in f] for f in F], None, M, bone, smooth=.8)

    def disc(self, at, axis, r, bone, depth=.05, ring='orange', sides=22):
        """A joint seen from the side: rings within rings."""
        self.lathe(at, axis, [(0, r * 1.0, 'dark'), (depth * .62, r, 'chrome'), (depth * .78, r * .94, 'steel'), (depth * .78, r * .80, 'black'), (depth * .60, r * .78, 'black'), (depth * .60, r * .66, 'steel'),
                              (depth * .86, r * .62, 'steel'), (depth * .86, r * .54, ring), (depth * .70, r * .52, ring), (depth * .70, r * .44, 'dark'), (depth * 1.0, r * .40, 'chrome'),
                              (depth * 1.0, r * .24, 'black'), (depth * .8, r * .20, 'black'), (depth * .8, 0, 'black')], bone, sides)

    def tube(self, P, r, mat, bones, sides=7, rings=0, caps=False):
        """A cable through P. bones: a name, or (first, last) to stretch between two."""
        P = np.asarray(P, float)
        n = len(P)
        R = np.broadcast_to(np.asarray(r, float), n).copy()
        T = unit(np.gradient(P, axis=0))
        a = norm(np.cross(T[0], [0, 1, 0] if abs(T[0][1]) < .9 else [1, 0, 0]))
        t = np.arange(sides) * 2 * np.pi / sides
        V, N, W = [], [], []
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        run /= max(run[-1], 1e-9)
        for i in range(n):
            a = norm(a - T[i] * a.dot(T[i]))
            d = np.cos(t)[:, None] * a + np.sin(t)[:, None] * np.cross(T[i], a)
            V.append(P[i] + d * R[i]); N.append(d)
            x = run[i] * run[i] * (3 - 2 * run[i])
            W += [[(bones, 1.0)] if isinstance(bones, str) else [(b, w) for b, w in ((bones[0], 1 - x), (bones[1], x)) if w > .01]] * sides
        W = [[(b, w / sum(q for _, q in k)) for b, w in k] for k in W]
        N = np.vstack(N)
        F = [[i * sides + j, i * sides + (j + 1) % sides, (i + 1) * sides + (j + 1) % sides, (i + 1) * sides + j] for i in range(n - 1) for j in range(sides)]
        self.add(np.vstack(V), F, N[np.array(F)], mat, W)

    def cable(self, a, b, r, mat, bones, out=(0, 0, 0), n=7, sides=7):
        t = np.linspace(0, 1, n)
        P = np.outer(1 - t, a) + np.outer(t, b) + (4 * t * (1 - t))[:, None] * np.asarray(out, float)
        self.tube(P, r, mat, bones, sides)

    def piston(self, a, b, r, bones, sleeve='steel', ring='orange', sides=12):
        """A hydraulic cylinder from a to b: the sleeve follows the first bone, the rod the second."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        l = np.linalg.norm(b - a)
        d = b - a
        first, last = (bones, bones) if isinstance(bones, str) else bones
        self.lathe(b, -d, [(0, 0, 'chrome'), (0, r * .52, 'chrome'), (l * .62, r * .52, 'chrome')], last, max(8, sides - 2))
        self.lathe(b, -d, [(-r * .4, r * .4, 'dark'), (-r * .4, r * .95, 'dark'), (r * .9, r * .95, 'steel'), (r * .9, r * .5, 'steel')], last, sides)
        self.lathe(a, d, [(0, r * .5, 'dark'), (0, r * .8, 'steel'), (l * .05, r, sleeve), (l * .16, r, 'dark'), (l * .16, r * 1.12, ring), (l * .22, r * 1.12, 'dark'), (l * .22, r, sleeve), (l * .50, r, 'dark'),
                           (l * .50, r * 1.14, 'steel'), (l * .57, r * 1.14, 'chrome'), (l * .60, r * .9, 'dark'), (l * .60, r * .5, 'dark')], first, sides)

    def bellows(self, P, r, bones, mat='dark', ribs=10, sides=12):
        """A ribbed hose."""
        P = np.asarray(P, float)
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        t = np.linspace(0, s[-1], ribs * 3 + 1)
        Q = np.stack([np.interp(t, s, P[:, k]) for k in range(3)], 1)
        base = len(self.F)
        self.tube(Q, r * np.where(np.arange(len(t)) % 3 == 0, .80, 1.0), mat, bones, sides)

    def block(self, at, x, up, size, mat, bone, cut=.25, taper=1.0):
        """A block with chamfered top. size: along x, along up, sideways. `at` is the middle of its foot."""
        x = norm(x)
        u = norm(np.asarray(up, float) - x * np.dot(up, x))
        z = np.cross(x, u)
        sx, su, sz = np.asarray(size, float)
        c = min(sx, su, sz) * cut
        ring = lambda h, i, k=1.0: [np.asarray(at) + u * h + x * a * (sx / 2 - i) * k + z * b * (sz / 2 - i) * k for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
        V = np.array(ring(0, 0) + ring(su - c, 0, taper) + ring(su, c, taper))
        F = [[i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i] for i in range(4)] + [[4 + i, 4 + (i + 1) % 4, 8 + (i + 1) % 4, 8 + i] for i in range(4)] + [[8, 9, 10, 11]]
        n = np.cross(V[9] - V[8], V[10] - V[8])
        if n @ u < 0:
            F = [f[::-1] for f in F]
        self.add(V, F, None, mat, bone, smooth=.95)

    def loft(self, rings, mat, bone, ends=True, smooth=.8):
        """A skin over rings with the same number of points."""
        m = len(rings[0])
        V = np.vstack(rings)
        F = [[k * m + i, k * m + (i + 1) % m, (k + 1) * m + (i + 1) % m, (k + 1) * m + i] for k in range(len(rings) - 1) for i in range(m)]
        c = V.mean(0)
        if ends:
            F += [list(range(m))[::-1], list(range((len(rings) - 1) * m, len(rings) * m))]
        s = sum(np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]]) @ (V[f[0]] - c) for f in F)
        if s < 0:
            F = [f[::-1] for f in F]
        self.add(V, F, None, mat, bone, smooth=smooth)
