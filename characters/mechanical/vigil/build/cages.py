"""Vigil as quad cages for Blender: run through tools/cages.py. Shapes and marks come from build.py next to this file."""
import os
import numpy as np
import cages as c
import sculpt
from sculpt import Loft, Piece, disc, frame, smin, step, weigh

d = c.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build.py'))
P = {p.name: p for p in d.pieces}
index = d.m.index
names = [b['name'] for b in d.m.bones]
SH, EL, WR, HA, HIP, KN, AN, BA, TO = d.SH, d.EL, d.WR, d.HA, d.HIP, d.KN, d.AN, d.BA, d.TO


def skin(bone):
    return lambda V: [[(names[b], x) for b, x in w] for w in weigh(np.asarray(V, np.float32), bone, index)]


def marks(name):
    p = P[name]
    out = []
    for m in p.marks:
        out.append(dict(kind=m.kind, pts=m.pts.astype(float).round(5).tolist(), M=m.M.astype(float).tolist(), n=m.n.astype(float).tolist(), w=float(m.w), depth=float(m.depth),
                        past=float(p.centre @ m.n if m.past is None else m.past), color=list(m.color) if m.color else None, twin=isinstance(m, d.Twin)))
    return out


def plate(name, cell=.022, half=False, trim=False, thick=None):
    """An armour plate from its outline: a quad patch, laid on the surface, with loops on the crests."""
    p = P[name]
    fn = p.fn
    sculpt.PLATES.clear()
    fn(np.zeros((1, 3), np.float32))
    parts = getattr(fn, 'parts', None) or (sculpt.PLATES[-1] if sculpt.PLATES else None)
    if parts is None:  # hidden inside both(...)
        parts = next(x.cell_contents.parts for x in fn.__closure__ if hasattr(x.cell_contents, 'parts'))
    k, top = parts['outline'], parts['top']
    q = c.clip_half(k.pts.astype(float)) if half else k.pts.astype(float)
    G, worst = c.patch(q, cell)
    O = G.reshape(-1, 2) @ k.M + k.n * (.20 if abs(k.n[0]) > .9 and k.past > .15 else 0)  # from inside the body outwards
    r, _ = c.shoot(top, O, k.n[None].astype(float), .45, 300)
    ok = np.isfinite(r)
    if not ok.all():
        from scipy.interpolate import NearestNDInterpolator
        r = np.where(ok, r, NearestNDInterpolator(G.reshape(-1, 2)[ok], r[ok])(G.reshape(-1, 2)))
    Q = (O + k.n * r[:, None]).reshape(*G.shape[:2], 3)
    ops = parts['ops']
    if trim:  # lead the edge around the arm instead of cutting it off afterwards
        hole = lambda P: d.armhole(P) - .005
        V = Q.reshape(-1, 3)
        for _ in range(12):
            V = V - c.slope(hole, V) * np.minimum(hole(V.astype(np.float32)), 0)[:, None]
            V = c.stick(top, V, 1)
        Q = V.reshape(Q.shape)
        m, n = Q.shape[:2]
        for _ in range(10):  # and spread the loops behind it evenly
            Q[1:-1, 1:-1] = (Q[:-2, 1:-1] + Q[2:, 1:-1] + Q[1:-1, :-2] + Q[1:-1, 2:]) / 4
        Q = c.stick(top, Q.reshape(-1, 3)).reshape(m, n, 3)
    Q, cr = c.crease(Q, False, top, ops)
    if half:
        near = np.abs(G[..., 0]) < 1e-5
        Q[near, 0] = 0
    rim = []
    flat = G.reshape(-1, 2)
    for i, a in enumerate(q):
        e, f = c.norm(q[i - 1] - a), c.norm(q[(i + 1) % len(q)] - a)
        turn = np.degrees(np.arccos(np.clip(-(e @ f), -1, 1)))
        if turn > 18 and not (half and a[0] < 1e-5):
            rim.append((int(np.linalg.norm(flat - a, axis=1).argmin()), .9 if turn > 45 else .6))
    bone = p.bone if isinstance(p.bone, str) else max(p.bone, key=lambda b: -np.linalg.norm((np.array(b[1]) + np.array(b[2]))[1] / 2 - Q[..., 1].mean()))[0]
    c.grid(name[6:], Q, False, None, skin(bone), mirror=p.mirror or half, half=half, thick=thick or min(parts['thick'], .018), bevel=.0022, creases=cr, corners=rim, marks=marks(name), facing=k.n)
    print('%-14s %2d x %-2d quads, worst corner %.2f, %d creased edges' % (name[6:], G.shape[0] - 1, G.shape[1] - 1, worst, len(cr)))


