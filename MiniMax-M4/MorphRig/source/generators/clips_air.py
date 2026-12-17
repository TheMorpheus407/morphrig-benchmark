"""Air, landing, dash, blink and channel clips for the MorphRig Operative.

Conventions (see CLIP_AUTHORING.md): metres, Z up, the character faces -Y,
character LEFT is +X.  Authoring rotations are (pitch, yaw, roll) degrees;
pitch > 0 tips forward/down, yaw > 0 turns toward the character's left, roll > 0
leans toward the character's left.  30 FPS.  Every clip here is in place except
the four dashes, which carry 2.0 m of root motion.

The clips are chained to each other and to idle_combat:

    jump_start -> jump_air -> jump_land             -> idle_combat
    fall       -> land_heavy                         -> idle_combat
    blink_out  -> blink_in                           -> idle_combat
    channel_start -> channel_loop -> channel_end / channel_interrupt -> idle_combat

Hands are oriented with clips_combat._hand_wrist: the absolute arm.rot frame is
left handed for the right hand, so using it mirrors the result (see the note in
clips_combat.py).  Every right hand pose in this file is checked with
numpy.linalg.det(PS.solve(p).D["hand_r"]) > 0.
"""
import math

import numpy as np

import clips_combat as CB
import pose as PS
from clipdef import CLIPS, Clip, smooth
from clips_common import blink, world_to_root

FPS = 30

# idle_combat frame 0: every one-shot in this file starts and ends here.
IDLE = CLIPS["idle_combat"].at(0.0)


# ---------------------------------------------------------------- helpers

def _track_at(track, t):
    """Smoothly sample a foot track: [(t, along, z, heel, toe), ...]."""
    if t <= track[0][0]:
        return tuple(track[0][1:])
    for a, b in zip(track, track[1:]):
        if a[0] <= t <= b[0]:
            u = smooth(a[0], b[0], t)
            return tuple(x + (y - x) * u for x, y in zip(a[1:], b[1:]))
    return tuple(track[-1][1:])


def _check_hands(p, tag=""):
    """The hand frame must stay right handed (the rot field mirrors it)."""
    sol = PS.solve(p)
    for s in ("l", "r"):
        d = float(np.linalg.det(sol.D["hand_" + s]))
        if d <= 0.0:
            raise AssertionError("mirrored hand %s in %s (det=%.3f)" % (s, tag, d))


def _face(p, **kw):
    p.face.update(kw)
    return p


# ---------------------------------------------------------------- jump group
# jump_start: anticipation (load, coil) -> drive -> airborne.  The last frame
# is the takeoff pose, which is also the first frame of jump_air.

def _takeoff_pose():
    """Airborne pose at the end of jump_start / the start of jump_air."""
    p = IDLE.copy()
    p.set(pelvis=(0.0, -0.012, 0.020), pelvis_rot=(4.0, -22.0, 0.0),
          spine=(9.0, 12.0, 0.0), neck=(-6.0, 8.0, 0.0), head=(-5.0, 6.0, 0.0),
          leg_l=dict(foot=(0.145, -0.185, 0.165), yaw=8.0, heel_lift=0.0, toe_lift=0.25,
                     toe_bend=0.45, pole=(0.20, -0.90, 0.38)),
          leg_r=dict(foot=(-0.155, 0.090, 0.235), yaw=-30.0, heel_lift=0.0, toe_lift=0.20,
                     toe_bend=0.40, pole=(-0.22, -0.78, 0.58)),
          fingers_l=dict(curl=0.55, thumb=0.40, thumb_opp=0.35),
          fingers_r=dict(curl=0.60, thumb=0.45, thumb_opp=0.40))
    CB._arm_dirs(p, "l", (0.40, -0.42, 0.81), (0.24, -0.74, 0.63), flex=22.0)
    CB._arm_dirs(p, "r", (-0.40, -0.42, 0.81), (-0.24, -0.74, 0.63), flex=22.0)
    _face(p, brow_up_l=0.30, brow_up_r=0.30, squint_l=0.10, squint_r=0.10,
          lips_press=0.10, jaw_open=0.28, eye_l_pitch=-0.05, eye_r_pitch=-0.05)
    _check_hands(p, "takeoff")
    return p


TAKEOFF = _takeoff_pose()


def _jump_load(depth, swing_back):
    """Anticipation pose: the pelvis drops, the knees bend, the arms swing back."""
    p = IDLE.copy()
    p.set(pelvis=(0.0, 0.025, -depth), pelvis_rot=(6.0, -26.0, 0.0),
          spine=(12.0, 13.0, 0.0), neck=(-4.0, 9.0, 0.0), head=(-4.0, 7.0, 0.0),
          leg_l=dict(foot=(0.150, -0.150, 0.0), yaw=8.0, heel_lift=0.10, toe_lift=0.0,
                     pole=(0.22, -1.0, 0.0)),
          leg_r=dict(foot=(-0.170, 0.190, 0.0), yaw=-34.0, heel_lift=0.30, toe_lift=0.0,
                     pole=(-0.45, -1.0, 0.0)))
    CB._arm_dirs(p, "l", (0.30, 0.34 * swing_back, -0.90), (0.18, 0.28 * swing_back, -0.94), flex=26.0)
    CB._arm_dirs(p, "r", (-0.30, 0.34 * swing_back, -0.90), (-0.18, 0.28 * swing_back, -0.94), flex=26.0)
    _face(p, brow_down_l=0.55, brow_down_r=0.55, squint_l=0.30, squint_r=0.30,
          lips_press=0.35, jaw_open=0.0)
    _check_hands(p, "jump_load")
    return p


