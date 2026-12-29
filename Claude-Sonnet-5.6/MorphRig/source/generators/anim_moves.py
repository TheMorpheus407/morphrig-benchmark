"""Idles, starts and stops, turns and pivots, jump/fall/landing, root-motion dashes and blink."""
import math
from mathutils import Vector

from mg_params import FPS
from anim_core import rot, merge, mirror_pose
from anim_poses import RELAXED, COMBAT, WOUNDED, hand, foot, ANKLE
from anim_clip import Clip, sstep, lerp, lerp3
from anim_util import sample, blend, Path, FootTrack, planned_clip, to_world, to_local
import anim_gait

TAU = 2 * math.pi


def add3(a, b):
    return tuple(x + y for x, y in zip(a, b))


def loop_clip(cid, frames, fn, **kw):
    clip = Clip(cid, frames, form="loop", **kw)
    clip.decimate = True
    for f in range(frames + 1):
        clip.key(f, fn((f % frames) / frames), "linear")
    clip.feet_planted()
    return clip


# ---------------------------------------------------------------- idles
def idle_relaxed():
    def pose(t):
        sh = math.sin(TAU * t)
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)
        p = merge(RELAXED, dict(
            pelvis=(0.008 + 0.019 * sh, 0.004 * math.sin(TAU * t + 1.3), -0.012 - 0.004 * abs(sh)),
            pelvis_rot=(0, 2.0 * math.sin(TAU * t - 0.6), -0.8 - 1.6 * sh),
            spine=(1.0, -1.0 * math.sin(TAU * t - 0.6), 0.6 + 1.0 * sh),
            chest=(-0.5 - 1.5 * br, 0, 0.4 + 0.4 * sh),
            clav_l=(1.6 * br, 0), clav_r=(1.6 * br, 0),
            neck=(1.0 + 0.5 * br, 0, 0),
            head=(-1.0 + 0.8 * math.sin(TAU * 2 * t + 0.8), 6.0 * math.sin(TAU * t - 1.1), -0.6 * sh),
            eyes=(7.0 * math.sin(TAU * t - 0.8), 1.5 * math.sin(TAU * 2 * t)),
        ))
        for s, sx in (("l", 1), ("r", -1)):
            h = p["hand_" + s]
            h["pos"] = add3(h["pos"], (sx * 0.004 * br + 0.006 * math.sin(TAU * t - 0.4), 0.008 * math.sin(TAU * t - 1.0),
                                       0.004 * br))
        p["fingers_l"] = dict(curl=0.22 + 0.05 * math.sin(TAU * t - 1.6), pinky=0.10, ring=0.05)
        p["fingers_r"] = dict(curl=0.20 + 0.04 * math.sin(TAU * t + 0.4), pinky=0.08)
        return p
    return loop_clip("idle_relaxed", 96, pose, layer="locomotion", entry="locomotion", exit="locomotion")


def idle_combat():
    def pose(t):
        b = math.sin(TAU * 3 * t)
        sh = math.sin(TAU * t)
        br = 0.5 - 0.5 * math.cos(TAU * 3 * t)
        p = merge(COMBAT, dict(
            pelvis=add3(COMBAT["pelvis"], (0.014 * sh, -0.006 * sh, 0.010 * b)),
            pelvis_rot=(5, -14 + 2.5 * sh, 1.0 * sh),
            chest=(4 - 1.6 * br, 6 + 1.5 * math.sin(TAU * t + 1.0), 0),
            head=(-6 - 0.6 * b, 8 - 3.0 * sh, 0),
            eyes=(4 * math.sin(TAU * t + 0.6), 0),
            clav_l=(1.2 * br, 4), clav_r=(1.2 * br, 4),
        ))
        for s, sx in (("l", 1), ("r", -1)):
            h = p["hand_" + s]
            h["pos"] = add3(h["pos"], (0.010 * math.sin(TAU * t + sx), 0.012 * math.sin(TAU * 2 * t + 0.5 * sx),
                                       0.012 * math.sin(TAU * 3 * t + 1.1 * sx)))
        return p
    c = loop_clip("idle_combat", 75, pose, layer="locomotion", entry="locomotion", exit="locomotion")
    return c


def idle_wounded():
    def pose(t):
        br = 0.5 - 0.5 * math.cos(TAU * 3 * t)
        wince = sstep(0.42, 0.50, t) * (1 - sstep(0.58, 0.72, t))
        sh = math.sin(TAU * t)
        p = merge(WOUNDED, dict(
            pelvis=add3(WOUNDED["pelvis"], (0.006 * sh, 0.004 * sh, -0.006 * br - 0.012 * wince)),
            spine=(16 - 2.5 * br + 5 * wince, -4 + 1.5 * sh, -7 - 1.5 * wince),
            chest=(6 - 3.5 * br + 3 * wince, -2, -4),
            clav_l=(3 + 3.5 * br, 4), clav_r=(-4 + 2.0 * br, 6),
            head=(-9 + 6 * wince + 1.5 * br, 2 + 7 * sstep(0.7, 0.8, t) * (1 - sstep(0.93, 1.0, t)), 5 + 3 * wince),
            eyes=(9 * sstep(0.68, 0.76, t) * (1 - sstep(0.92, 0.98, t)), 2),
            face={"exp_pain": 0.40 + 0.45 * wince, "exp_concern": 0.25, "jawOpen": 0.06 + 0.10 * br},
        ))
        h = p["hand_l"]
        h["pos"] = add3(h["pos"], (0, 0.006 * br, 0.008 * br))
        return p
    return loop_clip("idle_wounded", 90, pose, layer="locomotion", entry="locomotion", exit="locomotion")


