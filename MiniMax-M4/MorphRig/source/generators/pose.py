"""Pose parameterisation and analytic solver for the MorphRig skeleton.

Pure numpy (no Blender).  A Pose is a small nested dict of high-level
parameters (pelvis, spine, IK/FK limbs, fingers, face channels, devices);
solve(pose) returns armature-space matrices and bone-local transforms for the
exported skeleton plus the control-bone keys that reproduce the same pose in
the Blender control rig (rig.py).

Conventions: metres, Z up, character faces -Y, left = +X.  Authoring rotations
are (pitch, yaw, roll) in degrees about root axes: pitch > 0 tips forward/down
(about +X), yaw > 0 turns to the character's left (about +Z), roll > 0 tips the
up-vector toward +X, i.e. leans to the character's left (about +Y).
"""
import copy
import math
import numpy as np

import skeleton_def as S
import rig_def as R
from mathutil import (V, unit, Rx, Ry, Rz, euler_pry, axis_angle, mat_to_quat, quat_to_mat,
                      slerp, rot_pow, swing, euler_xyz_to_mat, mat_to_euler_xyz, rest_rot, mat4)

REST_ROT = {b["name"]: rest_rot(b) for b in S.BONES}
REST_HEAD = {b["name"]: V(*b["head"]) for b in S.BONES}
REST_TAIL = {b["name"]: V(*b["tail"]) for b in S.BONES}
PARENT = {b["name"]: b["parent"] for b in S.BONES}
BONE_NAMES = [b["name"] for b in S.BONES]
BONE_SET = set(BONE_NAMES)

SPINE_SPLIT = (0.25, 0.60, 1.0)
SPACE_ORIGIN = {"root": (0.0, 0.0, 0.0), "pelvis": S.PELVIS, "chest": S.SPINE3, "head": S.HEAD}

# neutral absolute hand frames: fingers forward (-Y), palm down, as a delta from rest
HAND_NEUTRAL = {}
for _s in ("l", "r"):
    _n = np.stack([V(-1, 0, 0) if _s == "l" else V(1, 0, 0), V(0, -1, 0), V(0, 0, 1)], axis=1)
    HAND_NEUTRAL[_s] = _n @ REST_ROT[f"hand_{_s}"].T


class NS(dict):
    """dict with attribute access."""

    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)

    __setattr__ = dict.__setitem__

    def copy(self):
        return NS(copy.deepcopy(dict(self)))


def _arm(side):
    sx = 1.0 if side == "l" else -1.0
    return NS(mode="ik", hand=(0.25 * sx, 0.02, 0.93), space="root", rot=None, rot_space=None,
              wrist=(0.0, 0.0, 0.0), pole=(0.4 * sx, 0.7, -0.5), fk=None)


def _leg(side):
    sx = 1.0 if side == "l" else -1.0
    return NS(mode="ik", foot=(S.ANKLE[0] * sx, S.ANKLE[1], 0.0), yaw=0.0, pitch=0.0, roll=0.0,
              heel_lift=0.0, toe_lift=0.0, toe_bend=0.0, pole=(0.12 * sx, -1.0, 0.0), fk=None, ankle=(0.0, 0.0, 0.0))


def default_pose():
    return NS(root=(0.0, 0.0, 0.0), root_yaw=0.0, pelvis=(0.0, 0.0, 0.0), pelvis_rot=(0.0, 0.0, 0.0),
              spine=(0.0, 0.0, 0.0), neck=(0.0, 0.0, 0.0), head=(0.0, 0.0, 0.0), look=None, look_w=0.0,
              clav_l=(0.0, 0.0), clav_r=(0.0, 0.0),
              arm_l=_arm("l"), arm_r=_arm("r"), leg_l=_leg("l"), leg_r=_leg("r"),
              fingers_l=NS(R.finger_defaults()), fingers_r=NS(R.finger_defaults()),
              face=NS(), blade=0.0, cell="forearm", beacon="dock", beacon_pos=None, beacon_yaw=0.0,
              hair=((0.0, 0.0, 0.0),) * 3, cable=((0.0, 0.0, 0.0),) * 3)


class Pose(NS):
    """High-level pose.  Nested parts are NS dicts; use .set() for partial updates."""

    def __init__(self, **kw):
        super().__init__(default_pose())
        self.update(kw)

    def set(self, **kw):
        for k, v in kw.items():
            if isinstance(v, dict) and isinstance(self.get(k), dict):
                self[k].update(v)
            else:
                self[k] = v
        return self

    def copy(self):
        return Pose(**copy.deepcopy(dict(self)))