# grid() needs a direction for flat patches: teach it
_grid = c.grid


def grid(name, Q, closed, f, weights, facing=None, **k):
    if f is None:
        V, F = Q.reshape(-1, 3), c.quads(*Q.shape[:2], closed)
        return c.add(name, V, c.outwards(V, F, facing=facing), weights(V), **k)
    return _grid(name, Q, closed, f, weights, **k)


c.grid = grid


def surface(name, piece, Q, closed, f, ops=(), **k):
    Q, cr = c.crease(Q, closed, f, ops) if ops else (Q, [])
    k = {'mirror': True, 'thick': .010, 'bevel': .0022, **k}
    g = c.grid(name, Q, closed, f, skin(P[piece].bone), creases=cr, marks=marks(piece) if k.pop('marked', True) else [], **k)
    print('%-14s %2d x %-2d quads, %d creased edges' % (name, Q.shape[0] - 1, Q.shape[1] - (0 if closed else 1), len(cr)))
    return g


def solid(name, bone, *bodies, **k):
    V, F = c.join(*bodies)
    return c.add(name, V, F, skin(bone)(V), **{'mirror': True, 'smooth': 0, 'bevel': .002, **k})


both = d.both
# ---------------------------------------------------------------- head: one long mask over the crown, a plate on each side
HC, HR = np.asarray(d.HC, float), np.asarray(d.HR, float)
W = lambda q: np.asarray(q, float) @ HR + HC  # head space to world
skull = d.mask.__closure__ and d.mask
front = [(.122, -.200), (.114, -.138), (.102, -.092), (.080, -.050), (.052, -.008), (.030, .032), (.010, .066), (-.020, .080), (-.044, .092), (-.092, .074), (-.118, .036), (-.124, -.020), (-.122, -.075), (-.120, -.110)]
ang = np.unwrap(np.arctan2([y for z, y in front], [z for z, y in front]))
rad = np.hypot(*np.array(front).T)
rows, cols = 26, 5
al = np.linspace(np.radians(-60), np.radians(203), rows + 1)
G = np.zeros((rows + 1, cols + 1, 3))
for i, a in enumerate(al):
    rb = np.interp(a, ang, rad)
    b = np.radians(np.linspace(0, 86, 60))
    D = np.stack([np.sin(b), np.cos(b) * np.sin(a), np.cos(b) * np.cos(a)], 1)
    r, _ = c.shoot(d.skull, np.repeat(HC[None], len(b), 0), D @ HR)
    r = np.interp(np.arange(len(r)), np.flatnonzero(np.isfinite(r)), r[np.isfinite(r)])
    rho = r * np.cos(b)
    k = np.flatnonzero(rho < rb)
    e = b[k[0]] if len(k) else b[-1]
    if len(k) and k[0]:
        e = np.interp(rb, [rho[k[0]], rho[k[0] - 1]], [b[k[0]], b[k[0] - 1]])
    e = max(e, np.radians(8))
    t = np.linspace(0, e, cols + 1)
    G[i] = W(np.stack([np.sin(t), np.cos(t) * np.sin(a), np.cos(t) * np.cos(a)], 1) * np.interp(t, b, r)[:, None])
for _ in range(2):  # calm the rim
    G[1:-1, -1] = (G[:-2, -1] + 2 * G[1:-1, -1] + G[2:, -1]) / 4