# ---------------------------------------------------------------- starts, stops, turns, pivots
def feet_of(pose):
    """World position / yaw of both feet of a standing pose."""
    return {s: (Vector(pose["foot_" + s]["pos"]), pose["foot_" + s].get("yaw", 0.0)) for s in ("l", "r")}


def body_only(pose):
    return {k: v for k, v in pose.items() if not k.startswith("foot_")}


def as_ik_arms(pose):
    """Replace FK arm specs by equivalent IK specs so that transitions blend without flips."""
    from mg_params import J
    from mg_skeleton import mx
    out = dict(pose)
    for s, sx in (("l", 1), ("r", -1)):
        arm = out.pop("arm_" + s, None)
        if arm is None:
            continue
        S = mx(J["upperarm"], s)
        up = Vector(arm["upper"]).normalized()
        lo = Vector(arm["lower"]).normalized()
        lu = (mx(J["lowerarm"], s) - S).length
        lf = (mx(J["hand"], s) - mx(J["lowerarm"], s)).length
        elbow = S + up * lu
        wrist = elbow + lo * lf
        mid = (S + wrist) * 0.5
        out["hand_" + s] = hand(tuple(wrist), tuple(lo), arm.get("palm", (-sx, 0, 0)), "chest",
                                tuple((elbow - mid).normalized()))
    return out


def run_pose(phase, key="f", params=anim_gait.RUN):
    g = anim_gait.Gait(params, key)
    pose, planted = g.pose(phase)
    return pose


def start_f():
    frames = 20
    speed = 4.0
    path = Path(frames, velocity=lambda f: (0.0, -speed * sstep(0, 19, f)))
    end = run_pose(0.5)
    idle = feet_of(RELAXED)
    end_l = to_world(end["foot_l"]["pos"], path, frames)
    end_r = to_world(end["foot_r"]["pos"], path, frames)
    left = FootTrack("l")
    right = FootTrack("r")
    left.plant(0, 3, idle["l"][0], idle["l"][1], roll_out=28)
    left.plant(8, 14, (0.085, path(8)[1] - 0.24, ANKLE), 2, roll_in=-8, roll_out=44, settle=3)
    left.plant(frames + 2, frames + 2, end_l, 4)
    right.plant(0, 9, idle["r"][0], idle["r"][1], roll_out=44, settle=4)
    right.plant(19, frames, end_r, -4, roll_in=end["foot_r"].get("roll", 0.0), roll_out=end["foot_r"].get("roll", 0.0))
    lean = merge(COMBAT, dict(pelvis=(0.0, -0.085, -0.075), pelvis_rot=(12, 0, 0), spine=(9, 6, 0), chest=(2, 6, 0),
                              head=(-12, -4, 0), face={"exp_focus": 0.7},
                              hand_l=hand((0.20, -0.02, 1.02), (0.0, -0.45, -0.9), (-1, 0, 0), elbow=(0.4, 0.9, 0.1)),
                              hand_r=hand((-0.19, -0.26, 1.14), (0.0, -0.85, 0.1), (1, 0, 0), elbow=(-0.4, 0.9, -0.3))))
    drive = merge(lean, dict(pelvis=(0.0, -0.05, -0.065), pelvis_rot=(13, -6, 0),
                             hand_l=hand((0.17, -0.27, 1.17), (0.0, -0.75, 0.45), (-1, 0, 0), elbow=(0.4, 0.8, -0.4)),
                             hand_r=hand((-0.23, 0.12, 1.02), (0.0, 0.2, -1), (1, 0, 0), elbow=(-0.3, 1, 0))))
    keys = [(0, body_only(RELAXED), None), (5, body_only(lean), None), (11, body_only(drive), None),
            (frames, body_only(as_ik_arms(end)), None)]
    clip = Clip("start_f", frames, entry="idle", exit="run_f phase 0.5")
    clip.layer = "locomotion"
    planned_clip(clip, keys, left, right, path, lift=0.13)
    clip.event(8, "foot_l")
    clip.event(19, "foot_r")
    clip.speed = speed * 100
    clip.notes = "host accelerates 0 -> 400 cm/s (smoothstep); ends on run_f phase 0.5"
    return clip


def stop_f():
    frames = 24
    speed = 4.0
    path = Path(frames, velocity=lambda f: (0.0, -speed * (1 - sstep(0, 15, f))))
    begin = run_pose(0.5)
    combat = feet_of(COMBAT)
    final_l = to_world(combat["l"][0], path, frames)
    final_r = to_world(combat["r"][0], path, frames)
    left = FootTrack("l")
    right = FootTrack("r")
    right.plant(0, 6, to_world(begin["foot_r"]["pos"], path, 0), -4, roll_in=begin["foot_r"].get("roll", 0.0),
                roll_out=40)
    left.plant(-6, -1, to_world(begin["foot_l"]["pos"], path, 0), 4, roll_out=0)
    left.plant(7, frames, final_l, combat["l"][1], roll_in=-18, settle=4)
    right.plant(14, frames, final_r, combat["r"][1], roll_in=12, settle=3)
    brake = merge(COMBAT, dict(pelvis=(0.0, 0.07, -0.14), pelvis_rot=(-7, -6, 0), spine=(-3, 2, 0), chest=(4, 4, 0),
                               head=(-2, 3, 0), face={"exp_focus": 0.9, "mouthPress": 0.3},
                               hand_l=hand((0.34, -0.20, 1.12), (0.3, -0.9, 0.0), (0, 0, -1), elbow=(0.8, 0.3, -0.5)),
                               hand_r=hand((-0.34, -0.05, 1.05), (-0.3, -0.8, -0.2), (0, 0, -1), elbow=(-0.8, 0.5, -0.3))))
    settle = merge(COMBAT, dict(pelvis=(0.0, -0.005, -0.105), pelvis_rot=(9, -14, 0), spine=(11, 4, 0)))
    keys = [(0, body_only(as_ik_arms(begin)), None), (7, body_only(brake), None), (15, body_only(settle), None),
            (frames, body_only(COMBAT), None)]
    clip = Clip("stop_f", frames, entry="run_f phase 0.5", exit="idle_combat")
    clip.layer = "locomotion"
    planned_clip(clip, keys, left, right, path, lift=0.11)
    clip.event(7, "foot_l")
    clip.event(14, "foot_r")
    clip.speed = speed * 100
    clip.notes = "host decelerates 400 -> 0 cm/s (1 - smoothstep over 0.5 s); ends in the combat stance"
    return clip