def P(**kw):
    return Pose(**kw)


# ---------------------------------------------------------------------------
# torso frames
# ---------------------------------------------------------------------------

def _clamp(x, a, b):
    return max(a, min(b, x))


def frames(p):
    """Root-space frames (position, delta rotation) for pelvis, chest, neck, head.

    Everything below the root is expressed in ROOT space: the root bone itself carries
    (p.root, p.root_yaw), so a yawing clip turns the whole body through the root while
    the feet stay where world_to_root() put them.
    """
    Droot = Rz(p.root_yaw)
    proot = V(*p.root)
    Dp = euler_pry(*p.pelvis_rot)
    pp = V(*S.PELVIS) + V(*p.pelvis)
    sp = [rot_pow(euler_pry(*p.spine), f) for f in SPINE_SPLIT]
    p1 = pp + Dp @ (V(*S.SPINE1) - V(*S.PELVIS))
    D1 = Dp @ sp[0]
    p2 = p1 + D1 @ (V(*S.SPINE2) - V(*S.SPINE1))
    D2 = Dp @ sp[1]
    p3 = p2 + D2 @ (V(*S.SPINE3) - V(*S.SPINE2))
    D3 = Dp @ sp[2]
    N = euler_pry(*p.neck)
    H = euler_pry(*p.head)
    pn = p3 + D3 @ (V(*S.NECK) - V(*S.SPINE3))
    L = np.eye(3)
    if p.look is not None and p.look_w > 1e-6:
        tgt = V(*p.look)                      # root-space look target
        ph0 = pn + (D3 @ N) @ (V(*S.HEAD) - V(*S.NECK))
        d = D3.T @ (tgt - ph0)
        yaw = _clamp(math.degrees(math.atan2(d[0], -d[1])), -75.0, 75.0)
        pitch = _clamp(-math.degrees(math.atan2(d[2], math.hypot(d[0], d[1]))), -45.0, 45.0)
        L = rot_pow(Rz(yaw) @ Rx(pitch), float(p.look_w))
    Dn = D3 @ N @ rot_pow(L, 0.4)
    ph = pn + Dn @ (V(*S.HEAD) - V(*S.NECK))
    Dh = Dn @ rot_pow(L, 0.6) @ H
    return dict(root=(proot, Droot), pelvis=(pp, Dp), chest=(p3, D3), neck=(pn, Dn), head=(ph, Dh))


def to_root(point, space, fr):
    """Point authored in `space` -> root space.  A target already in root space is unchanged:
    frames() is root space too, so applying fr["root"] would move it twice."""
    if space == "root":
        return V(*point)
    pos, D = fr[space]
    return pos + D @ (V(*point) - V(*SPACE_ORIGIN[space]))


def dir_to_root(d, space, fr):
    """Direction authored in `space` -> root space."""
    if space == "root":
        return V(*d)
    return fr[space][1] @ V(*d)


# ---------------------------------------------------------------------------
# limbs
# ---------------------------------------------------------------------------

def wrist_rot(wrist, sx):
    """Wrist euler (flex, dev, twist) -> rotation in the forearm's rest frame."""
    return Ry(wrist[2]) @ Rz(-sx * wrist[1]) @ Rx(-wrist[0])


def wrist_from_rot(rel, sx):
    """Inverse of wrist_rot (rel = forearm delta^-1 * hand delta)."""
    b = math.asin(_clamp(rel[1, 0], -1.0, 1.0))
    a = math.atan2(-rel[2, 0], rel[0, 0])
    c = math.atan2(rel[1, 2], rel[1, 1])
    return (math.degrees(-c), math.degrees(-sx * b), math.degrees(a))


def twist_angle(rel):
    """Swing-twist decomposition: rotation angle (deg) of rel about its own Y axis."""
    q = mat_to_quat(rel)
    a = math.degrees(2.0 * math.atan2(q[2], q[0]))
    while a > 180.0:
        a -= 360.0
    while a < -180.0:
        a += 360.0
    return a


def hand_rel(Dl, Dh, s):
    """Hand orientation relative to the forearm, expressed in the forearm's rest frame.

    Dl / Dh are the armature-space delta rotations of the forearm and the hand.  The result is
    the hand's basis rotation conjugated into the forearm's frame, which is exactly what the
    Blender rig's twist mechanism (copy rotation + damped track) measures.
    """
    return REST_ROT[f"lowerarm_{s}"].T @ (Dl.T @ Dh) @ REST_ROT[f"hand_{s}"]


