#!/usr/bin/env python3
"""Auroch: a broad, upright guardian. One solid clump of cables inside, separate white armour shells, one idle.

    python3 characters/mechanical/auroch/build/build.py          # needs numpy and scipy
    python3 characters/mechanical/auroch/build/build.py --high   # SK_Auroch_High.fbx, the same model at full detail

Writes ../export/SK_Auroch.fbx. Units in here are metres, Y up, facing +Z; +X is the character's left.
"""
import os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, *['..'] * 4, 'tools'), os.path.join(HERE, *['..'] * 4, 'tools', 'mech')]
from kit import Mech, On, box, vec
from motion import bake

HIGH = '--high' in sys.argv
m = Mech('Auroch', seed=21, low=not HIGH)
m.accent, m.dots, m.soft = 'Steel_Dark', 3, .12
SIDES = ((1, 'L'), (-1, 'R'))
mir = lambda pts, s: [vec(p[0] * s, p[1], p[2]) for p in pts]

# ================================================================ skeleton
m.bone('root', None, (0, 0, 0), (0, 0, 1))
for name, parent, a, b in (('pelvis', 'root', (0, 1.50, 0), (0, 1.66, 0)), ('spine_01', 'pelvis', (0, 1.66, 0), (0, 1.86, -.01)), ('spine_02', 'spine_01', (0, 1.86, -.01), (0, 2.08, -.02)),
                           ('chest', 'spine_02', (0, 2.08, -.02), (0, 2.42, .01)), ('neck', 'chest', (0, 2.42, .01), (0, 2.56, .05)), ('head', 'neck', (0, 2.56, .05), (0, 2.88, .07))):
    m.bone(name, parent, a, b, (0, 0, 1))
FINGERS = {'index': (.078, .255), 'middle': (.027, .275), 'ring': (-.024, .262), 'pinky': (-.073, .222)}
for s, S in SIDES:
    at = lambda x, y, z: vec(x * s, y, z)
    m.bone('clavicle_' + S, 'chest', at(.12, 2.32, 0), at(.58, 2.30, -.03))
    m.bone('upperarm_' + S, 'clavicle_' + S, at(.58, 2.30, -.03), at(.81, 1.79, -.07))
    m.bone('lowerarm_' + S, 'upperarm_' + S, at(.81, 1.79, -.07), at(.95, 1.29, .07))
    m.bone('hand_' + S, 'lowerarm_' + S, at(.95, 1.29, .07), at(.98, 1.08, .125))
    for f, (z, l) in FINGERS.items():
        p = [at(.980, 1.075, .125 + z), at(.996, 1.075 - l * .42, .138 + z * 1.12), at(.972, 1.075 - l * .76, .155 + z * 1.16), at(.925, 1.075 - l * 1.02, .168 + z * 1.16)]
        for i in range(3):
            m.bone('%s_%02d_%s' % (f, i + 1, S), 'hand_' + S if i == 0 else '%s_%02d_%s' % (f, i, S), p[i], p[i + 1])
    p = [at(.935, 1.215, .175), at(.905, 1.105, .250), at(.890, 1.010, .290)]
    for i in range(2):
        m.bone('thumb_%02d_%s' % (i + 1, S), 'hand_' + S if i == 0 else 'thumb_01_' + S, p[i], p[i + 1])
    m.bone('thigh_' + S, 'pelvis', at(.22, 1.46, 0), at(.36, .82, .06), (0, 0, 1))
    m.bone('calf_' + S, 'thigh_' + S, at(.36, .82, .06), at(.42, .17, -.05), (0, 0, 1))
    m.bone('foot_' + S, 'calf_' + S, at(.42, .17, -.05), at(.455, .05, .22))
    m.bone('toe_' + S, 'foot_' + S, at(.455, .05, .22), at(.48, .04, .46))
J = m.at

