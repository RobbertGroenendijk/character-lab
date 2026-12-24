#!/usr/bin/env python3
"""Harrow: a hunched, gun-armed beast. Cable insides, smooth white armour shells with dark joints, one idle.

    python3 characters/mechanical/harrow/build/build.py     # needs numpy and scipy

Writes ../export/SK_Harrow.fbx. Units in here are metres, Y up, facing +Z; +X is the character's left.
"""
import os, sys
import numpy as np
from scipy.spatial.transform import Rotation as Rot

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, *['..'] * 4, 'tools'), os.path.join(HERE, *['..'] * 4, 'tools', 'mech')]
from kit import Mech, Shape, basis, box, norm, prism, vec

m = Mech('Harrow', seed=7)

# ================================================================ skeleton
m.bone('root', None, (0, 0, 0), (0, 0, 1))
m.bone('pelvis', 'root', (0, 1.62, -.55), (0, 1.80, -.25))
m.bone('spine_01', 'pelvis', (0, 1.80, -.25), (0, 2.02, .05))
m.bone('spine_02', 'spine_01', (0, 2.02, .05), (0, 2.22, .35))
m.bone('chest', 'spine_02', (0, 2.22, .35), (0, 2.14, .80))
m.bone('neck_01', 'chest', (0, 2.12, .80), (0, 2.02, 1.04))
m.bone('neck_02', 'neck_01', (0, 2.02, 1.04), (0, 1.92, 1.24))
m.bone('head', 'neck_02', (0, 1.92, 1.24), (0, 1.58, 1.84))
m.bone('jaw', 'head', (0, 1.80, 1.27), (0, 1.47, 1.70))

m.bone('clavicle_L', 'chest', (.24, 2.40, .40), (.88, 2.50, .48))
m.bone('upperarm_L', 'clavicle_L', (.88, 2.50, .48), (1.30, 1.52, .26))
m.bone('lowerarm_L', 'upperarm_L', (1.30, 1.52, .26), (1.46, .42, .72))
m.bone('hand_L', 'lowerarm_L', (1.46, .42, .72), (1.50, .20, .98))
PALM = vec(1.49, .24, .94)
FINGERS = {'thumb': (128, .30), 'index': (52, .50), 'middle': (22, .56), 'ring': (-8, .55), 'pinky': (-40, .48)}


def digit(name, parent, base, angle, length, side):
    """Three bones that arch up and come down on a claw point on the floor."""
    a = np.radians(angle) * -side
    d = vec(-np.sin(a), 0, np.cos(a)) if side else vec(np.sin(np.radians(angle)), 0, np.cos(np.radians(angle)))
    y = base[1]
    p = [base + d * length * .12, base + d * length * .42 + vec(0, .10 - y * .15, 0), base + d * length * .74 + vec(0, -.02 - y * .35, 0), None]
    p[3] = vec(*(base + d * length * 1.08)); p[3][1] = .005
    for i in range(3):
        m.bone('%s_%02d%s' % (name, i + 1, parent[-2:]), parent if i == 0 else '%s_%02d%s' % (name, i, parent[-2:]), p[i], p[i + 1])
    return p


for f, (ang, l) in FINGERS.items():
    digit(f, 'hand_L', PALM, ang, l, 1)

m.bone('clavicle_R', 'chest', (-.24, 2.42, .40), (-.92, 2.74, .52))
m.bone('upperarm_R', 'clavicle_R', (-.92, 2.74, .52), (-1.50, 2.66, .92))
m.bone('lowerarm_R', 'upperarm_R', (-1.50, 2.66, .92), (-1.76, 2.34, 1.42))
m.bone('weapon_R', 'lowerarm_R', (-1.76, 2.34, 1.42), (-2.12, 1.86, 2.16))
m.bone('barrels_R', 'weapon_R', (-2.12, 1.86, 2.16), (-2.34, 1.57, 2.61))

for s, S, fwd in ((1, 'L', 0.0), (-1, 'R', .20)):
    hip, knee, ankle, ball = vec(.40 * s, 1.55, -.55), vec(1.0 * s, 1.30, .08 + fwd), vec(1.02 * s, .62, -.52 + fwd), vec(1.10 * s, .17, -.10 + fwd)
    m.bone('thigh_' + S, 'pelvis', hip, knee)
    m.bone('calf_' + S, 'thigh_' + S, knee, ankle)
    m.bone('foot_' + S, 'calf_' + S, ankle, ball)
    for toe, ang, l in (('toe_in', -34, .46), ('toe_mid', 4, .54), ('toe_out', 40, .46), ('toe_back', 172, .34)):
        a = np.radians(ang) * s
        d = vec(np.sin(a), 0, np.cos(a))
        p0, p1 = ball + d * .05, ball + d * l * .5 + vec(0, .03, 0)
        p2 = ball + d * l
        p2[1] = .005
        m.bone('%s_01_%s' % (toe, S), 'foot_' + S, p0, p1)
        m.bone('%s_02_%s' % (toe, S), '%s_01_%s' % (toe, S), p1, p2)

TAIL = [vec(0, 1.66, -.92)]
for i, (pitch, yaw) in enumerate([(12, 4), (24, 10), (30, 20), (26, 34), (12, 48), (-8, 62), (-30, 76), (-52, 92), (-72, 112), (-84, 140)]):
    p, y, l = np.radians(pitch), np.radians(yaw), .30 - i * .013
    TAIL.append(TAIL[-1] + l * vec(np.cos(p) * np.sin(y), np.sin(p), -np.cos(p) * np.cos(y)))
