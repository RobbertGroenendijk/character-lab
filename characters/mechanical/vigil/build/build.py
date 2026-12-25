#!/usr/bin/env python3
"""Vigil: a tall sentinel in close-fitting white armour, with a scarf, a tabard and a cape. One idle.

    python3 characters/mechanical/vigil/build/build.py            # needs numpy, scipy and Pillow, takes some minutes
    python3 characters/mechanical/vigil/build/build.py --shape    # shapes only, no textures: quick
    python3 characters/mechanical/vigil/build/build.py --pack 2048   # smaller textures, 4096 by default

Writes ../export/SK_Vigil.fbx (textures inside) and the same textures in ../export/textures.
Units in here are metres, Y up, facing +Z; +X is the character's left. Left side pieces are mirrored to the right.
"""
import os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, *['..'] * 4, 'tools'), os.path.join(HERE, *['..'] * 4, 'tools', 'mech')]
import fbx_writer
from kit import Mech, vec
from motion import bake as bake_motion
from sculpt import A, Loft, Mark, Piece, Sheet, bake, ball, brick, disc, frame, noise, rod, smax, smin, step, unit, weigh

SHAPE = '--shape' in sys.argv
SIZE = int(sys.argv[sys.argv.index('--pack') + 1]) if '--pack' in sys.argv else 4096
SIDES = ((1, 'L'), (-1, 'R'))
ORANGE, GOLD, RED = (1.0, .36, .05), (.86, .58, .10), (.62, .08, .07)

# ================================================================ skeleton
m = Mech('Vigil')
m.bone('root', None, (0, 0, 0), (0, 0, 1))
for name, parent, a, b in (('pelvis', 'root', (0, 1.16, 0), (0, 1.27, 0)), ('spine_01', 'pelvis', (0, 1.27, 0), (0, 1.40, 0)), ('spine_02', 'spine_01', (0, 1.40, 0), (0, 1.55, -.005)),
                           ('chest', 'spine_02', (0, 1.55, -.005), (0, 1.80, -.01)), ('neck', 'chest', (0, 1.80, -.01), (0, 1.92, .015)), ('head', 'neck', (0, 1.92, .015), (0, 2.18, .03))):
    m.bone(name, parent, a, b, (0, 0, 1))
SH, EL, WR, HA = vec(.285, 1.725, -.01), vec(.352, 1.45, -.035), vec(.372, 1.175, .035), vec(.372, 1.08, .055)
HIP, KN, AN, BA, TO = vec(.118, 1.14, 0), vec(.168, .665, .015), vec(.205, .135, -.03), vec(.232, .045, .105), vec(.248, .035, .21)
FING = {'index': (.034, .092, .000), 'middle': (.011, .098, .002), 'ring': (-.012, .093, .000), 'pinky': (-.034, .078, -.003)}


def finger(f):
    z, l, x = FING[f]
    k = vec(.376 + x, 1.078, .056 + z)
    return [k, k + (.004, -l * .42, .004), k + (-.012, -l * .78, .010), k + (-.036, -l * .98, .014)]


THUMB = [vec(.352, 1.135, .080), vec(.338, 1.085, .108), vec(.330, 1.045, .118)]
for s, S in SIDES:
    f = lambda p: p * (s, 1, 1)
    for name, parent, a, b, hint in (('clavicle', 'chest', vec(.05, 1.76, 0), SH, (0, 1, 0)), ('upperarm', 'clavicle_' + S, SH, EL, (0, 1, 0)), ('lowerarm', 'upperarm_' + S, EL, WR, (0, 1, 0)), ('hand', 'lowerarm_' + S, WR, HA, (0, 0, 1)),
                                     ('thigh', 'pelvis', HIP, KN, (0, 0, 1)), ('calf', 'thigh_' + S, KN, AN, (0, 0, 1)), ('foot', 'calf_' + S, AN, BA, (0, 1, 0)), ('toe', 'foot_' + S, BA, TO, (0, 1, 0))):
        m.bone(name + '_' + S, parent, f(a), f(b), hint)
    for g in FING:
        p = finger(g)
        for i in range(3):
            m.bone('%s_%02d_%s' % (g, i + 1, S), 'hand_' + S if i == 0 else '%s_%02d_%s' % (g, i, S), f(p[i]), f(p[i + 1]), (0, 0, 1))
    for i in range(2):
        m.bone('thumb_%02d_%s' % (i + 1, S), 'hand_' + S if i == 0 else 'thumb_01_' + S, f(THUMB[i]), f(THUMB[i + 1]), (0, 0, 1))


# cloth: the shape of the cape, s from -1 to 1 across and t from 0 to 1 down
def cape(s, t):
    ease = np.clip(t / .16, 0, 1) ** .8
    phi = np.radians(80) * s
    top = np.stack([.185 * np.sin(phi), 1.815 + 0 * s, -.135 * np.cos(phi) - .045], -1)
    low = np.stack([s * (.255 + .34 * t ** 1.1), 0 * s, -.215 - .20 * t ** 1.5 + .06 * s ** 2 * (1 - t) - .05 * s ** 2 * t], -1)
    P = top * (1 - ease)[..., None] + low * ease[..., None]
    P[..., 1] = 1.815 - 1.80 * t
    fold = .050 * np.clip((t - .04) / .5, 0, 1) ** .8
    wave = np.sin(9.2 * s + .9 * np.sin(2.3 * s + 1.0) + .5 * t) + .45 * np.sin(17.0 * s + 1.6 + 1.1 * t) + .25 * np.sin(29 * s - .8)
    P[..., 2] += fold * wave - .02 * ease
    P[..., 0] += fold * .55 * np.cos(9.2 * s + .9 * np.sin(2.3 * s + 1.0) + .5 * t)
    drag = np.clip((t - .93) / .07, 0, 1)  # the hem lies on the ground
    P[..., 1] = np.maximum(P[..., 1], .014 + .012 * (1 + wave) * drag)
    P[..., 2] -= .09 * drag * (1 + .3 * wave)
    return P


CAPE = {}
for k, s0 in (('L', .72), ('M', 0.0), ('R', -.72)):
    at = [cape(np.array(s0), np.array(t)) for t in (.06, .28, .50, .72, .93)]
    for p in at:
        p[2] = -.05 - .26 * (1.815 - p[1]) ** .6 if k == 'M' else p[2]
    for i in range(4):
        n = 'cape_%s_%02d' % (k, i + 1)
        m.bone(n, 'chest' if i == 0 else 'cape_%s_%02d' % (k, i), at[i], at[i + 1], (0, 0, 1))
        CAPE[n] = (at[i], at[i + 1])
TAB = [vec(0, 1.19, .165), vec(0, 1.05, .185), vec(0, .92, .195), vec(0, .78, .195)]
for i in range(3):
    m.bone('tabard_%02d' % (i + 1), 'pelvis' if i == 0 else 'tabard_%02d' % i, TAB[i], TAB[i + 1], (0, 0, 1))

# ================================================================ shapes
pieces = []


def piece(*a, **k):
    pieces.append(Piece(*a, **k))
    return pieces[-1]


L = lambda view, *pts, **k: Mark('line', view, pts, **k)
gap = lambda view, *pts, w=.0042, depth=.012, **k: Mark('line', view, pts, w=w, depth=depth, geo=True, **k)
dot = lambda view, x, y, r=.0035, **k: Mark('dot', view, (x, y), w=r, **k)
ring = lambda view, x, y, r, w=.0018, **k: Mark('ring', view, [(x, y), (r, 0)], w=w, **k)
fill = lambda view, *pts, **k: Mark('fill', view, pts, **k)
glow = lambda view, *pts, **k: Mark('glow', view, pts, color=k.pop('color', ORANGE), **k)


def screw(view, x, y, r=.006, **k):
    return [ring(view, x, y, r, .0014, **k), dot(view, x, y, r * .35, **k)]


