"""Melee, ranged, reload, casts, channel, charge, deploy and uplink.

Hand/prop contacts are computed from the evaluated rig: the grip offset of the left hand is chosen so
that the prop does not move at the instant it changes owner."""
import math
from mathutils import Vector, Matrix, Quaternion

from anim_core import rot, merge, frame_yz
from anim_poses import RELAXED, COMBAT, hand, foot, ANKLE
from anim_clip import Clip
from anim_util import FootTrack, planned_clip, sample, blend_pose
from anim_moves import feet_of, body_only

TAU = 2 * math.pi


def add3(a, b):
    return tuple(x + y for x, y in zip(a, b))


def P(base=COMBAT, **kw):
    return merge(base, kw)


def clip_full(cid, frames, **kw):
    c = Clip(cid, frames, **kw)
    c.feet_planted()
    return c


# ---------------------------------------------------------------- contact solving
def grip_for(ctx, pose, prop_bone, mch_bone):
    """CTRL_grip_l basis that makes `mch_bone` coincide with the prop's current transform."""
    m = ctx.probe(pose)
    rest = ctx.posing.rest
    hand_m = m["ORG_hand_l"]
    rel_grip = rest["ORG_hand_l"].inverted() @ rest["CTRL_grip_l"]
    rel_mch = rest["CTRL_grip_l"].inverted() @ rest[mch_bone]
    basis = (hand_m @ rel_grip).inverted() @ m[prop_bone] @ rel_mch.inverted()
    loc, q, _ = basis.decompose()
    return dict(loc=tuple(loc), rot=tuple(q))


def reach_point(ctx, pose, side, probe_point, target):
    """Shift the IK hand target until `probe_point(matrices)` lands on `target` (root space)."""
    pose = merge(pose, {})
    spec = pose["hand_" + side]
    for _ in range(3):
        m = ctx.probe(pose)
        cur = probe_point(m)
        M = ctx.posing.torso(pose, {})
        S = ctx.posing.space_matrix(M, spec.get("space", "chest"))
        delta = S.to_3x3().inverted() @ (Vector(target) - cur)
        spec["pos"] = tuple(Vector(spec["pos"]) + delta)
    return pose


def tip(ctx, m, finger, side):
    b = ctx.rig.data.bones["ORG_%s_03_%s" % (finger, side)]
    return m["ORG_%s_03_%s" % (finger, side)] @ Vector((0, b.length, 0))


# ---------------------------------------------------------------- melee
def melee_1():
    wind = P(pelvis=(-0.045, 0.055, -0.095), pelvis_rot=(3, -28, 0), spine=(2, -16, 3), chest=(-4, -10, 4),
             head=(-4, 40, -3), clav_r=(16, -8),
             hand_r=hand((-0.40, 0.04, 1.66), (-0.25, 0.25, 0.95), (0.1, -0.95, 0.2), elbow=(-0.7, 0.5, -0.1)),
             hand_l=hand((0.02, -0.38, 1.28), (-0.6, -0.8, 0.15), (-0.5, 0.2, -0.85), elbow=(0.9, 0.1, -0.5)),
             fingers_r=dict(curl=0.85), face={"exp_anger": 0.45, "exp_focus": 0.5})
    mid = P(pelvis=(0.0, -0.035, -0.11), pelvis_rot=(8, -6, 0), spine=(10, 0, 0), chest=(5, 6, 0),
            head=(-8, 4, 0), clav_r=(6, 14),
            hand_r=hand((-0.14, -0.53, 1.36), (0.35, -0.92, -0.1), (0.2, -0.1, -0.97), elbow=(-0.9, 0.2, -0.2)),
            hand_l=hand((0.24, -0.22, 1.18), (0.1, -0.9, 0.3), (-0.8, 0, -0.6)),
            fingers_r=dict(curl=0.9), face={"exp_anger": 0.7, "jawOpen": 0.2})
    end = P(pelvis=(0.04, -0.07, -0.13), pelvis_rot=(12, 16, 0), spine=(18, 18, -4), chest=(8, 14, -4),
            head=(-14, -34, 6), clav_r=(-6, 20),
            hand_r=hand((0.26, -0.33, 0.96), (0.75, -0.45, -0.5), (0.1, 0.55, -0.83), elbow=(-0.7, -0.3, -0.6)),
            hand_l=hand((0.38, 0.02, 1.12), (0.3, -0.3, -0.9), (-1, 0, 0)),
            fingers_r=dict(curl=0.9), face={"exp_anger": 0.7, "jawOpen": 0.12})
    follow = merge(end, dict(pelvis=(0.05, -0.075, -0.14), chest=(9, 17, -4),
                             hand_r=hand((0.34, -0.22, 0.89), (0.85, -0.2, -0.5), (0.1, 0.55, -0.83),
                                         elbow=(-0.6, -0.4, -0.7))))
    c = clip_full("melee_1", 26, entry="ready", exit="ready")
    c.key(0, COMBAT, "out").key(3, P(blade=0.35, pelvis_rot=(5, -18, 0)), "inout")
    c.key(8, merge(wind, dict(blade=1.0)), "accel").key(11, merge(mid, dict(blade=1.0)), "linear")
    c.key(14, merge(end, dict(blade=1.0)), "out").key(17, merge(follow, dict(blade=1.0)), "inout")
    c.key(22, P(blade=0.6, pelvis=(0.0, -0.01, -0.09)), "inout").key(26, COMBAT)
    c.event(10, "hit_start").event(14, "hit_end").event(17, "recovery")
    c.interrupt = "dash, blink, disable, death; next combo step from 'recovery'"
    return c


