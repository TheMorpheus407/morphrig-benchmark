"""Nine calibrated aim poses (upper body): yaw -60/0/+60, pitch -35/0/+35 degrees.

Sign convention: yaw positive = toward the character's right, pitch positive = up. The emitter barrel is
solved numerically onto each grid direction; legs and pelvis are identical in all nine poses."""
import math
from mathutils import Vector, Matrix

from anim_core import merge
from anim_poses import COMBAT, hand
from anim_clip import Clip
from mg_skeleton import emitter_frame

YAWS = {"left": -60.0, "center": 0.0, "right": 60.0}
PITCHES = {"down": -35.0, "level": 0.0, "up": 35.0}

AIM = merge(COMBAT, dict(
    pelvis_rot=(4, -6, 0), spine=(6, 6, 0), chest=(2, 8, 0), neck=(-2, -2, 0), head=(-4, -8, 0), clav_r=(3, 12),
    hand_r=hand((-0.085, -0.535, 1.385), (0.02, -1.0, 0.0), (0.0, 0.0, -1.0), elbow=(-0.9, 0.1, -0.45)),
    hand_l=hand((0.16, -0.27, 1.20), (-0.4, -0.85, 0.35), (-0.85, 0.1, -0.5), elbow=(0.8, 0.3, -0.55)),
    fingers_r=dict(curl=0.55, index=-0.3), eyes=(0, 0), face={"exp_focus": 0.9, "squint_R": 0.15},
))


def direction(yaw, pitch):
    y, p = math.radians(-yaw), math.radians(pitch)          # character space: + turns left
    return Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))


def muzzle_dir(ctx, m):
    d = emitter_frame()["d"]
    rest = ctx.posing.rest["ORG_lowerarm_twist_r"]
    return (m["ORG_lowerarm_twist_r"].to_3x3() @ rest.to_3x3().inverted() @ d).normalized()


def aim_pose(ctx, yaw, pitch):
    turn = -yaw
    pose = merge(AIM, dict(
        spine=(6 - pitch * 0.30, 6 + turn * 0.42, 0), chest=(2 - pitch * 0.20, 8 + turn * 0.26, 0),
        neck=(-2 - pitch * 0.18, -2 + turn * 0.10, 0), head=(-4 - pitch * 0.30, -8 + turn * 0.20, 0),
        eyes=(turn * 0.10, -pitch * 0.15)))
    want = direction(yaw, pitch)
    # start: swing the whole arm target rigidly toward the wanted direction about the shoulder
    M = ctx.posing.torso(pose, {})
    S = ctx.posing.space_matrix(M, "chest")
    for it in range(7):
        m = ctx.probe(pose)
        have = muzzle_dir(ctx, m)
        err = have.rotation_difference(want)
        if math.degrees(err.angle) < 0.25:
            break
        R = err.to_matrix()
        shoulder = m["ORG_upperarm_r"].translation
        spec = pose["hand_r"]
        R3 = S.to_3x3()
        wrist_world = S @ Vector(spec["pos"])
        wrist_world = shoulder + R @ (wrist_world - shoulder)
        spec["pos"] = tuple(S.inverted() @ wrist_world)
        spec["dir"] = tuple(R3.inverted() @ (R @ (R3 @ Vector(spec["dir"]))))
        spec["palm"] = tuple(R3.inverted() @ (R @ (R3 @ Vector(spec["palm"]))))
    m = ctx.probe(pose)
    error = math.degrees(muzzle_dir(ctx, m).angle(want))
    return pose, error


def build(ctx):
    clips = []
    for pname, pitch in PITCHES.items():
        for yname, yaw in YAWS.items():
            pose, error = aim_pose(ctx, yaw, pitch)
            c = Clip("aim_%s_%s" % (pname, yname), 1, form="pose", layer="aim_upper_body", entry="aim layer",
                     exit="aim layer")
            c.key(0, pose, "hold").key(1, pose, None)
            c.blinks = False
            c.pony = "hold"
            c.notes = "aim yaw %+d / pitch %+d deg (+yaw right, +pitch up); muzzle error %.2f deg" % (yaw, pitch, error)
            print("[anim] %s muzzle error %.2f deg" % (c.id, error), flush=True)
            clips.append(c)
    return clips