def text(view, x, y, h, rows, lean=0, **k):
    """Small print: every letter is a 3 x 5 pattern."""
    out = []
    for i, letter in enumerate(rows):
        for (a, b, c, d) in LETTER[letter]:
            x0 = x + (i * 4 + a) * h / 5
            out.append(fill(view, (x0, y + b * h / 5), (x + (i * 4 + c) * h / 5, y + b * h / 5), (x + (i * 4 + c) * h / 5, y + d * h / 5), (x0, y + d * h / 5), **k))
    return out


LETTER = {'0': [(0, 0, .9, 5), (2.1, 0, 3, 5), (0, 0, 3, .9), (0, 4.1, 3, 5)], '7': [(0, 4.1, 3, 5), (2.1, 0, 3, 5)], '1': [(1, 0, 2, 5)], 'V': [(0, 2, .9, 5), (2.1, 2, 3, 5), (.5, .9, 1.3, 2.2), (1.7, .9, 2.5, 2.2), (1, 0, 2, 1.1)],
          'G': [(0, 0, .9, 5), (0, 0, 3, .9), (0, 4.1, 3, 5), (2.1, 0, 3, 2.6), (1.4, 1.8, 3, 2.6)], 'E': [(0, 0, .9, 5), (0, 0, 3, .9), (0, 4.1, 3, 5), (0, 2.05, 2.5, 2.95)], '-': [(0, 2.05, 3, 2.95)]}


def dashes(view, x, y, n, dx, dy, l, slope=0.0, w=.0013, **k):
    return [L(view, (x + i * dx, y + i * dy), (x + i * dx + l, y + i * dy + slope * l), w=w, depth=.0015, **k) for i in range(n)]


# ---------------------------------------------------------------- head: a closed egg-shaped mask between two dark channels
TILT = np.radians(9)
HC = A(0, 2.015, .035)
HR = np.array([[1, 0, 0], [0, np.cos(TILT), np.sin(TILT)], [0, -np.sin(TILT), np.cos(TILT)]], np.float32)  # world to head
HV = lambda v: tuple(HR.T @ A(*v))
HF, HS = (HV((1, 0, 0)), HV((0, 1, 0)), HV((0, 0, 1))), (HV((0, 0, -1)), HV((0, 1, 0)), HV((1, 0, 0)))
off = lambda axes, u, v: (u + float(np.dot(HC, axes[0])), v + float(np.dot(HC, axes[1])))
hf, hs = lambda *q: [off(HF, *p) for p in q], lambda *q: [off(HS, -p[0], p[1]) for p in q]  # points as (x, y) from the front and (z, y) from the side
face = Loft((0, -.185, .010), (0, .10, .0), [(0, .040, .040, .088, .03), (.10, .060, .060, .106, .05), (.30, .088, .088, .126, .09), (.55, .108, .108, .136, .11), (.80, .112, .112, .130, .11), (1, .090, .090, .100, .10)], power=2.05, end=.05)


def mask(P):
    q = (P - HC) @ HR.T
    d = smin(ball(q, (0, .040, -.004), (.125, .146, .147)), face(q), .07)
    neck = smax(q[:, 2] - .046 - .30 * (q[:, 1] + .17), q[:, 1] + .085 + .30 * q[:, 2], .02)  # open below, at the back
    return smax(d, -neck * .9, .010)


HM = float(HC @ A(*HS[2]))
channel = dict(w=.0095, depth=.020)
head_marks = [gap(HS, *hs((-.018, .098), (.020, .075), (.036, .030), (.044, -.020), (.058, -.075), (.072, -.120), (.080, -.200)), curve=True, past=.03, **channel),
              gap(HS, *hs((-.018, .098), (-.060, .104), (-.100, .085), (-.150, .040)), curve=True, w=.003, depth=.006, past=.03)]
for s in (1, -1):
    X = lambda *q: hf(*[(s * a, b) for a, b in q])
    head_marks += [L(HF, *X((.070, .022), (.046, -.004), (.040, -.004), (.032, -.020)), w=.0020), L(HF, *X((.030, -.004), (.024, -.022), (.020, -.006), (.015, -.026)), w=.0013), L(HF, *X((.074, .030), (.060, .014)), w=.0034),
                   L(HF, *X((.034, .100), (.034, .112), (.012, .112)), w=.0018)]
    head_marks += [dot(HF, *X((.052, -.085))[0], r=.0022), dot(HF, *X((.030, -.140))[0], r=.0022)]
head_marks += [L(HF, *hf((0, -.030), (0, -.052)), w=.0018), Mark('fill', HF, hf((-.007, .046), (0, .041), (.007, .046), (.007, .049), (0, .044), (-.007, .049))), Mark('fill', HF, hf((-.007, .053), (0, .048), (.007, .053), (.007, .056), (0, .051), (-.007, .056))),
               Mark('fill', HF, hf((-.007, .060), (0, .055), (.007, .060), (.007, .063), (0, .058), (-.007, .063))), L(HF, *hf((0, .063), (0, .078)), w=.0009, depth=.001),
               L(HF, *hf((-.007, -.112), (.007, -.112), (.009, -.128), (0, -.142), (-.009, -.128)), closed=True, w=.0016), Mark('fill', HF, hf((-.005, -.115), (.005, -.115), (.006, -.127), (0, -.136), (-.006, -.127))),
               L(HF, *hf((-.030, -.160), (0, -.168), (.030, -.160)), w=.0016)]


def head_solid(P):  # the channel is the same on both sides
    return mask(P)


class Twin(Mark):
    """A mark that is also there on the other side of the body."""
    def far(self, P):
        return super().far(np.c_[np.abs(P[:, 0]), P[:, 1:]].astype(np.float32))

    def here(self, P, c):
        return super().here(np.c_[np.abs(P[:, 0]), P[:, 1:]].astype(np.float32), c)


def twin(marks):
    for k in marks:
        k.__class__ = Twin
    return marks


twin(head_marks[:2])
head_marks += twin([L(HS, *hs((-.030, .060), (-.075, .062), (-.100, .030), (-.090, -.020), (-.050, -.040)), curve=True, past=.03), dot(HS, *hs((-.085, .000))[0], r=.003, past=.03), dot(HS, *hs((.020, -.055))[0], r=.0025, past=.03),
                    *[L(HS, *hs((-.050 - i * .010, .046), (-.050 - i * .010, .030)), w=.0016, past=.03) for i in range(3)]])
piece('Armor_Helmet', head_solid, (-.15, 1.79, -.15), (.15, 2.23, .20), 'head', tris=5200, voxel=.0033, marks=head_marks)


LAMPS = []
for y, z, r in ((-.068, .0565, .0072), (-.122, .0725, .0056)):  # on the floor of the channel
    x = np.linspace(.02, .15, 400)
    q = np.stack([x, np.full(400, y), np.full(400, z)], 1).astype(np.float32) @ HR + HC
    k = np.interp(0, mask(q), x)
    n = Piece.slope(mask, np.array([A(k, y, z) @ HR + HC]), .004)[0]
    LAMPS.append((A(k, y, z) @ HR + HC, n, r))


def face_lights(P):
    Q = np.c_[np.abs(P[:, 0]), P[:, 1:]].astype(np.float32)
    return np.min([disc(Q, c - n * .022, c - n * .003, r, .002) for c, n, r in LAMPS], axis=0)


piece('Body_Eyes', face_lights, (-.13, 1.86, .04), (.13, 1.99, .17), 'head', base='dark', tris=700, voxel=.0022, material='Glow', tint=(1, .42, .08))


def ear(P):
    q = (P - HC) @ HR.T
    d = disc(q, (.095, -.004, -.040), (.134, -.004, -.040), .030, .005)
    d = np.minimum(d, disc(q, (.10, -.004, -.040), (.139, -.004, -.040), .017, .003))
    return smin(d, rod(q, (.108, -.05, -.02), (.104, -.115, .02), .016, .010), .012)


