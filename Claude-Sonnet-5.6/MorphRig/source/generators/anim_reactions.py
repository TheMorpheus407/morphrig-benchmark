"""Hit reactions, disables, knockback/knockup, knockdowns and recoveries, sleep, death and respawn.

Floor poses are settled numerically: the low-detail mesh is evaluated and the pelvis is moved until the
body rests on the floor."""
import math
import bpy
from mathutils import Vector

from anim_core import rot, merge, write_action, assign, reset_rig, frame_yz
from anim_poses import RELAXED, COMBAT, hand, foot, ANKLE
from anim_clip import Clip, sstep
from anim_util import Path, FootTrack, planned_clip, sample
from anim_moves import feet_of, body_only

TAU = 2 * math.pi


def add3(a, b):
    return tuple(x + y for x, y in zip(a, b))


def P(base=COMBAT, **kw):
    return merge(base, kw)


def floor_hand(pos, dir, palm=(0, 0, -1), elbow=(1, 0.3, 0.3)):
    pos = (pos[0], pos[1], pos[2] + 0.012) if pos[2] < 0.07 else pos      # fingers rest on the floor
    return dict(pos=pos, dir=dir, palm=palm, space="world", elbow=elbow)


def foot_clearance(pos, pitch, yaw, bank, toe):
    """Lowest boot point of an IK foot (ankle position `pos`)."""
    R = rot(pitch, yaw, bank)
    ball = Vector((0.0, -0.128, -0.088))
    pts = [Vector((0.045, 0.050, -0.088)), Vector((-0.045, 0.050, -0.088)), ball + Vector((0.050, 0, 0)),
           ball + Vector((-0.050, 0, 0)), Vector((0.0, -0.075, 0.000)), Vector((0.0, 0.045, 0.030))]
    T = rot(-toe, 0, 0)
    for p in (Vector((0.0, -0.075, 0.002)), Vector((0.040, -0.090, 0.0)), Vector((-0.040, -0.090, 0.0)),
              Vector((0.0, -0.085, 0.045))):
        pts.append(ball + T @ p)
    return min(pos[2] + (R @ p).z for p in pts)


def floor_foot(pos, pitch=0.0, yaw=0.0, bank=0.0, knee=None, toe=None, bend=None):
    """IK foot for floor work: toes stay flat on the ground when kneeling and nothing sinks in."""
    if toe is None:
        toe = min(80.0, pitch) if 8.0 < pitch < 115.0 else 0.0
    low = foot_clearance(pos, pitch, yaw, bank, toe)
    if low < -0.002 and pos[2] < 0.35:
        pos = (pos[0], pos[1], pos[2] - low)
    # knee directions follow the pelvis (see Posing.default_knee); the knee argument is kept as a note
    out = dict(pos=pos, yaw=yaw, pitch=pitch, roll=0.0, bank=bank, toe=toe)
    if bend is not None:
        # lying face down, "forward of the pelvis" points into the floor: say where the knee goes instead
        out["knee"] = bend
    return out


# ---------------------------------------------------------------- floor contact
def lowest_point(ctx, pose):
    act, slot = write_action(ctx.posing, ctx.rig, "__ground", [(0, pose, None)])
    assign(ctx.rig, act, slot)
    mesh = [o for o in ctx.meshes if o.name.endswith("LOD2")][0]
    was = mesh.hide_viewport
    mesh.hide_viewport = False
    mesh.hide_set(False)
    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()
    ob = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ob.to_mesh()
    z = min(v.co.z for v in me.vertices)
    ob.to_mesh_clear()
    mesh.hide_viewport = was
    mesh.hide_set(True)
    ctx.rig.animation_data.action = None
    bpy.data.actions.remove(act)
    reset_rig(ctx.rig)
    return z


def settle(ctx, pose, sink=0.004):
    """Raise or lower the pelvis until the lowest point of the body is just at the floor."""
    pose = merge(pose, {})
    for _ in range(3):
        z = lowest_point(ctx, pose)
        if abs(z + sink) < 0.003:
            break
        px, py, pz = pose["pelvis"]
        pose["pelvis"] = (px, py, pz - (z + sink) * 0.9)
    return pose


def lowest_by_part(ctx, pose):
    """Lowest z of the evaluated body, split into hands, feet and the rest."""
    act, slot = write_action(ctx.posing, ctx.rig, "__ground", [(0, pose, None)])
    assign(ctx.rig, act, slot)
    mesh = [o for o in ctx.meshes if o.name.endswith("LOD2")][0]
    mesh.hide_viewport = False
    mesh.hide_set(False)
    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()
    ob = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ob.to_mesh()
    if not hasattr(ctx, "vgroup"):
        names = {g.index: g.name for g in mesh.vertex_groups}
        parts = []
        for v in mesh.data.vertices:
            g = max(v.groups, key=lambda g: g.weight)
            n = names[g.group]
            side = n[-1] if n[-2:] in ("_l", "_r") else ""
            if n.startswith(("hand", "thumb", "index", "middle", "ring", "pinky", "cell", "blade")):
                parts.append("hand_" + (side if side in ("l", "r") and not n.startswith(("cell", "blade")) else "r"))
            elif n.startswith(("foot", "ball")):
                parts.append("foot_" + side)
            else:
                parts.append("body")
        ctx.vgroup = parts
    low = {}
    for v, part in zip(me.vertices, ctx.vgroup):
        z = v.co.z
        if z < low.get(part, 9.0):
            low[part] = z
    ob.to_mesh_clear()
    mesh.hide_viewport = True
    ctx.rig.animation_data.action = None
    bpy.data.actions.remove(act)
    reset_rig(ctx.rig)
    return low


def ground_frames(ctx, poses):
    """Keep every sampled frame of a floor clip above ground; corrections are smoothed over time."""
    from anim_util import to_world_hand
    out = [merge(p, {}) for p in poses]
    n = len(out)
    for _ in range(2):
        need = {k: [0.0] * n for k in ("body", "hand_l", "hand_r", "foot_l", "foot_r")}
        for i, p in enumerate(out):
            for part, z in lowest_by_part(ctx, p).items():
                if z < -0.010:
                    need[part][i] = -0.006 - z
        if all(max(v) == 0.0 for v in need.values()):
            break
        for part, vals in need.items():
            if max(vals) == 0.0:
                continue
            wide = [max(vals[max(0, i - 2):i + 3]) for i in range(n)]
            soft = [sum(wide[max(0, i - 2):i + 3]) / len(wide[max(0, i - 2):i + 3]) for i in range(n)]
            vals = [max(v, s) for v, s in zip(vals, soft)]
            vals[0] = need[part][0]
            vals[-1] = need[part][-1]
            for i, p in enumerate(out):
                d = vals[i]
                if d <= 0:
                    continue
                if part == "body":
                    px, py, pz = p["pelvis"]
                    p["pelvis"] = (px, py, pz + d * 0.9)
                elif part.startswith("hand"):
                    if p.get(part):
                        spec = to_world_hand(p, part[-1])
                        spec["pos"] = (spec["pos"][0], spec["pos"][1], spec["pos"][2] + d)
                        p[part] = spec
                elif p.get(part):
                    spec = dict(p[part])
                    spec["pos"] = (spec["pos"][0], spec["pos"][1], spec["pos"][2] + d)
                    p[part] = spec
    return out


def clip_keys(cid, keys, ctx=None, contacts=(), events=(), **kw):
    frames = keys[-1][0]
    c = Clip(cid, frames, **kw)
    for f, p, e in keys:
        c.key(f, p, e)
    for side, a, b in contacts:
        c.planted(side, a, b)
    for f, n in events:
        c.event(f, n)
    return c


def loop_from(cid, frames, base, fn, **kw):
    c = Clip(cid, frames, form="loop", **kw)
    c.decimate = True
    for f in range(frames + 1):
        t = (f % frames) / frames
        q = base if f % frames == 0 else fn(t)
        c.key(f, q, "linear")
    return c


