"""State and reaction clips for the MorphRig operative: stun, knockback, knock-up,
knockdown / prone / get-up, sleep, death and respawn.

Conventions (see CLIP_AUTHORING.md): metres, Z up, the character faces -Y, character
LEFT is +X.  Rotations are (pitch, yaw, roll) degrees; pitch > 0 tips forward/down,
yaw > 0 turns toward the character's left, roll > 0 leans to the character's left.
30 FPS.  All clips here are in place (root = (0, 0, 0), root_yaw = 0).

Floor poses lie with the pelvis about 0.85 m below the rest height (the pelvis
joint ends up ~0.10 m above the floor) and the body pitched 90 deg, so the torso
rests on the floor; the face, hair and back-cable chains are kept clear of the
ground.
"""

import math

import numpy as np

import rig_def as R
from clipdef import Clip, bell, clamp, kf, lerp, pulse, smooth
from clips_common import TAU, add_breathing, blink, combat, stand
import pose as PS_mod
from mathutil import euler_pry
from pose import NS, Pose, normalize_pose, solve

PS_REST_ROT = PS_mod.REST_ROT

# absolute hand frame: fingers forward (-Y), back of the hand up (+Z), thumb side -X.
# The same frame is used for both hands (the right hand's bone basis is mirrored).
_HAND_FRAME = np.array([[-1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]])


# ---------------------------------------------------------------- helpers
def _arm_at(p, side, offset, wrist=(0.0, 0.0, 0.0), pole=None, rot=None):
    """Aim an IK arm at shoulder + offset (root space).

    The offset is measured from the shoulder joint, so the target stays
    reachable no matter how the torso moves.  With rot= the absolute hand
    orientation is given; run the pose through _fixed_normalize() before keying.
    """
    sol = solve(p)
    sh = sol.P["upperarm_" + side]
    tgt = tuple(float(sh[i] + offset[i]) for i in range(3))
    p["arm_" + side].update(space="root", hand=tgt, wrist=tuple(float(w) for w in wrist))
    if pole is not None:
        p["arm_" + side].update(pole=tuple(float(v) for v in pole))
    if rot is not None:
        p["arm_" + side].update(rot=tuple(float(v) for v in rot))
    return p


def _fixed_normalize(p):
    """normalize_pose() replacement for keys that author an absolute hand rot.

    Two problems in the shared DSL are worked around here:

    * pose.wrist_from_rot() returns the flexion with the opposite sign to the one
      pose.wrist_rot() applies, so normalize_pose() flips the palm of a key.
    * pose.HAND_NEUTRAL["r"] is a mirrored (left handed) basis, so the right hand
      delta built from an absolute rot is a reflection and no wrist rotation can
      reproduce it.  The absolute hand frame is the same for both hands, so the
      left hand basis is used for the reference orientation of both sides.

    The conversion rot -> wrist below reproduces the requested absolute hand
    orientation exactly.
    """
    p = p.copy()
    for s in ("l", "r"):
        arm = p["arm_" + s]
        if arm.rot is None:
            continue
        sol = solve(p)
        fr = sol.frames
        space = arm.rot_space or arm.space
        Dl = sol.D["lowerarm_" + s]
        rr = PS_REST_ROT["hand_" + s]
        Dh = fr[space][1] @ euler_pry(*arm.rot) @ _HAND_FRAME @ rr.T
        rel = rr.T @ (Dl.T @ Dh) @ rr
        sx = 1.0 if s == "l" else -1.0
        b = math.asin(max(-1.0, min(1.0, float(rel[1, 0]))))
        a = math.atan2(-float(rel[2, 0]), float(rel[0, 0]))
        c = math.atan2(-float(rel[1, 2]), float(rel[1, 1]))
        arm.wrist = (math.degrees(-c), math.degrees(-sx * b), math.degrees(a))
        arm.rot = None
        arm.rot_space = None
    return p


def _up(off, dz):
    """Offset helper: shift a shoulder-relative arm target vertically."""
    return (off[0], off[1], off[2] + dz)


def _arm_offset(p, side):
    """Shoulder-relative offset of an arm's wrist target (for copying a pose's arms)."""
    sol = solve(p)
    sh = sol.P["upperarm_" + side]
    h = p["arm_" + side].hand
    return tuple(float(h[i] - sh[i]) for i in range(3))


def _dazed_face(p, **kw):
    """Disoriented, unfocused expression."""
    p.face.update(R.EXPRESSIONS["expr_pain"])
    p.face.update(brow_down_l=0.45, brow_down_r=0.30, squint_l=0.55, squint_r=0.40,
                  jaw_open=0.25, lips_press=0.10, cheek_raise_l=0.25, cheek_raise_r=0.15,
                  eye_l_yaw=0.30, eye_r_yaw=-0.22, eye_l_pitch=-0.05, eye_r_pitch=0.05,
                  lip_corner_l=-0.25, lip_corner_r=-0.30)
    p.face.update(kw)
    return p


def _closed_eyes(p, amount=1.0):
    p.face.update(blink_l=amount, blink_r=amount, squint_l=0.25 * amount, squint_r=0.25 * amount,
                  brow_down_l=0.20 * amount, brow_down_r=0.20 * amount, jaw_open=0.08 * amount,
                  lips_press=0.20 * amount)
    return p


# ---------------------------------------------------------------- stun stance
def stun_pose():
    """Disoriented but stable stun stance: soft knees, slumped twisted torso, lolling head."""
    p = combat()
    p.set(pelvis=(0.018, 0.012, -0.135), pelvis_rot=(6.0, -10.0, 5.0),
          spine=(7.0, 16.0, -8.0), neck=(9.0, 13.0, 10.0), head=(6.0, 7.0, 12.0),
          arm_l=dict(hand=(0.255, -0.055, 0.885), pole=(0.55, 0.80, -0.30), wrist=(12, 0, 18)),
          arm_r=dict(hand=(-0.245, 0.075, 0.862), pole=(-0.55, 0.80, -0.30), wrist=(16, 0, -22)),
          fingers_l=dict(curl=0.26, thumb=0.20, thumb_opp=0.10),
          fingers_r=dict(curl=0.22, thumb=0.18, thumb_opp=0.08))
    return _dazed_face(p)


STUN = stun_pose()


# ---------------------------------------------------------------- stun_start
c = Clip("stun_start", 1.1, form="one_shot",
         notes="control lost: impact jolt, knees buckle, the body slumps into the stun stance")
c.key(0.00, combat())
c.key(0.12, pelvis=(0.0, 0.01, -0.075), pelvis_rot=(-6.0, 6.0, -4.0), spine=(-10.0, 6.0, 4.0),
      neck=(-14.0, -6.0, -6.0), head=(-12.0, -8.0, -8.0),
      arm_l=dict(hand=(0.26, -0.30, 1.30), pole=(0.7, 0.4, -0.6), wrist=(-16, 0, 46)),
      arm_r=dict(hand=(-0.26, -0.22, 1.24), pole=(-0.7, 0.5, -0.6), wrist=(-14, 0, -40)),
      fingers_l=dict(curl=0.55, thumb=0.45, thumb_opp=0.25),
      fingers_r=dict(curl=0.60, thumb=0.50, thumb_opp=0.30))
c.key(0.30, pelvis=(0.01, 0.02, -0.045), pelvis_rot=(12.0, -4.0, -6.0), spine=(18.0, 10.0, -8.0),
      neck=(10.0, 10.0, 8.0), head=(8.0, 8.0, 10.0),
      arm_l=dict(hand=(0.30, -0.18, 1.06), pole=(0.6, 0.7, -0.4), wrist=(4, 0, 30)),
      arm_r=dict(hand=(-0.28, 0.02, 1.02), pole=(-0.6, 0.7, -0.4), wrist=(6, 0, -28)))
c.key(0.52, pelvis=(-0.02, 0.015, -0.10), pelvis_rot=(2.0, 8.0, 8.0), spine=(2.0, 20.0, 6.0),
      neck=(4.0, 16.0, 14.0), head=(2.0, 10.0, 16.0),
      arm_l=dict(hand=(0.31, 0.06, 0.94), pole=(0.5, 0.8, -0.3), wrist=(10, 0, 22)),
      arm_r=dict(hand=(-0.30, -0.12, 0.94), pole=(-0.5, 0.8, -0.3), wrist=(12, 0, -24)))
c.key(0.78, pelvis=(0.02, 0.012, -0.16), pelvis_rot=(9.0, -16.0, 2.0), spine=(10.0, 12.0, -4.0),
      neck=(12.0, 10.0, 8.0), head=(9.0, 6.0, 9.0),
      arm_l=dict(hand=(0.265, -0.02, 0.90), pole=(0.55, 0.8, -0.3), wrist=(14, 0, 18)),
      arm_r=dict(hand=(-0.255, 0.05, 0.88), pole=(-0.55, 0.8, -0.3), wrist=(14, 0, -20)))
c.key(1.10, STUN)
c.event("StunEnter", 1.10)


# ---------------------------------------------------------------- stun_loop
c = Clip("stun_loop", 2.4, form="loop",
         notes="stunned: disoriented stance, dazed face, slow sway and breathing")
c.key(0.00, STUN)
c.key(1.20, pelvis=(0.026, 0.014, -0.150), pelvis_rot=(8.0, -14.0, 6.5), spine=(8.0, 19.0, -10.0),
      neck=(10.0, 15.0, 12.0), head=(7.0, 8.0, 14.0),
      arm_l=dict(hand=(0.262, -0.040, 0.872), pole=(0.55, 0.80, -0.30), wrist=(13, 0, 17)),
      arm_r=dict(hand=(-0.252, 0.088, 0.850), pole=(-0.55, 0.80, -0.30), wrist=(17, 0, -23)))
c.key(2.40, STUN)