def turn(cid, sign):
    frames = 22
    yaw = lambda f: sign * 90.0 * sstep(2, 18, f)
    path = Path(frames, yaw=yaw)
    idle = feet_of(RELAXED)
    final = {s: (rot(0, sign * 90, 0) @ idle[s][0], idle[s][1] + sign * 90) for s in ("l", "r")}
    lead, trail = ("l", "r") if sign > 0 else ("r", "l")
    tracks = {"l": FootTrack("l"), "r": FootTrack("r")}
    tracks[lead].plant(0, 3, idle[lead][0], idle[lead][1], roll_out=14)
    tracks[lead].plant(11, frames, final[lead][0], final[lead][1], roll_in=10, settle=3)
    tracks[trail].plant(0, 10, idle[trail][0], idle[trail][1], roll_out=20, settle=4)
    tracks[trail].plant(18, frames, final[trail][0], final[trail][1], roll_in=8, settle=3)
    look = merge(RELAXED, dict(head=(-2, sign * 34, 0), neck=(0, sign * 12, 0), chest=(0, sign * 8, 0),
                               eyes=(sign * 14, 0), pelvis=(0.0, 0.0, -0.035)))
    mid = merge(RELAXED, dict(head=(-2, sign * 16, 0), chest=(2, sign * 12, sign * 3), spine=(3, sign * 8, 0),
                              pelvis=(0.0, 0.0, -0.055), pelvis_rot=(3, 0, sign * 3),
                              hand_l=hand((0.30, -0.06, 0.98), (0.2, -0.3, -1), (-1, 0.1, 0)),
                              hand_r=hand((-0.30, -0.06, 0.98), (-0.2, -0.3, -1), (1, 0.1, 0))))
    settle = merge(RELAXED, dict(pelvis=(0.004, 0.0, -0.028), head=(1, -sign * 3, 0)))
    keys = [(0, body_only(RELAXED), None), (5, body_only(look), None), (11, body_only(mid), None),
            (18, body_only(settle), None), (frames, body_only(RELAXED), None)]
    clip = Clip(cid, frames, entry="idle", exit="idle")
    clip.layer = "locomotion"
    planned_clip(clip, keys, tracks["l"], tracks["r"], path, lift=0.075)
    clip.event(11, "foot_" + lead)
    clip.event(18, "foot_" + trail)
    clip.notes = "host yaws %+d deg following smoothstep(frames 2..18); feet stay planted in the world" % (sign * 90)
    return clip


def pivot(cid, sign):
    """Moving 180 degree change of direction. sign +1 turns left."""
    frames = 26
    speed = 4.0

    def vel(f):
        return (0.0, -speed * (1 - sstep(0, 12, f)) + speed * sstep(12, 25, f))

    yaw = lambda f: sign * 180.0 * sstep(4, 18, f)
    path = Path(frames, velocity=vel, yaw=yaw)
    phase0 = 0.0 if sign > 0 else 0.5
    plant_side, other = ("l", "r") if sign > 0 else ("r", "l")
    sxp = 1 if plant_side == "l" else -1
    begin = run_pose(phase0)
    end = run_pose((phase0 + 0.5) % 1.0)
    tracks = {"l": FootTrack("l"), "r": FootTrack("r")}
    p0 = to_world(begin["foot_" + plant_side]["pos"], path, 0)
    tracks[plant_side].plant(0, 8, p0, sxp * 6, roll_in=-10, roll_out=30, settle=4)
    ayaw8 = path(8)[2]
    q = to_world((-sxp * 0.19, -0.05, ANKLE), path, 9)
    tracks[other].plant(-6, -1, to_world(begin["foot_" + other]["pos"], path, 0), -sxp * 6)
    tracks[other].plant(8, 15, q, sign * 80, roll_out=40, settle=3)
    drive = to_world((sxp * 0.11, -0.22, ANKLE), path, 17)
    tracks[plant_side].plant(15, 21, drive, sign * 180 + sxp * 4, roll_in=-6, roll_out=46, settle=3)
    end_plant = to_world(end["foot_" + plant_side]["pos"], path, frames)
    tracks[plant_side].plant(frames + 3, frames + 3, end_plant, sign * 180)
    end_other = to_world(end["foot_" + other]["pos"], path, frames)
    tracks[other].plant(25, frames, end_other, sign * 180 - sxp * 4, roll_in=end["foot_" + other].get("roll", 0),
                        roll_out=end["foot_" + other].get("roll", 0))
    brake = merge(COMBAT, dict(pelvis=(sxp * 0.02, 0.06, -0.19), pelvis_rot=(2, sign * 30, -sign * 8),
                               spine=(12, sign * 16, 0), chest=(4, sign * 14, 0), head=(-10, sign * 32, 0),
                               eyes=(sign * 18, 0), face={"exp_focus": 1.0},
                               hand_l=hand((0.34, -0.16, 1.10), (0.3, -0.8, -0.2), (0, 0, -1)),
                               hand_r=hand((-0.34, -0.16, 1.10), (-0.3, -0.8, -0.2), (0, 0, -1))))
    swing = merge(brake, dict(pelvis=(0.0, -0.02, -0.17), pelvis_rot=(12, -sign * 12, 0), spine=(12, sign * 6, 0),
                              chest=(4, sign * 4, 0), head=(-10, sign * 6, 0)))
    keys = [(0, body_only(as_ik_arms(begin)), None), (8, body_only(brake), None), (15, body_only(swing), None),
            (frames, body_only(as_ik_arms(end)), None)]
    clip = Clip(cid, frames, entry="run_f phase %.1f" % phase0, exit="run_f phase %.1f" % ((phase0 + 0.5) % 1))
    clip.layer = "locomotion"
    planned_clip(clip, keys, tracks["l"], tracks["r"], path, lift=0.12)
    clip.event(8, "foot_" + other)
    clip.event(15, "foot_" + plant_side)
    clip.speed = speed * 100
    clip.notes = ("host brakes 400->0 (frames 0..12) then accelerates backwards, yawing %+d deg over frames 4..18"
                  % (sign * 180))
    return clip


