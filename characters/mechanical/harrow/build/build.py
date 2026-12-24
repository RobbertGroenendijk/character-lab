#!/usr/bin/env python3
"""Harrow: a hunched, gun-armed beast. Cable insides, white armour of flat, overlapping sheets, one idle.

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


@both
def leg(s, S):
    hip, knee, ankle, ball = J('thigh_' + S), J('calf_' + S), J('foot_' + S), m.to('foot_' + S)
    mid = hip * .5 + knee * .5
    # thigh: one large faceted volume, open underneath
    t = On(hip, knee, (s * .55, .85, -.1), s)
    m.wrap('Thigh_Outer_' + S, 'thigh_' + S, t, [-.22, .08, .52, .92], [(.28, .30), (.42, .41), (.385, .37), (.24, .25)], -34, 112, 16,
           ridge=[(38, .16, 60)], tip=(38, .26), notch=(10, .14), strut=mid)
    m.wrap('Thigh_Rear_' + S, 'thigh_' + S, t, [-.10, .20, .60, .90], [(.27, .30), (.35, .37), (.32, .33), (.23, .24)], -140, -62, 16,
           ridge=[(-98, .14, 45)], tip=(-98, .22), notch=(-90, .12), strut=mid)
    m.leaf('Thigh_Under_' + S, 'thigh_' + S, t.p((.14, -.30, .04), (.5, -.34, .05), (.88, -.23, .03)), t.n(0, -1, .1), [.10, .16, .08], fold=.4)
    m.leaf('Knee_Cap_' + S, 'calf_' + S, [knee + v for v in (vec(-.03 * s, .27, .00), vec(.10 * s, .17, .19), vec(.13 * s, -.04, .23), vec(.09 * s, -.30, .13))],
           (s * .45, .15, 1), [.10, .155, .15, 0], fold=.6)
    # shin: a tapering tube, open at the back where the pistons run
    c = On(knee, ankle, (0, .3, 1), s)
    m.wrap('Shin_Front_' + S, 'calf_' + S, c, [.14, .40, .74, .98], [.185, .225, .185, .135], -72, 72, -10, ridge=[(0, .22, 60)], tip=(0, .14), notch=(0, .20), strut=knee * .55 + ankle * .45)
    for q, side in ((1, 'A'), (-1, 'B')):
        m.wrap('Shin_Side%s_%s' % (side, S), 'calf_' + S, c, [.24, .46, .78], [.18, .215, .16], 98 * q, 152 * q, 0, ridge=[(122 * q, .16, 30)], tip=(122 * q, .20), notch=(122 * q, .10))
    m.spike('Shin_Fin_' + S, 'calf_' + S, c.p((.42, -.14, 0), (.02, -.56, 0)), c.n(1, 0, 0), [.13], [.03])
    f = On(ankle, ball, (0, .5, 1), s)
    m.wrap('Foot_' + S, 'foot_' + S, f, [-.02, .45, 1.06], [.13, .165, .135], -92, 92, 0, ridge=[(0, .22, 70)], notch=(0, .22), tip=(0, .12))
    m.spike('Heel_Spur_' + S, 'foot_' + S, f.p((.06, -.10, 0), (.06, -.37, 0)), f.n(1, 0, 0), [.08], [.03])
    for toe in ('toe_in', 'toe_mid', 'toe_out', 'toe_back'):
        a, e = '%s_01_%s' % (toe, S), '%s_02_%s' % (toe, S)
        q = On(J(a), m.to(a), (0, 1, 0), s)
        m.wrap('%s_Plate_%s' % (toe, S), a, q, [-.12, 1.05], [.062, .075], -80, 80, 0, ridge=[(0, .25, 80)], notch=(0, .12), bend=40, smallest=.03, thick=.006)
        q = On(J(e), m.to(e), (0, 1, 0))
        m.blade('%s_Claw_%s' % (toe, S), e, q.p((.05, .035, 0), (.38, .06, 0), (.75, .035, 0), (1.08, 0, 0)), q.n(0, 1, 0), [.05, .058, .032], [.05, .048, .024])


# ---------------------------------------------------------------- planted arm
a = On(sh, el, (1, .25, 0))
m.leaf('Shoulder_L', 'clavicle_L', [vec(.46, 2.74, .36), vec(.80, 2.95, .43), vec(1.16, 2.80, .47), vec(1.36, 2.42, .48), vec(1.37, 1.98, .44)],
       [(-.2, 1, 0), (.1, 1, 0), (.7, .75, 0), (1, .2, 0), (1, 0, 0)], [.20, .36, .42, .36, .12], fold=.62, strut=sh)
m.spike('Shoulder_Spike_L', 'clavicle_L', [vec(.98, 2.86, .28), vec(1.26, 3.50, -.34)], (0, .3, 1), [.15], [.05])
m.wrap('UpperArm_Outer_L', 'upperarm_L', a, [.34, .60, .90], [.215, .255, .18], -48, 74, 14, ridge=[(12, .20, 55)], tip=(12, .24), strut=sh * .4 + el * .6)
m.wrap('UpperArm_Rear_L', 'upperarm_L', a, [.40, .62, .86], [.20, .23, .17], -132, -74, 8, ridge=[(-100, .14, 34)], tip=(-100, .16), notch=(-100, .10))
m.leaf('Elbow_Cap_L', 'lowerarm_L', [el + v for v in (vec(.05, .26, -.10), vec(.13, .08, -.23), vec(.11, -.12, -.23), vec(.05, -.34, -.10))], (.45, .1, -1), [.08, .15, .14, 0], fold=.6)
m.spike('Elbow_Spike_L', 'lowerarm_L', [el + v for v in (vec(.08, .0, -.22), vec(.13, .42, -.68))], (0, 1, .4), [.10], [.035])
f = On(el, wr, (1, 0, .1))
m.wrap('Forearm_Outer_L', 'lowerarm_L', f, [.10, .30, .66, .96], [.205, .275, .225, .145], -38, 62, 12, ridge=[(8, .20, 48)], tip=(8, .14), notch=(8, .16), strut=el * .5 + wr * .5)
m.wrap('Forearm_Front_L', 'lowerarm_L', f, [.14, .36, .70, .94], [.19, .245, .20, .135], 84, 156, 10, ridge=[(118, .18, 38)], tip=(118, .12), notch=(118, .10))
m.wrap('Forearm_Rear_L', 'lowerarm_L', f, [.16, .36, .70, .94], [.19, .24, .20, .135], -140, -62, 10, ridge=[(-100, .18, 38)], tip=(-100, .12), notch=(-100, .10))
m.spike('Forearm_Blade_A_L', 'lowerarm_L', f.p((.60, .27, -.06), (-.20, .46, -.12)), f.n(0, 1, 0), [.12], [.04])
m.spike('Forearm_Blade_B_L', 'lowerarm_L', f.p((.72, .19, -.17), (.06, .27, -.38)), f.n(0, .5, -.8), [.095], [.035])
m.leaf('Hand_L', 'hand_L', [vec(1.46, .60, .72), vec(1.50, .49, .94), vec(1.52, .27, 1.14)], (.05, .75, .65), [.10, .165, .11], fold=.55)
for g in FINGERS:
    for i in (1, 2):
        b = '%s_%02d_L' % (g, i)
        q = On(J(b), m.to(b), (0, 1, 0))
        m.wrap('%s_Plate_%d_L' % (g, i), b, q, [-.06, 1.03], [.054, .066], -78, 78, 0, ridge=[(0, .25, 78)], notch=(0, .12), bend=40, smallest=.03, thick=.006)
    b = g + '_03_L'
    q = On(J(b), m.to(b), (0, 1, 0))
    m.blade(g + '_Claw_L', b, q.p((.02, .025, 0), (.32, .05, 0), (.70, .032, 0), (1.05, 0, 0)), q.n(0, 1, 0), [.042, .05, .03], [.042, .04, .02])

# ---------------------------------------------------------------- gun arm
m.leaf('Shoulder_R', 'clavicle_R', [vec(-.48, 2.90, .30), vec(-.80, 3.13, .42), vec(-1.14, 3.08, .64), vec(-1.40, 2.82, .84), vec(-1.50, 2.46, .94)],
       [(.2, 1, 0), (0, 1, .1), (-.4, 1, .2), (-.8, .5, .3), (-.8, .2, .4)], [.20, .35, .40, .33, .12], fold=.62, strut=shr)
for i, (z, h2) in enumerate(((.20, 3.50), (.44, 3.40))):
    m.spike('Shoulder_Spike_%d_R' % (i + 1), 'clavicle_R', [vec(-.80 - i * .18, 3.04, z + .08), vec(-.86 - i * .22, h2, z - .62)], (0, .8, .6), [.11], [.04])
u = On(shr, elr, (0, 1, 0), -1)
m.wrap('UpperArm_Front_R', 'upperarm_R', u, [.44, .68, .94], [.215, .245, .18], -128, -34, 10, ridge=[(-80, .18, 45)], tip=(-80, .16), notch=(-80, .14))
m.wrap('UpperArm_Rear_R', 'upperarm_R', u, [.44, .68, .94], [.215, .245, .18], 34, 118, 10, ridge=[(76, .18, 42)], tip=(76, .16), notch=(76, .14))
m.leaf('Elbow_Cap_R', 'lowerarm_R', [elr + v for v in (vec(.12, .23, -.12), vec(-.07, .25, .02), vec(-.20, .13, .13), vec(-.27, -.08, .22))], (-.7, .7, -.1), [.08, .15, .14, 0], fold=.6)
e = On(elr, gun, (-.4, 1, .2), -1)
m.wrap('Forearm_Top_R', 'lowerarm_R', e, [.30, .60, .94], [.225, .255, .205], -64, 64, -10, ridge=[(0, .20, 60)], notch=(0, .20), tip=(0, .12), strut=elr * .4 + gun * .6)
m.wrap('Forearm_Under_R', 'lowerarm_R', e, [.30, .60, .94], [.215, .245, .20], 104, 236, 10, ridge=[(170, .18, 55)], notch=(170, .16), tip=(170, .10))
g = On(gun, muz, (0, 1, 0), -1)
half = gun * .5 + muz * .5
m.wrap('Gun_Upper_R', 'weapon_R', g, [.02, .26, .72, .98], [.24, .315, .295, .215], -52, 52, 0, ridge=[(-30, .10, 26), (30, .10, 26)], tip=(0, .12), notch=(0, .12), strut=half)
for q, side in ((1, 'A'), (-1, 'B')):
    m.wrap('Gun_Side%s_R' % side, 'weapon_R', g, [.02, .28, .72, .98], [.235, .305, .285, .205], 66 * q, 132 * q, 8 * q, ridge=[(96 * q, .18, 36)], tip=(96 * q, .16), notch=(96 * q, .10), strut=half)
m.wrap('Gun_Under_R', 'weapon_R', g, [.12, .36, .72, .92], [.21, .27, .25, .20], 148, 212, 0, ridge=[(180, .16, 34)], tip=(180, .12), notch=(180, .10))
for i, (o, sd, l) in enumerate(((.36, -.13, 1.46), (.38, .13, 1.30))):
    m.spike('Gun_Blade_%d_R' % (i + 1), 'weapon_R', g.p((-.12, o - .02, sd), (l, o + .02, sd)), g.n(0, 1, 0), [.12], [.045])
m.spike('Gun_Blade_3_R', 'weapon_R', g.p((.16, -.32, 0), (1.20, -.30, 0)), g.n(0, -1, 0), [.11], [.04])
for i in range(4):
    q = g.p((.26 + i * .11, .335, 0))[0]
    box(m.armor['Gun_Upper_R'], q + g.o * .04, np.array([g.x, g.o, np.cross(g.x, g.o)]), (.045, .03, .13), 'Glow' if i == 1 else 'Steel_Dark', [(m.index['weapon_R'], 1.0)])

# ---------------------------------------------------------------- torso: a back shell of large lapped sheets
m.leaf('Back_1', 'chest', [vec(0, 2.50, 1.10), vec(0, 2.74, .74), vec(0, 2.78, .36), vec(0, 2.66, .06)], [(0, 1, .5), (0, 1, .2), (0, 1, 0), (0, 1, -.3)], [.06, .34, .42, .36], fold=.5, strut=(0, 2.35, .45))
m.leaf('Back_2', 'spine_02', [vec(0, 2.62, .14), vec(0, 2.50, -.12), vec(0, 2.30, -.36)], (0, 1, -.5), [.36, .38, .28], fold=.55)
m.leaf('Back_3', 'spine_01', [vec(0, 2.32, -.28), vec(0, 2.18, -.50), vec(0, 2.02, -.68)], (0, 1, -.7), [.26, .32, .26], fold=.55)
m.leaf('Back_4', 'pelvis', [vec(0, 2.08, -.58), vec(0, 2.00, -.80), vec(0, 1.82, -1.12)], (0, 1, -.4), [.26, .27, .05], fold=.6)
m.leaf('Belly_1', 'chest', [vec(0, 2.04, 1.00), vec(0, 1.78, .82), vec(0, 1.62, .48)], (0, -.6, 1), [.14, .25, .12], fold=.45)
m.leaf('Belly_2', 'spine_02', [vec(0, 1.72, .50), vec(0, 1.57, .22), vec(0, 1.50, -.08)], (0, -1, .5), [.12, .22, .10], fold=.45)
m.leaf('Pelvis_Spear', 'pelvis', [vec(0, 1.50, -.22), vec(0, 1.28, -.16), vec(0, .80, -.32)], (0, -.1, 1), [.10, .17, 0], fold=.55)


@both
def body(s, S):
    # collar: tall sheets that frame the head
    m.leaf('Collar_Inner_' + S, 'chest', mir([(.40, 1.44, .98), (.53, 1.84, 1.02), (.60, 2.40, .84), (.52, 3.18, .10)], s),
           [vec(.45 * s, -.2, .9), vec(.5 * s, 0, .9), vec(.62 * s, .25, .75), vec(.6 * s, .6, .4)], [0, .17, .22, 0], fold=.5, strut=(.12 * s, 2.15, .62))
    m.leaf('Collar_Outer_' + S, 'chest', mir([(.58, 1.50, .60), (.74, 1.98, .60), (.78, 2.44, .38), (.68, 2.80, .02)], s),
           (.9 * s, .05, .35), [0, .20, .17, 0], fold=.5, strut=(.2 * s, 2.1, .45))
    m.leaf('Rib_1_' + S, 'spine_02', mir([(.42, 2.48, .10), (.54, 2.14, .14), (.44, 1.72, .24)], s), (1 * s, 0, 0), [.15, .19, .10], fold=.35)
    m.leaf('Rib_2_' + S, 'spine_01', mir([(.36, 2.24, -.26), (.46, 1.98, -.20), (.36, 1.66, -.06)], s), (1 * s, 0, -.1), [.13, .17, .08], fold=.35)
    m.leaf('Hip_Guard_' + S, 'pelvis', mir([(.20, 2.04, -.68), (.42, 1.98, -.70), (.62, 1.78, -.76), (.72, 1.40, -.90)], s), [vec(.3 * s, 1, -.2), vec(.6 * s, 1, -.2), vec(1 * s, .6, -.3), vec(1 * s, .1, -.4)],
           [.10, .22, .21, 0], fold=.5)
    m.leaf('Hip_Front_' + S, 'pelvis', mir([(.14, 1.66, -.14), (.27, 1.46, -.09), (.28, 1.16, -.18)], s), (.3 * s, -.2, 1), [.08, .12, 0], fold=.4)
    for i, (p, q) in enumerate(BLADES):
        b = 'blade_%02d_%s' % (i + 1, S)
        p, q = vec(p[0] * s, *p[1:]), vec(q[0] * s, *q[1:])
        d, k = q - p, 1 - i * .16
        m.spike('Back_Blade_%d_%s' % (i + 1, S), b, [p - d * .02, q + d * .06], (0, -.35, 1), [.20 * k], [.06 * k])
        m.hub(p, np.cross(d, (0, 0, 1)), .06, b, .13)
        a = m.bones[m.bones[m.index[b]]['parent']]
        for z in (-.06, .06):  # brackets down to the spine
            m.rod((a['at'] + a['to']) / 2 + vec(.10 * s, .06, z), p + vec(0, 0, z * .5), .022, a['name'])


# ---------------------------------------------------------------- tail: one lapped roof per segment
for i in range(10):
    b, k = 'tail_%02d' % (i + 1), 1 - i * .065
    t = On(TAIL[i], TAIL[i + 1], (0, 1, 0) if i < 6 else (TAIL[i] - vec(TAIL[6][0] - .25, 1.9, TAIL[6][2] + .1)))
    m.wrap('Tail_%02d' % (i + 1), b, t, [-.10, 1.12], [.15 * k, .195 * k], -98, 98, 0, ridge=[(0, .30, 75)], tip=(0, .28), bend=30, thick=.007)
t = On(TAIL[9], TAIL[10], (0, 0, 1))
m.spike('Tail_Blade', 'tail_10', t.p((.45, 0, 0), (3.0, -.02, 0)), t.n(0, 1, 0), [.12], [.045])

# ---------------------------------------------------------------- head: a low wedge
k = On(J('head'), m.to('head'), (0, 1, .4))
k.o, k.s = k.o * 1.28, k.s * 1.28
P = lambda *pts: k.p(*pts)
m.grow = 1.28
calm = dict(bend=26, longest=.30, smallest=.03, split=.3, lap=.8, loose=.35, thick=.006)
m.leaf('Head_Crest', 'head', P((-.46, .29, 0), (-.05, .26, 0), (.40, .19, 0), (1.12, -.03, 0)), k.n(0, 1, 0), [0, .10, .10, 0], fold=.5, **calm)
m.leaf('Jaw_Chin', 'jaw', [vec(0, 1.62, 1.28), vec(0, 1.45, 1.52), vec(0, 1.46, 1.80)], (0, -1, .4), [.06, .085, 0], fold=.5, **calm)
for s, S in ((1, 'L'), (-1, 'R')):
    q = s * (1 if k.s[0] > 0 else -1)
    m.leaf('Head_Brow_' + S, 'head', P((-.68, .37, .28 * q), (-.08, .25, .20 * q), (.42, .145, .125 * q), (1.0, -.02, .035 * q)), k.n(0, .75, .7 * q), [0, .085, .078, 0], fold=.35, **calm)
    m.leaf('Head_Cheek_' + S, 'head', P((-.24, -.05, .225 * q), (.18, -.105, .20 * q), (.95, -.10, .05 * q)), k.n(0, -.25, 1 * q), [.05, .095, 0], fold=.35, **calm)
    m.spike('Head_Horn_' + S, 'head', P((-.14, .21, .21 * q), (-1.34, .40, .31 * q)), k.n(0, 1, 0), [.065], [.026])
    m.leaf('Head_Fang_' + S, 'head', P((.52, -.12, .10 * q), (.68, -.20, .085 * q), (.80, -.34, .06 * q)), k.n(.3, 0, 1 * q), [.03, .03, 0], fold=.3, **calm)
    m.leaf('Jaw_Side_' + S, 'jaw', [vec(.13 * s, 1.74, 1.28), vec(.12 * s, 1.57, 1.46), vec(.02 * s, 1.49, 1.78)], (1 * s, -.25, .2), [.045, .06, 0], fold=.35, **calm)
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
