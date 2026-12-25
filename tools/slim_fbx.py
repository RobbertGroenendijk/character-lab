#!/usr/bin/env python3
"""Make a Blender FBX with many parts much smaller, without touching geometry, weights or animation.

    python3 tools/slim_fbx.py SK_Name.fbx

Blender links every mesh to every bone, also when a bone does not move it, and saves the bind pose once per mesh.
This drops the empty links and keeps one bind pose. Everything else is copied byte for byte.
"""
import struct, sys


class Node:
    def __init__(self, name, count, raw, kids, tail):
        self.name, self.count, self.raw, self.kids, self.tail = name, count, raw, kids, tail  # tail: had a closing record

    def kid(self, name):
        return next((k for k in self.kids if k.name == name), None)


SIZE = {b'Y': 2, b'C': 1, b'I': 4, b'F': 4, b'D': 8, b'L': 8}


def props(raw, count, most=3):
    """The first few plain properties."""
    out, p = [], 0
    for _ in range(min(count, most)):
        t = raw[p:p + 1]
        p += 1
        if t in SIZE:
            out.append(struct.unpack('<' + {b'Y': 'h', b'C': '?', b'I': 'i', b'F': 'f', b'D': 'd', b'L': 'q'}[t], raw[p:p + SIZE[t]])[0])
            p += SIZE[t]
        elif t in b'SR':
            n, = struct.unpack('<I', raw[p:p + 4])
            out.append(raw[p + 4:p + 4 + n])
            p += 4 + n
        else:
            break
    return out


def read(b, p):
    end, count, size, n = struct.unpack('<IIIB', b[p:p + 13])
    if end == 0:
        return None, p + 13
    name = b[p + 13:p + 13 + n].decode()
    q = p + 13 + n
    raw, q, kids, tail = b[q:q + size], q + size, [], False
    while q < end:
        k, q = read(b, q)
        if k is None:
            tail = True
            break
        kids.append(k)
    return Node(name, count, raw, kids, tail), end


def write(n, out, at):
    head = at
    name = n.name.encode()
    out.append(b'')
    slot = len(out) - 1
    out.append(name + n.raw)
    at += 13 + len(name) + len(n.raw)
    for k in n.kids:
        at = write(k, out, at)
    if n.tail:
        out.append(b'\0' * 13)
        at += 13
    out[slot] = struct.pack('<IIIB', at, n.count, len(n.raw), len(name))
    return at


def slim(path):
    b = open(path, 'rb').read()
    assert b[:20] == b'Kaydara FBX Binary  ' and struct.unpack('<I', b[23:27])[0] < 7500, 'expected a binary FBX 7.4'
    top, p = [], 27
    while True:
        n, p = read(b, p)
        if n is None:
            break
        top.append(n)
    foot = b[p:]
    objects = next(n for n in top if n.name == 'Objects')
    links = next(n for n in top if n.name == 'Connections')
    gone, keep, pose, seen = set(), [], None, set()
    for o in objects.kids:
        x = props(o.raw, o.count)
        if o.name == 'Deformer' and x[2] == b'Cluster' and o.kid('Indexes') is None:
            gone.add(x[0])
            continue
        if o.name == 'Pose':
            fresh = []
            for k in o.kids:
                if k.name == 'PoseNode':
                    i = props(k.kid('Node').raw, 1)[0]
                    if i in seen:
                        continue
                    seen.add(i)
                fresh.append(k)
            if pose is None:
                pose, o.kids = o, fresh
            else:
                pose.kids += [k for k in fresh if k.name == 'PoseNode']
                gone.add(x[0])
                continue
        keep.append(o)
    if pose:
        n = pose.kid('NbPoseNodes')
        n.raw = b'I' + struct.pack('<i', sum(k.name == 'PoseNode' for k in pose.kids))
    objects.kids = keep
    links.kids = [c for c in links.kids if not {props(c.raw, c.count)[1], props(c.raw, c.count)[2]} & gone]
    # counts per type
    d = next((n for n in top if n.name == 'Definitions'), None)
    if d:
        for t in d.kids:
            if t.name == 'ObjectType' and props(t.raw, 1)[0] in (b'Deformer', b'Pose'):
                t.kid('Count').raw = b'I' + struct.pack('<i', sum(o.name.encode() == props(t.raw, 1)[0] for o in keep))
    out, at = [b[:27]], 27
    for n in top:
        at = write(n, out, at)
    out.append(b'\0' * 13)
    at += 13
    # the footer holds padding up to 16 bytes that depends on the length
    core, rest = foot[:16], foot[16:]
    rest = rest.lstrip(b'\0')
    out += [core, b'\0' * 4, b'\0' * ((-(at + 20)) % 16 or 16), rest if rest[:4] != b'' else b'']
    new = b''.join(out)
    open(path, 'wb').write(new)
    print('%s: %.1f MB, was %.1f MB (%d empty links removed)' % (path, len(new) / 1e6, len(b) / 1e6, len(gone)))


if __name__ == '__main__':
    for f in sys.argv[1:]:
        slim(f)