def melee_2():
    wind = P(pelvis=(0.055, -0.01, -0.13), pelvis_rot=(10, 16, 0), spine=(14, 16, -3), chest=(6, 12, -3),
             head=(-10, -36, 4), clav_r=(-4, 22),
             hand_r=hand((0.21, -0.22, 1.02), (0.7, 0.05, -0.7), (0.2, 0.95, 0.2), elbow=(-0.7, -0.6, -0.3)),
             hand_l=hand((0.42, -0.02, 1.22), (0.6, -0.2, -0.75), (-0.7, 0, -0.7), elbow=(0.6, 0.7, 0)),
             fingers_r=dict(curl=0.9), face={"exp_focus": 0.9, "exp_anger": 0.3})
    mid = P(pelvis=(0.0, -0.05, -0.085), pelvis_rot=(5, -10, 0), spine=(4, -2, 0), chest=(0, -4, 0),
            head=(-4, 14, 0), clav_r=(8, 12),
            hand_r=hand((-0.12, -0.55, 1.34), (-0.35, -0.9, 0.25), (0.25, -0.35, -0.9), elbow=(-0.8, 0.1, -0.6)),
            hand_l=hand((0.20, -0.28, 1.20), (-0.1, -0.9, 0.4), (-0.8, 0, -0.6)),
            fingers_r=dict(curl=0.9), face={"exp_anger": 0.7, "jawOpen": 0.18})
    end = P(pelvis=(-0.055, -0.01, -0.06), pelvis_rot=(-2, -30, 0), spine=(-6, -16, 3), chest=(-6, -12, 4),
            head=(2, 44, -5), clav_r=(20, -10),
            hand_r=hand((-0.56, -0.14, 1.62), (-0.75, -0.1, 0.65), (0.3, -0.9, -0.3), elbow=(-0.3, 0.6, -0.75)),
            hand_l=hand((0.06, -0.30, 1.10), (-0.5, -0.8, -0.2), (-0.6, 0.2, -0.75), elbow=(0.9, 0.3, -0.3)),
            fingers_r=dict(curl=0.9), face={"exp_anger": 0.55})
    follow = merge(end, dict(chest=(-8, -15, 5),
                             hand_r=hand((-0.57, 0.02, 1.68), (-0.6, 0.3, 0.75), (0.35, -0.9, -0.25),
                                         elbow=(-0.3, 0.6, -0.75))))
    c = clip_full("melee_2", 26, entry="ready or melee_1 recovery", exit="ready")
    c.key(0, COMBAT, "out").key(3, P(blade=0.4, pelvis_rot=(7, 4, 0)), "inout")
    c.key(8, merge(wind, dict(blade=1.0)), "accel").key(11, merge(mid, dict(blade=1.0)), "linear")
    c.key(14, merge(end, dict(blade=1.0)), "out").key(17, merge(follow, dict(blade=1.0)), "inout")
    c.key(22, P(blade=0.5, chest=(2, 0, 0)), "inout").key(26, COMBAT)
    c.event(10, "hit_start").event(14, "hit_end").event(17, "recovery")
    c.interrupt = "dash, blink, disable, death; next combo step from 'recovery'"
    return c


def melee_3():
    frames = 36
    idle = feet_of(COMBAT)
    left = FootTrack("l")
    left.plant(0, 5, idle["l"][0], idle["l"][1], roll_out=20)
    left.plant(14, 24, (0.15, -0.56, ANKLE), 6, roll_in=-14, settle=3)
    left.plant(33, frames, idle["l"][0], idle["l"][1])
    right = FootTrack("r")
    right.plant(0, 8, idle["r"][0], idle["r"][1])
    right.plant(9, 30, idle["r"][0], idle["r"][1], roll_out=34, settle=5)
    right.plant(34, frames, idle["r"][0], idle["r"][1])
    crouch = P(pelvis=(0.0, 0.07, -0.16), pelvis_rot=(8, -20, 0), spine=(8, -8, 0), head=(-6, 26, 0),
               hand_r=hand((-0.36, 0.16, 1.20), (-0.2, 0.5, -0.8), (1, 0, 0), elbow=(-0.5, 0.8, 0.3)),
               hand_l=hand((0.20, -0.40, 1.30), (0.0, -0.95, 0.2), (-0.8, 0, -0.6)),
               face={"exp_anger": 0.6}, blade=1.0)
    raised = P(pelvis=(0.0, -0.10, -0.04), pelvis_rot=(-6, -10, 0), spine=(-14, -4, 0), chest=(-10, 0, 0),
               head=(8, 14, 0), clav_r=(24, -4), clav_l=(10, 6),
               hand_r=hand((-0.17, 0.04, 1.99), (0.0, 0.55, 0.83), (0, -0.83, 0.55), elbow=(-1, -0.1, 0.1)),
               hand_l=hand((0.33, -0.34, 1.42), (0.2, -0.85, 0.45), (-0.8, 0, -0.6)),
               face={"exp_anger": 0.9, "jawOpen": 0.35}, blade=1.0)
    slam = P(pelvis=(0.0, -0.25, -0.34), pelvis_rot=(24, 2, 0), spine=(26, 4, 0), chest=(12, 4, 0),
             head=(-30, -4, 0), neck=(-8, 0, 0), clav_r=(-6, 16),
             hand_r=dict(pos=(-0.06, -0.78, 0.55), dir=(0.05, -0.75, -0.66), palm=(1, 0, -0.1), space="world",
                         elbow=(-1, 0.3, 0.1)),
             hand_l=hand((0.46, 0.04, 1.20), (0.55, 0.55, -0.6), (0, 0, -1), elbow=(0.3, 0.9, 0.3)),
             face={"exp_anger": 1.0, "jawOpen": 0.28}, blade=1.0)
    sink = merge(slam, dict(pelvis=(0.0, -0.255, -0.37), chest=(15, 4, 0),
                            hand_r=dict(pos=(-0.03, -0.76, 0.46), dir=(0.1, -0.7, -0.7), palm=(1, 0, -0.1),
                                        space="world", elbow=(-1, 0.3, 0.1))))
    drag = P(pelvis=(0.0, -0.17, -0.24), pelvis_rot=(14, -6, 0), spine=(14, -2, 0), head=(-16, 8, 0),
             hand_r=hand((-0.26, -0.40, 0.95), (-0.2, -0.75, -0.6), (1, 0, 0), elbow=(-0.8, 0.6, 0.0)),
             face={"exp_focus": 0.9}, blade=1.0)
    # the chop swings the blade arm wide of the head on its way down
    wide = blend_pose(body_only(raised), body_only(slam), 0.45)
    x, y, z = wide["hand_r"]["pos"]
    wide["hand_r"]["pos"] = (x - 0.17, y + 0.04, z + 0.03)
    keys = [(0, body_only(COMBAT), None), (5, body_only(crouch), "accel"), (11, body_only(raised), "accel"),
            (13, wide, "linear"), (15, body_only(slam), "out"), (19, body_only(sink), "inout"),
            (26, body_only(drag), "inout"), (frames, body_only(COMBAT), None)]
    c = Clip("melee_3", frames, entry="ready or melee_2 recovery", exit="ready")
    planned_clip(c, keys, left, right, lift=0.10, fit=True)
    c.travel = None
    c.event(13, "hit_start").event(17, "hit_end").event(23, "recovery")
    c.event(14, "foot_l").event(15, "body_impact")
    c.interrupt = "disable, death; no cancel before 'recovery'"
    c.notes = "committed finisher: lunging step, overhead chop, long follow-through"
    return c