for i in range(10):
    m.bone('tail_%02d' % (i + 1), 'pelvis' if i == 0 else 'tail_%02d' % i, TAIL[i], TAIL[i + 1])

BLADES = [((.24, 2.56, .42), (.74, 3.36, .10)), ((.27, 2.52, .10), (.92, 3.18, -.42)), ((.25, 2.30, -.20), (.72, 2.78, -.82))]
for i, (a, b) in enumerate(BLADES):
    for s, S in ((1, 'L'), (-1, 'R')):
        m.bone('blade_%02d_%s' % (i + 1, S), ['chest', 'spine_02', 'spine_01'][i], vec(a[0] * s, *a[1:]), vec(b[0] * s, *b[1:]))

J = m.at

# ================================================================ inside: cables with small parts
m.bundle([(0, 1.66, -.98), J('pelvis'), J('spine_01'), J('spine_02'), J('chest'), (0, 2.13, .86)], [.17, .27, .23, .28, .38, .22],
         ['pelvis', 'pelvis', 'spine_01', 'spine_02', 'chest'], 60, (.014, .034), 120, .055, .18, 2.4, (.035, .085))
m.bundle([(0, 2.16, .72), J('neck_01'), J('neck_02'), J('head'), (0, 1.80, 1.44)], [.20, .17, .145, .13, .10],
         ['chest', 'neck_01', 'neck_02', 'head'], 26, (.011, .022), 34, .035, .1)
m.bundle([(0, 1.79, 1.24), (0, 1.62, 1.50)], [.08, .05], ['jaw'], 9, (.008, .014), 8, .03, size=(.02, .035))
for s, S in ((1, 'L'), (-1, 'R')):
    hip, knee, ankle = J('thigh_' + S), J('calf_' + S), J('foot_' + S)
    ball = m.to('foot_' + S)
    m.bundle([(.10 * s, 1.66, -.52), hip, hip * .5 + knee * .5, knee, knee * .5 + ankle * .5, ankle, ball], [.18, .24, .26, .16, .12, .10, .10],
             ['pelvis', 'thigh_' + S, 'thigh_' + S, 'calf_' + S, 'calf_' + S, 'foot_' + S], 38, (.012, .029), 86, .05, .16, 2.6, (.03, .075))
    m.hub(knee, np.cross(knee - hip, ankle - knee), .125, 'calf_' + S, .30)
    m.hub(ankle, np.cross(ankle - knee, ball - ankle), .095, 'foot_' + S, .24)
    side = norm(np.cross(ankle - knee, (0, 1, 0)))
    for q in (-1, 1):
        m.rod(knee * .8 + ankle * .2 + side * q * .12, knee * .12 + ankle * .88 + side * q * .11, .026, 'calf_' + S)
        m.rod(ankle * .9 + ball * .1 + side * q * .10, ankle * .15 + ball * .85 + side * q * .09, .02, 'foot_' + S)
    for toe in ('toe_in', 'toe_mid', 'toe_out', 'toe_back'):
        a, b = '%s_01_%s' % (toe, S), '%s_02_%s' % (toe, S)
        m.bundle([ball, J(a), J(b), J(b) * .5 + m.to(b) * .5], [.07, .062, .05, .028], ['foot_' + S, a, b], 7, (.009, .017), 6, .035, .05, 1.5, (.02, .04))
        m.hub(J(b), np.cross(J(b) - J(a), (0, 1, 0)), .042, b, .10)

sh, el, wr = J('upperarm_L'), J('lowerarm_L'), J('hand_L')
m.bundle([(.12, 2.28, .36), J('clavicle_L'), sh, sh * .5 + el * .5, el, el * .55 + wr * .45, wr, PALM], [.20, .21, .20, .165, .13, .14, .10, .11],
         ['chest', 'clavicle_L', 'upperarm_L', 'upperarm_L', 'lowerarm_L', 'lowerarm_L', 'hand_L'], 40, (.012, .029), 110, .05, .16, 2.6, (.03, .075))
m.hub(el, np.cross(el - sh, wr - el), .115, 'lowerarm_L', .30)
m.hub(wr, (1, 0, .1), .085, 'hand_L', .24)
for q in (-1, 1):
    side = norm(np.cross(wr - el, (0, 0, 1))) * q
    m.rod(el * .82 + wr * .18 + side * .12, el * .1 + wr * .9 + side * .10, .026, 'lowerarm_L')
for f in FINGERS:
    a, b, c = ('%s_%02d_L' % (f, i) for i in (1, 2, 3))
    m.bundle([PALM, J(a), J(b), J(c), J(c) * .5 + m.to(c) * .5], [.075, .058, .048, .04, .022], ['hand_L', a, b, c], 7, (.008, .016), 7, .035, .05, 1.5, (.02, .038))
    for k in (b, c):
        m.hub(J(k), np.cross(m.to(k) - J(k), (0, 1, 0)), .038, k, .09)

shr, elr, gun, muz = J('upperarm_R'), J('lowerarm_R'), J('weapon_R'), J('barrels_R')
m.bundle([(-.12, 2.30, .36), J('clavicle_R'), shr, shr * .5 + elr * .5, elr, gun, gun * .55 + muz * .45, gun * .1 + muz * .9], [.20, .21, .20, .165, .15, .165, .17, .13],
         ['chest', 'clavicle_R', 'upperarm_R', 'upperarm_R', 'lowerarm_R', 'weapon_R', 'weapon_R'], 40, (.012, .029), 110, .05, .16, 2.6, (.03, .075))