def two_bone(root, target, L1, L2, pole, axis, sign, rest_u, rest_l):
    """Analytic two-bone IK.  Returns (mid, clamped target, D_upper, D_lower, pole_dir)."""
    d = target - root
    dist = float(np.linalg.norm(d))
    dh = d / dist if dist > 1e-9 else V(0, 0, -1)
    dc = _clamp(dist, abs(L1 - L2) + 1e-4, L1 + L2 - 1e-4)
    tgt = root + dh * dc
    a = (L1 * L1 - L2 * L2 + dc * dc) / (2.0 * dc)
    h = math.sqrt(max(L1 * L1 - a * a, 0.0))
    pp = pole - pole.dot(dh) * dh
    if np.linalg.norm(pp) < 1e-6:
        pp = np.cross(dh, V(1, 0, 0))
        if np.linalg.norm(pp) < 1e-6:
            pp = np.cross(dh, V(0, 1, 0))
    pp = unit(pp)
    mid = root + dh * a + pp * h
    n = np.cross(dh, pp) * sign
    yu = unit(mid - root)
    yl = unit(tgt - mid)
    if axis == "z":
        wu = np.stack([np.cross(yu, n), yu, n], axis=1)
        wl = np.stack([np.cross(yl, n), yl, n], axis=1)
    else:
        wu = np.stack([n, yu, np.cross(n, yu)], axis=1)
        wl = np.stack([n, yl, np.cross(n, yl)], axis=1)
    return mid, tgt, wu @ rest_u.T, wl @ rest_l.T, pp


def _side(s):
    return 1.0 if s == "l" else -1.0


def local_delta(D_parent, nm, R):
    """Child delta rotation for a bone-local rotation R (expressed in the bone's own rest axes)."""
    rr = REST_ROT[nm]
    return D_parent @ rr @ R @ rr.T


def _clav(p, s, fr):
    sx = _side(s)
    elev, fwd = p["clav_" + s]
    D3 = fr["chest"][1]
    Dc = D3 @ Rz(-sx * fwd) @ Ry(-sx * elev)
    pc = fr["chest"][0] + D3 @ (REST_HEAD[f"clavicle_{s}"] - REST_HEAD["spine_03"])
    psh = pc + Dc @ (REST_HEAD[f"upperarm_{s}"] - REST_HEAD[f"clavicle_{s}"])
    return pc, Dc, psh


def arm_fk(arm, s, fr, clav):
    """FK arm: fk = (direction in chest space, elbow bend deg, upper-arm twist deg)."""
    sx = _side(s)
    _, Dc, psh = _clav(clav, s, fr)
    D3 = fr["chest"][1]
    fk = arm.fk
    dirv = unit(V(*fk[0]))
    rest_dir = unit(REST_HEAD[f"lowerarm_{s}"] - REST_HEAD[f"upperarm_{s}"])
    Du = D3 @ swing(rest_dir, dirv) @ axis_angle(dirv, fk[2])
    Dl = local_delta(Du, f"lowerarm_{s}", axis_angle((0, 0, -sx), fk[1]))
    pe = psh + Du @ (REST_HEAD[f"lowerarm_{s}"] - REST_HEAD[f"upperarm_{s}"])
    pw = pe + Dl @ (REST_HEAD[f"hand_{s}"] - REST_HEAD[f"lowerarm_{s}"])
    return psh, pe, pw, Du, Dl


def _arm_target(arm, s, fr, clav):
    """Root-space (wrist position, pole direction) for any arm spec."""
    if arm.mode == "fk" and arm.fk is not None:
        psh, pe, pw, _, _ = arm_fk(arm, s, fr, clav)
        d = pw - psh
        proj = psh + d * (float((pe - psh).dot(d)) / max(float(d.dot(d)), 1e-9))
        return pw, unit(pe - proj)
    return to_root(arm.hand, arm.space, fr), dir_to_root(arm.pole, arm.space, fr)