# ---------------------------------------------------------------- ranged
AIMFIRE = P(pelvis_rot=(4, -6, 0), spine=(6, 8, 0), chest=(2, 10, 0), head=(-5, -10, 0), clav_r=(3, 14),
            hand_r=hand((-0.075, -0.545, 1.385), (0.02, -1.0, 0.0), (0.0, 0.0, -1.0), elbow=(-0.9, 0.1, -0.45)),
            hand_l=hand((0.17, -0.27, 1.20), (-0.4, -0.85, 0.35), (-0.85, 0.1, -0.5), elbow=(0.8, 0.3, -0.55)),
            fingers_r=dict(curl=0.55, index=-0.3), eyes=(-3, 0), face={"exp_focus": 0.9, "squint_R": 0.15})


def recoil(k):
    return merge(AIMFIRE, dict(
        chest=(2 - 3.5 * k, 10 - 3 * k, 0), clav_r=(3 + 6 * k, 14 - 8 * k), head=(-5 - 2 * k, -10 + 2 * k, 0),
        hand_r=hand((-0.085, -0.545 + 0.085 * k, 1.385 + 0.055 * k), (0.02, -1.0, 0.42 * k), (0.0, 0.42 * k, -1.0),
                    elbow=(-0.9, 0.1, -0.45)),
        face={"exp_focus": 0.9, "squint_R": 0.15 + 0.35 * k, "squint_L": 0.3 * k, "mouthPress": 0.3 * k}))


def ranged_fire():
    c = clip_full("ranged_fire", 11, layer="upper_body", entry="any locomotion", exit="previous")
    c.key(0, COMBAT, "out").key(3, AIMFIRE, "linear").key(4, recoil(1.0), "out").key(6, recoil(0.45), "inout")
    c.key(8, recoil(0.05), "inout").key(11, COMBAT)
    c.event(3, "muzzle").event(7, "recovery")
    c.interrupt = "any higher priority; lower body keeps locomotion"
    return c


def ranged_burst():
    c = clip_full("ranged_burst", 20, layer="upper_body", entry="any locomotion", exit="previous")
    c.key(0, COMBAT, "out").key(3, AIMFIRE, "linear")
    for i, f in enumerate((4, 7, 10)):
        c.key(f, merge(recoil(0.05 * i), {}), "linear")
        c.key(f + 1, recoil(0.62 + 0.16 * i), "out")
    c.key(14, recoil(0.45), "inout").key(17, recoil(0.0), "inout").key(20, COMBAT)
    c.event(4, "muzzle").event(7, "muzzle").event(10, "muzzle").event(15, "recovery")
    c.interrupt = "any higher priority; lower body keeps locomotion"
    return c


# ---------------------------------------------------------------- reload
def reload(ctx):
    present = P(pelvis_rot=(3, -8, 0), spine=(8, -2, 0), chest=(6, 0, 0), head=(20, 4, 0), neck=(9, 0, 0),
                hand_r=hand((0.085, -0.335, 1.235), (0.93, -0.36, 0.05), (0.0, -0.05, -1.0), elbow=(-0.9, 0.25, -0.35)),
                eyes=(0, 12), face={"exp_focus": 0.8}, fingers_r=dict(curl=0.5))
    m = ctx.probe(present)
    cell = m["ORG_cell_r"].translation.copy()
    arm_dir = (m["ORG_hand_r"].translation - m["ORG_lowerarm_r"].translation).normalized()
    # pinch from above: fingers down and slightly back, palm toward the body
    fdir = Vector((-0.12, 0.28, -0.95)).normalized()
    pdir = Vector((-0.15, 0.95, 0.28)).normalized()

    def left_at(point, fd=fdir, pd=pdir, elbow=(0.9, 0.2, -0.3)):
        R = frame_yz(fd, pd)
        wrist = Vector(point) - R.col[1] * 0.092 - R.col[2] * 0.028
        return dict(pos=tuple(wrist), dir=tuple(R.col[1]), palm=tuple(R.col[2]), space="world", elbow=elbow)

    pinch = dict(curl=0.34, thumb=0.18, index=0.12, middle=0.18, ring=0.35, pinky=0.45, thumb_out=-0.2)
    openh = dict(curl=0.02, spread=0.3, thumb_out=0.3)
    approach = merge(present, dict(hand_l=left_at(cell + Vector((0.02, -0.01, 0.085))), fingers_l=openh))
    at = merge(present, dict(hand_l=left_at(cell), fingers_l=pinch))
    at = reach_point(ctx, at, "l", lambda mm: (tip(ctx, mm, "index", "l") + tip(ctx, mm, "thumb", "l")) / 2,
                     cell + Vector((0.0, 0.0, -0.004)))
    grip = grip_for(ctx, at, "ORG_cell_r", "MCH_cell_hand")
    slot_pos = Vector(at["hand_l"]["pos"])

    def held(pos_offset, fd=None, pd=None, base=present, elbow=(0.9, 0.2, -0.3), extra=None):
        R = frame_yz(fd or at["hand_l"]["dir"], pd or at["hand_l"]["palm"])
        spec = dict(pos=tuple(slot_pos + Vector(pos_offset)), dir=tuple(R.col[1]), palm=tuple(R.col[2]),
                    space="world", elbow=elbow)
        d = dict(hand_l=spec, fingers_l=pinch, cell=dict(hold=1.0), grip=grip)
        d.update(extra or {})
        return merge(base, d)

    pulled = held((0.012, -0.008, 0.085))
    look_belt = merge(present, dict(head=(26, 18, 4), neck=(10, 4, 0), eyes=(10, 16), spine=(10, 4, 0),
                                    hand_r=hand((0.02, -0.30, 1.20), (0.9, -0.42, 0.12), (0.0, -0.1, -1.0),
                                                elbow=(-0.9, 0.3, -0.3))))
    at_belt = held((0, 0, 0), base=look_belt, extra=dict())
    at_belt["hand_l"] = dict(pos=(0.215, -0.235, 1.085), dir=(-0.55, -0.25, -0.8), palm=(-0.6, 0.75, -0.25),
                             space="world", elbow=(0.9, 0.4, -0.1))
    flipped = merge(at_belt, dict(hand_l=dict(pos=(0.200, -0.270, 1.105), dir=(-0.55, -0.75, 0.35),
                                              palm=(-0.75, 0.2, -0.62), space="world", elbow=(0.9, 0.3, -0.3)),
                                  eyes=(12, 18)))
    above = held((0.012, -0.008, 0.075))
    seated = held((0, 0, 0))
    release = merge(present, dict(hand_l=at["hand_l"], fingers_l=openh, grip=grip))
    lift_off = merge(present, dict(hand_l=left_at(cell + Vector((0.01, 0.0, 0.085))), fingers_l=openh, grip=grip))
    tap = merge(present, dict(hand_l=left_at(cell + Vector((0.0, 0.0, 0.028)), elbow=(0.9, 0.2, -0.3)),
                              fingers_l=dict(curl=0.0, spread=0.0), grip=grip, head=(16, 2, 0),
                              chest=(8, 0, 0)))

    frames = 60
    c = clip_full("reload", frames, layer="upper_body", entry="ready", exit="ready")
    c.key(0, COMBAT, "inout").key(10, merge(present, dict(fingers_l=openh)), "inout")
    c.key(14, approach, "inout").key(17, merge(at, dict(grip=grip)), "linear")
    c.key(19, merge(at, dict(cell=dict(hold=1.0), grip=grip)), "out")
    c.key(23, pulled, "inout").key(30, at_belt, "inout").key(35, flipped, "inout").key(39, at_belt, "inout")
    c.key(45, above, "accel").key(49, seated, "linear")
    c.key(50, release, "out").key(53, lift_off, "accel").key(55, tap, "out").key(57, lift_off, "inout")
    c.key(frames, COMBAT)
    c.event(19, "cell_out").event(49, "cell_in").event(55, "cell_seated").event(57, "recovery")
    c.interrupt = "any action or disable; the reload only counts after 'cell_in'"
    c.notes = "one physical cell: pinched out of the cradle, cycled at the hip, pushed back and tapped home"
    return c


