"""Bakes the look of a hard-surface character: contact shadows, worn edges, bolts, engraved lines and grime.

Plates get their own texture space (colour and normal map). Machine parts share one small palette: a column per
colour, a row per amount of light, so they need no unwrapping and only two materials."""
import os
import cv2
import numpy as np
from numba import njit, prange

SIZE, MARGIN = 4096, 5


# ================================================================ rays
@njit(cache=True)
def _tree(lo, hi, leaf=4):
    n = len(lo)
    order = np.arange(n)
    mid = (lo + hi) / 2
    cap = 2 * n + 2
    box = np.empty((cap, 6), np.float32)
    kid = np.zeros((cap, 2), np.int64)  # inner: (left, 0), right is left + 1. leaf: (first, count)
    stack = [(0, 0, n)]
    used = 1
    while stack:
        k, a, b = stack.pop()
        for c in range(3):
            x0, x1 = 1e9, -1e9
            for i in range(a, b):
                x0 = min(x0, lo[order[i], c]); x1 = max(x1, hi[order[i], c])
            box[k, c], box[k, 3 + c] = x0 - 1e-5, x1 + 1e-5
        if b - a <= leaf:
            kid[k, 0], kid[k, 1] = a, b - a
            continue
        ax = 0
        w = box[k, 3:] - box[k, :3]
        if w[1] > w[0]:
            ax = 1
        if w[2] > w[ax]:
            ax = 2
        part = order[a:b].copy()
        part = part[np.argsort(mid[part, ax])]
        order[a:b] = part
        m = (a + b) // 2
        kid[k, 0], kid[k, 1] = used, 0
        stack.append((used, a, m)); stack.append((used + 1, m, b))
        used += 2
    return box[:used], kid[:used], order


@njit(cache=True, fastmath=True)
def _hit(o, d, far, box, kid, A, U, W):
    inv = np.empty(3)
    for c in range(3):
        inv[c] = 1 / d[c] if abs(d[c]) > 1e-9 else 1e9
    stack = np.empty(64, np.int64)
    stack[0] = 0
    top, best = 1, far
    while top:
        top -= 1
        k = stack[top]
        t0, t1 = 0.0, best
        for c in range(3):
            a, b = (box[k, c] - o[c]) * inv[c], (box[k, 3 + c] - o[c]) * inv[c]
            if a > b:
                a, b = b, a
            t0, t1 = max(t0, a), min(t1, b)
        if t0 > t1:
            continue
        if kid[k, 1] == 0:
            stack[top] = kid[k, 0]; stack[top + 1] = kid[k, 0] + 1
            top += 2
            continue
        for i in range(kid[k, 0], kid[k, 0] + kid[k, 1]):
            ux, uy, uz = U[i]; wx, wy, wz = W[i]
            px, py, pz = d[1] * wz - d[2] * wy, d[2] * wx - d[0] * wz, d[0] * wy - d[1] * wx
            q = ux * px + uy * py + uz * pz
            if abs(q) < 1e-14:
                continue
            q = 1 / q
            sx, sy, sz = o[0] - A[i, 0], o[1] - A[i, 1], o[2] - A[i, 2]
            u = (sx * px + sy * py + sz * pz) * q
            if u < 0 or u > 1:
                continue
            rx, ry, rz = sy * uz - sz * uy, sz * ux - sx * uz, sx * uy - sy * ux
            v = (d[0] * rx + d[1] * ry + d[2] * rz) * q
            if v < 0 or u + v > 1:
                continue
            t = (wx * rx + wy * ry + wz * rz) * q
            if 1e-5 < t < best:
                best = t
    return best