m.hub(elr, np.cross(elr - shr, gun - elr), .125, 'lowerarm_R', .32)
m.hub(gun, (0, 1, .3), .115, 'weapon_R', .30)

m.bundle(TAIL, np.linspace(.15, .045, 11), ['tail_%02d' % (i + 1) for i in range(10)], 20, (.010, .022), 60, .05, .08, 3.5, (.025, .055))
for i in range(1, 10):
    m.hub(TAIL[i], (1, 0, .3) if i < 5 else np.cross(TAIL[i + 1] - TAIL[i], (0, 1, .1)), .085 - i * .0055, 'tail_%02d' % (i + 1), .20 - i * .013)

# ---------------------------------------------------------------- the gun: its own mesh, turning on its own bone
G = m.extra['Weapon_Barrels'] = Shape()
ax, w = basis(m.to('barrels_R') - muz), [(m.index['barrels_R'], 1.0)]
for x, l, r, mat in ((-.12, .16, .135, 'Steel_Dark'), (.02, .05, .15, 'Part_Steel'), (.24, .05, .145, 'Steel_Dark'), (.44, .06, .15, 'Steel_Dark'), (.49, .02, .135, 'Part_Steel')):
    prism(G, muz, ax, l, r, r, 16, mat, w, x)
prism(G, muz, ax, .66, .045, .045, 8, 'Cable_Dark', w, .22)
for j in range(8):
    a = j * np.pi / 4
    q = muz + .10 * (np.cos(a) * ax[1] + np.sin(a) * ax[2])
    prism(G, q, ax, .74, .029, .029, 8, 'Steel_Dark', w, .25)
    prism(G, q, ax, .05, .037, .037, 8, 'Part_Steel', w, .60)
    prism(G, q, ax, .004, .02, .02, 8, 'Cable_Black', w, .6275)
    prism(G, q, ax, .02, .035, .035, 8, 'Part_Brass', w, .12)


# ================================================================ outside: armour, every piece separate
class On:
    """Place plates along a bone: x runs 0 to 1 along it, o is out, s is sideways (metres)."""

    def __init__(self, a, b, out, side=1):
        self.a, self.d = vec(*a), np.subtract(b, a)
        ax = basis(self.d, out)
        self.o, self.s = ax[1], ax[2] * side
        self.x = ax[0]

    def p(self, *pts):
        return [self.a + self.d * x + self.o * o + self.s * s for x, o, s in pts]

    def n(self, x, o, s):
        return self.x * x + self.o * o + self.s * s


def both(fn):
    fn(1, 'L')
    fn(-1, 'R')


mir = lambda pts, s: [vec(p[0] * s, p[1], p[2]) for p in pts]


# Silhouettes for the shells: (position along the part, lowest, highest) at every kink
SHIELD = [(0, .28, .70), (.14, .04, .96), (.66, 0, 1), (.90, .20, .80), (1, .42, .60)]
SLANT = [(0, .02, .66), (.12, 0, .94), (.62, .03, 1), (.86, .16, .98), (1, .50, .84)]
BLOCK = [(0, .18, .86), (.09, 0, 1), (.84, 0, 1), (1, .14, .74)]
WEDGE = [(0, .36, .64), (.24, .06, .94), (.70, .02, .98), (1, .30, .70)]
SH = dict(style='shell')
DK = dict(style='shell', mat='Armor_Dark', rows=4, planes=4, thick=.014, round_=.006)
FIN = [(0, .10, .12), (.18, .19, .15), (.84, .17, .13), (.95, .11, .13), (1, .02, .10)]


def fin(k=1.0):
    return [(t, f * k, q * k) for t, f, q in FIN]


