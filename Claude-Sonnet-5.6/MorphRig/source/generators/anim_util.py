"""Pose interpolation and world-space footstep planning used by the hand-keyed clips."""
import copy
import math
from mathutils import Vector, Quaternion

from anim_core import rot, merge, frame_yz
from anim_poses import ANKLE
from anim_clip import Clip, sstep, lerp

ZERO_DEFAULT = ("face",)


STICKY = ("world", "world_rot", "grip")     # values that must not fade towards zero when absent


def blend(a, b, t):
    """Recursive linear blend of two pose dictionaries."""
    if isinstance(a, dict) or isinstance(b, dict):
        a = a or {}
        b = b or {}
        out = {}
        for k in set(a) | set(b):
            va, vb = a.get(k), b.get(k)
            if k in STICKY:
                va = vb if va is None else va
                vb = va if vb is None else vb
            if va is None:
                va = 0.0 if isinstance(vb, (int, float)) else (tuple(0.0 for _ in vb) if isinstance(vb, tuple) else vb)
            if vb is None:
                vb = 0.0 if isinstance(va, (int, float)) else (tuple(0.0 for _ in va) if isinstance(va, tuple) else va)
            out[k] = blend(va, vb, t)
        return out
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a + (b - a) * t
    if isinstance(a, (tuple, list)):
        return type(a)(blend(x, y, t) for x, y in zip(a, b))
    return a if t < 0.5 else b


def smooth_t(kind, t):
    if kind in (None, "auto", "inout"):
        return t * t * (3 - 2 * t)
    if kind == "linear":
        return t
    if kind in ("in", "accel", "snap"):
        return t * t
    if kind in ("out", "settle"):
        return 1 - (1 - t) ** 2
    if kind == "hold":
        return 0.0
    raise ValueError(kind)


_POSING = None


def set_posing(posing):
    """Needed to convert hand targets between spaces while interpolating."""
    global _POSING
    _POSING = posing


def to_world_hand(pose, side):
    """The pose's IK hand target expressed in root space."""
    spec = dict(pose["hand_" + side])
    space = spec.get("space", "chest")
    if space == "world":
        return spec
    M = _POSING.torso(pose, {})
    S = _POSING.space_matrix(M, space)
    R = S.to_3x3()
    sx = 1 if side == "l" else -1
    spec["pos"] = tuple(S @ Vector(spec["pos"]))
    spec["dir"] = tuple(R @ Vector(spec.get("dir", (sx * 0.1, -0.1, -1.0))))
    spec["palm"] = tuple(R @ Vector(spec.get("palm", (-sx, 0, 0))))
    if "elbow" in spec:
        chest = _POSING.delta(M, "CTRL_spine_03").to_3x3()
        spec["elbow"] = tuple(spec["elbow"])
    spec["space"] = "world"
    return spec


def blend_hand(a, b, t):
    """Positions blend linearly, hand orientation spherically (never through a degenerate frame)."""
    out = blend({k: v for k, v in a.items() if k not in ("dir", "palm", "space")},
                {k: v for k, v in b.items() if k not in ("dir", "palm", "space")}, t)
    qa = frame_yz(a.get("dir", (0, -0.1, -1)), a.get("palm", (-1, 0, 0))).to_quaternion()
    qb = frame_yz(b.get("dir", (0, -0.1, -1)), b.get("palm", (-1, 0, 0))).to_quaternion()
    qb.make_compatible(qa)
    m = qa.slerp(qb, t).to_matrix()
    out["dir"] = tuple(m.col[1])
    out["palm"] = tuple(m.col[2])
    out["space"] = a.get("space", "chest")
    return out


def blend_pose(a, b, t):
    out = blend({k: v for k, v in a.items() if not k.startswith("hand_")},
                {k: v for k, v in b.items() if not k.startswith("hand_")}, t)
    for side in ("l", "r"):
        key = "hand_" + side
        ha, hb = a.get(key), b.get(key)
        if ha is None and hb is None:
            continue
        if ha is None or hb is None:
            out[key] = copy.deepcopy(ha or hb)
            continue
        if ha.get("space", "chest") != hb.get("space", "chest"):
            ha, hb = to_world_hand(a, side), to_world_hand(b, side)
        out[key] = blend_hand(ha, hb, t)
    return out


def _tangent(v0, v1, v2, t0, t1, t2):
    """Auto-clamped Catmull-Rom slope at the middle key."""
    if t2 <= t0 or (v1 - v0) * (v2 - v1) <= 0:
        return 0.0
    return (v2 - v0) / (t2 - t0)