# ================================================================ inside
# All of this melts into one closed body further down: see m.fuse()
m.clump([(0, 1.38, 0), J('pelvis'), J('spine_01'), J('spine_02'), J('chest'), (0, 2.26, -.01), (0, 2.44, .01)], [.14, .175, .155, .185, .255, .27, .15],
        ['pelvis', 'pelvis', 'spine_01', 'spine_02', 'chest', 'chest'], 24, (.11, .18), 1.8, .35)
m.clump([(0, 2.34, .0), J('neck'), J('head'), (0, 2.72, .05)], [.14, .115, .11, .10], ['chest', 'neck', 'head'], 14, (.14, .22), 1.4)
for s, S in SIDES:
    at = lambda x, y, z: vec(x * s, y, z)
    sh, el, wr, tip = J('upperarm_' + S), J('lowerarm_' + S), J('hand_' + S), m.to('hand_' + S)
    m.clump([at(.06, 2.24, 0), J('clavicle_' + S), sh, sh * .5 + el * .5, el, el * .55 + wr * .45, wr, tip], [.16, .18, .175, .145, .11, .125, .076, .062],
            ['chest', 'clavicle_' + S, 'upperarm_' + S, 'upperarm_' + S, 'lowerarm_' + S, 'lowerarm_' + S, 'hand_' + S], 17, (.13, .22), 2.6)
    m.hub(el, (0, .15, 1), .085, 'lowerarm_' + S, .25)
    m.hub(wr, (0, .2, 1), .048, 'hand_' + S, .14)
    for f in FINGERS:
        a, b, c = ('%s_%02d_%s' % (f, i, S) for i in (1, 2, 3))
        m.clump([wr * .4 + J(a) * .6, J(a), J(b), J(c), m.to(c)], [.038, .030, .027, .023, .012], ['hand_' + S, a, b, c], 5, (.34, .42), 1.0, 0, .02)
        for k in (b, c):
            m.hub(J(k), (0, .1, 1), .023, k, .058)
    m.clump([J('thumb_01_' + S), J('thumb_02_' + S), m.to('thumb_02_' + S)], [.034, .029, .013], ['thumb_01_' + S, 'thumb_02_' + S], 5, (.34, .42), 1.0, 0, .02)
    hip, knee, ankle, ball = J('thigh_' + S), J('calf_' + S), J('foot_' + S), J('toe_' + S)
    m.clump([at(.05, 1.50, 0), hip, hip * .55 + knee * .45, knee, knee * .55 + ankle * .45, ankle, ball], [.14, .175, .155, .115, .125, .078, .060],
            ['pelvis', 'thigh_' + S, 'thigh_' + S, 'calf_' + S, 'calf_' + S, 'foot_' + S], 18, (.12, .21), 2.4)
    m.hub(knee, (1, 0, 0), .095, 'calf_' + S, .27)
    m.hub(ankle, (1, 0, 0), .065, 'foot_' + S, .19)
    # heavier cables where the armour is open
    for a, ba, b, bb, r, out in ((at(.27, 2.12, .11), 'chest', at(.13, 1.60, .11), 'pelvis', .030, at(.01, 0, .03)), (at(.29, 2.06, .03), 'chest', at(.17, 1.58, .06), 'pelvis', .026, at(.02, 0, .02)),
                                 (at(.20, 2.26, -.18), 'chest', at(.64, 2.08, -.13), 'upperarm_' + S, .028, at(0, 0, -.03)), (at(.20, 2.22, .14), 'chest', at(.63, 2.06, .06), 'upperarm_' + S, .026, at(0, 0, .03)),
                                 (at(.10, 2.38, .09), 'chest', at(.065, 2.64, .11), 'head', .020, at(.01, 0, .01)), (at(.10, 2.38, -.08), 'chest', at(.065, 2.66, -.04), 'head', .022, at(.02, 0, -.03)),
                                 (at(.10, 1.48, .12), 'pelvis', at(.21, 1.14, .13), 'thigh_' + S, .026, at(-.01, 0, .03))):
        m.strand(a, ba, b, bb, r, out)