@both
def leg(s, S):
    hip, knee, ankle, ball = J('thigh_' + S), J('calf_' + S), J('foot_' + S), m.to('foot_' + S)
    mid = hip * .5 + knee * .5
    t = On(hip, knee, (s * .55, .85, -.1), s)
    q = m.wrap('Thigh_Outer_' + S, 'thigh_' + S, t, [-.34, .04, .50, 1.02], [(.30, .32), (.44, .43), (.42, .41), (.27, .28)], -48, 118, 10,
               ridge=[(66, .10, 34)], outline=SLANT, cuts=[[(0, .36), (.40, .36), (.55, .27), (1, .27)]], across=[.30], slots=9, strut=mid, **SH)
    m.port(q, .17, .66, .062)
    if s > 0:
        q.digits(.52, .50, '07', .11, 90)
    q.slit(.78, .62, .20, .010, 90, 'Accent_Red')
    m.wrap('Thigh_Rear_' + S, 'thigh_' + S, t, [-.16, .16, .62, .92], [(.29, .32), (.37, .39), (.34, .35), (.25, .26)], -146, -70, 10,
           ridge=[(-104, .10, 30)], outline=WEDGE, slots=4, strut=mid, **SH)
    q = m.leaf('Knee_Cap_' + S, 'calf_' + S, [knee + v for v in (vec(-.04 * s, .29, -.04), vec(.09 * s, .20, .19), vec(.13 * s, -.04, .25), vec(.10 * s, -.30, .17))],
               (s * .45, .15, 1), [.15, .18, .17, .11], fold=.75, outline=SHIELD, slots=2, rows=9, cols=10, **SH)
    q.slit(.60, .50, .13, .010, 90, 'Accent_Red')
    c = On(knee, ankle, (0, .3, 1), s)
    q = m.wrap('Shin_Front_' + S, 'calf_' + S, c, [.10, .34, .74, 1.10], [.215, .265, .225, .19], -92, 92, 0, ridge=[(0, .16, 46)], outline=SLANT,
               cuts=[[(0, .30), (.45, .30), (.62, .38), (1, .38)]], slots=6, strut=knee * .55 + ankle * .45, **SH)
    m.wrap('Shin_Rear_' + S, 'calf_' + S, c, [.22, .46, .80], [.20, .235, .18], 122, 238, 0, ridge=[(180, .16, 40)], outline=WEDGE, slots=2, mat='Armor_Dark', rows=8, cols=10, **SH)
    m.slab('Shin_Fin_' + S, 'calf_' + S, *c.p((.48, -.20, 0), (.04, -.58, 0)), c.n(1, 0, 0), fin(.55), .045, slots=2)
    f = On(ankle, ball, (0, .5, 1), s)
    m.wrap('Foot_' + S, 'foot_' + S, f, [-.10, .40, 1.10], [.145, .185, .155], -100, 100, 0, ridge=[(0, .18, 60)], outline=BLOCK, across=[.46], mat='Armor_Dark', rows=8, cols=10, thick=.02, round_=.008, **SH)
    m.slab('Heel_Spur_' + S, 'foot_' + S, *f.p((.06, -.10, 0), (.02, -.36, 0)), f.n(1, 0, 0), fin(.40), .05, mat='Armor_Dark')
    for toe in ('toe_in', 'toe_mid', 'toe_out', 'toe_back'):
        a, e = '%s_01_%s' % (toe, S), '%s_02_%s' % (toe, S)
        q = On(J(a), m.to(a), (0, 1, 0), s)
        m.wrap('%s_Plate_%s' % (toe, S), a, q, [-.12, .45, 1.05], [.066, .080, .070], -88, 88, 0, ridge=[(0, .16, 60)], outline=BLOCK, **DK)
        q = On(J(e), m.to(e), (0, 1, 0))
        m.blade('%s_Claw_%s' % (toe, S), e, q.p((.05, .035, 0), (.38, .06, 0), (.75, .035, 0), (1.08, 0, 0)), q.n(0, 1, 0), [.055, .062, .034], [.055, .050, .024], 'Armor_Dark')


# ---------------------------------------------------------------- planted arm
a = On(sh, el, (1, .25, 0))
q = m.leaf('Shoulder_L', 'clavicle_L', [vec(.42, 2.76, .40), vec(.80, 2.99, .46), vec(1.20, 2.85, .48), vec(1.42, 2.48, .48), vec(1.40, 2.06, .44)],
           [(-.2, 1, 0), (.1, 1, 0), (.7, .75, 0), (1, .2, 0), (1, 0, 0)], [.28, .38, .42, .40, .30], fold=.80, outline=[(0, .22, .80), (.12, .02, .98), (.52, 0, 1), (.70, .10, 1), (.86, .16, .84), (1, .30, .70)],
           cuts=[[(0, .68), (.36, .68), (.50, .76), (1, .76)]], across=[.34], slots=12, rows=14, cols=14, thick=.04, strut=sh, **SH)
m.port(q, .55, .30, .085)
q.digits(.22, .42, '07', .15, 90)
q.slit(.78, .52, .30, .011, 90, 'Accent_Red')
q = m.wrap('UpperArm_Outer_L', 'upperarm_L', a, [.42, .66, .98], [.225, .255, .20], -62, 78, 8, ridge=[(20, .10, 34)], outline=SLANT, slots=4, rows=8, cols=10, strut=sh * .4 + el * .6, **SH)
m.leaf('Elbow_Cap_L', 'lowerarm_L', [el + v for v in (vec(.04, .24, -.12), vec(.14, .06, -.25), vec(.12, -.16, -.24), vec(.06, -.34, -.14))], (.45, .1, -1), [.12, .16, .15, .09], fold=.7, outline=SHIELD, slots=1, rows=8, cols=10, **SH)
f = On(el, wr, (1, 0, .1))
q = m.wrap('Forearm_Outer_L', 'lowerarm_L', f, [-.02, .26, .66, 1.02], [.235, .305, .255, .175], -66, 74, 8, ridge=[(14, .10, 36)], outline=SLANT,
           cuts=[[(0, .64), (.36, .64), (.52, .72), (1, .72)]], across=[.62], slots=8, strut=el * .5 + wr * .5, **SH)