@njit(parallel=True, cache=True, fastmath=True)
def _light(P, N, box, kid, A, U, W, rays, far):
    out = np.empty(len(P), np.float32)
    for i in prange(len(P)):
        n = N[i]
        a = np.array([0., 1., 0.]) if abs(n[1]) < .9 else np.array([1., 0., 0.])
        x = np.cross(a, n); x /= np.sqrt((x * x).sum())
        y = np.cross(n, x)
        turn = (i * 0.754877666) % 1.0
        o = P[i] + n * .0012
        total = 0.0
        for k in range(rays):
            r2 = (k + .5) / rays
            t = 2 * np.pi * ((k * .61803399 + turn) % 1.0)
            r = np.sqrt(r2)
            d = x * (r * np.cos(t)) + y * (r * np.sin(t)) + n * np.sqrt(1 - r2)
            h = _hit(o, d, far, box, kid, A, U, W)
            total += min(1.0, h / far) ** .7
        out[i] = total / rays
    return out


def occluders(K):
    T = []
    def add(V, F, both):
        V = np.asarray(V)
        t = np.array([(f[0], f[k], f[k + 1]) for f in F for k in range(1, len(f) - 1)])
        T.append(V[t])
        if both:
            T.append(V[t] * (-1, 1, 1))
    for p in K.plates:
        if getattr(p, 'aside', False):  # one-sided parts would shade the other side too, as both share a texture
            continue
        add(p.V, p.F, p.mirror)
        if p.parts.F:
            add(p.parts.V, p.parts.F, p.mirror)
    for k, b in K.body.items():
        add(b.V, b.F, k == 'L')
    T = np.concatenate(T)
    box, kid, order = _tree(T.min(1), T.max(1))
    T = T[order]
    return box, kid, T[:, 0].copy(), (T[:, 1] - T[:, 0]).copy(), (T[:, 2] - T[:, 0]).copy()


# ================================================================ texture space
def pack(sizes, limit):
    """Shelves from tall to low. Returns places, or None when it does not fit in a square of `limit`."""
    x = y = row = 0
    at = [None] * len(sizes)
    for i in sorted(range(len(sizes)), key=lambda i: -sizes[i][1]):
        w, h = sizes[i]
        if x + w > limit:
            x, y, row = 0, y + row, 0
        if y + h > limit or w > limit:
            return None
        at[i] = (x, y)
        x, row = x + w, max(row, h)
    return at


@njit(cache=True)
def _raster(D, V, N, pos, nor, on):
    """Fill pos and nor for every texel centre inside the triangles D (in texels)."""
    H, W = on.shape
    for t in range(len(D)):
        (x0, y0), (x1, y1), (x2, y2) = D[t]
        q = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(q) < 1e-9:
            continue
        for y in range(max(0, int(min(y0, y1, y2) - 1)), min(H, int(max(y0, y1, y2) + 2))):
            for x in range(max(0, int(min(x0, x1, x2) - 1)), min(W, int(max(x0, x1, x2) + 2))):
                b = ((x - x0) * (y2 - y0) - (x2 - x0) * (y - y0)) / q
                c = ((x1 - x0) * (y - y0) - (x - x0) * (y1 - y0)) / q
                a = 1 - b - c
                if a > -.02 and b > -.02 and c > -.02:
                    for k in range(3):
                        pos[y, x, k] = a * V[t, 0, k] + b * V[t, 1, k] + c * V[t, 2, k]
                        nor[y, x, k] = a * N[t, 0, k] + b * N[t, 1, k] + c * N[t, 2, k]
                    on[y, x] = 1


def noise(rng, shape, cell):
    h, w = max(2, int(shape[0] / cell) + 3), max(2, int(shape[1] / cell) + 3)
    n = cv2.resize(rng.random((h, w)).astype('f4'), (int(w * cell), int(h * cell)), interpolation=cv2.INTER_CUBIC)
    return n[:shape[0], :shape[1]]


GLYPHS = {'0': ['111', '101', '101', '101', '111'], '1': ['110', '010', '010', '010', '111'], '5': ['111', '100', '111', '001', '111'], '4': ['101', '101', '111', '001', '001'], '7': ['111', '001', '010', '010', '010'],
          'R': ['111', '101', '110', '101', '101'], 'P': ['111', '101', '111', '100', '100'], 'M': ['101', '111', '111', '101', '101'], '-': ['000', '000', '111', '000', '000']}