piece('Body_Ear', ear, (.08, 1.86, -.06), (.16, 2.07, .10), 'head', base='dark', tris=700, voxel=.003, mirror=True, marks=[ring('S', .005, 2.005, .023), ring('S', .005, 2.005, .010)])
neck = Loft((0, 1.70, -.015), (0, 1.99, .02), [(0, .085, .085, .08, .08), (.4, .066, .066, .066, .066), (1, .072, .072, .075, .072)])
piece('Body_Neck', neck, (-.10, 1.68, -.12), (.10, 2.01, .12), [('chest', (0, 1.6, 0), (0, 1.79, 0)), ('neck', (0, 1.80, -.01), (0, 1.92, .015)), ('head', (0, 1.93, .015), (0, 2.1, .03))], base='dark', tris=1050,
      height=lambda P: .0045 * np.sin(P[:, 1] * 2 * np.pi / .017))

# ---------------------------------------------------------------- chest
trunk = Loft((0, 1.44, -.005), (0, 1.84, -.012), [(0, .150, .150, .125, .11), (.18, .192, .192, .162, .130), (.42, .226, .226, .180, .150), (.68, .228, .228, .165, .155), (.88, .185, .185, .115, .13), (1, .11, .11, .07, .09)], power=2.7, end=.03)


def chest(P):
    x = np.abs(P[:, 0])
    d = trunk(P)
    pec = ball(np.c_[x, P[:, 1:]].astype(np.float32), (.100, 1.655, .110), (.118, .088, .080))
    d = smin(d, pec, .045)
    low = 1.512 + .052 * np.exp(-(x / .072) ** 2) + .055 * step(.13, .21, x) - .035 * step(.0, -.08, P[:, 2])
    d = smax(d, (low - P[:, 1]) * .9, .012)
    arm = rod(np.c_[x, P[:, 1:]].astype(np.float32), (.300, 1.80, -.01), (.315, 1.52, -.02), .098)
    return smax(d, -arm, .012)


cm = [gap('F', (-.24, 1.640), (-.17, 1.632), (-.105, 1.596), (-.040, 1.607), (-.016, 1.628), w=.0028, depth=.007), gap('F', (.24, 1.640), (.17, 1.632), (.105, 1.596), (.040, 1.607), (.016, 1.628), w=.0028, depth=.007),
      gap('F', (0, 1.590), (0, 1.690), w=.0125, depth=.022), gap('F', (0, 1.590), (-.022, 1.560), (-.026, 1.535), w=.0022, depth=.006), gap('F', (0, 1.590), (.022, 1.560), (.026, 1.535), w=.0022, depth=.006),
      gap('F', (.012, 1.690), (.050, 1.722), (.130, 1.716), (.205, 1.755), w=.0025, depth=.007), gap('F', (-.012, 1.690), (-.050, 1.722), (-.130, 1.716), (-.205, 1.755), w=.0025, depth=.007),
      glow('F', (-.0035, 1.602), (.0035, 1.602), (.0035, 1.682), (-.0035, 1.682)),
      L('F', (.060, 1.602), (.075, 1.560), (.120, 1.540), (.170, 1.560)), L('F', (-.060, 1.602), (-.075, 1.560), (-.120, 1.540), (-.170, 1.560)), L('F', (-.085, 1.718), (-.095, 1.690), (-.060, 1.655), (-.060, 1.625)),
      L('F', (.120, 1.716), (.112, 1.690), (.150, 1.655), (.205, 1.662)),
      # light bars in a slanted recess on the left
      gap('F', (.118, 1.566), (.168, 1.590), w=.0105, depth=.010), *[glow('F', (.114 + i * .003, 1.563 + i * .0065), (.160 + i * .003, 1.585 + i * .0065), (.160 + i * .003, 1.588 + i * .0065), (.114 + i * .003, 1.566 + i * .0065)) for i in (0, 1)],
      *screw('F', .192, 1.602), *screw('F', -.192, 1.602), *screw('F', .070, 1.745, .008), *screw('F', -.070, 1.745, .008),
      *[dot('F', x, y, .0026) for x, y in ((.045, 1.68), (-.035, 1.66), (.09, 1.62), (-.14, 1.665), (.165, 1.70), (-.105, 1.555), (.055, 1.54))],
      *dashes('F', -.176, 1.700, 3, .009, 0, .0, w=.002), *[L('F', (-.166 + i * .009, 1.690), (-.162 + i * .009, 1.706), w=.0018) for i in range(3)],
      *text('F', .078, 1.668, .012, '07', color=(.06, .06, .065)), *text('F', -.155, 1.573, .009, 'VG-1', color=(.06, .06, .065)),
      fill('F', (-.205, 1.585), (-.190, 1.570), (-.160, 1.6135), (-.175, 1.6285), color=GOLD),
      # back
      gap('B', (0, 1.50), (0, 1.80), w=.0030, depth=.008), gap('B', (-.22, 1.66), (-.10, 1.62), (-.03, 1.66), (.03, 1.66), (.10, 1.62), (.22, 1.66), w=.0028, depth=.007), L('B', (-.14, 1.76), (-.09, 1.70), (.09, 1.70), (.14, 1.76)),
      L('S', (-.02, 1.52), (.0, 1.60), (-.01, 1.66))]
piece('Armor_Chest', chest, (-.26, 1.45, -.20), (.26, 1.86, .24), 'chest', tris=4800, voxel=.0042, marks=cm)


def sensor(P):  # the round eye on the right of the chest
    n, c = unit((-.30, .05, 1)), A(-.098, 1.665, .150)
    d = disc(P, c, c + n * .050, .034, .004)
    d = smax(d, -disc(P, c + n * .042, c + n * .08, .024, .002), .003)
    return np.minimum(d, disc(P, c, c + n * .047, .012, .003))


SN = frame(unit((-.30, .05, 1)), (0, 1, 0))
SA = (tuple(np.cross(SN[1], SN[0])), tuple(SN[1]), tuple(SN[0]))
sc = lambda r: (float(np.dot(A(-.098, 1.665, .150), SA[0])), float(np.dot(A(-.098, 1.665, .150), SA[1])))
piece('Armor_Sensor', sensor, (-.16, 1.61, .13), (-.05, 1.72, .23), 'chest', tris=900, voxel=.0024,
      marks=[Mark('ring', SA, [sc(0), (.029, 0)], w=.0012), Mark('dot', SA, sc(0), w=.023, depth=.0005), Mark('ring', SA, [sc(0), (.0075, 0)], w=.0012, depth=.001, color=ORANGE)])


def belly(P):
    x = np.abs(P[:, 0])
    y = P[:, 1]
    w = np.interp(y, [1.335, 1.36, 1.46, 1.50, 1.56], [.050, .064, .128, .142, .120]).astype(np.float32)
    front = np.interp(y, [1.33, 1.40, 1.50, 1.58], [.114, .137, .156, .148]).astype(np.float32)
    d = (np.hypot(x / w * .16, np.maximum(P[:, 2], 0)) - np.hypot(.16, 0)) * 0 + smax(x - w, P[:, 2] - front * np.sqrt(np.maximum(1 - (x / .175) ** 2, .02)), .022)
    d = smax(d, .045 + .15 * x - P[:, 2], .012)
    return smax(d, np.maximum(1.335 - y, y - 1.560), .014)


bm = [gap('F', (-.17, 1.515), (-.10, 1.490), (0, 1.505), (.10, 1.490), (.17, 1.515), curve=True, w=.0028, depth=.006), L('F', (-.055, 1.345), (-.075, 1.42), (-.060, 1.485)), L('F', (.055, 1.345), (.075, 1.42), (.060, 1.485)),
      *screw('F', -.020, 1.455, .007), *screw('F', .108, 1.475, .009), *screw('F', -.108, 1.475, .009), *dashes('F', .030, 1.415, 4, .003, .009, .034, .25), *dashes('F', -.050, 1.395, 2, .003, .009, .022, .0), dot('F', 0, 1.365), dot('F', .012, 1.365),
      fill('F', (-.014, 1.378), (.014, 1.378), (.010, 1.386), (-.010, 1.386)), *text('F', -.010, 1.530, .010, '1', color=RED)]
