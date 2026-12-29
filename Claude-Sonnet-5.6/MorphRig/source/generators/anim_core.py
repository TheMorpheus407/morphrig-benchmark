"""Pose authoring on the control rig.

A pose is a dictionary in *character space* (+X left, -Y front, +Z up, relative to the root control):

    root=(x, y, z, yaw)           pelvis=(dx, dy, dz)     pelvis_rot=(pitch, yaw, roll)
    hips_rot, spine, chest, neck, head = (pitch, yaw, roll) degrees
        pitch+ bends forward, yaw+ turns to the character's left, roll+ leans to the left
    clav_l / clav_r = (raise, forward) degrees
    hand_l / hand_r = {pos, dir, palm, space: chest|world|pelvis|head, elbow: offset}   (IK)
    arm_l / arm_r   = {upper, lower, palm, hand_dir, space}                          (FK)
    foot_l / foot_r = {pos (ankle), yaw, pitch, bank, roll, knee, toe, heel_twist, toe_twist}
    leg_l / leg_r   = {upper, lower, foot_pitch}                                      (FK)
    fingers_l / fingers_r = {curl, thumb, index, middle, ring, pinky, spread, thumb_out}
    face = {control: value}       eyes = (yaw, pitch) or eyes_l / eyes_r
    blade = 0..1                  cell = {hold, place, world}  beacon = {hold, place, world, rot}
    pony = [(pitch, yaw, roll)] * 3
"""
import copy
import math
import bpy
from mathutils import Vector, Matrix, Quaternion, Euler

from mg_params import J, FPS
from mg_skeleton import mx
import mg_rig

DEG = math.pi / 180.0
TORSO_SPLIT = (0.30, 0.35, 0.35)
WRIST_LIMIT = 80.0          # degrees of forearm/hand twist the wrist may take


def V(*a):
    return Vector(a)


def rot(p=0.0, y=0.0, r=0.0):
    """Character space rotation from (pitch, yaw, roll) in degrees."""
    return (Matrix.Rotation(y * DEG, 3, "Z") @ Matrix.Rotation(p * DEG, 3, "X") @ Matrix.Rotation(r * DEG, 3, "Y"))


def frame_yz(y, z):
    """Rotation matrix whose columns are bone X, Y, Z for a given bone direction and Z hint."""
    y = Vector(y).normalized()
    z = Vector(z)
    z = z - y * z.dot(y)
    if z.length < 1e-6:
        z = Vector((0, 0, 1)) - y * y.z
        if z.length < 1e-6:
            z = Vector((1, 0, 0))
    z.normalize()
    x = y.cross(z).normalized()
    return Matrix((x, y, z)).transposed()


def merge(base, over):
    """A new pose: `base` (never modified) with the entries of `over` applied."""
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "face":
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    # an explicit FK arm/leg replaces the IK spec and vice versa
    for side in ("l", "r"):
        for ik, fk in (("hand_" + side, "arm_" + side), ("foot_" + side, "leg_" + side)):
            if ik in over:
                out.pop(fk, None)
            elif fk in over:
                out.pop(ik, None)
    return out


def mirror_pose(p):
    """Left/right mirrored copy of a pose."""
    def mv(v):
        return (-v[0],) + tuple(v[1:])

    def mr(v):
        return (v[0], -v[1], -v[2])

    out = {}
    for k, v in p.items():
        k2 = k
        if k.endswith("_l"):
            k2 = k[:-2] + "_r"
        elif k.endswith("_r"):
            k2 = k[:-2] + "_l"
        if k in ("pelvis",):
            v = mv(v)
        elif k in ("pelvis_rot", "hips_rot", "spine", "chest", "neck", "head"):
            v = mr(v)
        elif k == "root":
            v = (-v[0], v[1], v[2], -v[3])
        elif isinstance(v, dict) and k.startswith(("hand_", "arm_", "foot_", "leg_")):
            v = dict(v)
            for kk in ("pos", "dir", "palm", "elbow", "knee", "upper", "lower", "hand_dir"):
                if kk in v and v[kk] is not None:
                    v[kk] = mv(v[kk])
            for kk in ("yaw", "bank"):
                if kk in v:
                    v[kk] = -v[kk]
        elif k == "eyes":
            v = (-v[0], v[1])
        elif k == "face":
            v2 = {}
            for n, x in v.items():
                if n.endswith("_L"):
                    n = n[:-2] + "_R"
                elif n.endswith("_R"):
                    n = n[:-2] + "_L"
                v2[n] = x
            v = v2
        out[k2] = v
    return out