surface('Mask', 'Armor_Helmet', G, False, d.skull, half=True, thick=.008)
c.OUT[-1]['corners'] = [((rows + 1) * (cols + 1) - 1, .8), (cols, .8)]
side = [(-.036, .052), (-.014, .026), (-.003, -.018), (.011, -.066), (.036, -.116), (.048, -.150), (.000, -.128), (-.052, -.092), (-.104, -.062), (-.116, -.014), (-.110, .030), (-.086, .064), (-.056, .076)]
q = np.array(d.hs(*side), float)
ax = np.array(d.HS, float)
g2, worst = c.patch(q, .019)
O = g2.reshape(-1, 2) @ ax[:2]
r, _ = c.shoot(lambda P: d.skull(P) - .010, O, ax[2][None], .25, 300)
r = np.where(np.isfinite(r), r, np.nanmedian(r))
Q = (O + ax[2] * r[:, None]).reshape(*g2.shape[:2], 3)
c.grid('Cheek', Q, False, None, skin('head'), facing=ax[2], mirror=True, thick=.010, bevel=.0022, marks=[m for m in marks('Armor_Helmet') if m['twin'] and abs(m['n'][0]) > .5][1:], corners=[(int(np.linalg.norm(g2.reshape(-1, 2) - a, axis=1).argmin()), .6) for a in q[[0, 5]]])
c.OUT[-2]['marks'] = [m for m in c.OUT[-2]['marks'] if not (m['twin'] and abs(m['n'][0]) > .5) and not (m['kind'] == 'cut' and np.ptp(np.array(m['pts'])[:, 0]) > .09)]
print('Cheek', g2.shape, round(float(worst), 2))
jaw = W((0, -.176, .098))
V, F = c.block(jaw, (.026, .0065, .013), HR)
c.add('Jaw', V, F, skin('head')(V), smooth=0, bevel=.004)
line = np.array([p - np.array((.004, 0, 0)) for p in d.CH_LINE])
t = np.linspace(0, 1, 17)
line = np.stack([np.interp(t, np.linspace(0, 1, len(line)), line[:, k]) for k in range(3)], 1)
bits = [c.pipe(line, .0075), c.pipe(line + (0, .006, -.010), .0045), c.pipe(line + (-.002, -.006, .009), .0040)]
for y, z in ((.052, -.014), (.030, -.002), (.008, .008), (-.014, .015), (-.034, .024), (-.092, .050), (-.110, .064)):
    at, n = d.inside(y, z, .007)
    bits.append(c.block(at, (.0075, .0075, .0060), frame(n, (0, 1, -.5))))
solid('Channel_Parts', 'head', *bits, group='Inside', mat='Machine', bevel=.0012)
eyes, rims = [], []
for at, n, r in d.EYES:
    rims.append(c.drum(at - n * .020, at - n * .001, r, 16, r * .80, .003))
    eyes += [c.ringed(at - n * .0025, n, r * .56, r * .13), c.drum(at - n * .006, at - n * .002, r * .20, 8)]
solid('Eye_Housing', 'head', *rims, group='Inside', mat='Machine', bevel=.0008)
solid('Eye_Light', 'head', *eyes, group='Lights', mat='Glow', bevel=0)
solid('Ear', 'head', c.drum(W((.088, .004, -.052)), W((.133, .004, -.052)), .026, 16, .018, .006), mat='Machine')
# the head has a dark core, so nothing shows through the gaps
core = lambda P: d.skull(P) + .016
G, closed = c.sleeve(core, W((0, -.17, .05)), W((0, .19, -.01)), 9, 16, whole=True, t=(.02, .93))
surface('Head_Core', 'Armor_Helmet', G, closed, core, caps=(0, 1), mirror=False, thick=0, bevel=0, group='Inside', mat='Machine', smooth=1, marked=False)

# ---------------------------------------------------------------- neck and collar
z = np.linspace(0, 1, 29)
rings = []
for i, t in enumerate(z):
    y = 1.69 + .30 * t
    r = np.interp(t, [0, .35, .62, 1], [.122, .098, .084, .078]) + (.0035 if i % 2 else -.0035)
    a = np.arange(16) * 2 * np.pi / 16
    rings.append(np.stack([r * np.sin(a), np.full(16, y), -.015 + .025 * t + r * .92 * np.cos(a)], 1))
surface('Neck', 'Body_Neck', np.array(rings), True, d.neck, mirror=False, thick=0, bevel=0, group='Inside', mat='Rubber', smooth=1, marked=False)
G, _ = c.sleeve(both(d.collar), (0, 1.72, -.012), (0, 1.97, -.012), 5, 11, front=(0, 0, -1), t=(0, 1), arc=(0, 137), square=.30, soft=1.2)
surface('Collar', 'Armor_Collar', G, False, both(d.collar), half=True, thick=.014)
c.OUT[-1]['corners'] = [(11, .8), (len(c.OUT[-1]['V']) - 1, .8)]