def _stun_layer(t, p):
    add_breathing(p, t, 2.4, 0.55)
    w = math.sin(TAU * t / 2.4)
    p.set(pelvis=(p.pelvis[0] + 0.010 * w, p.pelvis[1], p.pelvis[2] - 0.006 * abs(w)),
          head=(p.head[0] + 2.0 * w, p.head[1] + 1.5 * w, p.head[2] + 2.5 * w),
          spine=(p.spine[0] - 1.0 * abs(w), p.spine[1], p.spine[2]))
    p.face.update(eye_l_yaw=0.30 + 0.18 * w, eye_r_yaw=-0.22 - 0.14 * w,
                  jaw_open=0.25 + 0.08 * w)


c.add_layer(_stun_layer)


# ---------------------------------------------------------------- stun_end
c = Clip("stun_end", 1.0, form="one_shot",
         notes="regain control: the head clears, the torso straightens, the feet stay planted")
c.key(0.00, STUN)
c.key(0.22, pelvis=(0.014, 0.012, -0.125), pelvis_rot=(4.0, -6.0, 3.0), spine=(4.0, 10.0, -4.0),
      neck=(4.0, 8.0, 5.0), head=(2.0, 5.0, 6.0),
      arm_l=dict(hand=(0.258, -0.10, 0.94), pole=(0.6, 0.8, -0.4), wrist=(8, 0, 24)),
      arm_r=dict(hand=(-0.252, 0.04, 0.92), pole=(-0.6, 0.8, -0.4), wrist=(9, 0, -26)))
c.key(0.48, pelvis=(0.006, 0.011, -0.105), pelvis_rot=(2.0, -18.0, 1.0), spine=(6.0, 14.0, -1.0),
      neck=(-2.0, 10.0, 2.0), head=(-2.0, 7.0, 3.0),
      arm_l=dict(hand=(0.235, -0.24, 1.10), pole=(0.7, 0.4, -0.55), wrist=(-4, 0, 46)),
      arm_r=dict(hand=(-0.26, -0.10, 1.05), pole=(-0.7, 0.5, -0.55), wrist=(-6, 0, -52)))
c.key(0.74, pelvis=(0.0, 0.011, -0.090), pelvis_rot=(4.0, -26.0, 0.0), spine=(9.0, 14.0, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      arm_l=dict(hand=(0.205, -0.32, 1.18), pole=(0.7, 0.3, -0.6), wrist=(-8, 0, 58)),
      arm_r=dict(hand=(-0.268, -0.15, 1.09), pole=(-0.7, 0.6, -0.5), wrist=(-10, 0, -68)))
c.key(1.00, combat())
c.event("StunEnd", 1.00)


# ---------------------------------------------------------------- knockback
# The travel itself is applied by the host, so the clip stays in place: the body is
# thrown back, the feet skid and re-plant further back, the torso arches, recovery.
c = Clip("knockback", 1.1, form="one_shot",
         notes="forced backward travel: impact arch, feet skid and re-plant, stagger recovery")
c.key(0.00, combat())

p = combat()
p.set(pelvis=(0.0, 0.012, -0.080), pelvis_rot=(-8.0, 2.0, -3.0), spine=(-16.0, 4.0, 4.0),
      neck=(-20.0, -4.0, -6.0), head=(-16.0, -6.0, -8.0),
      leg_l=dict(foot=(0.15, -0.17, 0.0), heel_lift=0.30, toe_lift=0.25),
      leg_r=dict(foot=(-0.17, 0.17, 0.0), heel_lift=0.55, toe_lift=0.10))
_arm_at(p, "l", (0.06, -0.36, 0.16), wrist=(-22, 0, 52), pole=(0.7, 0.2, -0.6))
_arm_at(p, "r", (-0.06, -0.30, 0.12), wrist=(-20, 0, -46), pole=(-0.7, 0.4, -0.6))
_dazed_face(p, jaw_open=0.50, brow_down_l=0.50, brow_down_r=0.40, eye_l_yaw=0.35, eye_r_yaw=-0.25)
c.key(0.10, p)

p = combat()
p.set(pelvis=(0.0, 0.030, -0.060), pelvis_rot=(-13.0, -3.0, -5.0), spine=(-22.0, 6.0, 6.0),
      neck=(-24.0, -6.0, -8.0), head=(-20.0, -8.0, -10.0),
      leg_l=dict(foot=(0.15, 0.02, 0.0), heel_lift=0.15, toe_lift=0.45),
      leg_r=dict(foot=(-0.17, 0.36, 0.0), heel_lift=0.70, toe_lift=0.05))
_arm_at(p, "l", (0.08, -0.26, 0.26), wrist=(-26, 0, 56), pole=(0.7, 0.2, -0.6))
_arm_at(p, "r", (-0.08, -0.22, 0.20), wrist=(-24, 0, -50), pole=(-0.7, 0.4, -0.6))
c.key(0.28, p)

p = combat()
p.set(pelvis=(0.0, 0.026, -0.070), pelvis_rot=(-9.0, -2.0, -4.0), spine=(-16.0, 6.0, 5.0),
      neck=(-16.0, -5.0, -6.0), head=(-13.0, -7.0, -8.0),
      leg_l=dict(foot=(0.16, -0.04, 0.0), heel_lift=0.05, toe_lift=0.35),
      leg_r=dict(foot=(-0.18, 0.30, 0.0), heel_lift=0.60, toe_lift=0.05))
_arm_at(p, "l", (0.06, -0.32, 0.16), wrist=(-18, 0, 54), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.06, -0.26, 0.12), wrist=(-16, 0, -50), pole=(-0.7, 0.5, -0.6))
c.key(0.50, p)

p = combat()
p.set(pelvis=(0.0, 0.018, -0.082), pelvis_rot=(-2.0, -12.0, -2.0), spine=(-2.0, 10.0, 2.0),
      neck=(-8.0, 2.0, -2.0), head=(-7.0, 2.0, -3.0),
      leg_l=dict(foot=(0.165, -0.02, 0.0), heel_lift=0.0, toe_lift=0.20),
      leg_r=dict(foot=(-0.185, 0.28, 0.0), heel_lift=0.35, toe_lift=0.05))
_arm_at(p, "l", (0.03, -0.38, 0.02), wrist=(-10, 0, 58), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.04, -0.30, 0.00), wrist=(-10, 0, -60), pole=(-0.7, 0.5, -0.5))
c.key(0.76, p)

p = combat()
p.set(pelvis=(0.0, 0.012, -0.085), pelvis_rot=(3.0, -20.0, 0.0), spine=(8.0, 12.0, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      leg_l=dict(foot=(0.165, 0.0, 0.0), yaw=8, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.185, 0.30, 0.0), yaw=-38, pole=(-0.55, -1, 0), heel_lift=0.12))
_arm_at(p, "l", (0.02, -0.40, -0.16), wrist=(-8, 0, 60), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.05, -0.30, -0.22), wrist=(-10, 0, -70), pole=(-0.7, 0.6, -0.5))
c.key(1.10, p)
c.event("KnockbackImpact", 0.10)


# ---------------------------------------------------------------- knock-up
def knockup_air_pose():
    """Helpless airborne posture: lifted, arched back, arms flung up, legs trailing."""
    p = combat()
    p.set(pelvis=(0.0, 0.0, 0.42), pelvis_rot=(-8.0, -8.0, 4.0),
          spine=(-10.0, 8.0, 6.0), neck=(-14.0, 10.0, 8.0), head=(-10.0, 8.0, 10.0),
          arm_l=dict(hand=(0.40, -0.28, 2.08), pole=(0.7, 0.3, -0.6), wrist=(-26, 0, 44)),
          arm_r=dict(hand=(-0.38, -0.14, 1.98), pole=(-0.7, 0.5, -0.6), wrist=(-28, 0, -38)),
          leg_l=dict(foot=(0.18, -0.12, 0.52), yaw=14.0, pitch=12.0, pole=(0.25, -1, 0)),
          leg_r=dict(foot=(-0.16, 0.10, 0.56), yaw=-26.0, pitch=8.0, pole=(-0.45, -1, 0)),
          fingers_l=dict(curl=0.60, thumb=0.50, thumb_opp=0.30),
          fingers_r=dict(curl=0.70, thumb=0.60, thumb_opp=0.35))
    p.face.update(R.EXPRESSIONS["expr_surprise"])
    p.face.update(jaw_open=0.55, eye_l_yaw=0.10, eye_r_yaw=-0.05, brow_up_l=0.70, brow_up_r=0.70,
                  squint_l=0.0, squint_r=0.0, lip_funnel=0.25)
    return p


AIR = knockup_air_pose()

c = Clip("knockup_start", 0.9, form="one_shot",
         notes="forced launch: struck and lifted, no anticipation crouch, body leaves the floor")
c.key(0.00, combat())

p = combat()
p.set(pelvis=(0.0, 0.010, -0.070), pelvis_rot=(-10.0, 4.0, -4.0), spine=(-20.0, 6.0, 5.0),
      neck=(-24.0, -6.0, -8.0), head=(-18.0, -8.0, -10.0),
      leg_l=dict(foot=(0.16, -0.14, 0.02), heel_lift=0.25),
      leg_r=dict(foot=(-0.17, 0.18, 0.02), heel_lift=0.45))
_arm_at(p, "l", (0.06, -0.30, 0.22), wrist=(-18, 0, 50), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.06, -0.24, 0.18), wrist=(-16, 0, -44), pole=(-0.7, 0.5, -0.6))
c.key(0.08, p)

p = combat()
p.set(pelvis=(0.0, 0.006, 0.10), pelvis_rot=(-9.0, 0.0, -2.0), spine=(-16.0, 8.0, 5.0),
      neck=(-20.0, 0.0, -4.0), head=(-16.0, -2.0, -6.0),
      leg_l=dict(foot=(0.17, -0.14, 0.22), pitch=8.0),
      leg_r=dict(foot=(-0.17, 0.16, 0.26), pitch=6.0))
_arm_at(p, "l", (0.09, -0.26, 0.36), wrist=(-22, 0, 48), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.09, -0.20, 0.30), wrist=(-24, 0, -42), pole=(-0.7, 0.5, -0.6))
c.key(0.24, p)