# ================================================================ outside
SHIELD = [(0, .24, .76), (.14, .04, .96), (.62, 0, 1), (.88, .20, .80), (1, .40, .60)]
SLANT = [(0, .02, .70), (.12, 0, .95), (.60, .03, 1), (.86, .14, .98), (1, .46, .86)]
BLOCK = [(0, .16, .86), (.09, 0, 1), (.86, 0, 1), (1, .14, .78)]
WEDGE = [(0, .30, .70), (.22, .05, .95), (.68, .02, .98), (1, .34, .66)]
POINT = [(0, .12, .88), (.12, 0, 1), (.55, .06, .94), (.85, .30, .70), (1, .47, .53)]
SH = dict(style='shell', thick=.030, round_=.013)
LY = dict(style='layers', thick=.028, lift=.032, round_=.012)
DK = dict(style='shell', thick=.016, round_=.007, mat='Armor_Navy', line=False)
SM = dict(style='shell', thick=.010, round_=.0045, planes=3, line=False)

# ---------------------------------------------------------------- torso, front: a stack that narrows down to a point
q = m.leaf('Sternum_1', 'chest', [vec(0, 2.38, .235), vec(0, 2.24, .345), vec(0, 2.06, .365), vec(0, 1.90, .300)], (0, .1, 1), [.13, .205, .180, .085], fold=.42, outline=SHIELD, slots=2, line=False, cols=12, **SH)
for v in (-1, 1):
    q.trace([(.10, .5 + .20 * v), (.34, .5 + .26 * v), (.52, .5 + .15 * v), (.90, .5 + .10 * v)])
q.vent(.80, .5, .075, .030, 90, 'Steel_Dark')
q = m.leaf('Sternum_2', 'spine_02', [vec(0, 2.02, .270), vec(0, 1.86, .285), vec(0, 1.70, .235)], (0, -.05, 1), [.165, .160, .075], fold=.50, outline=SHIELD, slots=2, planes=0, cols=10, **SH)
q = m.leaf('Abdomen', 'spine_01', [vec(0, 1.80, .205), vec(0, 1.68, .235), vec(0, 1.55, .215)], (0, -.05, 1), [.125, .140, .085], fold=.55, outline=SHIELD, slots=1, planes=0, cols=10, **SH)
q.vent(.42, .5, .070, .028, 90, 'Steel_Dark')
m.leaf('Waist_Spear', 'pelvis', [vec(0, 1.63, .195), vec(0, 1.50, .235), vec(0, 1.30, .215), vec(0, 1.04, .150)], (0, -.05, 1), [.105, .125, .085, .035], fold=.60, outline=POINT, slots=2, planes=0, cols=10, **SH)
m.leaf('Waist_Spear_Top', 'pelvis', [vec(0, 1.58, .250), vec(0, 1.48, .272), vec(0, 1.36, .258)], (0, -.05, 1), [.055, .068, .03], fold=.5, outline=SHIELD, slots=0, line=False, planes=0, cols=8, **SH)
m.leaf('Throat', 'chest', [vec(0, 2.47, .125), vec(0, 2.41, .185), vec(0, 2.34, .225)], (0, .5, 1), [.075, .090, .06], fold=.6, outline=BLOCK, rows=5, **DK)
# back
q = m.leaf('Back', 'chest', [vec(0, 2.47, -.12), vec(0, 2.32, -.265), vec(0, 2.10, -.285), vec(0, 1.90, -.205)], [(0, .8, -1), (0, .3, -1), (0, 0, -1), (0, -.2, -1)], [.24, .43, .39, .19], fold=.55, outline=BLOCK, plates=(2, 3), slots=8, **LY)
q[1].vent(.55, .5, .13, .030, 0, 'Steel_Dark')
m.leaf('Spine_Low', 'spine_01', [vec(0, 1.94, -.185), vec(0, 1.76, -.180), vec(0, 1.58, -.195)], (0, 0, -1), [.12, .13, .14], fold=.6, outline=BLOCK, plates=(3, 1), slots=3, under=False, **LY)
m.leaf('Tail_Guard', 'pelvis', [vec(0, 1.62, -.205), vec(0, 1.46, -.255), vec(0, 1.22, -.215)], (0, .1, -1), [.16, .19, .08], fold=.6, outline=SHIELD, plates=(2, 1), slots=3, under=False, **LY)