# ---------------------------------------------------------------- chest, belly, back
for n, k in (('Wing', dict(cell=.024, trim=True)), ('Underwing', dict(cell=.020, trim=True)), ('Sternum', dict(cell=.017)), ('Shield', dict(cell=.018, half=True)), ('Abdomen', dict(cell=.019)), ('Flank', dict(cell=.019)),
             ('Lat', dict(cell=.020, trim=True)), ('Back', dict(cell=.026, trim=True)), ('Loin', dict(cell=.020)), ('Groin', dict(cell=.017, half=True)), ('Rump', dict(cell=.019))):
    plate('Armor_' + n, **k)
# the frame around the light: an outer and an inner loop with the same number of points
outer = np.array([(0, 1.704), (.018, 1.704), (.028, 1.690), (.0275, 1.660), (.0272, 1.630), (.027, 1.600), (.016, 1.574), (0, 1.574)])
inner = np.array([(0, 1.692), (.0095, 1.692), (.0125, 1.684), (.0105, 1.660), (.0105, 1.630), (.0120, 1.604), (.0095, 1.590), (0, 1.590)])
zs = lambda q, up: np.array([(x, y, c.shoot(d.trunk, np.array([[x, y, 0.]]), np.array([[0, 0, 1.]]), .4, 300)[0][0]) for x, y in q]) + (0, 0, up)
Q = np.array([zs(outer, .024), zs(outer * .62 + inner * .38, .036), zs(inner, .035), zs(inner, .012)])
Q[:, [0, -1], 0] = 0
V = Q.reshape(-1, 3)
c.add('Light_Frame', V, c.outwards(V, c.quads(4, 8), facing=(0, 0, 1)), skin('chest')(V), mirror=True, half=True, thick=.004, bevel=.0015, smooth=2, creases=[(k * 8 + i, k * 8 + i + 1, .8) for k in (1, 2) for i in range(7)])
mid = zs(np.array([(0, 1.64)]), .010)[0]
solid('Light_Bed', 'chest', c.block(mid + (0, 0, -.002), (.013, .056, .006)), mirror=False, group='Inside', mat='Machine')
solid('Light_Bars', 'chest', c.block(mid + (-.0045, 0, .006), (.0018, .040, .0022)), c.block(mid + (.0045, -.002, .006), (.0012, .028, .0022)), *[c.block(mid + (x, y, .005), (.0012, .0012, .0018)) for x, y in ((-.005, .046), (0, .044), (.005, .046), (-.006, -.046), (.005, -.045), (0, -.041))],
      mirror=False, group='Lights', mat='Glow', bevel=.0005)
solid('Collar_Lens', 'chest', c.drum((.118, 1.746, .082), (.127, 1.777, .119), .028, 16, .021, .003), group='Inside', mat='Machine')
spine = []
for y in np.linspace(1.300, 1.775, 11):
    zz = np.interp(y, [1.25, 1.38, 1.50, 1.65, 1.78], [-.118, -.112, -.126, -.160, -.158])
    spine.append(c.drum((0, y, zz + .010), (0, y - .002, zz - .020), .0215, 4, .011, .006))
solid('Spine', d.SPINE, *spine, mirror=False, bevel=.0025)

# the dark body underneath, cables along the waist and blocks of machinery
torso = lambda P: smin(d.trunk(P) + .008, d.ball(np.c_[np.abs(P[:, 0]), P[:, 1:]].astype(np.float32), (.075, 1.09, -.02), (.090, .095, .105)), .04)
G, _ = c.sleeve(torso, (0, .99, 0), (0, 1.85, -.008), 22, 10, t=(.02, .99), arc=(0, 180), whole=True)
G = np.vstack([G, [G[-1] * (.45, 1, .45) + (0, .006, 0)]])
surface('Torso', 'Body_Torso', G, False, torso, half=True, thick=0, bevel=0, group='Inside', mat='Machine', smooth=1, marked=False)
cables = []
for a, b, r in d.TORSO_RODS:
    a, b = np.array(a), np.array(b)
    t = np.linspace(0, 1, 7)[:, None]
    out = c.norm(((a + b) / 2) * (1, 0, 1))
    cables.append(c.pipe(a + (b - a) * t + out * np.sin(t * np.pi) * .008, r))