piece('Armor_Belly', belly, (-.17, 1.31, .02), (.17, 1.58, .18), [('spine_02', (0, 1.45, .1), (0, 1.55, .1)), ('spine_01', (0, 1.30, .1), (0, 1.40, .1))], tris=1350, voxel=.0036, marks=bm)

# ---------------------------------------------------------------- waist and hips: dark mechanics
SPINE = [('pelvis', (0, 1.0, 0), (0, 1.24, 0)), ('spine_01', (0, 1.30, 0), (0, 1.38, 0)), ('spine_02', (0, 1.43, 0), (0, 1.52, 0)), ('chest', (0, 1.58, 0), (0, 1.8, 0))]
core = Loft((0, 1.10, 0), (0, 1.62, 0), [(0, .13, .13, .10, .11), (.25, .150, .150, .105, .115), (.45, .122, .122, .095, .095), (.65, .135, .135, .10, .10), (1, .19, .19, .12, .12)])


def waist(P):
    Q = np.c_[np.abs(P[:, 0]), P[:, 1:]].astype(np.float32)
    d = smin(core(P), ball(Q, (.075, 1.09, -.02), (.095, .095, .105)), .04)
    for a, b, r in (((.060, 1.26, .092), (.100, 1.52, .080), .014), ((.115, 1.25, .065), (.150, 1.54, .060), .016), ((.142, 1.26, .010), (.180, 1.55, .000), .017), ((.030, 1.10, .098), (.090, 1.28, .086), .015),
                    ((.115, 1.27, -.075), (.140, 1.52, -.085), .016), ((.04, 1.22, -.108), (.05, 1.56, -.112), .022)):
        d = smin(d, rod(Q, a, b, r), .007)
    for c, h in (((.128, 1.40, .070), (.018, .024, .014)), ((.160, 1.455, .035), (.013, .020, .022)), ((.105, 1.325, .085), (.014, .018, .012))):
        d = np.minimum(d, brick(Q, c, h, .005))
    return smin(d, disc(P, (0, 1.07, .06), (0, 1.07, .112), .035), .015)


ribbed = lambda P: .0022 * np.sin(P[:, 1] * 2 * np.pi / .0125) + .0012 * np.sin((P[:, 0] + P[:, 2]) * 2 * np.pi / .030)
piece('Body_Waist', waist, (-.23, .97, -.17), (.23, 1.64, .15), SPINE, base='dark', tris=4000, voxel=.0045, height=ribbed)


def ribs(P):  # white parts on the flank
    d = brick(P, (.166, 1.468, .040), (.017, .026, .045), .008, frame((1, .1, .45)))
    d = np.minimum(d, brick(P, (.150, 1.395, -.030), (.014, .022, .055), .008, frame((1, .15, -.1))))
    return np.minimum(d, disc(P, (.10, 1.352, .085), (.118, 1.350, .108), .016, .003))


piece('Armor_Flank', ribs, (.08, 1.32, -.10), (.21, 1.52, .13), [('spine_02', (0, 1.43, 0), (0, 1.52, 0)), ('spine_01', (0, 1.30, 0), (0, 1.38, 0))], tris=900, voxel=.0033, mirror=True,
      marks=[L('S', (-.070, 1.480), (.010, 1.480)), *[L('S', (-.068 + i * .011, 1.458), (-.068 + i * .011, 1.472), w=.0025) for i in range(5)], L('S', (-.02, 1.395), (.08, 1.395)), dot('S', .065, 1.405), dot('S', -.005, 1.405)])


def belt(P):
    x = np.abs(P[:, 0])
    Q = np.c_[x, P[:, 1:]].astype(np.float32)
    y = 1.222 + .062 * np.clip((x - .07) / .13, 0, 1.2) ** 1.3 + .010 * step(0, -.12, P[:, 2])
    r = np.maximum(np.hypot(x, P[:, 2]), 1e-4)
    edge = r / np.maximum((np.abs(x / .196) ** 2.4 + np.abs(P[:, 2] / np.where(P[:, 2] > 0, .142, .150)) ** 2.4) ** (1 / 2.4), 1e-4)
    q = np.stack([np.abs(r - edge - .004) - .017, np.abs(P[:, 1] - y) - (.027 + .010 * step(.09, .17, x))], 1) + .012
    d = np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - .012
    d = smin(d, brick(P, (0, 1.222, .148), (.062, .031, .020), .008), .006)
    d = smin(d, disc(Q, (.092, 1.228, .10), (.098, 1.228, .160), .027, .005), .004)
    return smin(d, disc(Q, (.17, 1.275, .01), (.224, 1.279, .012), .036, .006), .008)


piece('Armor_Belt', belt, (-.25, 1.17, -.19), (.25, 1.34, .19), 'pelvis', tris=3050, voxel=.0038,
      marks=[L('F', (-.050, 1.203), (.050, 1.203), (.050, 1.241), (-.050, 1.241), closed=True), *text('F', -.030, 1.2145, .015, 'VG-07', color=(.06, .06, .065)), *screw('F', .098, 1.228, .013), *screw('F', -.098, 1.228, .013), dot('F', .098, 1.228, .005), dot('F', -.098, 1.228, .005),
             *twin([ring('S', -.012, 1.279, .024, past=.1), ring('S', -.012, 1.279, .010, .0025, past=.1), gap('F', (.128, 1.18), (.124, 1.30), w=.0022, depth=.005), L('S', (-.075, 1.27), (-.060, 1.285), past=.05), gap('S', (.05, 1.20), (.052, 1.34), w=.0022, depth=.005, past=.05)]),
             dot('F', .155, 1.262), dot('F', -.155, 1.262), glow('F', (.140, 1.238), (.152, 1.243), (.152, 1.246), (.140, 1.241))])

# ---------------------------------------------------------------- legs
LEG = [('pelvis', (.05, 1.24, 0), (.10, 1.20, 0)), ('thigh_L', HIP, KN * .93 + HIP * .07), ('calf_L', KN * .93 + AN * .07, AN * .97 + KN * .03), ('foot_L', AN, BA)]
leg = Loft(HIP + (0, .03, 0), KN, [(0, .075, .075, .085, .085), (.5, .080, .080, .085, .085), (.9, .060, .060, .062, .066), (1.08, .058, .058, .058, .064)])
shank = Loft(KN, AN, [(-.08, .058, .058, .058, .064), (.12, .060, .060, .060, .070), (.4, .070, .070, .062, .075), (.8, .046, .046, .046, .048), (1.06, .044, .044, .048, .048)])


def leg_body(P):
    d = smin(leg(P), shank(P), .02)
    for a in (-1, 1):
        d = smin(d, disc(P, KN + (a * .040, 0, -.004), KN + (a * .078, 0, -.004), .043, .006), .006)
        d = smin(d, rod(P, KN + (a * .040, .11, -.060), KN + (a * .034, -.10, -.066), .013), .006)
    return smin(d, disc(P, AN + (-.056, 0, 0), AN + (.056, 0, 0), .040, .006), .010)


piece('Body_Leg', leg_body, (.0, .08, -.13), (.30, 1.22, .13), LEG, base='dark', tris=2900, voxel=.0045, mirror=True,
      height=lambda P: ribbed(P) + .001 * np.sin(P[:, 1] * 2 * np.pi / .05), marks=[ring('S', -.011, .665, .030, past=.2), ring('S', -.011, .665, .012, .003, past=.2)])
th = Loft(HIP + (0, .10, 0), KN, [(0, .104, .055, .092, .108), (.14, .136, .078, .126, .128), (.32, .148, .104, .146, .136), (.60, .132, .106, .134, .124), (.86, .106, .094, .114, .104), (.955, .098, .088, .106, .097)], power=2.25, end=.012)


def thigh(P):
    top = 1.118 + .85 * (P[:, 0] - .085) - .10 * step(-.02, .14, P[:, 2]) * step(.20, .06, P[:, 0]) - .03 * step(.05, -.1, P[:, 2])
    d = smax(th(P), (P[:, 1] - np.minimum(top, 1.232)) * .75, .014)
    return smax(d, .010 - P[:, 0], .01)