# ---------------------------------------------------------------- casts
def cast_directional():
    gather = P(pelvis=(-0.04, 0.06, -0.11), pelvis_rot=(2, -26, 0), spine=(4, -12, 0), chest=(-2, -10, 0),
               head=(-4, 36, 0), clav_r=(2, -12),
               hand_r=hand((-0.27, 0.02, 1.25), (0.1, -0.25, 0.96), (0.7, -0.7, -0.1), elbow=(-0.5, 0.85, -0.15)),
               hand_l=hand((0.10, -0.44, 1.34), (-0.25, -0.9, 0.3), (-0.3, 0.1, -0.95)),
               fingers_r=dict(curl=0.45, spread=0.4), face={"exp_focus": 0.9}, eyes=(8, 0))
    release = P(pelvis=(0.0, -0.085, -0.10), pelvis_rot=(8, 10, 0), spine=(10, 8, 0), chest=(4, 10, 0),
                head=(-10, -22, 0), clav_r=(4, 24),
                hand_r=hand((-0.035, -0.565, 1.405), (0.05, -0.35, 0.93), (0.05, -0.93, -0.35), elbow=(-0.9, 0.0, -0.45)),
                hand_l=hand((0.34, 0.05, 1.10), (0.3, 0.1, -0.95), (-1, 0, 0), elbow=(0.6, 0.8, 0)),
                fingers_r=dict(curl=0.0, spread=0.85, thumb_out=0.5), face={"exp_focus": 1.0, "jawOpen": 0.2})
    hold = merge(release, dict(chest=(5, 11, 0),
                               hand_r=hand((-0.035, -0.575, 1.40), (0.05, -0.32, 0.95), (0.05, -0.95, -0.32),
                                           elbow=(-0.9, 0.0, -0.45))))
    c = clip_full("cast_directional", 27, layer="upper_body", entry="any locomotion", exit="previous")
    c.key(0, COMBAT, "inout").key(7, gather, "inout").key(12, release, "out").key(16, hold, "inout")
    c.key(27, COMBAT)
    c.event(11, "cast_release").event(17, "recovery")
    c.interrupt = "before release: disable cancels the cast; after release: recovery can be cancelled"
    return c


def cast_ground():
    raise_ = P(RELAXED, pelvis=(0.0, 0.0, -0.05), spine=(2, 6, -2), head=(16, -4, 0), neck=(8, 0, 0),
               clav_l=(18, 4),
               hand_l=hand((0.34, -0.16, 1.75), (0.1, -0.35, 0.93), (-0.3, -0.9, -0.3), elbow=(0.9, 0.2, -0.3)),
               hand_r=hand((-0.30, -0.14, 0.99), (-0.1, -0.6, -0.8), (1, 0, 0)),
               fingers_l=dict(curl=0.0, spread=0.6), foot_l=foot((0.15, -0.165, ANKLE), yaw=4),
               foot_r=foot((-0.165, 0.185, ANKLE), yaw=-38), face={"exp_focus": 0.8}, eyes=(0, 18))
    place = P(pelvis=(0.02, -0.06, -0.30), pelvis_rot=(14, 2, 0), spine=(22, 8, -3), chest=(10, 4, 0),
              head=(14, -8, 0), neck=(6, 0, 0),
              hand_l=dict(pos=(0.20, -0.60, 0.56), dir=(0.0, -0.75, -0.66), palm=(0, 0.66, -0.75), space="world",
                          elbow=(0.9, 0.1, 0.3)),
              hand_r=hand((-0.40, 0.10, 0.96), (-0.2, 0.4, -0.9), (1, 0, 0)),
              fingers_l=dict(curl=0.0, spread=0.9, thumb_out=0.4), eyes=(0, 20), face={"exp_focus": 1.0})
    press = merge(place, dict(pelvis=(0.02, -0.065, -0.33),
                              hand_l=dict(pos=(0.20, -0.62, 0.50), dir=(0.0, -0.72, -0.69), palm=(0, 0.69, -0.72),
                                          space="world", elbow=(0.9, 0.1, 0.3))))
    c = clip_full("cast_ground", 36, entry="ready", exit="ready")
    c.key(0, COMBAT, "inout").key(9, raise_, "inout").key(12, raise_, "accel").key(19, place, "out")
    c.key(24, press, "inout").key(36, COMBAT)
    c.event(20, "cast_release").event(27, "recovery")
    c.interrupt = "movement or disable cancels before release"
    return c