# ---------------------------------------------------------------- additive hit reactions
def hit(cid, spine, chest, head, over_head, hands=(0, 0, 0), face="exp_pain"):
    peak = P(spine=add3(COMBAT["spine"], spine), chest=add3(COMBAT["chest"], chest),
             head=add3(COMBAT["head"], head), neck=add3(COMBAT["neck"], tuple(v * 0.4 for v in head)),
             clav_l=(8, 2), clav_r=(8, 2), face={face: 0.85, "exp_focus": 0.3}, eyes=(0, 0))
    for s in ("l", "r"):
        peak["hand_" + s] = dict(peak["hand_" + s], pos=add3(peak["hand_" + s]["pos"], hands))
    back = P(spine=add3(COMBAT["spine"], tuple(-v * 0.25 for v in spine)),
             chest=add3(COMBAT["chest"], tuple(-v * 0.25 for v in chest)),
             head=add3(COMBAT["head"], over_head), face={face: 0.45, "exp_focus": 0.5})
    settle_ = P(spine=add3(COMBAT["spine"], tuple(v * 0.08 for v in spine)), face={"exp_focus": 0.8})
    c = Clip(cid, 12, form="additive", layer="additive_upper_body", entry="any pose", exit="base pose")
    c.key(0, COMBAT, "out").key(2, peak, "inout").key(5, back, "inout").key(8, settle_, "inout").key(12, COMBAT)
    c.blinks = False
    c.event(1, "hit_impact")
    c.interrupt = "restarts on a new hit; additive weight fades over 0.1 s"
    c.notes = "additive relative to frame 0 (combat stance); legs and pelvis are not animated"
    return c


def hits():
    return [
        hit("hit_f", spine=(-13, 0, 0), chest=(-11, 0, 0), head=(-19, 0, 0), over_head=(9, 0, 0),
            hands=(0, 0.05, 0.03)),
        hit("hit_b", spine=(13, 0, 0), chest=(12, 0, 0), head=(-14, 0, 0), over_head=(13, 0, 0),
            hands=(0, -0.06, -0.02)),
        hit("hit_l", spine=(-3, -7, -13), chest=(-2, -6, -11), head=(-4, -6, 12), over_head=(2, 4, -8),
            hands=(-0.05, 0.0, 0.0)),
        hit("hit_r", spine=(-3, 7, 13), chest=(-2, 6, 11), head=(-4, 6, -12), over_head=(2, -4, 8),
            hands=(0.05, 0.0, 0.0)),
    ]


# ---------------------------------------------------------------- stun
STUN = merge(COMBAT, dict(
    pelvis=(0.0, 0.01, -0.13), pelvis_rot=(6, -6, 1), spine=(14, 2, -2), chest=(8, 0, -2), neck=(8, 0, 3),
    head=(12, -4, 8), clav_l=(-6, 8), clav_r=(-6, 8),
    hand_l=hand((0.235, -0.13, 0.875), (0.02, -0.25, -1), (-0.9, 0.3, 0)),
    hand_r=hand((-0.245, -0.11, 0.868), (-0.02, -0.22, -1), (0.9, 0.3, 0)),
    foot_l=foot((0.150, -0.165, ANKLE), yaw=4), foot_r=foot((-0.165, 0.185, ANKLE), yaw=-38),
    fingers_l=dict(curl=0.28), fingers_r=dict(curl=0.34),
    face={"lidDown_L": 0.7, "lidDown_R": 0.75, "blink_L": 0.30, "blink_R": 0.22, "jawOpen": 0.16,
          "browInnerUp": 0.45},
    eyes=(8, 6),
))


def stun_clips():
    jolt = P(pelvis=(0.0, 0.045, -0.06), pelvis_rot=(-4, -12, 0), spine=(-10, 0, 0), chest=(-10, 0, 0),
             head=(-22, 6, -6), clav_l=(12, 0), clav_r=(12, 0),
             hand_l=hand((0.36, -0.20, 1.24), (0.4, -0.7, 0.4), (0, -0.6, -0.8)),
             hand_r=hand((-0.36, -0.14, 1.20), (-0.4, -0.7, 0.4), (0, -0.6, -0.8)),
             fingers_l=dict(curl=0.0, spread=0.8), fingers_r=dict(curl=0.0, spread=0.8),
             face={"exp_pain": 0.9, "wide_L": 0.3, "wide_R": 0.3})
    buckle = merge(STUN, dict(pelvis=(0.0, 0.025, -0.21), pelvis_rot=(10, -4, 3), head=(20, -10, 12),
                              spine=(18, 3, -4)))
    s = clip_keys("stun_start", [(0, COMBAT, "snap"), (3, jolt, "inout"), (11, buckle, "inout"), (20, STUN, None)],
                  contacts=[("l", 0, 20), ("r", 0, 20)], events=[(2, "stun_begin")], entry="any", exit="stun_loop")

    def wobble(t):
        a, b = math.sin(TAU * t), math.sin(TAU * 2 * t)
        c = 1 - math.cos(TAU * t)
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)
        q = merge(STUN, dict(
            pelvis=add3(STUN["pelvis"], (0.030 * a, 0.020 * (c * 0.5), -0.012 * c)),
            pelvis_rot=(6 + 2.0 * c, -6 + 4 * a, 1 + 3.0 * a), spine=(14 - 1.5 * br, 2 + 3 * a, -2 - 5 * a),
            chest=(8 - 1.8 * br, 0, -2 - 2 * a), head=(12 + 8 * b, -4 + 14 * a, 8 - 14 * a + 4 * b),
            eyes=(8 + 10 * a, 6 + 6 * b)))
        for s_, sx in (("l", 1), ("r", -1)):
            h = q["hand_" + s_]
            h["pos"] = add3(h["pos"], (0.035 * a, 0.028 * math.sin(TAU * t + sx), 0.008 * b))
        return q
    lp = loop_from("stun_loop", 60, STUN, wobble, entry="stun_start", exit="stun_end")
    lp.feet_planted()

    shake1 = merge(STUN, dict(head=(6, 22, 2), eyes=(-6, 0), pelvis=(0, 0.01, -0.12),
                              face={"blink_L": 1.0, "blink_R": 1.0, "exp_pain": 0.4}))
    shake2 = merge(STUN, dict(head=(2, -20, -4), eyes=(8, 0), chest=(4, 0, 0),
                              face={"blink_L": 0.7, "blink_R": 0.7, "exp_pain": 0.3}))
    brow = P(pelvis=(0.0, 0.015, -0.09), head=(-12, 10, 0), face={"wide_L": 0.6, "wide_R": 0.6, "exp_focus": 0.4},
             hand_r=hand((-0.10, -0.25, 1.45), (0.35, -0.3, 0.88), (0.6, 0.75, -0.25), elbow=(-0.9, -0.1, -0.5)))
    e = clip_keys("stun_end", [(0, STUN, "inout"), (6, shake1, "linear"), (10, shake2, "inout"), (17, brow, "inout"),
                               (28, COMBAT, None)], contacts=[("l", 0, 28), ("r", 0, 28)],
                  events=[(17, "control_regained")], entry="stun_loop", exit="ready")
    for c in (s, lp, e):
        c.blinks = False
    return [s, lp, e]