for s, S in SIDES:
    M = lambda *pts: mir(pts, s)
    F = lambda *fs: mir(fs, s)
    # chest and trunk
    q = m.leaf('Pec_' + S, 'chest', M((.080, 2.40, .215), (.27, 2.35, .275), (.510, 2.28, .200)), F((.1, .45, 1), (.25, .35, 1), (.6, .3, .8)), [.150, .175, .115], fold=.38, outline=SLANT, slots=3, **SH)
    m.leaf('Pec_Low_' + S, 'chest', M((.26, 2.18, .255), (.355, 2.05, .245), (.350, 1.87, .190)), (.55 * s, -.05, 1), [.100, .130, .062], fold=.55, outline=WEDGE, slots=2, **SH)
    m.leaf('Yoke_' + S, 'chest', M((.105, 2.60, -.05), (.26, 2.545, -.05), (.49, 2.45, -.05)), F((.3, 1, .1), (.3, 1, .1), (.4, 1, .1)), [.115, .185, .165], fold=.55, outline=BLOCK, slots=2, **SH)
    m.leaf('Lat_' + S, 'spine_02', M((.400, 2.14, -.02), (.390, 1.97, -.01), (.290, 1.78, .01)), (1 * s, 0, -.1), [.135, .145, .085], fold=.45, outline=SLANT, slots=2, **SH)
    for i, (y, r) in enumerate(((1.93, .215), (1.82, .195), (1.71, .190), (1.60, .200))):  # dark bands at the waist
        c = On((0, y + .065, -.005), (0, y - .055, -.005), (s, 0, 0), s)
        m.wrap('Band_%d_%s' % (i + 1, S), 'spine_02' if i == 0 else 'spine_01' if i < 3 else 'pelvis', c, [0, .5, 1], [(r + .012, r * .86), (r + .018, r * .90), (r, r * .82)], -58, 62, outline=BLOCK, rows=4, **DK)
    m.leaf('Hip_Front_' + S, 'pelvis', M((.165, 1.66, .150), (.255, 1.53, .175), (.300, 1.34, .195)), (.6 * s, .1, 1), [.075, .105, .045], fold=.5, outline=WEDGE, slots=2, **SH)
    m.leaf('Hip_Side_' + S, 'pelvis', M((.215, 1.68, -.03), (.365, 1.52, -.03), (.425, 1.24, -.02)), F((.8, .8, 0), (1, .3, 0), (1, .05, 0)), [.13, .175, .115], fold=.55, outline=SLANT, plates=(2, 1), slots=4, **LY)

    # shoulder: a huge stacked dome with loose flaps along its lower edge
    sh, el, wr = J('upperarm_' + S), J('lowerarm_' + S), J('hand_' + S)
    q = m.leaf('Shoulder_' + S, 'clavicle_' + S, M((.33, 2.52, -.02), (.55, 2.675, -.03), (.82, 2.600, -.04), (1.000, 2.36, -.05), (1.030, 2.02, -.055)), F((-.3, 1, 0), (0, 1, 0), (.7, .8, 0), (1, .25, 0), (1, 0, 0)),
               [.20, .315, .365, .345, .245], fold=.78, outline=BLOCK, plates=(3, 1), slots=8, strut=sh, **dict(LY, thick=.040, lift=.042, round_=.018))
    m.port(q[0], .62, .50, .046)
    q[1].vent(.55, .28, .13, .032, 0, 'Steel_Dark')
    for i, (z, dy) in enumerate(((.205, .03), (.075, -.03), (-.070, -.035), (-.215, .02))):  # torn-looking lower edge
        m.leaf('Shoulder_Flap_%d_%s' % (i + 1, S), 'clavicle_' + S, M((.995, 2.14 + dy, z - .05), (1.030, 1.99 + dy, z - .05), (1.010, 1.80 + dy, z - .055)), (1 * s, -.05, (z + .01) * 1.8), [.068, .084, .048], fold=.4, outline=POINT, slots=0, line=False, planes=0, cols=6, **SH)
    m.leaf('Shoulder_Front_' + S, 'clavicle_' + S, M((.50, 2.47, .245), (.70, 2.36, .290), (.82, 2.15, .235)), F((-.1, .4, 1), (.2, .1, 1), (.5, 0, 1)), [.095, .140, .085], fold=.5, outline=SLANT, slots=2, **SH)

    # arm
    a = On(sh, el, (s, .2, 0), s)
    m.wrap('UpperArm_' + S, 'upperarm_' + S, a, [.30, .58, .92], [.175, .205, .160], -78, 74, 6, outline=SLANT, plates=(2, 1), slots=3, under=False, strut=sh * .4 + el * .6, **LY)
    m.wrap('Biceps_' + S, 'upperarm_' + S, a, [.44, .64, .86], [.165, .188, .148], 92, 158, 0, outline=WEDGE, slots=1, **SH)
    m.leaf('Elbow_' + S, 'lowerarm_' + S, [el + v for v in M((.025, .15, -.120), (.050, .01, -.175), (.050, -.15, -.140))], (.35 * s, 0, -1), [.075, .108, .060], fold=.65, outline=SHIELD, slots=1, **SH)
    f = On(el, wr, (s, 0, -.1), s)
    q = m.wrap('Forearm_' + S, 'lowerarm_' + S, f, [-.24, .16, .62, 1.02], [.195, .250, .210, .135], -92, 88, 6, outline=SLANT, plates=(2, 2), slots=6, strut=el * .5 + wr * .5, **LY)
    q[3].vent(.52, .45, .19, .036, 0, 'Glow_Blue')
    m.wrap('Forearm_Inner_' + S, 'lowerarm_' + S, f, [.20, .48, .84], [.160, .182, .125], 122, 232, 0, outline=WEDGE, plates=(2, 1), slots=2, under=False, **LY)
    m.slab('Forearm_Fin_' + S, 'lowerarm_' + S, *f.p((.60, .225, -.12), (-.46, .335, -.16)), f.n(0, .5, -1), [(0, .03, .03), (.25, .095, .065), (.8, .075, .055), (1, .01, .035)], .046, bevel=.010, slots=2)
    m.leaf('Hand_' + S, 'hand_' + S, M((1.008, 1.310, .070), (1.040, 1.19, .102), (1.028, 1.075, .128)), (1 * s, 0, 0), [.066, .104, .108], fold=.35, outline=BLOCK, slots=1, **dict(SM, thick=.016, round_=.007))
    for g in FINGERS:
        for i in (1, 2, 3):
            b = '%s_%02d_%s' % (g, i, S)
            t = On(J(b), m.to(b), (s, 0, 0), s)
            k = 1 - i * .10
            m.wrap('%s_Plate_%d_%s' % (g, i, S), b, t, [.02, .5, 1.0], [.040 * k, .045 * k, .035 * k if i < 3 else .010], -80, 80, 0, outline=BLOCK if i < 3 else POINT, rows=3, **SM)
    for i in (1, 2):
        b = 'thumb_%02d_%s' % (i, S)
        m.wrap('thumb_Plate_%d_%s' % (i, S), b, On(J(b), m.to(b), (.3 * s, 0, 1), s), [.0, .5, 1.0], [.042, .047, .034 if i < 2 else .012], -80, 80, 0, outline=BLOCK if i < 2 else POINT, rows=3, **SM)

    # leg: sideways plates cover the front from 40 to 125 degrees, the outside, and the back
    hip, knee, ankle, ball = J('thigh_' + S), J('calf_' + S), J('foot_' + S), J('toe_' + S)
    t = On(hip, knee, (s, 0, 0), s)
    q = m.wrap('Thigh_Front_' + S, 'thigh_' + S, t, [.06, .34, .72, 1.02], [.215, .262, .235, .175], 36, 132, 0, outline=SLANT, plates=(2, 1), slots=5, strut=hip * .4 + knee * .6, **LY)
    m.port(q[1], .62, .30, .034)
    q = m.wrap('Thigh_Outer_' + S, 'thigh_' + S, t, [.16, .42, .76, 1.00], [.225, .268, .235, .180], -52, 24, 0, outline=SLANT, plates=(2, 1), slots=5, **LY)
    q[0].vent(.55, .5, .11, .028, 0, 'Steel_Dark')
    m.wrap('Thigh_Rear_' + S, 'thigh_' + S, t, [.14, .42, .82], [.200, .215, .165], -146, -66, 0, outline=BLOCK, plates=(2, 1), slots=3, under=False, **LY)
    m.leaf('Knee_' + S, 'calf_' + S, [knee + v for v in M((-.005, .165, .130), (0, .03, .190), (.005, -.15, .160))], (.12 * s, .1, 1), [.085, .118, .070], fold=.65, outline=SHIELD, plates=(2, 1), slots=1, under=False, **LY)
    c = On(knee, ankle, (.1 * s, 0, 1), s)
    q = m.wrap('Shin_' + S, 'calf_' + S, c, [.14, .34, .70, 1.02], [.165, .218, .160, .172], -98, 98, 0, outline=SLANT, plates=(2, 3), slots=7, strut=knee * .5 + ankle * .5, **LY)
    m.wrap('Calf_' + S, 'calf_' + S, c, [.14, .36, .72], [.168, .200, .135], 122, 238, 0, outline=WEDGE, plates=(2, 1), slots=2, under=False, **LY)
    w, e = [(m.index['foot_' + S], 1.0)], np.eye(3)[[2, 0, 1]]  # boots: thick soles, one big shell over the instep, one over the toes
    box(m.parts, vec(.435 * s, .028, .02), e, (.42, .23, .056), 'Steel_Dark', w)
    box(m.parts, vec(.470 * s, .022, .320), e, (.15, .17, .044), 'Steel_Dark', [(m.index['toe_' + S], 1.0)])
    m.leaf('Foot_Top_' + S, 'foot_' + S, M((.424, .300, .060), (.440, .215, .165), (.458, .120, .285)), F((0, .7, 1), (0, 1, .7), (0, 1, .4)), [.095, .135, .142], fold=.75, outline=BLOCK, slots=1, planes=0, cols=8, **SH)
    m.leaf('Foot_Toe_' + S, 'toe_' + S, M((.462, .150, .255), (.474, .132, .380), (.484, .056, .490)), F((0, 1, .1), (0, 1, .4), (0, .5, 1)), [.138, .150, .128], fold=.72, outline=[(0, .06, .94), (.10, 0, 1), (.70, 0, 1), (1, .14, .86)], slots=1, planes=0, cols=8, **SH)
    for q in (-1, 1):
        m.leaf('Foot_Side%s_%s' % ('AB'[q > 0], S), 'foot_' + S, M((.430 + .118 * q, .205, -.075), (.440 + .132 * q, .125, .060), (.455 + .138 * q, .085, .195)), (1 * s * q, .15, 0), [.060, .070, .045], fold=.35, outline=WEDGE, slots=0, line=False, **SH)
    m.leaf('Heel_' + S, 'foot_' + S, M((.420, .270, -.150), (.424, .150, -.205), (.430, .045, -.185)), (0, .1, -1), [.085, .115, .108], fold=.7, outline=BLOCK, slots=1, **SH)

