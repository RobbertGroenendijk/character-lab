"""The machinery under Rampart's plates: a dark body, cables, pistons, joint discs, neck, hands and feet."""
import numpy as np
from hard import norm, vec, unit

TWO = 2 * np.pi


def blend(stops, soft=.035):
    """A function from height to bone weights. stops: (height where it starts, bone), from low to high."""
    def at(t):
        w = {}
        for k, (a, b) in enumerate(stops):
            up = 1 if k == 0 else np.clip((t - a) / (2 * soft) + .5, 0, 1)
            down = 1 if k == len(stops) - 1 else 1 - np.clip((t - stops[k + 1][0]) / (2 * soft) + .5, 0, 1)
            if up * down > .01:
                w[b] = up * down
        s = sum(w.values())
        return [(b, x / s) for b, x in w.items()]
    return at


def build(g):
    C, L, rng, m = g['C'], g['L'], np.random.default_rng(8), g['m']
    torso, yoke, pad, arm, hand, hip, leg, foot, toes, head, ears = (g[k] for k in 'torso yoke pad arm hand hip leg foot toes head ears'.split())
    SH, EL, WR, HA, HIP, KN, AN, BA, TO = (g[k] for k in 'SH EL WR HA HIP KN AN BA TO'.split())
    spine = blend([(0, 'pelvis'), (1.80, 'spine_01'), (1.98, 'spine_02'), (2.16, 'chest')])
    limb = blend([(0, 'hand_L'), (1.60, 'lowerarm_L'), (2.0, 'upperarm_L')])
    shank = blend([(0, 'foot_L'), (.26, 'calf_L'), (1.0, 'thigh_L')])
    fixed = lambda b: (lambda t: [(b, 1.0)])

    def core(part, chart, t0, t1, grow, w, rows, sides=20, mat='black'):
        a = np.arange(sides) * TWO / sides
        T, up = [], []
        for t, q in zip(np.linspace(t0, t1, rows * 2), np.linspace(t0, t1, rows * 2)[1:]):  # ribbed, like stacked frames
            T += [t, t + (q - t) * .62]; up += [grow, grow]
            T += [t + (q - t) * .66, t + (q - t) * .96]; up += [grow - .008, grow - .008]
        T, up = T[:-2], up[:-2]
        rings = [chart.at(a, np.full(sides, t), g_) for t, g_ in zip(T, up)]
        part.loft(rings, mat, [w(t) for t in T for _ in range(sides)], smooth=.8)

    core(C, torso, 1.40, 2.56, -.040, spine, 16, 28)
    core(L, arm, 1.60, 2.36, -.034, limb, 12, 16)
    core(L, leg, .24, 1.68, -.040, shank, 18, 18)
    core(L, foot, -.20, .27, -.030, fixed('foot_L'), 7, 14)
    core(L, hand, 1.43, 1.60, -.008, fixed('hand_L'), 4, 12, 'dark')
    core(L, pad, 2.47, 2.73, -.026, fixed('clavicle_L'), 7, 18)
    core(L, yoke, .10, .42, -.022, fixed('clavicle_L'), 5, 18)
    core(C, head, 2.52, 2.88, -.012, fixed('head'), 8, 20)

    def strands(part, chart, angles, t0, t1, grow, w, r=(.007, .013), n=12, mats=('steel', 'dark', 'chrome', 'orange', 'dark', 'steel', 'steel', 'dark', 'orange'), sway=.06, clamps=3, sides=8):
        """Cables and rods that follow the body from t0 to t1, with clamps and small blocks on them."""
        for a in angles:
            rad = rng.uniform(*r)
            T = np.linspace(t0 + rng.uniform(0, .03), t1 - rng.uniform(0, .03), n)
            an = np.radians(a) + sway * np.sin(T * rng.uniform(6, 14) + rng.uniform(0, 6))
            up = grow + rng.uniform(-.004, .007)
            P = chart.at(an, T, up)
            mat = rng.choice(mats)
            part.tube(P, rad, mat, 'x', sides)
            part.W[-n * sides:] = [w(t) for t in T for _ in range(sides)]
            for _ in range(rng.poisson(clamps)):
                k = int(rng.integers(1, n - 1))
                d = norm(P[k + 1] - P[k - 1])
                out = norm(P[k] - g['Maker'].centre(chart, T[k]))
                b = max(w(T[k]), key=lambda q: q[1])[0]
                kind = rng.random()
                if kind < .45:
                    l = rng.uniform(.016, .035)
                    part.lathe(P[k], d, [(0, rad, 'dark'), (0, rad * 1.5, 'steel'), (l, rad * 1.5, 'steel'), (l, rad, 'dark')], b, 8)
                elif kind < .8:
                    part.block(P[k] + out * rad * .4, d, out, (rng.uniform(.022, .045), rad * 1.5, rad * 2.6), rng.choice(['steel', 'dark', 'chrome', 'dark']), b)
                else:
                    part.block(P[k] + out * rad * .4, d, out, (.020, rad * 1.7, rad * 2.2), 'orange', b)

    # torso: muscles of cable between the plates
    for a0, a1 in ((14, 66), (84, 166)):
        strands(L, torso, np.arange(a0, a1, 7.5), 1.74, 2.12, -.018, spine, n=13)
        strands(L, torso, np.arange(a0 + 3, a1, 8), 2.10, 2.47, -.016, spine, n=10)
    strands(L, torso, np.arange(66, 84, 6), 1.72, 2.30, -.010, spine, (.010, .015), n=13)
    strands(C, torso, (-6, 6, 174, 186), 1.50, 2.45, -.010, spine, n=16, clamps=4)
    strands(L, torso, np.arange(100, 172, 12), 1.44, 1.80, -.012, fixed('pelvis'), n=8)
    # heavy cylinders: beside the belly, under the chest and across the ribs
    for a, b, r, bn in (((.262, 2.02, .150), (.200, 1.74, .150), .017, ('spine_02', 'pelvis')), ((.292, 1.99, .085), (.250, 1.76, .100), .019, ('spine_02', 'pelvis')), ((.296, 2.00, -.05), (.250, 1.78, -.06), .019, ('spine_02', 'pelvis')),
                        ((.215, 2.03, -.165), (.17, 1.80, -.165), .017, ('spine_02', 'pelvis')), ((.392, 2.292, .125), (.268, 2.268, .245), .014, 'chest'), ((.402, 2.262, .110), (.285, 2.238, .235), .012, 'chest'),
                        ((.385, 2.235, .135), (.262, 2.200, .238), .013, 'chest'), ((.36, 2.47, .13), (.20, 2.545, .16), .014, 'chest')):
        L.piston(vec(*a), vec(*b), r, bn, rng.choice(['steel', 'chrome']), 'orange')
    # shoulder ring and disc
    for z, ax in ((.115, 1), (-.150, -1)):
        L.disc(SH + vec(.002, 0, z), (.12, 0, ax), .078, 'clavicle_L', .05, sides=26)
    L.lathe(SH + vec(-.155, .0, 0), (1, 0, 0), [(0, .10, 'dark'), (0, .155, 'steel'), (.03, .165, 'dark'), (.03, .150, 'black'), (.045, .150, 'steel'), (.045, .160, 'steel'), (.065, .155, 'dark'), (.065, .10, 'dark')], 'clavicle_L', 28)
    for k in range(9):
        t = k * TWO / 9 + .2
        d = vec(0, np.cos(t), np.sin(t))
        L.cable(vec(.385, 2.35, -.01) + d * .115, SH + vec(.03, -.03, 0) + d * .085, .014, ('dark', 'steel', 'orange')[k % 3], ('chest', 'clavicle_L'), d * .02, 6)

    for k in range(14):
        t = k * TWO / 14
        a = pad.at(t, 2.50, -.034)
        L.cable(a, SH + vec(.075 + .035 * np.sin(t), -.03, .085 * np.cos(t)), .013, ('dark', 'steel', 'black', 'orange', 'dark')[k % 5], ('clavicle_L', 'upperarm_L'), vec(np.sin(t), 0, np.cos(t)) * .018, 7)
    L.lathe(SH + vec(.02, .05, 0), (.35, -1, 0), [(0, 0, 'dark'), (0, .11, 'dark'), (.05, .125, 'steel'), (.10, .118, 'dark'), (.10, .10, 'steel'), (.16, .105, 'dark'), (.20, .09, 'dark')], 'upperarm_L', 24)
    for z in (.12, -.17):
        for x in (.06, .12, .17):
            L.piston(vec(SH[0] + x, 2.52, z * .9), vec(SH[0] + x * .8 + .02, 2.27, z * .75), .014, ('clavicle_L', 'upperarm_L'), 'steel')

    for k, t in enumerate(np.linspace(2.50, 2.70, 8)):  # ribs inside the pad, towards the neck
        A = np.radians(np.linspace(-150, -30, 9))
        L.tube(pad.at(A, np.full(9, t), -.020), .012, ('dark', 'steel', 'dark', 'chrome')[k % 4], 'clavicle_L', 7)
    for a in (-128, -104, -78, -52):
        L.tube(pad.at(np.full(6, np.radians(a)), np.linspace(2.46, 2.70, 6), -.010), .009, 'orange' if a == -78 else 'steel', 'clavicle_L', 7)

    # neck
    for k in range(12):
        t = np.radians(k * 30 + 15)
        a = vec(.092 * np.sin(t), 2.43, -.015 + .085 * np.cos(t))
        b = vec(.060 * np.sin(t), 2.66, .075 + .062 * np.cos(t))
        C.cable(a, b, .0135 if k % 2 else .017, ('dark', 'steel', 'dark', 'orange')[k % 4], ('chest', 'head'), vec(np.sin(t), 0, np.cos(t)) * .012, 9)
    C.bellows([vec(0, 2.42, -.01), vec(0, 2.54, .025), vec(0, 2.69, .08)], .066, ('chest', 'head'), 'black', 9, 16)
    for s in (1, -1):
        C.piston(vec(.115 * s, 2.44, .07), vec(.058 * s, 2.635, .150), .012, ('chest', 'head'), 'chrome')
        C.piston(vec(.135 * s, 2.44, .01), vec(.080 * s, 2.66, .085), .013, ('chest', 'head'), 'steel')
        C.piston(vec(.10 * s, 2.46, -.10), vec(.062 * s, 2.67, -.01), .013, ('chest', 'head'), 'steel')
    # head: eyes, jaw discs, vents
    for s in (1, -1):
        P = head.at(np.radians([9, 20, 32, 43]) * s, np.array([2.668, 2.676, 2.688, 2.697]), .010)
        Q = head.at(np.radians([9, 20, 32, 43]) * s, np.array([2.684, 2.694, 2.704, 2.706]), .010)
        F = [[i, i + 1, 5 + i, 4 + i] for i in range(3)]
        C.add(np.vstack([P, Q]), F if s > 0 else [f[::-1] for f in F], None, 'glow', 'head')
        C.disc(head.at(np.radians(68) * s, 2.60, -.004), vec(s, 0, .35), .036, 'head', .024, sides=18)
        C.disc(head.at(np.radians(92) * s, 2.755, .0), vec(s, .15, -.1), .034, 'head', .022, 'steel', 18)
        for k in range(4):
            a = head.at(np.radians(48 + 7 * k) * s, 2.555 - .004 * k, -.002)
            b = head.at(np.radians(66 + 8 * k) * s, 2.690, .002)
            C.cable(a, b, .0055, ('steel', 'orange', 'dark', 'steel')[k], 'head', vec(s, 0, .5) * .006, 5, 6)
        for k in range(5):
            y = 2.725 + .021 * k
            C.block(head.at(np.radians(106 + 4 * k) * s, y, -.006), (0, 0, 1), (s, 0, 0), (.06, .016, .010), 'steel' if k % 2 else 'dark', 'head')
        for a, y in ((60, 2.825), (76, 2.83), (118, 2.81), (140, 2.70), (150, 2.65), (128, 2.63)):
            C.block(head.at(np.radians(a) * s, y, -.008), (0, 1, 0), head.at(np.radians(a) * s, y, 1) - head.at(np.radians(a) * s, y), (.032, .020, .024), rng.choice(['steel', 'dark', 'chrome']), 'head')

    # arm
    strands(L, arm, np.arange(0, 360, 24), 2.02, 2.33, -.012, limb, n=9)
    strands(L, arm, np.arange(8, 368, 26), 1.90, 2.12, -.006, limb, (.009, .014), n=9)
    strands(L, arm, np.arange(0, 360, 20), 1.62, 1.93, -.012, limb, n=9)
    L.bellows([arm.at(0, t, -.018) for t in (2.10, 2.04, 1.98, 1.92)], .026, ('upperarm_L', 'lowerarm_L'), 'steel', 9, 12)
    for a in (-24, 24):
        L.piston(arm.at(np.radians(a), 2.11, -.006), arm.at(np.radians(a), 1.89, -.002), .016, ('upperarm_L', 'lowerarm_L'), 'chrome')
    for x, ax, r in ((.092, 1, .070), (-.088, -1, .062)):
        L.disc(EL + vec(x * .75, -.01, 0), (ax, .25 * ax, 0), r, 'lowerarm_L', .048, sides=24)
    L.lathe(EL + vec(-.07, -.01, 0), (1, .2, 0), [(0, 0, 'dark'), (0, .068, 'steel'), (.14, .068, 'steel'), (.14, 0, 'dark')], 'lowerarm_L', 20)
    for a, y in ((-14, 1.762), (2, 1.768), (-30, 1.75)):  # open cylinders above the wrist
        L.piston(arm.at(np.radians(a), y, .004), arm.at(np.radians(a), 1.632, .010), .0165, 'lowerarm_L', ('chrome', 'steel', 'chrome')[a % 3], 'orange')
    d = norm(HA - WR)
    ax = norm(vec(.765, 1.60, .06) - vec(.735, 1.72, .02))
    L.lathe(WR + vec(-.002, .040, -.012), ax, [(0, .070, 'dark'), (0, .098, 'steel'), (.006, .104, 'chrome'), (.030, .101, 'steel'), (.034, .094, 'orange'), (.040, .094, 'orange'), (.040, .098, 'steel'), (.052, .092, 'dark'), (.052, .06, 'dark')], 'lowerarm_L', 30)
    for k in range(9):
        t = np.radians(k * 40)
        q = vec(np.sin(t) * .052, 0, np.cos(t) * .060)
        L.cable(vec(.762, 1.605, .058) + q, vec(.777, 1.535, .08) + q * .8, .012, ('dark', 'steel', 'dark', 'orange')[k % 4], ('lowerarm_L', 'hand_L'), q * .1, 5)

    # hand: a palm with knuckles, and fingers of three machined links
    def link(a, b, up, w, h, bone, tip=False):
        """One finger link: a tapered, chamfered body with a cylinder in the joint."""
        d = b - a
        l = np.linalg.norm(d)
        x = d / l
        u = norm(up - x * np.dot(up, x))
        z = np.cross(x, u)
        def ring(t, k, ky=1.0):
            e = .32
            o = [(1, 1 - 2 * e), (1 - 2 * e, 1), (2 * e - 1, 1), (-1, 1 - 2 * e), (-1, 2 * e - 1), (2 * e - 1, -1), (1 - 2 * e, -1), (1, 2 * e - 1)]
            return np.array([a + x * l * t + z * w * k * p + u * h * k * ky * q for p, q in o])
        T = [(.14, .72), (.18, 1.0), (.50, 1.04), (.54, .90), (.80, .88), (.86, .66)] if not tip else [(.14, .72), (.18, 1.0), (.55, .95), (.60, .82), (.88, .60), (1.0, .28)]
        L.loft([ring(*q) for q in T], ['chrome' if (f // 8) in (1,) else 'steel' if (f // 8) in (3, 4) else 'dark' for f in range(40)] + ['dark'] * 2, bone, smooth=.9)
        L.lathe(a - z * w * 1.02, z, [(0, 0, 'steel'), (0, h * .55, 'black'), (.0015, h * .55, 'black'), (.0015, h * .98, 'chrome'), (w * 2.04 - .0015, h * .98, 'chrome'), (w * 2.04 - .0015, h * .55, 'black'), (w * 2.04, h * .55, 'steel'), (w * 2.04, 0, 'steel')], bone, 14)
        L.block(a + x * l * .34 + u * h * .92, x, u, (l * .30, .0045, w * 1.15), 'steel' if not tip else 'dark', bone)

    out = vec(1, .1, 0)
    for f in g['FING']:
        p = g['finger'](f)
        r = .0195 if f != 'pinky' else .0170
        for i in range(3):
            link(p[i], p[i + 1], out, r * (1 - .07 * i), r * (1.02 - .08 * i), '%s_%02d_L' % (f, i + 1), i == 2)
        L.piston(vec(.795, 1.515, p[0][2] * .8 + .02), p[0] + vec(.010, .010, 0), .009, 'hand_L', 'steel')
        L.cable(vec(.765, 1.53, p[0][2] * .8 + .02), p[0] + vec(-.012, .006, 0), .008, 'dark', 'hand_L', (-.006, 0, 0), 5)
    T = g['THUMB']
    link(T[0], T[1], vec(0, .3, 1), .0210, .0210, 'thumb_01_L')
    link(T[1], T[2], vec(0, .3, 1), .0195, .0185, 'thumb_02_L', True)
    L.block(vec(.752, 1.50, .10), (0, 1, 0), (-1, 0, 0), (.10, .016, .10), 'dark', 'hand_L')
    L.piston(vec(.758, 1.565, .10), T[0], .012, 'hand_L', 'steel')

    # hip
    a = vec(.300, 1.790, .098)
    L.disc(a, (.35, .1, 1), .078, 'pelvis', .06, sides=26)
    L.disc(vec(.330, 1.66, .100), (.75, 0, .75), .080, 'thigh_L', .055, sides=26)
    L.disc(vec(.142, 1.545, .060), (-.55, 0, 1), .062, 'thigh_L', .05, sides=22)
    L.lathe(HIP + vec(-.10, .03, 0), (1, 0, 0), [(0, .07, 'dark'), (0, .105, 'steel'), (.17, .125, 'dark'), (.17, .05, 'dark')], 'pelvis', 22)
    L.block(vec(.232, 1.735, .150), (1, -.45, 0), (.1, .2, 1), (.18, .035, .050), 'dark', 'pelvis')
    strands(L, leg, np.arange(-60, 80, 13), 1.40, 1.68, -.010, lambda t: [('thigh_L', 1.0)] if t < 1.60 else [('thigh_L', .6), ('pelvis', .4)], n=8)
    for x, y in ((-.036, 0), (.036, 0)):
        L.piston(leg.at(leg.angle((x, 1.665), 'f')[0], 1.665, .012), leg.at(leg.angle((x, 1.50), 'f')[0], 1.50, .012), .020, ('pelvis', 'thigh_L'), 'chrome')
    L.block(leg.at(0, 1.575, .012), (1, 0, 0), (0, 0, 1), (.062, .034, .050), 'chrome', 'thigh_L', .3)
    L.block(leg.at(0, 1.525, .016), (1, 0, 0), (0, 0, 1), (.070, .026, .030), 'steel', 'thigh_L', .3)
    for k in range(5):  # groin
        q = vec(.09, 1.60 - .03 * k, .11 - .05 * k)
        L.cable(q, vec(.175, 1.52 - .02 * k, .115 - .05 * k), .015, ('dark', 'steel', 'orange', 'dark', 'steel')[k], ('pelvis', 'thigh_L'), (0, -.03, .01), 8)
    L.piston(vec(.105, 1.60, -.10), vec(.215, 1.40, -.145), .020, ('pelvis', 'thigh_L'), 'steel')

    # leg
    strands(L, leg, np.arange(-170, 190, 17), 1.12, 1.44, -.010, shank, n=9)
    strands(L, leg, np.arange(-168, 190, 24), .90, 1.16, -.008, shank, (.010, .015), n=10)
    strands(L, leg, np.arange(-170, 190, 17), .60, .92, -.010, shank, n=9)
    strands(L, leg, np.arange(-170, 190, 24), .27, .62, -.008, shank, (.009, .014), n=10)
    for s, r in ((1, .078), (-1, .072)):
        q = leg.at(np.radians(90) * s, 1.0, .010)
        L.disc(q + vec(0, 0, -.012), (s, 0, 0), r, 'calf_L', .052, sides=28)
        q = leg.at(np.radians(90) * s, .255, .002)
        L.disc(q + vec(0, 0, 0), (s, 0, .12), .088, 'foot_L', .060, sides=30)
        q = leg.at(np.radians(108) * s, .395, .002)
        L.disc(q, (s, 0, -.2), .050, 'calf_L', .034, 'steel', 20)
        L.piston(leg.at(np.radians(118) * s, .62, .002), leg.at(np.radians(112) * s, .30, .004), .017, ('calf_L', 'foot_L'), 'steel')
        L.piston(leg.at(np.radians(128) * s, 1.16, .004), leg.at(np.radians(128) * s, .91, -.004), .019, ('thigh_L', 'calf_L'), 'chrome')
        L.piston(leg.at(np.radians(24) * s, .40, .0), leg.at(np.radians(22) * s, .245, .012), .014, ('calf_L', 'foot_L'), 'chrome')
        q = foot.at(np.radians(96) * s, .205, .004)
        L.disc(q, (s, 0, .15), .052, 'foot_L', .040, sides=24)
        L.disc(foot.at(np.radians(84) * s, .09, .002), (s, .2, 0), .028, 'foot_L', .030, 'steel', 16)
        for k in range(3):
            L.cable(leg.at(np.radians(70 + 14 * k) * s, .235, 0), foot.at(np.radians(70 + 10 * k) * s, .20, 0), .010, ('steel', 'orange', 'dark')[k], 'foot_L', (0, .015, 0), 6)
    L.lathe(KN + vec(-.10, .0, -.01), (1, 0, 0), [(0, 0, 'dark'), (0, .085, 'steel'), (.20, .085, 'steel'), (.20, 0, 'dark')], 'calf_L', 20)
    L.lathe(AN + vec(-.10, .01, 0), (1, 0, 0), [(0, 0, 'dark'), (0, .075, 'dark'), (.20, .075, 'dark'), (.20, 0, 'dark')], 'foot_L', 20)
    for k in range(4):  # ribbed boot above and below the knee
        for t, b in ((1.175 - .016 * k, 'thigh_L'), (.808 - .016 * k, 'calf_L')):
            A = np.radians(np.linspace(-62, 62, 11))
            L.tube(leg.at(A, np.full(11, t), .004), .0085, 'dark' if k % 2 else 'steel', b, 7)
    L.block(leg.at(0, .372, .006), (1, 0, 0), (0, 0, 1), (.075, .026, .052), 'dark', 'calf_L')
    L.block(leg.at(0, .372, .030), (1, 0, 0), (0, 0, 1), (.020, .012, .046), 'orange', 'calf_L')

    # sole and toes
    a = np.arange(18) * TWO / 18
    sole = lambda y, k: np.stack([.432 + .118 * k * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** .7 + (.03 * np.sin(a)), np.full(18, y), .02 + .245 * k * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** .8], 1)
    L.loft([sole(.004, .94), sole(.012, 1.0), sole(.040, 1.0), sole(.046, .95)], 'dark', 'foot_L')
    for k, c in enumerate(toes):
        a = np.arange(14) * TWO / 14
        T = np.linspace(.215, .45, 8)
        L.loft([c.at(a, np.full(14, t), -.004) for t in T], 'dark', 'toe_L', smooth=.6)
        q = c.at(np.radians(0), .222, -.012)
        L.lathe(q - vec(.034, .012, 0), (1, 0, 0), [(0, 0, 'steel'), (0, .030, 'chrome'), (.068, .030, 'chrome'), (.068, 0, 'steel')], 'toe_L', 16)
        L.cable(foot.at(np.radians(-24 + 24 * k), .15, 0), q + vec(0, .012, .02), .013, ('steel', 'orange', 'steel')[k], ('foot_L', 'toe_L'), (0, .012, 0), 6)

    # yoke: small machines around the neck opening
    for k, (a, t) in enumerate(((58, .20), (72, .19), (80, .235), (46, .14), (24, .115), (0, .112), (-24, .118), (-48, .15), (-58, .24), (-52, .32))):
        p = yoke.at(np.radians(a), t, -.010)
        L.block(p, (0, 1, .3), p - g['Maker'].centre(yoke, t), (rng.uniform(.035, .06), .030, rng.uniform(.03, .05)), ('steel', 'dark', 'chrome', 'dark')[k % 4], 'clavicle_L')
    strands(L, torso, np.arange(16, 84, 7), 2.42, 2.57, -.004, fixed('chest'), (.009, .014), n=6)
    strands(L, torso, np.arange(100, 170, 9), 2.42, 2.57, -.004, fixed('chest'), (.009, .014), n=6)