def cast_self():
    curl = P(pelvis=(0.0, 0.02, -0.19), pelvis_rot=(8, -8, 0), spine=(14, 2, 0), chest=(8, 0, 0), head=(16, 6, 0),
             neck=(6, 0, 0), clav_l=(4, 16), clav_r=(4, 16),
             hand_l=hand((-0.085, -0.255, 1.345), (-0.7, -0.25, 0.65), (0.2, 0.95, 0.2), elbow=(0.9, -0.1, -0.5)),
             hand_r=hand((0.075, -0.35, 1.20), (0.7, -0.25, 0.6), (-0.2, 0.95, 0.2), elbow=(-0.9, -0.1, -0.5)),
             fingers_l=dict(curl=0.85), fingers_r=dict(curl=0.85),
             face={"blink_L": 1.0, "blink_R": 1.0, "exp_focus": 0.8})
    open_ = P(pelvis=(0.0, 0.0, -0.035), pelvis_rot=(-3, -10, 0), spine=(-8, 3, 0), chest=(-10, 4, 0),
              head=(-14, 6, 0), neck=(-6, 0, 0), clav_l=(8, -14), clav_r=(8, -14),
              hand_l=hand((0.57, -0.08, 1.14), (0.75, -0.25, -0.6), (0.1, -0.95, 0.3), elbow=(0.3, 0.9, -0.3)),
              hand_r=hand((-0.57, -0.04, 1.11), (-0.75, -0.25, -0.6), (-0.1, -0.95, 0.3), elbow=(-0.3, 0.9, -0.3)),
              fingers_l=dict(curl=0.0, spread=1.0, thumb_out=0.6), fingers_r=dict(curl=0.0, spread=1.0, thumb_out=0.6),
              face={"wide_L": 0.5, "wide_R": 0.5, "jawOpen": 0.28, "browInnerUp": 0.3})
    half = merge(open_, dict(
        hand_l=hand((0.22, -0.38, 1.22), (0.25, -0.9, 0.2), (0.0, -0.3, -0.95), elbow=(0.9, 0.4, -0.3)),
        hand_r=hand((-0.22, -0.40, 1.19), (-0.25, -0.9, 0.2), (0.0, -0.3, -0.95), elbow=(-0.9, 0.4, -0.3)),
        pelvis=(0.0, 0.01, -0.12), head=(0, 4, 0), face={"blink_L": 0.2, "blink_R": 0.2, "exp_focus": 0.4}))
    c = clip_full("cast_self", 34, entry="ready", exit="ready")
    c.blinks = False
    c.key(0, COMBAT, "inout").key(9, curl, "inout").key(12, curl, "accel").key(15, half, "linear")
    c.key(19, open_, "out").key(24, merge(open_, dict(chest=(-11, 4, 0))), "inout").key(34, COMBAT)
    c.event(17, "cast_release").event(25, "recovery")
    c.interrupt = "disable cancels before release"
    return c


# ---------------------------------------------------------------- channel
def channel_pose(ctx):
    base = P(pelvis=(0.0, -0.02, -0.12), pelvis_rot=(6, -8, 0), spine=(8, 8, 0), chest=(2, 8, 0), head=(-6, -7, 0),
             clav_r=(4, 16),
             hand_r=hand((-0.055, -0.540, 1.355), (0.03, -1.0, 0.0), (0.0, 0.0, -1.0), elbow=(-0.9, 0.1, -0.45)),
             hand_l=hand((0.03, -0.33, 1.27), (-0.75, -0.62, 0.22), (0.05, 0.3, 0.95), elbow=(0.9, 0.2, -0.45)),
             fingers_r=dict(curl=0.15, spread=0.6), fingers_l=dict(curl=0.35, thumb_out=0.2),
             face={"exp_focus": 1.0, "mouthPress": 0.25}, eyes=(-3, 0))
    m = ctx.probe(base)
    # left palm cups the underside of the right forearm
    a, b = m["ORG_lowerarm_r"].translation, m["ORG_hand_r"].translation
    support = a.lerp(b, 0.55) + Vector((0, 0, -0.052))
    return reach_point(ctx, base, "l", lambda mm: mm["ORG_hand_l"] @ Vector((0, 0.065, 0.022)), support)


def channel_clips(ctx):
    pose = channel_pose(ctx)
    s = clip_full("channel_start", 16, entry="ready", exit="channel_loop")
    wind = merge(pose, dict(hand_r=hand((-0.22, -0.20, 1.24), (0.0, -0.95, 0.3), (0.3, -0.1, -0.95),
                                        elbow=(-0.8, 0.5, -0.3)),
                            hand_l=hand((0.12, -0.26, 1.18), (-0.6, -0.75, 0.3), (-0.2, 0.2, 0.96),
                                        elbow=(0.9, 0.3, -0.35)),
                            chest=(-2, -2, 0), pelvis=(0.0, 0.02, -0.09)))
    s.key(0, COMBAT, "inout").key(6, wind, "accel").key(12, merge(pose, dict(chest=(4, 10, 0))), "out")
    s.key(16, pose)
    s.event(12, "channel_begin")
    s.interrupt = "movement, damage-stagger or disable -> channel_interrupt (cross-faded from the current pose)"

    lp = clip_full("channel_loop", 36, form="loop", entry="channel_start", exit="channel_end")
    lp.decimate = True
    for f in range(37):
        t = (f % 36) / 36.0
        k = math.sin(TAU * 3 * t)
        br = 0.5 - 0.5 * math.cos(TAU * t)
        d = (0.0022 * math.sin(TAU * 5 * t), 0.0045 * k, 0.0028 * math.sin(TAU * 4 * t + 1.0))
        q = merge(pose, dict(
            chest=(2 - 1.1 * br + 0.35 * k, 8, 0.3 * k), head=(-6 + 0.6 * br, -7, 0),
            pelvis=add3(pose["pelvis"], (0.0, 0.004 * k, -0.004 * br)),
            face={"exp_focus": 1.0, "mouthPress": 0.25 + 0.12 * br}))
        q["hand_r"]["pos"] = add3(q["hand_r"]["pos"], d)
        q["hand_l"]["pos"] = add3(q["hand_l"]["pos"], d)
        if f in (0, 36):
            q = pose
        lp.key(f, q, "linear")

    e = clip_full("channel_end", 20, entry="channel_loop", exit="ready")
    pull = merge(pose, dict(chest=(-4, 2, 0), head=(-8, -4, 0), clav_r=(8, 2),
                            hand_r=hand((-0.16, -0.40, 1.45), (0.0, -0.75, 0.66), (0.1, -0.66, -0.75),
                                        elbow=(-0.9, 0.3, -0.3)),
                            fingers_r=dict(curl=0.0, spread=0.9), face={"exp_focus": 0.6, "jawOpen": 0.15}))
    e.key(0, pose, "out").key(5, pull, "inout").key(9, merge(pull, dict(fingers_r=dict(curl=0.85))), "inout")
    e.key(20, COMBAT)
    e.event(4, "channel_release")

    i = clip_full("channel_interrupt", 14, entry="channel_loop (any phase)", exit="ready")
    jolt = merge(pose, dict(
        pelvis=(-0.02, 0.09, -0.10), pelvis_rot=(-6, -14, 3), spine=(-10, -6, 4), chest=(-10, -6, 4),
        head=(-18, 14, -8), clav_r=(18, -8),
        hand_r=hand((-0.44, -0.20, 1.64), (-0.5, -0.3, 0.8), (0.2, -0.95, -0.2), elbow=(-0.8, 0.4, -0.4)),
        hand_l=hand((0.36, -0.16, 1.12), (0.4, -0.8, -0.3), (-0.5, 0, -0.86)),
        fingers_r=dict(curl=0.0, spread=1.0), face={"exp_pain": 0.85, "exp_surprise": 0.2}))
    i.key(0, pose, "snap").key(3, jolt, "out").key(7, merge(jolt, dict(pelvis=(-0.015, 0.075, -0.12),
                                                                       head=(6, 8, -3))), "inout")
    i.key(14, COMBAT)
    i.event(0, "channel_interrupted")
    return [s, lp, e, i]


