"""Canonical skeleton definition for the MORPHRIG Operative (Blender meters, Z-up, character faces -Y, left is +X)."""
import math
from mathutils import Vector

HEIGHT = 1.80

# Finger layout: (name, base_y, base_z, lengths, (dy, inward), rest_curl_dirs)
FINGERS = {
    'index':  dict(y=-0.032, z=0.797, lengths=(0.030, 0.024, 0.020), ydir=-0.035, curl=(0.03, 0.10, 0.18)),
    'middle': dict(y=-0.011, z=0.793, lengths=(0.034, 0.027, 0.022), ydir=-0.010, curl=(0.03, 0.10, 0.18)),
    'ring':   dict(y=0.010,  z=0.795, lengths=(0.031, 0.025, 0.020), ydir=0.025,  curl=(0.03, 0.10, 0.18)),
    'pinky':  dict(y=0.030,  z=0.802, lengths=(0.026, 0.020, 0.017), ydir=0.060,  curl=(0.04, 0.11, 0.19)),
}
THUMB_LENGTHS = (0.030, 0.025, 0.021)


def finger_points(side):
    """Return dict finger_name -> list of 4 points [base, j1, j2, tip] (rest, armature space)."""
    s = side
    out = {}
    for fname, d in FINGERS.items():
        p = Vector((s * 0.286, d['y'], d['z']))
        pts = [p.copy()]
        for seg, (ln, curl) in enumerate(zip(d['lengths'], d['curl'])):
            # points downward, slightly inward (-s*X) and spread in Y
            v = Vector((-s * curl, d['ydir'] * (0.5 + 0.3 * seg), -1.0)).normalized()
            p = p + v * ln
            pts.append(p.copy())
        out[fname] = pts
    # thumb
    p = Vector((s * 0.270, -0.036, 0.852))
    pts = [p.copy()]
    dirs = [(-s * 0.55, -0.55, -0.62), (-s * 0.38, -0.35, -0.86), (-s * 0.26, -0.18, -0.95)]
    for ln, dv in zip(THUMB_LENGTHS, dirs):
        p = p + Vector(dv).normalized() * ln
        pts.append(p.copy())
    out['thumb'] = pts
    return out


