#!/usr/bin/env python3
"""Harrow: an upright mechanical beast. Cable insides, layered white armour shells with dark joints, one idle.

    python3 characters/mechanical/harrow/build/build.py     # needs numpy and scipy
    python3 characters/mechanical/harrow/build/build.py --high   # SK_Harrow_High.fbx, about four times the triangles

Writes ../export/SK_Harrow.fbx. Units in here are metres, Y up, facing +Z; +X is the character's left.

The parts are modelled in a crouch with both hands on the floor, where everything is easy to place. Near the end the
whole model moves into its neutral rest pose (see "neutral pose"), which is what the FBX contains.
"""
import os, sys
import numpy as np
from scipy.spatial.transform import Rotation as Rot

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, *['..'] * 4, 'tools'), os.path.join(HERE, *['..'] * 4, 'tools', 'mech')]
from kit import Mech, basis, box, norm, vec

HIGH = '--high' in sys.argv  # the same model at full detail, for baking or close-ups
m = Mech('Harrow', seed=7, low=not HIGH)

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

FINGERS = {'thumb': (128, .30), 'index': (46, .48), 'middle': (18, .55), 'ring': (-10, .54), 'pinky': (-38, .46)}
PALM = {}


def digit(name, parent, base, angle, length, s):
    """Three bones that arch up and come down on a claw point on the floor."""
    a = np.radians(angle)
    d, y, S = vec(-np.sin(a) * s, 0, np.cos(a)), base[1], parent[-2:]
    p = [base + d * length * .12, base + d * length * .42 + vec(0, .10 - y * .15, 0), base + d * length * .74 + vec(0, -.02 - y * .35, 0), base + d * length * 1.08]
    p[3][1] = .005
    for i in range(3):
        m.bone('%s_%02d%s' % (name, i + 1, S), parent if i == 0 else '%s_%02d%s' % (name, i, S), p[i], p[i + 1])


for s, S in ((1, 'L'), (-1, 'R')):
    at = lambda x, y, z: vec(x * s, y, z)
    m.bone('clavicle_' + S, 'chest', at(.24, 2.40, .40), at(.88, 2.50, .48))
    m.bone('upperarm_' + S, 'clavicle_' + S, at(.88, 2.50, .48), at(1.30, 1.52, .26))
    m.bone('lowerarm_' + S, 'upperarm_' + S, at(1.30, 1.52, .26), at(1.46, .42, .72))
    m.bone('hand_' + S, 'lowerarm_' + S, at(1.46, .42, .72), at(1.50, .20, .98))
    PALM[S] = at(1.49, .24, .94)
    for f, (ang, l) in FINGERS.items():
        digit(f, 'hand_' + S, PALM[S], ang, l, s)

for s, S, fwd in ((1, 'L', 0.0), (-1, 'R', 0.0)):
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

for s, S in ((1, 'L'), (-1, 'R')):
    sh, el, wr = J('upperarm_' + S), J('lowerarm_' + S), J('hand_' + S)
    m.bundle([(.12 * s, 2.28, .36), J('clavicle_' + S), sh, sh * .5 + el * .5, el, el * .55 + wr * .45, wr, PALM[S]], [.20, .21, .20, .165, .13, .14, .10, .11],
             ['chest', 'clavicle_' + S, 'upperarm_' + S, 'upperarm_' + S, 'lowerarm_' + S, 'lowerarm_' + S, 'hand_' + S], 36, (.012, .029), 90, .055, .16, 2.6, (.03, .075))
    m.hub(el, np.cross(el - sh, wr - el), .115, 'lowerarm_' + S, .30)
    m.hub(wr, (1, 0, .1 * s), .085, 'hand_' + S, .24)
    for q in (-1, 1):
        side = norm(np.cross(wr - el, (0, 0, 1))) * q
        m.rod(el * .82 + wr * .18 + side * .12, el * .1 + wr * .9 + side * .10, .026, 'lowerarm_' + S)
    for f in FINGERS:
        a, b, c = ('%s_%02d_%s' % (f, i, S) for i in (1, 2, 3))
        m.bundle([PALM[S], J(a), J(b), J(c), J(c) * .5 + m.to(c) * .5], [.075, .058, .048, .04, .022], ['hand_' + S, a, b, c], 7, (.008, .016), 7, .035, .05, 1.5, (.02, .038))
        for k in (b, c):
            m.hub(J(k), np.cross(m.to(k) - J(k), (0, 1, 0)), .038, k, .09)