p = combat()
p.set(pelvis=(0.0, 0.004, 0.28), pelvis_rot=(-8.0, -4.0, 2.0), spine=(-12.0, 8.0, 5.0),
      neck=(-16.0, 6.0, 6.0), head=(-12.0, 6.0, 8.0),
      leg_l=dict(foot=(0.18, -0.13, 0.42), pitch=10.0),
      leg_r=dict(foot=(-0.16, 0.13, 0.46), pitch=8.0))
_arm_at(p, "l", (0.14, -0.24, 0.40), wrist=(-24, 0, 46), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.14, -0.18, 0.32), wrist=(-26, 0, -40), pole=(-0.7, 0.5, -0.6))
c.key(0.46, p)

p = combat()
p.set(pelvis=(0.0, 0.002, 0.40), pelvis_rot=(-8.0, -7.0, 4.0), spine=(-10.0, 8.0, 6.0),
      neck=(-14.0, 9.0, 8.0), head=(-10.0, 8.0, 10.0),
      leg_l=dict(foot=(0.18, -0.12, 0.50), pitch=12.0),
      leg_r=dict(foot=(-0.16, 0.11, 0.54), pitch=8.0))
_arm_at(p, "l", (0.18, -0.26, 0.34), wrist=(-26, 0, 44), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.16, -0.18, 0.26), wrist=(-28, 0, -38), pole=(-0.7, 0.5, -0.6))
c.key(0.70, p)
c.key(0.90, AIR)
c.event("KnockupLaunch", 0.08)


# ---------------------------------------------------------------- knockup_air
c = Clip("knockup_air", 1.2, form="loop",
         notes="helpless airborne: limp arch, arms and legs drifting, dazed face")
c.key(0.00, AIR)
c.key(0.60, pelvis=(0.006, 0.004, 0.415), pelvis_rot=(-10.0, -4.0, 6.0), spine=(-12.0, 10.0, 8.0),
      neck=(-12.0, 12.0, 10.0), head=(-12.0, 10.0, 12.0),
      arm_l=dict(hand=(0.43, -0.24, 2.02), pole=(0.7, 0.3, -0.6), wrist=(-28, 0, 42)),
      arm_r=dict(hand=(-0.35, -0.18, 1.92), pole=(-0.7, 0.5, -0.6), wrist=(-26, 0, -40)),
      leg_l=dict(foot=(0.20, -0.09, 0.55), yaw=16.0, pitch=14.0),
      leg_r=dict(foot=(-0.18, 0.14, 0.52), yaw=-28.0, pitch=6.0))
c.key(1.20, AIR)


def _air_layer(t, p):
    w = math.sin(TAU * t / 1.2)
    p.set(pelvis=(p.pelvis[0] + 0.012 * w, p.pelvis[1], p.pelvis[2] + 0.018 * w),
          head=(p.head[0] + 3.0 * w, p.head[1] + 2.0 * w, p.head[2] + 3.0 * w),
          spine=(p.spine[0] - 2.0 * abs(w), p.spine[1], p.spine[2]))
    p.face.update(jaw_open=0.55 + 0.12 * w, eye_l_yaw=0.10 + 0.12 * w, eye_r_yaw=-0.05 - 0.10 * w)


c.add_layer(_air_layer)


# ---------------------------------------------------------------- floor poses
def prone_pose():
    """Face-down floor pose: body flat on the floor, head turned, arms sprawled wide."""
    p = Pose()
    p.set(pelvis=(0.0, 0.0, -0.840), pelvis_rot=(90.0, 0.0, 0.0), spine=(2.0, 0.0, 0.0),
          neck=(-14.0, -24.0, 8.0), head=(4.0, -10.0, 5.0),
          arm_l=dict(space="root", hand=(0.56, -0.40, 0.03), rot=(-10, 0, 0), pole=(0.25, 1.0, 0.0)),
          arm_r=dict(space="root", hand=(-0.54, -0.36, 0.03), rot=(-10, 0, 0), pole=(-0.25, 1.0, 0.0)),
          leg_l=dict(foot=(0.105, 0.862, 0.0), yaw=10.0, pole=(1.0, 0.0, 0.0)),
          leg_r=dict(foot=(-0.100, 0.865, 0.0), yaw=-12.0, pole=(-1.0, 0.0, 0.0)),
          fingers_l=dict(curl=0.12, thumb=0.14, thumb_opp=0.10),
          fingers_r=dict(curl=0.12, thumb=0.14, thumb_opp=0.10))
    return p