m.port(q, .26, .34, .058)
q.slit(.80, .46, .15, .010, 90, 'Accent_Red')
m.wrap('Forearm_Inner_L', 'lowerarm_L', f, [.18, .42, .74, .98], [.20, .245, .20, .155], 116, 238, 8, ridge=[(170, .10, 40)], outline=WEDGE, slots=4, **SH)
m.slab('Forearm_Fin_L', 'lowerarm_L', *f.p((.66, .24, -.13), (-.26, .44, -.26)), f.n(0, 1, -.3), fin(.62), .055, slots=4, stripe=.80)
m.leaf('Hand_L', 'hand_L', [vec(1.46, .58, .72), vec(1.50, .49, .92), vec(1.52, .27, 1.13)], (.05, .75, .65), [.12, .165, .13], fold=.6, outline=BLOCK, mat='Armor_Dark', rows=7, cols=10, thick=.02, round_=.008, **SH)
for g in FINGERS:
    for i in (1, 2):
        b = '%s_%02d_L' % (g, i)
        q = On(J(b), m.to(b), (0, 1, 0))
        m.wrap('%s_Plate_%d_L' % (g, i), b, q, [-.06, .5, 1.02], [.056, .070, .058], -86, 86, 0, ridge=[(0, .16, 60)], outline=BLOCK, **DK)
    b = g + '_03_L'
    q = On(J(b), m.to(b), (0, 1, 0))
    m.blade(g + '_Claw_L', b, q.p((.02, .025, 0), (.32, .05, 0), (.70, .032, 0), (1.05, 0, 0)), q.n(0, 1, 0), [.046, .054, .032], [.046, .044, .022], 'Armor_Dark')

# ---------------------------------------------------------------- gun arm
q = m.leaf('Shoulder_R', 'clavicle_R', [vec(-.42, 2.92, .36), vec(-.80, 3.17, .44), vec(-1.18, 3.12, .66), vec(-1.46, 2.86, .86), vec(-1.56, 2.50, .96)],
           [(.2, 1, 0), (0, 1, .1), (-.4, 1, .2), (-.8, .5, .3), (-.8, .2, .4)], [.28, .37, .40, .37, .28], fold=.80, outline=[(0, .22, .80), (.12, .02, .98), (.52, 0, 1), (.70, .10, 1), (.86, .16, .84), (1, .30, .70)],
           cuts=[[(0, .68), (.36, .68), (.50, .76), (1, .76)]], across=[.34], slots=12, rows=14, cols=14, thick=.04, strut=shr, **SH)
m.port(q, .55, .30, .085)
q.slit(.78, .52, .28, .011, 90, 'Accent_Red')
u = On(shr, elr, (0, 1, 0), -1)
m.wrap('UpperArm_Under_R', 'upperarm_R', u, [.40, .66, .98], [.22, .25, .20], 106, 246, 0, ridge=[(176, .12, 44)], outline=WEDGE, slots=4, rows=8, cols=10, **SH)
m.leaf('Elbow_Cap_R', 'lowerarm_R', [elr + v for v in (vec(.14, .24, -.14), vec(-.07, .27, .02), vec(-.22, .14, .14), vec(-.29, -.08, .24))], (-.7, .7, -.1), [.13, .17, .16, .10], fold=.7, outline=SHIELD, slots=2, rows=8, cols=10, **SH)
e = On(elr, gun, (-.4, 1, .2), -1)
m.wrap('Forearm_R', 'lowerarm_R', e, [.34, .62, 1.00], [.235, .27, .23], -78, 78, 0, ridge=[(0, .12, 50)], outline=BLOCK, slots=3, rows=8, cols=10, strut=elr * .4 + gun * .6, **SH)
g = On(gun, muz, (0, 1, 0), -1)
half = gun * .5 + muz * .5
q = m.wrap('Gun_Upper_R', 'weapon_R', g, [-.10, .20, .74, 1.06], [.27, .345, .325, .245], -64, 64, 0, ridge=[(-34, .10, 24), (34, .10, 24)], outline=BLOCK,
           across=[.36], cuts=[[(0, .5), (.30, .5), (.36, .62), (1, .62)]], slots=9, thick=.04, strut=half, **SH)
q.digits(.66, .32, '07', .10, 90)
q.slit(.90, .50, .24, .011, 90, 'Accent_Red')
for k in range(4):
    q.slit(.50 + k * .055, .80, .10, .016, 90, 'Glow' if k == 1 else 'Mark_Black')
for o, side in ((1, 'A'), (-1, 'B')):
    q = m.wrap('Gun_Side%s_R' % side, 'weapon_R', g, [-.04, .24, .74, 1.02], [.255, .325, .305, .23], 78 * o, 146 * o, 0, ridge=[(112 * o, .10, 34)], outline=SLANT, slots=5, thick=.04, strut=half, **SH)
    m.port(q, .32, .52, .066)
m.wrap('Gun_Under_R', 'weapon_R', g, [.16, .40, .76, .96], [.22, .265, .25, .21], 160, 200, 0, outline=BLOCK, mat='Armor_Dark', rows=8, cols=6, **SH)
m.slab('Gun_Fin_1_R', 'weapon_R', *g.p((-.30, .42, -.16), (1.30, .40, -.16)), g.n(0, 1, 0), fin(.70), .06, slots=6, stripe=.86)
m.slab('Gun_Fin_2_R', 'weapon_R', *g.p((-.18, .42, .16), (1.12, .40, .16)), g.n(0, 1, 0), fin(.62), .06, slots=5)

# ---------------------------------------------------------------- torso: shells on top, open and dark underneath
q = m.leaf('Back_1', 'chest', [vec(0, 2.52, 1.14), vec(0, 2.78, .78), vec(0, 2.86, .36), vec(0, 2.74, -.02)], [(0, 1, .5), (0, 1, .2), (0, 1, 0), (0, 1, -.3)], [.17, .36, .42, .36], fold=.55,
           outline=[(0, .34, .66), (.20, .10, .90), (.60, 0, 1), (.88, .06, .94), (1, .26, .74)], cuts=[[(0, .36), (.35, .36), (.55, .28), (1, .28)], [(0, .64), (.35, .64), (.55, .72), (1, .72)]], across=[.62], slots=10, rows=14, cols=14, thick=.04, strut=(0, 2.35, .45), **SH)
