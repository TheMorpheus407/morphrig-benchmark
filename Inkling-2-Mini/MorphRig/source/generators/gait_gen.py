"""Procedural gait + pose generators for the Operative.

Coordinate convention (character space):
  x = character right (+X world at rest)
  y = character forward (world -Y at rest)
  z = character up (+Z world)

Gait direction parameter theta: 0 = forward, 90 = right strafe, 180 = backward,
270 = left strafe (clockwise viewed from above). Character faces -Y world.
"""
import math
import numpy as np
from mathutils import Vector, Matrix, Euler, Quaternion

PERIOD_FRAC = {
    "walk": 0.55,   # planted fraction
    "run": 0.36,
    "sprint": 0.34,
}

DIRS = {
    "f": 0.0, "fr": 45.0, "r": 90.0, "br": 135.0,
    "b": 180.0, "bl": 225.0, "l": 270.0, "fl": 315.0,
}


def dir_vector(dir_code, scale=1.0):
    theta = math.radians(DIRS[dir_code])
    dx = math.sin(theta)
    dy = math.cos(theta)  # character-forward component
    # character forward = -Y in world; here y points character-forward
    return Vector((dx, dy))


def lerp(a, b, t):
    return a + (b - a) * t


def smooth(t):
    return t * t * (3 - 2 * t)


def gait_state(t, dir_code, kind="walk", cycle_count=1.0, speed_scale=1.0):
    """Compute the full pose state for one phase t in [0, 1).

    kind: "walk" | "run" | "sprint"
    speed_scale: scales stride length/lift
    Returns dict with pelvis, chest, arms, legs dicts.
    """
    dir_v = dir_vector(dir_code)
    forward = dir_v.y

    # cycle params
    if kind == "walk":
        half_step = 0.30 * speed_scale
        lift_amp = 0.11 * speed_scale
        arm_swing = 0.44
        lean = 0.115 * (0.5 + 0.5 * forward)  # forward-lean; backward less
        bob_amp = 0.022
        z_leg_bend = 0.05
        planted_frac = 0.60
    elif kind == "sprint":
        half_step = 0.42 * speed_scale
        lift_amp = 0.20 * speed_scale
        arm_swing = 0.85
        lean = 0.24
        bob_amp = 0.035
        z_leg_bend = 0.10
        planted_frac = 0.34
    else:  # run
        half_step = 0.36 * speed_scale
        lift_amp = 0.17 * speed_scale
        arm_swing = 0.68
        lean = 0.17 * (0.5 + 0.5 * forward)
        bob_amp = 0.030
        z_leg_bend = 0.08
        planted_frac = 0.36

    # phase: for a loop use exactly cycle_count cycles
    # left = foot 0 (phase offset 0), right = foot 1 (offset 0.5)
    legs = {}
    for i, side in ((0, "l"), (1, "r")):
        phase = (t + i * 0.5) % 1.0
        # in-place: feet move sideways+forward relative to body along stride dir
        if phase < planted_frac:
            # planted: move from front (-half_step) to back (+half_step) along stride
            s = smooth(phase / planted_frac)
            forward_comp = lerp(-half_step, +half_step, s)
            lift = 0.0
        else:
            # swing: from back (+half_step) to front (-half_step)
            s = smooth((phase - planted_frac) / (1.0 - planted_frac))
            forward_comp = lerp(+half_step, -half_step, s)
            lift = abs(math.sin(s * math.pi)) * lift_amp
        # final foot target in character space (x, y forward, z)
        side_offset = 0.115 if i == 0 else -0.115  # left planted foot x=-0.115 (character left = -X)
        # hmm — keep side offsets fixed (stagger by direction via swing)
        # character: left foot at x = -0.115, right foot at x = +0.115
        x_foot = (-0.115 if i == 0 else 0.115)
        y_foot = forward_comp  # along character forward
        z_foot = 0.10 + lift
        legs[side] = {
            "forward_component": forward_comp,
            "lift": lift,
            "x_foot": x_foot,
            "y_foot": y_foot,
            "z_foot": z_foot,
            "phase": phase,
            "swinging": phase >= planted_frac,
        }

    # pelvis bob: dips slightly twice per cycle
    bob = abs(math.sin(t * math.pi))  # 0 at t=0 and t=1, 0.5 mid, peaks at t=0.5
    # actually walk: bob dips around foot strikes — use 2 dips
    bob = 0.5 + 0.5 * math.cos(t * 2 * math.pi * 2)  # 1 at t=0,0.5,1; min at 0.25,0.75
    pelvis_z = bob * bob_amp
    # slight side-sway toward planted leg side
    side_sway = math.sin(t * 2 * math.pi) * (0.02 if "walk" in kind else 0.035)
    # forward sway along stride
    fwd_sway = 0.06 * math.cos(t * 2 * math.pi) * (0.5 + 0.5 * forward)

    # arms: right arm swings with left leg (opposite phase)
    arm_phase = t * 2 * math.pi
    arm_right_swing = math.sin(arm_phase)   # forward swing at t=0.25
    arm_left_swing = math.sin(arm_phase + math.pi)
    # For backward walk arms swing less; for strafe, less
    arm_scale = arm_swing * (0.55 + 0.45 * (1.0 - abs(forward)))  # weaker for pure sideways
    # wait: for strafe forward=0 → arm_scale = 0.55 + 0.45 = 1.0?? For fwd forward=1 → 0.55. That's backwards.
    # Correct: strafe (sideways) needs less arm swing. forward component high → more swing.
    arm_scale = arm_swing * (0.45 + 0.55 * abs(forward))
    # hmm: forward walk (forward=1) = 1.0; strafe (0) = 0.45 ✓ ; back walk (fwd=-1 abs=1) = 1.0 — back walk arms swing like forward? keep moderate
    arm_scale = arm_swing * (0.45 + 0.35 * forward + 0.3 * abs(forward))
    # clamp
    arm_scale = max(0.3, min(arm_scale, 1.1))

    # shoulder counter-rotation
    shoulder_counter = (math.sin(arm_phase + 0.5) * 0.10) * (0.5 + 0.5 * abs(forward))

    # lean: forward leans when walking forward
    torso_lean = lean

    # torso yaw (slight swivel) — for diagonal gaits, slight facing shift toward direction
    torso_yaw = 0.0
    if abs(dir_v.x) > 0.35:
        torso_yaw = 0.6 * dir_v.x * 0.5  # slight swivel toward direction

    # knee/foot roll involves lift curve
    return {
        "pelvis_z": pelvis_z,
        "side_sway_x": side_sway * -1.0,
        "fwd_sway_y": fwd_sway,
        "torso_lean": torso_lean,
        "torso_yaw": torso_yaw,
        "shoulder_counter": shoulder_counter,
        "arm_swing_right": arm_left_swing * arm_scale,   # right arm counters left leg
        "arm_swing_left": arm_right_swing * arm_scale,   # left arm counters right leg
        "legs": legs,
        "kind": kind,
        "dir_v": dir_v,
    }


def hand_curls_gait(phase, swing_amp=1.0, hold_prop=None):
    """Slight finger curl for hand reference (unused by locomotion typically)."""
    return {}