piece('Armor_Thigh', thigh, (0, .66, -.16), (.31, 1.26, .17), 'thigh_L', tris=2900, voxel=.0044, mirror=True,
      marks=[gap('F', (.215, 1.24), (.190, 1.10), (.222, .985), (.235, .90), (.215, .70), curve=True, w=.0025, depth=.006), L('F', (.215, .985), (.185, .955), (.182, .90), (.200, .855), (.228, .862), curve=True), L('F', (.130, 1.04), (.128, .93), (.142, .915)), L('F', (.100, .80), (.110, .72)),
             *screw('F', .152, 1.000, .011), dot('F', .152, 1.000, .004), dot('F', .175, .965), dot('F', .110, .955), dot('F', .200, .775), dot('F', .095, .865), *text('F', .120, 1.052, .015, '101', color=(.06, .06, .065)),
             *[L('F', (.130 + i * .012, .705), (.128 + i * .012, .728), w=.0016) for i in range(3)], L('F', (.196, .705), (.204, .730), w=.003), L('F', (.146, .975), (.146, .966), (.156, .966), (.156, .975), w=.0012),
             gap('S', (.030, 1.26), (.020, 1.08), (.045, .95), (.030, .70), curve=True, w=.0025, depth=.006), L('S', (-.055, 1.16), (-.010, 1.12), (-.015, 1.02), (-.060, .98), closed=True), *screw('S', -.040, 1.075, .010), *dashes('S', -.055, .85, 4, 0, .008, .030),
             fill('S', (-.075, .760), (.005, .740), (.005, .757), (-.075, .777), color=GOLD), dot('S', -.03, .90), dot('S', .07, 1.0), dot('S', .07, .8),
             gap('I', (.030, .96), (.034, .91), w=.007, depth=.012), L('I', (-.05, 1.0), (-.02, .9), (-.03, .75)), L('B', (-.21, 1.10), (-.17, .95), (-.18, .76)), dot('B', -.13, 1.0), *screw('B', -.15, .86)])
kn = Loft(KN + (.002, .062, .010), KN + (.006, -.145, .018), [(0, .062, .062, .085, .03), (.25, .080, .078, .105, .04), (.6, .082, .078, .108, .04), (.88, .066, .062, .092, .03), (1, .046, .044, .074, .03)], power=2.6, end=.018)
piece('Armor_Knee', lambda P: smax(kn(P), .026 - P[:, 2] + .25 * np.abs(P[:, 0] - KN[0]), .012), (.06, .49, 0), (.28, .76, .17), 'calf_L', tris=1050, voxel=.0036, mirror=True,
      marks=[*dashes('F', .150, .695, 3, .004, .007, .024, .1), L('F', (.110, .640), (.112, .600), (.135, .575)), L('F', (.228, .640), (.222, .600), (.196, .582), (.180, .600)), L('F', (.150, .570), (.190, .572), w=.0016), *[dot('F', .150 + i * .010, .545, .002) for i in range(5)], dot('F', .120, .67), dot('F', .222, .67)])
front = Loft(KN, AN, [(.10, .070, .068, .078, .03), (.22, .082, .078, .096, .03), (.45, .080, .076, .094, .03), (.75, .064, .061, .076, .03), (.90, .064, .062, .073, .03)], power=2.5, end=.012)
piece('Armor_Shin', lambda P: smax(front(P), .008 - (P[:, 2] - (.015 - .045 * (.665 - P[:, 1]) / .53)), .010), (.08, .16, -.05), (.30, .63, .13), 'calf_L', tris=1350, voxel=.0036, mirror=True,
      marks=[gap('F', (.18, .60), (.188, .20), w=.0018, depth=.004), gap('F', (.10, .335), (.150, .322), (.215, .322), (.28, .335), w=.0024, depth=.006), gap('F', (.10, .455), (.155, .440), (.215, .440), (.28, .455), w=.0024, depth=.006), dot('F', .155, .40), dot('F', .222, .40), *text('F', .200, .368, .010, '11', color=(.06, .06, .065)),
             L('F', (.150, .300), (.150, .230), (.165, .215)), L('F', (.224, .300), (.224, .230), (.210, .215)), dot('F', .158, .20), dot('F', .218, .20)])
calf = Loft(KN, AN, [(.13, .078, .064, .062, .092), (.26, .110, .086, .080, .124), (.44, .112, .090, .080, .128), (.62, .088, .074, .066, .100), (.76, .066, .058, .055, .074)], power=2.15, end=.02)
piece('Armor_Calf', lambda P: smax(calf(P), P[:, 2] - .034 + .08 * (.62 - P[:, 1]), .012), (.06, .22, -.18), (.32, .64, .10), 'calf_L', tris=1600, voxel=.004, mirror=True,
      marks=[gap('S', (-.04, .545), (.02, .500), (.06, .530), (.05, .60), curve=True, w=.0026, depth=.006, past=.1), L('S', (.10, .52), (.075, .42), (.030, .34), (.02, .27), curve=True, past=.1), *dashes('S', .020, .385, 4, .004, .010, .028, .5, past=.1), dot('S', .0, .45, past=.1), *screw('S', .055, .455, .009, past=.1), gap('B', (-.19, .62), (-.195, .24), w=.0022, depth=.006),
             L('B', (-.24, .50), (-.215, .40), (-.225, .30)), L('B', (-.14, .50), (-.165, .40), (-.16, .30)), dot('B', -.21, .55), dot('B', -.16, .55), L('I', (-.05, .52), (-.02, .42), (-.03, .30))])


def straps(P):
    d = np.full(len(P), 1, np.float32)
    for y, z, g, n in ((.415, .0, .0105, .10), (.290, -.006, .0095, .12)):
        t = np.clip((KN[1] - P[:, 1]) / (KN[1] - AN[1]), 0, 1)
        c = KN + (AN - KN) * ((KN[1] - y) / (KN[1] - AN[1]))
        shell = np.minimum(front(P), calf(P)) - .006
        band = smax(np.abs(shell) - .0045, np.abs(P[:, 1] - y - n * (P[:, 0] - c[0]) * .5) - g, .004)
        d = np.minimum(d, smax(band, -.030 - P[:, 2], .004))
    b = brick(P, (.196, .420, .103), (.024, .020, .008), .004)
    b = smax(b, -brick(P, (.196, .420, .111), (.015, .011, .012), .003), .002)
    d = np.minimum(d, b)
    d = np.minimum(d, brick(P, (.200, .294, .078), (.017, .014, .008), .004))
    return np.minimum(d, disc(P, (.268, .425, .035), (.284, .425, .040), .015, .003))


piece('Armor_Straps', straps, (.08, .25, -.05), (.31, .46, .13), 'calf_L', tris=1750, voxel=.003, mirror=True, tint=(.78, .775, .755), marks=[dot('F', .196, .294, .004), *twin([ring('S', -.036, .425, .008, past=.2)])])
cuff = Loft((.200, .270, -.022), (.210, .095, -.018), [(0, .058, .056, .066, .062), (.35, .058, .056, .064, .066), (.72, .070, .066, .080, .080), (1, .076, .070, .096, .088)], power=2.3, end=.012)
piece('Armor_Cuff', lambda P: smax(cuff(P), (.118 + .20 * np.maximum(P[:, 2], 0) - .10 * np.minimum(P[:, 2] + .02, 0) - P[:, 1]), .010), (.11, .10, -.13), (.31, .29, .10), 'calf_L', tris=1050, voxel=.0036, mirror=True,
      marks=[*screw('S', .012, .160, .011, past=.2), L('S', (-.06, .20), (.0, .215), (.06, .20), past=.2), L('F', (.17, .20), (.205, .185), (.245, .20)), dot('F', .165, .17), dot('F', .245, .17), gap('S', (.055, .28), (.050, .10), w=.002, depth=.005, past=.2)])
FX = unit(TO - AN * (1, 0, 1) - TO * (0, 1, 0))
FB = np.array([np.cross(A(0, 1, 0), FX), A(0, 1, 0), FX], np.float32)  # foot axes: outwards, up, forward
FO = A(AN[0], 0, AN[2])