def supine_pose():
    """Face-up floor pose: body flat, head turned, palms up, legs extended."""
    p = Pose()
    p.set(pelvis=(0.0, 0.0, -0.828), pelvis_rot=(-90.0, 0.0, 12.0), spine=(0.0, 0.0, 0.0),
          neck=(-6.0, 14.0, -4.0), head=(-2.0, 6.0, -3.0),
          arm_l=dict(space="root", hand=(0.46, 0.34, 0.03), rot=(-12, 0, 180), pole=(0.0, -1.0, 0.0)),
          arm_r=dict(space="root", hand=(-0.44, 0.38, 0.03), rot=(-12, 0, 180), pole=(0.0, -1.0, 0.0)),
          leg_l=dict(foot=(0.115, -0.820, 0.0), yaw=10.0, pole=(1.0, 0.0, 0.0)),
          leg_r=dict(foot=(-0.110, -0.820, 0.0), yaw=-12.0, pole=(-1.0, 0.0, 0.0)),
          hair=((-90.0, 0.0, 0.0), (-40.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
          cable=((-120.0, 0.0, 0.0), (-50.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
          fingers_l=dict(curl=0.12, thumb=0.14, thumb_opp=0.10),
          fingers_r=dict(curl=0.12, thumb=0.14, thumb_opp=0.10))
    return p


def sleep_pose():
    """Stable sleeping posture: flat on the back, head turned aside, arms relaxed."""
    p = supine_pose()
    p.set(neck=(-8.0, 22.0, -6.0), head=(-4.0, 10.0, -4.0),
          arm_l=dict(hand=(0.40, 0.30, 0.03), rot=(-12, 0, 180), pole=(0.0, -1.0, 0.0)),
          arm_r=dict(hand=(-0.38, 0.26, 0.03), rot=(-12, 0, 180), pole=(0.0, -1.0, 0.0)))
    _closed_eyes(p, 1.0)
    p.face.update(jaw_open=0.02, lips_press=0.35, brow_down_l=0.10, brow_down_r=0.10,
                  squint_l=0.15, squint_r=0.15)
    return p


PRONE = _fixed_normalize(prone_pose())
SUPINE = _fixed_normalize(supine_pose())
ASLEEP = _fixed_normalize(sleep_pose())

# floor faces: the knocked-down bodies keep a slack, half-conscious look, the corpses go limp
PRONE.face.update(blink_l=0.40, blink_r=0.40, squint_l=0.30, squint_r=0.30,
                  jaw_open=0.10, lips_press=0.05, brow_down_l=0.22, brow_down_r=0.22)
SUPINE.face.update(blink_l=0.30, blink_r=0.30, squint_l=0.25, squint_r=0.25,
                   jaw_open=0.14, lips_press=0.05, brow_down_l=0.18, brow_down_r=0.18)



# ---------------------------------------------------------------- knockdown_front
c = Clip("knockdown_front", 1.8, form="one_shot",
         notes="hit from the front: the body pitches forward, the hands slap the floor, lands face down")
c.key(0.00, combat())
_FALL_FINGERS = dict(curl=0.70, thumb=0.35, thumb_opp=0.22)


def _fall_fingers(t, p):
    """Relax the fingers as the body goes down; the pose ends on the floor pose hands."""
    w = smooth(1.55, 1.80, t)
    for s in ("l", "r"):
        f = p["fingers_" + s]
        f.update(curl=0.70 + (0.12 - 0.70) * w,
                 thumb=0.35 + (0.14 - 0.35) * w,
                 thumb_opp=0.22 + (0.10 - 0.22) * w)

p = combat()
p.set(pelvis=(0.0, 0.010, -0.080), pelvis_rot=(-9.0, 4.0, -4.0), spine=(-16.0, 6.0, 5.0),
      neck=(-22.0, -6.0, -8.0), head=(-18.0, -8.0, -10.0))
_arm_at(p, "l", (0.06, -0.30, 0.24), wrist=(-16, 0, 50), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.06, -0.22, 0.20), wrist=(-14, 0, -42), pole=(-0.7, 0.5, -0.6))
_dazed_face(p, jaw_open=0.55, brow_down_l=0.50, brow_down_r=0.40, eye_l_yaw=0.30, eye_r_yaw=-0.22)
p.set(fingers_l=dict(_FALL_FINGERS), fingers_r=dict(_FALL_FINGERS))
c.key(0.16, p)

p = combat()
p.set(pelvis=(0.0, 0.012, -0.140), pelvis_rot=(12.0, 2.0, -2.0), spine=(20.0, 6.0, -4.0),
      neck=(6.0, 4.0, 6.0), head=(6.0, 4.0, 8.0),
      leg_l=dict(foot=(0.15, -0.17, 0.0), heel_lift=0.35),
      leg_r=dict(foot=(-0.17, 0.17, 0.0), heel_lift=0.20))
_arm_at(p, "l", (0.06, -0.40, -0.02), wrist=(-6, 0, 40), pole=(0.6, 0.7, -0.4))
_arm_at(p, "r", (-0.06, -0.34, -0.06), wrist=(-6, 0, -36), pole=(-0.6, 0.7, -0.4))
c.key(0.40, p)

p = combat()
p.set(pelvis=(0.0, 0.040, -0.330), pelvis_rot=(32.0, -2.0, -4.0), spine=(16.0, 8.0, -6.0),
      neck=(-4.0, 4.0, 6.0), head=(-2.0, 4.0, 8.0),
      leg_l=dict(foot=(0.15, -0.05, 0.06), pitch=14.0),
      leg_r=dict(foot=(-0.17, 0.30, 0.05), pitch=10.0))
_arm_at(p, "l", (0.05, -0.44, -0.22), wrist=(4, 0, 30), pole=(0.5, 0.8, -0.3))
_arm_at(p, "r", (-0.05, -0.38, -0.24), wrist=(4, 0, -28), pole=(-0.5, 0.8, -0.3))
c.key(0.70, p)

p = combat()
p.set(pelvis=(0.0, 0.090, -0.520), pelvis_rot=(58.0, -2.0, -4.0), spine=(8.0, 8.0, -4.0),
      neck=(-8.0, 4.0, 6.0), head=(-4.0, 4.0, 8.0),
      leg_l=dict(foot=(0.14, 0.32, 0.22), pitch=22.0),
      leg_r=dict(foot=(-0.15, 0.48, 0.20), pitch=18.0))
_arm_at(p, "l", (0.06, -0.34, -0.28), wrist=(10, 0, 24), pole=(0.4, 0.8, -0.3))
_arm_at(p, "r", (-0.06, -0.30, -0.28), wrist=(10, 0, -22), pole=(-0.4, 0.8, -0.3))
c.key(0.95, p)

p = combat()
p.set(pelvis=(0.0, 0.130, -0.700), pelvis_rot=(78.0, -1.0, -2.0), spine=(4.0, 6.0, -2.0),
      neck=(-10.0, 2.0, 6.0), head=(-6.0, 2.0, 8.0),
      leg_l=dict(foot=(0.12, 0.66, 0.12), pitch=20.0),
      leg_r=dict(foot=(-0.13, 0.76, 0.10), pitch=16.0))
_arm_at(p, "l", (0.10, -0.30, -0.19), wrist=PRONE.arm_l.wrist, pole=(0.4, 0.7, -0.3))
_arm_at(p, "r", (-0.10, -0.26, -0.19), wrist=PRONE.arm_r.wrist, pole=(-0.4, 0.7, -0.3))
c.key(1.20, p)

p = combat()
p.set(pelvis=(0.0, 0.150, -0.820), pelvis_rot=(88.0, 0.0, 0.0), spine=(2.0, 4.0, 0.0),
      neck=(-12.0, -4.0, 6.0), head=(-6.0, -2.0, 8.0),
      leg_l=dict(foot=(0.11, 0.84, 0.02), yaw=10.0, pitch=8.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.11, 0.86, 0.02), yaw=-12.0, pitch=6.0, pole=(-1.0, 0.0, 0.0)))
_arm_at(p, "l", _up(_arm_offset(PRONE, "l"), 0.05), wrist=PRONE.arm_l.wrist, pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", _up(_arm_offset(PRONE, "r"), 0.05), wrist=PRONE.arm_r.wrist, pole=(-0.25, 1.0, 0.0))
c.key(1.50, p)
c.add_layer(_fall_fingers)
c.key(1.80, PRONE)
c.event("KnockdownImpact", 0.16)


# ---------------------------------------------------------------- knockdown_back
c = Clip("knockdown_back", 1.8, form="one_shot",
         notes="hit from behind: the body is thrown backward and lands face up")
c.key(0.00, combat())

p = combat()
p.set(pelvis=(0.0, 0.010, -0.080), pelvis_rot=(-10.0, -4.0, 4.0), spine=(-18.0, -6.0, -5.0),
      neck=(-24.0, 6.0, 8.0), head=(-20.0, 8.0, 10.0))
_arm_at(p, "l", (0.06, -0.26, 0.26), wrist=(-20, 0, 48), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.06, -0.20, 0.22), wrist=(-20, 0, -40), pole=(-0.7, 0.5, -0.6))
_dazed_face(p, jaw_open=0.55, brow_down_l=0.50, brow_down_r=0.40, eye_l_yaw=0.30, eye_r_yaw=-0.22)
p.set(fingers_l=dict(_FALL_FINGERS), fingers_r=dict(_FALL_FINGERS))
c.key(0.16, p)

p = combat()
p.set(pelvis=(0.0, 0.020, -0.130), pelvis_rot=(-16.0, -2.0, 4.0), spine=(-20.0, -4.0, -4.0),
      neck=(-18.0, 4.0, 8.0), head=(-16.0, 6.0, 10.0),
      leg_l=dict(foot=(0.15, -0.17, 0.0), toe_lift=0.30),
      leg_r=dict(foot=(-0.17, 0.17, 0.0), heel_lift=0.40))
_arm_at(p, "l", (0.05, -0.34, 0.06), wrist=(-8, 0, 40), pole=(0.6, 0.6, -0.5))
_arm_at(p, "r", (-0.05, -0.28, 0.04), wrist=(-8, 0, -36), pole=(-0.6, 0.6, -0.5))
c.key(0.40, p)

p = combat()
p.set(pelvis=(0.0, -0.030, -0.300), pelvis_rot=(-36.0, 2.0, 6.0), spine=(-14.0, 4.0, -6.0),
      neck=(-10.0, 4.0, 8.0), head=(-8.0, 6.0, 10.0),
      leg_l=dict(foot=(0.15, -0.10, 0.10), pitch=-8.0),
      leg_r=dict(foot=(-0.17, 0.24, 0.08), pitch=-6.0))
_arm_at(p, "l", (0.04, -0.36, -0.06), wrist=(0, 0, 34), pole=(0.5, 0.8, -0.4))
_arm_at(p, "r", (-0.04, -0.30, -0.08), wrist=(0, 0, -30), pole=(-0.5, 0.8, -0.4))
c.key(0.70, p)

p = combat()
p.set(pelvis=(0.0, -0.090, -0.500), pelvis_rot=(-60.0, 4.0, 8.0), spine=(-8.0, 6.0, -4.0),
      neck=(-6.0, 6.0, 6.0), head=(-6.0, 8.0, 8.0),
      leg_l=dict(foot=(0.15, -0.28, 0.16), pitch=-12.0),
      leg_r=dict(foot=(-0.17, 0.40, 0.14), pitch=-10.0))
_arm_at(p, "l", (0.05, -0.34, -0.20), wrist=(6, 0, 28), pole=(0.4, 0.8, -0.3))
_arm_at(p, "r", (-0.05, -0.28, -0.22), wrist=(6, 0, -24), pole=(-0.4, 0.8, -0.3))
c.key(0.95, p)

p = combat()
p.set(pelvis=(0.0, -0.140, -0.690), pelvis_rot=(-80.0, 6.0, 10.0), spine=(-4.0, 6.0, -2.0),
      neck=(-6.0, 8.0, 6.0), head=(-4.0, 10.0, 8.0),
      leg_l=dict(foot=(0.14, -0.52, 0.08), pitch=-14.0),
      leg_r=dict(foot=(-0.16, 0.62, 0.07), pitch=-12.0))
_arm_at(p, "l", (0.07, -0.30, -0.21), wrist=SUPINE.arm_l.wrist, pole=(0.4, 0.8, -0.3))
_arm_at(p, "r", (-0.07, -0.24, -0.21), wrist=SUPINE.arm_r.wrist, pole=(-0.4, 0.8, -0.3))
c.key(1.20, p)

p = combat()
p.set(pelvis=(0.0, -0.170, -0.810), pelvis_rot=(-88.0, 10.0, 12.0), spine=(-2.0, 4.0, 0.0),
      neck=(-6.0, 12.0, -4.0), head=(-2.0, 6.0, -3.0),
      leg_l=dict(foot=(0.125, -0.80, 0.01), yaw=10.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.115, -0.82, 0.01), yaw=-12.0, pole=(-1.0, 0.0, 0.0)))
_arm_at(p, "l", _up(_arm_offset(SUPINE, "l"), 0.07), wrist=SUPINE.arm_l.wrist, pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", _up(_arm_offset(SUPINE, "r"), 0.10), wrist=SUPINE.arm_r.wrist, pole=(-0.25, 1.0, 0.0))
c.key(1.50, p)
c.add_layer(_fall_fingers)
c.key(1.80, SUPINE)
c.event("KnockdownImpact", 0.16)


# ---------------------------------------------------------------- prone_front
c = Clip("prone_front", 2.4, form="loop",
         notes="lying face down: shallow breathing, a slow head shift and finger twitch")
c.key(0.00, PRONE)
c.key(1.20, pelvis=(0.0, 0.0, -0.835), pelvis_rot=(90.0, 0.0, 0.0), spine=(3.5, 0.0, 0.0),
      neck=(-13.0, -22.0, 9.0), head=(5.0, -8.0, 6.0),
      arm_l=dict(space="root", hand=(0.57, -0.42, 0.03), pole=(0.25, 1.0, 0.0)),
      arm_r=dict(space="root", hand=(-0.55, -0.38, 0.03), pole=(-0.25, 1.0, 0.0)),
      leg_l=dict(foot=(0.108, 0.864, 0.0), yaw=10.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.102, 0.867, 0.0), yaw=-12.0, pole=(-1.0, 0.0, 0.0)))
c.key(2.40, PRONE)


def _prone_layer(t, p):
    add_breathing(p, t, 2.4, 0.30)
    w = math.sin(TAU * t / 2.4)
    p.set(spine=(p.spine[0] - 1.4 * abs(w), p.spine[1], p.spine[2]),
          head=(p.head[0] + 0.8 * w, p.head[1] + 1.3 * w, p.head[2] + 0.8 * w),
          neck=(p.neck[0] + 0.5 * w, p.neck[1] + 0.7 * w, p.neck[2] + 0.4 * w))
    p.fingers_l.update(curl=0.12 + 0.05 * w, index=0.06 * w)
    p.fingers_r.update(curl=0.12 - 0.04 * w, index=0.05 * w)
    p.face.update(blink_l=0.40 + 0.12 * w, blink_r=0.40 - 0.10 * w,
                  jaw_open=0.10 + 0.04 * abs(w))


c.add_layer(_prone_layer)


# ---------------------------------------------------------------- prone_back
c = Clip("prone_back", 2.4, form="loop",
         notes="lying face up: slow chest breathing, a drifting hand and eyelid movement")
c.key(0.00, SUPINE)
c.key(1.20, pelvis=(0.0, 0.0, -0.824), pelvis_rot=(-90.0, 0.0, 14.0), spine=(0.0, 0.0, 0.0),
      neck=(-6.0, 17.0, -5.0), head=(-2.0, 8.0, -4.0),
      arm_l=dict(space="root", hand=(0.47, 0.32, 0.03), pole=(0.0, -1.0, 0.0)),
      arm_r=dict(space="root", hand=(-0.45, 0.36, 0.03), pole=(0.0, -1.0, 0.0)),
      leg_l=dict(foot=(0.118, -0.822, 0.0), yaw=10.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.113, -0.822, 0.0), yaw=-12.0, pole=(-1.0, 0.0, 0.0)),
      hair=((-90.0, 0.0, 0.0), (-40.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
      cable=((-120.0, 0.0, 0.0), (-50.0, 0.0, 0.0), (0.0, 0.0, 0.0)))
c.key(2.40, SUPINE)


def _supine_layer(t, p):
    add_breathing(p, t, 2.4, 0.45)
    w = math.sin(TAU * t / 2.4)
    p.set(spine=(p.spine[0] + 1.8 * abs(w), p.spine[1], p.spine[2]),
          head=(p.head[0] + 0.8 * w, p.head[1] + 1.6 * w, p.head[2] + 0.6 * w),
          neck=(p.neck[0] - 0.8 * abs(w), p.neck[1] + 0.8 * w, p.neck[2] + 0.3 * w))
    p.fingers_r.update(curl=0.12 + 0.08 * w, thumb=0.14 + 0.08 * w)


c.add_layer(_supine_layer)


# ---------------------------------------------------------------- death poses
def death_front_pose():
    """Final face-down corpse: sprawled diagonally, one arm flung wide, legs askew."""
    p = Pose()
    p.set(pelvis=(0.0, 0.0, -0.845), pelvis_rot=(90.0, 14.0, 0.0), spine=(-4.0, 5.0, 0.0),
          neck=(-16.0, -14.0, 6.0), head=(0.0, -6.0, 4.0),
          arm_l=dict(space="root", hand=(0.60, -0.56, 0.03), rot=(-10, 0, 0), pole=(0.0, 1.0, 0.0)),
          arm_r=dict(space="root", hand=(-0.32, -0.80, 0.03), rot=(-10, 0, 0), pole=(0.0, 1.0, 0.0)),
          leg_l=dict(foot=(-0.107, 0.862, 0.0), yaw=16.0, pole=(1.0, 0.0, 0.0)),
          leg_r=dict(foot=(-0.306, 0.816, 0.0), yaw=-30.0, pole=(-1.0, 0.0, 0.0)),
          fingers_l=dict(curl=0.10, thumb=0.10, thumb_opp=0.08),
          fingers_r=dict(curl=0.10, thumb=0.10, thumb_opp=0.08))
    return _fixed_normalize(p)


def death_back_pose():
    """Final face-up corpse: tipped onto one side, head turned away, arms slack at the flanks.

    Both hands rest on the floor: the right one is tucked in near the hip, the left one is
    flung out to the side.  The neck stays almost flat so the skull (and with it the root of
    the hair chain) clears the ground.
    """
    p = Pose()
    p.set(pelvis=(0.0, 0.0, -0.826), pelvis_rot=(-90.0, 0.0, 16.0), spine=(-3.0, 0.0, 0.0),
          neck=(-2.0, 12.0, -10.0), head=(0.0, 4.0, -4.0),
          arm_l=dict(space="root", hand=(0.52, 0.26, 0.03), rot=(-12, 0, 180), pole=(0.0, -1.0, 0.0)),
          arm_r=dict(space="root", hand=(-0.14, 0.26, 0.03), rot=(-12, 0, 180), pole=(0.0, -1.0, 0.0)),
          leg_l=dict(foot=(0.115, -0.800, 0.0), yaw=10.0, pole=(1.0, 0.0, 0.0)),
          leg_r=dict(foot=(-0.130, -0.620, 0.0), yaw=-16.0, pole=(-0.5, -1.0, 0.0)),
          hair=((-90.0, 0.0, 0.0), (-40.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
          cable=((-120.0, 0.0, 0.0), (-50.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
          fingers_l=dict(curl=0.10, thumb=0.10, thumb_opp=0.08),
          fingers_r=dict(curl=0.10, thumb=0.10, thumb_opp=0.08))
    return _fixed_normalize(p)


DEAD_FRONT = death_front_pose()
DEAD_BACK = death_back_pose()

DEAD_FRONT.face.update(blink_l=1.0, blink_r=1.0, squint_l=0.45, squint_r=0.45,
                       jaw_open=0.20, lips_press=0.0, brow_down_l=0.0, brow_down_r=0.0)
DEAD_BACK.face.update(blink_l=1.0, blink_r=1.0, squint_l=0.45, squint_r=0.45,
                      jaw_open=0.20, lips_press=0.0, brow_down_l=0.0, brow_down_r=0.0)


# ---------------------------------------------------------------- death_front
c = Clip("death_front", 2.2, form="one_shot",
         notes="front impact death: the body is punched, folds forward and lands face down")
c.key(0.00, combat())

p = combat()
p.set(pelvis=(0.0, 0.010, -0.080), pelvis_rot=(-12.0, 6.0, -5.0), spine=(-22.0, 8.0, 6.0),
      neck=(-26.0, -8.0, -10.0), head=(-22.0, -10.0, -12.0),
      fingers_l=dict(curl=0.55, thumb=0.45, thumb_opp=0.30),
      fingers_r=dict(curl=0.60, thumb=0.50, thumb_opp=0.35))
_arm_at(p, "l", (0.08, -0.32, 0.28), wrist=(-14, 0, 54), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.08, -0.24, 0.24), wrist=(-12, 0, -48), pole=(-0.7, 0.5, -0.6))
_dazed_face(p, jaw_open=0.55, eye_l_yaw=0.25, eye_r_yaw=-0.20, brow_down_l=0.45, brow_down_r=0.35)
c.key(0.20, p)

p = combat()
p.set(pelvis=(0.0, 0.020, -0.150), pelvis_rot=(10.0, 4.0, -4.0), spine=(16.0, 8.0, -4.0),
      neck=(-6.0, 6.0, 6.0), head=(-4.0, 6.0, 8.0),
      leg_l=dict(foot=(0.15, -0.17, 0.0), heel_lift=0.30),
      leg_r=dict(foot=(-0.17, 0.17, 0.0), heel_lift=0.20))
_arm_at(p, "l", (0.06, -0.40, 0.02), wrist=(-6, 0, 40), pole=(0.6, 0.7, -0.4))
_arm_at(p, "r", (-0.06, -0.34, 0.00), wrist=(-6, 0, -36), pole=(-0.6, 0.7, -0.4))
c.key(0.50, p)

p = combat()
p.set(pelvis=(0.0, 0.060, -0.360), pelvis_rot=(42.0, 2.0, -4.0), spine=(10.0, 8.0, -4.0),
      neck=(-8.0, 4.0, 6.0), head=(-6.0, 4.0, 8.0),
      leg_l=dict(foot=(0.14, 0.18, 0.19), pitch=18.0),
      leg_r=dict(foot=(-0.16, 0.42, 0.12), pitch=14.0))
_arm_at(p, "l", (0.06, -0.34, -0.22), wrist=(6, 0, 28), pole=(0.5, 0.8, -0.3))
_arm_at(p, "r", (-0.06, -0.28, -0.24), wrist=(6, 0, -24), pole=(-0.5, 0.8, -0.3))
c.key(0.90, p)

p = combat()
p.set(pelvis=(0.0, 0.110, -0.620), pelvis_rot=(74.0, 6.0, -2.0), spine=(4.0, 6.0, -2.0),
      neck=(-12.0, 2.0, 6.0), head=(-8.0, 2.0, 8.0),
      leg_l=dict(foot=(0.05, 0.62, 0.22), pitch=20.0),
      leg_r=dict(foot=(-0.20, 0.74, 0.14), pitch=16.0))
_arm_at(p, "l", (0.10, -0.32, -0.22), wrist=(14, 0, 20), pole=(0.4, 0.8, -0.3))
_arm_at(p, "r", (-0.10, -0.26, -0.24), wrist=(14, 0, -18), pole=(-0.4, 0.8, -0.3))
c.key(1.30, p)

p = combat()
p.set(pelvis=(0.0, 0.140, -0.810), pelvis_rot=(88.0, 10.0, 0.0), spine=(-2.0, 4.0, 0.0),
      neck=(-14.0, -4.0, 6.0), head=(-8.0, -4.0, 6.0),
      leg_l=dict(foot=(-0.09, 0.84, 0.02), yaw=14.0, pitch=8.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.28, 0.80, 0.02), yaw=-28.0, pitch=6.0, pole=(-1.0, 0.0, 0.0)))
_arm_at(p, "l", (0.30, -0.14, -0.02), wrist=DEAD_FRONT.arm_l.wrist, pole=(0.0, 1.0, 0.0))
_arm_at(p, "r", (-0.16, -0.28, -0.02), wrist=DEAD_FRONT.arm_r.wrist, pole=(0.0, 1.0, 0.0))
c.key(1.70, p)
c.key(2.20, DEAD_FRONT)
c.event("DeathImpact", 0.20)


# ---------------------------------------------------------------- death_back
c = Clip("death_back", 2.2, form="one_shot",
         notes="rear impact death: the body is thrown back and lands face up, rolled on its side")
c.key(0.00, combat())

p = combat()
p.set(pelvis=(0.0, 0.010, -0.080), pelvis_rot=(-14.0, -6.0, 5.0), spine=(-24.0, -8.0, -6.0),
      neck=(-28.0, 8.0, 10.0), head=(-24.0, 10.0, 12.0),
      fingers_l=dict(curl=0.55, thumb=0.45, thumb_opp=0.30),
      fingers_r=dict(curl=0.60, thumb=0.50, thumb_opp=0.35))
_arm_at(p, "l", (0.08, -0.26, 0.28), wrist=(-18, 0, 50), pole=(0.7, 0.3, -0.6))
_arm_at(p, "r", (-0.08, -0.20, 0.24), wrist=(-18, 0, -44), pole=(-0.7, 0.5, -0.6))
_dazed_face(p, jaw_open=0.55, eye_l_yaw=0.25, eye_r_yaw=-0.20, brow_down_l=0.45, brow_down_r=0.35)
c.key(0.20, p)

p = combat()
p.set(pelvis=(0.0, 0.010, -0.140), pelvis_rot=(-18.0, -2.0, 6.0), spine=(-20.0, -6.0, -6.0),
      neck=(-18.0, 6.0, 8.0), head=(-16.0, 8.0, 10.0),
      leg_l=dict(foot=(0.15, -0.17, 0.0), toe_lift=0.25),
      leg_r=dict(foot=(-0.17, 0.17, 0.0), heel_lift=0.35))
_arm_at(p, "l", (0.05, -0.32, 0.08), wrist=(-6, 0, 38), pole=(0.6, 0.6, -0.5))
_arm_at(p, "r", (-0.05, -0.26, 0.06), wrist=(-6, 0, -34), pole=(-0.6, 0.6, -0.5))
c.key(0.55, p)

p = combat()
p.set(pelvis=(0.0, -0.020, -0.320), pelvis_rot=(-40.0, 2.0, 14.0), spine=(-12.0, 4.0, -6.0),
      neck=(-10.0, 6.0, 8.0), head=(-8.0, 8.0, 10.0),
      leg_l=dict(foot=(0.15, -0.24, 0.12), pitch=-10.0),
      leg_r=dict(foot=(-0.17, 0.34, 0.10), pitch=-8.0))
_arm_at(p, "l", (0.04, -0.34, -0.04), wrist=(0, 0, 32), pole=(0.5, 0.8, -0.4))
_arm_at(p, "r", (-0.04, -0.28, -0.06), wrist=(0, 0, -28), pole=(-0.5, 0.8, -0.4))
c.key(0.95, p)

p = combat()
p.set(pelvis=(0.0, -0.060, -0.540), pelvis_rot=(-66.0, 0.0, 24.0), spine=(-6.0, 4.0, -4.0),
      neck=(-8.0, 8.0, 4.0), head=(-6.0, 8.0, 6.0),
      leg_l=dict(foot=(0.15, -0.44, 0.14), pitch=-12.0),
      leg_r=dict(foot=(-0.17, 0.54, 0.12), pitch=-10.0))
_arm_at(p, "l", (0.06, -0.30, -0.18), wrist=(8, 0, 26), pole=(0.4, 0.8, -0.3))
_arm_at(p, "r", (-0.06, -0.24, -0.20), wrist=(8, 0, -22), pole=(-0.4, 0.8, -0.3))
c.key(1.35, p)

p = combat()
p.set(pelvis=(0.0, -0.080, -0.760), pelvis_rot=(-84.0, 0.0, 18.0), spine=(-3.0, 2.0, -2.0),
      neck=(-4.0, 12.0, -8.0), head=(-2.0, 5.0, -4.0),
      leg_l=dict(foot=(0.13, -0.70, 0.04), yaw=10.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.13, -0.60, 0.03), yaw=-16.0, pole=(-0.5, -1.0, 0.0)))
_arm_at(p, "l", (0.20, -0.02, -0.05), wrist=DEAD_BACK.arm_l.wrist, pole=(0.0, -1.0, 0.0))
_arm_at(p, "r", (-0.10, 0.02, -0.04), wrist=DEAD_BACK.arm_r.wrist, pole=(0.0, -1.0, 0.0))
c.key(1.75, p)
c.key(2.20, DEAD_BACK)
c.event("DeathImpact", 0.20)


# ---------------------------------------------------------------- dead_front
c = Clip("dead_front", 1.0 / 30.0, form="pose",
         notes="held final pose of death_front")
c.key(0.0, DEAD_FRONT)


# ---------------------------------------------------------------- dead_back
c = Clip("dead_back", 1.0 / 30.0, form="pose",
         notes="held final pose of death_back")
c.key(0.0, DEAD_BACK)


# ---------------------------------------------------------------- respawn
c = Clip("respawn", 2.1, form="one_shot",
         notes="reconstruct and activate: a dormant crouch unfolds into the ready stance")
p = combat()
p.set(pelvis=(0.0, 0.01, -0.560), pelvis_rot=(14.0, -16.0, 0.0),
      spine=(34.0, 8.0, 0.0), neck=(26.0, 6.0, 0.0), head=(24.0, 4.0, 0.0),
      leg_l=dict(foot=(0.150, -0.240, 0.0), yaw=8.0, pole=(0.25, -1.0, 0.0)),
      leg_r=dict(foot=(-0.150, 0.230, 0.0), yaw=-20.0, pole=(-0.5, -1.0, 0.0)),
      fingers_l=dict(curl=0.40, thumb=0.30, thumb_opp=0.20),
      fingers_r=dict(curl=0.40, thumb=0.30, thumb_opp=0.20),
      face=dict(R.EXPRESSIONS["expr_neutral"], jaw_open=0.05))
_arm_at(p, "l", (0.13, -0.16, -0.30), wrist=(6, 0, 20), pole=(0.6, 0.6, -0.4))
_arm_at(p, "r", (-0.13, -0.10, -0.32), wrist=(6, 0, -20), pole=(-0.6, 0.6, -0.4))
c.key(0.00, p)

p = combat()
p.set(pelvis=(0.0, 0.01, -0.470), pelvis_rot=(10.0, -18.0, 0.0), spine=(24.0, 10.0, 0.0),
      neck=(16.0, 8.0, 0.0), head=(14.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.230, 0.0), yaw=8.0, pole=(0.25, -1.0, 0.0)),
      leg_r=dict(foot=(-0.150, 0.220, 0.0), yaw=-20.0, pole=(-0.5, -1.0, 0.0)))
_arm_at(p, "l", (0.16, -0.22, 0.10), wrist=(0, 0, 40), pole=(0.7, 0.3, -0.5))
_arm_at(p, "r", (-0.16, -0.16, 0.08), wrist=(0, 0, -36), pole=(-0.7, 0.5, -0.5))
c.key(0.40, p)

p = combat()
p.set(pelvis=(0.0, 0.01, -0.300), pelvis_rot=(6.0, -20.0, 0.0), spine=(14.0, 12.0, 0.0),
      neck=(2.0, 8.0, 0.0), head=(0.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.200, 0.0), yaw=8.0, pole=(0.25, -1.0, 0.0)),
      leg_r=dict(foot=(-0.150, 0.190, 0.0), yaw=-20.0, pole=(-0.5, -1.0, 0.0)))
_arm_at(p, "l", (0.14, -0.30, 0.16), wrist=(-4, 0, 46), pole=(0.7, 0.3, -0.5))
_arm_at(p, "r", (-0.14, -0.24, 0.14), wrist=(-4, 0, -42), pole=(-0.7, 0.5, -0.5))
c.key(0.90, p)

p = combat()
p.set(pelvis=(0.0, 0.01, -0.160), pelvis_rot=(4.0, -22.0, 0.0), spine=(10.0, 13.0, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.180, 0.0), yaw=8.0, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.155, 0.200, 0.0), yaw=-32.0, pole=(-0.55, -1, 0), heel_lift=0.12),
      arm_l=dict(hand=(0.23, -0.34, 1.06), pole=(0.7, 0.3, -0.6), wrist=(-6, 0, 52)),
      arm_r=dict(hand=(-0.27, -0.20, 0.98), pole=(-0.7, 0.6, -0.5), wrist=(-8, 0, -60)))