# ---------------------------------------------------------------- head: a smooth hood swept back over a closed dark face
HD = dict(style='shell', thick=.022, round_=.010, planes=0)
m.soft = .06
q = m.leaf('Hood', 'head', [vec(0, 2.765, .285), vec(0, 2.880, .205), vec(0, 2.935, .020), vec(0, 2.885, -.165), vec(0, 2.770, -.325)], [(0, .6, 1), (0, 1, .7), (0, 1, 0), (0, 1, -.6), (0, .8, -1)],
           [.185, .200, .205, .175, .085], fold=.80, outline=[(0, .06, .94), (.10, .01, .99), (.5, 0, 1), (.85, .06, .94), (1, .30, .70)], slots=2, line=False, rows=12, cols=12, **HD)
for v in (-1, 1):
    q.trace([(.06, .5 + .13 * v), (.30, .5 + .19 * v), (.60, .5 + .17 * v), (.94, .5 + .08 * v)])
q = m.leaf('Hood_Keel', 'head', [vec(0, 2.795, .305), vec(0, 2.915, .220), vec(0, 2.975, .022), vec(0, 2.925, -.180), vec(0, 2.800, -.365)], [(0, .6, 1), (0, 1, .7), (0, 1, 0), (0, 1, -.6), (0, .8, -1)],
           [.030, .052, .060, .048, .020], fold=.6, outline=[(0, .30, .70), (.2, .05, .95), (.6, 0, 1), (1, .25, .75)], slots=0, line=False, cols=6, **HD)