# ---------------------------------------------------------------- jumping and falling
AIR = merge(COMBAT, dict(
    pelvis=(0.0, 0.0, -0.035), pelvis_rot=(6, -4, 0), spine=(7, 2, 0), chest=(2, 2, 0), head=(-4, 2, 0),
    hand_l=hand((0.40, -0.20, 1.16), (0.35, -0.85, 0.05), (0, 0, -1), elbow=(0.6, 0.5, -0.6)),
    hand_r=hand((-0.40, -0.12, 1.10), (-0.4, -0.75, -0.1), (0, 0, -1), elbow=(-0.6, 0.5, -0.6)),
    foot_l=foot((0.11, -0.18, 0.38), yaw=6, pitch=12), foot_r=foot((-0.12, 0.17, 0.26), yaw=-12, pitch=34),
    fingers_l=dict(curl=0.15, spread=0.35), fingers_r=dict(curl=0.3, spread=0.2),
    face={"exp_focus": 0.7},
))


def air_pose(t):
    a = math.sin(TAU * t)
    c = math.cos(TAU * t)
    p = merge(AIR, dict(
        pelvis=add3(AIR["pelvis"], (0.0, 0.0, 0.008 * a)),
        chest=(2 - 1.6 * a, 2, 0), head=(-4 + 1.5 * a, 2, 0),
        foot_l=foot((0.11, -0.18 + 0.025 * a, 0.38 + 0.022 * c), yaw=6, pitch=12 + 5 * a),
        foot_r=foot((-0.12, 0.17 - 0.02 * a, 0.26 - 0.018 * c), yaw=-12, pitch=34 - 5 * a)))
    for s, sx in (("l", 1), ("r", -1)):
        h = p["hand_" + s]
        h["pos"] = add3(h["pos"], (sx * 0.014 * a, 0.012 * c, 0.022 * a))
    return p


def jump_start():
    frames = 16
    crouch = merge(COMBAT, dict(
        pelvis=(0.0, 0.05, -0.27), pelvis_rot=(16, -3, 0), spine=(20, 0, 0), chest=(8, 0, 0), head=(-24, 2, 0),
        hand_l=hand((0.29, 0.22, 1.00), (0.15, 0.4, -0.9), (-1, 0, 0), elbow=(0.6, 0.8, 0.2)),
        hand_r=hand((-0.29, 0.22, 1.00), (-0.15, 0.4, -0.9), (1, 0, 0), elbow=(-0.6, 0.8, 0.2)),
        face={"exp_focus": 0.9, "mouthPress": 0.35}))
    swing = merge(COMBAT, dict(
        pelvis=(0.0, 0.0, -0.13), pelvis_rot=(10, -3, 0), spine=(8, 0, 0), head=(-12, 0, 0),
        hand_l=hand((0.31, -0.10, 1.00), (0.1, -0.5, -0.85), (-1, 0, 0), elbow=(0.8, 0.6, -0.2)),
        hand_r=hand((-0.31, -0.10, 1.00), (-0.1, -0.5, -0.85), (1, 0, 0), elbow=(-0.8, 0.6, -0.2)),
        face={"exp_focus": 0.9}))
    push = merge(COMBAT, dict(
        pelvis=(0.0, -0.035, 0.005), pelvis_rot=(5, -3, 0), spine=(-2, 0, 0), chest=(-6, 0, 0), head=(-4, 0, 0),
        clav_l=(10, 6), clav_r=(10, 6),
        hand_l=hand((0.27, -0.38, 1.40), (0.0, -0.6, 0.8), (-1, 0, 0), elbow=(0.7, 0.3, -0.6)),
        hand_r=hand((-0.27, -0.34, 1.36), (0.0, -0.6, 0.8), (1, 0, 0), elbow=(-0.7, 0.3, -0.6)),
        face={"exp_focus": 0.8, "jawOpen": 0.14}))
    end = air_pose(0.0)
    idle = feet_of(COMBAT)
    tracks = {}
    for s, roll in (("l", 46), ("r", 52)):
        tr = FootTrack(s)
        tr.plant(0, 11, idle[s][0], idle[s][1], roll_out=roll, settle=4)
        e = end["foot_" + s]
        tr.plant(frames, frames, e["pos"], e["yaw"], pitch=e["pitch"])
        tracks[s] = tr
    keys = [(0, body_only(COMBAT), None), (6, body_only(crouch), "accel"), (9, body_only(swing), "linear"),
            (12, body_only(push), "out"), (frames, body_only(end), None)]
    clip = Clip("jump_start", frames, entry="locomotion", exit="jump_air")
    planned_clip(clip, keys, tracks["l"], tracks["r"], lift=0.13, fit=False)
    clip.travel = None
    clip.event(11, "takeoff")
    clip.notes = "anticipation 0-6, extension 6-11; the host launches the capsule at 'takeoff'"
    return clip