def _jump_drive():
    """The push off: the legs extend, the heels come up, the arms swing through."""
    p = IDLE.copy()
    p.set(pelvis=(0.0, -0.004, -0.098), pelvis_rot=(5.0, -22.0, 0.0),
          spine=(10.0, 12.0, 0.0), neck=(-5.0, 8.0, 0.0), head=(-4.0, 6.0, 0.0),
          leg_l=dict(foot=(0.150, -0.175, 0.0), yaw=8.0, heel_lift=0.18, toe_lift=0.35,
                     pole=(0.20, -1.0, 0.0)),
          leg_r=dict(foot=(-0.170, 0.185, 0.0), yaw=-32.0, heel_lift=0.85, toe_lift=0.10,
                     pole=(-0.30, -1.0, 0.0)))
    CB._arm_dirs(p, "l", (0.34, -0.36, 0.87), (0.26, -0.70, 0.66), flex=22.0)
    CB._arm_dirs(p, "r", (-0.34, -0.36, 0.87), (-0.26, -0.70, 0.66), flex=22.0)
    _face(p, brow_down_l=0.45, brow_down_r=0.45, squint_l=0.20, squint_r=0.20,
          lips_press=0.25, jaw_open=0.10)
    _check_hands(p, "jump_drive")
    return p


def _jump_rise():
    """The last push: the heels come up, the body rises, the arms sweep up."""
    p = IDLE.copy()
    p.set(pelvis=(0.0, -0.006, -0.030), pelvis_rot=(4.0, -22.0, 0.0),
          spine=(9.0, 12.0, 0.0), neck=(-6.0, 8.0, 0.0), head=(-5.0, 6.0, 0.0),
          leg_l=dict(foot=(0.148, -0.180, 0.030), yaw=8.0, heel_lift=0.12, toe_lift=0.30,
                     toe_bend=0.20, pole=(0.20, -0.92, 0.32)),
          leg_r=dict(foot=(-0.160, 0.140, 0.055), yaw=-32.0, heel_lift=0.60, toe_lift=0.20,
                     toe_bend=0.15, pole=(-0.26, -0.88, 0.40)))
    CB._arm_dirs(p, "l", (0.38, -0.40, 0.83), (0.24, -0.72, 0.64), flex=22.0)
    CB._arm_dirs(p, "r", (-0.38, -0.40, 0.83), (-0.24, -0.72, 0.64), flex=22.0)
    _face(p, brow_up_l=0.20, brow_up_r=0.20, squint_l=0.15, squint_r=0.15,
          lips_press=0.15, jaw_open=0.22)
    _check_hands(p, "jump_rise")
    return p


c = Clip("jump_start", 0.5, form="one_shot",
         notes="jump start: load and coil, drive off both feet, leave the ground")
c.key(0.000, IDLE.copy())
c.key(0.100, _jump_load(0.170, 1.0))
c.key(0.200, _jump_load(0.215, 1.3))
c.key(0.300, _jump_drive())
c.key(0.400, _jump_rise())
c.key(0.500, TAKEOFF.copy())
c.event("JumpTakeoff", 0.400)


# jump_air: the airborne loop.  It starts on the takeoff pose and closes on it.
def _air_pose(rise, tuck, arm_spread):
    """One sample of the airborne loop."""
    p = TAKEOFF.copy()
    p.set(pelvis=(0.0, -0.012, 0.020 + rise), pelvis_rot=(4.0, -22.0, 0.0),
          spine=(9.0, 12.0, 0.0), neck=(-6.0, 8.0, 0.0), head=(-5.0, 6.0, 0.0))
    lz = 0.165 + tuck
    rz = 0.235 + tuck * 0.7
    p.set(leg_l=dict(foot=(0.145, -0.185, lz), yaw=8.0, heel_lift=0.0, toe_lift=0.25 + tuck,
                     toe_bend=0.45, pole=(0.20, -0.90, 0.38)),
          leg_r=dict(foot=(-0.155, 0.090, rz), yaw=-30.0, heel_lift=0.0, toe_lift=0.20 + tuck * 0.7,
                     toe_bend=0.40, pole=(-0.22, -0.78, 0.58)))
    CB._arm_dirs(p, "l", (0.40 * arm_spread, -0.42, 0.81), (0.24 * arm_spread, -0.74, 0.63), flex=22.0)
    CB._arm_dirs(p, "r", (-0.40 * arm_spread, -0.42, 0.81), (-0.24 * arm_spread, -0.74, 0.63), flex=22.0)
    _face(p, brow_up_l=0.30, brow_up_r=0.30, squint_l=0.10, squint_r=0.10,
          lips_press=0.10, jaw_open=0.28)
    _check_hands(p, "jump_air")
    return p


c = Clip("jump_air", 0.6, form="loop",
         notes="airborne loop: controlled tuck, arms out for balance, slow float")
c.key(0.000, _air_pose(0.000, 0.000, 1.00))
c.key(0.150, _air_pose(0.030, 0.030, 1.05))
c.key(0.300, _air_pose(0.000, -0.020, 0.96))
c.key(0.450, _air_pose(-0.030, 0.010, 1.02))
c.finish()