rng = np.random.default_rng(11)
for k in range(9):  # thin ones between them, in gentle waves
    a = np.radians(18 + k * 18 + rng.uniform(-4, 4))
    y = np.linspace(1.20, 1.60, 9)
    th = a + .16 * np.sin(np.linspace(0, 3.2, 9) + rng.uniform(0, 6))
    D = np.stack([np.sin(th), 0 * th, np.cos(th)], 1)
    r, _ = c.shoot(torso, np.stack([0 * y, y, 0 * y], 1), D)
    rr = rng.uniform(.0055, .0085)
    cables.append(c.pipe(np.stack([0 * y, y, 0 * y], 1) + D * (r + rr * .35)[:, None], rr))
solid('Torso_Cables', d.SPINE, *cables, group='Inside', mat='Cable', bevel=0, smooth=1)
blocks = [c.block(p, h, frame(ax)) for p, h, ax in d.TORSO_BLOCKS]
for y in np.arange(1.235, 1.60, .030):
    th = np.radians(rng.uniform(4, 18))
    while th < np.radians(176):
        w, h, up = rng.uniform(.007, .016), rng.uniform(.006, .013), rng.uniform(.002, .007)
        if rng.random() < .62:
            D = np.array([[np.sin(th), 0, np.cos(th)]])
            r, _ = c.shoot(torso, np.array([[0, y, 0.]]), D)
            at = np.array([0, y, 0]) + D[0] * r[0]
            blocks.append(c.block(at, (up, h, w), frame(slope0 if (slope0 := c.slope(torso, at[None])[0]) is not None else D[0], (0, 1, 0))))
        th += (w * 2 + rng.uniform(.004, .018)) / .13
solid('Torso_Machinery', d.SPINE, *blocks, group='Inside', mat='Machine', bevel=.0014)

# ---------------------------------------------------------------- belt
G, _ = c.sleeve(d.belt, (0, 1.17, 0), (0, 1.36, 0), 3, 16, t=(0, 1), arc=(0, 180), square=.55, soft=1.5)
ring = lambda P: d.belt(P)
surface('Belt', 'Armor_Belt', G, False, ring, half=True, thick=.014, marked=False)
solid('Belt_Buckle', 'pelvis', c.block((0, 1.222, .152), (.062, .031, .020)), mirror=False, bevel=.006, marks=[m for m in marks('Armor_Belt') if m['kind'] != 'glow' and max(abs(np.array(m['pts'])[:, 0])) < .06 and m['n'][2] > .5])
solid('Belt_Bolts', 'pelvis', c.drum((.092, 1.228, .115), (.098, 1.228, .163), .027, 16, .016, .003), c.drum((.180, 1.276, .011), (.226, 1.279, .012), .036, 16, .024, .004), bevel=.003)

# ---------------------------------------------------------------- legs
def limb(name, piece, lofts, rows, segs, rib=(), **k):
    """Rings along a chain of lofts, with bellows between the given heights."""
    G = []
    a = np.arange(segs) * 2 * np.pi / segs
    for L, (t0, t1), n in zip(lofts, *rows):
        for t in np.linspace(t0, t1, n):
            R = [np.interp(t, L.t, L.r[:, i]) for i in range(4)]
            y = (L.at(t, 0, 0))[1]
            s = next((h for lo, hi, h in rib if lo < y < hi), 0) * (1 if len(G) % 2 else -1)
            G.append([L.at(t, (R[0] if np.cos(x) > 0 else R[1]) * np.cos(x) * (1 + s / .055), (R[2] if np.sin(x) > 0 else R[3]) * np.sin(x) * (1 + s / .055)) for x in a])
    return surface(name, piece, np.array(G, float), True, lofts[0], thick=0, bevel=0, group='Inside', smooth=1, marked=False, mat='Rubber', **k)