def swing_twist_y(q):
    """Twist about the local Y axis in degrees."""
    if q.w < 0:
        q = -q
    return math.degrees(2 * math.atan2(q.y, q.w))


def limit_twist(rel):
    """Clamp the twist (about the hand's own axis) of a wrist rotation to WRIST_LIMIT."""
    tw = swing_twist_y(rel)
    if abs(tw) <= WRIST_LIMIT:
        return rel
    excess = tw - math.copysign(WRIST_LIMIT, tw)
    return rel @ Quaternion((0, 1, 0), -excess * DEG)


def bridge_wrist(solved_wrist, frames, max_rate=35.0):
    """Make the forearm-relative hand rotation continuous over a clip.

    Frames that ask for more than the wrist can give, or for a faster turn than `max_rate` degrees per
    frame, are interpolated between the neighbouring feasible frames."""
    n = len(solved_wrist)
    rel = [w[1] for w in solved_wrist]
    good = [False] * n
    last = 0
    rel[0] = limit_twist(rel[0])
    rel[n - 1] = limit_twist(rel[n - 1])
    good[0] = good[n - 1] = True
    for i in range(1, n - 1):
        if abs(swing_twist_y(rel[i])) > WRIST_LIMIT:
            continue
        dot = abs(rel[i].dot(rel[last]))
        turn = math.degrees(2 * math.acos(min(1.0, dot)))
        if turn <= max_rate * max(1, frames[i] - frames[last]):
            good[i] = True
            last = i
    def split(q):
        angle = swing_twist_y(q)
        return q @ Quaternion((0, 1, 0), -angle * DEG), angle

    lo = 0
    for i in range(1, n):
        if good[i]:
            if i - lo > 1:
                # swing and twist are bridged separately: the twist moves linearly inside its range
                (sa, ta), (sb, tb) = split(rel[lo]), split(rel[i])
                sb.make_compatible(sa)
                for k in range(lo + 1, i):
                    t = (frames[k] - frames[lo]) / (frames[i] - frames[lo])
                    rel[k] = sa.slerp(sb, t) @ Quaternion((0, 1, 0), (ta + (tb - ta) * t) * DEG)
            lo = i
    return rel