# jump_land: the soft landing.  It starts on the airborne pose and settles.
def _land_pose(depth, crouch, arms_down):
    p = IDLE.copy()
    p.set(pelvis=(0.0, 0.008, -depth), pelvis_rot=(5.0, -24.0, 0.0),
          spine=(11.0 + crouch, 13.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
          leg_l=dict(foot=(0.150, -0.150, 0.0), yaw=8.0, heel_lift=0.06, toe_lift=0.0,
                     pole=(0.24, -1.0, 0.0)),
          leg_r=dict(foot=(-0.170, 0.175, 0.0), yaw=-36.0, heel_lift=0.20, toe_lift=0.0,
                     pole=(-0.50, -1.0, 0.0)))
    CB._arm_dirs(p, "l", (0.34, 0.18 * arms_down, -0.92), (0.22, 0.12 * arms_down, -0.96), flex=24.0)
    CB._arm_dirs(p, "r", (-0.34, 0.18 * arms_down, -0.92), (-0.22, 0.12 * arms_down, -0.96), flex=24.0)
    _face(p, brow_down_l=0.50, brow_down_r=0.50, squint_l=0.28, squint_r=0.28,
          lips_press=0.30, jaw_open=0.10)
    _check_hands(p, "land")
    return p


c = Clip("jump_land", 0.6, form="one_shot",
         notes="soft landing: feet contact, knees and hips absorb, settle back to the ready stance")
c.key(0.000, TAKEOFF.copy())
c.key(0.100, _land_pose(0.030, 0.0, -0.5))
c.key(0.200, _land_pose(0.075, 2.0, 0.2))
c.key(0.300, _land_pose(0.170, 6.0, 0.9))
c.key(0.400, _land_pose(0.130, 3.0, 0.5))
c.key(0.500, _land_pose(0.100, 1.0, 0.2))
c.key(0.600, IDLE.copy())
c.event("Land", 0.200)


# ---------------------------------------------------------------- fall group
# fall: the long fall posture.  Clearly different from the jump apex: the
# body is open, tilted back, the arms are up and out and the legs trail.

def _fall_pose(drift, tilt):
    p = IDLE.copy()
    p.set(pelvis=(0.0, 0.020, 0.060 + drift), pelvis_rot=(-9.0 + tilt, -20.0, 0.0),
          spine=(-6.0 + tilt, 10.0, 0.0), neck=(-12.0, 6.0, 0.0), head=(-8.0, 4.0, 0.0),
          leg_l=dict(foot=(0.160, 0.100, 0.145 + drift * 0.4), yaw=6.0, heel_lift=0.0,
                     toe_lift=0.10, toe_bend=0.65, pole=(0.18, -0.86, 0.48)),
          leg_r=dict(foot=(-0.170, 0.160, 0.155 + drift * 0.4), yaw=-26.0, heel_lift=0.0,
                     toe_lift=0.10, toe_bend=0.60, pole=(-0.20, -0.80, 0.56)),
          fingers_l=dict(curl=0.15, thumb=0.25, thumb_opp=0.20, spread=0.5),
          fingers_r=dict(curl=0.15, thumb=0.25, thumb_opp=0.20, spread=0.5))
    CB._arm_dirs(p, "l", (0.58, -0.22, 0.78), (0.24, -0.56, 0.79), flex=26.0)
    CB._arm_dirs(p, "r", (-0.58, -0.22, 0.78), (-0.24, -0.56, 0.79), flex=26.0)
    CB._hand_wrist(p, "l", (0.10, -0.30, 0.95), (0.90, 0.10, -0.42))
    CB._hand_wrist(p, "r", (-0.10, -0.30, 0.95), (-0.90, 0.10, -0.42))
    _face(p, brow_up_l=0.60, brow_up_r=0.60, brow_inner_up_l=0.30, brow_inner_up_r=0.30,
          squint_l=0.0, squint_r=0.0, lips_press=0.0, jaw_open=0.38, lip_funnel=0.20)
    _check_hands(p, "fall")
    return p


c = Clip("fall", 0.8, form="loop",
         notes="long fall: body open and tilted back, arms up and out, legs trailing")
c.key(0.000, _fall_pose(0.000, 0.0))
c.key(0.200, _fall_pose(0.022, 2.0))
c.key(0.400, _fall_pose(0.000, 0.0))
c.key(0.600, _fall_pose(-0.022, -2.0))
c.finish()


# land_heavy: a hard landing from the fall pose.  The weight is obvious and
# the recovery is slower than the soft landing.
c = Clip("land_heavy", 0.8, form="one_shot",
         notes="hard landing: the body slams down, deep knee and hip compression, slow recovery")
c.key(0.000, _fall_pose(0.000, 0.0))
c.key(0.100, _land_pose(0.050, 3.0, 0.4))
c.key(0.200, _land_pose(0.270, 9.0, 1.3))
c.key(0.300, _land_pose(0.305, 12.0, 1.7))
c.key(0.400, _land_pose(0.235, 7.0, 1.0))
c.key(0.533, _land_pose(0.155, 3.0, 0.4))
c.key(0.667, _land_pose(0.110, 1.0, 0.1))
c.key(0.800, IDLE.copy())
c.event("Land", 0.100)


# ---------------------------------------------------------------- dash group
# The dashes carry 2.0 m of root motion.  The feet are authored in WORLD
# space and converted into root space by the clip layer, so a planted foot
# really stays planted while the root slides under it.

DASH_T = 0.5

# foot tracks: (t, along, z, heel_lift, toe_lift).  The lead foot starts 0.17 m
# ahead of the trail foot along the travel direction.
_DASH_LEAD = [(0.000, 0.170, 0.000, 0.00, 0.00),
               (0.025, 0.170, 0.000, 0.55, 0.00),
               (0.045, 0.170, 0.070, 0.30, 0.40),
               (0.080, 0.420, 0.115, 0.30, 0.45),
               (0.110, 0.670, 0.000, 0.30, 0.25),
               (0.135, 0.670, 0.000, 0.60, 0.00),
               (0.155, 0.670, 0.070, 0.30, 0.40),
               (0.190, 0.920, 0.115, 0.30, 0.45),
               (0.220, 1.170, 0.000, 0.30, 0.25),
               (0.245, 1.170, 0.000, 0.60, 0.00),
               (0.265, 1.170, 0.070, 0.30, 0.40),
               (0.300, 1.420, 0.115, 0.30, 0.45),
               (0.330, 1.670, 0.000, 0.30, 0.25),
               (0.355, 1.670, 0.000, 0.60, 0.00),
               (0.375, 1.670, 0.070, 0.30, 0.40),
               (0.410, 1.920, 0.115, 0.30, 0.45),
               (0.440, 2.170, 0.000, 0.00, 0.00),
               (0.500, 2.170, 0.000, 0.00, 0.00)]

_DASH_TRAIL = [(0.000, -0.170, 0.000, 0.12, 0.00),
                (0.010, -0.170, 0.000, 0.65, 0.00),
                (0.030, -0.170, 0.070, 0.30, 0.40),
                (0.065, 0.080, 0.115, 0.30, 0.45),
                (0.110, 0.330, 0.000, 0.30, 0.25),
                (0.135, 0.330, 0.000, 0.60, 0.00),
                (0.155, 0.330, 0.070, 0.30, 0.40),
                (0.190, 0.580, 0.115, 0.30, 0.45),
                (0.220, 0.830, 0.000, 0.30, 0.25),
                (0.245, 0.830, 0.000, 0.60, 0.00),
                (0.265, 0.830, 0.070, 0.30, 0.40),
                (0.300, 1.080, 0.115, 0.30, 0.45),
                (0.330, 1.330, 0.000, 0.30, 0.25),
                (0.355, 1.330, 0.000, 0.60, 0.00),
                (0.375, 1.330, 0.070, 0.30, 0.40),
                (0.410, 1.580, 0.115, 0.30, 0.45),
                (0.440, 1.830, 0.000, 0.12, 0.00),
                (0.500, 1.830, 0.000, 0.12, 0.00)]

DASH_SPECS = {
    "dash_f": dict(
        A=(0.0, -1.0), swing=(0.0, 1.0),
        notes="ground dash forward, 2 m root motion, low drive with a long stride",
        torso=[(0.000, None),
               (0.067, dict(pelvis=(0.0, 0.020, -0.128), pelvis_rot=(5.0, -28.0, 0.0),
                            spine=(2.0, 16.0, 0.0), neck=(-2.0, 10.0, 0.0), head=(-2.0, 8.0, 0.0))),
               (0.133, dict(pelvis=(0.0, 0.0, -0.132), pelvis_rot=(8.0, -20.0, 0.0),
                            spine=(22.0, 12.0, 0.0), neck=(-8.0, 8.0, 0.0), head=(-7.0, 6.0, 0.0))),
               (0.200, dict(pelvis=(0.0, -0.010, -0.126), pelvis_rot=(9.0, -18.0, 0.0),
                            spine=(24.0, 10.0, 0.0), neck=(-9.0, 7.0, 0.0), head=(-8.0, 5.0, 0.0))),
               (0.267, dict(pelvis=(0.0, -0.005, -0.122), pelvis_rot=(7.0, -20.0, 0.0),
                            spine=(18.0, 12.0, 0.0), neck=(-7.0, 8.0, 0.0), head=(-6.0, 6.0, 0.0))),
               (0.333, dict(pelvis=(0.0, 0.0, -0.114), pelvis_rot=(5.0, -22.0, 0.0),
                            spine=(13.0, 13.0, 0.0), neck=(-5.0, 9.0, 0.0), head=(-4.0, 7.0, 0.0))),
               (0.400, dict(pelvis=(0.0, 0.005, -0.098), pelvis_rot=(4.0, -24.0, 0.0),
                            spine=(10.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0))),
               (0.467, dict(pelvis=(0.0, 0.010, -0.085), pelvis_rot=(4.0, -24.0, 0.0),
                            spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)))]),
    "dash_b": dict(
        A=(0.0, 1.0), swing=(0.0, -1.0),
        notes="ground dash backward, 2 m root motion, chest counter-rotated, short steps",
        torso=[(0.000, None),
               (0.067, dict(pelvis=(0.0, 0.020, -0.130), pelvis_rot=(4.0, -20.0, 0.0),
                            spine=(4.0, 12.0, 0.0), neck=(-2.0, 9.0, 0.0), head=(-2.0, 7.0, 0.0))),
               (0.133, dict(pelvis=(0.0, 0.0, -0.132), pelvis_rot=(2.0, -16.0, 0.0),
                            spine=(-6.0, 10.0, 0.0), neck=(0.0, 8.0, 0.0), head=(1.0, 6.0, 0.0))),
               (0.200, dict(pelvis=(0.0, 0.005, -0.126), pelvis_rot=(1.0, -14.0, 0.0),
                            spine=(-8.0, 9.0, 0.0), neck=(1.0, 7.0, 0.0), head=(2.0, 5.0, 0.0))),
               (0.267, dict(pelvis=(0.0, 0.0, -0.122), pelvis_rot=(2.0, -18.0, 0.0),
                            spine=(-3.0, 11.0, 0.0), neck=(-1.0, 8.0, 0.0), head=(0.0, 6.0, 0.0))),
               (0.333, dict(pelvis=(0.0, 0.0, -0.114), pelvis_rot=(3.0, -21.0, 0.0),
                            spine=(4.0, 12.0, 0.0), neck=(-3.0, 9.0, 0.0), head=(-2.0, 7.0, 0.0))),
               (0.400, dict(pelvis=(0.0, 0.005, -0.098), pelvis_rot=(4.0, -23.0, 0.0),
                            spine=(7.0, 13.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0))),
               (0.467, dict(pelvis=(0.0, 0.010, -0.085), pelvis_rot=(4.0, -24.0, 0.0),
                            spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)))]),
    "dash_l": dict(
        A=(1.0, 0.0), swing=(-0.90, 0.45), arm_scale=0.60,
        notes="ground dash left, 2 m root motion, hips open toward the travel",
        torso=[(0.000, None),
               (0.067, dict(pelvis=(0.015, 0.020, -0.130), pelvis_rot=(4.0, -20.0, 0.0),
                            spine=(3.0, 14.0, 0.0), neck=(-2.0, 9.0, 0.0), head=(-2.0, 7.0, 0.0))),
               (0.133, dict(pelvis=(0.0, 0.0, -0.132), pelvis_rot=(5.0, -14.0, 0.0),
                            spine=(6.0, 18.0, 10.0), neck=(-4.0, 10.0, -4.0), head=(-3.0, 8.0, -3.0))),
               (0.200, dict(pelvis=(-0.010, 0.0, -0.126), pelvis_rot=(6.0, -12.0, 0.0),
                            spine=(8.0, 20.0, 13.0), neck=(-5.0, 11.0, -5.0), head=(-4.0, 9.0, -4.0))),
               (0.267, dict(pelvis=(-0.005, 0.0, -0.122), pelvis_rot=(5.0, -16.0, 0.0),
                            spine=(8.0, 18.0, 10.0), neck=(-4.0, 10.0, -4.0), head=(-3.0, 8.0, -3.0))),
               (0.333, dict(pelvis=(0.0, 0.0, -0.114), pelvis_rot=(4.0, -20.0, 0.0),
                            spine=(9.0, 16.0, 5.0), neck=(-4.0, 9.0, -2.0), head=(-3.0, 7.0, -1.0))),
               (0.400, dict(pelvis=(0.0, 0.005, -0.098), pelvis_rot=(4.0, -23.0, 0.0),
                            spine=(9.0, 15.0, 2.0), neck=(-4.0, 8.0, -1.0), head=(-3.0, 6.0, 0.0))),
               (0.467, dict(pelvis=(0.0, 0.010, -0.085), pelvis_rot=(4.0, -24.0, 0.0),
                            spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)))]),
    "dash_r": dict(
        A=(-1.0, 0.0), swing=(0.90, 0.45), arm_scale=0.60,
        notes="ground dash right, 2 m root motion, hips open toward the travel",
        torso=[(0.000, None),
               (0.067, dict(pelvis=(-0.015, 0.020, -0.130), pelvis_rot=(4.0, -28.0, 0.0),
                            spine=(3.0, 12.0, 0.0), neck=(-2.0, 9.0, 0.0), head=(-2.0, 7.0, 0.0))),
               (0.133, dict(pelvis=(0.0, 0.0, -0.132), pelvis_rot=(5.0, -32.0, 0.0),
                            spine=(6.0, 8.0, -10.0), neck=(-4.0, 7.0, 4.0), head=(-3.0, 5.0, 3.0))),
               (0.200, dict(pelvis=(0.010, 0.0, -0.126), pelvis_rot=(6.0, -36.0, 0.0),
                            spine=(8.0, 6.0, -13.0), neck=(-5.0, 6.0, 5.0), head=(-4.0, 4.0, 4.0))),
               (0.267, dict(pelvis=(0.005, 0.0, -0.122), pelvis_rot=(5.0, -30.0, 0.0),
                            spine=(8.0, 9.0, -10.0), neck=(-4.0, 7.0, 4.0), head=(-3.0, 5.0, 3.0))),
               (0.333, dict(pelvis=(0.0, 0.0, -0.114), pelvis_rot=(4.0, -26.0, 0.0),
                            spine=(9.0, 12.0, -5.0), neck=(-4.0, 8.0, 2.0), head=(-3.0, 6.0, 1.0))),
               (0.400, dict(pelvis=(0.0, 0.005, -0.098), pelvis_rot=(4.0, -25.0, 0.0),
                            spine=(9.0, 13.0, -2.0), neck=(-4.0, 8.0, 1.0), head=(-3.0, 6.0, 0.0))),
               (0.467, dict(pelvis=(0.0, 0.010, -0.085), pelvis_rot=(4.0, -24.0, 0.0),
                            spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)))]),
}