def foot_model(leg, s):
    """Foot placement -> (control pos, control delta, ankle pos, foot delta, ball pos, ball delta)."""
    ank = REST_HEAD[f"foot_{s}"]
    ball = REST_HEAD[f"ball_{s}"]
    c = V(leg.foot[0], leg.foot[1], leg.foot[2] + ank[2])
    Dc = euler_pry(leg.pitch, leg.yaw, leg.roll)
    # pivot axes = the local X axes of the mechanism bones (identical to rig.py)
    ax_heel = Dc @ R.CTRL_REST[f"mch_heel_{s}"][:, 0]
    ax_ball = Dc @ R.CTRL_REST[f"mch_ball_{s}"][:, 0]
    heel_off = V(0, R.FOOT["heel_back"], -ank[2])
    heel = c + Dc @ heel_off
    Rt = axis_angle(ax_heel, leg.toe_lift * R.FOOT["toe_lift_deg"])
    pball = heel + Rt @ Dc @ (ball - ank - heel_off)
    Rh = axis_angle(ax_ball, -leg.heel_lift * R.FOOT["heel_lift_deg"])
    pa = pball - Rh @ Rt @ Dc @ (ball - ank)
    Dfoot = Rh @ Rt @ Dc
    # toes stay flat while the heel lifts: mch_toe carries the counter-rotation plus the toe bend
    rt = R.CTRL_REST[f"mch_toe_{s}"]
    th = leg.heel_lift * R.FOOT["heel_lift_deg"] + leg.toe_bend * R.FOOT["toe_bend_deg"]
    Dball = Rt @ Dc @ rt @ Rx(th) @ rt.T
    return c, Dc, pa, Dfoot, pball, Dball


# ---------------------------------------------------------------------------
# blending
# ---------------------------------------------------------------------------

def _lerp(a, b, t):
    if a is None or b is None:
        return a if t < 0.5 else b
    if isinstance(a, bool) or isinstance(b, bool) or isinstance(a, str):
        return a if t < 0.5 else b
    if isinstance(a, (int, float)):
        return a + (b - a) * t
    if isinstance(a, (tuple, list, np.ndarray)):
        return tuple(_lerp(x, y, t) for x, y in zip(a, b))
    return a if t < 0.5 else b


def _blend_leg(a, b, t):
    """Interpolate two leg specs into a fresh dict.

    Every numeric field (foot, pole, yaw, pitch, roll, heel_lift, toe_lift, toe_bend, ankle and an
    FK spec) is interpolated; only the discrete 'mode' switches at the segment midpoint.  Returning
    a new dict also keeps procedural layers from mutating the stored keys.
    """
    o = NS()
    for k in set(a) | set(b):
        va, vb = a.get(k), b.get(k)
        o[k] = (va if t < 0.5 else vb) if k == "mode" else _lerp(va, vb, t)
    return o


def blend(a, b, t):
    """Interpolate two poses.  Limb targets are resolved to root space with the blended torso."""
    out = Pose()
    for k in a:
        va, vb = a[k], b[k]
        if k in ("arm_l", "arm_r"):
            out[k] = _blend_arm(va, vb, t, k[-1], out)
        elif k in ("leg_l", "leg_r"):
            out[k] = _blend_leg(va, vb, t)
        elif k in ("face", "fingers_l", "fingers_r"):
            d = NS()
            for kk in set(va) | set(vb):
                d[kk] = _lerp(va.get(kk, 0.0), vb.get(kk, 0.0), t)
            out[k] = d
        elif k == "look":
            out[k] = va if (va is None or vb is None) else tuple(x + (y - x) * t for x, y in zip(va, vb))
        elif k in ("cell", "beacon"):
            out[k] = va if t < 0.5 else vb
        else:
            out[k] = _lerp(va, vb, t)
    return out


def _blend_arm(a, b, t, s, out_pose):
    fr = frames(out_pose)
    clav = out_pose
    if a.mode == "ik" and b.mode == "ik" and a.space == b.space:
        o = NS(a)
        for k in ("hand", "pole", "wrist"):
            o[k] = _lerp(a[k], b[k], t)
        o.rot = None
        return o
    pa, pb = _arm_target(a, s, fr, clav), _arm_target(b, s, fr, clav)
    o = NS(a)
    o.mode, o.fk = "ik", None
    o.space = "root"
    o.hand = tuple(float(x) for x in (pa[0] + (pb[0] - pa[0]) * t))
    o.pole = tuple(float(x) for x in (pa[1] + (pb[1] - pa[1]) * t))
    o.wrist = _lerp(a.wrist, b.wrist, t)
    o.rot = None
    return o


# ---------------------------------------------------------------------------
# solver
# ---------------------------------------------------------------------------