m.bundle(TAIL, np.linspace(.15, .045, 11), ['tail_%02d' % (i + 1) for i in range(10)], 20, (.010, .022), 60, .05, .08, 3.5, (.025, .055))
for i in range(1, 10):
    m.hub(TAIL[i], (1, 0, .3) if i < 5 else np.cross(TAIL[i + 1] - TAIL[i], (0, 1, .1)), .085 - i * .0055, 'tail_%02d' % (i + 1), .20 - i * .013)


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
LY = dict(style='layers')
DK = dict(style='shell', mat='Armor_Dark', rows=4, planes=3, line=False, thick=.014, round_=.006)
FIN = [(0, .10, .12), (.18, .19, .15), (.84, .17, .13), (.95, .11, .13), (1, .02, .10)]


def fin(k=1.0):
    return [(t, f * k, q * k) for t, f, q in FIN]


@both
def leg(s, S):
    hip, knee, ankle, ball = J('thigh_' + S), J('calf_' + S), J('foot_' + S), m.to('foot_' + S)
    mid = hip * .5 + knee * .5
    t = On(hip, knee, (s * .55, .85, -.1), s)
    q = m.wrap('Thigh_Outer_' + S, 'thigh_' + S, t, [-.34, .04, .50, 1.02], [(.30, .32), (.44, .43), (.42, .41), (.27, .28)], -50, 122, 10,
               outline=SLANT, plates=(2, 2), slots=8, strut=mid, **LY)
    m.port(q[1], .46, .55, .058)
    q[2].vent(.40, .5, .15, .032, 0)
    if s > 0:
        q[3].digits(.45, .50, '07', .10, 90)
    m.wrap('Thigh_Top_' + S, 'thigh_' + S, t, [.02, .30, .62], [(.57, .55), (.60, .57), (.53, .51)], 2, 52, 6, outline=SHIELD, slots=2, rows=7, planes=3, **SH)
    m.wrap('Thigh_Rear_' + S, 'thigh_' + S, t, [-.16, .16, .62, .92], [(.29, .32), (.37, .39), (.34, .35), (.25, .26)], -148, -66, 10,
           outline=BLOCK, plates=(2, 1), slots=4, strut=mid, **LY)
    q = m.leaf('Knee_Cap_' + S, 'calf_' + S, [knee + v for v in (vec(-.04 * s, .31, -.04), vec(.09 * s, .20, .19), vec(.13 * s, -.04, .25), vec(.10 * s, -.32, .17))],
               (s * .45, .15, 1), [.15, .18, .17, .11], fold=.75, outline=SHIELD, plates=(2, 1), slots=1, **LY)
    q[1].vent(.45, .50, .11, .028, 0)
    c = On(knee, ankle, (0, .3, 1), s)
    m.wrap('Shin_Front_' + S, 'calf_' + S, c, [.10, .34, .74, 1.10], [.205, .25, .21, .175], -96, 96, 0, outline=BLOCK, plates=(2, 3), slots=8, strut=knee * .55 + ankle * .45, **LY)
    m.wrap('Shin_Rear_' + S, 'calf_' + S, c, [.22, .46, .80], [.20, .235, .18], 122, 238, 0, outline=WEDGE, plates=(2, 1), slots=2, mat='Armor_Navy', under=False, **LY)
    m.slab('Shin_Fin_' + S, 'calf_' + S, *c.p((.48, -.20, 0), (.04, -.58, 0)), c.n(1, 0, 0), fin(.55), .045, slots=2)
    f = On(ankle, ball, (0, .5, 1), s)
    m.wrap('Foot_' + S, 'foot_' + S, f, [-.10, .40, 1.10], [.145, .185, .155], -100, 100, 0, outline=BLOCK, plates=(3, 1), lift=.030, thick=.022, mat='Armor_Dark', under=False, line=False, **LY)
    m.slab('Heel_Spur_' + S, 'foot_' + S, *f.p((.06, -.10, 0), (.02, -.36, 0)), f.n(1, 0, 0), fin(.40), .05, mat='Armor_Dark')
    for toe in ('toe_in', 'toe_mid', 'toe_out', 'toe_back'):
        a, e = '%s_01_%s' % (toe, S), '%s_02_%s' % (toe, S)
        q = On(J(a), m.to(a), (0, 1, 0), s)
        m.wrap('%s_Plate_%s' % (toe, S), a, q, [-.12, .45, 1.05], [.066, .080, .070], -88, 88, 0, ridge=[(0, .16, 60)], outline=BLOCK, **DK)
        q = On(J(e), m.to(e), (0, 1, 0))
        m.blade('%s_Claw_%s' % (toe, S), e, q.p((.05, .035, 0), (.38, .06, 0), (.75, .035, 0), (1.08, 0, 0)), q.n(0, 1, 0), [.055, .062, .034], [.055, .050, .024], 'Armor_Dark')