# arm swing offsets per torso key: how far the hands travel along the swing
# direction (negative = they swing through to the other side)
_DASH_ARM = [0.0, 0.16, 0.32, 0.24, -0.10, -0.05, 0.0, 0.0]
_DASH_ARM_Z = [0.0, -0.06, -0.12, -0.09, -0.02, 0.0, 0.0, 0.0]

# the determined expression the dash runs through; it is faded in and out so
# the first and the last frame stay exactly on the idle_combat face
DASH_FACE = dict(brow_down_l=0.52, brow_down_r=0.52, squint_l=0.26, squint_r=0.26,
                 lips_press=0.34, jaw_open=0.0)


def _dash_root(A, t):
    """2 m of travel with a trapezoidal speed: a short ramp at each end."""
    T = DASH_T
    r = 0.06
    v = 2.0 / (T - r)
    if t <= r:
        d = 0.5 * v * t * t / r
    elif t <= T - r:
        d = 0.5 * v * r + v * (t - r)
    else:
        u = t - (T - r)
        d = 0.5 * v * r + v * (T - 2.0 * r) + v * u - 0.5 * v * u * u / r
    return (A[0] * d, A[1] * d, 0.0)


def _reachable(p, side, target, max_reach=0.470):
    """Pull a hand target in so it stays inside the arm reach."""
    sol = PS.solve(p)
    sh = sol.P["upperarm_" + side]
    d = [float(target[i]) - float(sh[i]) for i in range(3)]
    dist = math.sqrt(sum(x * x for x in d))
    if dist > max_reach and dist > 1e-9:
        k = max_reach / dist
        target = tuple(float(sh[i]) + d[i] * k for i in range(3))
    return target