class Posing:
    """Converts pose dictionaries into control-bone channel values."""

    def __init__(self, rig):
        self.rig = rig
        self.rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
        self.head = {b.name: b.head_local.copy() for b in rig.data.bones}
        self.forced_swivel = None              # per-side swivel angle to apply instead of optimising
        self.last_swivel = {}                  # per-side candidate list of the last solved pose
        self.last_wrist = {}                   # per-side (neutral, requested relative rotation, position)
        self.arm = {s: self._arm_rest(s) for s in ("l", "r")}

    def _arm_rest(self, side):
        """Rest data needed to reproduce Blender's two-bone pole IK analytically."""
        ub, fb, hb = "ORG_upperarm_" + side, "ORG_lowerarm_" + side, "ORG_hand_" + side
        S0, E0, W0 = self.head[ub], self.head[fb], self.head[hb]
        a0 = (W0 - S0).normalized()
        pole0 = self.head["CTRL_elbow_pole_" + side] - S0
        pole0 = (pole0 - a0 * pole0.dot(a0)).normalized()
        elbow0 = E0 - S0
        elbow0 = (elbow0 - a0 * elbow0.dot(a0)).normalized()
        off = math.atan2(pole0.cross(elbow0).dot(a0), pole0.dot(elbow0))
        u0, f0 = (E0 - S0).normalized(), (W0 - E0).normalized()
        n0 = u0.cross(f0).normalized()
        frame = self._frame(f0, n0)
        return dict(L1=(E0 - S0).length, L2=(W0 - E0).length, off=off,
                    fore_local=frame.inverted() @ self.rest[fb].to_3x3(),
                    hand_rel=self.rest[fb].to_3x3().inverted() @ self.rest[hb].to_3x3())

    @staticmethod
    def _frame(y, z):
        x = y.cross(z).normalized()
        z2 = x.cross(y).normalized()
        return Matrix((x, y, z2)).transposed()

    def solve_arm(self, side, S, W, hint):
        """Elbow position and forearm orientation for shoulder S, wrist W and pole direction `hint`."""
        A = self.arm[side]
        L1, L2 = A["L1"], A["L2"]
        d = (W - S).length
        d = max(abs(L1 - L2) + 1e-4, min(L1 + L2 - 1e-4, d))
        a = (W - S).normalized()
        ca = max(-1.0, min(1.0, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)))
        sa = math.sqrt(max(0.0, 1 - ca * ca))
        q = Matrix.Rotation(A["off"], 3, a) @ hint
        E = S + (a * ca + q * sa) * L1
        u = (E - S).normalized()
        f = (S + a * d - E).normalized()
        n = u.cross(f)
        if n.length < 1e-6:
            n = a.cross(q)
        n.normalize()
        return E, self._frame(f, n) @ A["fore_local"], self._frame(u, n)

    def natural_elbow(self, side, S, W, hand_R, hint, chest_delta):
        """Swivel the elbow around the shoulder-wrist axis so the wrist stays anatomically plausible.

        The choice depends only on the pose (so clips that share a pose connect exactly); temporal
        smoothing is applied by write_action."""
        sx = 1 if side == "l" else -1
        a = (W - S).normalized()
        inv = chest_delta.inverted()
        if self.forced_swivel and side in self.forced_swivel:
            return Matrix.Rotation(self.forced_swivel[side] * DEG, 3, a) @ hint

        def cost(deg):
            h = Matrix.Rotation(deg * DEG, 3, a) @ hint
            E, Rf, Ru = self.solve_arm(side, S, W, h)
            neutral = Rf @ self.arm[side]["hand_rel"]
            tw = swing_twist_y((neutral.inverted() @ hand_R).to_quaternion())
            c = 4.0 * max(0.0, abs(tw) - 45.0) ** 2 + 0.03 * tw * tw + (deg / 40.0) ** 2 * 170
            if E.z < 0.052:                       # elbows never sink into the floor
                c += 400000 * (0.052 - E.z)
            e = inv @ E
            if 1.0 < e.z < 1.55 and e.y < -0.02 and e.x * sx < 0.13 and e.x * sx < (inv @ S).x * sx - 0.06:
                c += 24000 * (0.13 - e.x * sx)        # elbow folding across the front of the chest
            if 1.0 < e.z < 1.47 and -0.13 < e.y < 0.12:
                inside = 0.145 - e.x * sx
                if inside > 0:
                    c += 30000 * inside
            # the forearm between elbow and wrist stays out of the trunk (elliptical cross section)
            w = inv @ (S + a * min((W - S).length, self.arm[side]["L1"] + self.arm[side]["L2"]))
            for t in (0.3, 0.55, 0.8):
                p = e.lerp(w, t)
                skull = (p - Vector((0.0, -0.005, 1.675))).length
                if skull < 0.135:                  # and clear of the head
                    c += 90000 * (0.135 - skull)
                if 1.0 < p.z < 1.45:
                    rx, ry = (0.165, 0.130) if p.z > 1.22 else (0.150, 0.120)
                    q = math.sqrt((p.x / rx) ** 2 + ((p.y - 0.005) / ry) ** 2)
                    if q < 1.0:
                        c += 22000 * (1.0 - q) * ry * 10
            return c, Ru.to_quaternion()

        cands = [(d,) + cost(d) for d in range(-180, 180, 8)]
        self.last_swivel[side] = cands
        best = min(cands, key=lambda t: t[1])[0]
        return Matrix.Rotation(best * DEG, 3, a) @ hint

    def rel(self, name, parent):
        return self.rest[parent].inverted() @ self.rest[name]

    def child(self, parent_m, parent, name, basis=Matrix.Identity(4)):
        return parent_m @ self.rel(name, parent) @ basis

    def local_rot(self, name, R):
        """basis quaternion applying character-space rotation R about the bone's rest frame."""
        r = self.rest[name].to_3x3()
        return (r.inverted() @ R @ r).to_quaternion()

    def local_loc(self, name, offset):
        return self.rest[name].to_3x3().inverted() @ Vector(offset)

    # -------------------------------------------------------------- torso forward kinematics
    def torso(self, pose, out):
        I4 = Matrix.Identity(4)
        root = pose.get("root", (0, 0, 0, 0))
        out["CTRL_root"] = dict(loc=self.local_loc("CTRL_root", root[:3]),
                                rot=self.local_rot("CTRL_root", rot(0, root[3], 0)))
        pel = pose.get("pelvis", (0, 0, 0))
        prot = rot(*pose.get("pelvis_rot", (0, 0, 0)))
        basis = prot.copy()
        r = self.rest["CTRL_pelvis"].to_3x3()
        bq = (r.inverted() @ prot @ r).to_4x4()
        bloc = self.local_loc("CTRL_pelvis", pel)
        out["CTRL_pelvis"] = dict(loc=bloc, rot=bq.to_quaternion())
        M = {}
        M["CTRL_pelvis"] = self.rest["CTRL_pelvis"] @ Matrix.Translation(bloc) @ bq

        def chain(name, parent, q):
            out[name] = dict(rot=q)
            M[name] = self.child(M[parent], parent, name, q.to_matrix().to_4x4())

        chain("CTRL_hips", "CTRL_pelvis", self.local_rot("CTRL_hips", rot(*pose.get("hips_rot", (0, 0, 0)))))
        sp = pose.get("spine", (0, 0, 0))
        ch = pose.get("chest", (0, 0, 0))
        parent = "CTRL_pelvis"
        for i, name in enumerate(("CTRL_spine_01", "CTRL_spine_02", "CTRL_spine_03")):
            f = TORSO_SPLIT[i]
            R = rot(sp[0] * f + (ch[0] if i == 2 else 0), sp[1] * f + (ch[1] if i == 2 else 0),
                    sp[2] * f + (ch[2] if i == 2 else 0))
            chain(name, parent, self.local_rot(name, R))
            parent = name
        chain("CTRL_neck", "CTRL_spine_03", self.local_rot("CTRL_neck", rot(*pose.get("neck", (0, 0, 0)))))
        chain("CTRL_head", "CTRL_neck", self.local_rot("CTRL_head", rot(*pose.get("head", (0, 0, 0)))))
        for side, sx in (("l", 1), ("r", -1)):
            raise_, fwd = pose.get("clav_" + side, (0, 0))
            R = Matrix.Rotation(-sx * raise_ * DEG, 3, "Y") @ Matrix.Rotation(-sx * fwd * DEG, 3, "Z")
            chain("CTRL_clavicle_" + side, "CTRL_spine_03", self.local_rot("CTRL_clavicle_" + side, R))
        return M

    def delta(self, M, name):
        return M[name] @ self.rest[name].inverted()

    def space_matrix(self, M, space):
        if space == "chest":
            return self.delta(M, "CTRL_spine_03")
        if space == "pelvis":
            return self.delta(M, "CTRL_hips")
        if space == "head":
            return self.delta(M, "CTRL_head")
        return Matrix.Identity(4)

    # -------------------------------------------------------------- limbs
    def ik_bone(self, name, pos, R):
        """Control parented to the root: basis so that it sits at pos with rotation matrix R (columns)."""
        rest = self.rest[name]
        T = R.to_4x4()
        T.translation = Vector(pos)
        basis = rest.inverted() @ T
        return dict(loc=basis.to_translation(), rot=basis.to_quaternion())

    def hand_ik(self, M, pose, side, spec, out):
        sx = 1 if side == "l" else -1
        S = self.space_matrix(M, spec.get("space", "chest"))
        pos = S @ Vector(spec["pos"])
        R3 = S.to_3x3()
        d = R3 @ Vector(spec.get("dir", (sx * 0.1, -0.1, -1.0)))
        n = R3 @ Vector(spec.get("palm", (-sx, 0, 0)))
        R = frame_yz(d, n)
        shoulder = self.child(M["CTRL_clavicle_" + side], "CTRL_clavicle_" + side,
                              "CTRL_upperarm_fk_" + side).translation
        # a wrist almost on top of the shoulder makes two-bone IK undefined: keep a minimum reach
        reach = pos - shoulder
        if reach.length < 0.17:
            fallback = self.delta(M, "CTRL_spine_03").to_3x3() @ Vector((sx * 0.6, -0.8, -0.2))
            pos = shoulder + (reach if reach.length > 1e-4 else fallback).normalized() * 0.17
        out["CTRL_hand_ik_" + side] = self.ik_bone("CTRL_hand_ik_" + side, pos, R)
        # elbow pole
        chest = self.delta(M, "CTRL_spine_03").to_3x3()
        hint = chest @ Vector(spec.get("elbow", (sx * 0.35, 0.75, -0.35)))
        axis = (pos - shoulder).normalized()
        hint = hint - axis * hint.dot(axis)
        if hint.length < 0.08:
            hint = chest @ Vector((sx * 0.7, 0.4, -0.6))
            hint = hint - axis * hint.dot(axis)
        hint.normalize()
        if not spec.get("exact_elbow"):
            hint = self.natural_elbow(side, shoulder, pos, R, hint, self.delta(M, "CTRL_spine_03"))
        # anatomical safety net: keep the finger direction, limit the wrist twist against the forearm
        _, Rf, _ = self.solve_arm(side, shoulder, pos, hint)
        neutral = (Rf @ self.arm[side]["hand_rel"]).to_quaternion()
        rel = neutral.inverted() @ R.to_quaternion()
        self.last_wrist[side] = (neutral, rel, pos.copy())
        rel = limit_twist(rel)
        out["CTRL_hand_ik_" + side] = self.ik_bone("CTRL_hand_ik_" + side, pos, (neutral @ rel).to_matrix())
        pole = (shoulder + pos) * 0.5 + hint * 0.55
        name = "CTRL_elbow_pole_" + side
        out[name] = dict(loc=self.rest[name].to_3x3().inverted() @ (pole - self.head[name]))
        out.setdefault("CTRL_hand_" + side, {})["ik_fk"] = 1.0

    def hand_fk(self, M, pose, side, spec, out):
        sx = 1 if side == "l" else -1
        space = spec.get("space", "chest")
        R3 = self.space_matrix(M, space).to_3x3()
        cd = self.delta(M, "CTRL_spine_03").to_3x3()
        parent = "CTRL_clavicle_" + side
        pm = M[parent]
        chain = (("CTRL_upperarm_fk_" + side, spec.get("upper", (sx * 0.12, 0.02, -1))),
                 ("CTRL_lowerarm_fk_" + side, spec.get("lower", (sx * 0.08, -0.25, -0.97))))
        matrices = {}
        for name, direction in chain:
            d = (R3 @ Vector(direction)).normalized()
            base = self.child(pm, parent, name)
            cur = base.to_3x3()
            swing = cur.col[1].normalized().rotation_difference(d).to_matrix()
            desired = swing @ cur
            q = (cur.inverted() @ desired).to_quaternion()
            twist = spec.get("twist_" + name.split("_")[1], 0.0)
            if twist:
                q = q @ Quaternion((0, 1, 0), twist * DEG * sx)
            out[name] = dict(rot=q)
            pm = base @ q.to_matrix().to_4x4()
            matrices[name] = pm
            parent = name
        # hand
        name = "CTRL_hand_fk_" + side
        base = self.child(pm, parent, name)
        hd = spec.get("hand_dir")
        if hd is None:
            d = pm.to_3x3().col[1]
        else:
            d = R3 @ Vector(hd)
        n = R3 @ Vector(spec.get("palm", (-sx, 0, 0)))
        desired = frame_yz(d, n)
        q = (base.to_3x3().inverted() @ desired).to_quaternion()
        out[name] = dict(rot=q)
        out.setdefault("CTRL_hand_" + side, {})["ik_fk"] = 0.0

    def default_knee(self, M, side, yaw):
        """Knees point where the belly faces (pelvis forward), tempered by the foot's heading."""
        sx = 1 if side == "l" else -1
        belly = self.delta(M, "CTRL_hips").to_3x3() @ Vector((sx * 0.07, -1.0, 0.0))
        heading = rot(0, yaw * 0.75, 0) @ Vector((sx * 0.06, -1.0, 0.0))
        upright = max(0.0, min(1.0, (self.delta(M, "CTRL_hips").to_3x3() @ Vector((0, 0, 1))).z))
        return (belly * (1.0 - 0.55 * upright) + heading * (0.55 * upright)).normalized()

    def foot_ik(self, M, pose, side, spec, out):
        sx = 1 if side == "l" else -1
        pos = Vector(spec.get("pos", (sx * 0.105, 0.02, J["foot"].z)))
        yaw, pitch, bank = spec.get("yaw", sx * 6.0), spec.get("pitch", 0.0), spec.get("bank", 0.0)
        R = rot(pitch, yaw, bank) @ self.rest["CTRL_foot_ik_" + side].to_3x3()
        out["CTRL_foot_ik_" + side] = self.ik_bone("CTRL_foot_ik_" + side, pos, R)
        d = out["CTRL_foot_ik_" + side]
        d["ik_fk"] = 1.0
        d["roll"] = spec.get("roll", 0.0)
        d["toe_bend"] = spec.get("toe", 0.0)
        d["heel_twist"] = spec.get("heel_twist", 0.0)
        d["toe_twist"] = spec.get("toe_twist", 0.0)
        # knee pole: in front of the leg, following the foot yaw
        hips_delta = self.delta(M, "CTRL_hips")
        hip_pos = hips_delta @ mx(J["thigh"], side)
        hint = spec.get("knee")
        fwd = Vector(hint) if hint is not None and Vector(hint).length > 0.05 else self.default_knee(M, side, yaw)
        axis = pos - hip_pos
        if axis.length > 1e-4:
            axis.normalize()
            fwd = fwd - axis * fwd.dot(axis)
        if fwd.length < 0.2:
            # leg pointing along the hint: take the pelvis' own up axis as a stable second choice
            fwd = hips_delta.to_3x3() @ Vector((0.0, -0.3, 1.0))
            fwd = fwd - axis * fwd.dot(axis)
        pole = (hip_pos + pos) * 0.5 + fwd.normalized() * 0.6
        name = "CTRL_knee_pole_" + side
        out[name] = dict(loc=self.rest[name].to_3x3().inverted() @ (pole - self.head[name]))

    def foot_fk(self, M, pose, side, spec, out):
        sx = 1 if side == "l" else -1
        parent = "CTRL_hips"
        R3 = self.space_matrix(M, spec.get("space", "pelvis")).to_3x3()
        # CTRL_thigh_fk hangs from ORG_pelvis which follows CTRL_hips
        base_parent = M["CTRL_hips"] @ self.rest["CTRL_hips"].inverted()
        pm = None
        for i, (name, key, default) in enumerate((("CTRL_thigh_fk_" + side, "upper", (0, 0, -1)),
                                                  ("CTRL_calf_fk_" + side, "lower", (0, 0.1, -1)))):
            base = (base_parent @ self.rest[name]) if pm is None else pm @ self.rel(name, parent)
            d = (R3 @ Vector(spec.get(key, default))).normalized()
            cur = base.to_3x3()
            swing = cur.col[1].normalized().rotation_difference(d).to_matrix()
            q = (cur.inverted() @ (swing @ cur)).to_quaternion()
            out[name] = dict(rot=q)
            pm = base @ q.to_matrix().to_4x4()
            parent = name
        name = "CTRL_foot_fk_" + side
        base = pm @ self.rel(name, parent)
        q = Quaternion((1, 0, 0), spec.get("foot_pitch", 0.0) * DEG)
        out[name] = dict(rot=q)
        out["CTRL_toe_fk_" + side] = dict(rot=Quaternion((1, 0, 0), spec.get("toe", 0.0) * DEG))
        out.setdefault("CTRL_foot_ik_" + side, {})["ik_fk"] = 0.0

    # -------------------------------------------------------------- whole pose
    def solve(self, pose):
        out = {}
        M = self.torso(pose, out)
        for side in ("l", "r"):
            if "arm_" + side in pose:
                self.hand_fk(M, pose, side, pose["arm_" + side], out)
            elif "hand_" + side in pose:
                self.hand_ik(M, pose, side, pose["hand_" + side], out)
            if "leg_" + side in pose:
                self.foot_fk(M, pose, side, pose["leg_" + side], out)
            elif "foot_" + side in pose:
                self.foot_ik(M, pose, side, pose["foot_" + side], out)
            fg = pose.get("fingers_" + side, {})
            h = out.setdefault("CTRL_hand_" + side, {})
            h["curl"] = fg.get("curl", 0.2)
            for n in ("thumb", "index", "middle", "ring", "pinky"):
                h["curl_" + n] = fg.get(n, 0.0)
            h["spread"] = fg.get("spread", 0.0)
            h["thumb_out"] = fg.get("thumb_out", 0.0)
        face = out.setdefault("CTRL_face", {})
        for name in mg_rig.FACE_PROPS:
            face[name] = 0.0
        for name, value in pose.get("face", {}).items():
            if name not in face:
                raise KeyError("unknown face control " + name)
            face[name] = value
        eyes = pose.get("eyes", (0, 0))
        el = pose.get("eyes_l", eyes)
        er = pose.get("eyes_r", eyes)
        face["eye_yaw_L"], face["eye_pitch_L"] = el
        face["eye_yaw_R"], face["eye_pitch_R"] = er
        face["look_target"] = pose.get("eye_look", 0.0)
        out["CTRL_head"]["look_at"] = pose.get("head_look", 0.0)
        look = Vector(pose.get("look", (0, -1.4, 1.668)))
        out["CTRL_look"] = dict(loc=self.rest["CTRL_look"].to_3x3().inverted() @ (look - self.head["CTRL_look"]))
        out["CTRL_blade"] = dict(deploy=pose.get("blade", 0.0))
        for prop, ctrl in (("cell", "CTRL_cell"), ("beacon", "CTRL_beacon")):
            st = pose.get(prop, {})
            # an attachment is on or off: a half value would draw the prop part of the way back to where it is carried
            place = 1.0 if st.get("place", 0.0) > 0.5 else 0.0
            hold = 1.0 if st.get("hold", 0.0) >= 0.5 and not place else 0.0
            out[ctrl] = dict(hold=hold, place=place)
            wname = ctrl + "_world"
            if "world" in st:
                R = rot(*st.get("world_rot", (0, 0, 0))) @ self.rest[wname].to_3x3()
                out[wname] = self.ik_bone(wname, st["world"], R)
            else:
                out[wname] = dict(loc=Vector((0, 0, 0)), rot=Quaternion((1, 0, 0, 0)))
        grip = pose.get("grip")
        if grip is not None:
            out["CTRL_grip_l"] = dict(loc=Vector(grip["loc"]), rot=Quaternion(grip["rot"]))
        else:
            out["CTRL_grip_l"] = dict(loc=Vector((0, 0, 0)), rot=Quaternion((1, 0, 0, 0)))
        pony = pose.get("pony", [(0, 0, 0)] * 3)
        for i, r_ in enumerate(pony):
            name = "CTRL_pony_0%d" % (i + 1)
            out[name] = dict(rot=self.local_rot(name, rot(*r_)))
        return out


