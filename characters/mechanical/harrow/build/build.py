#!/usr/bin/env python3
"""Harrow: a hunched, gun-armed beast. Cable insides, separate folded white armour, one idle.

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
    # thigh: big overlapping shells, open underneath and at the joints
    t = On(hip, knee, (s * .55, .85, -.1), s)
    b = 'thigh_' + S
    mid = hip * .5 + knee * .5
    m.leaf('Thigh_Main_' + S, b, t.p((-.26, .26, -.02), (.04, .39, -.02), (.42, .45, 0), (.78, .38, .01), (1.10, .22, .02)), t.n(0, 1, .1),
           [.12, .29, .345, .28, .08], fold=.64, bolts=3, layer=(.12, .8, .5), strut=mid)
    m.leaf('Thigh_Front_' + S, b, t.p((-.02, .10, .33), (.32, .11, .425), (.70, .09, .38), (1.02, .02, .24)), t.n(0, .12, 1),
           [.07, .15, .14, 0], fold=.5, bolts=1, strut=mid)
    m.leaf('Thigh_Rear_' + S, b, t.p((-.12, .06, -.30), (.25, .06, -.41), (.62, .04, -.37), (.95, .02, -.22)), t.n(0, .1, -1),
           [.08, .16, .15, .04], fold=.5, bolts=1, strut=mid)
    m.leaf('Thigh_Under_' + S, b, t.p((.18, -.27, .05), (.5, -.30, .05), (.85, -.20, .03)), t.n(0, -1, .1), [.05, .13, .03], fold=.4, mat='Armor_Grey')
    # knee: cap and spike
    k = On(knee, knee + (knee - hip), (0, 1, 0), s)
    m.leaf('Knee_Cap_' + S, 'calf_' + S, [knee + v for v in (vec(-.02 * s, .22, .02), vec(.10 * s, .16, .16), vec(.12 * s, -.02, .20), vec(.09 * s, -.20, .12))],
           (s * .45, .15, 1), [.05, .13, .13, 0], fold=.55, bolts=1, layer=(.2, .75, .5))
    # shin: long guards on a leg that slants back
    c = On(knee, ankle, (0, .3, 1), s)
    b = 'calf_' + S
    m.leaf('Shin_Front_' + S, b, c.p((.10, .17, 0), (.38, .20, 0), (.72, .175, 0), (1.02, .13, 0)), c.n(0, 1, 0), [.06, .125, .11, .05], fold=.7, bolts=1, strut=knee * .55 + ankle * .45)
    out = 1 if np.dot(c.s, (s, 0, 0)) > 0 else -1
    m.leaf('Shin_Outer_' + S, b, c.p((.02, 0, .19 * out), (.34, -.02, .235 * out), (.72, -.02, .19 * out), (1.0, 0, .13 * out)), c.n(0, -.1, out), [.05, .13, .11, 0], fold=.45, bolts=1, layer=(.15, .8, .5))
    m.leaf('Shin_Inner_' + S, b, c.p((.15, 0, -.18 * out), (.5, -.02, -.19 * out), (.88, 0, -.13 * out)), c.n(0, 0, -out), [.05, .10, .03], fold=.4, mat='Armor_Grey')
    m.blade('Shin_Fin_' + S, b, c.p((.25, -.13, 0), (.42, -.22, 0), (.36, -.34, 0), (.12, -.52, 0)), c.n(1, 0, 0), [.10, .09, .05], [.028, .026, .016])
    # foot
    f = On(ankle, ball, (0, .5, 1), s)
    b = 'foot_' + S
    m.leaf('Foot_Top_' + S, b, f.p((-.10, .13, 0), (.30, .165, 0), (.72, .155, 0), (1.12, .13, 0)), f.n(0, 1, 0), [.04, .12, .13, .05], fold=.6, bolts=1, layer=(.2, .85, .45))
    for q, side in ((1, 'A'), (-1, 'B')):
        m.leaf('Foot_Side%s_%s' % (side, S), b, f.p((.02, 0, .13 * q), (.42, -.01, .17 * q), (.9, 0, .14 * q)), f.n(0, 0, q), [.03, .085, .03], fold=.4)
    m.blade('Heel_Spur_' + S, b, f.p((.0, -.10, 0), (.16, -.19, 0), (.10, -.34, 0)), f.n(1, 0, 0), [.07, .05], [.03, .02])
    for toe in ('toe_in', 'toe_mid', 'toe_out', 'toe_back'):
        a, e = '%s_01_%s' % (toe, S), '%s_02_%s' % (toe, S)
        q = On(J(a), m.to(a), (0, 1, 0))
        m.leaf('%s_Plate_%s' % (toe, S), a, q.p((-.10, .075, 0), (.4, .098, 0), (1.0, .07, 0)), q.n(0, 1, 0), [.035, .072, .035], fold=.55, cols=5, thick=.015, bevel=.006)
        q = On(J(e), m.to(e), (0, 1, 0))
        m.blade('%s_Claw_%s' % (toe, S), e, q.p((.05, .035, 0), (.38, .06, 0), (.75, .035, 0), (1.08, 0, 0)), q.n(0, 1, 0), [.05, .058, .032], [.05, .048, .024])


# ---------------------------------------------------------------- planted arm
a = On(sh, el, (1, .25, 0))
m.leaf('Shoulder_Main_L', 'clavicle_L', [vec(.50, 2.80, .30), vec(.82, 2.90, .42), vec(1.12, 2.76, .50), vec(1.28, 2.44, .52), vec(1.30, 2.10, .48)],
       [(-.2, 1, .1), (.1, 1, .1), (.7, .75, .1), (1, .2, .1), (1, 0, .1)], [.10, .27, .32, .26, 0], fold=.5, bolts=3, layer=(.18, .78, .5), strut=sh)
m.leaf('Shoulder_Front_L', 'clavicle_L', [vec(.62, 2.62, .80), vec(.86, 2.50, .90), vec(1.02, 2.20, .84), vec(1.06, 1.94, .70)], (.3, .1, 1), [.07, .16, .14, 0], fold=.5, bolts=1, strut=sh)
m.leaf('Shoulder_Rear_L', 'clavicle_L', [vec(.62, 2.66, .10), vec(.88, 2.54, .02), vec(1.06, 2.22, .06), vec(1.12, 1.98, .14)], (.3, .1, -1), [.07, .15, .13, 0], fold=.5)
m.blade('Shoulder_Spike_L', 'clavicle_L', [vec(.92, 2.84, .30), vec(1.02, 3.02, .20), vec(1.16, 3.20, .02), vec(1.24, 3.50, -.26)], (0, .3, 1), [.10, .12, .08], [.04, .045, .03])
m.leaf('UpperArm_Outer_L', 'upperarm_L', a.p((.34, .23, 0), (.58, .265, 0), (.82, .23, 0), (1.02, .17, 0)), a.n(0, 1, 0), [.08, .17, .14, 0], fold=.65, bolts=1, strut=sh * .4 + el * .6)
m.leaf('UpperArm_Front_L', 'upperarm_L', a.p((.38, .02, .22), (.62, .02, .25), (.92, 0, .17)), a.n(0, 0, 1), [.07, .125, .03], fold=.5, mat='Armor_Grey')
m.leaf('UpperArm_Rear_L', 'upperarm_L', a.p((.36, 0, -.21), (.60, 0, -.24), (.90, 0, -.17)), a.n(0, 0, -1), [.06, .12, .03], fold=.5)
m.leaf('Elbow_Cap_L', 'lowerarm_L', [el + v for v in (vec(.06, .22, -.10), vec(.12, .08, -.20), vec(.10, -.10, -.20), vec(.05, -.26, -.10))], (.45, .1, -1), [.05, .12, .11, 0], fold=.55, bolts=1)
m.blade('Elbow_Spike_L', 'lowerarm_L', [el + v for v in (vec(.06, -.02, -.18), vec(.08, .04, -.32), vec(.10, .16, -.46), vec(.12, .40, -.62))], (0, 1, .4), [.08, .085, .05], [.035, .035, .022])
f = On(el, wr, (1, 0, .1))
m.leaf('Forearm_Outer_L', 'lowerarm_L', f.p((.06, .20, 0), (.30, .275, 0), (.60, .27, 0), (.88, .20, 0), (1.06, .13, 0)), f.n(0, 1, 0), [.06, .17, .165, .12, 0], fold=.65, bolts=3, layer=(.12, .78, .5), strut=el * .5 + wr * .5)
m.leaf('Forearm_Front_L', 'lowerarm_L', f.p((.12, .02, .20), (.42, .03, .245), (.75, .02, .20), (1.0, 0, .13)), f.n(0, 0, 1), [.05, .13, .11, .04], fold=.55, bolts=1)
m.leaf('Forearm_Rear_L', 'lowerarm_L', f.p((.12, .02, -.19), (.42, .03, -.24), (.75, .02, -.19), (1.0, 0, -.12)), f.n(0, 0, -1), [.05, .13, .11, .04], fold=.55)
m.leaf('Forearm_Inner_L', 'lowerarm_L', f.p((.22, -.19, 0), (.5, -.215, 0), (.82, -.16, 0)), f.n(0, -1, 0), [.05, .11, .04], fold=.5, mat='Armor_Grey')
m.blade('Forearm_Blade_A_L', 'lowerarm_L', f.p((.66, .24, -.04), (.46, .33, -.05), (.18, .37, -.07), (-.18, .43, -.10)), f.n(0, 1, 0), [.09, .10, .065], [.035, .036, .024])
m.blade('Forearm_Blade_B_L', 'lowerarm_L', f.p((.74, .17, -.14), (.56, .22, -.21), (.32, .23, -.27), (.04, .25, -.34)), f.n(0, .5, -.8), [.07, .08, .05], [.03, .03, .02])
h = On(wr, PALM, (.1, .6, .8))
m.leaf('Hand_Back_L', 'hand_L', [vec(1.47, .56, .74), vec(1.50, .47, .92), vec(1.51, .35, 1.05), vec(1.52, .27, 1.12)], (.05, .75, .65), [.05, .13, .145, .06], fold=.5, bolts=1, layer=(.15, .8, .45))
m.leaf('Hand_Side_L', 'hand_L', [vec(1.62, .44, .76), vec(1.65, .32, .90), vec(1.62, .22, 1.02)], (1, .2, 0), [.03, .08, .03], fold=.4)
for g in FINGERS:
    for i in (1, 2):
        b = '%s_%02d_L' % (g, i)
        q = On(J(b), m.to(b), (0, 1, 0))
        m.leaf('%s_Plate_%d_L' % (g, i), b, q.p((-.05, .07, 0), (.45, .09, 0), (1.0, .06, 0)), q.n(0, 1, 0), [.03, .06, .03], fold=.55, thick=.014, bevel=.005)
    b = g + '_03_L'
    q = On(J(b), m.to(b), (0, 1, 0))
    m.blade(g + '_Claw_L', b, q.p((.02, .025, 0), (.32, .05, 0), (.70, .032, 0), (1.05, 0, 0)), q.n(0, 1, 0), [.042, .05, .03], [.042, .04, .02])

# ---------------------------------------------------------------- gun arm
m.leaf('Shoulder_Main_R', 'clavicle_R', [vec(-.52, 2.96, .24), vec(-.82, 3.10, .42), vec(-1.12, 3.04, .66), vec(-1.32, 2.82, .84), vec(-1.40, 2.56, .92)],
       [(.2, 1, 0), (0, 1, .1), (-.4, 1, .3), (-.8, .5, .5), (-.8, .2, .6)], [.10, .26, .30, .24, 0], fold=.5, bolts=3, layer=(.18, .78, .5), strut=shr)
m.leaf('Shoulder_Front_R', 'clavicle_R', [vec(-.58, 2.72, .84), vec(-.84, 2.64, .96), vec(-1.04, 2.42, .98), vec(-1.10, 2.18, .90)], (-.15, 0, 1), [.07, .16, .13, 0], fold=.5, bolts=1, strut=shr)
m.leaf('Shoulder_Rear_R', 'clavicle_R', [vec(-.62, 2.84, .10), vec(-.94, 2.80, .16), vec(-1.22, 2.60, .32), vec(-1.32, 2.36, .46)], (-.5, 0, -.9), [.07, .17, .14, 0], fold=.5)
for i, (z, h2) in enumerate(((.20, 3.46), (.42, 3.36))):
    m.blade('Shoulder_Spike_%d_R' % (i + 1), 'clavicle_R', [vec(-.80 - i * .16, 3.02, z + .10), vec(-.84 - i * .18, 3.16, z), vec(-.86 - i * .2, h2 - .14, z - .24), vec(-.84 - i * .2, h2, z - .60)], (0, .8, .6), [.08, .085, .055], [.032, .034, .022])
u = On(shr, elr, (0, 1, 0))
m.leaf('UpperArm_Outer_R', 'upperarm_R', u.p((.38, .22, 0), (.68, .24, 0), (1.0, .17, 0)), u.n(0, 1, 0), [.07, .14, .05], fold=.6, bolts=1)
m.leaf('UpperArm_Under_R', 'upperarm_R', u.p((.30, -.20, 0), (.62, -.24, 0), (.98, -.16, 0)), u.n(0, -1, 0), [.07, .14, .03], fold=.55)
e = On(elr, gun, (-.4, 1, .2))
m.leaf('Elbow_Cap_R', 'lowerarm_R', [elr + v for v in (vec(.10, .20, -.10), vec(-.06, .22, .02), vec(-.17, .12, .12), vec(-.22, -.04, .20))], (-.7, .7, -.1), [.05, .13, .12, 0], fold=.55, bolts=1)
m.leaf('Forearm_Top_R', 'lowerarm_R', e.p((.24, .22, 0), (.58, .25, 0), (1.0, .21, 0)), e.n(0, 1, 0), [.06, .15, .07], fold=.6)
m.leaf('Forearm_Under_R', 'lowerarm_R', e.p((.24, -.20, 0), (.58, -.23, 0), (1.0, -.19, 0)), e.n(0, -1, 0), [.06, .14, .06], fold=.6, mat='Armor_Grey')
g = On(gun, muz, (0, 1, 0))
half = gun * .5 + muz * .5
for nm, ang, wd, ov in (('Top', 0, .20, (.15, .8, .5)), ('Outer', 82, .17, (.2, .8, .5)), ('Inner', -82, .17, None), ('Under', 180, .18, None)):
    c, s_ = np.cos(np.radians(ang)), np.sin(np.radians(ang))
    at = lambda x, r: (x, r * c, r * s_)
    m.leaf('Gun_%s_R' % nm, 'weapon_R', g.p(at(-.02, .22), at(.18, .275), at(.55, .285), at(.86, .255), at(1.04, .20)), g.n(0, c, s_),
           [.07, wd * .92, wd, wd * .85, .06], fold=.42, bolts=3, layer=ov, strut=half, mat='Armor_White' if nm != 'Under' else 'Armor_Grey')
for i, (o, sd, l) in enumerate(((.34, -.12, 1.42), (.36, .12, 1.30))):
    m.blade('Gun_Blade_%d_R' % (i + 1), 'weapon_R', g.p((-.22, o - .02, sd), (.12, o + .07, sd), (.62, o + .055, sd), (l, o - .02, sd)), g.n(0, 1, 0), [.05, .09, .075], [.03, .042, .034])
m.blade('Gun_Blade_3_R', 'weapon_R', g.p((.10, -.30, 0), (.38, -.37, 0), (.78, -.34, 0), (1.16, -.27, 0)), g.n(0, -1, 0), [.05, .085, .06], [.03, .036, .026])
for i in range(4):
    q = g.p((.30 + i * .13, .315 - .012 * i, 0))[0]
    box(m.armor['Gun_Top_R_Top'], q + g.o * .035, np.array([g.x, g.o, np.cross(g.x, g.o)]), (.045, .03, .16), 'Glow' if i == 1 else 'Steel_Dark', [(m.index['weapon_R'], 1.0)])

# ---------------------------------------------------------------- torso
m.leaf('Back_Ridge_1', 'chest', [vec(0, 2.52, 1.02), vec(0, 2.72, .74), vec(0, 2.76, .42), vec(0, 2.68, .16)], (0, 1, .25), [0, .17, .21, .08], fold=.45, bolts=1, layer=(.25, .85, .45))
m.leaf('Back_Ridge_2', 'spine_02', [vec(0, 2.66, .30), vec(0, 2.62, .08), vec(0, 2.46, -.18), vec(0, 2.32, -.30)], (0, 1, -.4), [.07, .20, .17, .05], fold=.45, bolts=1, layer=(.2, .8, .45))
m.leaf('Back_Ridge_3', 'spine_01', [vec(0, 2.38, -.12), vec(0, 2.28, -.32), vec(0, 2.12, -.54), vec(0, 2.02, -.62)], (0, 1, -.6), [.06, .19, .16, .05], fold=.5, bolts=1)
m.leaf('Back_Ridge_4', 'pelvis', [vec(0, 2.10, -.52), vec(0, 2.03, -.70), vec(0, 1.90, -.90), vec(0, 1.84, -1.04)], (0, 1, -.4), [.06, .20, .17, 0], fold=.55, bolts=1, layer=(.2, .8, .45))
m.leaf('Belly_1', 'chest', [vec(0, 2.04, .98), vec(0, 1.80, .80), vec(0, 1.66, .52)], (0, -.6, 1), [.10, .19, .05], fold=.4, bolts=1)
m.leaf('Belly_2', 'spine_02', [vec(0, 1.74, .46), vec(0, 1.60, .22), vec(0, 1.52, -.04)], (0, -1, .5), [.06, .17, .04], fold=.4, mat='Armor_Grey')
m.leaf('Pelvis_Spear', 'pelvis', [vec(0, 1.48, -.24), vec(0, 1.32, -.18), vec(0, 1.10, -.22), vec(0, .82, -.32)], (0, -.1, 1), [.06, .13, .09, 0], fold=.5, bolts=1, layer=(.1, .7, .5), tip=True)


@both
def body(s, S):
    # collar petals: tall shields that frame the head
    m.leaf('Collar_Inner_' + S, 'chest', mir([(.40, 1.52, .98), (.50, 1.78, 1.02), (.57, 2.12, .95), (.58, 2.54, .76), (.54, 2.88, .46), (.50, 3.16, .14)], s),
           [vec(.45 * s, -.2, .9), vec(.5 * s, 0, .9), vec(.6 * s, .1, .8), vec(.65 * s, .35, .7), vec(.6 * s, .6, .5), vec(.6 * s, .6, .4)],
           [0, .10, .155, .165, .12, 0], fold=.5, bolts=3, layer=(.14, .72, .45), strut=(.12 * s, 2.15, .62), tip=True)
    m.leaf('Collar_Outer_' + S, 'chest', mir([(.56, 1.58, .62), (.68, 1.88, .62), (.75, 2.18, .54), (.73, 2.48, .36), (.66, 2.70, .12)], s),
           (.9 * s, .05, .35), [0, .13, .17, .12, 0], fold=.45, bolts=1, strut=(.2 * s, 2.1, .45), tip=True)
    m.leaf('Rib_1_' + S, 'spine_02', mir([(.34, 2.44, .12), (.48, 2.16, .16), (.44, 1.84, .24), (.26, 1.62, .32)], s), (1 * s, 0, 0), [.05, .12, .11, .03], fold=.4, bolts=1)
    m.leaf('Rib_2_' + S, 'spine_01', mir([(.30, 2.26, -.18), (.42, 2.02, -.14), (.38, 1.78, -.06), (.22, 1.60, .02)], s), (1 * s, 0, -.1), [.05, .115, .10, .03], fold=.4, mat='Armor_Grey')
    m.leaf('Hip_Guard_' + S, 'pelvis', mir([(.18, 2.00, -.66), (.36, 1.96, -.66), (.52, 1.80, -.72), (.60, 1.56, -.82)], s), [vec(.3 * s, 1, -.2), vec(.6 * s, 1, -.2), vec(1 * s, .6, -.3), vec(1 * s, .1, -.4)],
           [.05, .16, .17, 0], fold=.45, bolts=1, layer=(.2, .8, .45), tip=True)
    m.leaf('Hip_Front_' + S, 'pelvis', mir([(.12, 1.62, -.16), (.24, 1.46, -.12), (.26, 1.24, -.18)], s), (.3 * s, -.2, 1), [.05, .09, 0], fold=.4)
    for i, (p, q) in enumerate(BLADES):
        b = 'blade_%02d_%s' % (i + 1, S)
        p, q = vec(p[0] * s, *p[1:]), vec(q[0] * s, *q[1:])
        d, bow = q - p, vec(.10 * s, .10, .06) * (1 - i * .15)
        k = 1 - i * .16
        m.blade('Back_Blade_%d_%s' % (i + 1, S), b, [p - d * .06, p + d * .22 + bow * .7, p + d * .5 + bow, p + d * .78 + bow * .6, q], (0, -.35, 1), [.07 * k, .15 * k, .15 * k, .09 * k], [.035, .055 * k, .05 * k, .03 * k])
        m.hub(p, np.cross(d, (0, 0, 1)), .06, b, .13)
        a = m.bones[m.bones[m.index[b]]['parent']]
        for z in (-.06, .06):  # brackets down to the spine
            m.rod((a['at'] + a['to']) / 2 + vec(.10 * s, .06, z), p + vec(0, 0, z * .5), .022, a['name'])


# ---------------------------------------------------------------- tail
for i in range(10):
    b, k = 'tail_%02d' % (i + 1), 1 - i * .065
    t = On(TAIL[i], TAIL[i + 1], (0, 1, 0) if i < 6 else (TAIL[i] - vec(TAIL[6][0] - .25, 1.9, TAIL[6][2] + .1)))
    m.leaf('Tail_Top_%02d' % (i + 1), b, t.p((-.12, .16 * k, 0), (.30, .215 * k, 0), (.72, .20 * k, 0), (1.06, .225 * k, 0)), t.n(0, 1, 0), [.05 * k, .115 * k, .10 * k, 0], fold=.6, bolts=1 if i < 6 else 0, thick=.018, bevel=.007)
    for q, side in ((1, 'A'), (-1, 'B')):
        m.leaf('Tail_Side%s_%02d' % (side, i + 1), b, t.p((.02, -.03, .15 * k * q), (.45, -.04, .185 * k * q), (.95, -.02, .15 * k * q)), t.n(0, -.35, q), [.03 * k, .08 * k, .02 * k], fold=.45, thick=.015, bevel=.006,
               mat='Armor_White' if i % 2 else 'Armor_Grey')
t = On(TAIL[9], TAIL[10], (0, 0, 1))
m.blade('Tail_Blade', 'tail_10', t.p((.55, 0, 0), (1.1, .02, 0), (1.7, .01, 0), (2.9, -.03, 0)), t.n(0, 1, 0), [.05, .10, .075], [.035, .038, .026])

# ---------------------------------------------------------------- head: a low, wedge-shaped skull
k = On(J('head'), m.to('head'), (0, 1, .4))
k.o, k.s = k.o * 1.28, k.s * 1.28
P = lambda *pts: k.p(*pts)
m.grow = 1.28
m.leaf('Head_Crest', 'head', P((-.42, .27, 0), (-.12, .255, 0), (.22, .215, 0), (.62, .12, 0), (1.10, -.03, 0)), k.n(0, 1, 0), [0, .085, .10, .075, 0], fold=.5, layer=(.2, .75, .4), rough=.02, skew=0, tip=True)
m.leaf('Jaw_Chin', 'jaw', [vec(0, 1.62, 1.30), vec(0, 1.48, 1.48), vec(0, 1.44, 1.66), vec(0, 1.47, 1.78)], (0, -1, .4), [.05, .085, .06, 0], fold=.5, rough=.02, skew=0, tip=True)
for s, S in ((1, 'L'), (-1, 'R')):
    q = s * (1 if k.s[0] > 0 else -1)
    m.leaf('Head_Brow_' + S, 'head', P((-.55, .30, .27 * q), (-.18, .21, .215 * q), (.18, .15, .175 * q), (.55, .065, .105 * q), (.95, -.03, .035 * q)), k.n(0, .75, .7 * q), [0, .075, .082, .06, 0], fold=.35, rough=.02, skew=0, tip=True)
    m.leaf('Head_Cheek_' + S, 'head', P((-.22, .02, .235 * q), (.10, -.03, .215 * q), (.45, -.06, .145 * q), (.92, -.09, .05 * q)), k.n(0, -.15, 1 * q), [.03, .095, .07, 0], fold=.35, rough=.02, skew=0, bolts=1, tip=True)
    m.blade('Head_Horn_' + S, 'head', P((-.10, .20, .20 * q), (-.42, .31, .27 * q), (-.80, .38, .31 * q), (-1.30, .36, .30 * q)), k.n(0, 1, 0), [.05, .062, .042], [.028, .03, .02])
    m.leaf('Head_Fang_' + S, 'head', P((.55, -.13, .10 * q), (.70, -.20, .085 * q), (.80, -.33, .06 * q)), k.n(.3, 0, 1 * q), [.03, .028, 0], fold=.3, cols=3, thick=.014, bevel=.005, rough=0, skew=0, mat='Armor_Grey', tip=True)
    m.leaf('Jaw_Side_' + S, 'jaw', [vec(.13 * s, 1.74, 1.28), vec(.125 * s, 1.60, 1.42), vec(.07 * s, 1.52, 1.62), vec(.02 * s, 1.50, 1.76)], (1 * s, -.25, .2), [.04, .055, .04, 0], fold=.35, rough=.02, skew=0, tip=True)
    w = [(m.index['head'], 1.0)]
    eye = P((.16, .055, .185 * q), (.50, .005, .125 * q))
    ax = basis(eye[1] - eye[0], k.n(0, .75, .7 * q))
    box(m.parts, (eye[0] + eye[1]) / 2, ax, (np.linalg.norm(eye[1] - eye[0]), .034, .05), 'Glow', w, .25)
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