class Solved(NS):
    pass


def solve(p):
    if not isinstance(p, Pose):
        p = Pose(**p)
    fr = frames(p)
    proot, Droot = fr["root"]
    pp, Dp = fr["pelvis"]
    p3, D3 = fr["chest"]
    pn, Dn = fr["neck"]
    ph, Dh = fr["head"]
    W, D, Pn = {}, {}, {}

    def put(name, pos, delta):
        """Store a bone in ROOT space; W is the armature-space matrix."""
        D[name] = delta
        Pn[name] = pos
        if name == "root":
            W[name] = mat4(Droot @ REST_ROT[name], proot)
        else:
            W[name] = mat4((Droot @ delta) @ REST_ROT[name], proot + Droot @ pos)

    def child(parent, name):
        return Pn[parent] + D[parent] @ (REST_HEAD[name] - REST_HEAD[parent])

    # In root space the root bone itself is the origin with an identity delta; its armature
    # transform (p.root, p.root_yaw) is applied once, in put().  Storing the armature-space
    # root here instead would give every child of the root the root motion twice.
    put("root", V(0.0, 0.0, 0.0), np.eye(3))
    put("pelvis", pp, Dp)
    put("spine_01", pp + Dp @ (REST_HEAD["spine_01"] - REST_HEAD["pelvis"]), Dp @ rot_pow(euler_pry(*p.spine), SPINE_SPLIT[0]))
    put("spine_02", Pn["spine_01"] + D["spine_01"] @ (REST_HEAD["spine_02"] - REST_HEAD["spine_01"]),
        Dp @ rot_pow(euler_pry(*p.spine), SPINE_SPLIT[1]))
    put("spine_03", p3, D3)
    put("neck_01", pn, Dn)
    put("head", ph, Dh)

    ctrl = {}
    props = {}
    pole_pts = {}
    ik_arm, ik_leg = {}, {}
    clamps = []

    for s in ("l", "r"):
        sx = _side(s)
        # ---- arm ----
        arm = p["arm_" + s]
        pc, Dc, psh = _clav(p, s, fr)
        put(f"clavicle_{s}", pc, Dc)
        L1 = float(np.linalg.norm(REST_HEAD[f"lowerarm_{s}"] - REST_HEAD[f"upperarm_{s}"]))
        L2 = float(np.linalg.norm(REST_HEAD[f"hand_{s}"] - REST_HEAD[f"lowerarm_{s}"]))
        use_fk = arm.mode == "fk" and arm.fk is not None
        if use_fk:
            psh, pe, pw, Du, Dl = arm_fk(arm, s, fr, p)
            ppole = _arm_target(arm, s, fr, p)[1]
        else:
            T, pole = _arm_target(arm, s, fr, p)
            over = float(np.linalg.norm(T - psh)) - (L1 + L2)
            if over > 1e-4:
                clamps.append((f"arm_{s}", over))
            pe, pw, Du, Dl, ppole = two_bone(psh, T, L1, L2, pole, "z", sx,
                                             REST_ROT[f"upperarm_{s}"], REST_ROT[f"lowerarm_{s}"])
        if arm.rot is not None:
            space = arm.rot_space or arm.space
            Dhand = fr[space][1] @ euler_pry(*arm.rot) @ HAND_NEUTRAL[s]
        else:
            Dhand = local_delta(Dl, f"hand_{s}", wrist_rot(arm.wrist, sx))
        put(f"shoulder_def_{s}", psh, Dc @ rot_pow(Dc.T @ Du, 0.45))
        put(f"upperarm_{s}", psh, Du)
        put(f"lowerarm_{s}", pe, Dl)
        put(f"hand_{s}", pw, Dhand)
        tw = twist_angle(hand_rel(Dl, Dhand, s))
        rrl = REST_ROT[f"lowerarm_{s}"]
        for i, f in ((1, 0.33), (2, 0.66)):
            nm = f"lowerarm_twist_0{i}_{s}"
            put(nm, pe + Dl @ (REST_HEAD[nm] - REST_HEAD[f"lowerarm_{s}"]), Dl @ rrl @ Ry(f * tw) @ rrl.T)
        pole_pts[f"arm_{s}"] = pe + ppole * 0.30
        ik_arm[s] = 0.0 if use_fk else 1.0
        # ---- fingers ----
        fp = p["fingers_" + s]
        for f in R.FINGERS:
            for i in (1, 2, 3):
                nm = f"{f}_0{i}_{s}"
                par = f"hand_{s}" if i == 1 else f"{f}_0{i - 1}_{s}"
                e = np.zeros(3)
                for prm, coef in R.FINGER_TABLES[s][nm]:
                    e += float(fp.get(prm, 0.0)) * np.array(coef)
                put(nm, child(par, nm), local_delta(D[par], nm, euler_xyz_to_mat(e)))
        # ---- leg ----
        leg = p["leg_" + s]
        phip = pp + Dp @ (REST_HEAD[f"thigh_{s}"] - REST_HEAD["pelvis"])
        L1 = float(np.linalg.norm(REST_HEAD[f"calf_{s}"] - REST_HEAD[f"thigh_{s}"]))
        L2 = float(np.linalg.norm(REST_HEAD[f"foot_{s}"] - REST_HEAD[f"calf_{s}"]))
        use_fk = leg.mode == "fk" and leg.fk is not None
        if use_fk:
            fk = leg.fk
            dirv = unit(V(*fk[0]))
            rest_dir = unit(REST_HEAD[f"calf_{s}"] - REST_HEAD[f"thigh_{s}"])
            Dt = Dp @ swing(rest_dir, dirv) @ axis_angle(dirv, fk[2])
            Dcalf = local_delta(Dt, f"calf_{s}", axis_angle((-1, 0, 0), fk[1]))
            pk = phip + Dt @ (REST_HEAD[f"calf_{s}"] - REST_HEAD[f"thigh_{s}"])
            pa = pk + Dcalf @ (REST_HEAD[f"foot_{s}"] - REST_HEAD[f"calf_{s}"])
            Dfoot = local_delta(Dcalf, f"foot_{s}", euler_pry(*leg.ankle))
            pball = pa + Dfoot @ (REST_HEAD[f"ball_{s}"] - REST_HEAD[f"foot_{s}"])
            Dball = local_delta(Dfoot, f"ball_{s}", axis_angle(V(1, 0, 0), -leg.toe_bend * R.FOOT["toe_bend_deg"]))
            c, Dc2 = pa, Dfoot
            d = pa - phip
            proj = phip + d * (float((pk - phip).dot(d)) / max(float(d.dot(d)), 1e-9))
            ppole = unit(pk - proj)
            roll = dict(heel_lift=0.0, toe_lift=0.0, toe_bend=float(leg.toe_bend))
        else:
            c, Dc2, pa, Dfoot, pball, Dball = foot_model(leg, s)
            over = float(np.linalg.norm(pa - phip)) - (L1 + L2)
            if over > 1e-4:
                clamps.append((f"leg_{s}", over))
            pk, pa, Dt, Dcalf, ppole = two_bone(phip, pa, L1, L2, V(*leg.pole), "x", 1.0,
                                                REST_ROT[f"thigh_{s}"], REST_ROT[f"calf_{s}"])
            roll = dict(heel_lift=float(leg.heel_lift), toe_lift=float(leg.toe_lift), toe_bend=float(leg.toe_bend))
        put(f"hip_def_{s}", phip, Dp @ rot_pow(Dp.T @ Dt, 0.45))
        put(f"thigh_{s}", phip, Dt)
        put(f"calf_{s}", pk, Dcalf)
        put(f"foot_{s}", pa, Dfoot)
        put(f"ball_{s}", pball, Dball)
        pole_pts[f"leg_{s}"] = pk + ppole * 0.35
        ik_leg[s] = (0.0 if use_fk else 1.0, c, Dc2, roll)

    # ---- face ----
    face = p.face
    for nm in R.FACE_BONES_DRIVEN:
        par = PARENT[nm]
        e = np.zeros(3)
        l = np.zeros(3)
        for ch, d in R.FACE_TABLE.items():
            v = float(face.get(ch, 0.0))
            if v == 0.0 or nm not in d:
                continue
            r_, l_ = d[nm]
            e += v * np.array(r_)
            l += v * np.array(l_)
        put(nm, child(par, nm) + D[par] @ REST_ROT[nm] @ l, local_delta(D[par], nm, euler_xyz_to_mat(e)))

    # ---- secondary motion ----
    for i in (1, 2, 3):
        for chain, par0 in (("hair", "head"), ("cable", "spine_03")):
            nm = f"{chain}_0{i}"
            par = par0 if i == 1 else f"{chain}_0{i - 1}"
            put(nm, child(par, nm), local_delta(D[par], nm, euler_pry(*p[chain][i - 1])))

    # ---- devices and props ----
    Dlr = D["lowerarm_r"]
    base = Pn["lowerarm_r"] + Dlr @ (REST_HEAD["blade_01"] - REST_HEAD["lowerarm_r"])
    ext = Dlr @ (V(*S.ARM_DIR_R) * (S.BLADE_RETRACT * float(p.blade)))
    put("blade_01", base + ext, Dlr)
    put("blade_02", Pn["blade_01"] + Dlr @ (REST_HEAD["blade_02"] - REST_HEAD["blade_01"]), Dlr)

    def socket_world(nm):
        par = PARENT[nm]
        return child(par, nm), D[par]

    sp, sD = socket_world("socket_hand_l")
    if p.cell == "hand_l":
        put("prop_cell", sp, sD)
    elif p.cell == "hand_r":
        sp2, sD2 = socket_world("socket_hand_r")
        put("prop_cell", sp2, sD2)
    else:
        put("prop_cell", child("lowerarm_r", "prop_cell"), Dlr)
    if p.beacon == "hand_l":
        put("prop_beacon", sp, sD)
    elif p.beacon == "hand_r":
        sp2, sD2 = socket_world("socket_hand_r")
        put("prop_beacon", sp2, sD2)
    elif p.beacon == "world" and p.beacon_pos is not None:
        put("prop_beacon", V(*p.beacon_pos), Rz(p.beacon_yaw))
    else:
        put("prop_beacon", child("pelvis", "prop_beacon"), Dp)

    for b in S.BONES:
        nm = b["name"]
        if nm in W:
            continue
        par = PARENT[nm]
        put(nm, child(par, nm), D[par])

    # ---- armature-space positions / deltas ---------------------------------
    # The body is authored in root space; the root bone carries (p.root, p.root_yaw).
    PA = {"root": proot}
    DA = {"root": Droot}
    for nm in Pn:
        if nm != "root":
            PA[nm] = proot + Droot @ Pn[nm]
            DA[nm] = Droot @ D[nm]

    # ---- local (basis) transforms of the exported skeleton ----
    # Blender composes child_pose = parent_pose @ (parent_rest^-1 @ child_rest) @ basis, so
    # the basis translation is expressed in the CHILD's rest axes and must not be rotated by
    # the parent's delta:  loc = rr.T @ (D_parent.T @ (P_child - P_parent) - rest_offset).
    local = {}
    for nm in BONE_NAMES:
        par = PARENT[nm]
        rr = REST_ROT[nm]
        if par is None:
            loc = rr.T @ (PA[nm] - REST_HEAD[nm])
            rot = rr.T @ DA[nm] @ rr
        else:
            loc = rr.T @ (DA[par].T @ (PA[nm] - PA[par]) - (REST_HEAD[nm] - REST_HEAD[par]))
            rot = rr.T @ DA[par].T @ DA[nm] @ rr
        local[nm] = (loc, mat_to_quat(rot))

    # ---- control-bone keys ----
    def ctrl_world(nm, pos, delta):
        """Control-bone basis for a target given in ROOT space (pos, delta)."""
        par = R.CTRL_PARENT[nm]
        rr = R.CTRL_REST[nm]
        pA = proot + Droot @ pos
        dA = Droot @ delta
        if par is None:
            loc = rr.T @ (pA - R.CTRL_HEAD[nm])
            rot = rr.T @ dA @ rr
        else:
            # parent in armature space (the control hierarchy mirrors the solved skeleton)
            if par == "ctrl_root":
                ppos, pD, rest_par = proot, Droot, R.CTRL_HEAD[par]
            elif par in PA:
                ppos, pD, rest_par = PA[par], DA[par], REST_HEAD.get(par, R.CTRL_HEAD[par])
            else:
                raise KeyError(par)
            loc = rr.T @ (pD.T @ (pA - ppos) - (R.CTRL_HEAD[nm] - rest_par))
            rot = rr.T @ pD.T @ dA @ rr
        ctrl[nm] = (loc, mat_to_quat(rot))

    for nm in ("pelvis", "spine_01", "spine_02", "spine_03", "head"):
        ctrl["ctrl_" + nm] = local[nm]
    ctrl["ctrl_neck"] = local["neck_01"]
    ctrl["ctrl_root"] = (V(*p.root), mat_to_quat(Rz(p.root_yaw)))
    for s in ("l", "r"):
        for nm in ("clavicle", "upperarm", "lowerarm", "hand", "thigh", "calf", "foot", "ball"):
            ctrl[f"ctrl_{nm}_{s}"] = local[f"{nm}_{s}"]
        ctrl_world(f"ctrl_hand_ik_{s}", Pn[f"hand_{s}"], D[f"hand_{s}"])
        ctrl_world(f"ctrl_elbow_pole_{s}", pole_pts[f"arm_{s}"], np.eye(3))
        ikv, c, Dc2, roll = ik_leg[s]
        ctrl_world(f"ctrl_foot_ik_{s}", c, Dc2)
        ctrl_world(f"ctrl_knee_pole_{s}", pole_pts[f"leg_{s}"], np.eye(3))
        props[f"ctrl_hand_ik_{s}"] = {"ik": ik_arm[s]}
        props[f"ctrl_foot_ik_{s}"] = dict(roll, ik=ikv)
        props[f"ctrl_fingers_{s}"] = {k: float(p["fingers_" + s].get(k, 0.0)) for k in R.finger_defaults()}
    for i in (1, 2, 3):
        ctrl[f"ctrl_hair_0{i}"] = local[f"hair_0{i}"]
        ctrl[f"ctrl_cable_0{i}"] = local[f"cable_0{i}"]
    if p.beacon == "world" and p.beacon_pos is not None:
        ctrl_world("ctrl_beacon_world", Pn["prop_beacon"], D["prop_beacon"])
    else:
        ctrl_world("ctrl_beacon_world", V(*S.BEACON_DOCK), np.eye(3))
    props["ctrl_face"] = {n: float(face.get(n, 0.0)) for n, _, _, _ in S.FACE_CHANNELS}
    props["ctrl_devices"] = {"blade": float(p.blade),
                             "cell_in_hand": 1.0 if str(p.cell).startswith("hand") else 0.0,
                             "beacon_in_hand": 1.0 if str(p.beacon).startswith("hand") else 0.0,
                             "beacon_deployed": 1.0 if p.beacon == "world" else 0.0}

    # W: armature-space matrices.  P / D: root-space head positions and delta rotations
    # (the root itself is the origin with an identity delta).  local: bone-local basis keys.
    return Solved(W=W, D=D, P=Pn, local=local, ctrl=ctrl, props=props, frames=fr, clamps=clamps)