q.slit(.40, .50, .16, .011, 90, 'Accent_Red')
m.leaf('Back_2', 'spine_02', [vec(0, 2.72, .04), vec(0, 2.58, -.18), vec(0, 2.38, -.38)], (0, 1, -.5), [.33, .36, .28], fold=.6, outline=BLOCK, slots=5, rows=8, cols=12, **SH)
m.leaf('Back_3', 'spine_01', [vec(0, 2.38, -.32), vec(0, 2.24, -.52), vec(0, 2.06, -.70)], (0, 1, -.7), [.26, .30, .24], fold=.6, outline=BLOCK, slots=4, rows=8, cols=12, **SH)
m.leaf('Back_4', 'pelvis', [vec(0, 2.12, -.60), vec(0, 2.06, -.82), vec(0, 1.88, -1.12)], (0, 1, -.4), [.26, .28, .18], fold=.7, outline=SHIELD, slots=4, rows=8, cols=12, **SH)
m.leaf('Pelvis_Guard', 'pelvis', [vec(0, 1.58, -.18), vec(0, 1.34, -.10), vec(0, .98, -.24)], (0, -.1, 1), [.15, .18, .10], fold=.75, outline=SHIELD, slots=2, rows=8, cols=10, **SH)


@both
def body(s, S):
    # collar: tall curved guards that frame the head
    q = m.leaf('Collar_' + S, 'chest', mir([(.46, 1.56, 1.02), (.60, 1.92, 1.06), (.66, 2.40, .90), (.56, 2.96, .42)], s),
               [vec(.55 * s, -.2, .85), vec(.62 * s, 0, .8), vec(.72 * s, .25, .65), vec(.7 * s, .6, .4)], [.17, .235, .25, .18], fold=.75,
               outline=[(0, .40, .62), (.22, .08, .90), (.62, 0, 1), (.84, .10, .96), (1, .44, .80)], cuts=[[(0, .5), (.40, .5), (.56, .38), (1, .38)]], slots=8, rows=12, cols=12, thick=.036, strut=(.14 * s, 2.2, .62), **SH)
    q.slit(.34, .70, .13, .010, 90, 'Accent_Red')
    m.leaf('Rib_' + S, 'spine_02', mir([(.44, 2.52, .02), (.56, 2.22, .08), (.52, 1.90, .20), (.36, 1.66, .34)], s), (1 * s, 0, 0), [.13, .15, .13, .08], fold=.5, outline=SLANT, slots=3, rows=10, cols=8, **SH)
    q = m.leaf('Hip_Guard_' + S, 'pelvis', mir([(.20, 2.10, -.68), (.44, 2.05, -.70), (.66, 1.86, -.76), (.76, 1.52, -.88)], s), [vec(.3 * s, 1, -.2), vec(.6 * s, 1, -.2), vec(1 * s, .6, -.3), vec(1 * s, .1, -.4)],
               [.20, .26, .25, .17], fold=.65, outline=SLANT, across=[.42], slots=5, **SH)
    for i, (p, q) in enumerate(BLADES):  # back fins: long slabs instead of spikes
        b = 'blade_%02d_%s' % (i + 1, S)
        p, q = vec(p[0] * s, *p[1:]), vec(q[0] * s, *q[1:])
        d, k = q - p, 1.05 - i * .17
        m.slab('Back_Fin_%d_%s' % (i + 1, S), b, p - d * .04, q + d * .10, (0, -.35, 1), fin(k), .085 * k, slots=6, stripe=.80 if i == 0 else None)
        m.hub(p, np.cross(d, (0, 0, 1)), .07, b, .16)
        a = m.bones[m.bones[m.index[b]]['parent']]
        for z in (-.06, .06):  # brackets down to the spine
            m.rod((a['at'] + a['to']) / 2 + vec(.10 * s, .06, z), p + vec(0, 0, z * .5), .022, a['name'])


# heavy hoses that hang from the body
for a, ba, b, bb, sag, rad, out in (
        (vec(.62, 2.52, .02), 'clavicle_L', vec(.34, 1.92, -.62), 'pelvis', .55, .040, (.26, 0, -.30)),
        (vec(.72, 2.46, -.02), 'clavicle_L', vec(.40, 1.86, -.70), 'pelvis', .80, .034, (.38, 0, -.42)),
        (vec(-.60, 2.62, .06), 'clavicle_R', vec(-.34, 1.92, -.62), 'pelvis', .58, .040, (-.26, 0, -.30)),
        (vec(-.70, 2.58, .02), 'clavicle_R', vec(-.40, 1.86, -.70), 'pelvis', .88, .034, (-.40, 0, -.42)),
        (elr + vec(.10, -.16, -.02), 'lowerarm_R', vec(-.40, 2.24, .62), 'chest', .44, .036, (0, 0, .06)),
        (elr + vec(.02, -.18, .06), 'lowerarm_R', vec(-.36, 2.10, .70), 'chest', .62, .030, (0, 0, .10)),
        (el + vec(-.12, .06, .02), 'lowerarm_L', vec(.38, 2.16, .52), 'chest', .30, .032, (0, 0, .10)),
        (vec(.20, 2.02, .78), 'chest', vec(.14, 1.60, -.24), 'pelvis', .16, .030, (.06, 0, .04)),
        (vec(-.20, 2.02, .78), 'chest', vec(-.14, 1.60, -.24), 'pelvis', .20, .030, (-.06, 0, .04))):
    m.hose(a, ba, b, bb, sag, rad, out)