# ---------------------------------------------------------------- knockback and knockup
def knockback():
    frames = 26
    speed = 2.6
    path = Path(frames, velocity=lambda f: (0.0, speed * (1 - sstep(0, 17, f))))
    idle = feet_of(COMBAT)
    final = {s: idle[s][0] + Vector((0, path.xy[frames][1], 0)) for s in ("l", "r")}
    left = FootTrack("l")
    left.plant(0, 3, idle["l"][0], idle["l"][1], roll_out=-14)
    left.plant(9, 14, (0.16, path.xy[9][1] + 0.20, ANKLE), 6, roll_in=20, roll_out=6, settle=2)
    left.plant(21, frames, final["l"], idle["l"][1], roll_in=10)
    right = FootTrack("r")
    right.plant(-4, -1, idle["r"][0], idle["r"][1])
    right.plant(5, 9, (-0.17, path.xy[5][1] + 0.34, ANKLE), -30, roll_in=26, roll_out=10, settle=2)
    right.plant(15, frames, final["r"], idle["r"][1], roll_in=16)
    thrown = P(pelvis=(0.0, 0.065, -0.07), pelvis_rot=(-12, -8, 2), spine=(-14, -2, 2), chest=(-12, 0, 0),
               neck=(8, 0, 0), head=(16, 6, 0), clav_l=(10, 10), clav_r=(10, 10),
               hand_l=hand((0.30, -0.48, 1.30), (0.2, -0.95, 0.2), (0, -0.2, -0.98)),
               hand_r=hand((-0.30, -0.44, 1.24), (-0.2, -0.95, 0.2), (0, -0.2, -0.98)),
               fingers_l=dict(curl=0.05, spread=0.6), face={"exp_pain": 0.8, "exp_surprise": 0.25})
    fight = P(pelvis=(0.0, 0.01, -0.16), pelvis_rot=(6, -12, 0), spine=(10, 2, 0), chest=(6, 2, 0), head=(-10, 8, 0),
              hand_l=hand((0.44, -0.20, 1.18), (0.6, -0.8, -0.1), (0, 0, -1)),
              hand_r=hand((-0.44, -0.08, 1.10), (-0.6, -0.75, -0.2), (0, 0, -1)), face={"exp_pain": 0.4,
                                                                                      "exp_focus": 0.6})
    brake = P(pelvis=(0.0, 0.02, -0.20), pelvis_rot=(12, -14, 0), spine=(14, 4, 0), head=(-18, 8, 0),
              face={"exp_focus": 0.9, "exp_anger": 0.3})
    keys = [(0, body_only(COMBAT), "snap"), (4, body_only(thrown), None), (11, body_only(fight), None),
            (18, body_only(brake), None), (frames, body_only(COMBAT), None)]
    c = Clip("knockback", frames, entry="any", exit="ready")
    planned_clip(c, keys, left, right, path, lift=0.09)
    c.event(1, "knockback_begin").event(5, "foot_r").event(9, "foot_l").event(15, "foot_r")
    c.speed = speed * 100
    c.direction = 180
    c.notes = "host pushes the actor backwards: 260 cm/s easing out over 0.57 s (about 74 cm)"
    return c


AIRBORNE = merge(COMBAT, dict(
    pelvis=(0.0, 0.03, 0.02), pelvis_rot=(-28, -6, 4), spine=(-16, 0, 2), chest=(-12, 0, 0), neck=(-6, 0, 0),
    head=(-14, 8, 6), clav_l=(16, -4), clav_r=(16, -4),
    hand_l=hand((0.56, -0.02, 1.62), (0.65, -0.2, 0.73), (0.0, -0.95, -0.3), elbow=(0.4, 0.7, -0.5)),
    hand_r=hand((-0.58, 0.04, 1.48), (-0.8, -0.1, 0.55), (0.0, -0.95, -0.3), elbow=(-0.4, 0.7, -0.5)),
    foot_l=foot((0.18, -0.34, 0.42), yaw=10, pitch=14), foot_r=foot((-0.20, -0.08, 0.20), yaw=-18, pitch=44),
    fingers_l=dict(curl=0.12, spread=0.6), fingers_r=dict(curl=0.2, spread=0.4),
    face={"exp_surprise": 0.6, "exp_pain": 0.45, "jawOpen": 0.2}, eyes=(0, -8),
))


def knockup_clips():
    def air(t):
        a, b = math.sin(TAU * t), math.cos(TAU * t)
        q = merge(AIRBORNE, dict(
            pelvis_rot=(-28 + 6 * a, -6 + 7 * b, 4 + 6 * a), spine=(-16 - 3 * a, 3 * b, 2),
            head=(-14 + 5 * b, 8 + 9 * a, 6),
            foot_l=foot((0.18, -0.34 + 0.07 * a, 0.42 + 0.06 * b), yaw=10, pitch=14 + 10 * a),
            foot_r=foot((-0.20, -0.08 - 0.08 * a, 0.20 + 0.07 * b), yaw=-18, pitch=44 - 10 * a)))
        for s_, sx, ph in (("l", 1, 0.0), ("r", -1, 2.2)):
            h = q["hand_" + s_]
            h["pos"] = add3(h["pos"], (sx * 0.035 * math.sin(TAU * t + ph), 0.075 * math.cos(TAU * t + ph),
                                       0.075 * math.sin(TAU * t + ph + 1.0)))
        return q
    first = air(0.0)
    launch = P(pelvis=(0.0, -0.01, 0.015), pelvis_rot=(-6, -10, 0), spine=(-14, 0, 0), chest=(-12, 0, 0),
               head=(20, 4, 0), neck=(8, 0, 0),
               hand_l=hand((0.30, -0.16, 1.02), (0.3, -0.4, -0.87), (-1, 0, 0)),
               hand_r=hand((-0.30, -0.12, 1.00), (-0.3, -0.4, -0.87), (1, 0, 0)),
               foot_l=floor_foot((0.150, -0.165, 0.11), yaw=4, pitch=26), foot_r=floor_foot((-0.165, 0.185, 0.11), yaw=-38, pitch=36),
               face={"exp_pain": 0.9, "exp_surprise": 0.3})
    s = clip_keys("knockup_start", [(0, COMBAT, "snap"), (3, launch, None), (12, first, None)],
                  events=[(1, "forced_launch")], entry="any", exit="knockup_air")
    lp = Clip("knockup_air", 36, form="loop", entry="knockup_start", exit="land_heavy (on touchdown)")
    lp.decimate = True
    for f in range(37):
        lp.key(f, air((f % 36) / 36), "linear")
    s.blinks = lp.blinks = False
    return [s, lp]


# ---------------------------------------------------------------- knockdowns, prone, get up
def prone_front_pose(ctx):
    return settle(ctx, P(
        pelvis=(0.0, -0.46, -0.83), pelvis_rot=(86, 0, 0), spine=(-6, 0, 0), chest=(-6, 0, 0), neck=(-14, 14, 0),
        head=(-14, 52, -6), clav_l=(4, -8), clav_r=(4, -8),
        hand_l=floor_hand((0.37, -1.02, 0.045), (-0.15, -0.99, -0.03), (0, 0, -1), elbow=(1, 0.35, 0.1)),
        hand_r=floor_hand((-0.39, -0.88, 0.045), (0.2, -0.98, -0.03), (0, 0, -1), elbow=(-1, 0.45, 0.1)),
        foot_l=floor_foot((0.19, 0.43, 0.095), pitch=152, yaw=14, bend=(1.0, 0.0, 0.25)),
        foot_r=floor_foot((-0.17, 0.44, 0.095), pitch=156, yaw=-10, bend=(-1.0, 0.0, 0.25)),
        fingers_l=dict(curl=0.18, spread=0.4), fingers_r=dict(curl=0.25),
        face={"exp_pain": 0.4, "blink_L": 0.55, "blink_R": 0.55, "jawOpen": 0.12}))


def prone_back_pose(ctx):
    return settle(ctx, P(
        pelvis=(0.0, 0.42, -0.83), pelvis_rot=(-86, 0, 0), spine=(4, 0, 0), chest=(3, 0, 0), neck=(10, 0, 0),
        head=(10, -20, 5), clav_l=(6, -6), clav_r=(6, -6),
        hand_l=floor_hand((0.58, 0.72, 0.045), (0.6, 0.8, -0.02), (0, 0, 1), elbow=(0.7, -0.6, 0.0)),
        hand_r=floor_hand((-0.50, 0.55, 0.045), (-0.4, 0.3, -0.02), (0, 0, 1), elbow=(-0.8, 0.3, 0.0)),
        foot_l=floor_foot((0.20, -0.37, 0.095), pitch=-34, yaw=24, knee=(0.35, 0.0, 1)),
        foot_r=floor_foot((-0.19, -0.19, 0.092), pitch=-6, yaw=-14, knee=(-0.25, -0.2, 1)),
        fingers_l=dict(curl=0.22), fingers_r=dict(curl=0.3),
        face={"exp_pain": 0.35, "blink_L": 0.6, "blink_R": 0.6, "jawOpen": 0.16}))