def _dash_clip(cid, spec):
    """Build one ground dash: 2 m of root motion, the feet planted in world space.

    The foot tracks are authored in WORLD space, so a planted foot really stays put while
    the root slides under it and the hips travel with the root, exactly like a real stride.
    The solver works in root space (see pose.frames), so every target is mapped with
    world_to_root(); the dash never yaws, so the foot yaw and pole stay as authored.
    """
    A = spec["A"]
    sw = spec["swing"]
    lh = IDLE["arm_l"].hand
    rh = IDLE["arm_r"].hand
    c = Clip(cid, DASH_T, form="one_shot", root_motion="root_motion",
             speed=400.0, direction=A, notes=spec["notes"])

    for i, (t, torso) in enumerate(spec["torso"]):
        p = IDLE.copy()
        if torso:
            p.set(**torso)
        a = _DASH_ARM[i] * spec.get("arm_scale", 1.0)
        z = _DASH_ARM_Z[i]
        hl = (lh[0] + sw[0] * a, lh[1] + sw[1] * a, lh[2] + z)
        hr = (rh[0] + sw[0] * a, rh[1] + sw[1] * a, rh[2] + z)
        hl = _reachable(p, "l", hl)
        hr = _reachable(p, "r", hr)
        p.set(arm_l=dict(hand=hl, space="root", pole=(0.70, 0.30, -0.60), wrist=(-8, 0, 60)),
              arm_r=dict(hand=hr, space="root", pole=(-0.70, 0.60, -0.50), wrist=(-10, 0, -70)))
        c.key(t, p)

    # which foot leads depends on the travel direction
    l_start = IDLE["leg_l"].foot
    r_start = IDLE["leg_r"].foot
    along_l = l_start[0] * A[0] + l_start[1] * A[1]
    along_r = r_start[0] * A[0] + r_start[1] * A[1]
    if along_l >= along_r:
        lead, trail = "l", "r"
        lead_lat = (l_start[0] - along_l * A[0], l_start[1] - along_l * A[1])
        trail_lat = (r_start[0] - along_r * A[0], r_start[1] - along_r * A[1])
    else:
        lead, trail = "r", "l"
        lead_lat = (r_start[0] - along_r * A[0], r_start[1] - along_r * A[1])
        trail_lat = (l_start[0] - along_l * A[0], l_start[1] - along_l * A[1])

    tracks = {"l": _DASH_LEAD if lead == "l" else _DASH_TRAIL,
              "r": _DASH_LEAD if lead == "r" else _DASH_TRAIL}
    lats = {"l": lead_lat if lead == "l" else trail_lat,
            "r": lead_lat if lead == "r" else trail_lat}

    # The tracks are built on a symmetric stance (the feet 0.17 m apart); the
    # real ready stance is not, so each foot is shifted to its own start and
    # carries the heel lift of the stance it starts from.
    starts = {"l": along_l, "r": along_r}
    shift = {}
    heel_off = {}
    for side in ("l", "r"):
        first = 0.170 if side == lead else -0.170
        shift[side] = starts[side] - first
        heel_off[side] = float(IDLE["leg_" + side].heel_lift) - (0.00 if side == lead else 0.12)

    def fn(t, p):
        u = min(max(t / DASH_T, 0.0), 1.0)
        root = _dash_root(A, t)
        p.set(root=root)
        for side in ("l", "r"):
            track, lat = tracks[side], lats[side]
            along, fz, heel, toe = _track_at(track, t)
            along += shift[side]
            heel = min(1.0, max(0.0, heel + heel_off[side]))
            foot_w = (A[0] * along + lat[0], A[1] * along + lat[1], fz)
            p["leg_" + side].update(foot=world_to_root(foot_w, p), heel_lift=heel, toe_lift=toe)
        w = 0.0 if (t <= 0.0 or t >= DASH_T) else math.sin(math.pi * u) ** 0.5
        for k, v in DASH_FACE.items():
            base = float(IDLE.face.get(k, 0.0))
            p.face[k] = base + (v - base) * w
        b = blink(t, [0.25])
        p.face.update(blink_l=b, blink_r=b)
        return p

    c.add_layer(fn)
    c.event("DashStart", 0.0)
    c.event("DashEnd", DASH_T)
    return c