c.key(1.40, p)

p = combat()
p.set(pelvis=(0.0, 0.01, -0.100), pelvis_rot=(4.0, -23.0, 0.0), spine=(9.5, 13.5, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.170, 0.0), yaw=8.0, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.160, 0.210, 0.0), yaw=-34.0, pole=(-0.55, -1, 0), heel_lift=0.12),
      arm_l=dict(hand=(0.21, -0.34, 1.12), pole=(0.7, 0.3, -0.6), wrist=(-8, 0, 58)),
      arm_r=dict(hand=(-0.27, -0.18, 1.02), pole=(-0.7, 0.6, -0.5), wrist=(-10, 0, -68)))
c.key(1.75, p)
c.key(2.10, combat())
c.event("RespawnDone", 1.90)


# ---------------------------------------------------------------- sleep_start
c = Clip("sleep_start", 1.8, form="one_shot",
         notes="fall asleep: the knees buckle, the body sinks to the floor and reclines")
c.key(0.00, combat())

p = combat()
p.set(pelvis=(0.0, 0.01, -0.200), pelvis_rot=(10.0, -14.0, 0.0), spine=(22.0, 10.0, 0.0),
      neck=(-6.0, 8.0, 0.0), head=(-4.0, 6.0, 0.0),
      leg_l=dict(foot=(0.15, -0.17, 0.0), yaw=8, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.17, 0.17, 0.0), yaw=-38, pole=(-0.55, -1, 0), heel_lift=0.12),
      arm_l=dict(hand=(0.24, -0.24, 1.06), pole=(0.7, 0.3, -0.55), wrist=(-4, 0, 44)),
      arm_r=dict(hand=(-0.25, -0.10, 1.02), pole=(-0.7, 0.5, -0.55), wrist=(-6, 0, -46)))