# ---------------------------------------------------------------- arms
@both
def arm(s, S):
    sh, el, wr = J('upperarm_' + S), J('lowerarm_' + S), J('hand_' + S)
    out = lambda *fs: [vec(f[0] * s, f[1], f[2]) for f in fs]
    q = m.leaf('Shoulder_' + S, 'clavicle_' + S, mir([(.40, 2.76, .40), (.80, 3.00, .46), (1.21, 2.86, .48), (1.43, 2.48, .48), (1.41, 2.02, .44)], s),
               out((-.2, 1, 0), (.1, 1, 0), (.7, .75, 0), (1, .2, 0), (1, 0, 0)), [.29, .38, .42, .40, .30], fold=.80, outline=BLOCK, plates=(3, 1), slots=9, thick=.055, strut=sh, **LY)
    q[1].vent(.42, .22, .17, .036, 0)
    q[2].vent(.45, .72, .12, .030, 90)
    if s > 0:
        q[1].digits(.45, .62, '07', .13, 90)
    a = On(sh, el, (s, .25, 0), s)
    m.wrap('UpperArm_Outer_' + S, 'upperarm_' + S, a, [.36, .66, 1.00], [.215, .25, .20], -66, 82, 8, outline=SLANT, plates=(2, 1), slots=4, strut=sh * .4 + el * .6, **LY)
    m.wrap('UpperArm_Rear_' + S, 'upperarm_' + S, a, [.46, .66, .92], [.20, .225, .18], -150, -92, 4, outline=WEDGE, plates=(2, 1), slots=2, **LY)
    m.leaf('Elbow_Cap_' + S, 'lowerarm_' + S, [el + vec(v[0] * s, v[1], v[2]) for v in ((.04, .24, -.12), (.14, .06, -.25), (.12, -.16, -.24), (.06, -.34, -.14))],
           (.45 * s, .1, -1), [.12, .16, .15, .09], fold=.7, outline=SHIELD, plates=(1, 1), slots=1, **LY)
    f = On(el, wr, (s, 0, .1), s)
    q = m.wrap('Forearm_Outer_' + S, 'lowerarm_' + S, f, [-.02, .26, .66, 1.02], [.225, .29, .24, .165], -70, 78, 8, outline=SLANT, plates=(2, 2), slots=6, strut=el * .5 + wr * .5, **LY)
    q[1].vent(.45, .5, .18, .034, 0)
    q[2].vent(.40, .5, .10, .026, 0, 'Steel_Dark')
    m.wrap('Forearm_Top_' + S, 'lowerarm_' + S, f, [.10, .34, .66], [.40, .425, .355], -22, 26, 6, outline=SHIELD, slots=2, rows=7, planes=3, **SH)
    m.wrap('Forearm_Inner_' + S, 'lowerarm_' + S, f, [.16, .42, .74, .98], [.195, .24, .195, .15], 112, 242, 8, outline=WEDGE, plates=(3, 1), slots=4, **LY)
    m.slab('Forearm_Fin_' + S, 'lowerarm_' + S, *f.p((.60, .28, -.16), (-.22, .46, -.28)), f.n(0, 1, -.3), fin(.52), .05, slots=4, stripe=.80)
    m.leaf('Hand_' + S, 'hand_' + S, mir([(1.46, .58, .72), (1.50, .49, .92), (1.52, .27, 1.13)], s), (.05 * s, .75, .65), [.12, .165, .13], fold=.6, outline=BLOCK, plates=(2, 1), lift=.028, thick=.022, mat='Armor_Dark', under=False, line=False, **LY)
    for g in FINGERS:
        for i in (1, 2):
            b = '%s_%02d_%s' % (g, i, S)
            q = On(J(b), m.to(b), (0, 1, 0), s)
            m.wrap('%s_Plate_%d_%s' % (g, i, S), b, q, [-.06, .5, 1.02], [.056, .070, .058], -86, 86, 0, ridge=[(0, .16, 60)], outline=BLOCK, **DK)
        b = g + '_03_' + S
        q = On(J(b), m.to(b), (0, 1, 0))
        m.blade('%s_Claw_%s' % (g, S), b, q.p((.02, .025, 0), (.32, .05, 0), (.70, .032, 0), (1.05, 0, 0)), q.n(0, 1, 0), [.046, .054, .032], [.046, .044, .022], 'Armor_Dark')