q.vent(.26, .5, .085, .024, 0, 'Steel_Dark')
q = m.leaf('Face', 'head', [vec(0, 2.800, .205), vec(0, 2.700, .262), vec(0, 2.590, .262), vec(0, 2.470, .200)], [(0, .3, 1), (0, .05, 1), (0, -.1, 1), (0, -.4, 1)], [.140, .160, .138, .080], fold=.80,
           outline=[(0, .06, .94), (.4, 0, 1), (1, .16, .84)], slots=0, line=False, rows=8, mat='Armor_Navy', **HD)
q.trace([(.44, .10), (.36, .26), (.34, .5), (.36, .74), (.44, .90)], .013, 'Glow_Blue')
m.leaf('Nape', 'head', [vec(0, 2.810, -.262), vec(0, 2.690, -.245), vec(0, 2.550, -.180)], (0, -.1, -1), [.120, .135, .090], fold=.7, outline=BLOCK, slots=1, cols=8, **HD)
m.leaf('Jaw', 'head', [vec(0, 2.600, .285), vec(0, 2.510, .285), vec(0, 2.425, .215)], [(0, .1, 1), (0, -.2, 1), (0, -.6, 1)], [.055, .088, .058], fold=.75, outline=SHIELD, slots=0, line=False, cols=8, **HD)
for s, S in SIDES:
    m.leaf('Cheek_' + S, 'head', mir([(.178, 2.790, -.060), (.200, 2.700, .020), (.178, 2.600, .105), (.100, 2.485, .215)], s), mir([(1, .2, -.1), (1, 0, .15), (1, -.2, .5), (.7, -.4, 1)], s),
               [.085, .100, .078, .038], fold=.45, outline=SLANT, slots=0, cols=8, **HD)
    m.leaf('Ear_' + S, 'head', mir([(.180, 2.735, -.080), (.158, 2.735, -.190), (.095, 2.750, -.275)], s), mir([(1, 0, -.1), (1, 0, -.5), (.6, .1, -1)], s), [.080, .092, .062], fold=.4, outline=WEDGE, slots=0, line=False, cols=6, **HD)