# ---------------------------------------------------------------- tail: one curved cover per segment
for i in range(10):
    b, k = 'tail_%02d' % (i + 1), 1 - i * .065
    t = On(TAIL[i], TAIL[i + 1], (0, 1, 0) if i < 6 else (TAIL[i] - vec(TAIL[6][0] - .25, 1.9, TAIL[6][2] + .1)))
    m.wrap('Tail_%02d' % (i + 1), b, t, [-.06, .45, 1.06], [.175 * k, .20 * k, .185 * k], -96, 96, 0, ridge=[(0, .14, 50)], outline=SHIELD, slots=1 if i < 7 else 0, rows=6, cols=10, thick=.02, round_=.008, **SH)
t = On(TAIL[9], TAIL[10], (0, 0, 1))
m.slab('Tail_Fin', 'tail_10', *t.p((.5, 0, 0), (2.9, 0, 0)), t.n(0, 1, 0), [(0, .05, .05), (.25, .10, .08), (.7, .07, .06), (1, .005, .01)], .05, slots=2)

# ---------------------------------------------------------------- head: a long smooth wedge
k = On(J('head'), m.to('head'), (0, 1, .4))
k.o, k.s = k.o * 1.28, k.s * 1.28
P = lambda *pts: k.p(*pts)
m.grow = 1.28
HD = dict(style='shell', rows=10, cols=10, planes=4, thick=.022, round_=.008)
q = m.leaf('Head_Crest', 'head', P((-.52, .30, 0), (-.06, .275, 0), (.42, .20, 0), (1.12, .00, 0)), k.n(0, 1, 0), [.10, .125, .105, .05], fold=.55,
           outline=[(0, .30, .70), (.16, .06, .94), (.55, 0, 1), (1, .20, .80)], slots=4, **HD)
q.slit(.62, .50, .12, .009, 0, 'Accent_Red')
m.leaf('Jaw_Chin', 'jaw', [vec(0, 1.62, 1.26), vec(0, 1.44, 1.52), vec(0, 1.45, 1.78)], (0, -1, .4), [.09, .10, .05], fold=.7, outline=SHIELD, **HD)
for s, S in ((1, 'L'), (-1, 'R')):
    q = s * (1 if k.s[0] > 0 else -1)
    m.leaf('Head_Brow_' + S, 'head', P((-.62, .35, .28 * q), (-.08, .25, .20 * q), (.42, .145, .125 * q), (1.02, -.02, .04 * q)), k.n(0, .75, .7 * q), [.06, .09, .08, .035], fold=.45,
           outline=[(0, .30, .60), (.20, .02, .98), (.70, 0, 1), (1, .25, .75)], slots=3, **HD)
    m.leaf('Head_Cheek_' + S, 'head', P((-.28, -.04, .235 * q), (.16, -.105, .205 * q), (.92, -.10, .06 * q)), k.n(0, -.25, 1 * q), [.09, .105, .045], fold=.45, outline=SLANT, slots=2, **HD)
    m.slab('Head_Fin_' + S, 'head', *P((-.10, .24, .24 * q), (-1.10, .38, .33 * q)), k.n(0, 1, 0), fin(.32), .038, bevel=.009, slots=2)
    m.leaf('Jaw_Side_' + S, 'jaw', [vec(.14 * s, 1.74, 1.28), vec(.13 * s, 1.57, 1.46), vec(.05 * s, 1.49, 1.74)], (1 * s, -.25, .2), [.055, .065, .03], fold=.45, outline=SHIELD, mat='Armor_Dark', **HD)
    w = [(m.index['head'], 1.0)]
    eye = P((.10, .070, .225 * q), (.52, .012, .150 * q))
    ax = basis(eye[1] - eye[0], k.n(0, .45, .9 * q))
    box(m.parts, (eye[0] + eye[1]) / 2, ax, (np.linalg.norm(eye[1] - eye[0]), .042, .05), 'Glow', w, .25)
    box(m.parts, (eye[0] + eye[1]) / 2, ax, (np.linalg.norm(eye[1] - eye[0]) * 1.15, .06, .035), 'Steel_Dark', w, .2)
    for e in eye:  # stalks that carry the eyes
        m.rod(e - k.s * .125 * q - k.o * .05, e, .013, 'head')


m.grow = 1.0

# ================================================================ idle
FPS, SECONDS = 30, 6
frames = FPS * SECONDS + 1
bones = m.bones
rest = [np.block([[b['rot'], b['at'][:, None]], [np.zeros((1, 3)), 1]]) for b in bones]
local = [rest[i] if b['parent'] < 0 else np.linalg.inv(rest[b['parent']]) @ rest[i] for i, b in enumerate(bones)]


def turn(a, b):
    """The smallest rotation that takes direction a to direction b."""
    a, b = norm(a), norm(b)
    c = np.cross(a, b)
    s = np.linalg.norm(c)
    return np.eye(3) if s < 1e-9 else Rot.from_rotvec(c / s * np.arctan2(s, a.dot(b))).as_matrix()


