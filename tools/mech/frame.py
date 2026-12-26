"""What the hard-surface characters share: skeleton, hands, ribbed and cloth bodies, cable work, idle and export."""
import os
import numpy as np
import fbx_writer
from kit import Mech
from hard import Chart, Maker, norm, vec, unit
from motion import bake as bake_motion

SIDES = ((1, 'L'), (-1, 'R'))
FINGERS = ('index', 'middle', 'ring', 'pinky')
TWO = 2 * np.pi
COLOURS = {'white': (.50, .515, .54), 'black': (.024, .026, .030), 'dark': (.052, .055, .062), 'steel': (.24, .25, .27), 'chrome': (.52, .54, .57), 'orange': (.60, .165, .012), 'grey': (.26, .275, .30),
           'cloth': (.10, .10, .10), 'glow': (1, .42, .08)}


class Rig:
    """A character in the making. joints: places on the left side and the middle, see skeleton()."""

    def __init__(self, name, seed=5, colours=None):
        self.name, self.m, self.K = name, Mech(name), Maker(seed=seed)
        self.C, self.L = self.K.body['C'], self.K.body['L']
        self.rng = np.random.default_rng(seed + 100)
        self.colours = {**COLOURS, **(colours or {})}
        self.plate = self.K.plate

    # ------------------------------------------------------------ bones
    def skeleton(self, spine, shoulder, elbow, wrist, hip, knee, ankle, ball, toe, hand=1.0, out=(1, .1, 0), clavicle=None, curl=1.0):
        """spine: seven points from pelvis to the top of the head."""
        m, V = self.m, [vec(*p) for p in spine]
        m.bone('root', None, (0, 0, 0), (0, 0, 1))
        names = ['pelvis', 'spine_01', 'spine_02', 'chest', 'neck', 'head']
        for i, n in enumerate(names):
            m.bone(n, names[i - 1] if i else 'root', V[i], V[i + 1], (0, 0, 1))
        j = self.j = {k: vec(*v) for k, v in dict(SH=shoulder, EL=elbow, WR=wrist, HIP=hip, KN=knee, AN=ankle, BA=ball, TO=toe).items()}
        # the hand: d along it, o out of its back, f towards the thumb
        d = norm(j['WR'] - j['EL'])
        d = norm(d * .6 + vec(0, -1, .1) * .4)
        o = norm(np.asarray(out, float) - d * np.dot(out, d))
        f = np.cross(d, o)
        if f[2] < 0:
            f = -f
        s = self.hand = hand
        W = j['WR']
        self.hd = d, o, f
        self.fing = {}
        for n, off, l in zip(FINGERS, (.063, .021, -.022, -.063), (.205, .220, .210, .178)):
            a = W + (d * .150 + f * off + o * .012) * s
            q = off * .1
            self.fing[n] = [a, a + (d * l * .42 + o * .006 + f * q) * s, a + (d * l * .76 - o * .034 * curl + f * q) * s, a + (d * l * .92 - o * .098 * curl + f * q) * s]
        a = W + (d * .070 + f * .080 - o * .012) * s
        self.thumb = [a, a + (d * .078 + f * .050 - o * .026) * s, a + (d * .150 + f * .052 - o * .070) * s]
        for sg, S in SIDES:
            x = vec(sg, 1, 1)
            c = vec(*(clavicle or (j['SH'][0] * .25, V[4][1], V[4][2])))
            for n, p, a, b in (('clavicle_', 'chest', c, j['SH']), ('upperarm_', 'clavicle_' + S, j['SH'], j['EL']), ('lowerarm_', 'upperarm_' + S, j['EL'], W), ('hand_', 'lowerarm_' + S, W, W + d * .15 * s)):
                m.bone(n + S, p, a * x, b * x)
            for n in FINGERS:
                for i in range(3):
                    m.bone('%s_%02d_%s' % (n, i + 1, S), 'hand_' + S if i == 0 else '%s_%02d_%s' % (n, i, S), self.fing[n][i] * x, self.fing[n][i + 1] * x)
            for i in range(2):
                m.bone('thumb_%02d_%s' % (i + 1, S), 'hand_' + S if i == 0 else 'thumb_01_' + S, self.thumb[i] * x, self.thumb[i + 1] * x)
            for n, p, a, b, h in (('thigh_', 'pelvis', 'HIP', 'KN', (0, 0, 1)), ('calf_', 'thigh_' + S, 'KN', 'AN', (0, 0, 1)), ('foot_', 'calf_' + S, 'AN', 'BA', (0, 1, 0)), ('toe_', 'foot_' + S, 'BA', 'TO', (0, 1, 0))):
                m.bone(n + S, p, j[a] * x, j[b] * x, h)
        return j

    def chain(self, bones, sides=('',)):
        """Bones for any other body. bones: (name, parent, at, to, hint); with sides L and R, '*' in a name becomes the side."""
        for S in sides:
            x = vec(-1 if S == 'R' else 1, 1, 1)
            for n, p, a, b, *h in bones:
                self.m.bone(n.replace('*', S), p and p.replace('*', S), vec(*a) * x, vec(*b) * x, h[0] if h else (0, 1, 0))

    # ------------------------------------------------------------ bodies
    def core(self, part, chart, t0, t1, grow, w, rows=10, sides=20, mat='black', rib=.008):
        """A dark ribbed body. w: a bone, or a function from t to weights."""
        w = (lambda b: (lambda t: [(b, 1.0)]))(w) if isinstance(w, str) else w
        a = np.arange(sides) * TWO / sides
        T, up = [], []
        S = np.linspace(t0, t1, rows * 2)
        for t, q in zip(S, S[1:]):
            T += [t, t + (q - t) * .62, t + (q - t) * .66, t + (q - t) * .96]
            up += [grow, grow, grow - rib, grow - rib]
        T, up = T[:-2], up[:-2]
        part.loft([chart.at(a, np.full(sides, t), g) for t, g in zip(T, up)], mat, [w(t) for t in T for _ in range(sides)], smooth=.8)

    def cloth(self, part, chart, t0, t1, w, grow=0.0, depth=.010, rows=44, sides=48, slant=.6, pull=(), mat='cloth', count=5, seed=0):
        """Fabric with folds. pull: heights where it bunches up (joints, hems)."""
        w = (lambda b: (lambda t: [(b, 1.0)]))(w) if isinstance(w, str) else w
        rng = np.random.default_rng(seed + 31)
        a, T = np.arange(sides) * TWO / sides, np.linspace(t0, t1, rows)
        A, Q = np.meshgrid(a, T)
        H = np.zeros_like(A)
        for k in range(count):
            n, f = rng.integers(1, 4), rng.uniform(22, 60)
            wave = np.sin(n * A * rng.choice([-1, 1]) + f * Q * (1 if k % 2 else slant) + 1.3 * np.sin(A * 2 + rng.uniform(0, 6)) + rng.uniform(0, 6))
            where = .5 + .5 * np.sin(A * rng.integers(1, 3) + Q * rng.uniform(4, 11) + rng.uniform(0, 6))
            H += (1 - np.abs(wave)) ** 2.2 * where  # sharp crests, wide valleys
        H /= count * .32
        gain = .35 + sum(np.exp(-((Q - p) / .085) ** 2) for p in pull)
        P = chart.at(A, Q, grow + H * depth * np.minimum(gain, 1.6))
        n0 = len(part.N)
        F = [[i * sides + j, i * sides + (j + 1) % sides, (i + 1) * sides + (j + 1) % sides, (i + 1) * sides + j] for i in range(rows - 1) for j in range(sides)]
        V = P.reshape(-1, 3)
        c = V.mean(0)
        q = F[len(F) // 2]
        if np.cross(V[q[1]] - V[q[0]], V[q[2]] - V[q[0]]) @ (V[q[0]] - self.K.centre(chart, T[rows // 2])) < 0:
            F = [f[::-1] for f in F]
        part.add(V, F, None, mat, [w(t) for t in T for _ in range(sides)], smooth=.35)

    def strands(self, part, chart, angles, t0, t1, grow, w, r=(.007, .013), n=9, mats=('steel', 'dark', 'chrome', 'orange', 'dark', 'steel', 'steel', 'dark', 'orange'), sway=.06, clamps=3, sides=7):
        """Cables and rods that follow a body, with clamps and small blocks on them."""
        rng = self.rng
        w = (lambda b: (lambda t: [(b, 1.0)]))(w) if isinstance(w, str) else w
        e = abs(t1 - t0) * .06
        for a in angles:
            rad = rng.uniform(*r)
            T = np.linspace(t0 + rng.uniform(0, e), t1 - rng.uniform(0, e), n)
            an = np.radians(a) + sway * np.sin(T * rng.uniform(6, 14) + rng.uniform(0, 6))
            P = chart.at(an, T, grow + rng.uniform(-.004, .007))
            part.tube(P, rad, str(rng.choice(mats)), 'x', sides)
            part.W[-n * sides:] = [w(t) for t in T for _ in range(sides)]
            for _ in range(rng.poisson(clamps)):
                k = int(rng.integers(1, n - 1))
                d, out = norm(P[k + 1] - P[k - 1]), norm(P[k] - self.K.centre(chart, T[k]))
                b = max(w(T[k]), key=lambda q: q[1])[0]
                kind = rng.random()
                if kind < .45:
                    l = rng.uniform(.016, .035)
                    part.lathe(P[k], d, [(0, rad, 'dark'), (0, rad * 1.5, 'steel'), (l, rad * 1.5, 'steel'), (l, rad, 'dark')], b, 8)
                elif kind < .82:
                    part.block(P[k] + out * rad * .4, d, out, (rng.uniform(.022, .045), rad * 1.5, rad * 2.6), str(rng.choice(['steel', 'dark', 'chrome', 'dark'])), b)
                else:
                    part.block(P[k] + out * rad * .4, d, out, (.020, rad * 1.7, rad * 2.2), 'orange', b)

    def greebles(self, part, chart, bone, n, angles, t, grow=0.0, size=(.03, .07), mats=('steel', 'dark', 'dark', 'chrome')):
        """Small blocks and buttons scattered over a body."""
        rng = self.rng
        for _ in range(n):
            a, q = np.radians(rng.uniform(*angles)), rng.uniform(*t)
            p, o = chart.at(a, q, grow), None
            o = norm(p - self.K.centre(chart, q))
            up = chart.turn[:, 1] if chart.axis == 'y' else vec(0, 1, 0)
            if rng.random() < .7:
                l = rng.uniform(*size)
                part.block(p - o * .006, up if rng.random() < .6 else np.cross(up, o), o, (l, rng.uniform(.014, .030), l * rng.uniform(.35, .8)), str(rng.choice(mats)), bone)
            else:
                part.disc(p - o * .006, o, rng.uniform(.014, .026), bone, .026, str(rng.choice(['orange', 'steel', 'steel'])), 12)

    def cross(self, part, at, axis, r, bone, depth=.03):
        """A joint cover with a cross in an orange ring."""
        ax = norm(axis)
        part.lathe(at, ax, [(0, r * 1.12, 'dark'), (depth, r * 1.12, 'steel'), (depth, r, 'orange'), (depth * 1.12, r * .96, 'orange'), (depth * 1.12, r * .82, 'black'), (depth * .8, r * .80, 'black'), (depth * .8, 0, 'black')], bone, 24)
        u = norm(np.cross(ax, [0, 1, 0] if abs(ax[1]) < .9 else [1, 0, 0]))
        v = np.cross(ax, u)
        for q in (norm(u + v), norm(u - v)):
            part.block(at + ax * depth * .8, q, ax, (r * 1.7, depth * .34, r * .24), 'orange', bone, .1)

    def joint(self, at, r, wide, bone, axis=(1, 0, 0), ring='orange', part=None):
        """A drum with a disc on both ends."""
        L, ax, at = part or self.L, norm(axis), vec(*at)
        L.lathe(at - ax * wide / 2, ax, [(0, 0, 'dark'), (0, r * .92, 'steel'), (wide, r * .92, 'steel'), (wide, 0, 'dark')], bone, 22)
        for q in (1, -1):
            L.disc(at + ax * q * wide * .46, ax * q, r, bone, min(.05, r * .6), ring, 24)

    def cap(self, at, r, mat, bone='clavicle_L', axis=(0, 1, 0)):
        """A round hatch that closes the top of a shell."""
        self.L.lathe(vec(*at), axis, [(-.02, r, mat), (r * .10, r * .97, mat), (r * .24, r * .78, mat), (r * .30, r * .52, 'dark'), (r * .26, r * .48, 'dark'), (r * .26, r * .40, mat), (r * .34, r * .34, mat), (r * .34, 0, mat)], bone, 24)

    def paw(self, at, bone, parent, colour, size=1.0, toes=(-1, 0, 1), spread=.26, reach=.27):
        """Blade toes that fan out from the ball of the foot."""
        at, L, s = vec(*at), self.L, size
        for k in toes:
            d = norm(vec(np.sin(k * spread), 0, np.cos(k * spread)))
            a = at + vec(k * .052 * s, 0, 0)
            up = vec(0, 1, 0)
            R3 = np.stack([np.cross(up, d), up, d], 1)
            c = Chart([(-.05 * s, 0, -.030 * s, .036 * s, .036 * s, .046 * s, .034 * s, 2.5), (.06 * s, 0, -.036 * s, .041 * s, .041 * s, .044 * s, .034 * s, 2.6), (reach * .68 * s, 0, -.052 * s, .031 * s, .031 * s, .030 * s, .026 * s, 2.5),
                       (reach * s, 0, -.072 * s, .012 * s, .012 * s, .012 * s, .012 * s, 2.3)], 'z', move=a, turn=R3)
            self.plate('Toe%s%d' % (parent[:2].title(), k + 2), bone, c, [(0, .028 * s), (56, .028 * s), (88, .062 * s), (84, reach * .66 * s), (54, reach * .92 * s), (0, reach * .96 * s)], 'a', half=True, lift=.010 * s, flat=.3, thick=.014, facet=(.009 * s, .007 * s), marks=.3,
                       colour=colour, seams=[[(-110, reach * .5 * s), (-20, reach * .45 * s), (20, reach * .45 * s), (110, reach * .5 * s)]], steps=False)
            t = np.arange(14) * TWO / 14
            L.loft([c.at(t, np.full(14, q), -.003) for q in np.linspace(-.04, reach * .985, 8) * s], 'dark', bone, smooth=.6)
            L.lathe(a + vec(0, -.022 * s, 0) - R3[:, 0] * .040 * s, R3[:, 0], [(0, 0, 'steel'), (0, .030 * s, 'chrome'), (.080 * s, .030 * s, 'chrome'), (.080 * s, 0, 'steel')], bone, 16)

    # ------------------------------------------------------------ hands
    def link(self, a, b, up, w, h, bone, tip=False, skin=('chrome', 'steel', 'dark'), joint='chrome'):
        L = self.L
        d = b - a
        l = np.linalg.norm(d)
        x = d / l
        u = norm(up - x * np.dot(up, x))
        z = np.cross(x, u)

        def ring(t, k):
            e = .32
            o = [(1, 1 - 2 * e), (1 - 2 * e, 1), (2 * e - 1, 1), (-1, 1 - 2 * e), (-1, 2 * e - 1), (2 * e - 1, -1), (1 - 2 * e, -1), (1, 2 * e - 1)]
            return np.array([a + x * l * t + z * w * k * p + u * h * k * q for p, q in o])
        T = [(.10, .74), (.16, 1.0), (.50, 1.04), (.54, .92), (.82, .90), (.92, .68)] if not tip else [(.10, .74), (.16, 1.0), (.55, .95), (.60, .84), (.88, .62), (1.0, .28)]
        L.loft([ring(*q) for q in T], [skin[0] if f // 8 == 1 else skin[1] if f // 8 in (3, 4) else skin[2] for f in range(40)] + [skin[2]] * 2, bone, smooth=.9)
        L.lathe(a - z * w * 1.02, z, [(0, 0, 'steel'), (0, h * .55, 'black'), (.0015, h * .55, 'black'), (.0015, h * .98, joint), (w * 2.04 - .0015, h * .98, joint), (w * 2.04 - .0015, h * .55, 'black'), (w * 2.04, h * .55, 'steel'), (w * 2.04, 0, 'steel')], bone, 14)
        L.block(a + x * l * .33 + u * h * .92, x, u, (l * .34, h * .30, w * 1.25), skin[1], bone)

    def make_hand(self, finger=.0195, skin=('chrome', 'steel', 'dark'), joint='chrome', plate=True, **kw):
        """Palm, knuckles, fingers and the plate on the back."""
        s, L, (d, o, f), W = self.hand, self.L, self.hd, self.j['WR']
        for n in FINGERS:
            p = self.fing[n]
            r = finger * s * (.88 if n == 'pinky' else 1)
            for i in range(3):
                self.link(p[i], p[i + 1], o, r * (1 - .07 * i), r * (1.02 - .08 * i), '%s_%02d_L' % (n, i + 1), i == 2, skin, joint)
            q = W + (p[0] - W) * .35
            L.tube([q, (q + p[0]) / 2 - o * .008 * s, p[0]], .010 * s, 'dark', 'hand_L', 6)
            L.piston(q + o * .014 * s, p[0] + o * .010 * s, .009 * s, 'hand_L', 'steel', sides=10)
        T = self.thumb
        self.link(T[0], T[1], f, finger * 1.08 * s, finger * 1.08 * s, 'thumb_01_L', False, skin, joint)
        self.link(T[1], T[2], f, finger * s, finger * .95 * s, 'thumb_02_L', True, skin, joint)
        L.piston(W + (d * .02 + f * .03) * s, T[0], .012 * s, 'hand_L', 'steel')
        palm = self.palm = Chart.along(W, W + d * .16 * s, [(t * s, 0, 0, a * s, b * s, c * s, c * s, 2.6) for t, a, b, c in ((-.01, .034, .034, .092), (.07, .046, .042, .088), (.17, .044, .044, .062))], f)
        # side of this chart points away from or towards the back of the hand
        sg = 1 if palm.turn[:, 0] @ o > 0 else -1
        self.core(L, palm, .0, .165 * s, -.010 * s, 'hand_L', 3, 14, 'dark', .004)
        if plate:
            g = lambda P: [(a * sg, t * s) for a, t in P]
            opt = dict(lift=.018, thick=.018, facet=(.010, .006), holes=[('panel', g([(66, .112), (112, .112), (110, .07), (68, .07)]), .004)])
            opt.update(kw)
            self.plate('HandBack', 'hand_L', palm, g([(42, .098), (58, .148), (122, .148), (138, .098), (136, .012), (90, -.010), (44, .012)]), 'a', **opt)

    # ------------------------------------------------------------ idle and export
    def move(self, p, amount=1.0):
        wave = lambda n=1, off=0.0: np.sin(n * p - off)
        k = amount
        look = 11 * np.tanh(2.2 * wave(1, .5)) / np.tanh(2.2)
        out = {'pelvis': (.3 * k * wave(2, .3), .7 * k * wave(1, .2), .6 * k * wave(1)), 'spine_01': (.5 * k * wave(2), .4 * k * wave(1, .3), -.4 * k * wave(1)), 'spine_02': (.7 * k * wave(2, .1), .5 * k * wave(1, .4), -.4 * k * wave(1)),
               'chest': (-1.3 * k * wave(2, .3), .5 * k * wave(1, .5), 0), 'neck': (.8 * wave(2, .6), look * .4, 0), 'head': (1.2 * wave(1, 1.6), look * .6, 1.0 * wave(1, .9))}
        for s, S in SIDES:
            out['clavicle_' + S] = (0, 0, 1.2 * k * s * wave(2, .45))
            out['upperarm_' + S] = (1.4 * k * wave(1, .9 + .5 * s), 0, s * (.8 + .8 * wave(2, .8)) * k)
            out['lowerarm_' + S] = (-1.6 - 1.6 * k * wave(1, 1.4 + .5 * s), 0, 0)
            out['hand_' + S] = (1.5 * wave(1, 1.9 + .5 * s), 0, 0)
            for i, f in enumerate(FINGERS):
                for q in (1, 2, 3):
                    out['%s_%02d_%s' % (f, q, S)] = (0, 0, -s * (3 + 3 * wave(2, 1.2 + .4 * i + .3 * s)))
        return out

    def export(self, here, preview=False, sink=.009, amount=1.0, look=None, move=None, planted=(('thigh_', 'calf_', 'foot_'),)):
        cm, bones, m, K = 100.0, [], self.m, self.K
        K.finish()
        for b in m.bones:
            if b['parent'] < 0:
                pre, at = b['rot'], b['at']
            else:
                q = m.bones[b['parent']]
                pre, at = q['rot'].T @ b['rot'], q['rot'].T @ (b['at'] - q['at'])
            bones.append(dict(name=b['name'], parent=b['parent'], t=at * cm, pre=pre))
        out = os.path.join(here, '..', 'export')
        os.makedirs(out, exist_ok=True)
        if preview:
            mats = {k: dict(color=c, shininess=30, specular=.4) for k, c in self.colours.items()}
            for i, p in enumerate(K.plates):
                c = tuple(np.array(p.colour or K.base) * (p.tint if p.tint > .7 else p.tint * .75))
                key = 'plate_%02x%02x%02x' % tuple(int(255 * x) for x in c)
                mats[key] = dict(color=c, shininess=30, specular=.4)
                p.st, p.mat = p.D[np.concatenate(p.F)], key
            for b in [p.parts for p in K.plates] + list(K.body.values()):
                b.st, b.mats = np.zeros((len(b.N), 2)), b.M
        else:
            import paint
            mats = paint.paint(K, self.colours, os.path.join(out, 'textures'), 'T_' + self.name)
            mats['M_Glow'].update(look or {})
        other = lambda b: b[:-2] + '_R' if b.endswith('_L') else b
        meshes = []

        def add(name, V, F, N, st, mt, W, s):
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
            meshes.append(fbx_writer.Mesh(name, V, [list(map(int, f)) for f in F], N, st, mt, w))
        for p in K.plates:
            for s, tag in ((1, '_L'), (-1, '_R')) if p.mirror else ((1, ''),):
                q, n = p.parts, len(p.V)
                V, F = np.vstack([p.V] + ([q.V] if q.F else [])), list(p.F) + [[n + i for i in f] for f in q.F]
                N, st = np.vstack([p.N] + ([q.N] if q.F else [])), np.vstack([p.st] + ([q.st] if q.F else []))
                add('Armor_' + p.name + tag, V, F, N, st, [p.mat] * len(p.F) + list(q.mats if q.F else []), [[(p.bone, 1.0)]] * len(V), s)
        for k, b in K.body.items():
            for s, tag in ((1, ''),) if k == 'C' else ((1, '_L'), (-1, '_R')):
                add('Body_Inside' + tag, b.V, b.F, b.N, b.st, b.mats, b.W, s)
        shift = lambda p: vec(.014 * np.sin(p), .006 * np.sin(2 * p) - sink, .005 * np.sin(p - .9))
        clip = bake_motion(m, move or (lambda p: self.move(p, amount)), shift, [tuple(n + S for n in q) for q in planted for _, S in SIDES])
        clip['pos'] = {k: v * cm for k, v in clip['pos'].items()}
        used = {x for q in meshes for x in q.mats}
        path = os.path.join(out, 'SK_%s.fbx' % self.name)
        fbx_writer.write(path, bones, meshes, {k: v for k, v in mats.items() if k in used}, [clip])
        t = lambda q: sum(len(f) - 2 for f in q.polys)
        a, b = sum(t(q) for q in meshes if q.name.startswith('Armor')), sum(t(q) for q in meshes if q.name.startswith('Body'))
        print('%s: %d meshes, %d bones, %d triangles (%d armour, %d inside), %.1f MB' % (self.name, len(meshes), len(bones), a + b, a, b, os.path.getsize(path) / 1e6))