# ================================================================ neutral pose: a slight forward hunch, head level, arms hanging
from motion import turn
from scipy.spatial.transform import Rotation as Rot

SPIN = {'spine_01': 3, 'spine_02': 5, 'chest': 6, 'neck': 7, 'head': -15}
rest = [np.block([[b['rot'], b['at'][:, None]], [np.zeros((1, 3)), 1]]) for b in m.bones]
world = []
for i, b in enumerate(m.bones):
    q = rest[i] if b['parent'] < 0 else world[b['parent']] @ np.linalg.inv(rest[b['parent']]) @ rest[i]
    q = q.copy()
    n = b['name']
    if n in SPIN:
        q[:3, :3] = Rot.from_euler('x', SPIN[n], degrees=True).as_matrix() @ q[:3, :3]
    elif n[:-2] == 'clavicle':
        q[:3, :3] = Rot.from_euler('x', -8, degrees=True).as_matrix() @ q[:3, :3]
    elif n[:-2] in ('upperarm', 'lowerarm', 'hand'):  # back to the direction they were modelled in, a little further out
        q[:3, :3] = turn(q[:3, 0], rest[i][:3, 0] + vec(.07 if n[-1] == 'L' else -.07, 0, .06 if n[:-2] == 'lowerarm' else 0)) @ q[:3, :3]
    world.append(q)