def build_skeleton_spec():
    B = {}
    def add(name, head, tail, parent=None, deform=True, connect=False, roll=0.0):
        B[name] = dict(head=Vector(head), tail=Vector(tail), parent=parent, deform=deform, connect=connect, roll=roll)

    add('root', (0, 0, 0), (0, 0, 0.12), None, True, False)
    add('pelvis', (0, 0, 0.96), (0, 0, 1.08), 'root', True, False)
    add('spine_01', (0, 0, 1.08), (0, 0, 1.20), 'pelvis', True, True)
    add('spine_02', (0, 0, 1.20), (0, 0, 1.33), 'spine_01', True, True)
    add('spine_03', (0, 0, 1.33), (0, 0, 1.45), 'spine_02', True, True)
    add('neck', (0, -0.004, 1.45), (0, -0.006, 1.56), 'spine_03', True, True)
    add('head', (0, -0.006, 1.56), (0, -0.006, 1.755), 'neck', True, True)
    add('jaw', (0, -0.018, 1.605), (0, -0.088, 1.572), 'head', True, False)
    add('eye.L', (0.032, -0.076, 1.686), (0.032, -0.102, 1.686), 'head', True, False)
    add('eye.R', (-0.032, -0.076, 1.686), (-0.032, -0.102, 1.686), 'head', True, False)

    for side, s in (('L', 1.0), ('R', -1.0)):
        add(f'clavicle.{side}', (s * 0.025, 0, 1.432), (s * 0.175, 0, 1.432), 'spine_03', True, False)
        add(f'upperarm.{side}', (s * 0.195, 0, 1.432), (s * 0.240, 0, 1.145), f'clavicle.{side}', True, False)
        add(f'lowerarm.{side}', (s * 0.240, 0, 1.145), (s * 0.282, 0, 0.875), f'upperarm.{side}', True, True)
        add(f'hand.{side}', (s * 0.282, 0, 0.875), (s * 0.286, 0, 0.798), f'lowerarm.{side}', True, True)
        # twist helper bones
        add(f'upperarm_twist.{side}', (s * 0.215, 0, 1.30), (s * 0.230, 0, 1.20), f'upperarm.{side}', True, False)
        add(f'forearm_twist.{side}', (s * 0.252, 0, 1.06), (s * 0.270, 0, 0.955), f'lowerarm.{side}', True, False)
        fp = finger_points(s)
        for fname, pts in fp.items():
            for i in range(3):
                nm = f'{fname}_{i+1:02d}.{side}'
                par = f'hand.{side}' if i == 0 else f'{fname}_{i:02d}.{side}'
                add(nm, pts[i], pts[i + 1], par, True, i > 0)

        add(f'thigh.{side}', (s * 0.095, 0, 0.955), (s * 0.105, 0, 0.525), 'pelvis', True, False)
        add(f'calf.{side}', (s * 0.105, 0, 0.525), (s * 0.106, 0.010, 0.095), f'thigh.{side}', True, True)
        add(f'foot.{side}', (s * 0.106, 0.010, 0.095), (s * 0.106, -0.105, 0.030), f'calf.{side}', True, True)
        add(f'toe.{side}', (s * 0.106, -0.105, 0.030), (s * 0.106, -0.205, 0.022), f'foot.{side}', True, True)

    # secondary hair / data-cable ponytail
    add('hair_01', (0, 0.068, 1.715), (0, 0.105, 1.640), 'head', True, False)
    add('hair_02', (0, 0.105, 1.640), (0, 0.118, 1.565), 'hair_01', True, True)
    add('hair_03', (0, 0.118, 1.565), (0, 0.105, 1.495), 'hair_02', True, True)

    # props / sockets as deform bones so they export and can carry attached meshes
    add('prop_cell', (0.305, 0.014, 1.020), (0.313, 0.008, 0.962), 'lowerarm.L', True, False)
    add('prop_beacon', (0.145, 0.092, 1.020), (0.145, 0.092, 1.085), 'pelvis', True, False)
    add('blade.L', (0.246, 0.0, 1.105), (0.282, 0.0, 0.878), 'lowerarm.L', True, False)
    add('emitter.L', (0.314, -0.004, 0.902), (0.314, -0.004, 0.842), 'lowerarm.L', True, False)

    # Non-deforming animator controls (excluded from FBX via use_armature_deform_only)
    add('ik_hand.L', (0.282, 0, 0.875), (0.282, 0, 0.81), 'root', False, False)
    add('ik_hand.R', (-0.282, 0, 0.875), (-0.282, 0, 0.81), 'root', False, False)
    add('pole_elbow.L', (0.52, 0.22, 1.14), (0.56, 0.22, 1.14), 'root', False, False)
    add('pole_elbow.R', (-0.52, 0.22, 1.14), (-0.56, 0.22, 1.14), 'root', False, False)
    add('ik_foot.L', (0.106, 0.010, 0.095), (0.106, -0.08, 0.095), 'root', False, False)
    add('ik_foot.R', (-0.106, 0.010, 0.095), (-0.106, -0.08, 0.095), 'root', False, False)
    add('pole_knee.L', (0.11, -0.55, 0.525), (0.11, -0.60, 0.525), 'root', False, False)
    add('pole_knee.R', (-0.11, -0.55, 0.525), (-0.11, -0.60, 0.525), 'root', False, False)
    add('foot_roll.L', (0.106, 0.010, 0.095), (0.106, -0.105, 0.030), 'ik_foot.L', False, False)
    add('foot_roll.R', (-0.106, 0.010, 0.095), (-0.106, -0.105, 0.030), 'ik_foot.R', False, False)
    add('heel_pivot.L', (0.106, 0.070, 0.045), (0.106, 0.070, 0.10), 'foot_roll.L', False, False)
    add('heel_pivot.R', (-0.106, 0.070, 0.045), (-0.106, 0.070, 0.10), 'foot_roll.R', False, False)
    add('ball_pivot.L', (0.106, -0.105, 0.030), (0.106, -0.105, 0.085), 'foot_roll.L', False, False)
    add('ball_pivot.R', (-0.106, -0.105, 0.030), (-0.106, -0.105, 0.085), 'foot_roll.R', False, False)
    add('lookat_target', (0, -1.5, 1.55), (0, -1.56, 1.55), 'root', False, False)
    add('hand_ctrl.L', (0.35, 0, 0.80), (0.35, -0.06, 0.80), 'root', False, False)
    add('hand_ctrl.R', (-0.35, 0, 0.80), (-0.35, -0.06, 0.80), 'root', False, False)

    return B
