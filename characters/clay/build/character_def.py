"""
Shared, numpy-only definition of the clay character:
skeleton (rest pose), the signed-distance-field sculpt, and skin weights.

Frame: Y up, +Z forward (three.js convention), metres. Feet on y = 0.
Used by make_clay_mesh.py (marching cubes) and build_character.py (Blender).
"""
import numpy as np

# ------------------------------------------------------------------ skeleton
ARM_UP, ARM_LO, LEG_UP, LEG_LO = 0.30, 0.28, 0.34, 0.34
HIPS_Y = 0.85
ARM_SPLAY = 0.55  # rest A-pose; clear of the body so it doesn't fuse along the side
ARM_REST_DROP = 0.22  # animations lower the arms by this much from the rest splay

BONES = [  # name, parent, local position, rest euler (three.js XYZ), tail (local)
    ('root', None, (0, 0, 0), (0, 0, 0), (0, 0.3, 0)),
    ('hips', 'root', (0, HIPS_Y, 0), (0, 0, 0), (0, 0.25, 0)),
    ('spine', 'hips', (0, 0.25, 0), (0, 0, 0), (0, 0.30, 0)),
    ('chest', 'spine', (0, 0.30, 0), (0, 0, 0), (0, 0.25, 0)),
    ('head', 'chest', (0, 0.25, 0), (0, 0, 0), (0, 0.40, 0)),
]
for _s, _sx in (('L', 1), ('R', -1)):
    BONES += [
        (f'upperArm_{_s}', 'chest', (0.255 * _sx, 0.09, 0), (0, 0, ARM_SPLAY * _sx), (0, -ARM_UP, 0)),
        (f'foreArm_{_s}', f'upperArm_{_s}', (0, -ARM_UP, 0), (0, 0, 0), (0, -ARM_LO, 0)),
        (f'hand_{_s}', f'foreArm_{_s}', (0, -ARM_LO, 0), (0, 0, 0), (0, -0.12, 0)),
        (f'thigh_{_s}', 'hips', (0.14 * _sx, -0.08, 0), (0, 0, 0), (0, -LEG_UP, 0)),
        (f'shin_{_s}', f'thigh_{_s}', (0, -LEG_UP, 0), (0, 0, 0), (0, -LEG_LO, 0)),
        (f'foot_{_s}', f'shin_{_s}', (0, -LEG_LO, 0), (0, 0, 0), (0, -0.06, 0.16)),
        (f'lid_{_s}', 'head', (0.1 * _sx, 0.15, 0.2), (-1.25, 0.2 * _sx, 0), (0, 0, 0.12)),
    ]
# Eyes: embedded in sockets carved into the head (head-bone local coordinates)
EYE_R = 0.085
EYE_POS = lambda sx: (0.1 * sx, 0.15, 0.2)
EYE_EULER = lambda sx: (-0.08, 0.2 * sx, 0.0)   # eye axis = this rotation applied to +Z
PUPIL_EULER = lambda sx: (-0.16, 0.22 * sx, 0.0)  # gaze slightly up, like the reference
SOCKET_GAP = -0.022  # socket is a dish well *behind* the eyeball surface; clay rolls in and meets the eye cleanly
LID_OPEN_X = -1.25   # lid tucked up and back inside the clay
LID_CLOSED_X = 1.5   # lid swept down over the eye

# face rig: jaw opens the mouth groove, corners pucker / smile (head-bone local)
BONES += [
    ('jaw', 'head', (0, 0.0, 0.12), (0, 0, 0), (0, 0, 0.15)),
    ('mouthCorner_L', 'head', (0.1, 0.007, 0.25), (0, 0, 0), (0, 0, 0.04)),
    ('mouthCorner_R', 'head', (-0.1, 0.007, 0.25), (0, 0, 0), (0, 0, 0.04)),
]

NAMES = [b[0] for b in BONES]
REST = {b[0]: b[3] for b in BONES}


def rot(axis, a):
    c, s = np.cos(a), np.sin(a)
    if axis == 'x': return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == 'y': return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def euler3(x, y, z):
    return rot('x', x) @ rot('y', y) @ rot('z', z)