def boot(P):
    q = (P - FO) @ FB.T
    z = q[:, 2]
    w = np.interp(z, [-.10, -.06, 0, .06, .14, .20, .245, .265], [.040, .056, .060, .062, .068, .064, .045, .02]).astype(np.float32) * 1.14
    h = np.interp(z, [-.10, -.05, 0, .06, .11, .17, .22, .26], [.085, .118, .130, .122, .098, .076, .060, .040]).astype(np.float32) * 1.10
    e = ((np.abs(q[:, 0]) / w) ** 2.6 + (np.maximum(q[:, 1] - .02, 0) / (h - .02)) ** 2.3) ** (1 / 2.4)
    d = (e - 1) * .85 * np.minimum(w, h)
    return smax(smax(d, .018 - q[:, 1], .006), np.maximum(-.105 - z, z - .262), .02)


def sole(P):
    q = (P - FO) @ FB.T
    z = q[:, 2]
    w = np.interp(z, [-.115, -.08, 0, .06, .14, .20, .25, .275], [.030, .058, .061, .060, .072, .068, .046, .012]).astype(np.float32) * 1.14
    lift = np.interp(z, [.16, .28], [0, .022]).astype(np.float32)
    d = smax((np.abs(q[:, 0]) - w) * .8, np.abs(q[:, 1] - .0155 - lift) - .0145, .008)
    d = smax(d, np.maximum(-.115 - z, z - .272), .015)
    return smax(d, -smax(np.abs(((z + .010) % .034) - .017) * -1 + .013, q[:, 1] - .007 - lift, .002), .002)


FOOT = [('foot_L', AN, BA), ('toe_L', BA + (TO - BA) * .12, TO)]
FS = (tuple(-FB[2]), (0, 1, 0), tuple(FB[0]))
FT = (tuple(FB[0]), tuple(-FB[2]), (0, 1, 0))
o1, o2 = float(FO @ A(*FS[0])), (float(FO @ A(*FT[0])), float(FO @ A(*FT[1])))
fs, ft = lambda z, y: (o1 - z, y), lambda x, z: (o2[0] + x, o2[1] - z)
sp = float((FO + FB[0] * .0) @ FB[0])
bt = [gap(FT, ft(-.09, .155), ft(0, .172), ft(.09, .155), w=.0028, depth=.007, past=.02, curve=True), gap(FT, ft(-.09, .075), ft(0, .098), ft(.09, .075), w=.0028, depth=.007, past=.02, curve=True), *screw(FT, *ft(0, .215), .006, past=.03), dot(FT, *ft(.030, .125), past=.03), dot(FT, *ft(-.030, .125), past=.03)]
for ax, off_ in ((FS, 1), ((tuple(FB[2]), (0, 1, 0), tuple(-FB[0])), -1)):
    g = (lambda z, y: fs(z, y)) if off_ > 0 else (lambda z, y: (-o1 + z, y))
    pa = float(FO @ A(*ax[2])) + .02
    bt += [gap(ax, g(-.02, .13), g(.0, .085), g(-.03, .045), g(-.12, .040), w=.0026, depth=.007, past=pa, curve=True), *screw(ax, *g(.035, .070), .012, past=pa), L(ax, g(-.10, .035), g(.10, .034), g(.24, .040), past=pa), dot(ax, *g(.105, .06), past=pa), dot(ax, *g(-.055, .07), past=pa), L(ax, g(.06, .10), g(.065, .06), g(.085, .045), past=pa)]
piece('Armor_Boot', boot, (.10, 0, -.17), (.36, .16, .27), FOOT, tris=2100, voxel=.0036, mirror=True, marks=bt)
piece('Body_Sole', sole, (.10, -.012, -.18), (.36, .07, .27), FOOT, base='rubber', tris=1200, voxel=.0036, mirror=True)


def boot_strap(P):
    q = (P - FO) @ FB.T
    s = np.abs(boot(P) - .005) - .0045
    d = smax(s, np.abs(q[:, 2] - .122 + .28 * (q[:, 1] - .08)) - .0125, .004)
    d = smax(d, .040 - q[:, 1], .004)
    d = np.minimum(d, brick(q, (0, .122, .112), (.021, .010, .017), .004, frame((1, 0, 0), (0, 1, .30))))
    return np.minimum(d, disc(q, (.056, .062, .035), (.080, .062, .035), .017, .004))


piece('Armor_BootStrap', boot_strap, (.10, .02, -.05), (.36, .15, .20), 'foot_L', tris=1100, voxel=.003, mirror=True, tint=(.78, .775, .755), marks=[ring(FS, *fs(.035, .062), .009, past=float(FO @ FB[0]) + .02), dot(FT, *ft(0, .112), past=.05)])


# ---------------------------------------------------------------- arms
def shoulder(P):
    d = ball(P, (.314, 1.708, -.008), (.116, .140, .126))
    d = smax(d, (1.640 - .22 * (P[:, 0] - .31) + .05 * np.abs(P[:, 2]) - P[:, 1]) * .95, .010)
    d = smax(d, -(ball(P, (.300, 1.70, -.008), (.080, .118, .098))), .008)
    return smax(d, (.222 + .20 * (1.86 - P[:, 1]) * .4 - P[:, 0]), .012)


piece('Armor_Shoulder', shoulder, (.18, 1.58, -.16), (.45, 1.88, .15), 'clavicle_L', tris=2100, voxel=.0038, mirror=True,
      marks=[gap('F', (.255, 1.90), (.262, 1.77), (.285, 1.70), (.275, 1.60), curve=True, w=.0025, depth=.006), L('F', (.34, 1.655), (.345, 1.690), (.42, 1.695)), *screw('F', .320, 1.668, .009), dot('F', .30, 1.79), dot('F', .375, 1.735), *[L('F', (.268 + i * .008, 1.752 - i * .004), (.272 + i * .008, 1.732 - i * .004), w=.0022) for i in range(3)],
             *text('S', -.030, 1.735, .026, '101', color=(.05, .05, .055)), L('S', (-.13, 1.690), (-.05, 1.672), (.05, 1.672), (.13, 1.690)), *dashes('S', .055, 1.715, 3, 0, .008, .028), dot('S', -.065, 1.79), dot('S', .055, 1.79), *screw('S', -.075, 1.655, .007),
             fill('S', (-.004, 1.665), (.012, 1.665), (.050, 1.625), (.034, 1.625), color=GOLD), gap('B', (-.262, 1.88), (-.270, 1.76), (-.285, 1.62), w=.0025, depth=.006), L('T', (.25, .10), (.33, .06), (.33, -.05), (.26, -.09))])
arm_a = Loft(SH, EL, [(-.05, .062, .062, .062, .062), (.4, .062, .058, .060, .060), (1.05, .050, .050, .052, .052)])
arm_b = Loft(EL, WR, [(-.1, .048, .048, .050, .050), (.3, .060, .052, .058, .058), (1.05, .036, .036, .042, .042)])


def arm_body(P):
    d = smin(arm_a(P), arm_b(P), .02)
    d = smin(d, ball(P, (.275, 1.735, -.01), (.075, .075, .080)), .03)
    d = smin(d, rod(P, (.17, 1.76, -.01), SH, .058), .03)
    d = smin(d, rod(P, (.19, 1.70, .070), (.300, 1.650, .040), .017), .008)
    d = smin(d, rod(P, (.19, 1.70, -.085), (.300, 1.640, -.055), .017), .008)
    return smin(d, disc(P, WR + (-.040, .0, 0), WR + (.044, .0, 0), .034, .006), .01)