def knockdown_front(ctx, prone):
    push = P(pelvis=(0.0, -0.09, -0.08), pelvis_rot=(16, -8, 0), spine=(18, 0, 0), chest=(8, 0, 0), head=(-30, 4, 0),
             hand_l=hand((0.34, -0.16, 1.14), (0.4, -0.3, -0.87), (-1, 0, 0)),
             hand_r=hand((-0.34, -0.10, 1.12), (-0.4, -0.3, -0.87), (1, 0, 0)),
             face={"exp_pain": 0.9, "exp_surprise": 0.3})
    knees = settle(ctx, P(pelvis=(0.0, -0.17, -0.45), pelvis_rot=(34, -4, 0), spine=(14, 0, 0), head=(-32, 0, 0),
                          hand_l=floor_hand((0.26, -0.80, 0.42), (-0.1, -0.85, -0.5), elbow=(1, 0.3, 0.3)),
                          hand_r=floor_hand((-0.28, -0.76, 0.42), (0.1, -0.85, -0.5), elbow=(-1, 0.3, 0.3)),
                          foot_l=floor_foot((0.16, 0.20, 0.13), pitch=58, yaw=8, knee=(0.1, -0.6, -1)),
                          foot_r=floor_foot((-0.16, 0.26, 0.13), pitch=62, yaw=-14, knee=(-0.1, -0.6, -1)),
                          face={"exp_pain": 0.7, "mouthPress": 0.4}))
    brace = settle(ctx, P(pelvis=(0.0, -0.33, -0.62), pelvis_rot=(64, 0, 0), spine=(-4, 0, 0), chest=(-6, 0, 0),
                          neck=(-14, 0, 0), head=(-30, 10, 0),
                          hand_l=floor_hand((0.28, -0.91, 0.045), (-0.12, -0.99, -0.05), elbow=(1, 0.5, 0.4)),
                          hand_r=floor_hand((-0.29, -0.89, 0.045), (0.15, -0.99, -0.05), elbow=(-1, 0.5, 0.4)),
                          foot_l=floor_foot((0.17, 0.44, 0.165), pitch=105, yaw=12, knee=(0.2, -0.2, -1)),
                          foot_r=floor_foot((-0.15, 0.46, 0.165), pitch=110, yaw=-10, knee=(-0.15, -0.2, -1)),
                          face={"exp_pain": 0.8, "mouthPress": 0.5}))
    bounce = merge(prone, dict(pelvis=add3(prone["pelvis"], (0, 0, 0.02)), chest=(-9, 0, 0), head=(-20, 40, -4)))
    c = clip_keys("knockdown_front",
                  [(0, COMBAT, "out"), (4, push, "accel"), (11, knees, "accel"), (17, brace, "accel"), (23, prone, "out"),
                   (27, bounce, "inout"), (34, prone, None)],
                  events=[(1, "hit_impact"), (11, "body_impact"), (23, "body_impact")], entry="hit from behind",
                  exit="prone_front")
    c.blinks = False
    return c


def knockdown_back(ctx, prone):
    push = P(pelvis=(0.0, 0.085, -0.09), pelvis_rot=(-14, -10, 0), spine=(-12, 0, 0), chest=(-10, 0, 0),
             head=(18, 4, 0), neck=(8, 0, 0),
             hand_l=hand((0.30, -0.46, 1.28), (0.1, -0.95, 0.3), (0, -0.3, -0.95)),
             hand_r=hand((-0.30, -0.42, 1.24), (-0.1, -0.95, 0.3), (0, -0.3, -0.95)),
             fingers_l=dict(curl=0.05, spread=0.7), face={"exp_pain": 0.9, "exp_surprise": 0.4})
    sit = settle(ctx, P(pelvis=(0.0, 0.29, -0.56), pelvis_rot=(-22, -4, 0), spine=(14, 0, 0), head=(14, 0, 0),
                        neck=(6, 0, 0),
                        hand_l=floor_hand((0.34, 0.46, 0.30), (0.2, 0.3, -0.93), (0, -1, 0), elbow=(0.5, 1, 0.2)),
                        hand_r=floor_hand((-0.34, 0.44, 0.30), (-0.2, 0.3, -0.93), (0, -1, 0), elbow=(-0.5, 1, 0.2)),
                        foot_l=floor_foot((0.18, -0.22, ANKLE), pitch=-6, yaw=14, knee=(0.2, -0.3, 1)),
                        foot_r=floor_foot((-0.18, -0.10, ANKLE), yaw=-18, knee=(-0.2, -0.3, 1)),
                        face={"exp_pain": 0.6}))
    roll = settle(ctx, P(pelvis=(0.0, 0.40, -0.80), pelvis_rot=(-58, 0, 0), spine=(20, 0, 0), chest=(10, 0, 0),
                         neck=(18, 0, 0), head=(20, 0, 0),
                         hand_l=floor_hand((0.50, 0.66, 0.12), (0.6, 0.7, -0.35), (0, 0, -1), elbow=(0.8, 0.0, 0.4)),
                         hand_r=floor_hand((-0.50, 0.62, 0.12), (-0.6, 0.7, -0.35), (0, 0, -1), elbow=(-0.8, 0.0, 0.4)),
                         foot_l=floor_foot((0.20, -0.34, 0.14), pitch=-24, yaw=18, knee=(0.3, 0, 1)),
                         foot_r=floor_foot((-0.19, -0.20, 0.11), pitch=-8, yaw=-16, knee=(-0.25, 0, 1)),
                         face={"exp_pain": 0.85, "blink_L": 0.8, "blink_R": 0.8}))
    bounce = merge(prone, dict(pelvis=add3(prone["pelvis"], (0, 0, 0.02)), chest=(8, 0, 0), head=(20, -8, 2),
                               foot_l=floor_foot((0.20, -0.36, 0.20), pitch=-28, yaw=22, knee=(0.35, 0, 1))))
    c = clip_keys("knockdown_back",
                  [(0, COMBAT, "out"), (4, push, "accel"), (12, sit, "accel"), (18, roll, "accel"), (23, prone, "out"),
                   (27, bounce, "inout"), (34, prone, None)],
                  events=[(1, "hit_impact"), (12, "body_impact"), (23, "body_impact")], entry="hit from the front",
                  exit="prone_back")
    c.blinks = False
    return c


def prone_loops(prone_f, prone_b):
    def front(t):
        br = 0.5 - 0.5 * math.cos(TAU * t)
        tw = sstep(0.45, 0.55, t) * (1 - sstep(0.62, 0.75, t))
        q = merge(prone_f, dict(chest=(-6 - 2.6 * br, 0, 0), spine=(-6 - 0.8 * br, 0, 0),
                                head=(-14 - 1.2 * br - 2 * tw, 52 - 3 * tw, -6),
                                fingers_r=dict(curl=0.25 + 0.25 * tw),
                                face={"exp_pain": 0.4 + 0.2 * tw, "blink_L": 0.55 + 0.45 * br * 0.3,
                                      "blink_R": 0.55 + 0.45 * br * 0.3, "jawOpen": 0.10 + 0.05 * br}))
        return q

    def back(t):
        br = 0.5 - 0.5 * math.cos(TAU * t)
        tw = sstep(0.3, 0.4, t) * (1 - sstep(0.5, 0.66, t))
        return merge(prone_b, dict(chest=(3 - 3.0 * br, 0, 0), spine=(4 - 0.8 * br, 0, 0),
                                   head=(10 + 1.0 * br, -20 + 9 * tw, 5), eyes=(8 * tw, 0),
                                   fingers_l=dict(curl=0.22 + 0.2 * tw),
                                   face={"exp_pain": 0.35, "blink_L": 0.6 - 0.35 * tw, "blink_R": 0.6 - 0.35 * tw,
                                         "jawOpen": 0.14 + 0.06 * br}))
    a = loop_from("prone_front", 72, prone_f, front, entry="knockdown_front", exit="getup_front")
    b = loop_from("prone_back", 72, prone_b, back, entry="knockdown_back", exit="getup_back")
    a.blinks = b.blinks = False
    return [a, b]