def _hermite(vals, times, f):
    """vals: 4 poses / values, times: their frames; interpolate between index 1 and 2."""
    v0, v1, v2, v3 = vals
    if isinstance(v1, dict) or isinstance(v2, dict):
        keys = set(v1 or {}) | set(v2 or {})
        out = {}
        for k in keys:
            items = []
            for v in vals:
                items.append((v or {}).get(k))
            if k in STICKY:
                ref = items[1] if items[1] is not None else items[2]
                items = [ref if x is None else x for x in items]
            proto = items[1] if items[1] is not None else items[2]
            zero = 0.0 if isinstance(proto, (int, float)) else (
                tuple(0.0 for _ in proto) if isinstance(proto, (tuple, list)) else proto)
            items = [zero if x is None else x for x in items]
            out[k] = _hermite(items, times, f)
        return out
    if isinstance(v1, (int, float)) and isinstance(v2, (int, float)):
        t0, t1, t2, t3 = times
        h = t2 - t1
        u = (f - t1) / h
        m1 = _tangent(v0, v1, v2, t0, t1, t2) * h
        m2 = _tangent(v1, v2, v3, t1, t2, t3) * h
        u2, u3 = u * u, u * u * u
        return ((2 * u3 - 3 * u2 + 1) * v1 + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * v2 + (u3 - u2) * m2)
    if isinstance(v1, (tuple, list)):
        return type(v1)(_hermite([v0[i], v1[i], v2[i], v3[i]], times, f) for i in range(len(v1)))
    return v1 if (f - times[1]) < (times[2] - times[1]) / 2 else v2


def _hand_to_quat(spec):
    d = dict(spec)
    q = frame_yz(d.pop("dir", (0, -0.1, -1)), d.pop("palm", (-1, 0, 0))).to_quaternion()
    d["q"] = (q.w, q.x, q.y, q.z)
    return d


def _hermite_pose(four, times, f):
    poses = [p for p in four]
    hands = {}
    for side in ("l", "r"):
        key = "hand_" + side
        specs = [p.get(key) for p in poses]
        if specs[1] is None and specs[2] is None:
            continue
        ref = specs[1] if specs[1] is not None else specs[2]
        space = ref.get("space", "chest")
        mixed = any(s is not None and s.get("space", "chest") != space for s in (specs[1], specs[2]))
        prepared = []
        for i, s in enumerate(specs):
            if s is None:
                s = ref
            if mixed or s.get("space", "chest") != space:
                if mixed:
                    s = to_world_hand(dict(poses[i], **{key: s}), side)
                else:
                    s = ref
            prepared.append(_hand_to_quat(s))
        prev = prepared[1]["q"]
        for i in (0, 2, 3):
            base = prepared[1]["q"] if i != 3 else prepared[2]["q"]
            if sum(a * b for a, b in zip(prepared[i]["q"], base)) < 0:
                prepared[i]["q"] = tuple(-c for c in prepared[i]["q"])
        for p in prepared:
            p.pop("space", None)
            p.setdefault("elbow", ((1 if side == "l" else -1) * 0.35, 0.75, -0.35))
        out = _hermite(prepared, times, f)
        q = Quaternion(out.pop("q")).normalized().to_matrix()
        out["dir"] = tuple(q.col[1])
        out["palm"] = tuple(q.col[2])
        out["space"] = "world" if mixed else space
        hands[key] = out
    stripped = [{k: v for k, v in p.items() if not k.startswith("hand_")} for p in poses]
    result = _hermite(stripped, times, f)
    result.update(hands)
    return result


def sample(keys, f):
    """keys: sorted list of (frame, pose, ease of the following segment).

    ease None/"auto" gives a clamped Catmull-Rom through neighbouring keys (continuous velocity);
    named eases blend the two keys of the segment with that timing curve."""
    if f <= keys[0][0]:
        return copy.deepcopy(keys[0][1])
    n = len(keys)
    for i in range(n - 1):
        (fa, pa, ea), (fb, pb, eb) = keys[i], keys[i + 1]
        if fa <= f <= fb:
            if fb == fa:
                return copy.deepcopy(pb)
            if ea in (None, "auto"):
                k0 = keys[max(i - 1, 0)]
                k3 = keys[min(i + 2, n - 1)]
                t0 = k0[0] if i > 0 else fa - (fb - fa)
                t3 = k3[0] if i + 2 < n else fb + (fb - fa)
                return _hermite_pose([k0[1], pa, pb, k3[1]], [t0, fa, fb, t3], f)
            return blend_pose(pa, pb, smooth_t(ea, (f - fa) / (fb - fa)))
    return copy.deepcopy(keys[-1][1])