# ------------------------------------------------------------------ actions
def new_action(obj, name):
    old = bpy.data.actions.get(name)
    if old:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    slot = act.slots.new(id_type="OBJECT", name=obj.name)
    layer = act.layers.new("Layer")
    strip = layer.strips.new(type="KEYFRAME")
    cb = strip.channelbag(slot, ensure=True)
    return act, slot, cb


def assign(obj, act, slot):
    if obj.animation_data is None:
        obj.animation_data_create()
    obj.animation_data.action = act
    obj.animation_data.action_slot = slot


def fill_curve(cb, path, index, frames, values, interps, group=None):
    fc = cb.fcurves.new(path, index=index) if index >= 0 else cb.fcurves.new(path)
    n = len(frames)
    fc.keyframe_points.add(n)
    for k, (f, v) in enumerate(zip(frames, values)):
        kp = fc.keyframe_points[k]
        kp.co = (f, v)
        mode, easing = interps[k]
        kp.interpolation = mode
        if easing:
            kp.easing = easing
        kp.handle_left_type = "AUTO_CLAMPED"
        kp.handle_right_type = "AUTO_CLAMPED"
    fc.update()
    return fc


EASE = {
    None: ("BEZIER", None), "auto": ("BEZIER", None), "linear": ("LINEAR", None),
    "in": ("QUAD", "EASE_IN"), "out": ("QUAD", "EASE_OUT"), "inout": ("SINE", "EASE_IN_OUT"),
    "snap": ("CUBIC", "EASE_IN"), "settle": ("CUBIC", "EASE_OUT"), "accel": ("CUBIC", "EASE_IN"),
    "hold": ("CONSTANT", None),
}