def getup_front(ctx, prone):
    gather = settle(ctx, merge(prone, dict(
        pelvis_rot=(84, 0, 0), head=(-20, 12, 0), neck=(-16, 0, 0), chest=(-10, 0, 0),
        hand_l=floor_hand((0.28, -0.90, 0.05), (-0.1, -0.99, -0.05), elbow=(1, 0.8, 0.5)),
        hand_r=floor_hand((-0.28, -0.88, 0.05), (0.1, -0.99, -0.05), elbow=(-1, 0.8, 0.5)),
        face={"exp_focus": 0.7, "mouthPress": 0.4, "blink_L": 0.1, "blink_R": 0.1})))
    pushup = settle(ctx, merge(gather, dict(
        pelvis=(0.0, -0.34, -0.66), pelvis_rot=(74, 0, 0), spine=(-10, 0, 0), chest=(-4, 0, 0), head=(-30, 0, 0),
        foot_l=floor_foot((0.18, 0.44, 0.135), pitch=72, yaw=12, knee=(0.2, -0.3, -1)),
        foot_r=floor_foot((-0.17, 0.46, 0.135), pitch=76, yaw=-10, knee=(-0.2, -0.3, -1)),
        face={"exp_focus": 1.0, "exp_pain": 0.4, "mouthPress": 0.5})))
    kneel = settle(ctx, P(pelvis=(0.02, -0.14, -0.48), pelvis_rot=(36, -6, 0), spine=(8, 0, 0), head=(-30, 4, 0),
                          hand_l=floor_hand((0.22, -0.34, 0.56), (-0.1, -0.85, -0.5), elbow=(1, 0.6, 0.4)),
                          hand_r=floor_hand((-0.25, -0.60, 0.40), (0.0, -0.8, -0.6), elbow=(-1, 0.6, 0.2)),
                          foot_l=floor_foot((0.19, -0.36, ANKLE), yaw=10),
                          foot_r=floor_foot((-0.17, 0.30, 0.135), pitch=60, yaw=-10, knee=(-0.1, -0.5, -1)),
                          face={"exp_focus": 1.0}))
    half = P(pelvis=(0.02, -0.05, -0.33), pelvis_rot=(22, -10, 0), spine=(16, 0, 0), chest=(6, 0, 0),
             head=(-22, 8, 0),
             hand_l=hand((0.18, -0.36, 0.86), (0.0, -0.6, -0.8), (0, 0, -1)),
             hand_r=hand((-0.28, -0.20, 1.00), (0.0, -0.8, -0.6), (1, 0, 0)),
             foot_l=floor_foot((0.165, -0.22, ANKLE), yaw=6),
             foot_r=dict(pos=(-0.18, 0.22, 0.12), yaw=-30, pitch=0, roll=42, bank=0, toe=0),
             face={"exp_focus": 0.9, "jawOpen": 0.08})
    c = clip_keys("getup_front",
                  [(0, prone, "inout"), (10, gather, "inout"), (20, pushup, "inout"), (31, kneel, "inout"),
                   (43, half, "inout"), (56, COMBAT, None)],
                  events=[(20, "push_off"), (31, "foot_l"), (50, "control_regained")], entry="prone_front",
                  exit="ready")
    c.blinks = False
    return c


def getup_back(ctx, prone):
    curl = settle(ctx, merge(prone, dict(
        pelvis_rot=(-66, 6, 0), spine=(22, 8, 0), chest=(12, 6, 0), neck=(16, 0, 0), head=(16, 6, 0),
        hand_l=floor_hand((0.35, 0.51, 0.05), (0.7, 0.4, -0.1), (0, 0, -1), elbow=(0.6, 0.8, 0.5)),
        hand_r=hand((-0.14, -0.34, 1.16), (0.1, -0.9, -0.3), (1, 0, 0)),
        face={"exp_focus": 0.8, "exp_pain": 0.35, "blink_L": 0.0, "blink_R": 0.0})))
    sit = settle(ctx, merge(curl, dict(
        pelvis=(0.0, 0.34, -0.79), pelvis_rot=(-25, 10, 0), spine=(18, 8, 0), head=(2, 6, 0),
        hand_l=floor_hand((0.31, 0.48, 0.045), (0.5, 0.8, -0.1), (0, 0, -1), elbow=(0.7, 0.7, 0.2)),
        hand_r=hand((-0.22, -0.36, 1.06), (0.0, -0.9, -0.3), (1, 0, 0)),
        foot_l=floor_foot((0.14, -0.06, ANKLE), yaw=30, knee=(0.6, -0.3, 1)),
        foot_r=floor_foot((-0.22, -0.20, ANKLE), yaw=-24, knee=(-0.3, -0.3, 1)),
        face={"exp_focus": 1.0})))
    over = settle(ctx, P(pelvis=(0.05, 0.16, -0.55), pelvis_rot=(20, 16, 8), spine=(14, 6, 0), head=(-18, -6, -4),
                         hand_l=hand((0.27, -0.24, 1.00), (0.1, -0.7, -0.7), (0, 0, -1)),
                         hand_r=floor_hand((-0.21, -0.30, 0.56), (0.05, -0.85, -0.5), (0, 0, -1), elbow=(-1, 0.6, 0.3)),
                         foot_l=floor_foot((0.16, 0.34, 0.135), pitch=56, yaw=20, knee=(0.2, -0.6, -1)),
                         foot_r=floor_foot((-0.19, -0.24, ANKLE), yaw=-16),
                         face={"exp_focus": 1.0, "mouthPress": 0.3}))
    half = P(pelvis=(0.0, 0.05, -0.30), pelvis_rot=(20, -4, 0), spine=(16, 0, 0), head=(-20, 6, 0),
             hand_l=hand((0.24, -0.30, 0.95), (0.1, -0.7, -0.7), (0, 0, -1)),
             hand_r=hand((-0.26, -0.26, 1.02), (0.0, -0.8, -0.6), (1, 0, 0)),
             foot_l=floor_foot((0.16, -0.14, ANKLE), yaw=8),
             foot_r=floor_foot((-0.18, -0.02, ANKLE), yaw=-24), face={"exp_focus": 0.9})
    stepback = P(pelvis=(0.0, 0.015, -0.14), foot_l=floor_foot((0.150, -0.165, ANKLE), yaw=4),
                 foot_r=floor_foot((-0.175, 0.09, 0.13), yaw=-30))
    c = clip_keys("getup_back",
                  [(0, prone, "inout"), (10, curl, "inout"), (20, sit, "inout"), (32, over, "inout"),
                   (43, half, "inout"), (50, stepback, "inout"), (58, COMBAT, None)],
                  events=[(20, "sit_up"), (32, "push_off"), (52, "control_regained")], entry="prone_back",
                  exit="ready")
    c.blinks = False
    return c


# ---------------------------------------------------------------- sleep
def sleep_pose(ctx):
    """Lying on the left side, knees drawn up, head resting on the left arm."""
    return settle(ctx, P(RELAXED,
        pelvis=(-0.06, 0.02, -0.80), pelvis_rot=(0, 0, 84), spine=(12, 0, 2), chest=(8, 0, 2), neck=(6, 0, -10),
        head=(10, 0, -14), clav_l=(0, 14), clav_r=(-4, 6),
        hand_l=floor_hand((0.66, -0.27, 0.050), (0.35, -0.92, -0.05), (0.1, 0.05, 0.99), elbow=(0.6, 0.5, -0.6)),
        hand_r=floor_hand((0.24, -0.38, 0.10), (0.3, -0.9, -0.3), (0, 0.3, -0.95), elbow=(0.3, 0.2, 1)),
        foot_l=floor_foot((-0.50, -0.06, 0.075), pitch=20, bank=80, knee=(0.1, -1, 0.0)),
        foot_r=floor_foot((-0.44, -0.20, 0.23), pitch=20, bank=80, knee=(0.1, -1, 0.1)),
        fingers_l=dict(curl=0.35), fingers_r=dict(curl=0.3),
        face={"blink_L": 1.0, "blink_R": 1.0, "jawOpen": 0.08}))