limb('Leg_Core', 'Body_Leg', (d.leg, d.shank), (((0, .98), (.03, 1.04)), (28, 26)), 12, rib=((.60, .76, .003), (.10, .22, .003)))
for o in (c.OUT[-1],):  # rings are listed around the first loft only, so turn the lower ones by their own axis
    V = np.array(o['V'])
    F = []
    for q in o['F']:
        m = V[q].mean(0)
        t = (HIP[1] - m[1]) / (HIP[1] - KN[1])
        axis = HIP + (KN - HIP) * t if t < 1 else KN + (AN - KN) * ((KN[1] - m[1]) / (KN[1] - AN[1]))
        F.append(q if np.cross(V[q[2]] - V[q[0]], V[q[3]] - V[q[1]]) @ (m - axis) > 0 else q[::-1])
    o['F'] = F
solid('Leg_Joints', 'calf_L', *[c.drum(KN + (s * .040, 0, -.004), KN + (s * .080, 0, -.004), .043, 16, .028, .005) for s in (-1, 1)], group='Inside', mat='Machine')
solid('Ankle_Joint', 'foot_L', c.drum(AN + (-.056, 0, 0), AN + (.056, 0, 0), .038, 16), group='Inside', mat='Machine')
solid('Leg_Cables', d.LEG, *[c.pipe([KN + (s * .040, .11, -.052), KN + (s * .042, .05, -.066), KN + (s * .042, 0, -.070), KN + (s * .040, -.05, -.068), KN + (s * .034, -.10, -.058)], .011) for s in (-1, 1)], group='Inside', mat='Cable', bevel=0, smooth=1)
f = P['Armor_Thigh'].fn
G, closed = c.sleeve(f, HIP + (0, .10, 0), KN, 9, 16, t=(-.05, 1.05), soft=.8)
surface('Thigh', 'Armor_Thigh', G, closed, f, f.ops, thick=.012)
f = P['Armor_Knee'].fn
G, closed = c.band(f, KN + (.002, .062, .010), KN + (.006, -.145, .018), 6, 6, (0, 0, 1))
surface('Knee', 'Armor_Knee', G, closed, f, d.knee_form.ops)
f = P['Armor_Shin'].fn
G, closed = c.band(f, KN, AN, 9, 6, (0, 0, 1), t=(0, 1))
surface('Shin', 'Armor_Shin', G, closed, f, d.shin_form.ops)
f = P['Armor_Calf'].fn
G, closed = c.band(f, KN, AN, 7, 7, (.25, 0, -1), t=(.08, .78))
surface('Calf', 'Armor_Calf', G, closed, f, d.calf_form.ops)
f = P['Armor_Cuff'].fn
G, closed = c.sleeve(f, (.200, .270, -.022), (.210, .095, -.018), 4, 16, t=(-.1, 1.1), soft=.8)
surface('Ankle_Cuff', 'Armor_Cuff', G, closed, f, thick=.008)
FO, FB = np.asarray(d.FO, float), np.asarray(d.FB, float)
G, closed = c.sleeve(d.boot_form, FO + FB[1] * .045 - FB[2] * .11, FO + FB[1] * .045 + FB[2] * .265, 11, 16, front=(0, 1, 0), t=(.04, .975), whole=True)
G[..., 1] = np.maximum(G[..., 1], .030 + np.interp((G - FO) @ FB[2], [.16, .28], [0, .022]))
surface('Boot', 'Armor_Boot', G, closed, d.boot_form, d.boot_form.ops, caps=(0, 1), thick=0, bevel=0)
smooth_sole = lambda P: d.smax(d.smax((np.abs(((P - d.FO) @ d.FB.T)[:, 0]) - np.interp(((P - d.FO) @ d.FB.T)[:, 2], [-.115, -.08, 0, .06, .14, .20, .25, .275], np.array([.030, .058, .061, .060, .072, .068, .046, .012]) * 1.14)) * .8,
                                      np.abs(((P - d.FO) @ d.FB.T)[:, 1] - .0155 - np.interp(((P - d.FO) @ d.FB.T)[:, 2], [.16, .28], [0, .022])) - .0145, .003), np.maximum(-.115 - ((P - d.FO) @ d.FB.T)[:, 2], ((P - d.FO) @ d.FB.T)[:, 2] - .272), .010).astype(np.float32)