def rdp(frames, values, tol):
    """Indices kept by Ramer-Douglas-Peucker for a piecewise linear curve."""
    keep = {0, len(frames) - 1}
    stack = [(0, len(frames) - 1)]
    while stack:
        a, b = stack.pop()
        worst, wi = 0.0, None
        for i in range(a + 1, b):
            t = (frames[i] - frames[a]) / (frames[b] - frames[a])
            d = abs(values[i] - (values[a] + (values[b] - values[a]) * t))
            if d > worst:
                worst, wi = d, i
        if worst > tol:
            keep.add(wi)
            stack.append((a, wi))
            stack.append((wi, b))
    return sorted(keep)


def swivel_path(cands, frames, rate=18.0, weight=12.0, max_turn=40.0):
    """Dynamic programme over per-frame swivel candidates [(deg, pose cost, upper arm quaternion)].

    Trades anatomical cost against the upper arm turning faster than `rate` degrees per frame and never
    allows more than `max_turn` per frame, so the elbow cannot jump. The end frames are pinned to their
    pose-only optimum so clips that share a pose connect exactly."""
    n = len(cands)
    ends = {0: min(cands[0], key=lambda t: t[1])[0], n - 1: min(cands[n - 1], key=lambda t: t[1])[0]}

    def turn(a, b):
        dot = abs(a.w * b.w + a.x * b.x + a.y * b.y + a.z * b.z)
        return math.degrees(2 * math.acos(min(1.0, dot)))

    def allowed(i):
        if i in ends:
            return [t for t in cands[i] if t[0] == ends[i]]
        return cands[i]

    prev = [(t[1], [t[0]], t[2]) for t in allowed(0)]
    for i in range(1, n):
        dt = max(1, frames[i] - frames[i - 1])
        cur = []
        for d, c, q in allowed(i):
            best = None
            closest = None
            for total, path, pq in prev:
                ang = turn(q, pq) / dt
                if ang > max_turn:
                    if closest is None or ang < closest[0]:
                        closest = (ang, total, path)
                    continue
                step = total + weight * max(0.0, ang - rate) ** 2 + 0.4 * ang
                if best is None or step < best[0]:
                    best = (step, path)
            if best is None:
                # unreachable within the limit: keep it only as an expensive last resort
                best = (closest[1] + 1e6 + 1e4 * closest[0], closest[2])
            cur.append((best[0] + c, best[1] + [d], q))
        prev = cur
    return min(prev, key=lambda t: t[0])[1]


