"""Deformation test poses (SPEC.md section 6).

Seven demanding poses used to demonstrate the skin weights and the control rig:
overhead reach, deep squat, crossed-arm reach, large torso twist, kneeling,
planted hand support and closed-grip interaction.  They are NOT part of the
96-entry inventory and are never registered in clipdef.CLIPS;
tools/render_deform_tests.py bakes each one as a single-frame action on the
control rig and renders it.

Conventions: metres, Z up, the character faces -Y, character left is +X.
"""
import math

import numpy as np

import clips_combat as CB
import pose as PS
from clips_common import combat, stand

ARM_LEN = 0.536          # upper arm + forearm (shoulder to wrist)
LEG_LEN = 0.846          # thigh + calf (hip to ankle)


def _shoulder(p, s):
    """Shoulder position of the current torso pose (arms do not affect it)."""
    return PS.solve(p).P["upperarm_" + s]


def _ik(p, s, hand, pole, wrist=(0.0, 0.0, 0.0), rot=None, rot_space=None, space="root"):
    """Set one arm to an IK target, pulled back along the shoulder line if out of reach."""
    sh = _shoulder(p, s)
    h = np.array(hand, dtype=float)
    d = h - sh
    n = float(np.linalg.norm(d))
    if n > ARM_LEN - 0.012:
        h = sh + d * ((ARM_LEN - 0.012) / n)
    p.set(**{"arm_" + s: dict(mode="ik", space=space, hand=tuple(float(c) for c in h),
                               pole=pole, wrist=wrist, rot=rot, rot_space=rot_space)})
    return p


def overhead_reach():
    """Both arms straight up, clavicles raised, chest opened."""
    p = stand()
    p.set(pelvis=(0.0, 0.0, 0.0), pelvis_rot=(-2.0, 0.0, 0.0), spine=(-9.0, 0.0, 0.0),
          neck=(-6.0, 0.0, 0.0), head=(-10.0, 0.0, 0.0),
          clav_l=(24.0, 0.0), clav_r=(24.0, 0.0))
    for s, sx in (("l", 1.0), ("r", -1.0)):
        sh = _shoulder(p, s)
        _ik(p, s, (sh[0] + 0.035 * sx, sh[1] - 0.06, sh[2] + 0.515), (0.7 * sx, 0.7, 0.0))
        p["fingers_" + s].update(curl=0.04, thumb=0.05, spread=0.35)
    p.face.update(brow_inner_up_l=0.3, brow_inner_up_r=0.3, jaw_open=0.08,
                  eye_l_pitch=-0.15, eye_r_pitch=-0.15)
    return p


def deep_squat():
    """Hips below knee height, heels down, arms reaching forward for balance."""
    p = stand()
    p.set(pelvis=(0.0, 0.07, -0.44), pelvis_rot=(12.0, 0.0, 0.0), spine=(26.0, 0.0, 0.0),
          neck=(-16.0, 0.0, 0.0), head=(-14.0, 0.0, 0.0),
          leg_l=dict(foot=(0.17, -0.02, 0.0), yaw=20.0, pole=(0.45, -1.0, 0.0)),
          leg_r=dict(foot=(-0.17, -0.02, 0.0), yaw=-20.0, pole=(-0.45, -1.0, 0.0)))
    for s, sx in (("l", 1.0), ("r", -1.0)):
        _ik(p, s, (0.22 * sx, -0.62, 0.85), (0.6 * sx, 0.4, -0.7), wrist=(10.0, 0.0, 0.0))
        p["fingers_" + s].update(curl=0.22, thumb=0.2, spread=0.12)
    p.face.update(brow_down_l=0.2, brow_down_r=0.2, lips_press=0.2)
    return p