for _cid in ("dash_f", "dash_b", "dash_l", "dash_r"):
    _dash_clip(_cid, DASH_SPECS[_cid])


# ---------------------------------------------------------------- blink group
# blink_out ends in a compact "gone" pose; blink_in starts from it.

def _gone_pose():
    """Compact crouch: the body is folded in, the arms are pulled in, the head is down."""
    p = IDLE.copy()
    p.set(pelvis=(0.0, 0.020, -0.300), pelvis_rot=(10.0, -14.0, 0.0),
          spine=(26.0, 10.0, 0.0), neck=(22.0, 6.0, 0.0), head=(16.0, 4.0, 0.0),
          leg_l=dict(foot=(0.130, -0.115, 0.0), yaw=10.0, heel_lift=0.30, toe_lift=0.0,
                     pole=(0.20, -1.0, 0.0)),
          leg_r=dict(foot=(-0.130, 0.105, 0.0), yaw=-24.0, heel_lift=0.35, toe_lift=0.0,
                     pole=(-0.24, -1.0, 0.0)),
          fingers_l=dict(curl=0.90, thumb=0.60, thumb_opp=0.70),
          fingers_r=dict(curl=0.90, thumb=0.60, thumb_opp=0.70))
    CB._arm_dirs(p, "l", (-0.35, -0.25, -0.90), (0.25, -0.45, 0.86), flex=44.0)
    CB._arm_dirs(p, "r", (0.35, -0.25, -0.90), (-0.25, -0.45, 0.86), flex=44.0)
    _face(p, blink_l=1.0, blink_r=1.0, brow_down_l=0.65, brow_down_r=0.65,
          squint_l=0.45, squint_r=0.45, lips_press=0.45, jaw_open=0.0)
    _check_hands(p, "gone")
    return p