def solve_keys(posing, keys, loop):
    """Solve all poses, choosing elbow swivels that are anatomically plausible and continuous."""
    posing.forced_swivel = None
    raw, solved = [], []
    for f, p, e in keys:
        posing.last_swivel = {}
        solved.append((f, posing.solve(p), e))
        raw.append(dict(posing.last_swivel))
    n = len(keys)
    if n < 3:
        return solved
    frames = [f for f, _, _ in keys]
    paths = {}
    for side in ("l", "r"):
        cands = [r.get(side) for r in raw]
        if all(c is not None for c in cands):
            paths[side] = swivel_path(cands, frames)
    out = []
    wrists = {"l": [], "r": []}
    for i, (f, p, e) in enumerate(keys):
        posing.forced_swivel = {side: path[i] for side, path in paths.items()}
        posing.last_wrist = {}
        out.append((f, posing.solve(p), e))
        for side in wrists:
            wrists[side].append(posing.last_wrist.get(side))
    posing.forced_swivel = None
    for side, seq in wrists.items():
        if any(w is None for w in seq):
            continue
        rel = bridge_wrist(seq, frames)
        name = "CTRL_hand_ik_" + side
        for (f, sol, e), (neutral, _, pos), r in zip(out, seq, rel):
            sol[name] = dict(sol[name], **posing.ik_bone(name, pos, (neutral @ r).to_matrix()))
    return out