def crossed_arm_reach():
    """Right hand on the left shoulder, left hand cupping the right elbow."""
    p = stand()
    p.set(pelvis=(0.0, 0.0, -0.02), pelvis_rot=(0.0, 8.0, 0.0), spine=(5.0, 16.0, 0.0),
          neck=(0.0, 10.0, 0.0), head=(4.0, 14.0, 0.0))
    shl = _shoulder(p, "l")
    _ik(p, "r", (shl[0] - 0.035, shl[1] - 0.115, shl[2] - 0.045), (-0.3, -0.8, -0.5))
    CB._hand_wrist(p, "r", fingers=(0.85, 0.25, 0.45), palm_normal=(0.0, 1.0, 0.0))
    p["fingers_r"].update(curl=0.30, thumb=0.25, spread=0.15)
    elbow = PS.solve(p).P["lowerarm_r"]
    _ik(p, "l", (elbow[0] + 0.03, elbow[1] - 0.03, elbow[2] - 0.06), (0.8, 0.3, -0.5))
    CB._hand_wrist(p, "l", fingers=(-0.8, -0.2, 0.3), palm_normal=(0.0, 0.8, 0.6))
    p["fingers_l"].update(curl=0.45, thumb=0.35, thumb_opp=0.3)
    p.face.update(brow_down_l=0.25, brow_down_r=0.25, squint_l=0.15, squint_r=0.15)
    return p


def torso_twist():
    """Hips turned right, chest turned hard left, arms out in a T."""
    p = stand()
    p.set(pelvis=(0.0, 0.0, -0.03), pelvis_rot=(2.0, -16.0, 0.0), spine=(6.0, 56.0, 0.0),
          neck=(0.0, 14.0, 0.0), head=(-2.0, 14.0, 0.0),
          arm_l=dict(mode="ik", space="chest", hand=(0.70, -0.04, 1.44), pole=(0.2, 0.9, -0.4),
                     wrist=(0.0, 0.0, 0.0), rot=None, rot_space=None),
          arm_r=dict(mode="ik", space="chest", hand=(-0.70, -0.04, 1.44), pole=(-0.2, 0.9, -0.4),
                     wrist=(0.0, 0.0, 0.0), rot=None, rot_space=None))
    for s in ("l", "r"):
        p["fingers_" + s].update(curl=0.10, thumb=0.1, spread=0.30)
    p.face.update(brow_down_l=0.3, brow_down_r=0.3, lips_press=0.25)
    return p


def kneeling():
    """Right knee on the floor, left foot planted forward, left hand on the left knee."""
    p = stand()
    p.set(pelvis=(0.0, 0.06, -0.445), pelvis_rot=(3.0, 0.0, 0.0), spine=(5.0, 0.0, 0.0),
          neck=(0.0, 0.0, 0.0), head=(-3.0, 0.0, 0.0),
          leg_l=dict(foot=(0.13, -0.30, 0.0), yaw=8.0, pole=(0.10, -0.72, 0.69)),
          leg_r=dict(foot=(-0.11, 0.41, 0.093), yaw=-4.0, pitch=65.0,
                     pole=(-0.05, -0.62, -0.79), toe_bend=1.3))
    _ik(p, "l", (0.13, -0.30, 0.575), (0.8, 0.4, -0.3), rot=(0.0, 0.0, 0.0), rot_space="root")
    _ik(p, "r", (-0.26, -0.02, 0.52), (-0.5, 0.8, -0.3))
    p["fingers_l"].update(curl=0.25, thumb=0.2, spread=0.1)
    p["fingers_r"].update(curl=0.35, thumb=0.25, thumb_opp=0.2)
    p.face.update(brow_down_l=0.2, brow_down_r=0.2, lips_press=0.15)
    return p