c.key(0.30, p)

p = combat()
p.set(pelvis=(0.0, 0.04, -0.800), pelvis_rot=(6.0, -8.0, 0.0), spine=(20.0, 8.0, 0.0),
      neck=(-10.0, 8.0, 0.0), head=(-8.0, 6.0, 0.0),
      leg_l=dict(foot=(0.130, -0.800, 0.0), yaw=8.0, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.125, -0.760, 0.0), yaw=-20.0, pole=(-0.5, -1, 0)),
      fingers_l=dict(curl=0.20, thumb=0.20, thumb_opp=0.15),
      fingers_r=dict(curl=0.20, thumb=0.20, thumb_opp=0.15))
_arm_at(p, "l", (0.12, 0.26, -0.28), rot=(-10, 0, 0), pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", (-0.12, 0.28, -0.28), rot=(-10, 0, 0), pole=(-0.25, 1.0, 0.0))
c.key(0.70, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.04, -0.800), pelvis_rot=(-34.0, -6.0, 0.0), spine=(14.0, 8.0, 0.0),
      neck=(-10.0, 12.0, -4.0), head=(-6.0, 8.0, -4.0),
      leg_l=dict(foot=(0.130, -0.815, 0.0), yaw=8.0, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.125, -0.790, 0.0), yaw=-18.0, pole=(-0.5, -1, 0)))