# ---------------------------------------------------------------- torso: shells on top, open and dark underneath
q = m.leaf('Back_1', 'chest', [vec(0, 2.52, 1.14), vec(0, 2.78, .78), vec(0, 2.86, .36), vec(0, 2.74, -.02)], [(0, 1, .5), (0, 1, .2), (0, 1, 0), (0, 1, -.3)], [.17, .36, .42, .36], fold=.55,
           outline=[(0, .30, .70), (.20, .10, .90), (.60, 0, 1), (.88, .06, .94), (1, .20, .80)], plates=(2, 3), slots=10, thick=.05, strut=(0, 2.35, .45), **LY)
q[1].vent(.45, .5, .14, .032, 0)
m.leaf('Back_2', 'spine_02', [vec(0, 2.72, .06), vec(0, 2.58, -.18), vec(0, 2.38, -.40)], (0, 1, -.5), [.33, .36, .28], fold=.6, outline=BLOCK, plates=(2, 3), slots=6, **LY)
m.leaf('Back_3', 'spine_01', [vec(0, 2.38, -.30), vec(0, 2.24, -.52), vec(0, 2.06, -.72)], (0, 1, -.7), [.26, .30, .24], fold=.6, outline=BLOCK, plates=(2, 3), slots=5, **LY)
m.leaf('Back_4', 'pelvis', [vec(0, 2.12, -.60), vec(0, 2.06, -.82), vec(0, 1.88, -1.12)], (0, 1, -.4), [.26, .28, .18], fold=.7, outline=BLOCK, plates=(2, 3), slots=5, **LY)
m.leaf('Pelvis_Guard', 'pelvis', [vec(0, 1.58, -.18), vec(0, 1.34, -.10), vec(0, .98, -.24)], (0, -.1, 1), [.15, .18, .10], fold=.75, outline=SHIELD, plates=(2, 1), slots=2, **LY)
# chest: V-shaped plates stacked down the front, open to the cables in between
for nm, bone, top, low, rs, vee, wide in (
        ('Chest_1', 'chest', (0, 2.14, .92), (0, 2.12, .20), [.36, .50, .49], .34, 104),
        ('Chest_2', 'spine_02', (0, 2.12, .24), (0, 1.88, -.16), [.45, .465, .42], .52, 106),
        ('Chest_3', 'spine_01', (0, 1.94, -.10), (0, 1.70, -.46), [.40, .41, .36], .52, 100)):
    c = On(top, low, (0, -1, .2))
    V = dict(tip=(0, vee), notch=(0, -vee))
    k = m.wrap(nm + '_Keel', bone, c, [.04, .38, .74], [x + .046 for x in rs], -36, 36, 0, outline=[(0, .06, .94), (.10, 0, 1), (.60, .05, .95), (1, .30, .70)], slots=0, thick=.05, planes=0, cols=12, line=False, style='shell', **V)
    for v in ((.22, .78) if nm == 'Chest_1' else (.27, .73)):
        k.vent(.42 if nm == 'Chest_1' else .68, v, .12 if nm == 'Chest_1' else .08, .030, 0)
    for s, S in ((1, 'L'), (-1, 'R')):
        sign = s if np.dot(c.s, (1, 0, 0)) > 0 else -s
        m.wrap('%s_Rib_%s' % (nm, S), bone, c, [.06, .34, .62], rs, 24 * sign, wide * sign, 0, outline=[(0, 0, .74), (.12, 0, .94), (.50, 0, 1), (.62, .0, .90), (1, .0, .72)], slots=3, planes=0, cols=12, style='shell',
               tip=(0, vee), notch=(0, -vee))
        m.wrap('%s_Under_%s' % (nm, S), bone, c, [.30, .58, .86], [x - .045 for x in rs], 8 * sign, (wide - 12) * sign, 0, outline=BLOCK, mat='Armor_Navy', thick=.022, round_=.010, line=False, planes=0, cols=12, style='shell',
               tip=(0, vee), notch=(0, -vee))