def jump_air():
    clip = Clip("jump_air", 30, form="loop", entry="jump_start", exit="jump_land")
    clip.decimate = True
    for f in range(31):
        clip.key(f, air_pose((f % 30) / 30), "linear")
    return clip


def jump_land():
    frames = 20
    touch = merge(COMBAT, dict(
        pelvis=(0.0, 0.0, -0.085), pelvis_rot=(8, -8, 0),
        hand_l=hand((0.36, -0.24, 1.10), (0.3, -0.9, -0.1), (0, 0, -1)),
        hand_r=hand((-0.36, -0.16, 1.05), (-0.3, -0.85, -0.2), (0, 0, -1))))
    deep = merge(COMBAT, dict(
        pelvis=(0.0, 0.055, -0.245), pelvis_rot=(16, -12, 0), spine=(18, 4, 0), chest=(8, 4, 0), head=(-22, 8, 0),
        hand_l=hand((0.22, -0.40, 0.92), (0.0, -0.9, -0.35), (0, 0, -1), elbow=(0.8, 0.3, -0.4)),
        hand_r=hand((-0.30, -0.22, 0.86), (0.0, -0.8, -0.6), (0, 0, -1), elbow=(-0.8, 0.3, -0.4)),
        face={"exp_focus": 0.9, "mouthPress": 0.5}))
    rise = merge(COMBAT, dict(pelvis=(0.0, 0.018, -0.055), pelvis_rot=(4, -14, 0)))
    begin = air_pose(0.0)
    idle = feet_of(COMBAT)
    tracks = {}
    for s, roll in (("l", 16), ("r", 24)):
        tr = FootTrack(s)
        b = begin["foot_" + s]
        tr.plant(-8, 0, b["pos"], b["yaw"], pitch=b["pitch"])
        tr.plant(3, frames, idle[s][0], idle[s][1], roll_in=roll, settle=4)
        tracks[s] = tr
    keys = [(0, body_only(begin), "accel"), (3, body_only(touch), "out"), (7, body_only(deep), "inout"),
            (15, body_only(rise), "inout"), (frames, body_only(COMBAT), None)]
    clip = Clip("jump_land", frames, entry="jump_air", exit="locomotion")
    planned_clip(clip, keys, tracks["l"], tracks["r"], lift=0.0, fit=False)
    clip.travel = None
    clip.event(3, "land")
    return clip


FALL = merge(COMBAT, dict(
    pelvis=(0.0, 0.02, -0.03), pelvis_rot=(-9, 0, 0), spine=(-6, 0, 0), chest=(-4, 0, 0), head=(16, 0, 0),
    neck=(6, 0, 0), clav_l=(14, 0), clav_r=(14, 0),
    hand_l=hand((0.55, -0.12, 1.55), (0.55, -0.4, 0.7), (0, -0.9, -0.2), elbow=(0.5, 0.6, -0.6)),
    hand_r=hand((-0.55, -0.05, 1.45), (-0.65, -0.3, 0.55), (0, -0.9, -0.2), elbow=(-0.5, 0.6, -0.6)),
    foot_l=foot((0.19, -0.14, 0.27), yaw=14, pitch=16), foot_r=foot((-0.20, 0.20, 0.36), yaw=-22, pitch=30),
    fingers_l=dict(curl=0.05, spread=0.7), fingers_r=dict(curl=0.15, spread=0.5),
    face={"exp_concern": 0.6, "wide_L": 0.4, "wide_R": 0.4, "jawOpen": 0.2},
))


def fall_pose(t):
        a, c = math.sin(TAU * t), math.cos(TAU * t)
        a2 = math.sin(TAU * 2 * t)
        p = merge(FALL, dict(
            pelvis=add3(FALL["pelvis"], (0.008 * a, 0, 0.006 * a2)),
            pelvis_rot=(-9 + 3 * c, 4 * a, 3 * a), chest=(-4 - 2 * c, -4 * a, -3 * a),
            head=(16 + 3 * a2, 8 * a, 0), eyes=(8 * a, 12),
            foot_l=foot((0.19, -0.14 + 0.10 * a, 0.27 + 0.08 * c), yaw=14, pitch=16 + 14 * a),
            foot_r=foot((-0.20, 0.20 - 0.10 * a, 0.36 - 0.08 * c), yaw=-22, pitch=30 - 14 * a)))
        for s, sx, ph in (("l", 1, 0.0), ("r", -1, math.pi)):
            h = p["hand_" + s]
            h["pos"] = add3(h["pos"], (sx * 0.05 * math.sin(TAU * t + ph), 0.09 * math.cos(TAU * t + ph),
                                       0.09 * math.sin(TAU * t + ph + 0.8)))
        return p