def planted_hand_support():
    """Low crouch on both feet, left palm flat on the floor, right hand on the right knee."""
    p = stand()
    p.set(pelvis=(0.0, 0.05, -0.61), pelvis_rot=(40.0, 0.0, 0.0), spine=(34.0, 0.0, 0.0),
          neck=(-30.0, 0.0, 0.0), head=(-24.0, 0.0, 0.0),
          leg_l=dict(foot=(0.24, 0.04, 0.0), yaw=28.0, pole=(0.8, -0.6, 0.3), heel_lift=0.7),
          leg_r=dict(foot=(-0.24, 0.04, 0.0), yaw=-28.0, pole=(-0.8, -0.6, 0.3), heel_lift=0.7))
    # sink the hips until the left shoulder is low enough for the palm to reach the floor
    while _shoulder(p, "l")[2] > 0.545:
        p.set(pelvis=(0.0, 0.05, p.pelvis[2] - 0.01))
    sh = _shoulder(p, "l")
    _ik(p, "l", (sh[0] + 0.04, sh[1] - 0.11, 0.035), (0.9, 0.3, 0.2),
        rot=(0.0, 0.0, 0.0), rot_space="root")
    p["fingers_l"].update(curl=0.02, thumb=0.05, spread=0.40)
    knee = PS.solve(p).P["calf_r"]
    _ik(p, "r", (knee[0] - 0.02, knee[1] - 0.05, knee[2] + 0.075), (-0.8, 0.4, 0.3),
        rot=(0.0, 0.0, 0.0), rot_space="root")
    p["fingers_r"].update(curl=0.30, thumb=0.2, spread=0.1)
    p.face.update(brow_down_l=0.35, brow_down_r=0.35, squint_l=0.2, squint_r=0.2, lips_press=0.25)
    return p


def closed_grip():
    """Right fist closed on the power cell, left hand closed on the beacon."""
    p = combat()
    _ik(p, "r", (-0.15, -0.33, 1.22), (-0.7, 0.5, -0.5), wrist=(20.0, 0.0, -70.0))
    _ik(p, "l", (0.15, -0.33, 1.24), (0.7, 0.5, -0.5), wrist=(20.0, 0.0, 70.0))
    p["fingers_r"].update(curl=0.95, thumb=0.70, thumb_opp=0.75, spread=0.0)
    p["fingers_l"].update(curl=0.88, thumb=0.60, thumb_opp=0.65, spread=0.0)
    p.set(cell="hand_r", beacon="hand_l", blade=0.0)
    p.face.update(brow_down_l=0.45, brow_down_r=0.45, squint_l=0.25, squint_r=0.25, lips_press=0.35)
    return p


TESTS = [
    ("overhead_reach", "overhead reach", overhead_reach),
    ("deep_squat", "deep squat", deep_squat),
    ("crossed_arm_reach", "crossed-arm reach", crossed_arm_reach),
    ("torso_twist", "large torso twist", torso_twist),
    ("kneeling", "kneeling", kneeling),
    ("planted_hand_support", "planted hand support", planted_hand_support),
    ("closed_grip", "closed-grip interaction", closed_grip),
]


def build(cid):
    """Pose for one test id."""
    for tid, _label, fn in TESTS:
        if tid == cid:
            return fn()
    raise KeyError(cid)


def report(cid):
    """Solver diagnostics for one test pose (reach clamps, ground contact, key joints)."""
    p = build(cid)
    sol = PS.solve(p)
    out = {"id": cid, "clamps": [(n, round(float(v), 4)) for n, v in sol.clamps]}
    for n in ("pelvis", "head", "hand_l", "hand_r", "lowerarm_l", "lowerarm_r",
              "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"):
        out[n] = [round(float(c), 3) for c in sol.P[n]]
    return out


if __name__ == "__main__":
    for tid, label, _fn in TESTS:
        r = report(tid)
        print("%-22s %-26s clamps %s" % (tid, label, r["clamps"]))
        print("    pelvis %s  head %s" % (r["pelvis"], r["head"]))
        print("    hand_l %s  elbow_l %s  knee_l %s  ankle_l %s  ball_l %s"
              % (r["hand_l"], r["lowerarm_l"], r["calf_l"], r["foot_l"], r["ball_l"]))
        print("    hand_r %s  elbow_r %s  knee_r %s  ankle_r %s  ball_r %s"
              % (r["hand_r"], r["lowerarm_r"], r["calf_r"], r["foot_r"], r["ball_r"]))