# throat: dark segments that lap over each other
for i, (bone, a, b, ra, rb) in enumerate((('chest', (0, 2.16, .74), (0, 2.12, .92), .27, .25), ('neck_01', (0, 2.12, .84), (0, 2.05, .99), .235, .22), ('neck_01', (0, 2.07, .94), (0, 2.00, 1.09), .215, .205),
                                          ('neck_02', (0, 2.02, 1.05), (0, 1.95, 1.18), .20, .19), ('neck_02', (0, 1.97, 1.13), (0, 1.91, 1.27), .185, .175))):
    m.wrap('Throat_%d' % (i + 1), bone, On(a, b, (0, -1, .1)), [0, .5, 1.05], [ra + .02, (ra + rb) / 2 + .012, rb], -82, 82, 0, outline=SHIELD, mat='Armor_Navy', rows=5, thick=.022, round_=.010, line=False, style='shell')


@both
def body(s, S):
    # collar: tall curved guards that frame the head
    q = m.leaf('Collar_' + S, 'chest', mir([(.46, 1.56, 1.02), (.60, 1.92, 1.06), (.66, 2.40, .90), (.56, 2.96, .42)], s),
               [vec(.55 * s, -.2, .85), vec(.62 * s, 0, .8), vec(.72 * s, .25, .65), vec(.7 * s, .6, .4)], [.17, .235, .25, .18], fold=.75,
               outline=[(0, .30, .72), (.22, .06, .92), (.62, 0, 1), (.84, .08, .96), (1, .30, .86)], plates=(2, 1), slots=6, thick=.05, strut=(.14 * s, 2.2, .62), **LY)
    q[0].vent(.55, .5, .16, .034, 0)
    m.leaf('Hip_Guard_' + S, 'pelvis', mir([(.18, 2.10, -.68), (.44, 2.06, -.70), (.68, 1.86, -.76), (.79, 1.48, -.88)], s), [vec(.3 * s, 1, -.2), vec(.6 * s, 1, -.2), vec(1 * s, .6, -.3), vec(1 * s, .1, -.4)],
           [.21, .27, .27, .19], fold=.65, outline=SLANT, plates=(3, 1), slots=6, **LY)
    for i, (p, q) in enumerate(BLADES):  # back fins: long slabs instead of spikes
        b = 'blade_%02d_%s' % (i + 1, S)
        p, q = vec(p[0] * s, *p[1:]), vec(q[0] * s, *q[1:])
        d, k = q - p, 1.05 - i * .17
        m.slab('Back_Fin_%d_%s' % (i + 1, S), b, p - d * .04, q + d * .12, (0, -.35, 1), fin(k), .075 * k, mat='Armor_Navy')
        m.slab('Back_Cap_%d_%s' % (i + 1, S), b, p + d * .30, q + d * .04, (0, -.35, 1), [(0, .11 * k, .15 * k), (.12, .20 * k, .17 * k), (.55, .20 * k, .17 * k), (.80, .15 * k, .17 * k), (1, .05 * k, .13 * k)], .115 * k, bevel=.026, slots=3, stripe=.16 if i == 0 else None)
        m.hub(p, np.cross(d, (0, 0, 1)), .07, b, .16)
        a = m.bones[m.bones[m.index[b]]['parent']]
        for z in (-.06, .06):  # brackets down to the spine
            m.rod((a['at'] + a['to']) / 2 + vec(.10 * s, .06, z), p + vec(0, 0, z * .5), .022, a['name'])