def fall():
    clip = Clip("fall", 30, form="loop", entry="locomotion", exit="land_heavy")
    clip.decimate = True
    for f in range(31):
        clip.key(f, fall_pose((f % 30) / 30), "linear")
    clip.air_drag = (0.0, 0.0)
    return clip


def land_heavy():
    frames = 36
    f0 = fall_pose(0.0)
    hit = merge(COMBAT, dict(
        pelvis=(0.0, 0.03, -0.27), pelvis_rot=(14, 0, 0), spine=(16, 0, 0), chest=(6, 0, 0), head=(-6, 0, 0),
        hand_l=hand((0.42, -0.20, 1.02), (0.4, -0.8, -0.3), (0, 0, -1)),
        hand_r=hand((-0.30, -0.36, 0.90), (0.0, -0.6, -0.8), (0, 0, -1)),
        face={"exp_pain": 0.75}))
    deep = merge(hit, dict(
        pelvis=(-0.02, 0.05, -0.455), pelvis_rot=(46, -8, 4), spine=(36, 0, 4), chest=(16, 0, 0), head=(-30, 0, 4),
        neck=(-16, 0, 0), clav_r=(-8, 14),
        hand_r=dict(pos=(-0.24, -0.40, 0.085), dir=(0.1, -0.95, -0.12), palm=(0, 0, -1), space="world",
                    elbow=(-1, 0.3, 0.2)),
        hand_l=hand((0.48, 0.05, 1.00), (0.7, 0.2, -0.5), (0, 0, -1), elbow=(0.3, 1, 0.2)),
        foot_r=dict(knee=(-0.2, -0.45, -1)),
        fingers_r=dict(curl=0.7), face={"exp_pain": 0.55, "exp_focus": 0.4}))
    breathe = merge(deep, dict(pelvis=(-0.02, 0.05, -0.44), chest=(12, 0, 0), head=(-40, 4, 0), eyes=(0, -6),
                               face={"exp_focus": 0.9, "jawOpen": 0.1}))
    rise = merge(COMBAT, dict(
        pelvis=(0.0, 0.03, -0.25), pelvis_rot=(18, -12, 0), spine=(18, 0, 0), head=(-20, 8, 0),
        hand_r=hand((-0.30, -0.30, 0.95), (0.1, -0.85, -0.3), (0, 0, -1))))
    idle = feet_of(COMBAT)
    left = FootTrack("l")
    left.plant(-8, 0, f0["foot_l"]["pos"], 14, pitch=f0["foot_l"]["pitch"])
    left.plant(3, 24, (0.19, -0.22, ANKLE), 14, roll_in=10, settle=3)
    left.plant(29, frames, idle["l"][0], idle["l"][1])
    right = FootTrack("r")
    right.plant(-8, 0, f0["foot_r"]["pos"], -22, pitch=f0["foot_r"]["pitch"])
    right.plant(3, 4, (-0.21, 0.24, ANKLE), -24, roll_in=20, roll_out=30, settle=1)
    right.plant(9, 21, (-0.20, 0.47, 0.090), -16, roll_in=60, roll_out=60, settle=2)   # on the toes, on the floor
    right.plant(28, frames, idle["r"][0], idle["r"][1], roll_in=12)
    keys = [(0, body_only(f0), "accel"), (3, body_only(hit), "out"), (9, body_only(deep), "inout"),
            (17, body_only(breathe), "inout"), (27, body_only(rise), "inout"), (frames, body_only(COMBAT), None)]
    # knee direction for the kneeling leg
    keys = [(f, dict(p, foot_r=dict(knee=(-0.2, -0.45, -1))) if 9 <= f <= 17 else p, e) for f, p, e in keys]
    clip = Clip("land_heavy", frames, entry="fall", exit="idle_combat")
    planned_clip(clip, keys, left, right, lift=0.07, fit=False)
    clip.travel = None
    clip.event(3, "land")
    clip.event(9, "body_impact")
    return clip


# ---------------------------------------------------------------- dashes (root motion)
def dash_profile(f):
    """Fraction of the 2 m travelled at frame f of 15."""
    pts = [(0, 0.0), (2, 0.015), (3, 0.075), (5, 0.34), (7, 0.62), (9, 0.83), (11, 0.95), (13, 0.99), (15, 1.0)]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if a <= f <= b:
            t = (f - a) / (b - a)
            return va + (vb - va) * t
    return 1.0