ARM = [('chest', (.05, 1.7, 0), (.14, 1.7, 0)), ('clavicle_L', (.17, 1.76, 0), (.25, 1.74, -.01)), ('upperarm_L', SH * .85 + EL * .15, EL * .92 + SH * .08), ('lowerarm_L', EL * .92 + WR * .08, WR * .95 + EL * .05), ('hand_L', WR, HA)]
piece('Body_Arm', arm_body, (.12, 1.10, -.13), (.45, 1.84, .12), ARM, base='dark', tris=2250, voxel=.0042, mirror=True, height=lambda P: .0030 * np.sin(P[:, 1] * 2 * np.pi / .0145))
ua = Loft(SH, EL, [(.24, .070, .066, .072, .072), (.40, .086, .072, .084, .082), (.66, .083, .070, .080, .080), (.80, .072, .062, .070, .072)], power=2.6, end=.010)
piece('Armor_UpperArm', lambda P: np.minimum(ua(P), disc(P, (.40, 1.562, -.022), (.424, 1.558, -.022), .030, .005)), (.23, 1.46, -.14), (.45, 1.70, .10), 'upperarm_L', tris=1350, voxel=.0036, mirror=True,
      marks=[ring('S', .022, 1.560, .021, past=.36), ring('S', .022, 1.560, .007, .0025, past=.36), gap('F', (.24, 1.60), (.30, 1.590), (.348, 1.59), w=.0022, depth=.005), *screw('F', .325, 1.615, .008), dot('F', .300, 1.555), dot('F', .335, 1.53), dot('F', .398, 1.62), dot('F', .398, 1.525),
             L('F', (.285, 1.572), (.290, 1.525), (.310, 1.51)), L('S', (-.055, 1.62), (-.050, 1.50), past=.36), L('S', (.085, 1.62), (.080, 1.50), past=.36), L('B', (-.40, 1.60), (-.33, 1.585), (-.27, 1.60)), *screw('B', -.345, 1.54)])
fa = Loft(EL, WR, [(-.10, .062, .050, .058, .060), (.06, .080, .060, .074, .078), (.30, .088, .068, .084, .086), (.62, .078, .062, .076, .076), (.88, .060, .050, .062, .060), (.95, .055, .047, .058, .056)], power=2.35, end=.014)


def forearm(P):
    t, u, w = fa.local(P)
    d = fa(P)
    d = smax(d, -(w - .040 + .25 * (t - .05)) * step(.16, .06, t) - .06 * step(.06, .16, t), .012)  # open in the crook of the elbow
    d = smin(d, disc(P, EL + (.050, .004, 0), EL + (.094, .0, .0), .044, .007), .010)
    return smax(d, -disc(P, EL + (.086, .0, 0), EL + (.12, -.002, 0), .026, .002), .004)


ec = (-float(EL[2]), float(EL[1]) + .001)
piece('Armor_Forearm', forearm, (.27, 1.17, -.15), (.47, 1.52, .13), 'lowerarm_L', tris=2400, voxel=.0037, mirror=True,
      marks=[ring('S', *ec, .034, past=.36), Mark('dot', 'S', ec, w=.025, depth=.0005, past=.36), Mark('ring', 'S', [ec, (.013, 0)], w=.0022, depth=.002, color=(.35, .36, .38), past=.36),
             gap('F', (.335, 1.47), (.338, 1.38), (.350, 1.28), (.352, 1.17), curve=True, w=.0058, depth=.014), gap('F', (.352, 1.262), (.40, 1.250), (.45, 1.262), w=.0025, depth=.006), L('F', (.40, 1.40), (.392, 1.33), (.410, 1.300), (.445, 1.305)), dot('F', .375, 1.40), dot('F', .412, 1.275), dot('F', .365, 1.29), *dashes('F', .395, 1.355, 3, .002, .008, .020, .2),
             *screw('F', .318, 1.36, .008), dot('F', .322, 1.30), L('S', (.07, 1.38), (.030, 1.33), (.010, 1.24), past=.36), L('S', (-.055, 1.38), (-.050, 1.30), (-.075, 1.23), past=.36), *text('S', -.020, 1.325, .012, '1V1', color=(.06, .06, .065), past=.36), glow('S', (-.012, 1.270), (.004, 1.274), (.004, 1.278), (-.012, 1.274), past=.36), dot('S', .03, 1.29, past=.36),
             gap('B', (-.36, 1.50), (-.365, 1.19), w=.0025, depth=.006), L('B', (-.42, 1.35), (-.395, 1.27))])


def hand(P):
    ax = frame((0, -1, .20), (0, .2, 1))
    d = brick(P, (.371, 1.122, .050), (.052, .044, .019), .014, ax)
    d = smin(d, rod(P, WR + (0, .01, 0), (.371, 1.14, .046), .032, .030), .012)
    for g, (z, l, x) in FING.items():
        p = finger(g)
        r = .0118 if g != 'pinky' else .0104
        f = rod(P, p[0] + (-.004, .03, 0), p[0], r * .95, r)
        for i in range(3):
            f = smin(f, rod(P, p[i], p[i + 1], r * (1 - .07 * i), r * (.93 - .07 * i)), .004)
            f = smin(f, disc(P, p[i] - (0, 0, .0105), p[i] + (0, 0, .0105), r * 1.12, .003), .002)
        d = smin(d, f, .003)
    f = rod(P, (.362, 1.155, .062), THUMB[0], .015, .0145)
    for i in range(2):
        f = smin(f, rod(P, THUMB[i], THUMB[i + 1], .0138 - .001 * i, .0125 - .0015 * i), .004)
    return smin(d, f, .008)


HAND = [('hand_L', WR, HA + (0, .02, 0))] + [('%s_%02d_L' % (g, i + 1), finger(g)[i] * .9 + finger(g)[i + 1] * .1, finger(g)[i + 1] * .9 + finger(g)[i] * .1) for g in FING for i in range(3)] + [('thumb_%02d_L' % (i + 1), THUMB[i], THUMB[i + 1]) for i in range(2)]
piece('Body_Hand', hand, (.29, .955, -.03), (.42, 1.20, .15), HAND, base='dark', tris=3700, voxel=.0024, mirror=True, height=lambda P: .0008 * np.sin(P[:, 1] * 2 * np.pi / .0075))


def glove(P):
    ax = frame((0, -1, .20), (0, .2, 1))
    d = brick(P, (.394, 1.122, .050), (.046, .050, .012), .009, ax)
    for g in FING:
        p = finger(g)
        d = np.minimum(d, brick(P, (p[0] + p[1]) / 2 + (.010, .002, 0), (.017, .0090, .0062), .004, frame(p[1] - p[0], (0, 0, 1))))
        d = np.minimum(d, brick(P, (p[1] + p[2]) / 2 + (.0095, .004, 0), (.013, .0082, .0055), .0035, frame(p[2] - p[1], (0, 0, 1))))
    for z in (.028, .048, .070):
        d = np.minimum(d, disc(P, (.398, 1.100, z), (.4125, 1.100, z), .0088, .0025))
    return np.minimum(d, disc(P, (.398, 1.140, .046), (.415, 1.140, .046), .0195, .003))


piece('Armor_Glove', glove, (.35, .985, -.02), (.43, 1.19, .13), [('hand_L', WR, HA + (.02, .015, 0))] + [('%s_%02d_L' % (g, i + 1), finger(g)[i] + (.012, -.008, 0), finger(g)[i + 1] + (.012, .008, 0)) for g in FING for i in range(2)], tris=1850, voxel=.0024, mirror=True,
      marks=[ring('S', -.046, 1.140, .0135, .0014, past=.36), dot('S', -.046, 1.140, .008, past=.36), *[dot('S', -z, 1.100, .0035, past=.36) for z in (.028, .048, .070)]])