# heavy hoses that hang from the body
for s, S in ((1, 'L'), (-1, 'R')):
    p = lambda x, y, z: vec(x * s, y, z)
    c, el = 'clavicle_' + S, J('lowerarm_' + S)
    for a, ba, b, bb, sag, rad, out in (
            (p(.62, 2.52, .02), c, p(.34, 1.92, -.62), 'pelvis', .62, .040, p(.30, 0, -.62)),
            (p(.72, 2.46, -.02), c, p(.40, 1.86, -.70), 'pelvis', .92, .034, p(.44, 0, -.80)),
            (el + p(-.12, .06, .02), 'lowerarm_' + S, p(.50, 2.42, .40), 'clavicle_' + S, .30, .032, p(0, 0, .10))):
        m.hose(a, ba, b, bb, sag, rad, out)

# ---------------------------------------------------------------- tail: one curved cover per segment
for i in range(10):
    b, k = 'tail_%02d' % (i + 1), 1 - i * .065
    t = On(TAIL[i], TAIL[i + 1], (0, 1, 0) if i < 6 else (TAIL[i] - vec(TAIL[6][0] - .25, 1.9, TAIL[6][2] + .1)))
    m.wrap('Tail_%02d' % (i + 1), b, t, [-.06, .45, 1.06], [.175 * k, .20 * k, .185 * k], -96, 96, 0, outline=SHIELD, slots=1 if i < 7 else 0, rows=6, thick=.018, round_=.008, **SH)
    if i < 9:
        m.wrap('Tail_Top_%02d' % (i + 1), b, t, [.04, .50, .98], [.245 * k, .262 * k, .25 * k], -44, 44, 0, outline=WEDGE, rows=5, planes=3, thick=.016, round_=.007, **SH)
t = On(TAIL[9], TAIL[10], (0, 0, 1))
m.slab('Tail_Fin', 'tail_10', *t.p((.5, 0, 0), (2.9, 0, 0)), t.n(0, 1, 0), [(0, .05, .05), (.25, .10, .08), (.7, .07, .06), (1, .005, .01)], .05, slots=2)

# ---------------------------------------------------------------- head: a long smooth wedge
k = On(J('head'), m.to('head'), (0, 1, .4))
k.o, k.s = k.o * 1.28, k.s * 1.28
P = lambda *pts: k.p(*pts)
m.grow = 1.28
HD = dict(style='shell', rows=10, planes=3, thick=.030, round_=.013)
q = m.leaf('Head_Crest', 'head', P((-.52, .30, 0), (-.06, .275, 0), (.42, .20, 0), (1.12, .00, 0)), k.n(0, 1, 0), [.10, .125, .105, .05], fold=.55,
           outline=[(0, .30, .70), (.16, .06, .94), (.55, 0, 1), (1, .20, .80)], slots=4, **HD)