def sit_poses(ctx):
    knee = settle(ctx, P(RELAXED, pelvis=(0.0, 0.0, -0.46), pelvis_rot=(14, 0, 0), spine=(10, 0, 0), head=(8, 0, 0),
                         hand_l=hand((0.24, -0.30, 0.78), (0.0, -0.6, -0.8), (0, 0, -1)),
                         hand_r=hand((-0.30, -0.10, 0.70), (0.0, -0.3, -1), (1, 0, 0)),
                         foot_l=floor_foot((0.15, -0.28, ANKLE), yaw=8),
                         foot_r=floor_foot((-0.14, 0.33, 0.135), pitch=62, yaw=-6, knee=(-0.05, -0.5, -1))))
    seated = settle(ctx, P(RELAXED, pelvis=(0.04, 0.16, -0.78), pelvis_rot=(-4, -6, 16), spine=(16, 0, 6),
                           head=(14, 0, -4),
                           hand_l=floor_hand((0.46, 0.06, 0.05), (0.7, -0.7, -0.05), elbow=(0.8, 0.6, 0.3)),
                           hand_r=hand((-0.34, -0.38, 0.98), (0.1, -0.8, -0.55), (0.3, 0.1, -0.95), elbow=(-1.0, 0.2, -0.3)),
                           foot_l=floor_foot((0.24, -0.40, 0.09), yaw=0, bend=(0.4, -0.3, 1.0)),
                           foot_r=floor_foot((-0.34, -0.10, 0.08), yaw=-60, bank=50, bend=(-1.0, -0.6, 0.0))))
    elbow = settle(ctx, P(RELAXED, pelvis=(0.0, 0.08, -0.79), pelvis_rot=(4, -4, 54), spine=(14, 0, 4),
                          chest=(6, 0, 2), neck=(4, 0, -8), head=(12, 0, -14),
                          hand_l=floor_hand((0.56, -0.24, 0.05), (0.3, -0.95, -0.05), elbow=(0.5, 0.6, -0.4)),
                          hand_r=floor_hand((0.22, -0.34, 0.12), (0.4, -0.9, -0.2), elbow=(-0.3, 0.2, 1)),
                          foot_l=floor_foot((-0.42, -0.10, 0.08), pitch=16, bank=60, knee=(0.2, -1, 0.3)),
                          foot_r=floor_foot((-0.38, -0.22, 0.18), pitch=16, bank=60, knee=(0.0, -1, 0.4)),
                          face={"blink_L": 0.6, "blink_R": 0.6}))
    return knee, seated, elbow


def sleep_clips(ctx):
    lying = sleep_pose(ctx)
    knee, seated, elbow = sit_poses(ctx)
    yawn = P(RELAXED, head=(-12, 0, 6), neck=(-4, 0, 0), chest=(-6, 0, 0),
             hand_r=hand((-0.07, -0.22, 1.50), (0.55, -0.2, 0.8), (0.2, 0.98, 0.0), elbow=(-0.9, -0.2, -0.5)),
             face={"jawOpen": 0.75, "blink_L": 0.85, "blink_R": 0.85, "browInnerUp": 0.5})
    # the free hand passes over the folded legs on its way to the floor
    reach_over = merge(elbow, dict(hand_r=floor_hand((0.10, -0.55, 0.45), (0.4, -0.9, -0.2), elbow=(-0.5, 0.3, 0.8))))
    s = clip_keys("sleep_start",
                  [(0, RELAXED, "inout"), (12, yawn, "inout"), (28, knee, "inout"), (44, seated, "inout"),
                   (52, reach_over, "linear"), (60, elbow, "inout"), (76, lying, None)],
                  events=[(44, "body_impact"), (72, "asleep")], entry="ready", exit="sleep_loop")

    def breathe(t):
        br = 0.5 - 0.5 * math.cos(TAU * t)
        tw = sstep(0.55, 0.62, t) * (1 - sstep(0.66, 0.8, t))
        return merge(lying, dict(chest=(8 - 4.5 * br, 0, 2), spine=(12 - 1.5 * br, 0, 2), clav_r=(-4 + 3 * br, 6),
                                 head=(10 - 1.5 * br, 0, -14 + 1.5 * tw),
                                 fingers_r=dict(curl=0.3 + 0.25 * tw),
                                 face={"blink_L": 1.0, "blink_R": 1.0, "jawOpen": 0.05 + 0.08 * br,
                                       "mouthFunnel": 0.12 * br, "browInnerUp": 0.25 * tw}))
    lp = loop_from("sleep_loop", 90, lying, breathe, entry="sleep_start", exit="sleep_end")

    wake = merge(lying, dict(head=(2, 10, -6), neck=(0, 0, -6), eyes=(10, -4),
                             face={"blink_L": 0.25, "blink_R": 0.4, "browInnerUp": 0.3}))
    up = merge(elbow, dict(head=(0, 12, -8), face={"blink_L": 0.35, "blink_R": 0.35, "browInnerUp": 0.2}))
    sit_up = merge(seated, dict(head=(-4, 16, 0), eyes=(10, 0),
                                hand_r=hand((-0.33, -0.30, 1.12), (0.3, -0.45, 0.84), (0.1, 0.95, -0.3),
                                            elbow=(-1.0, 0.1, -0.3)), face={"blink_L": 0.1, "blink_R": 0.1}))
    stretch = P(RELAXED, pelvis=(0, 0, 0.0), spine=(-8, 0, 0), chest=(-8, 0, 0), head=(-10, 0, 0), clav_l=(20, 0),
                clav_r=(20, 0),
                hand_l=hand((0.34, -0.02, 1.82), (0.2, 0.1, 0.97), (0, -1, 0), elbow=(1, 0.2, 0)),
                hand_r=hand((-0.34, -0.02, 1.82), (-0.2, 0.1, 0.97), (0, -1, 0), elbow=(-1, 0.2, 0)),
                fingers_l=dict(curl=0.0, spread=0.8), fingers_r=dict(curl=0.0, spread=0.8),
                face={"blink_L": 0.8, "blink_R": 0.8, "jawOpen": 0.35})
    # and on the way back up, from the floor to the face
    lift_over = merge(reach_over, dict(head=(-2, 14, -4), face={"blink_L": 0.2, "blink_R": 0.2}))
    e = clip_keys("sleep_end",
                  [(0, lying, "inout"), (10, wake, "inout"), (22, up, "inout"), (28, lift_over, "linear"), (34, sit_up, "inout"),
                   (48, knee, "inout"), (64, stretch, "inout"), (80, COMBAT, None)],
                  events=[(10, "awake"), (70, "control_regained")], entry="sleep_loop", exit="ready")
    for c in (s, lp, e):
        c.blinks = False
    return [s, lp, e]


# ---------------------------------------------------------------- death and respawn
def dead_front_pose(ctx):
    """Result of a frontal impact: on the back, limbs slack, head rolled aside."""
    return settle(ctx, P(
        pelvis=(-0.03, 0.50, -0.83), pelvis_rot=(-88, 0, -5), spine=(3, -6, -4), chest=(2, -4, -3), neck=(6, -16, 0),
        head=(4, -48, -10), clav_l=(10, -6), clav_r=(-2, -8),
        hand_l=floor_hand((0.62, 0.98, 0.040), (0.45, 0.89, 0.0), (0.2, 0.0, 0.98), elbow=(0.6, -0.7, 0.0)),
        hand_r=floor_hand((-0.44, 0.34, 0.040), (-0.5, -0.86, 0.0), (0, 0, -1), elbow=(-1, 0.5, 0.0)),
        foot_l=floor_foot((0.27, -0.30, 0.090), pitch=-24, yaw=44, knee=(0.8, 0.0, 0.5)),
        foot_r=floor_foot((-0.13, -0.29, 0.092), pitch=-44, yaw=-22, knee=(-0.15, 0.1, 1)),
        fingers_l=dict(curl=0.28, spread=0.3), fingers_r=dict(curl=0.34),
        face={"blink_L": 0.72, "blink_R": 0.55, "jawOpen": 0.22, "lidDown_L": 0.4}, eyes=(-6, 10)))