def frames(rots=REST, hips_y=HIPS_Y):
    F, P = {}, {}
    for name, parent, pos, _, _ in BONES:
        pos = np.array((0, hips_y, 0.0)) if name == 'hips' else np.array(pos, float)
        R = euler3(*rots[name])
        if parent:
            F[name] = F[parent] @ R
            P[name] = P[parent] + F[parent] @ pos
        else:
            F[name], P[name] = R, pos
    return F, P


F0, P0 = frames()

# ------------------------------------------------------------------ SDF primitives
PROFILE = [(0.0, 0.60), (0.18, 0.625), (0.29, 0.70), (0.32, 0.84), (0.315, 1.02), (0.295, 1.28),
           (0.27, 1.50), (0.285, 1.70), (0.27, 1.86), (0.20, 1.97), (0.10, 2.025), (0.0, 2.04)]


def _catmull(pts, samples=40):
    pts = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = (np.array(pts[j], float) for j in (i - 1, i, i + 1, i + 2))
        for j in range(samples):
            t = j / samples
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(np.array(pts[-2], float))
    out = np.array(out)
    out[0, 0] = out[-1, 0] = 0
    out[:, 0] = np.maximum(out[:, 0], 0)
    return out


_PROF = _catmull(PROFILE)


def _seg_dist2d(q, a, b):
    ab = b - a
    t = np.clip(((q - a) @ ab) / (ab @ ab + 1e-12), 0, 1)
    d = q - (a + t[:, None] * ab)
    return np.sqrt((d * d).sum(1))


def sd_body(p):
    r = np.sqrt(p[:, 0] ** 2 + p[:, 2] ** 2)
    q = np.stack([r, p[:, 1]], 1)
    d = np.full(len(p), np.inf)
    for a, b in zip(_PROF[:-1], _PROF[1:]):
        d = np.minimum(d, _seg_dist2d(q, a, b))
    # inside test: r < R(y) within the profile's y-range
    ys, rs = _PROF[:, 1], _PROF[:, 0]
    R = np.interp(p[:, 1], ys, rs, left=-1, right=-1)
    inside = r < R
    return np.where(inside, -d, d)


def sd_capsule(p, a, b, ra, rb):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ab = b - a
    t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
    d = p - (a + t[:, None] * ab)
    return np.sqrt((d * d).sum(1)) - (ra + (rb - ra) * t), t


def sd_ellipsoid(p, c, radii, R=np.eye(3)):
    q = (p - c) @ R  # into ellipsoid local frame (R columns = local axes)
    q = q / np.asarray(radii)
    k0 = np.sqrt((q * q).sum(1))
    k1 = np.sqrt(((q / np.asarray(radii)) ** 2).sum(1))
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


def sd_torus(p, c, axis, R, r):
    q = p - c
    h = q @ axis
    radial = np.sqrt(np.maximum((q * q).sum(1) - h * h, 0))
    return np.sqrt((radial - R) ** 2 + h * h) - r


def sd_sphere(p, c, r):
    return np.sqrt(((p - c) ** 2).sum(1)) - r


def smax(a, b, k):
    return -smin(-a, -b, k)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def _part_world(bone, pos, rot_e=(0, 0, 0)):
    return P0[bone] + F0[bone] @ np.array(pos, float), F0[bone] @ euler3(*rot_e)


def eye_frame(sx):
    c, R = _part_world('head', EYE_POS(sx), EYE_EULER(sx))
    return c, R @ np.array((0, 0, 1.0))


def _head_surface_z(x, y):
    r = np.interp(y, _PROF[:, 1], _PROF[:, 0])
    return np.sqrt(np.maximum(r * r - x * x, 0))


# simple smile: a shallow groove made of three short capsules along an arc
MOUTH_Y, MOUTH_W, MOUTH_CURVE, MOUTH_R = 1.635, 0.1, 0.022, 0.011
_mx = np.linspace(-MOUTH_W, MOUTH_W, 8)
_my = MOUTH_Y + MOUTH_CURVE * (_mx / MOUTH_W) ** 2
MOUTH_PTS = np.stack([_mx, _my, _head_surface_z(_mx, _my) - 0.003], 1)


def sd_mouth(p):
    d = np.full(len(p), np.inf)
    for a, b in zip(MOUTH_PTS[:-1], MOUTH_PTS[1:]):
        d = np.minimum(d, sd_capsule(p, a, b, MOUTH_R, MOUTH_R)[0])
    return d