# ---------------------------------------------------------------- cloth
def scarf(P):
    x, y, z = P.T
    phi = np.arctan2(x, z)  # 0 in front
    r = np.hypot(x, z + .015)
    lean = .5 + .5 * np.cos(phi)
    d = np.full(len(P), 1, np.float32)
    for k, (r0, y0, droop, tall, wide, turn, n) in enumerate(((.168, 1.905, .125, .044, .017, .0, 5), (.186, 1.872, .135, .042, .019, .35, 7), (.196, 1.838, .115, .038, .020, -.4, 6), (.172, 1.850, .060, .060, .016, .9, 4))):
        yc = y0 - droop * lean ** 1.6 + .012 * np.sin(phi * 2 + turn * 4) + .006 * np.sin(n * phi + k)
        rc = r0 + .030 * lean ** 2 + .008 * np.sin(phi * 3 + k * 2) + .10 * (yc - y) * (y < yc)
        ca, sa = np.cos(.35 + .2 * np.sin(phi + turn)), np.sin(.35 + .2 * np.sin(phi + turn))
        a, b = (r - rc) * ca + (y - yc) * sa, -(r - rc) * sa + (y - yc) * ca
        fold = .0045 * np.sin(b * 230 + 3.0 * np.sin(phi * 1.5 + k) + k)
        d = smin(d, (np.hypot((a - fold) / wide, b / tall) - 1) * wide * .8, .010)
    return d


piece('Cloth_Scarf', scarf, (-.28, 1.66, -.28), (.28, 1.98, .28), [('chest', (0, 1.60, 0), (0, 1.84, 0)), ('neck', (0, 1.90, 0), (0, 1.95, 0))], base='cloth', tris=4800, voxel=.0045,
      height=lambda P: .0022 * noise(P * A(1, 2.2, 1), .05) + .0006 * noise(P, .012) + .00018 * noise(P, .0035))
s, t = np.meshgrid(np.linspace(-1, 1, 65), np.linspace(.0, 1, 30) ** .95)
cape_bones = [(n, a, b) for n, (a, b) in CAPE.items()] + [('chest', (0, 1.70, -.10), (0, 1.86, -.10))]
pieces.append(Sheet('Cloth_Cape', cape(s, t), (1.25, 1.95), cape_bones, .007, detail=.42))
s, t = np.meshgrid(np.linspace(-1, 1, 13), np.linspace(0, 1, 22))
x = s * (.050 + .008 * t) + .008 * t - .020
z = np.interp(t, [0, .3, .65, 1], [.150, .176, .190, .188]) + .007 * np.sin(s * 5 + 2.2 * t) * (.3 + t) - .012 * s ** 2
y = 1.205 - .43 * t + .022 * np.sin(s * 2.4 + .5) * t ** 6 + .012 * np.sin(s * 9) * t ** 8
pieces.append(Sheet('Cloth_Tabard', np.stack([x, y, z], -1), (.12, .44), [('tabard_%02d' % (i + 1), TAB[i], TAB[i + 1]) for i in range(3)], .005))


# ================================================================ idle
def move(p):
    wave = lambda n=1, off=0.0: np.sin(n * p - off)
    look = 11 * np.tanh(2.2 * wave(1, .5)) / np.tanh(2.2)
    out = {'pelvis': (.3 * wave(2, .3), .6 * wave(1, .2), .6 * wave(1)), 'spine_01': (.5 * wave(2), .4 * wave(1, .3), -.4 * wave(1)), 'spine_02': (.7 * wave(2, .1), .5 * wave(1, .4), -.4 * wave(1)),
           'chest': (-1.4 * wave(2, .3), .5 * wave(1, .5), 0), 'neck': (.8 * wave(2, .6), look * .4, 0), 'head': (1.2 * wave(1, 1.6), look * .6, 1.0 * wave(1, .9))}
    for s, S in SIDES:
        out['clavicle_' + S] = (0, 0, 1.1 * s * wave(2, .45))
        out['upperarm_' + S] = (1.2 * wave(1, .9 + .5 * s), 0, .8 * s * wave(2, .8))
        out['lowerarm_' + S] = (-1.5 - 1.5 * wave(1, 1.4 + .5 * s), 0, 0)
        out['hand_' + S] = (1.4 * wave(1, 1.9 + .5 * s), 0, 0)
        for k, f in enumerate(FING):
            for i in (1, 2, 3):
                out['%s_%02d_%s' % (f, i, S)] = (0, 0, -s * (2.5 + 2.5 * wave(2, 1.2 + .4 * k + .3 * s)))
    for j, k in enumerate('LMR'):  # wind in the cape, later and wider towards the hem
        for i in range(4):
            out['cape_%s_%02d' % (k, i + 1)] = ((.5 + .55 * i) * (wave(2, .6 + .75 * i + .5 * j) + .5 * wave(3, 1.1 * i + j)) + .3 * i, 0, (.3 + .35 * i) * wave(1, .8 * i + .7 * j))
    for i in range(3):
        out['tabard_%02d' % (i + 1)] = (-1.2 - (.9 + .8 * i) * wave(2, .8 + .8 * i), 0, (.8 + .5 * i) * wave(1, .5 + .7 * i))
    return out


def shift(p):
    return vec(.012 * np.sin(p), .005 * np.sin(2 * p) - .007, .004 * np.sin(p - .9))


# ================================================================ export
if __name__ == '__main__':
    only = sys.argv[sys.argv.index('--only') + 1].split(',') if '--only' in sys.argv else None
    if only:
        pieces = [p for p in pieces if any(o in p.name for o in only)]
    for p in pieces:
        p.build()
        p.unwrap()
        print('%-18s %6d triangles, %3d charts' % (p.name, len(p.F), p.chart.max() + 1), flush=True)
    EXPORT = os.path.join(HERE, '..', 'export')
    if SHAPE:
        files = {}
        for p in pieces:
            p.st = p.uv
    else:
        files = bake(pieces, SIZE, os.path.join(EXPORT, 'textures'), 'T_Vigil', log=lambda *a: print(*a, flush=True))
    white = (1, 1, 1)
    looks = {'Armor': dict(color=white, shininess=20, specular=.35, textures=files), 'Body': dict(color=white, shininess=26, specular=.4, textures=files), 'Cloth': dict(color=white, shininess=1.5, specular=.05, textures=files),
             'Glow': dict(color=(1, .30, .03), shininess=30, emissive=(1, .30, .03))}
    if files:
        for k in ('Armor', 'Body', 'Cloth'):
            looks[k]['emissive'] = white
    else:
        looks['Body']['color'], looks['Cloth']['color'], looks['Armor']['color'] = (.02, .02, .022), (.55, .5, .43), (.68, .68, .68)
    cm, bones = 100.0, []
    for b in m.bones:
        if b['parent'] < 0:
            pre, at = b['rot'], b['at']
        else:
            q = m.bones[b['parent']]
            pre, at = q['rot'].T @ b['rot'], q['rot'].T @ (b['at'] - q['at'])
        bones.append(dict(name=b['name'], parent=b['parent'], t=at * cm, pre=pre))
    other = {i: m.index[b['name'][:-2] + '_R'] if b['name'].endswith('_L') else i for i, b in enumerate(m.bones)}
    meshes = []
    for p in pieces:
        W = weigh(p.V, p.bone, m.index)
        for s, tag in ((1, '_L'), (-1, '_R')) if p.mirror else ((1, ''),):
            F, st = (p.F, p.st) if s > 0 else (p.F[:, ::-1], p.st[:, ::-1])
            w = {}
            for i, pairs in enumerate(W):
                for b, x in pairs:
                    k = w.setdefault(b if s > 0 else other[b], ([], []))
                    k[0].append(i); k[1].append(x)
            N = p.N[F].reshape(-1, 3) * (s, 1, 1)
            meshes.append(fbx_writer.Mesh(p.name + tag, p.V * (s * cm, cm, cm), list(F), N, st.reshape(-1, 2), ['M_Vigil_' + p.material] * len(F), w))
    clip = bake_motion(m, move, shift, [('thigh_' + S, 'calf_' + S, 'foot_' + S) for _, S in SIDES])
    clip['pos'] = {k: v * cm for k, v in clip['pos'].items()}
    used = {x.mats[0] for x in meshes}
    out = os.path.join(EXPORT, 'SK_Vigil.fbx')
    fbx_writer.write(out, bones, meshes, {'M_Vigil_' + k: v for k, v in looks.items() if 'M_Vigil_' + k in used}, [clip])
    print('%s: %d meshes, %d bones, %d triangles, %.1f MB' % (out, len(meshes), len(bones), sum(len(x.polys) for x in meshes), os.path.getsize(out) / 1e6))