def dash(cid, direction, body):
    """Root motion dash of 2 m. direction = character-space unit vector."""
    frames = 15
    d = Vector(direction)
    travel = lambda f: d * (2.0 * dash_profile(f))
    combat = feet_of(COMBAT)
    push_foot = "r" if (d.y < -0.5 or d.x > 0.5) else "l"
    lead_foot = "l" if push_foot == "r" else "r"
    tracks = {"l": FootTrack("l"), "r": FootTrack("r")}
    tracks[push_foot].plant(0, 4, combat[push_foot][0], combat[push_foot][1], roll_out=40 if d.y < 0 else 18,
                            settle=3)
    tracks[lead_foot].plant(0, 2, combat[lead_foot][0], combat[lead_foot][1], roll_out=16)
    end = d * 2.0
    tracks[lead_foot].plant(9, frames, combat[lead_foot][0] + end, combat[lead_foot][1], roll_in=-12 if d.y < 0 else 8)
    tracks[push_foot].plant(11, frames, combat[push_foot][0] + end, combat[push_foot][1], roll_in=10)
    keys = [(0, body_only(COMBAT), None), (3, body_only(body["load"]), "accel"), (6, body_only(body["glide"]), None),
            (10, body_only(body["brake"]), None), (frames, body_only(COMBAT), None)]
    clip = Clip(cid, frames, root="root_motion", entry="locomotion", exit="locomotion")
    clip.decimate = True
    poses = []
    for f in range(frames + 1):
        pose = sample(keys, f)
        r = travel(f)
        pose["root"] = (r.x, r.y, 0.0, 0.0)
        for s in ("l", "r"):
            pos, yaw, roll, pitch, planted = tracks[s].at(f, 0.085)
            rel = pos - r
            pose["foot_" + s] = dict(pos=(rel.x, rel.y, rel.z), yaw=yaw, pitch=pitch, roll=roll, bank=0.0, toe=0.0)
        poses.append(pose)
    from anim_clip import pelvis_fit
    need = [pelvis_fit(p) for p in poses]
    need = [max(need[i], 0.6 * (need[max(i - 1, 0)] + need[min(i + 1, frames)]) / 1.2) for i in range(frames + 1)]
    for p, n in zip(poses, need):
        px, py, pz = p["pelvis"]
        p["pelvis"] = (px, py, pz - n)
    for f, p in enumerate(poses):
        clip.key(f, p, "linear")
    for s in ("l", "r"):
        for a, b in tracks[s].intervals():
            clip.planted(s, a, b)
    # world = clip space + root translation (the root bone carries the motion)
    clip.event(3, "dash_start")
    clip.event(10, "land")
    clip.speed = 2.0 / (frames / FPS) * 100
    clip.air_drag = (d.x * 4.0, d.y * 4.0)
    clip.notes = "root motion: 200 cm; the capsule follows the root bone"
    return clip


def dashes():
    base = COMBAT
    f_body = dict(
        load=merge(base, dict(pelvis=(0, -0.02, -0.22), pelvis_rot=(16, -8, 0), spine=(14, 0, 0), head=(-20, 6, 0),
                              hand_l=hand((0.30, -0.02, 1.04), (0.0, -0.45, -0.9), (-1, 0, 0)),
                              hand_r=hand((-0.28, -0.20, 1.02), (0.05, -0.85, -0.15), (1, 0, -0.2)),
                              face={"exp_focus": 1.0, "mouthPress": 0.4})),
        glide=merge(base, dict(pelvis=(0, -0.08, -0.25), pelvis_rot=(27, -4, 0), spine=(16, 0, 0), head=(-34, 2, 0),
                               hand_l=hand((0.31, 0.22, 1.06), (0.1, 0.55, -0.82), (-1, 0, 0), elbow=(0.6, 0.6, 0.4)),
                               hand_r=hand((-0.31, 0.18, 1.04), (-0.1, 0.55, -0.82), (1, 0, 0), elbow=(-0.6, 0.6, 0.4)),
                               face={"exp_focus": 1.0})),
        brake=merge(base, dict(pelvis=(0, 0.06, -0.19), pelvis_rot=(-2, -10, 0), spine=(6, 2, 0), head=(-6, 6, 0),
                               hand_l=hand((0.34, -0.24, 1.16), (0.3, -0.9, 0.1), (0, 0, -1)),
                               hand_r=hand((-0.34, -0.10, 1.05), (-0.3, -0.85, -0.2), (0, 0, -1)))))
    b_body = dict(
        load=merge(base, dict(pelvis=(0, -0.03, -0.20), pelvis_rot=(14, -14, 0), head=(-16, 8, 0),
                              face={"exp_focus": 1.0})),
        glide=merge(base, dict(pelvis=(0, 0.07, -0.16), pelvis_rot=(-12, -14, 0), spine=(-6, 4, 0), chest=(-2, 4, 0),
                               head=(10, 8, 0),
                               hand_l=hand((0.24, -0.46, 1.24), (0.0, -0.95, 0.2), (0, 0, -1)),
                               hand_r=hand((-0.30, -0.38, 1.18), (0.0, -0.9, 0.1), (0, 0, -1)),
                               face={"exp_focus": 0.8, "wide_L": 0.3, "wide_R": 0.3})),
        brake=merge(base, dict(pelvis=(0, -0.02, -0.21), pelvis_rot=(16, -14, 0), spine=(12, 4, 0), head=(-18, 8, 0))))

    def side_body(sx):
        return dict(
            load=merge(base, dict(pelvis=(-sx * 0.07, 0.02, -0.20), pelvis_rot=(8, -10, -sx * 10), spine=(10, 0, sx * 4),
                                  head=(-10, sx * 14, 0), eyes=(sx * 18, 0), face={"exp_focus": 1.0})),
            glide=merge(base, dict(pelvis=(sx * 0.06, 0.0, -0.24), pelvis_rot=(8, -8, sx * 18), spine=(10, 0, sx * 8),
                                   chest=(2, 0, sx * 4), head=(-10, sx * 16, -sx * 18), eyes=(sx * 20, 0),
                                   hand_l=hand((0.34 + 0.10 * (sx > 0), -0.16, 1.16), (0.6 * sx, -0.7, 0), (0, 0, -1)),
                                   hand_r=hand((-0.34 - 0.10 * (sx < 0), -0.12, 1.12), (0.6 * sx, -0.7, -0.1), (0, 0, -1)))),
            brake=merge(base, dict(pelvis=(sx * 0.04, 0.02, -0.20), pelvis_rot=(8, -12, -sx * 8), spine=(9, 2, -sx * 6),
                                   head=(-10, 8, sx * 4))))

    return [dash("dash_f", (0, -1, 0), f_body), dash("dash_b", (0, 1, 0), b_body),
            dash("dash_l", (1, 0, 0), side_body(1)), dash("dash_r", (-1, 0, 0), side_body(-1))]