GONE = _gone_pose()


def _blink_prep(depth, tuck):
    """The wind up before the disappearance."""
    p = IDLE.copy()
    p.set(pelvis=(0.0, 0.015, -depth), pelvis_rot=(8.0, -20.0, 0.0),
          spine=(14.0 + tuck, 12.0, 0.0), neck=(-2.0, 8.0, 0.0), head=(-2.0, 6.0, 0.0),
          leg_l=dict(foot=(0.140, -0.130, 0.0), yaw=9.0, heel_lift=0.18, toe_lift=0.0,
                     pole=(0.21, -1.0, 0.0)),
          leg_r=dict(foot=(-0.155, 0.160, 0.0), yaw=-32.0, heel_lift=0.30, toe_lift=0.0,
                     pole=(-0.42, -1.0, 0.0)))
    CB._arm_dirs(p, "l", (0.20, -0.32, -0.92), (0.12, -0.58, -0.80), flex=32.0)
    CB._arm_dirs(p, "r", (-0.20, -0.32, -0.92), (-0.12, -0.58, -0.80), flex=32.0)
    _face(p, blink_l=0.55, blink_r=0.55, brow_down_l=0.60, brow_down_r=0.60,
          squint_l=0.40, squint_r=0.40, lips_press=0.40, jaw_open=0.0)
    _check_hands(p, "blink_prep")
    return p


c = Clip("blink_out", 0.5, form="one_shot",
         notes="blink out: the body contracts into a compact crouch, the operative vanishes")
c.key(0.000, IDLE.copy())
c.key(0.100, _blink_prep(0.120, 0.0))
c.key(0.200, _blink_prep(0.215, 4.0))
c.key(0.300, GONE.copy())
c.key(0.400, GONE.copy())
c.key(0.500, GONE.copy())
c.event("BlinkTeleport", 0.300)


def _blink_out_layer(t, p):
    """A short tremor while the body is gone; it is zero again at the end."""
    amp = smooth(0.30, 0.40, t) * (1.0 - smooth(0.42, 0.50, t))
    if amp <= 0.0:
        return p
    w = 26.0 * math.pi
    p.set(spine=(p.spine[0] + 0.9 * amp * math.sin(w * t),
                 p.spine[1] + 0.7 * amp * math.sin(w * t + 1.1),
                 p.spine[2]),
          neck=(p.neck[0] + 1.4 * amp * math.sin(w * t + 0.7), p.neck[1], p.neck[2]))
    return p


c.add_layer(_blink_out_layer)


# blink_in: reappear, plant, settle.
c = Clip("blink_in", 0.5, form="one_shot",
         notes="blink in: the operative reappears out of the crouch, plants and settles to the ready stance")
c.key(0.000, GONE.copy())
c.key(0.133, _blink_prep(0.215, 4.0))
c.key(0.267, _blink_prep(0.120, 0.0))
c.key(0.400, _land_pose(0.095, 1.0, 0.2))
c.key(0.500, IDLE.copy())
c.event("BlinkTeleport", 0.0)


# ---------------------------------------------------------------- channel group
# A sustained wrist-emitter channel: the right arm is extended, the body is
# braced and squared, the face is focused.

def _channel_pose(drift=0.0, arm=0.0, brow=0.55):
    """The sustainable channel pose.  drift/arm animate the held beam."""
    p = IDLE.copy()
    p.set(pelvis=(0.0, 0.0, -0.110), pelvis_rot=(3.0, -8.0, 0.0),
          spine=(6.0, 4.0, 0.0), neck=(-2.0, 0.0, 0.0), head=(-1.0, 0.0, 0.0),
          leg_l=dict(foot=(0.160, -0.120, 0.0), yaw=8.0, heel_lift=0.05, toe_lift=0.0,
                     pole=(0.22, -1.0, 0.0)),
          leg_r=dict(foot=(-0.170, 0.145, 0.0), yaw=-36.0, heel_lift=0.16, toe_lift=0.0,
                     pole=(-0.50, -1.0, 0.0)),
          fingers_l=dict(curl=0.80, thumb=0.55, thumb_opp=0.55),
          fingers_r=dict(curl=0.06, thumb=0.18, thumb_opp=0.12))
    # the right emitter is extended, the left arm is pulled back as a counterweight
    CB._arm_dirs(p, "r", (-0.05 - 0.02 * arm, -0.32, -0.95),
                 (0.0, -0.99, 0.06 + 0.04 * arm), flex=12.0)
    CB._arm_dirs(p, "l", (0.19, 0.09, -0.98), (0.02, 0.17, -0.90), flex=18.0)
    CB._hand_wrist(p, "r", (0.0, -1.0, 0.02), (0.0, 0.0, -1.0))
    CB._hand_wrist(p, "l", (0.0, -0.4, -0.92), (0.90, 0.0, -0.44))
    p.set(pelvis=(p.pelvis[0], p.pelvis[1] + drift * 0.02, p.pelvis[2]),
          spine=(p.spine[0] + drift * 0.8, p.spine[1] + drift * 1.2, p.spine[2]))
    _face(p, brow_down_l=brow, brow_down_r=brow, squint_l=0.30, squint_r=0.30,
          lips_press=0.40, jaw_open=0.0, eye_l_yaw=0.04, eye_r_yaw=0.04)
    _check_hands(p, "channel")
    return p


CHANNEL = _channel_pose()


