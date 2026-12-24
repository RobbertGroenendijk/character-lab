"""Animation helpers for the mechanical characters: bake a looping pose function into a clip."""
import numpy as np
from scipy.spatial.transform import Rotation as Rot

from kit import norm


def turn(a, b):
    """The smallest rotation that takes direction a to direction b."""
    a, b = norm(a), norm(b)
    c = np.cross(a, b)
    s = np.linalg.norm(c)
    return np.eye(3) if s < 1e-9 else Rot.from_rotvec(c / s * np.arctan2(s, a.dot(b))).as_matrix()


def reach(start, target, l1, l2, pole):
    """Where the middle joint goes when two bones of length l1 and l2 run from start to target, bending towards pole."""
    line = target - start
    d = np.linalg.norm(line)
    assert d < l1 + l2, 'out of reach'
    x = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    pole = norm(pole - norm(line) * np.dot(pole, norm(line)))
    return start + norm(line) * x + pole * np.sqrt(l1 * l1 - x * x)


def bake(m, move, shift, planted, name='Idle', fps=30, seconds=6):
    """Make a clip for Mech m.

    move(p) gives {bone: (x, y, z)} in degrees around the world axes, shift(p) the offset of the pelvis in metres,
    for a phase p from 0 to 2 pi; both must repeat after 2 pi. planted lists (upper, lower, end) bones, such as
    thigh, calf and foot, whose end stays exactly where it is at rest."""
    bones, frames = m.bones, fps * seconds + 1
    rest = [np.block([[b['rot'], b['at'][:, None]], [np.zeros((1, 3)), 1]]) for b in bones]
    local = [rest[i] if b['parent'] < 0 else np.linalg.inv(rest[b['parent']]) @ rest[i] for i, b in enumerate(bones)]
    role = {m.index[n]: (k, [m.index[x] for x in limb]) for limb in planted for k, n in enumerate(limb)}
    rot, pos = {i: [] for i in range(len(bones))}, []
    for f in range(frames):
        p = 2 * np.pi * f / (frames - 1)
        extra, world = move(p), []
        for i, b in enumerate(bones):
            q = (local[i] if b['parent'] < 0 else world[b['parent']] @ local[i]).copy()
            if b['name'] == 'pelvis':
                q[:3, 3] += shift(p)
            if i in role:
                k, (a, c, e) = role[i]
                hip, goal = world[a][:3, 3] if k else q[:3, 3], rest[e][:3, 3]
                mid = reach(hip, goal, np.linalg.norm(local[c][:3, 3]), np.linalg.norm(local[e][:3, 3]), rest[c][:3, 3] - (rest[a][:3, 3] + rest[e][:3, 3]) / 2)
                if k == 0:
                    q[:3, :3] = turn(rest[c][:3, 3] - rest[a][:3, 3], mid - hip) @ rest[a][:3, :3]
                elif k == 1:
                    q[:3, :3], q[:3, 3] = turn(rest[e][:3, 3] - rest[c][:3, 3], goal - mid) @ rest[c][:3, :3], mid
                else:
                    q = rest[e].copy()
            elif b['name'] in extra:
                q[:3, :3] = Rot.from_euler('xyz', extra[b['name']], degrees=True).as_matrix() @ q[:3, :3]
            world.append(q)
            step = q if b['parent'] < 0 else np.linalg.inv(world[b['parent']]) @ q
            rot[i].append(Rot.from_matrix(local[i][:3, :3].T @ step[:3, :3]).as_euler('xyz', degrees=True))
            if b['name'] == 'pelvis':
                pos.append(step[:3, 3])
    rot = {i: np.unwrap(np.array(v), axis=0, period=360) for i, v in rot.items()}
    return dict(name=name, fps=fps, rot=rot, pos={m.index['pelvis']: np.array(pos)})