def write_action(posing, rig, name, keys, loop=False, last_frame=None, decimate=False):
    """keys: list of (frame, pose, ease-to-next). Returns (action, slot).

    decimate=True is for densely sampled (linear) curves: keys that lie on a straight line within a
    tight tolerance are removed, leaving sparse editable curves."""
    solved = solve_keys(posing, keys, loop)
    act, slot, cb = new_action(rig, name)
    channels = {}
    bones = []
    for _, sol, _ in solved:
        for b, d in sol.items():
            for k in d:
                if (b, k) not in channels:
                    channels[(b, k)] = True
    frames = [f for f, _, _ in solved]
    interps = [EASE[e] for _, _, e in solved]

    def curve(path, index, col, tol):
        if max(col) - min(col) < 1e-6:
            # constant channel: one key, so switching actions never leaves stale values behind
            fill_curve(cb, path, index, frames[:1], col[:1], interps[:1])
            return
        if decimate and len(frames) > 2:
            ids = rdp(frames, col, tol)
            fill_curve(cb, path, index, [frames[i] for i in ids], [col[i] for i in ids], [interps[i] for i in ids])
        else:
            fill_curve(cb, path, index, frames, col, interps)
    for (bone, key) in channels:
        values = []
        prev = None
        for f, sol, _ in solved:
            v = sol.get(bone, {}).get(key)
            if v is None:
                v = prev
            values.append(v)
            prev = v
        first = next(v for v in values if v is not None)
        values = [first if v is None else v for v in values]
        base = 'pose.bones["%s"]' % bone
        if key == "loc":
            for i in range(3):
                curve(base + ".location", i, [v[i] for v in values], 0.00035)
        elif key == "rot":
            qs = []
            last = None
            for v in values:
                q = v.copy()
                if last is not None:
                    q.make_compatible(last)
                qs.append(q)
                last = q
            for i in range(4):
                curve(base + ".rotation_quaternion", i, [q[i] for q in qs], 0.0009)
        else:
            col = [float(v) for v in values]
            curve(base + '["%s"]' % key, -1, col, 0.12 if key in ("roll", "toe_bend") else 0.004)
    act.frame_start = 0
    act.frame_end = frames[-1] if last_frame is None else last_frame
    act.use_frame_range = True
    act.use_cyclic = loop
    return act, slot


def reset_rig(rig):
    """Back to rest pose with default control values."""
    for pb in rig.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        if pb.rotation_mode == "XYZ" and not pb.name.startswith("MCH"):
            pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)
        for k in list(pb.keys()):
            if k in ("_RNA_UI",):
                continue
            default = 1.0 if k == "ik_fk" else 0.0
            try:
                pb[k] = default
            except Exception:
                pass