def _channel_entry(raise_):
    """The arms come up into the channel pose."""
    p = IDLE.copy()
    p.set(pelvis=(0.0, 0.0, -0.110), pelvis_rot=(3.0, -8.0, 0.0),
          spine=(6.0, 4.0, 0.0), neck=(-2.0, 0.0, 0.0), head=(-1.0, 0.0, 0.0),
          leg_l=dict(foot=(0.160, -0.120, 0.0), yaw=8.0, heel_lift=0.05,
                     pole=(0.22, -1.0, 0.0)),
          leg_r=dict(foot=(-0.170, 0.145, 0.0), yaw=-36.0, heel_lift=0.16,
                     pole=(-0.50, -1.0, 0.0)),
          fingers_l=dict(curl=0.80, thumb=0.55, thumb_opp=0.55),
          fingers_r=dict(curl=0.06, thumb=0.18, thumb_opp=0.12))
    CB._arm_dirs(p, "r", (-0.30 - 0.20 * raise_, -0.20, -0.93),
                 (-0.10 - 0.10 * raise_, -0.85, -0.52 + 0.58 * raise_), flex=12.0)
    CB._arm_dirs(p, "l", (0.34, 0.16, -0.93), (0.16, 0.10, -0.98), flex=18.0)
    CB._hand_wrist(p, "r", (0.0, -0.60 - 0.40 * raise_, -0.80 + 0.82 * raise_), (0.0, 0.0, -1.0))
    _face(p, brow_down_l=0.45, brow_down_r=0.45, squint_l=0.20, squint_r=0.20,
          lips_press=0.30, jaw_open=0.0)
    _check_hands(p, "channel_entry")
    return p


c = Clip("channel_start", 0.6, form="one_shot",
         notes="channel start: the right emitter comes up and levels, the body squares and braces")
c.key(0.000, IDLE.copy())
c.key(0.133, _channel_entry(0.15))
c.key(0.267, _channel_entry(0.55))
c.key(0.400, _channel_entry(0.85))
c.key(0.500, _channel_pose(0.35))
c.key(0.600, CHANNEL.copy())
c.event("ChannelStart", 0.500)


# channel_loop: the sustained beam.  Restrained, and it closes exactly.
c = Clip("channel_loop", 1.2, form="loop",
         notes="channel loop: the beam is sustained, the body holds with a slow drift and a micro tremor")
c.key(0.000, CHANNEL.copy())
c.key(0.300, _channel_pose(1.0, 0.6))
c.key(0.600, CHANNEL.copy())
c.key(0.900, _channel_pose(-1.0, -0.6))
c.finish()


# channel_end: the deliberate release.
c = Clip("channel_end", 0.5, form="one_shot",
         notes="channel end: the emitter is closed deliberately, the arms drop back to the guard")
c.key(0.000, CHANNEL.copy())
c.key(0.133, _channel_pose(0.4, 0.3, brow=0.45))
c.key(0.267, _channel_entry(0.45))
c.key(0.400, _blink_prep(0.110, 0.0))
c.key(0.500, IDLE.copy())
c.event("ChannelEnd", 0.133)


# channel_interrupt: the channel is broken off by something else.  No
# deliberate release gesture: the body is jolted and stumbles.
def _interrupt_pose(amount, brow, jaw):
    p = IDLE.copy()
    p.set(pelvis=(0.0, 0.010 * amount, -0.110 + 0.030 * amount),
          pelvis_rot=(3.0 - 6.0 * amount, -8.0 - 14.0 * amount, 3.0 * amount),
          spine=(6.0 - 8.0 * amount, 4.0 - 18.0 * amount, -4.0 * amount),
          neck=(-2.0 + 6.0 * amount, 0.0 - 10.0 * amount, 0.0),
          head=(-1.0 + 8.0 * amount, 0.0 - 8.0 * amount, 0.0),
          leg_l=dict(foot=(0.160 + 0.020 * amount, -0.120 - 0.060 * amount, 0.0),
                     yaw=8.0, heel_lift=0.05 + 0.10 * amount, pole=(0.22, -1.0, 0.0)),
          leg_r=dict(foot=(-0.170, 0.145 + 0.070 * amount, 0.0),
                     yaw=-36.0, heel_lift=0.16 + 0.10 * amount, pole=(-0.50, -1.0, 0.0)),
          fingers_l=dict(curl=0.85, thumb=0.60, thumb_opp=0.60),
          fingers_r=dict(curl=0.55, thumb=0.50, thumb_opp=0.50))
    CB._arm_dirs(p, "r", (-0.05 - 0.55 * amount, -0.32 + 0.10 * amount, -0.95 + 0.55 * amount),
                 (0.0 - 0.30 * amount, -0.99 + 0.30 * amount, 0.06 - 0.20 * amount), flex=12.0)
    CB._arm_dirs(p, "l", (0.28 + 0.50 * amount, 0.10, -0.95 + 0.60 * amount),
                 (0.10, 0.22 - 0.10 * amount, -0.97 + 0.20 * amount), flex=18.0)
    _face(p, brow_down_l=brow, brow_down_r=brow, squint_l=0.10, squint_r=0.10,
          lips_press=0.20, jaw_open=jaw, brow_up_l=0.35 * amount, brow_up_r=0.35 * amount)
    _check_hands(p, "interrupt")
    return p


c = Clip("channel_interrupt", 0.5, form="one_shot",
         notes="channel interrupt: the beam is broken off, the body is jolted and stumbles back to control")
c.key(0.000, CHANNEL.copy())
c.key(0.067, _interrupt_pose(0.45, 0.35, 0.22))
c.key(0.133, _interrupt_pose(1.0, 0.20, 0.42))
c.key(0.267, _interrupt_pose(0.65, 0.35, 0.25))
c.key(0.400, _blink_prep(0.120, 0.0))
c.key(0.500, IDLE.copy())
c.event("ChannelInterrupt", 0.067)