class Path:
    """Nominal actor motion (world) that the host applies while an in-place clip plays."""

    def __init__(self, frames, velocity=None, yaw=None, fps=30):
        self.xy = [(0.0, 0.0)]
        x = y = 0.0
        for f in range(1, frames + 1):
            if velocity:
                vx, vy = velocity(f - 0.5)
                x += vx / fps
                y += vy / fps
            self.xy.append((x, y))
        self.yaw = [yaw(f) if yaw else 0.0 for f in range(frames + 1)]

    def __call__(self, f):
        x, y = self.xy[f]
        return (x, y, self.yaw[f])


def to_local(world, path, f):
    x, y, yaw = path(f)
    p = Vector(world) - Vector((x, y, 0))
    return rot(0, -yaw, 0) @ p


def to_world(local, path, f):
    x, y, yaw = path(f)
    return rot(0, yaw, 0) @ Vector(local) + Vector((x, y, 0))


class FootTrack:
    """World-space schedule of one foot: planted spans joined by swings."""

    def __init__(self, side):
        self.side = side
        self.spans = []       # (f0, f1, pos, yaw, roll_in, roll_out, pitch)

    def plant(self, f0, f1, pos, yaw, roll_in=0.0, roll_out=0.0, pitch=0.0, settle=3):
        self.spans.append(dict(f0=f0, f1=f1, pos=Vector(pos), yaw=yaw, roll_in=roll_in, roll_out=roll_out,
                               pitch=pitch, settle=settle))
        return self

    def at(self, f, lift=0.08):
        s = self.spans
        for i, a in enumerate(s):
            if a["f0"] <= f <= a["f1"]:
                n = max(1, a["f1"] - a["f0"])
                k_in = 1 - sstep(a["f0"], a["f0"] + max(1, a["settle"]), f)
                k_out = sstep(a["f1"] - max(1, min(a["settle"] + 1, n)), a["f1"], f)
                return a["pos"].copy(), a["yaw"], a["roll_in"] * k_in + a["roll_out"] * k_out, a["pitch"], True
            if i + 1 < len(s) and a["f1"] < f < s[i + 1]["f0"]:
                b = s[i + 1]
                w = (f - a["f1"]) / (b["f0"] - a["f1"])
                e = w * w * (3 - 2 * w)
                pos = a["pos"].lerp(b["pos"], e)
                pos.z += b.get("lift", lift) * math.sin(math.pi * w)
                dyaw = ((b["yaw"] - a["yaw"] + 180) % 360) - 180
                roll = a["roll_out"] * (1 - sstep(0.0, 0.45, w)) + b["roll_in"] * sstep(0.6, 1.0, w)
                pitch = lerp(a["pitch"], b["pitch"], e) + 16 * math.sin(math.pi * min(1.0, w * 1.4))
                return pos, a["yaw"] + dyaw * e, roll, pitch, False
        if f < s[0]["f0"]:
            a = s[0]
        else:
            a = s[-1]
        return a["pos"].copy(), a["yaw"], a["roll_out"], a["pitch"], False

    def intervals(self):
        return [(a["f0"], a["f1"]) for a in self.spans if a["f1"] > a["f0"]]


def planned_clip(clip, keys, left, right, path=None, lift=0.08, knee=None, fit=True):
    """Fill a clip by sampling the body keys and the two foot tracks every frame."""
    from anim_clip import pelvis_fit
    path = path or Path(clip.frames)
    clip.travel = path
    clip.decimate = True
    poses = []
    for f in range(clip.frames + 1):
        pose = sample(keys, f)
        for track in (left, right):
            side = track.side
            sx = 1 if side == "l" else -1
            pos, yaw, roll, pitch, planted = track.at(f, lift)
            x, y, ayaw = path(f)
            rel = to_local(pos, path, f)
            d = dict(pos=(rel.x, rel.y, rel.z), yaw=((yaw - ayaw + 180) % 360) - 180, pitch=pitch, roll=roll,
                     bank=0.0, toe=0.0)
            over = pose.get("foot_" + side) or {}
            for k in ("knee", "toe"):
                if k in over:
                    d[k] = over[k]
            pose["foot_" + side] = d
            pose.pop("leg_" + side, None)
        poses.append(pose)
    if fit:
        need = [pelvis_fit(p) for p in poses]
        for _ in range(2):
            need = [max(need[i], 0.5 * (need[max(i - 1, 0)] + need[min(i + 1, len(need) - 1)]))
                    for i in range(len(need))]
        for p, n in zip(poses, need):
            if n > 1e-4:
                px, py, pz = p.get("pelvis", (0, 0, 0))
                p["pelvis"] = (px, py, pz - n)
    clip.keys = []
    for f, p in enumerate(poses):
        clip.key(f, p, "linear")
    for track in (left, right):
        for a, b in track.intervals():
            clip.planted(track.side, a, b)
    return clip
