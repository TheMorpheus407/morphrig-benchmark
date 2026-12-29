"""Reproducible secondary motion: a damped particle chain for the ponytail, written as keys onto the
CTRL_pony controls so it stays editable and is baked with everything else."""
import math
from mathutils import Vector, Matrix, Quaternion

from mg_params import J, FPS
from anim_core import fill_curve, rdp

NAMES = ("CTRL_pony_01", "CTRL_pony_02", "CTRL_pony_03")
JOINTS = ("pony_01", "pony_02", "pony_03", "pony_end")
STIFF = 250.0
DAMP = 13.0
GRAVITY = Vector((0, 0, -9.81))
SUB = 4


def simulate(head_mats, rest_head, loop, air=(0.0, 0.0)):
    """head_mats: ORG_head armature matrices per frame. Returns particle positions per frame."""
    inv = rest_head.inverted()
    local = [inv @ J[n] for n in JOINTS]
    lengths = [(J[JOINTS[i + 1]] - J[JOINTS[i]]).length for i in range(3)]
    n = len(head_mats)
    period = n - 1 if loop and n > 1 else n
    total = period * 4 if loop else n
    pos = [head_mats[0] @ p for p in local]
    vel = [Vector((0, 0, 0)) for _ in local]
    dt = 1.0 / FPS / SUB
    wind = Vector((-air[0], -air[1], 0)) * 2.2
    out = [None] * n
    for step in range(total):
        f = step % period if loop else step
        fn = (f + 1) % period if loop else min(f + 1, n - 1)
        for s in range(SUB):
            t = s / SUB
            H = head_mats[f].lerp(head_mats[fn], t)
            target = [H @ p for p in local]
            rdelta = H.to_3x3().normalized() @ rest_head.to_3x3().inverted()
            g = GRAVITY - rdelta @ GRAVITY            # the rest shape already hangs under gravity
            pos[0] = target[0]
            vel[0] = Vector((0, 0, 0))
            for i in range(1, 4):
                k = STIFF * (1.25 - 0.25 * i)
                acc = (target[i] - pos[i]) * k - vel[i] * DAMP + g * 0.55 + wind * (0.4 + 0.2 * i)
                vel[i] += acc * dt
                p = pos[i] + vel[i] * dt
                d = p - pos[i - 1]
                if d.length < 1e-6:
                    d = target[i] - target[i - 1]
                p = pos[i - 1] + d.normalized() * lengths[i - 1]
                # keep clear of skull and neck
                centre = H @ (inv @ Vector((0, 0.012, 1.68)))
                off = p - centre
                if off.length < 0.098:
                    p = centre + off.normalized() * 0.098
                vel[i] += (p - (pos[i] + vel[i] * dt)) * (0.35 / dt)
                pos[i] = p
        if not loop or step >= total - period:
            out[f] = [p.copy() for p in pos]
    if loop and n > period:
        out[period] = [p.copy() for p in out[0]]
    return out


def apply(posing, cb, head_mats, particles, frames):
    """Convert particle positions into control rotations and write fcurves."""
    rest = posing.rest
    quats = [[], [], []]
    last = [None] * 3
    for H, pts in zip(head_mats, particles):
        parent_m = H
        parent = "ORG_head"
        for i, name in enumerate(NAMES):
            base = parent_m @ rest[parent].inverted() @ rest[name]
            desired = (pts[i + 1] - pts[i]).normalized()
            cur = base.to_3x3().normalized()
            swing = cur.col[1].normalized().rotation_difference(desired).to_matrix()
            q = (cur.inverted() @ (swing @ cur)).to_quaternion()
            if last[i] is not None:
                q.make_compatible(last[i])
            last[i] = q
            quats[i].append(q)
            parent_m = base @ q.to_matrix().to_4x4()
            parent = name
    for i, name in enumerate(NAMES):
        path = 'pose.bones["%s"].rotation_quaternion' % name
        for c in range(4):
            old = cb.fcurves.find(path, index=c)
            if old:
                cb.fcurves.remove(old)
            col = [q[c] for q in quats[i]]
            ids = rdp(frames, col, 0.004)
            fill_curve(cb, path, c, [frames[k] for k in ids], [col[k] for k in ids], [("LINEAR", None)] * len(ids))