zz = np.array([-.108, -.085, -.05, 0, .05, .10, .15, .195, .235, .262])
hw = np.interp(zz, [-.115, -.08, 0, .06, .14, .20, .25, .275], np.array([.030, .058, .061, .060, .072, .068, .046, .012]) * 1.14)
up = np.interp(zz, [.16, .28], [0, .022])
Q = np.array([[FO + FB[0] * (w * x) + FB[1] * (.034 + u) + FB[2] * z for x in (-1, -.5, 0, .5, 1)] for z, w, u in zip(zz, hw, up)])
c.grid('Sole', Q, False, None, skin(d.FOOT), facing=FB[1], mirror=True, thick=.025, bevel=.004, group='Inside', mat='Rubber', corners=[(i, .3) for i in (0, 4, 45, 49)])
solid('Tread', d.FOOT, *[c.block(FO + FB[1] * (.0045 + float(np.interp(z, [.16, .28], [0, .022]))) + FB[2] * z, (float(np.interp(z, zz, hw)) * .94, .0045, .0115), FB) for z in np.arange(-.085, .245, .034)], group='Inside', mat='Rubber', bevel=.002)

# ---------------------------------------------------------------- arms
def pauldron(name, f, axis, n, ops, centre=(.316, 1.704, -.008), **k):
    Q, _ = c.shell_cap(f, centre, axis, n, **k)
    surface(name[6:], name, Q, False, f, ops, thick=.012)
    m = 2 * n + 1
    c.OUT[-1]['corners'] = [(i, .45) for i in (0, m - 1, m * (m - 1), m * m - 1)]


def shell_of(n):
    sculpt.PLATES.clear()
    P[n].fn(np.zeros((1, 3), np.float32))
    return P[n].fn, sculpt.PLATES[-1]['ops']


f, ops = shell_of('Armor_Shoulder')
pauldron('Armor_Shoulder', f, (.62, .78, 0), 5, ops, square=.25, soft=3.5)
f, ops = shell_of('Armor_Shoulder_Low')  # wraps round the outside of the arm
Q, _ = c.sleeve(f, (.316, 1.58, -.008), (.316, 1.76, -.008), 4, 16, front=(1, 0, 0), t=(0, 1), arc=(-118, 118), square=.30, soft=1.5)
surface('Shoulder_Low', 'Armor_Shoulder_Low', Q, False, f, ops, thick=.012)
limb('Arm_Core', 'Body_Arm', (d.arm_a, d.arm_b), (((-.05, .96), (.04, 1.04)), (24, 26)), 12, rib=((1.40, 1.50, .003), (1.15, 1.23, .003)))
o = c.OUT[-1]
V = np.array(o['V'])
o['F'] = [q if np.cross(V[q[2]] - V[q[0]], V[q[3]] - V[q[1]]) @ (V[q].mean(0) - (SH + (EL - SH) * ((SH[1] - V[q].mean(0)[1]) / (SH[1] - EL[1])) if V[q].mean(0)[1] > EL[1] else EL + (WR - EL) * ((EL[1] - V[q].mean(0)[1]) / (EL[1] - WR[1])))) > 0 else q[::-1] for q in o['F']]
solid('Shoulder_Joint', d.ARM, c.pipe([(.13, 1.755, -.01), (.18, 1.760, -.01), (.23, 1.755, -.01), (.285, 1.735, -.01), (.315, 1.70, -.012)], [.052, .060, .066, .070, .055], 12), group='Inside', mat='Rubber', bevel=0, smooth=1)
solid('Shoulder_Cables', d.ARM, c.pipe([(.17, 1.71, .060), (.21, 1.705, .078), (.25, 1.685, .074), (.300, 1.650, .046)], .015), c.pipe([(.17, 1.71, -.075), (.21, 1.705, -.095), (.25, 1.685, -.090), (.300, 1.640, -.058)], .015), group='Inside', mat='Cable', bevel=0, smooth=1)
G, closed = c.sleeve(d.upper_form, SH, EL, 6, 16, t=(.15, .9), soft=.8)
surface('Upper_Arm', 'Armor_UpperArm', G, closed, d.upper_form, d.upper_form.ops)
solid('Upper_Arm_Bolt', 'upperarm_L', c.drum((.390, 1.562, -.022), (.426, 1.558, -.022), .030, 16, .021, .003), bevel=.003)
cut_fore = lambda P: d.smax(d.fore_form(P), -(d.fa.local(P)[2] - .040 + .25 * (d.fa.local(P)[0] - .05)) * step(.16, .06, d.fa.local(P)[0]) - .06 * step(.06, .16, d.fa.local(P)[0]), .012)
G, closed = c.sleeve(d.fore_form, EL, WR, 8, 16, t=(-.05, 1.0), soft=.8)
surface('Forearm', 'Armor_Forearm', G, closed, d.fore_form, d.fore_form.ops)
solid('Elbow_Bolt', 'lowerarm_L', c.drum(EL + (.045, .004, 0), EL + (.096, 0, 0), .044, 16, .027, .010), bevel=.004)
solid('Wrist_Joint', 'hand_L', c.drum(WR + (-.040, 0, 0), WR + (.044, 0, 0), .033, 16), group='Inside', mat='Machine')