def dead_back_pose(ctx):
    """Result of an impact from behind: face down, one arm thrown up beside the head, the other along the body."""
    return settle(ctx, P(
        pelvis=(0.04, -0.47, -0.82), pelvis_rot=(88, 3, 4), spine=(-2, 8, 4), chest=(-3, 6, 3), neck=(-8, -30, 0),
        head=(-8, -58, 8), clav_l=(-6, -10), clav_r=(8, 4),
        hand_l=floor_hand((0.42, -0.40, 0.012), (0.15, 0.99, 0.0), (0, 0, 1), elbow=(1, -0.3, 0.2)),
        hand_r=floor_hand((-0.36, -1.08, 0.03), (0.35, -0.94, 0.0), (0, 0, -1), elbow=(-1, 0.2, 0.0)),
        foot_l=floor_foot((0.16, 0.42, 0.095), pitch=156, yaw=6, bend=(1.0, 0.0, 0.2)),
        foot_r=floor_foot((-0.34, 0.30, 0.095), pitch=142, yaw=-48, bank=-30, bend=(-1.0, -0.2, 0.2)),
        fingers_l=dict(curl=0.32), fingers_r=dict(curl=0.2, spread=0.3),
        face={"blink_L": 0.9, "blink_R": 0.9, "jawOpen": 0.14}, eyes=(0, 6)))


def death_front(ctx, dead):
    jolt = P(pelvis=(0.0, 0.055, -0.05), pelvis_rot=(-9, -14, 3), spine=(-15, -4, 3), chest=(-14, -6, 2),
             neck=(-8, 0, 0), head=(-26, 12, -8), clav_l=(14, -4), clav_r=(14, -4),
             hand_l=hand((0.44, -0.30, 1.40), (0.4, -0.6, 0.7), (0, -0.7, -0.7)),
             hand_r=hand((-0.46, -0.18, 1.30), (-0.6, -0.5, 0.6), (0, -0.7, -0.7)),
             fingers_l=dict(curl=0.0, spread=0.9), fingers_r=dict(curl=0.0, spread=0.9),
             face={"exp_pain": 1.0, "exp_surprise": 0.4})
    stagger = P(pelvis=(-0.035, 0.18, -0.15), pelvis_rot=(-6, -22, -4), spine=(10, -8, -5), chest=(6, -8, -3),
                head=(14, -10, 8),
                hand_l=hand((0.22, -0.22, 1.10), (0.0, -0.5, -0.85), (-1, 0, 0)),
                hand_r=hand((-0.30, -0.05, 0.98), (-0.2, -0.2, -0.95), (1, 0, 0)),
                foot_l=floor_foot((0.150, -0.165, ANKLE), yaw=4),
                foot_r=floor_foot((-0.17, 0.44, ANKLE), yaw=-30),
                face={"exp_pain": 0.6, "jawOpen": 0.2, "lidDown_L": 0.5, "lidDown_R": 0.5})
    buckle = settle(ctx, P(pelvis=(-0.02, 0.30, -0.48), pelvis_rot=(-10, -12, -6), spine=(20, -4, -4), head=(26, -8, 8),
                           neck=(10, 0, 0),
                           hand_l=hand((0.30, -0.14, 0.82), (0.2, -0.3, -0.93), (-1, 0, 0)),
                           hand_r=floor_hand((-0.40, 0.42, 0.26), (-0.3, 0.3, -0.9), (0, -1, 0), elbow=(-0.5, 1, 0.3)),
                           foot_l=floor_foot((0.17, -0.19, ANKLE), yaw=12),
                           foot_r=floor_foot((-0.17, 0.40, 0.13), pitch=40, yaw=-24, knee=(-0.4, -1, -0.2)),
                           face={"lidDown_L": 0.8, "lidDown_R": 0.8, "jawOpen": 0.24}))
    seat = settle(ctx, P(pelvis=(-0.03, 0.46, -0.78), pelvis_rot=(-34, -4, -6), spine=(20, -6, -4), head=(30, -12, 6),
                         neck=(14, 0, 0),
                         hand_l=hand((0.40, -0.10, 0.98), (0.5, -0.3, -0.8), (-0.8, 0, -0.6)),
                         hand_r=floor_hand((-0.48, 0.60, 0.06), (-0.5, 0.6, -0.6), (0, 0, -1), elbow=(-0.7, 0.3, 0.6)),
                         foot_l=floor_foot((0.22, -0.26, 0.11), pitch=-10, yaw=30, knee=(0.4, 0, 1)),
                         foot_r=floor_foot((-0.14, -0.14, 0.11), pitch=-18, yaw=-20, knee=(-0.2, 0, 1)),
                         face={"lidDown_L": 0.9, "lidDown_R": 0.9, "jawOpen": 0.18}))
    slam = merge(dead, dict(pelvis=add3(dead["pelvis"], (0, 0, 0.012)), neck=(20, -6, 0), head=(18, -20, -4),
                            foot_r=floor_foot((-0.13, -0.33, 0.24), pitch=-50, yaw=-22, knee=(-0.15, 0.1, 1))))
    recoil = merge(dead, dict(pelvis=add3(dead["pelvis"], (0, 0, 0.022)), neck=(0, -12, 0), head=(-2, -40, -9)))
    c = clip_keys("death_front",
                  [(0, COMBAT, "snap"), (3, jolt, None), (14, stagger, "inout"), (26, buckle, "accel"),
                   (34, seat, "accel"), (42, slam, "out"), (47, recoil, "inout"), (54, dead, "inout"), (64, dead, None)],
                  events=[(1, "hit_impact"), (14, "foot_r"), (34, "body_impact"), (42, "body_impact"), (60, "dead")],
                  entry="any (overrides everything)", exit="dead_front")
    c.blinks = False
    c.interrupt = "terminal: nothing overrides it; only respawn leaves it"
    return c