# ---------------------------------------------------------------- blink
BLINK_POSE = merge(COMBAT, dict(
    pelvis=(0.0, 0.01, -0.25), pelvis_rot=(12, -6, 0), spine=(18, 2, 0), chest=(10, 0, 0), head=(14, 0, 0),
    neck=(8, 0, 0), clav_l=(2, 16), clav_r=(2, 16),
    hand_l=hand((-0.075, -0.235, 1.31), (-0.75, -0.2, 0.62), (0.2, 0.95, 0.15), elbow=(0.9, -0.1, -0.5)),
    hand_r=hand((0.065, -0.33, 1.19), (0.75, -0.2, 0.55), (-0.2, 0.95, 0.15), elbow=(-0.9, -0.1, -0.5)),
    fingers_l=dict(curl=0.75), fingers_r=dict(curl=0.75),
    face={"blink_L": 1.0, "blink_R": 1.0, "exp_focus": 0.8, "mouthPress": 0.4},
))


def blink_out():
    pre = merge(COMBAT, dict(pelvis=(0.0, 0.02, -0.12), chest=(-4, 6, 0), head=(-8, 4, 0),
                             hand_l=hand((0.34, -0.20, 1.18), (0.4, -0.8, 0.3), (0, 0, -1)),
                             hand_r=hand((-0.34, -0.16, 1.14), (-0.4, -0.8, 0.2), (0, 0, -1)),
                             fingers_l=dict(curl=0.0, spread=0.8), fingers_r=dict(curl=0.0, spread=0.8),
                             face={"exp_focus": 0.9, "wide_L": 0.3, "wide_R": 0.3}))
    fold = merge(BLINK_POSE, dict(
        pelvis=(0.0, 0.015, -0.19), head=(6, 0, 0), chest=(4, 2, 0),
        hand_l=hand((0.085, -0.335, 1.255), (-0.55, -0.62, 0.56), (0.05, 0.62, -0.78), elbow=(0.9, 0.1, -0.5)),
        hand_r=hand((-0.085, -0.345, 1.215), (0.55, -0.62, 0.56), (-0.05, 0.62, -0.78), elbow=(-0.9, 0.1, -0.5)),
        face={"blink_L": 0.3, "blink_R": 0.3, "exp_focus": 0.9}))
    clip = Clip("blink_out", 10, entry="locomotion", exit="blink_in")
    clip.blinks = False
    clip.key(0, COMBAT, "out").key(3, pre, "linear").key(7, fold, "linear").key(10, BLINK_POSE)
    clip.feet_planted()
    clip.event(9, "blink_teleport")
    clip.notes = "disappearance: the host hides/teleports the actor at 'blink_teleport'; no travel is baked"
    return clip


def blink_in():
    burst = merge(COMBAT, dict(
        pelvis=(0.0, 0.0, -0.035), pelvis_rot=(0, -12, 0), spine=(-3, 3, 0), chest=(-8, 4, 0), head=(-10, 6, 0),
        clav_l=(12, -6), clav_r=(12, -6),
        hand_l=hand((0.52, -0.12, 1.22), (0.85, -0.45, -0.1), (0, -0.4, -0.9), elbow=(0.3, 0.8, -0.5)),
        hand_r=hand((-0.52, -0.08, 1.18), (-0.85, -0.45, -0.1), (0, -0.4, -0.9), elbow=(-0.3, 0.8, -0.5)),
        fingers_l=dict(curl=0.0, spread=0.9), fingers_r=dict(curl=0.0, spread=0.9),
        face={"wide_L": 0.5, "wide_R": 0.5, "jawOpen": 0.1}))
    plant = merge(COMBAT, dict(pelvis=(0.0, 0.02, -0.13), pelvis_rot=(8, -14, 0), head=(-10, 8, 0)))
    clip = Clip("blink_in", 14, entry="blink_out", exit="locomotion")
    clip.blinks = False
    unfold = merge(BLINK_POSE, dict(
        pelvis=(0.0, 0.01, -0.16), head=(4, 0, 0), chest=(0, 2, 0), spine=(8, 2, 0),
        hand_l=hand((0.19, -0.33, 1.25), (-0.1, -0.85, 0.5), (0.05, 0.35, -0.93), elbow=(0.8, 0.4, -0.5)),
        hand_r=hand((-0.19, -0.34, 1.21), (0.1, -0.85, 0.5), (-0.05, 0.35, -0.93), elbow=(-0.8, 0.4, -0.5)),
        face={"blink_L": 0.2, "blink_R": 0.2, "exp_focus": 0.6}))
    clip.key(0, BLINK_POSE, "linear").key(2, unfold, "linear").key(5, burst, "inout").key(9, plant, "inout")
    clip.key(14, COMBAT)
    clip.feet_planted()
    clip.event(0, "blink_appear")
    clip.event(5, "blink_settle")
    return clip


def build(ctx=None):
    clips = [idle_relaxed(), idle_combat(), idle_wounded(), start_f(), stop_f(), turn("turn_l90", 1),
             turn("turn_r90", -1), pivot("pivot_l180", 1), pivot("pivot_r180", -1), jump_start(), jump_air(),
             jump_land(), fall(), land_heavy()]
    clips += dashes()
    clips += [blink_out(), blink_in()]
    return clips