_arm_at(p, "l", (0.02, 0.16, -0.18), rot=(-20, 0, 0), pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", (-0.02, 0.18, -0.18), rot=(-20, 0, 0), pole=(-0.25, 1.0, 0.0))
c.key(1.10, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.02, -0.815), pelvis_rot=(-72.0, 0.0, 8.0), spine=(6.0, 8.0, -2.0),
      neck=(-8.0, 18.0, -6.0), head=(-4.0, 10.0, -4.0),
      leg_l=dict(foot=(0.125, -0.825, 0.0), yaw=9.0, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.120, -0.820, 0.0), yaw=-16.0, pole=(-0.5, -1, 0)))
_arm_at(p, "l", (0.14, 0.06, -0.08), wrist=ASLEEP.arm_l.wrist, pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", (-0.14, 0.08, -0.08), wrist=ASLEEP.arm_r.wrist, pole=(-0.25, 1.0, 0.0))
c.key(1.45, _fixed_normalize(p))
c.key(1.80, ASLEEP)
c.event("SleepEnter", 1.80)


# ---------------------------------------------------------------- sleep_loop
c = Clip("sleep_loop", 3.0, form="loop",
         notes="asleep on the floor: slow chest breathing, a drifting hand and a soft face")
c.key(0.00, ASLEEP)
c.key(1.50, pelvis=(0.0, 0.0, -0.824), pelvis_rot=(-90.0, 0.0, 13.0), spine=(0.0, 0.0, 0.0),
      neck=(-8.0, 24.0, -7.0), head=(-4.0, 12.0, -5.0),
      arm_l=dict(space="root", hand=(0.41, 0.29, 0.03), pole=(0.0, -1.0, 0.0)),
      arm_r=dict(space="root", hand=(-0.39, 0.25, 0.03), pole=(0.0, -1.0, 0.0)),
      leg_l=dict(foot=(0.118, -0.822, 0.0), yaw=9.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.113, -0.820, 0.0), yaw=-14.0, pole=(-1.0, 0.0, 0.0)),
      hair=((-90.0, 0.0, 0.0), (-40.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
      cable=((-120.0, 0.0, 0.0), (-50.0, 0.0, 0.0), (0.0, 0.0, 0.0)))
c.key(3.00, ASLEEP)


def _sleep_layer(t, p):
    add_breathing(p, t, 3.0, 0.55)
    w = math.sin(TAU * t / 3.0)
    p.set(spine=(p.spine[0] + 2.2 * abs(w), p.spine[1], p.spine[2]),
          head=(p.head[0] + 0.8 * w, p.head[1] + 1.4 * w, p.head[2] + 0.6 * w),
          neck=(p.neck[0] - 0.8 * abs(w), p.neck[1] + 0.7 * w, p.neck[2] + 0.3 * w))
    p.fingers_r.update(curl=0.12 + 0.10 * w, thumb=0.14 + 0.06 * w)
    p.face.update(jaw_open=0.02 + 0.03 * abs(w))


c.add_layer(_sleep_layer)


# ---------------------------------------------------------------- sleep_end
c = Clip("sleep_end", 2.3, form="one_shot",
         notes="wake up: the eyes open, the head lifts, the body rolls up and stands")
c.key(0.00, ASLEEP)

p = combat()
p.set(pelvis=(0.0, 0.02, -0.815), pelvis_rot=(-78.0, 0.0, 16.0), spine=(4.0, 6.0, -2.0),
      neck=(-2.0, 18.0, -6.0), head=(6.0, 10.0, -4.0),
      leg_l=dict(foot=(0.125, -0.805, 0.0), yaw=9.0, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.120, -0.800, 0.0), yaw=-16.0, pole=(-0.5, -1, 0)))
_arm_at(p, "l", (0.10, 0.02, -0.10), wrist=ASLEEP.arm_l.wrist, pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", (-0.10, 0.04, -0.10), wrist=ASLEEP.arm_r.wrist, pole=(-0.25, 1.0, 0.0))
p.set(fingers_l=dict(curl=1.0, thumb=0.30, thumb_opp=0.20),
      fingers_r=dict(curl=1.0, thumb=0.30, thumb_opp=0.20)),
p.face.update(blink_l=0.55, blink_r=0.55, squint_l=0.35, squint_r=0.35, jaw_open=0.22,
              brow_up_l=0.30, brow_up_r=0.30)
c.key(0.40, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.04, -0.790), pelvis_rot=(-22.0, -4.0, 10.0), spine=(14.0, 6.0, -2.0),
      neck=(0.0, 12.0, -4.0), head=(2.0, 8.0, -2.0),
      leg_l=dict(foot=(0.130, -0.760, 0.0), yaw=8.0, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.125, -0.720, 0.0), yaw=-18.0, pole=(-0.5, -1, 0)))
_arm_at(p, "l", (0.12, 0.22, -0.22), wrist=ASLEEP.arm_l.wrist, pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", (-0.12, 0.24, -0.22), wrist=ASLEEP.arm_r.wrist, pole=(-0.25, 1.0, 0.0))
p.set(fingers_l=dict(curl=0.70, thumb=0.30, thumb_opp=0.20),
      fingers_r=dict(curl=0.70, thumb=0.30, thumb_opp=0.20)),
p.face.update(blink_l=0.15, blink_r=0.15, squint_l=0.45, squint_r=0.45, jaw_open=0.15,
              brow_up_l=0.20, brow_up_r=0.20)
c.key(0.85, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.04, -0.450), pelvis_rot=(-4.0, -10.0, 4.0), spine=(14.0, 10.0, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-2.0, 6.0, 0.0),
      leg_l=dict(foot=(0.135, -0.620, 0.0), yaw=8.0, pole=(0.25, -1, 0)),
      leg_r=dict(foot=(-0.130, -0.560, 0.0), yaw=-18.0, pole=(-0.5, -1, 0)))
_arm_at(p, "l", (0.10, 0.16, -0.18), wrist=ASLEEP.arm_l.wrist, pole=(0.6, 0.4, -0.5))
_arm_at(p, "r", (-0.10, 0.18, -0.18), wrist=ASLEEP.arm_r.wrist, pole=(-0.6, 0.5, -0.5))
c.key(1.30, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.02, -0.140), pelvis_rot=(4.0, -22.0, 0.0), spine=(10.0, 13.0, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.165, 0.0), yaw=9.0, pole=(0.25, -1, 0)),
      leg_r=dict(foot=(-0.155, 0.270, 0.0), yaw=-30.0, pole=(-0.5, -1, 0), heel_lift=0.10),
      arm_l=dict(hand=(0.25, -0.32, 0.94), pole=(0.7, 0.3, -0.5), wrist=(-4, 0, 48)),
      arm_r=dict(hand=(-0.27, -0.20, 0.92), pole=(-0.7, 0.5, -0.5), wrist=(-4, 0, -48)))
c.key(1.75, p)

p = combat()
p.set(pelvis=(0.0, 0.01, -0.100), pelvis_rot=(4.0, -23.0, 0.0), spine=(9.5, 13.5, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.170, 0.0), yaw=8.0, pole=(0.22, -1, 0)),
      leg_r=dict(foot=(-0.160, 0.210, 0.0), yaw=-34.0, pole=(-0.55, -1, 0), heel_lift=0.12),
      arm_l=dict(hand=(0.22, -0.34, 1.10), pole=(0.7, 0.3, -0.5), wrist=(-6, 0, 54)),
      arm_r=dict(hand=(-0.27, -0.18, 1.02), pole=(-0.7, 0.5, -0.5), wrist=(-8, 0, -62)))
c.key(2.05, p)
c.key(2.30, combat())
c.event("SleepExit", 2.30)


# ---------------------------------------------------------------- getup_front
c = Clip("getup_front", 2.3, form="one_shot",
         notes="rise from face down: hands press the floor, a knee comes under, the feet plant, stand up")
c.key(0.00, PRONE)

p = combat()
p.set(pelvis=(0.0, 0.02, -0.790), pelvis_rot=(84.0, 0.0, 0.0), spine=(4.0, 0.0, 0.0),
      neck=(-14.0, -24.0, 8.0), head=(4.0, -10.0, 5.0),
      leg_l=dict(foot=(0.105, 0.850, 0.0), yaw=10.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.100, 0.856, 0.0), yaw=-12.0, pole=(-1.0, 0.0, 0.0)),
      arm_l=dict(space="root", hand=(0.42, -0.46, 0.05), pole=(0.25, 1.0, 0.0)),
      arm_r=dict(space="root", hand=(-0.40, -0.44, 0.05), pole=(-0.25, 1.0, 0.0)),
      fingers_l=dict(curl=0.85, thumb=0.45, thumb_opp=0.30),
      fingers_r=dict(curl=0.85, thumb=0.45, thumb_opp=0.30))
_arm_at(p, "l", (0.30, 0.06, -0.05), rot=(-10, 0, 0), pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", (-0.30, 0.04, -0.05), rot=(-10, 0, 0), pole=(-0.25, 1.0, 0.0))
_dazed_face(p, jaw_open=0.42, brow_down_l=0.35, brow_down_r=0.25)
c.key(0.30, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.05, -0.680), pelvis_rot=(50.0, 0.0, 0.0), spine=(12.0, 0.0, 0.0),
      neck=(-8.0, -14.0, 8.0), head=(6.0, -8.0, 6.0),
      leg_l=dict(foot=(0.110, 0.800, 0.0), yaw=10.0, pole=(1.0, 0.0, 0.0)),
      leg_r=dict(foot=(-0.105, 0.810, 0.0), yaw=-12.0, pole=(-1.0, 0.0, 0.0)),
      fingers_l=dict(curl=0.15, thumb=0.32, thumb_opp=0.22),
      fingers_r=dict(curl=0.15, thumb=0.32, thumb_opp=0.22))