# ---------------------------------------------------------------- charge
CHARGED = P(pelvis=(-0.055, 0.07, -0.18), pelvis_rot=(8, -30, 0), spine=(10, -10, 0), chest=(2, -8, 0),
            head=(-8, 40, 0), eyes=(6, 0), clav_r=(-2, -14),
            hand_r=hand((-0.30, 0.11, 1.18), (0.05, -0.99, 0.1), (0.95, 0.05, -0.3), elbow=(-0.35, 0.93, 0.05)),
            hand_l=hand((0.03, -0.42, 1.30), (-0.45, -0.85, 0.28), (-0.25, -0.1, -0.96), elbow=(0.9, 0.1, -0.45)),
            fingers_r=dict(curl=1.0, thumb=-0.2), fingers_l=dict(curl=0.05, spread=0.5),
            face={"exp_focus": 1.0, "exp_anger": 0.3})


def charge_clips():
    s = clip_full("charge_start", 22, entry="ready", exit="charge_hold")
    reach = P(pelvis=(0.0, -0.01, -0.10), spine=(8, 6, 0),
              hand_r=hand((-0.18, -0.44, 1.30), (0.1, -0.98, 0.15), (0.9, 0.1, -0.4)),
              fingers_r=dict(curl=0.2, spread=0.6), face={"exp_focus": 0.7})
    s.key(0, COMBAT, "inout").key(6, reach, "inout")
    s.key(17, merge(CHARGED, dict(pelvis=(-0.06, 0.08, -0.20))), "inout").key(22, CHARGED)
    s.event(6, "charge_begin").event(21, "charge_ready")
    s.interrupt = "release (any time after frame 6), cancel, disable"

    h = clip_full("charge_hold", 30, form="loop", entry="charge_start", exit="charge_release")
    h.decimate = True
    for f in range(31):
        t = (f % 30) / 30.0
        br = 0.5 - 0.5 * math.cos(TAU * t)
        j = math.sin(TAU * 6 * t)
        q = merge(CHARGED, dict(
            pelvis=add3(CHARGED["pelvis"], (0.003 * j, 0.0, -0.010 * br)),
            chest=(2 + 2.2 * br, -8 + 0.6 * j, 0), head=(-8 - 1.2 * br, 40, 0.5 * j),
            face={"exp_focus": 1.0, "exp_anger": 0.3 + 0.2 * br, "jawOpen": 0.08 * br, "mouthWide": 0.2 * br}))
        q["hand_r"]["pos"] = add3(q["hand_r"]["pos"], (0.004 * j, 0.005 * math.sin(TAU * 7 * t), 0.006 * br))
        q["hand_l"]["pos"] = add3(q["hand_l"]["pos"], (0.0, 0.004 * j, 0.008 * br))
        if f in (0, 30):
            q = CHARGED
        h.key(f, q, "linear")

    r = clip_full("charge_release", 24, entry="charge_hold (any phase)", exit="ready")
    deeper = merge(CHARGED, dict(pelvis=(-0.07, 0.10, -0.21), chest=(0, -13, 0),
                                 hand_r=hand((-0.31, 0.16, 1.16), (0.05, -0.99, 0.1), (0.95, 0.05, -0.3),
                                             elbow=(-0.35, 0.93, 0.05))))
    thrust = P(pelvis=(0.03, -0.16, -0.17), pelvis_rot=(12, 14, 0), spine=(14, 14, 0), chest=(6, 14, 0),
               head=(-14, -30, 0), eyes=(-6, 0), clav_r=(4, 28),
               hand_r=hand((0.02, -0.57, 1.375), (0.08, -0.99, 0.06), (0.05, 0.05, -1.0), elbow=(-0.9, 0.0, -0.45)),
               hand_l=hand((0.37, 0.14, 1.12), (0.3, 0.4, -0.85), (-1, 0, 0), elbow=(0.5, 0.85, 0.1)),
               fingers_r=dict(curl=0.0, spread=1.0, thumb_out=0.6), fingers_l=dict(curl=0.7),
               face={"exp_anger": 0.8, "jawOpen": 0.4})
    settle = merge(thrust, dict(pelvis=(0.02, -0.13, -0.15), chest=(3, 10, 0),
                                hand_r=hand((-0.02, -0.52, 1.39), (0.08, -0.95, 0.3), (0.05, -0.3, -0.95),
                                            elbow=(-0.9, 0.1, -0.45))))
    r.key(0, CHARGED, "inout").key(4, deeper, "inout").key(9, thrust, "out").key(14, settle, "inout")
    r.key(24, COMBAT)
    r.event(9, "charge_release").event(15, "recovery")

    x = clip_full("charge_cancel", 17, entry="charge_hold (any phase)", exit="ready")
    bleed = P(pelvis=(-0.02, 0.03, -0.12), pelvis_rot=(5, -20, 0), spine=(8, 0, 0), head=(6, 20, 0),
              hand_r=hand((-0.33, -0.10, 0.99), (0.0, -0.55, -0.83), (1, 0, 0), elbow=(-0.5, 0.85, 0.1)),
              hand_l=hand((0.20, -0.30, 1.12), (-0.3, -0.9, -0.2), (-0.8, 0, -0.6)),
              fingers_r=dict(curl=0.1, spread=0.5), eyes=(0, 8), face={"mouthFunnel": 0.45, "jawOpen": 0.14})
    x.key(0, CHARGED, "out").key(7, bleed, "inout").key(17, COMBAT)
    x.event(1, "charge_cancelled")
    return [s, h, r, x]