def death_back(ctx, dead):
    arch = P(pelvis=(0.0, -0.09, -0.04), pelvis_rot=(2, -6, -2), spine=(-18, 2, -2), chest=(-12, 4, 0),
             neck=(-10, 0, 0), head=(-22, -8, 6), clav_l=(10, -12), clav_r=(10, -12),
             hand_l=hand((0.40, 0.14, 1.10), (0.4, 0.3, -0.87), (-1, 0, 0), elbow=(0.3, 1, 0.2)),
             hand_r=hand((-0.40, 0.14, 1.10), (-0.4, 0.3, -0.87), (1, 0, 0), elbow=(-0.3, 1, 0.2)),
             face={"exp_pain": 1.0, "exp_surprise": 0.5})
    trip = P(pelvis=(0.03, -0.20, -0.17), pelvis_rot=(12, 8, 4), spine=(8, 6, 3), head=(8, 14, -4),
             hand_l=hand((0.27, -0.24, 1.00), (0.2, -0.5, -0.85), (-1, 0, 0)),
             hand_r=hand((-0.24, -0.28, 1.04), (-0.1, -0.6, -0.8), (1, 0, 0)),
             foot_l=floor_foot((0.14, -0.46, ANKLE), yaw=2),
             foot_r=dict(pos=(-0.165, 0.185, 0.12), yaw=-34, pitch=0, roll=40, bank=0, toe=0),
             face={"exp_pain": 0.5, "jawOpen": 0.25, "lidDown_L": 0.5, "lidDown_R": 0.5})
    knees = settle(ctx, P(pelvis=(0.02, -0.21, -0.51), pelvis_rot=(6, 6, 4), spine=(10, 4, 3), head=(28, 8, -6),
                          neck=(10, 0, 0),
                          hand_l=hand((0.24, -0.06, 0.62), (0.05, -0.1, -1), (-1, 0, 0)),
                          hand_r=hand((-0.25, -0.04, 0.62), (-0.05, -0.1, -1), (1, 0, 0)),
                          foot_l=floor_foot((0.17, 0.11, 0.135), pitch=58, yaw=10, knee=(0.2, -1, -0.5)),
                          foot_r=floor_foot((-0.19, 0.21, 0.135), pitch=62, yaw=-22, knee=(-0.2, -1, -0.5)),
                          face={"lidDown_L": 0.9, "lidDown_R": 0.9, "jawOpen": 0.2}))
    sag = settle(ctx, merge(knees, dict(pelvis=(0.04, -0.27, -0.55), pelvis_rot=(38, 8, 8), spine=(18, 6, 6),
                                        head=(34, 16, -10),
                                        hand_l=hand((0.24, -0.18, 0.56), (0.0, -0.2, -1), (-1, 0, 0)),
                                        hand_r=hand((-0.16, -0.24, 0.58), (0.1, -0.3, -1), (1, 0, 0)))))
    slam = merge(dead, dict(pelvis=add3(dead["pelvis"], (0, 0, 0.012)), neck=(-16, -18, 0), head=(-20, -30, 4),
                            foot_l=floor_foot((0.14, 0.30, 0.22), pitch=130, yaw=6, bend=(1.0, 0.0, 0.25))))
    recoil = merge(dead, dict(pelvis=add3(dead["pelvis"], (0, 0, 0.024)), head=(-14, -54, 8)))
    c = clip_keys("death_back",
                  [(0, COMBAT, "snap"), (3, arch, None), (13, trip, "accel"), (23, knees, "inout"), (33, sag, "accel"),
                   (43, slam, "out"), (48, recoil, "inout"), (55, dead, "inout"), (64, dead, None)],
                  events=[(1, "hit_impact"), (13, "foot_l"), (23, "body_impact"), (43, "body_impact"), (60, "dead")],
                  entry="any (overrides everything)", exit="dead_back")
    c.blinks = False
    c.interrupt = "terminal: nothing overrides it; only respawn leaves it"
    return c


def dead_pose_clip(cid, pose, source):
    c = Clip(cid, 1, form="pose", entry=source, exit="respawn")
    c.key(0, pose, "hold").key(1, pose, None)
    c.blinks = False
    c.pony = "hold"
    return c


def respawn(ctx):
    core = settle(ctx, P(
        pelvis=(0.0, 0.02, -0.47), pelvis_rot=(16, 0, 0), spine=(24, 0, 0), chest=(12, 0, 0), neck=(16, 0, 0),
        head=(24, 0, 0), clav_l=(0, 16), clav_r=(0, 16),
        hand_l=hand((-0.085, -0.265, 1.44), (-0.7, -0.25, 0.65), (0.2, 0.95, 0.2), elbow=(0.9, -0.1, -0.5)),
        hand_r=hand((0.075, -0.36, 1.295), (0.7, -0.25, 0.6), (-0.2, 0.95, 0.2), elbow=(-0.9, -0.1, -0.5)),
        foot_l=floor_foot((0.16, -0.27, ANKLE), yaw=8),
        foot_r=floor_foot((-0.15, 0.32, 0.135), pitch=60, yaw=-8, knee=(-0.05, -0.5, -1)),
        fingers_l=dict(curl=0.9), fingers_r=dict(curl=0.9), face={"blink_L": 1.0, "blink_R": 1.0}))
    pulse = merge(core, dict(chest=(7, 0, 0), spine=(21, 0, 0), head=(20, 0, 0), clav_l=(5, 14), clav_r=(5, 14)))
    wake = merge(core, dict(head=(-4, 0, 0), neck=(-2, 0, 0), chest=(4, 0, 0), spine=(14, 0, 0),
                            face={"blink_L": 0.0, "blink_R": 0.0, "wide_L": 0.4, "wide_R": 0.4}, eyes=(0, 0)))
    rise = P(pelvis=(0.0, 0.0, -0.20), pelvis_rot=(8, -6, 0), spine=(6, 0, 0), head=(-6, 4, 0),
             hand_l=hand((0.28, -0.20, 1.02), (0.2, -0.6, -0.75), (-0.7, -0.3, -0.6)),
             hand_r=hand((-0.28, -0.20, 1.02), (-0.2, -0.6, -0.75), (0.7, -0.3, -0.6)),
             fingers_l=dict(curl=0.1, spread=0.6), fingers_r=dict(curl=0.1, spread=0.6),
             foot_l=floor_foot((0.150, -0.165, ANKLE), yaw=4),
             foot_r=dict(pos=(-0.165, 0.22, 0.12), yaw=-30, pitch=0, roll=34, bank=0, toe=0),
             face={"exp_focus": 0.3})
    check = P(pelvis=(0.0, 0.0, -0.06), pelvis_rot=(2, -12, 0), spine=(4, 4, 0), head=(14, -18, -4), neck=(6, -6, 0),
              eyes=(-10, 12),
              hand_r=hand((-0.14, -0.36, 1.33), (0.35, -0.55, 0.75), (0.25, 0.85, 0.45), elbow=(-0.9, 0.1, -0.5)),
              hand_l=hand((0.24, -0.10, 0.96), (0.05, -0.2, -1), (-1, 0, 0)),
              fingers_r=dict(curl=0.0, spread=0.9, thumb_out=0.5), face={"exp_focus": 0.5})
    flex = merge(check, dict(fingers_r=dict(curl=1.0, thumb=-0.2), face={"exp_focus": 0.8, "exp_joy": 0.25}))
    shoulders = P(pelvis=(0.0, 0.015, -0.035), chest=(-7, 6, 0), head=(-6, 14, 0), clav_l=(14, -10),
                  clav_r=(14, -10), eyes=(12, 0), face={"exp_focus": 0.4, "exp_joy": 0.2})
    c = clip_keys("respawn",
                  [(0, core, "inout"), (8, pulse, "inout"), (16, core, "inout"), (28, wake, "inout"),
                   (42, rise, "inout"), (55, check, "inout"), (62, flex, "inout"), (74, shoulders, "inout"),
                   (88, COMBAT, None)],
                  events=[(0, "respawn_begin"), (8, "reconstruct_pulse"), (28, "eyes_open"), (84, "control_regained")],
                  entry="dead_front / dead_back (host resets props)", exit="ready")
    c.blinks = False
    c.contacts = {"l": [(42, 88)], "r": [(74, 88)]}
    c.interrupt = "invulnerable until 'control_regained'; only death overrides"
    return c


FLOOR_CLIPS = ("knockdown_front", "knockdown_back", "prone_front", "prone_back", "getup_front", "getup_back",
               "sleep_start", "sleep_loop", "sleep_end", "death_front", "death_back", "dead_front", "dead_back",
               "respawn", "land_heavy")


def build(ctx):
    clips = hits() + stun_clips() + [knockback()] + knockup_clips()
    prone_f = prone_front_pose(ctx)
    prone_b = prone_back_pose(ctx)
    clips += [knockdown_front(ctx, prone_f), knockdown_back(ctx, prone_b)]
    clips += prone_loops(prone_f, prone_b)
    clips += [getup_front(ctx, prone_f), getup_back(ctx, prone_b)]
    clips += sleep_clips(ctx)
    dead_f = dead_front_pose(ctx)
    dead_b = dead_back_pose(ctx)
    clips += [death_front(ctx, dead_f), death_back(ctx, dead_b),
              dead_pose_clip("dead_front", dead_f, "death_front"), dead_pose_clip("dead_back", dead_b, "death_back"),
              respawn(ctx)]
    for c in clips:
        c.ground = c.id in FLOOR_CLIPS
    return clips