_arm_at(p, "l", (0.02, 0.02, -0.50), rot=(-10, 0, 0), pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", (-0.02, 0.02, -0.50), rot=(-10, 0, 0), pole=(-0.25, 1.0, 0.0))
c.key(0.60, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.08, -0.520), pelvis_rot=(30.0, -4.0, 0.0), spine=(14.0, 2.0, 0.0),
      neck=(-6.0, -8.0, 6.0), head=(4.0, -5.0, 4.0),
      leg_l=dict(foot=(0.125, -0.300, 0.0), yaw=12.0, pole=(0.3, -1.0, 0.0)),
      leg_r=dict(foot=(-0.108, 0.660, 0.0), yaw=-12.0, pole=(-1.0, 0.0, 0.0)),
      fingers_l=dict(curl=0.18, thumb=0.36, thumb_opp=0.25),
      fingers_r=dict(curl=0.18, thumb=0.36, thumb_opp=0.25))
_arm_at(p, "l", (0.04, 0.03, -0.46), rot=(-20, 0, 0), pole=(0.25, 1.0, 0.0))
_arm_at(p, "r", (-0.04, 0.03, -0.46), rot=(-20, 0, 0), pole=(-0.25, 1.0, 0.0))
c.key(0.95, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.06, -0.320), pelvis_rot=(12.0, -12.0, 0.0), spine=(12.0, 8.0, 0.0),
      neck=(-4.0, 2.0, 2.0), head=(0.0, 3.0, 2.0),
      leg_l=dict(foot=(0.140, -0.120, 0.0), yaw=10.0, pole=(0.25, -1.0, 0.0)),
      leg_r=dict(foot=(-0.125, 0.450, 0.0), yaw=-22.0, pole=(-0.5, -1.0, 0.0), heel_lift=0.10),
      fingers_l=dict(curl=0.25, thumb=0.40, thumb_opp=0.30),
      fingers_r=dict(curl=0.25, thumb=0.40, thumb_opp=0.30))
_arm_at(p, "l", (0.06, 0.02, -0.30), rot=(-10, 0, 0), pole=(0.7, 0.3, -0.5))
_arm_at(p, "r", (-0.06, 0.02, -0.30), rot=(-10, 0, 0), pole=(-0.7, 0.5, -0.5))
c.key(1.35, _fixed_normalize(p))

p = combat()
p.set(pelvis=(0.0, 0.02, -0.140), pelvis_rot=(4.0, -22.0, 0.0), spine=(10.0, 13.0, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.165, 0.0), yaw=9.0, pole=(0.25, -1.0, 0.0)),
      leg_r=dict(foot=(-0.155, 0.270, 0.0), yaw=-30.0, pole=(-0.5, -1.0, 0.0), heel_lift=0.10),
      arm_l=dict(hand=(0.26, -0.34, 0.90), pole=(0.7, 0.3, -0.5), wrist=(-4, 0, 48)),
      arm_r=dict(hand=(-0.27, -0.22, 0.88), pole=(-0.7, 0.5, -0.5), wrist=(-4, 0, -46)))
c.key(1.75, p)

p = combat()
p.set(pelvis=(0.0, 0.01, -0.100), pelvis_rot=(4.0, -23.0, 0.0), spine=(9.5, 13.5, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.170, 0.0), yaw=8.0, pole=(0.22, -1.0, 0.0)),
      leg_r=dict(foot=(-0.160, 0.210, 0.0), yaw=-34.0, pole=(-0.55, -1.0, 0.0), heel_lift=0.12),
      arm_l=dict(hand=(0.22, -0.34, 1.10), pole=(0.7, 0.3, -0.5), wrist=(-6, 0, 54)),
      arm_r=dict(hand=(-0.27, -0.18, 1.02), pole=(-0.7, 0.5, -0.5), wrist=(-8, 0, -62)))
c.key(2.05, p)
c.key(2.30, combat())
c.event("GetupComplete", 2.30)


# ---------------------------------------------------------------- getup_back
c = Clip("getup_back", 2.3, form="one_shot",
         notes="rise from face up: the knees tuck in, the torso curls up, the hands push on the thighs, stand up")
c.key(0.00, SUPINE)

# 0.35 - the knees draw up and the arms swing in toward the ribs
p = combat()
p.set(pelvis=(0.0, 0.02, -0.800), pelvis_rot=(-74.0, 0.0, 12.0), spine=(6.0, 0.0, -4.0),
      neck=(-4.0, 12.0, -6.0), head=(-2.0, 8.0, -4.0),
      leg_l=dict(foot=(0.130, -0.520, 0.0), yaw=10.0, pole=(0.6, 0.0, 0.8)),
      leg_r=dict(foot=(-0.120, -0.540, 0.0), yaw=-12.0, pole=(-0.6, 0.0, 0.8)),
      fingers_l=dict(curl=0.45, thumb=0.35, thumb_opp=0.25),
      fingers_r=dict(curl=0.45, thumb=0.35, thumb_opp=0.25))
_arm_at(p, "l", (0.18, -0.20, -0.10), rot=(-20, 0, 0), pole=(0.40, 0.50, 0.70))
_arm_at(p, "r", (-0.18, -0.20, -0.10), rot=(-20, 0, 0), pole=(-0.40, 0.50, 0.70))
_dazed_face(p, jaw_open=0.30, brow_down_l=0.30, brow_down_r=0.20)
c.key(0.35, _fixed_normalize(p))

# 0.80 - the torso curls up off the floor
p = combat()
p.set(pelvis=(0.0, 0.04, -0.780), pelvis_rot=(-52.0, 0.0, 10.0), spine=(10.0, 0.0, -4.0),
      neck=(-8.0, 10.0, -4.0), head=(-6.0, 8.0, -2.0),
      leg_l=dict(foot=(0.135, -0.500, 0.0), yaw=10.0, pole=(0.6, 0.0, 0.8)),
      leg_r=dict(foot=(-0.125, -0.520, 0.0), yaw=-12.0, pole=(-0.6, 0.0, 0.8)),
      fingers_l=dict(curl=0.40, thumb=0.32, thumb_opp=0.22),
      fingers_r=dict(curl=0.40, thumb=0.32, thumb_opp=0.22))
_arm_at(p, "l", (0.16, -0.22, -0.10), rot=(-20, 0, 0), pole=(0.40, 0.50, 0.70))
_arm_at(p, "r", (-0.16, -0.22, -0.10), rot=(-20, 0, 0), pole=(-0.40, 0.50, 0.70))
_dazed_face(p, jaw_open=0.34, brow_down_l=0.35, brow_down_r=0.25)
c.key(0.80, _fixed_normalize(p))

# 1.25 - sitting up, the hands slide onto the thighs
p = combat()
p.set(pelvis=(0.0, 0.05, -0.760), pelvis_rot=(-24.0, 0.0, 6.0), spine=(12.0, 4.0, -2.0),
      neck=(-6.0, 8.0, -2.0), head=(-4.0, 6.0, 0.0),
      leg_l=dict(foot=(0.140, -0.400, 0.0), yaw=10.0, pole=(0.4, 0.0, 1.0)),
      leg_r=dict(foot=(-0.135, -0.420, 0.0), yaw=-12.0, pole=(-0.4, 0.0, 1.0)),
      fingers_l=dict(curl=0.35, thumb=0.32, thumb_opp=0.22),
      fingers_r=dict(curl=0.35, thumb=0.32, thumb_opp=0.22))
_arm_at(p, "l", (-0.02, -0.26, -0.18), rot=(-15, 0, 0), pole=(0.5, 0.8, -0.3))
_arm_at(p, "r", (0.02, -0.26, -0.18), rot=(-15, 0, 0), pole=(-0.5, 0.8, -0.3))
_dazed_face(p, jaw_open=0.22, brow_down_l=0.20, brow_down_r=0.15)
c.key(1.25, _fixed_normalize(p))

# 1.70 - push up from the thighs into a crouch
p = combat()
p.set(pelvis=(0.0, 0.05, -0.560), pelvis_rot=(-8.0, -8.0, 4.0), spine=(12.0, 8.0, 0.0),
      neck=(-4.0, 6.0, 0.0), head=(-2.0, 5.0, 0.0),
      leg_l=dict(foot=(0.150, -0.280, 0.0), yaw=9.0, pole=(0.25, -1.0, 0.0)),
      leg_r=dict(foot=(-0.145, 0.120, 0.0), yaw=-18.0, pole=(-0.5, -1.0, 0.0)),
      fingers_l=dict(curl=0.30, thumb=0.32, thumb_opp=0.22),
      fingers_r=dict(curl=0.30, thumb=0.32, thumb_opp=0.22))
_arm_at(p, "l", (0.02, -0.22, -0.26), rot=(-10, 0, 0), pole=(0.6, 0.5, -0.4))
_arm_at(p, "r", (-0.02, -0.22, -0.26), rot=(-10, 0, 0), pole=(-0.6, 0.5, -0.4))
c.key(1.70, _fixed_normalize(p))

# 1.95 - up
p = combat()
p.set(pelvis=(0.0, 0.04, -0.230), pelvis_rot=(2.0, -18.0, 2.0), spine=(10.0, 12.0, 0.0),
      neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
      leg_l=dict(foot=(0.150, -0.190, 0.0), yaw=9.0, pole=(0.25, -1.0, 0.0)),
      leg_r=dict(foot=(-0.150, 0.210, 0.0), yaw=-22.0, pole=(-0.5, -1.0, 0.0)),
      arm_l=dict(hand=(0.26, -0.22, 0.92), pole=(0.7, 0.3, -0.5), wrist=(-6, 0, 50)),
      arm_r=dict(hand=(-0.27, -0.16, 0.90), pole=(-0.7, 0.5, -0.5), wrist=(-6, 0, -48)))
c.key(1.95, p)
c.key(2.30, combat())
c.event("GetupComplete", 2.30)