# ---------------------------------------------------------------- deploy
def deploy(ctx):
    idle = feet_of(COMBAT)
    turn_ = P(pelvis=(0.02, 0.01, -0.09), pelvis_rot=(6, 14, 0), spine=(4, 22, -4), chest=(0, 16, -4),
              head=(14, 30, 0), eyes=(16, 10), clav_l=(-4, -16),
              hand_r=hand((-0.16, -0.34, 1.20), (0.3, -0.9, 0.1), (0.8, 0.0, -0.6)),
              face={"exp_focus": 0.7})
    m = ctx.probe(turn_)
    beacon = m["ORG_beacon"].translation.copy()
    grabR = frame_yz(Vector((-0.05, 0.05, -1.0)), Vector((0.0, -1.0, -0.05)))
    wrist = beacon - grabR.col[1] * 0.085 - grabR.col[2] * 0.030 + Vector((0.0, 0.012, 0.0))
    at = merge(turn_, dict(hand_l=dict(pos=tuple(wrist), dir=tuple(grabR.col[1]), palm=tuple(grabR.col[2]),
                                       space="world", elbow=(0.9, 0.5, 0.1)),
                           fingers_l=dict(curl=0.45, thumb=0.1, spread=0.3)))
    grip = grip_for(ctx, at, "ORG_beacon", "MCH_beacon_hand")
    reach = merge(turn_, dict(hand_l=dict(pos=tuple(wrist + Vector((0.05, 0.035, 0.07))), dir=tuple(grabR.col[1]),
                                          palm=tuple(grabR.col[2]), space="world", elbow=(0.9, 0.5, 0.1)),
                              fingers_l=dict(curl=0.0, spread=0.6)))
    held = dict(beacon=dict(hold=1.0), grip=grip, fingers_l=dict(curl=0.45, thumb=0.1, spread=0.3))
    # placement: upright beacon (lens up) with the hand palm down, fingers forward
    mg = ctx.probe(at)
    R_hand_grab = mg["ORG_hand_l"].to_3x3()
    R_beacon_grab = mg["ORG_beacon"].to_3x3()
    rest_b = ctx.posing.rest["ORG_beacon"].to_3x3()
    R_des = rot(0, 180, 0) @ rot(90, 0, 0) @ rest_b
    R_hand_place = R_des @ R_beacon_grab.inverted() @ R_hand_grab
    offset = R_hand_place @ R_hand_grab.inverted() @ (mg["ORG_beacon"].translation - mg["ORG_hand_l"].translation)
    target = Vector((0.085, -0.475, 0.015))  # beacon centre: its feet rest on the floor
    wrist_place = target - offset
    # down low and folded well forward, hips back: the free hand has to reach the floor
    kneel = P(pelvis=(0.01, 0.06, -0.61), pelvis_rot=(38, 0, 0), spine=(38, 4, -3), chest=(22, 2, 0),
              head=(-20, -6, 0), neck=(-10, 0, 0), eyes=(0, 16),
              hand_r=dict(hand((-0.33, -0.22, 0.30), (0.0, -0.55, -0.84), (1, 0, 0), elbow=(-0.55, 1.0, 0.1)),
                          space="world"),  # hanging loose beside the right knee, elbow back
              face={"exp_focus": 1.0})
    # the grip relaxes into a light hold as the beacon touches down: curled fingers would reach through the floor
    placed = merge(kneel, dict(held, fingers_l=dict(curl=0.2, thumb=-0.3, spread=0.4),
                               hand_l=dict(pos=tuple(wrist_place), dir=tuple(R_hand_place.col[1]),
                                           palm=tuple(R_hand_place.col[2]), space="world", elbow=(0.9, 0.35, 0.2))))
    placed = reach_point(ctx, placed, "l", lambda mm: mm["ORG_beacon"].translation, target)
    mp = ctx.probe(placed)
    bm = mp["ORG_beacon"]
    # CTRL_beacon_world takes over exactly the released beacon transform (the follower copies it 1:1)
    wloc = bm.translation
    Rw = bm.to_quaternion().to_matrix() @ ctx.posing.rest["CTRL_beacon_world"].to_3x3().inverted()
    eul = Rw.to_euler("YXZ")
    world = dict(world=tuple(wloc), world_rot=(math.degrees(eul.x), math.degrees(eul.z), math.degrees(eul.y)))
    released = merge(placed, dict(beacon=dict(place=1.0, hold=0.0, **world), grip=grip,
                                  fingers_l=dict(curl=0.05, spread=0.8)))
    lift_ = merge(kneel, dict(hand_l=dict(pos=tuple(Vector(placed["hand_l"]["pos"]) + Vector((0.03, 0.04, 0.13))),
                                          dir=placed["hand_l"]["dir"], palm=placed["hand_l"]["palm"], space="world",
                                          elbow=(0.9, 0.35, 0.2)),
                              fingers_l=dict(curl=0.0, spread=0.6), beacon=dict(place=1.0, **world), grip=grip,
                              head=(10, -8, 0)))
    front = merge(kneel, dict(held, pelvis=(0.02, 0.0, -0.20), pelvis_rot=(10, 6, 0), spine=(12, 10, -2),
                              head=(14, 6, 0), eyes=(6, 14),
                              hand_l=hand((0.33, -0.30, 1.01), (0.2, -0.8, -0.55), (-0.4, 0.45, -0.8),
                                          elbow=(0.9, 0.5, 0.2))))
    done = merge(COMBAT, dict(beacon=dict(place=1.0, **world), grip=grip))
    # carry the beacon over the raised knee on the way down
    over = merge(kneel, dict(held, pelvis=(0.015, -0.005, -0.34), hand_l=dict(
        pos=(0.17, -0.47, 0.57), dir=tuple(R_hand_place.col[1]), palm=tuple(R_hand_place.col[2]), space="world",
        elbow=(0.9, 0.35, 0.3))))

    frames = 48
    c = Clip("deploy", frames, entry="ready", exit="ready")
    c.feet_planted()
    c.key(0, COMBAT, "inout").key(8, reach, "inout").key(12, merge(at, dict(grip=grip)), "linear")
    c.key(13, merge(at, dict(held)), "inout").key(18, front, "inout").key(24, over, "linear").key(28, placed, "linear")
    c.key(29, released, "out").key(35, lift_, "inout").key(frames, done)
    c.event(13, "beacon_grab").event(29, "beacon_release").event(38, "recovery")
    c.interrupt = "disable or death: before 'beacon_release' the beacon returns to the belt, after it stays placed"
    c.notes = "beacon is carried on the belt, placed upright on the floor; the host spawns the world beacon at release"
    return c