m.repose(world)
m.fuse(.005 if HIGH else .006, 90000 if HIGH else 36000)

# flat soles: whatever dips under the floor is pressed up, so toe plates and foot cables rest on it
for S in {id(x): x for x in m.shapes().values()}.values():
    V = np.array(S.V)
    if V[:, 1].min() < 0:
        low = V[:, 1].min()
        k = V[:, 1] < .06
        V[k, 1] = .002 + (V[k, 1] - low) * (.06 - .002) / (.06 - low)
        S.V = list(V)


# ================================================================ idle
def move(p):
    wave = lambda n=1, off=0.0: np.sin(n * p - off)
    look = 13 * np.tanh(2.2 * wave(1, .5)) / np.tanh(2.2)  # looks to one side, holds, looks to the other
    out = {'pelvis': (.4 * wave(2, .3), .8 * wave(1, .2), .8 * wave(1)), 'spine_01': (.6 * wave(2), .5 * wave(1, .3), -.5 * wave(1)), 'spine_02': (.8 * wave(2, .1), .7 * wave(1, .4), -.5 * wave(1)),
           'chest': (-1.7 * wave(2, .3), .6 * wave(1, .5), 0), 'neck': (1.0 * wave(2, .6), look * .4, 0), 'head': (1.4 * wave(1, 1.6), look * .6, 1.2 * wave(1, .9))}
    for s, S in SIDES:
        out['clavicle_' + S] = (0, 0, 1.6 * s * wave(2, .45))
        out['upperarm_' + S] = (1.4 * wave(1, .9 + .5 * s), 0, .9 * s * wave(2, .8))
        out['lowerarm_' + S] = (-1.8 - 1.8 * wave(1, 1.4 + .5 * s), 0, 0)
        out['hand_' + S] = (1.5 * wave(1, 1.9 + .5 * s), 0, 0)
        for k, f in enumerate(FINGERS):
            for i in (1, 2, 3):
                out['%s_%02d_%s' % (f, i, S)] = (0, 0, -s * (2.5 + 2.5 * wave(2, 1.2 + .4 * k + .3 * s)))
    return out


def shift(p):
    return vec(.018 * np.sin(p), .008 * np.sin(2 * p) - .012, .006 * np.sin(p - .9))


if __name__ == '__main__':
    clip = bake(m, move, shift, [('thigh_' + S, 'calf_' + S, 'foot_' + S) for _, S in SIDES])
    m.export(os.path.join(HERE, '..', 'export', 'SK_Auroch_High.fbx' if HIGH else 'SK_Auroch.fbx'), [clip])