def primitives(p):
    """Returns list of (name, distance array, {bone: weight array})."""
    out = []
    # body
    db = sd_body(p)
    chain = [('hips', 0.85), ('spine', 1.10), ('chest', 1.40), ('head', 1.65)]
    y = p[:, 1]
    bw = {n: np.zeros(len(p)) for n, _ in chain}
    bw['hips'][y <= chain[0][1]] = 1
    bw['head'][y > chain[-1][1]] = 1
    for (n0, h0), (n1, h1) in zip(chain, chain[1:]):
        m = (y > h0) & (y <= h1)
        t = np.clip((y[m] - h0) / (h1 - h0), 0, 1)
        t = t * t * (3 - 2 * t)
        bw[n0][m] += 1 - t
        bw[n1][m] += t
    out.append(('body', db, bw))
    for s, sx in (('L', 1), ('R', -1)):
        # arm: capsule shoulder -> wrist, hand + thumb ellipsoids
        a, b = P0[f'upperArm_{s}'], P0[f'hand_{s}']
        da, t = sd_capsule(p, a, b, 0.052, 0.045)
        l = t * (ARM_UP + ARM_LO)
        w = np.clip((l - (ARM_UP - 0.08)) / 0.16, 0, 1); w = w * w * (3 - 2 * w)
        hc, hR = _part_world(f'hand_{s}', (0, -0.035, 0))
        dh = sd_ellipsoid(p, hc, (0.068, 0.085, 0.052), hR)
        tc, tR = _part_world(f'hand_{s}', (-0.045 * sx, 0.0, 0.03), (0, 0, 0.6 * sx))
        dh = smin(dh, sd_ellipsoid(p, tc, (0.027, 0.042, 0.027), tR), 0.015)
        out.append((f'arm_{s}', da, {f'upperArm_{s}': 1 - w, f'foreArm_{s}': w}))
        out.append((f'hand_{s}', dh, {f'hand_{s}': np.ones(len(p))}))
        # leg: capsule hip -> ankle, foot ellipsoid
        a, b = P0[f'thigh_{s}'] + np.array((0, 0.1, 0)), P0[f'foot_{s}']
        dl, t = sd_capsule(p, a, b, 0.068, 0.06)
        l = t * (LEG_UP + LEG_LO + 0.1) - 0.1
        w = np.clip((l - (LEG_UP - 0.08)) / 0.16, 0, 1); w = w * w * (3 - 2 * w)
        fc, fR = _part_world(f'foot_{s}', (0, -0.035, 0.055))
        df = sd_ellipsoid(p, fc, (0.088, 0.055, 0.158), fR)
        out.append((f'leg_{s}', dl, {f'thigh_{s}': 1 - w, f'shin_{s}': w}))
        out.append((f'foot_{s}', df, {f'foot_{s}': np.ones(len(p))}))
    # raised clay rims around the eye sockets
    for s, sx in (('L', 1), ('R', -1)):
        c, a = eye_frame(sx)
        out.append((f'rim_{s}', sd_torus(p, c + a * 0.012, a, 0.086, 0.011), {'head': np.ones(len(p))}))
    return out


BLEND = {'arm': 0.06, 'hand': 0.035, 'leg': 0.07, 'foot': 0.045, 'rim': 0.03, 'socket': 0.014, 'mouth': 0.008, 'crease': 0.005}


def clay_sdf(p, with_crease=True):
    prims = {name: d for name, d, _ in primitives(p)}
    d = prims['body']
    for s in ('L', 'R'):
        arm = smin(prims[f'arm_{s}'], prims[f'hand_{s}'], BLEND['hand'])
        leg = smin(prims[f'leg_{s}'], prims[f'foot_{s}'], BLEND['foot'])
        d = smin(d, arm, BLEND['arm'])
        d = smin(d, leg, BLEND['leg'])
    for s, sx in (('L', 1), ('R', -1)):
        c, _ = eye_frame(sx)
        d = smin(d, prims[f'rim_{s}'], BLEND['rim'])
        d = smax(d, -sd_sphere(p, c, EYE_R + SOCKET_GAP), BLEND['socket'])
    d = smax(d, -sd_mouth(p), BLEND['mouth'])
    if with_crease:
        # small crease where clay meets each eyeball, so they meet at a steep angle (no grazing seam)
        for s, sx in (('L', 1), ('R', -1)):
            d = smax(d, -(_dist_to_loop(p, eye_crease(sx)) - CREASE_R), BLEND['crease'])
    return d