# ---------------------------------------------------------------- hands
AX = frame((0, -1, .20), (0, .2, 1))
V, F = c.block((.371, 1.122, .050), (.050, .043, .019), AX)
c.add('Palm', V, F, skin('hand_L')(V), group='Inside', mat='Rubber', mirror=True, smooth=2, bevel=0, creases=[(a, b, .55) for a, b in {tuple(sorted((f[i], f[(i + 1) % 4]))) for f in F for i in range(4)}])
solid('Wrist', d.ARM, c.pipe([WR + (0, .02, 0), WR + (0, -.01, .004), (.371, 1.14, .046)], [.033, .032, .030], 12), group='Inside', mat='Rubber', bevel=0, smooth=1)
fing, knuckles, plates = [], [], []
for g in d.FING:
    p = [np.asarray(x, float) for x in d.finger(g)]
    r = .0118 if g != 'pinky' else .0104
    for i in range(3):
        a, b = p[i], p[i + 1]
        t = np.array([.10, .20, .5, .80, .92])[:, None]
        k = r * np.array([.78, 1, .98, .94, .72]) * (1 - .08 * i)
        fing.append(c.pipe(a + (b - a) * (t if i < 2 else np.array([.10, .20, .55, .90, 1.02])[:, None]), k))
        knuckles.append(c.drum(a - (0, 0, .0108), a + (0, 0, .0108), r * .98, 8))
    fing.append(c.pipe([p[0] + (-.004, .03, 0), p[0] + (-.001, .008, 0)], [r * .95, r * .95]))
    plates += [c.block((p[0] + p[1]) / 2 + (.010, .002, 0), (.0155, .0085, .0060), frame(p[1] - p[0], (0, 0, 1))), c.block((p[1] + p[2]) / 2 + (.0095, .004, 0), (.0120, .0078, .0052), frame(p[2] - p[1], (0, 0, 1)))]
T = [np.asarray(x, float) for x in d.THUMB]
fing.append(c.pipe([np.array((.362, 1.155, .062)), T[0] * .85 + np.array((.362, 1.155, .062)) * .15], [.015, .0135]))
for i in range(2):
    t = np.array([.08, .2, .55, .85, .98])[:, None]
    fing.append(c.pipe(T[i] + (T[i + 1] - T[i]) * t, np.array([.8, 1, .97, .92, .7]) * (.0138 - .0012 * i)))
    knuckles.append(c.drum(T[i] - (.004, 0, .011), T[i] + (.004, 0, .011), .0128, 8))
solid('Fingers', d.HAND, *fing, group='Inside', mat='Rubber', bevel=0, smooth=1)
solid('Knuckles', d.HAND, *knuckles, group='Inside', mat='Machine', bevel=.0012)
solid('Hand_Plate', 'hand_L', c.block((.394, 1.122, .050), (.044, .048, .0115), AX), bevel=.006)
solid('Finger_Plates', P['Armor_Glove'].bone, *plates, bevel=.0025)
solid('Hand_Buttons', 'hand_L', *[c.drum((.398, 1.100, z), (.4125, 1.100, z), .0088, 16, .0050, .002) for z in (.028, .048, .070)], c.drum((.398, 1.140, .046), (.416, 1.140, .046), .0195, 16, .0125, .003), bevel=.0014)