# ---------------------------------------------------------------- uplink
def uplink_pose(ctx):
    base = P(RELAXED, pelvis=(0.0, 0.01, -0.075), pelvis_rot=(2, -8, 0), spine=(7, 4, 0), chest=(5, 4, 0),
             head=(22, 6, 0), neck=(10, 0, 0), eyes=(6, 14),
             foot_l=COMBAT["foot_l"], foot_r=COMBAT["foot_r"],
             hand_l=hand((0.02, -0.325, 1.245), (-0.93, -0.33, 0.14), (0.05, -0.35, -0.93), elbow=(0.9, 0.2, -0.35)),
             hand_r=hand((-0.11, -0.40, 1.35), (0.55, 0.05, -0.83), (0.2, 0.95, 0.2), elbow=(-0.9, 0.3, -0.3)),
             fingers_l=dict(curl=0.3), fingers_r=dict(curl=0.75, index=-0.7, thumb=-0.3),
             face={"exp_focus": 0.7})
    m = ctx.probe(base)
    wrist = m["ORG_hand_l"].translation
    fore = m["ORG_lowerarm_l"].translation
    touch = wrist.lerp(fore, 0.20) + Vector((0, -0.008, 0.036))
    return reach_point(ctx, base, "r", lambda mm: tip(ctx, mm, "index", "r"), touch)


def uplink_clips(ctx):
    pose = uplink_pose(ctx)
    s = clip_full("uplink_start", 22, entry="ready", exit="uplink_loop")
    lift_ = merge(pose, dict(hand_l=hand((0.12, -0.30, 1.19), (-0.7, -0.7, 0.14), (0.3, -0.2, -0.93),
                                         elbow=(0.9, 0.3, -0.35)),
                             hand_r=hand((-0.25, -0.26, 1.20), (0.2, -0.7, -0.6), (0.9, 0.3, 0.1),
                                         elbow=(-0.9, 0.5, -0.2)),
                             head=(10, 4, 0)))
    s.key(0, COMBAT, "inout").key(9, lift_, "inout")
    ready = merge(pose, {})
    ready["hand_r"] = dict(ready["hand_r"], pos=add3(ready["hand_r"]["pos"], (-0.02, -0.01, 0.05)))
    s.key(16, ready, "accel").key(19, pose, "out").key(22, pose)
    s.event(19, "uplink_begin")
    s.interrupt = "movement, hit or disable -> uplink_cancel"

    lp = clip_full("uplink_loop", 45, form="loop", entry="uplink_start", exit="uplink_end")
    lp.decimate = True
    taps = [0.0, 0.17, 0.30, 0.52, 0.68, 0.84]
    for f in range(46):
        t = (f % 45) / 45.0
        lift_amt = 0.0
        seg = max((k for k, a in enumerate(taps) if a <= t), default=0)
        a = taps[seg]
        b = taps[seg + 1] if seg + 1 < len(taps) else 1.0
        u = (t - a) / (b - a)
        lift_amt = math.sin(math.pi * u)
        slide = [(0, 0), (0.022, 0.006), (-0.018, -0.004), (0.010, -0.008), (-0.026, 0.006), (0.016, 0.004)]
        sx0, sz0 = slide[seg]
        sx1, sz1 = slide[(seg + 1) % len(taps)]
        w = u * u * (3 - 2 * u)
        br = 0.5 - 0.5 * math.cos(TAU * t)
        q = merge(pose, dict(chest=(5 - 1.0 * br, 1.2 * math.sin(TAU * t), 0),
                             head=(22 + 1.2 * math.sin(TAU * 2 * t), 6 + 2.0 * math.sin(TAU * t), 0),
                             eyes=(6 + 5 * math.sin(TAU * 3 * t), 14 + 1.5 * math.sin(TAU * 2 * t)),
                             face={"exp_focus": 0.7, "mouthPress": 0.15 * br}))
        q["hand_r"]["pos"] = add3(q["hand_r"]["pos"], ((sx0 + (sx1 - sx0) * w), -0.004 * lift_amt,
                                                       (sz0 + (sz1 - sz0) * w) + 0.030 * lift_amt))
        q["fingers_r"] = dict(curl=0.75, index=-0.7 + 0.12 * (1 - lift_amt), thumb=-0.3,
                              middle=0.1 * math.sin(TAU * 4 * t))
        if f in (0, 45):
            q = pose
        lp.key(f, q, "linear")

    e = clip_full("uplink_end", 18, entry="uplink_loop", exit="ready (a blink may follow)")
    confirm = merge(pose, {})
    confirm["hand_r"] = dict(confirm["hand_r"], pos=add3(confirm["hand_r"]["pos"], (0.0, 0.0, 0.07)))
    flick = merge(pose, dict(head=(-6, -4, 0), neck=(-2, 0, 0), chest=(-3, 0, 0), eyes=(-2, -2),
                             hand_r=hand((-0.30, -0.34, 1.62), (-0.2, -0.35, 0.92), (0.1, -0.92, -0.35),
                                         elbow=(-0.9, 0.3, -0.3)),
                             fingers_r=dict(curl=0.9, index=-0.85, middle=-0.85),
                             face={"exp_joy": 0.55}))
    e.key(0, pose, "out").key(3, confirm, "accel").key(5, pose, "out").key(10, flick, "inout").key(18, COMBAT)
    e.event(5, "uplink_complete")

    x = clip_full("uplink_cancel", 14, entry="uplink_loop (any phase)", exit="ready")
    drop = P(RELAXED, pelvis=(0.0, 0.03, -0.11), pelvis_rot=(2, -12, 0), head=(2, -16, 4), eyes=(-10, -2),
             spine=(0, -4, 0), foot_l=COMBAT["foot_l"], foot_r=COMBAT["foot_r"],
             hand_l=hand((0.34, -0.20, 1.04), (0.3, -0.7, -0.65), (-0.7, 0, -0.7)),
             hand_r=hand((-0.34, -0.20, 1.06), (-0.3, -0.7, -0.65), (0.7, 0, -0.7)),
             fingers_l=dict(curl=0.05, spread=0.7), fingers_r=dict(curl=0.05, spread=0.7),
             face={"exp_concern": 0.4, "exp_anger": 0.3})
    x.key(0, pose, "snap").key(5, drop, "out").key(14, COMBAT)
    x.event(1, "uplink_cancelled")
    return [s, lp, e, x]


def build(ctx):
    clips = [melee_1(), melee_2(), melee_3(), ranged_fire(), ranged_burst(), reload(ctx), cast_directional(),
             cast_ground(), cast_self()]
    clips += channel_clips(ctx) + charge_clips() + [deploy(ctx)] + uplink_clips(ctx)
    return clips