def paint(K, colours, folder, name, rays=56, far=.30):
    os.makedirs(folder, exist_ok=True)
    scene = occluders(K)
    rng = np.random.default_rng(4)
    # scale: as many texels per metre as fit
    ext = [(p.D.min(0), p.D.max(0)) for p in K.plates]
    lo, hi = 300.0, 6000.0
    for _ in range(18):
        s = (lo + hi) / 2
        at = pack([tuple(int(np.ceil(v)) + 2 * MARGIN for v in (b - a) * s) for a, b in ext], SIZE)
        lo, hi = (s, hi) if at else (lo, s)
    s = lo
    at = pack([tuple(int(np.ceil(v)) + 2 * MARGIN for v in (b - a) * s) for a, b in ext], SIZE)
    print('texture: %.2f texels per mm' % (s / 1000), flush=True)
    colour = np.zeros((SIZE, SIZE, 3), 'f4') + .5
    normal = np.zeros((SIZE, SIZE, 3), 'f4') + (0, 0, 1)
    used = np.zeros((SIZE, SIZE), 'u1')
    MM = s / 1000
    for p, (a, b), (x0, y0) in zip(K.plates, ext, at):
        w, h = (int(np.ceil(v)) + 2 * MARGIN for v in (b - a) * s)
        px = lambda q: (np.asarray(q) - a) * s + MARGIN  # x right, y up; flipped when stored
        D = px(p.D)
        tri, cor, c = [], [], 0
        for f in p.F:
            for k in range(1, len(f) - 1):
                tri.append((f[0], f[k], f[k + 1])); cor.append((c, c + k, c + k + 1))
            c += len(f)
        tri, cor = np.array(tri), np.array(cor)
        pos, nor, on = np.zeros((h, w, 3)), np.zeros((h, w, 3)), np.zeros((h, w), 'u1')
        _raster(D[tri], p.V[tri], p.N[cor], pos, nor, on)
        # light: every third texel, then smoothed back up
        st = 3
        yy, xx = np.nonzero(on[::st, ::st])
        P, Q = pos[::st, ::st][yy, xx], nor[::st, ::st][yy, xx]
        Q /= np.maximum(np.linalg.norm(Q, axis=1), 1e-9)[:, None]
        low, wt = np.zeros(on[::st, ::st].shape, 'f4'), np.zeros(on[::st, ::st].shape, 'f4')
        if len(P):
            low[yy, xx] = _light(P, Q, *scene, rays, far); wt[yy, xx] = 1
        for sg in (.9, 2.5, 8):  # spread over the border
            lb, wb = cv2.GaussianBlur(low * wt, (0, 0), sg), cv2.GaussianBlur(wt, (0, 0), sg)
            if sg == .9:
                good = wt > 0
                base = np.where(good, lb / np.maximum(wb, 1e-6), 0)
            miss = ~good & (wb > 1e-3)
            base[miss] = (lb / np.maximum(wb, 1e-6))[miss]
            good = good | miss
        ao = cv2.resize(base.astype('f4'), (low.shape[1] * st, low.shape[0] * st), interpolation=cv2.INTER_LINEAR)
        ao = cv2.warpAffine(ao, np.float32([[1, 0, -1], [0, 1, -1]]), (w, h), borderMode=cv2.BORDER_REPLICATE)
        ao = np.clip((ao - .10) / .78, 0, 1)

        # drawings, antialiased, with 4 binary digits below the texel
        def stroke(paths, mm, closed=False):
            im = np.zeros((h, w), 'u1')
            for q in paths:
                cv2.polylines(im, [np.round(px(q) * 16).astype('i4')], closed, 255, max(1, int(round(mm * MM))), cv2.LINE_AA, 4)
            return im.astype('f4') / 255
        height, col = np.zeros((h, w), 'f4'), np.full((h, w), 1.0, 'f4')
        n1, n2, n3 = noise(rng, (h, w), 60 * MM), noise(rng, (h, w), 14 * MM), noise(rng, (h, w), 3.2 * MM)
        streak = cv2.GaussianBlur(rng.random((h, w)).astype('f4'), (0, 0), sigmaX=1.1 * MM, sigmaY=14 * MM)
        streak = (streak - streak.mean()) / max(streak.std(), 1e-6)
        metal = np.zeros((h, w), 'f4')
        # engraved lines, slots, bolts
        L = stroke(p.lines, .9)
        col *= 1 - .80 * L; height -= cv2.GaussianBlur(L, (0, 0), .6) * .7
        for c0, ln, wd, ang in p.bars:
            t = np.radians(ang)
            u, v = np.array([np.cos(t), np.sin(t)]) * ln / 2, np.array([-np.sin(t), np.cos(t)]) * wd / 2
            m = np.zeros((h, w), 'u1')
            cv2.fillPoly(m, [np.round(px([c0 - u - v, c0 + u - v, c0 + u * .8 + v, c0 - u * .8 + v]) * 16).astype('i4')], 255, cv2.LINE_AA, 4)
            m = m.astype('f4') / 255
            col *= 1 - .88 * m; height -= cv2.GaussianBlur(m, (0, 0), .8) * 1.2
        for c0, r in p.bolts:
            q = tuple(int(round(v)) for v in px(c0) * 16)
            disc = lambda k: (lambda im: (cv2.circle(im, q, int(max(1, r * k * s * 16)), 255, -1, cv2.LINE_AA, 4), im.astype('f4') / 255)[1])(np.zeros((h, w), 'u1'))
            o, i1, i2, i3 = disc(1.0), disc(.74), disc(.42), disc(1.7)
            col *= 1 - .10 * cv2.GaussianBlur(i3, (0, 0), 2)
            col = col * (1 - .84 * (o - i1).clip(0, 1)) * (1 - .30 * i1) * (1 - .70 * i2)
            metal = np.maximum(metal, i1 * .55)
            height += -cv2.GaussianBlur(o, (0, 0), .7) * 1.0 + cv2.GaussianBlur(i1, (0, 0), .7) * .9 - cv2.GaussianBlur(i2, (0, 0), .6) * .7
        for c0, text, size in getattr(p, 'text', ()):
            cell = size / 5
            for k, ch in enumerate(text):
                for r, line in enumerate(GLYPHS[ch]):
                    for q, z in enumerate(line):
                        if z == '1':
                            o = np.array(c0) + np.array([(k - len(text) / 2) * 4 * cell + q * cell, (2 - r) * cell])
                            m = np.zeros((h, w), 'u1')
                            cv2.fillPoly(m, [np.round(px([o, o + (cell * 1.03, 0), o + (cell * 1.03, cell * 1.03), o + (0, cell * 1.03)]) * 16).astype('i4')], 255, cv2.LINE_AA, 4)
                            col *= 1 - .82 * m.astype('f4') / 255 * np.clip(.55 + .8 * n3, 0, 1)
        # edges: bright where paint is worn, with dark chips; grime next to openings and borders
        rim = stroke(p.edges, 2.2, True)
        if p.steps:  # a shadow line around raised panels
            col *= 1 - .55 * stroke(p.steps, 1.6, True)
        crease = stroke(p.creases, 1.5, True)
        wear = np.clip(rim * (n2 * 2.4 - .55) + crease * (n2 * 2.2 - .75), 0, 1)
        chip = ((rim + .7 * crease) * (n3 * .65 + n2 * .75) > .98).astype('f4')
        chip = cv2.GaussianBlur(chip, (0, 0), .55)
        near = cv2.GaussianBlur(np.maximum(rim, stroke(p.holes, 3, True)), (0, 0), 5 * MM)
        near = near / max(near.max(), 1e-6)
        dirt = np.clip(near * (n1 * .9 + n2 * .7 - .45) + np.clip(1 - ao * 1.35, 0, 1) * .65, 0, 1)
        col *= .93 + .07 * np.clip(.5 + streak * .35, 0, 1) + .05 * (n1 - .5)
        run = np.clip(streak * .5 - .35, 0, 1) * np.clip(1.2 - ao, 0, 1) * (0 if getattr(K, 'matte', False) else 1)
        shade = .11 + .89 * ao ** 1.15
        if getattr(K, 'matte', False):  # clay: soft shadows, no dirt, chips or bare metal
            col, shade = 1 - (1 - col) * .55, .30 + .70 * ao
            wear, chip, metal, dirt = wear * .35, chip * 0, metal * 0, dirt * .25
        white = np.array(getattr(p, 'colour', None) or getattr(K, 'base', (.52, .535, .56)), 'f4') * (p.tint if p.tint > .7 else p.tint * .75)
        paintwork = np.broadcast_to(white, (h, w, 3)).copy()
        for c0, ln, wd, ang, rgb in getattr(p, 'decals', ()):  # painted marks; three equal corners when wd is None
            t = np.radians(ang)
            u, v = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
            q = [c0 - u * ln / 2 - v * wd / 2, c0 + u * ln / 2 - v * wd / 2, c0 + u * ln / 2 + v * wd / 2, c0 - u * ln / 2 + v * wd / 2] if wd else [c0 + (u * np.cos(z) + v * np.sin(z)) * ln / 2 for z in (np.pi / 2, np.pi * 7 / 6, np.pi * 11 / 6)]
            m = np.zeros((h, w), 'u1')
            cv2.fillPoly(m, [np.round(px(q) * 16).astype('i4')], 255, cv2.LINE_AA, 4)
            m = (m.astype('f4') / 255 * np.clip(.65 + .9 * n3, 0, 1))[..., None]
            paintwork += (np.array(rgb, 'f4') - paintwork) * m
        im = paintwork * (col * shade)[..., None]
        im *= 1 - dirt[..., None] * np.array([.36, .40, .46], 'f4')
        im *= 1 - run[..., None] * .45
        im = im + wear[..., None] * (min(.80, .10 + 2.0 * float(white.max())) * shade[..., None] - im) * .45
        im = im + chip[..., None] * (np.array([.13, .135, .145], 'f4') * min(1.0, .35 + 1.6 * float(white.max())) - im) * .85
        im = im + metal[..., None] * (np.minimum(np.array([.36, .37, .39], 'f4'), .06 + white * 1.2) * col[..., None] * shade[..., None] * 1.4 - im) * .5
        height += -chip * .25 + (n3 - .5) * .05
        for _ in range(int(rng.poisson(area_mm(p, s) / 9000))):  # hairline scratches
            q = np.array([rng.uniform(0, w), rng.uniform(0, h)]); t = rng.uniform(0, np.pi); l = rng.uniform(6, 26) * MM
            z = np.zeros((h, w), 'u1')
            cv2.line(z, tuple(np.round(q * 16).astype(int).tolist()), tuple(np.round((q + l * np.array([np.cos(t), np.sin(t)])) * 16).astype(int).tolist()), 255, 1, cv2.LINE_AA, 4)
            im *= 1 - (z.astype('f4') / 255 * rng.uniform(.15, .45))[..., None]
        gy, gx = np.gradient(height)
        nn = np.dstack([-gx * 1.6, -gy * 1.6, np.ones_like(gx)])
        if getattr(K, 'chisel', 0):  # flat strokes of a sculpting tool: patches that each lean a little another way
            seeds = np.ones((h, w), 'u1')
            n = max(3, int(h * w / (30 * MM) ** 2))
            seeds[rng.integers(0, h, n), rng.integers(0, w, n)] = 0
            _, cell = cv2.distanceTransformWithLabels(seeds, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            lean = cv2.GaussianBlur((rng.normal(0, K.chisel, (cell.max() + 1, 2)).astype('f4') * (rng.random((cell.max() + 1, 1)) < .7))[cell], (0, 0), 1.6 * MM)
            nn[..., :2] += lean
            im *= (1 + lean[..., 1] * .6)[..., None]
        nn /= np.linalg.norm(nn, axis=2, keepdims=True)
        # fill the border so mip levels stay clean
        hole = (on == 0)
        if hole.any() and on.any():
            _, lab = cv2.distanceTransformWithLabels(hole.astype('u1'), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            src = np.zeros(lab.max() + 1, 'i8')
            src[lab[~hole]] = np.nonzero(~hole.ravel())[0]
            idx = src[lab]
            im, nn = im.reshape(-1, 3)[idx], nn.reshape(-1, 3)[idx]
        ys = SIZE - y0 - h
        colour[ys:ys + h, x0:x0 + w] = im[::-1]
        normal[ys:ys + h, x0:x0 + w] = nn[::-1]
        used[ys:ys + h, x0:x0 + w] = 1
        uv = (D + .5 + (x0, y0)) / SIZE
        p.st, p.mat = uv[np.concatenate(p.F)], 'M_Armor' if p.tint > .7 else 'M_Armor_Dark'
    srgb = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.clip(c, 1e-6, None) ** (1 / 2.4) - .055)
    B, NM = (os.path.join(folder, '%s_%s.jpg' % (name, k)) for k in ('BaseColor', 'Normal'))
    cv2.imwrite(B, np.round(srgb(np.clip(colour, 0, 1)) * 255).astype('u1')[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite(NM, np.round((normal * .5 + .5) * 255).astype('u1')[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 88])

    # machinery: palette
    names, steps, var = list(colours), 64, 4
    pal = np.zeros((steps * 2, len(names) * var * 4, 3), 'f4')
    for i, n in enumerate(names):
        for v in range(var):
            k = np.linspace(0, 1, steps * 2)[::-1, None]
            pal[:, (i * var + v) * 4:(i * var + v + 1) * 4] = (np.array(colours[n]) * ((.92 + .05 * v) if getattr(K, 'matte', False) else (.72 + .19 * v)) * ((.22 + .78 * k) if getattr(K, 'matte', False) else (.05 + .95 * k ** 1.25)))[:, None]
    F = os.path.join(folder, name + '_Machinery.png')
    cv2.imwrite(F, np.round(srgb(np.clip(pal, 0, 1)) * 255).astype('u1')[..., ::-1])
    for b in [p.parts for p in K.plates if p.parts.F] + list(K.body.values()):
        V, N = np.array(b.V), np.array(b.N)
        flat = np.concatenate(b.F)
        both = np.round(np.c_[V[flat] * 2e4, N * 40]).astype('i8')
        _, first, back = np.unique(both, axis=0, return_index=True, return_inverse=True)
        ao = _light(V[flat][first], N[first].astype('f8'), *scene, rays, .22)[back.ravel()]
        ao = np.clip((ao - .06) / .72, 0, 1)
        face = np.repeat(np.arange(len(b.F)), [len(f) for f in b.F])
        col = np.array([names.index(q) for q in b.M])
        # the same part keeps the same shade: parts follow each other in runs of one colour
        part = np.cumsum(np.r_[0, np.diff(col) != 0])
        shade = np.random.default_rng(2).integers(0, var, part.max() + 1)[part]
        u = ((col * var + shade)[face] + .5) / (len(names) * var)
        b.st = np.c_[u, (.5 + ao * (steps * 2 - 1)) / (steps * 2)]
        b.mats = ['M_Glow' if q == 'glow' else 'M_Machinery_Metal' if q in ('steel', 'chrome') and not getattr(K, 'matte', False) else 'M_Machinery' for q in b.M]
    one = (1, 1, 1)
    maps = {'DiffuseColor': B, 'NormalMap': NM}
    return {'M_Armor': dict(color=one, shininess=36, specular=.4, textures=maps), 'M_Armor_Dark': dict(color=one, shininess=40, specular=.5, textures=maps),
            'M_Machinery': dict(color=one, shininess=30, specular=.4, textures={'DiffuseColor': F}), 'M_Machinery_Metal': dict(color=one, shininess=46, specular=.8, textures={'DiffuseColor': F}),
            'M_Glow': dict(color=(1, .42, .08), shininess=20, emissive=(1, .38, .05))}


def area_mm(p, s):
    a, b = p.D.min(0), p.D.max(0)
    return float(np.prod((b - a) * 1000))