q.slit(.62, .50, .12, .009, 0, 'Accent_Orange')
m.leaf('Jaw_Chin', 'jaw', [vec(0, 1.62, 1.26), vec(0, 1.44, 1.52), vec(0, 1.45, 1.78)], (0, -1, .4), [.09, .10, .05], fold=.7, outline=SHIELD, **HD)
for s, S in ((1, 'L'), (-1, 'R')):
    q = s * (1 if k.s[0] > 0 else -1)
    m.leaf('Head_Brow_' + S, 'head', P((-.62, .35, .28 * q), (-.08, .25, .20 * q), (.42, .145, .125 * q), (1.02, -.02, .04 * q)), k.n(0, .75, .7 * q), [.06, .09, .08, .035], fold=.45,
           outline=[(0, .30, .60), (.20, .02, .98), (.70, 0, 1), (1, .25, .75)], slots=3, **HD)
    m.leaf('Head_Cheek_' + S, 'head', P((-.28, -.04, .235 * q), (.16, -.105, .205 * q), (.92, -.10, .06 * q)), k.n(0, -.25, 1 * q), [.09, .105, .045], fold=.45, outline=SLANT, slots=2, **HD)
    m.slab('Head_Fin_' + S, 'head', *P((-.10, .24, .24 * q), (-1.10, .38, .33 * q)), k.n(0, 1, 0), fin(.32), .038, bevel=.009, mat='Armor_Navy')
    m.slab('Head_Cap_' + S, 'head', *P((-.45, .29, .275 * q), (-1.02, .37, .325 * q)), k.n(0, 1, 0), [(0, .03, .05), (.2, .07, .06), (.8, .055, .05), (1, .01, .035)], .062, bevel=.014)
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
# (the neutral pose comes first, then the idle moves around it)
FPS, SECONDS = 30, 6
frames = FPS * SECONDS + 1
bones = m.bones
matrices = lambda: [np.block([[b['rot'], b['at'][:, None]], [np.zeros((1, 3)), 1]]) for b in bones]



def locals_of(rest):
    return [rest[i] if b['parent'] < 0 else np.linalg.inv(rest[b['parent']]) @ rest[i] for i, b in enumerate(bones)]


def turn(a, b):
    """The smallest rotation that takes direction a to direction b."""
    a, b = norm(a), norm(b)
    c = np.cross(a, b)
    s = np.linalg.norm(c)
    return np.eye(3) if s < 1e-9 else Rot.from_rotvec(c / s * np.arctan2(s, a.dot(b))).as_matrix()


def swing(world, x=0, y=0, z=0):
    return Rot.from_euler('xyz', [x, y, z], degrees=True).as_matrix() @ world


def reach(H, target, l1, l2, pole):
    """Where the middle joint goes when two bones of length l1 and l2 run from H to target, bending towards pole."""
    line = target - H
    d = np.linalg.norm(line)
    assert d < l1 + l2, 'out of reach'
    x = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    pole = norm(pole - norm(line) * np.dot(pole, norm(line)))
    return H + norm(line) * x + pole * np.sqrt(l1 * l1 - x * x)


# ---------------------------------------------------------------- neutral pose
SPIN = {  # degrees around world axes (x, y, z); positive x bends forward
    'pelvis': (-20, 0, 0), 'spine_01': (-18, 0, 0), 'spine_02': (-14, 0, 0), 'chest': (-4, 0, 0),
    'neck_01': (14, 0, 0), 'neck_02': (14, 0, 0), 'head': (16, 0, 0),
    'clavicle_L': (46, 0, 0), 'clavicle_R': (46, 0, 0)}
for i, x in ((1, 30), (2, 26), (3, 20)):
    SPIN['blade_%02d_L' % i] = SPIN['blade_%02d_R' % i] = (x, 0, 0)