def swing(world, x=0, y=0, z=0):
    return Rot.from_euler('xyz', [x, y, z], degrees=True).as_matrix() @ world


def pose(f):
    """World matrices of all bones at frame f. Everything repeats after SECONDS."""
    p = 2 * np.pi * f / (frames - 1)
    wave = lambda n=1, off=0.0: np.sin(n * p - off)
    breath = wave(2)
    world = [None] * len(bones)
    look = 11 * np.tanh(2.2 * wave(1, .5)) / np.tanh(2.2)  # looks to one side, holds, looks to the other
    extra = {  # degrees around world axes: x nods, y turns, z leans
        'spine_01': (.8 * breath, .7 * wave(1, .3), .5 * wave(1)), 'spine_02': (.9 * breath, 1.0 * wave(1, .3), .4 * wave(1)),
        'chest': (-1.5 * wave(2, .4), 1.0 * wave(1, .4), 0), 'neck_01': (1.2 * wave(2, .7), look * .3, 0),
        'neck_02': (-1.0 * wave(2, .9), look * .3, 0), 'head': (2.2 * wave(1, 1.6), look * .5, 2.2 * wave(1, .9)),
        'jaw': (2.2 + 2.2 * wave(2, 1.1), 0, 0), 'clavicle_R': (0, 1.0 * wave(1, .6), -1.3 * wave(2, .5)),
        'upperarm_R': (1.5 * wave(1, .8), 2.2 * wave(1, .7), 0), 'lowerarm_R': (1.4 * wave(2, 1.2), 1.6 * wave(1, .9), 0),
        'weapon_R': (2.4 * wave(1, 1.2), 3.0 * wave(1, 1.0), 0), 'clavicle_L': (0, 0, .9 * wave(2, .5)),
    }
    for i in range(10):
        extra['tail_%02d' % (i + 1)] = (1.1 * wave(2, .5 * i), 3.2 * wave(1, .42 * i), 0)
    for i in range(3):
        for s, S in ((1, 'L'), (-1, 'R')):
            extra['blade_%02d_%s' % (i + 1, S)] = (-1.6 * wave(2, .5 + .35 * i), 0, -2.6 * s * wave(2, .5 + .35 * i))
    for i, b in enumerate(bones):
        q = local[i] if b['parent'] < 0 else world[b['parent']] @ local[i]
        name = b['name']
        if name == 'pelvis':
            q = q.copy()
            q[:3, 3] += vec(.030 * wave(1), .022 * breath - .012, .014 * wave(1, .9))
            q[:3, :3] = swing(q[:3, :3], .7 * wave(2, .3), .8 * wave(1, .2), .9 * wave(1))
        elif name in extra:
            q = q.copy()
            q[:3, :3] = swing(q[:3, :3], *extra[name])
        elif name == 'barrels_R':  # two eased turns of a quarter circle; the eight barrels make the loop seamless
            u = f / (frames - 1)
            step = lambda a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((u - a) / (b - a), 0, 1))
            q = q.copy()
            q[:3, :3] = q[:3, :3] @ Rot.from_euler('x', 90 * step(.30, .46) + 90 * step(.62, .80), degrees=True).as_matrix()
        world[i] = q
        # feet and the planted hand stay put: bend the two bones above them to reach
        for top, low, end in (('thigh_L', 'calf_L', 'foot_L'), ('thigh_R', 'calf_R', 'foot_R'), ('upperarm_L', 'lowerarm_L', 'hand_L')):
            if name in (top, low, end):
                a, c, e = (m.index[n] for n in (top, low, end))
                H, target = (world[a] if name == top else world[a])[:3, 3], rest[e][:3, 3]
                l1, l2 = np.linalg.norm(local[c][:3, 3]), np.linalg.norm(local[e][:3, 3])
                line = target - H
                d = np.linalg.norm(line)
                assert d < l1 + l2, (name, f)
                x = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
                pole = rest[c][:3, 3] - rest[a][:3, 3]
                pole = norm(pole - norm(line) * pole.dot(norm(line)))
                mid = H + norm(line) * x + pole * np.sqrt(l1 * l1 - x * x)
                q = np.eye(4)
                if name == top:
                    q[:3, :3], q[:3, 3] = turn(rest[c][:3, 3] - rest[a][:3, 3], mid - H) @ rest[a][:3, :3], H
                elif name == low:
                    q[:3, :3], q[:3, 3] = turn(rest[e][:3, 3] - rest[c][:3, 3], target - mid) @ rest[c][:3, :3], mid
                else:
                    q = rest[e].copy()
                world[i] = q
    return world


rot, pos = {i: [] for i in range(len(bones))}, []
for f in range(frames):
    world = pose(f)
    for i, b in enumerate(bones):
        q = world[i] if b['parent'] < 0 else np.linalg.inv(world[b['parent']]) @ world[i]
        rot[i].append(Rot.from_matrix(local[i][:3, :3].T @ q[:3, :3]).as_euler('xyz', degrees=True))
        if b['name'] == 'pelvis':
            pos.append(q[:3, 3])
rot = {i: np.unwrap(np.array(v), axis=0, period=360) for i, v in rot.items()}
if __name__ == '__main__':
    m.export(os.path.join(HERE, '..', 'export', 'SK_Harrow.fbx'), [dict(name='Idle', fps=FPS, rot=rot, pos={m.index['pelvis']: np.array(pos)})])