CREASE_R = 0.007
_CREASE_CACHE = {}


def _dist_to_loop(p, loop):
    d = np.full(len(p), np.inf)
    for a, b in zip(loop, np.roll(loop, -1, 0)):
        d = np.minimum(d, sd_capsule(p, a, b, 0, 0)[0])
    return d


def eye_crease(sx, n=40):
    """Closed loop on the eyeball surface where the (uncreased) clay meets it."""
    if sx in _CREASE_CACHE: return _CREASE_CACHE[sx]
    c, a = eye_frame(sx)
    u = np.cross(a, (0, 1, 0)); u /= np.linalg.norm(u); v = np.cross(a, u)
    pts = []
    for phi in np.linspace(0, 2 * np.pi, n, endpoint=False):
        side = np.cos(phi) * u + np.sin(phi) * v
        lo, hi = 0.0, np.pi / 2  # angle from axis: lo is outside the clay, hi inside
        for _ in range(30):
            mid = 0.5 * (lo + hi)
            q = c + EYE_R * (np.cos(mid) * a + np.sin(mid) * side)
            if clay_sdf(q[None], with_crease=False)[0] > 0: lo = mid
            else: hi = mid
        pts.append(c + EYE_R * (np.cos(lo) * a + np.sin(lo) * side))
    _CREASE_CACHE[sx] = np.array(pts)
    return _CREASE_CACHE[sx]


def skin_weights(p, softness=0.014, max_influences=4):
    """Per-vertex bone weights: each primitive's influence falls off with its distance."""
    prims = primitives(p)
    D = np.stack([d for _, d, _ in prims], 1)
    infl = np.exp(-(D - D.min(1, keepdims=True)) / softness)
    infl[infl < 0.01] = 0
    infl /= infl.sum(1, keepdims=True)
    W = {}
    for i, (_, _, bw) in enumerate(prims):
        for bone, w in bw.items():
            W[bone] = W.get(bone, 0) + infl[:, i] * w
    # face: region under the mouth groove follows the jaw, mouth corners follow corner bones
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    front = np.clip((z - 0.12) / 0.06, 0, 1)
    line = MOUTH_Y + MOUTH_CURVE * np.clip(x / MOUTH_W, -1.3, 1.3) ** 2
    below = np.clip((line - y + 0.004) / 0.01, 0, 1)
    ell = np.sqrt((x / 0.14) ** 2 + ((y - (MOUTH_Y - 0.03)) / 0.075) ** 2)
    w_jaw = below * (1 - np.clip((ell - 0.55) / 0.45, 0, 1)) * front
    corner_w = {}
    for side, pt in (('L', MOUTH_PTS[-1]), ('R', MOUTH_PTS[0])):
        dist = np.sqrt(((p - pt) ** 2).sum(1))
        corner_w[side] = (1 - np.clip((dist - 0.012) / 0.04, 0, 1)) * front
    face = w_jaw + corner_w['L'] + corner_w['R']
    scale = np.where(face > 1, 1 / np.maximum(face, 1e-9), 1)
    w_jaw, cL, cR = w_jaw * scale, corner_w['L'] * scale, corner_w['R'] * scale
    face = w_jaw + cL + cR
    for k in W: W[k] = W[k] * (1 - face)
    W['jaw'], W['mouthCorner_L'], W['mouthCorner_R'] = w_jaw, cL, cR
    names = list(W)
    M = np.stack([W[n] for n in names], 1)
    # keep the strongest influences, renormalise
    order = np.argsort(-M, 1)
    keep = np.zeros_like(M, bool)
    np.put_along_axis(keep, order[:, :max_influences], True, 1)
    M = np.where(keep & (M > 0.005), M, 0)
    M /= M.sum(1, keepdims=True)
    return names, M


def mouth_darkness(p):
    """0..1 darkness for the inside of the mouth groove (painted as vertex colour)."""
    d = np.full(len(p), np.inf)
    for a, b in zip(MOUTH_PTS[:-1], MOUTH_PTS[1:]):
        d = np.minimum(d, sd_capsule(p, a, b, 0, 0)[0])
    t = np.clip((d - (MOUTH_R + 0.003)) / 0.006, 0, 1)
    return (1 - t * t * (3 - 2 * t)) * (p[:, 2] > 0.15)