def normalize_pose(p):
    """Convert absolute hand orientations to wrist eulers (so keys blend in wrist space)."""
    p = p.copy()
    for s in ("l", "r"):
        arm = p["arm_" + s]
        if arm.rot is None:
            continue
        sol = solve(p)
        Dl, Dh = sol.D[f"lowerarm_{s}"], sol.D[f"hand_{s}"]
        rr = REST_ROT[f"hand_{s}"]
        arm.wrist = tuple(float(c) for c in wrist_from_rot(rr.T @ (Dl.T @ Dh) @ rr, _side(s)))
        arm.rot = None
        arm.rot_space = None
    return p


def bone_segments(sol, names=None):
    """List of (name, head, tail) in armature space for drawing."""
    out = []
    for nm in (names or BONE_NAMES):
        if nm not in sol.W:
            continue
        out.append((nm, sol.P[nm], sol.P[nm] + sol.D[nm] @ (REST_TAIL[nm] - REST_HEAD[nm])))
    return out


if __name__ == "__main__":
    p = Pose()
    sol = solve(p)
    err = max(float(np.abs(sol.local[nm][0]).max()) for nm in BONE_NAMES)
    print("rest max local offset", err)
    print("hand_l", np.round(sol.P["hand_l"], 4), "foot_l", np.round(sol.P["foot_l"], 4))
    q = Pose().set(arm_l=dict(hand=(0.2, -0.4, 1.4), rot=(0, 0, 0)), leg_l=dict(foot=(0.1, -0.3, 0.0), heel_lift=0.6),
                   pelvis=(0, 0, -0.1), spine=(20, 0, 0))
    sol = solve(normalize_pose(q))
    print("elbow", np.round(sol.P["lowerarm_l"], 3), "wrist", np.round(sol.P["hand_l"], 3),
          "ankle", np.round(sol.P["foot_l"], 3), "ball", np.round(sol.P["ball_l"], 3))
    print("wrist eulers", np.round(normalize_pose(q).arm_l.wrist, 2))