AIM = {}  # directions for bones that hang or stretch
for s, S in ((1, 'L'), (-1, 'R')):
    AIM['upperarm_' + S], AIM['lowerarm_' + S], AIM['hand_' + S] = (.30 * s, -1, -.16), (.06 * s, -1, .58), (-.04 * s, -1, .50)
for i, pitch in enumerate((4, -10, -20, -24, -20, -10, 2, 12, 20, 26)):
    AIM['tail_%02d' % (i + 1)] = (0, np.sin(np.radians(pitch)), -np.cos(np.radians(pitch)))
LIFT, FEET = vec(0, .24, .16), vec(-.24, 0, .12)  # hips up and forward; feet closer together

rest = matrices()
local, world = locals_of(rest), []
for i, b in enumerate(bones):
    q = (local[i] if b['parent'] < 0 else world[b['parent']] @ local[i]).copy()
    name, S = b['name'], b['name'][-1]
    if name == 'pelvis':
        q[:3, 3] += LIFT
    if name in SPIN:
        q[:3, :3] = Rot.from_euler('xyz', SPIN[name], degrees=True).as_matrix() @ q[:3, :3]
    if name in AIM:
        q[:3, :3] = turn(q[:3, 0], AIM[name]) @ q[:3, :3]
    if name[:-2] in ('thigh', 'calf', 'foot'):
        s = 1 if S == 'L' else -1
        t, c, f = (m.index[n + S] for n in ('thigh_', 'calf_', 'foot_'))
        goal = rest[f][:3, 3] + FEET * vec(s, 1, 1)
        if name[0] == 't':
            hip = q[:3, 3].copy()
            knee = reach(hip, goal, np.linalg.norm(local[c][:3, 3]), np.linalg.norm(local[f][:3, 3]), vec(.30 * s, 0, 1))
            q[:3, :3] = turn(rest[c][:3, 3] - rest[t][:3, 3], knee - hip) @ rest[t][:3, :3]
        elif name[0] == 'c':
            q[:3, :3] = turn(rest[f][:3, 3] - rest[c][:3, 3], goal - q[:3, 3]) @ rest[c][:3, :3]
        else:
            q = rest[f].copy()
            q[:3, 3] = goal
    world.append(q)
m.repose(world)
rest = matrices()
local = locals_of(rest)


# ---------------------------------------------------------------- idle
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
        'jaw': (2.2 + 2.2 * wave(2, 1.1), 0, 0),
    }
    for s, S in ((1, 'L'), (-1, 'R')):  # the arms hang and follow the breathing a little late
        extra['clavicle_' + S] = (0, 0, 1.4 * s * wave(2, .5))
        extra['upperarm_' + S] = (1.6 * wave(1, .9 + .5 * s), 0, 1.0 * s * wave(2, .9))
        extra['lowerarm_' + S] = (-2.0 - 2.0 * wave(1, 1.4 + .5 * s), 0, 0)
        extra['hand_' + S] = (1.8 * wave(1, 1.9 + .5 * s), 0, 0)
        for k, g in enumerate(FINGERS):
            for n in (1, 2, 3):
                extra['%s_%02d_%s' % (g, n, S)] = (1.6 * wave(2, 1.2 + .35 * k + .3 * s), 0, 0)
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
        world[i] = q
        # the feet stay put: bend the two bones above them to reach
        for top, low, end in (('thigh_L', 'calf_L', 'foot_L'), ('thigh_R', 'calf_R', 'foot_R')):
            if name in (top, low, end):
                a, c, e = (m.index[n] for n in (top, low, end))
                H, target = world[a][:3, 3], rest[e][:3, 3]
                mid = reach(H, target, np.linalg.norm(local[c][:3, 3]), np.linalg.norm(local[e][:3, 3]), rest[c][:3, 3] - rest[a][:3, 3])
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
    m.export(os.path.join(HERE, '..', 'export', 'SK_Harrow_High.fbx' if HIGH else 'SK_Harrow.fbx'), [dict(name='Idle', fps=FPS, rot=rot, pos={m.index['pelvis']: np.array(pos)})])
