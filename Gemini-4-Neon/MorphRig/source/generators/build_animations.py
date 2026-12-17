#!/usr/bin/env python3
"""Author all 96 MorphRig animations/poses onto editable Control Rig Actions (CTRL_<id>),
bake them cleanly to Deformation Skeleton + Shape-Key Slotted Actions (<id>),
save Operative.blend, and emit docs/animation_manifest.json."""

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
from mathutils import Vector

from animation_specs import ANIMATION_SPECS
from anim_rig_helpers import (
    RigPoser, bell, clamp, ease_out_pow, eval_directional_gait,
    lerp, record_clip_ctrl_and_bake_def, smootherstep, smoothstep, window_blend,
)

ROOT = Path(__file__).resolve().parents[2]
BLEND_PATH = ROOT / "source" / "Operative.blend"
ALIGN_PATH = ROOT / "source" / "audio" / "dialogue_alignment.json"
MANIFEST_PATH = ROOT / "docs" / "animation_manifest.json"


# =============================================================================
# Shared Canonical State Anchor Poses (guarantees exact seamless state handoffs!)
# =============================================================================

def pose_channel_hold(p: RigPoser, phase: float = 0.0) -> None:
    """Sustainable forward beam-channel pose (shared boundary of start/loop/end/interrupt)."""
    pulse = math.sin(phase * 2.0 * math.pi)
    tremor = math.sin(phase * 6.0 * math.pi) * 0.006
    p.reset()
    p.move_world_delta("ctrl_pelvis", 0.0, 0.05, -0.095 + pulse * 0.008)
    p.rot_world_deg("ctrl_pelvis", 8.0, 0.0, -14.0)
    p.set_spine(10.0 + pulse * 1.5, 0.0, 14.0)
    p.set_neck_head(-12.0, 0.0, 0.0)
    p.set_foot_ik("l", (0.18, -0.18, 0.0), yaw_deg=12.0, knee_pole=(0.24, -0.62, 0.45))
    p.set_foot_ik("r", (-0.18, 0.16, 0.0), yaw_deg=-24.0, knee_pole=(-0.26, -0.35, 0.45))
    # Right cyber emitter aimed straight forward; left organic hand bracing right forearm!
    p.set_hand_ik("r", (-0.06, -0.54 + tremor, 1.32 + pulse * 0.008), pole=(-0.38, -0.10, 1.18), rot_deg=(0.0, 10.0, 72.0), curl=0.20)
    p.set_hand_ik("l", (0.04, -0.36 + tremor, 1.27 + pulse * 0.008), pole=(0.38, -0.05, 1.14), rot_deg=(12.0, -25.0, -55.0), curl=0.45)
    p.set_face_preset("focus", 0.90)


def pose_charge_hold(p: RigPoser, phase: float = 0.0) -> None:
    """Coiled high-energy charge hold (shared boundary of start/hold/release/cancel)."""
    breath = math.sin(phase * 2.0 * math.pi)
    vib = math.sin(phase * 8.0 * math.pi) * 0.005
    p.reset()
    p.move_world_delta("ctrl_pelvis", -0.03, 0.08, -0.145 + breath * 0.014)
    p.rot_world_deg("ctrl_pelvis", 12.0, 0.0, -28.0)
    p.set_spine(12.0 - breath * 2.5, -4.0, -18.0)
    p.set_neck_head(-14.0, 3.0, 38.0)
    p.set_foot_ik("l", (0.19, -0.22, 0.0), yaw_deg=14.0, knee_pole=(0.24, -0.66, 0.44))
    p.set_foot_ik("r", (-0.22, 0.22, 0.0), yaw_deg=-35.0, knee_pole=(-0.32, -0.26, 0.44))
    # Right emitter pulled back coiled near hip/ribs accumulating energy; left arm sighting forward!
    p.set_hand_ik("r", (-0.34 + vib, 0.06, 1.06 + breath * 0.012), pole=(-0.50, 0.36, 1.12), rot_deg=(15.0, 20.0, 30.0), curl=0.88)
    p.set_hand_ik("l", (0.16, -0.44, 1.24 + breath * 0.010), pole=(0.42, -0.02, 1.15), rot_deg=(8.0, -15.0, -45.0), curl=0.15)
    p.set_face_preset("anger", 0.45)
    p.set_face_preset("focus", 0.55, additive=True)


def pose_uplink_hold(p: RigPoser, phase: float = 0.0) -> None:
    """Planted recall/uplink holographic console pose (feet 100% locked at Z=0)."""
    sway = math.sin(phase * 2.0 * math.pi)
    tap = math.sin(phase * 6.0 * math.pi)
    p.reset()
    p.move_world_delta("ctrl_pelvis", sway * 0.012, 0.01, -0.025)
    p.rot_world_deg("ctrl_pelvis", 2.0, 0.0, -6.0)
    p.set_spine(8.0, 0.0, 6.0)
    p.set_neck_head(16.0, 0.0, 4.0)  # Looking intently down at holographic wrist console!
    p.set_foot_ik("l", (0.14, -0.04, 0.0), yaw_deg=8.0, knee_pole=(0.18, -0.54, 0.49))
    p.set_foot_ik("r", (-0.14, 0.04, 0.0), yaw_deg=-10.0, knee_pole=(-0.18, -0.48, 0.49))
    # Right wrist emitter projecting holographic panel in front of chest; left fingers actively calibrating!
    p.set_hand_ik("r", (-0.10, -0.34, 1.24 + sway * 0.008), pole=(-0.40, 0.06, 1.12), rot_deg=(18.0, 35.0, 65.0), curl=0.18)
    p.set_hand_ik("l", (0.06 + tap * 0.018, -0.36, 1.29 + abs(tap) * 0.012), pole=(0.38, 0.04, 1.16), rot_deg=(10.0, -20.0, -52.0), curl=0.35)
    p.set_look_at(-0.04, -0.42, 1.28, eye_w=0.95, head_w=0.20)
    p.set_face_preset("focus", 0.75)


def pose_stun_hold(p: RigPoser, phase: float = 0.0) -> None:
    """Disoriented swaying stun pose (alive and breathing, feet planted)."""
    s1 = math.sin(phase * 2.0 * math.pi)
    c1 = math.cos(phase * 2.0 * math.pi)
    p.reset()
    p.move_world_delta("ctrl_pelvis", s1 * 0.055, 0.02 + c1 * 0.025, -0.105)
    p.rot_world_deg("ctrl_pelvis", 6.0, s1 * 7.0, s1 * 8.0)
    p.set_spine(20.0 + c1 * 4.0, s1 * 10.0, -s1 * 12.0)
    p.set_neck_head(18.0 + s1 * 8.0, -s1 * 12.0, c1 * 14.0)
    p.set_foot_ik("l", (0.17, -0.06, 0.0), yaw_deg=12.0, knee_pole=(0.22, -0.54, 0.46))
    p.set_foot_ik("r", (-0.18, 0.08, 0.0), yaw_deg=-16.0, knee_pole=(-0.22, -0.46, 0.46))
    p.set_hand_ik("l", (0.28 + s1 * 0.04, -0.22, 1.18 + c1 * 0.03), pole=(0.48, 0.14, 1.10), curl=0.35)
    p.set_hand_ik("r", (-0.18 + s1 * 0.03, -0.24, 1.38 + c1 * 0.02), pole=(-0.44, 0.12, 1.18), curl=0.45)
    p.set_face_preset("pain", 0.55)
    p.set_shape("eye_blink_l", 0.55 + 0.15 * s1)
    p.set_shape("eye_blink_r", 0.45 - 0.15 * s1)


def pose_sleep_hold(p: RigPoser, phase: float = 0.0) -> None:
    """Stable curled sleeping posture on knees/heels with deep calm breathing."""
    br = math.sin(phase * 2.0 * math.pi)
    p.reset()
    p.move_world_delta("ctrl_pelvis", 0.0, 0.12, -0.54 + br * 0.008)
    p.rot_world_deg("ctrl_pelvis", 28.0, 0.0, 0.0)
    p.set_spine(32.0 - br * 3.5, 4.0, 0.0)
    p.set_neck_head(26.0 - br * 2.0, 12.0, 8.0)
    p.set_foot_ik("l", (0.15, 0.24, 0.02), yaw_deg=10.0, foot_roll_deg=65.0, knee_pole=(0.18, -0.30, 0.14))
    p.set_foot_ik("r", (-0.15, 0.24, 0.02), yaw_deg=-10.0, foot_roll_deg=65.0, knee_pole=(-0.18, -0.30, 0.14))
    p.set_hand_ik("l", (0.24, -0.18, 0.34), pole=(0.40, 0.08, 0.56), curl=0.45)
    p.set_hand_ik("r", (-0.24, -0.18, 0.34), pole=(-0.40, 0.08, 0.56), curl=0.45)
    p.set_shape("eye_blink_l", 1.0)
    p.set_shape("eye_blink_r", 1.0)
    p.set_shape("mouth_close", 0.35)


def pose_prone_front(p: RigPoser, phase: float = 0.0, dead: bool = False) -> None:
    """Face-down floor pose (Z >= 0.04, zero ground clipping!). Shared by knockdown_front / prone_front / getup_front / death_front / dead_front."""
    br = 0.0 if dead else math.sin(phase * 2.0 * math.pi)
    p.reset()
    # Pelvis horizontal face-down ~13 cm above floor!
    p.move_world_delta("ctrl_pelvis", 0.0, -0.05, -0.82 + br * 0.009)
    p.rot_world_deg("ctrl_pelvis", 86.0, 0.0, 0.0)
    p.set_spine(-6.0 + br * 2.0, 2.0, -4.0 if dead else 0.0)
    p.set_neck_head(-18.0 if not dead else -10.0, 12.0, -52.0 if dead else -35.0)
    # Legs stretched behind (+Y), toes resting on floor!
    p.set_foot_ik("l", (0.16, 0.84, 0.03), yaw_deg=12.0, pitch_deg=78.0, knee_pole=(0.18, 0.42, 0.14))
    p.set_foot_ik("r", (-0.18, 0.80, 0.03), yaw_deg=-18.0, pitch_deg=74.0, knee_pole=(-0.22, 0.38, 0.16))
    if dead:
        # Splayed limp arms resting flat on ground
        p.set_hand_ik("l", (0.48, -0.68, 0.04), pole=(0.44, -0.35, 0.12), curl=0.30)
        p.set_hand_ik("r", (-0.42, -0.82, 0.05), pole=(-0.44, -0.45, 0.12), curl=0.25)
        p.set_shape("eye_blink_l", 0.95); p.set_shape("eye_blink_r", 0.95)
        p.set_shape("jaw_open", 0.14)
    else:
        # Alive prone: elbows tucked slightly ready to push up!
        p.set_hand_ik("l", (0.28, -0.62, 0.05), pole=(0.46, -0.32, 0.16), curl=0.20)
        p.set_hand_ik("r", (-0.28, -0.60, 0.05), pole=(-0.46, -0.32, 0.16), curl=0.25)
        p.set_face_preset("pain", 0.50)


def pose_prone_back(p: RigPoser, phase: float = 0.0, dead: bool = False) -> None:
    """Face-up supine floor pose (asymmetric, realistic ground contacts). Shared by knockdown_back / prone_back / getup_back / death_back / dead_back."""
    br = 0.0 if dead else math.sin(phase * 2.0 * math.pi)
    p.reset()
    # Pelvis horizontal face-up ~12 cm above floor!
    p.move_world_delta("ctrl_pelvis", 0.0, 0.06, -0.83 + br * 0.008)
    p.rot_world_deg("ctrl_pelvis", -86.0, 4.0 if dead else 0.0, 0.0)
    p.set_spine(4.0 - br * 2.0, -3.0 if dead else 0.0, 6.0 if dead else 0.0)
    p.set_neck_head(12.0 if not dead else 6.0, -10.0, 38.0 if dead else 15.0)
    # Asymmetric supine legs: left leg slightly bent knee, right leg extended forward (-Y)!
    p.set_foot_ik("l", (0.19, -0.68, 0.02), yaw_deg=18.0, pitch_deg=-52.0, knee_pole=(0.24, -0.36, 0.36))
    p.set_foot_ik("r", (-0.18, -0.86, 0.04), yaw_deg=-22.0, pitch_deg=-76.0, knee_pole=(-0.22, -0.44, 0.18))
    if dead:
        p.set_hand_ik("l", (0.46, 0.36, 0.04), pole=(0.44, 0.44, 0.10), curl=0.28)
        p.set_hand_ik("r", (-0.52, 0.62, 0.05), pole=(-0.44, 0.46, 0.12), curl=0.32)
        p.set_shape("eye_blink_l", 0.90); p.set_shape("eye_blink_r", 0.95)
        p.set_shape("jaw_open", 0.18)
    else:
        p.set_hand_ik("l", (0.34, 0.34, 0.06), pole=(0.44, 0.46, 0.14), curl=0.35)
        p.set_hand_ik("r", (-0.34, 0.32, 0.06), pole=(-0.44, 0.46, 0.14), curl=0.35)
        p.set_face_preset("pain", 0.55)


def blend_poses(p: RigPoser, pose_a_fn, pose_b_fn, alpha: float) -> None:
    """Smoothly blend any two control-rig pose functions by alpha in [0, 1] (zero discontinuity!)."""
    alpha = clamp(alpha, 0.0, 1.0)
    if alpha <= 1e-5:
        pose_a_fn(p); return
    if alpha >= 1.0 - 1e-5:
        pose_b_fn(p); return

    # Capture A
    pose_a_fn(p)
    a_loc = {bn: p.pb[bn].location.copy() for bn in p.ctrl_bones}
    a_rot = {bn: p.pb[bn].rotation_euler.to_quaternion() for bn in p.ctrl_bones}
    a_prp = {pn: float(p.pb["ctrl_pelvis"][pn]) for pn in p.switch_props}
    kbs = p.lod0.data.shape_keys.key_blocks
    a_sk = {kb.name: kb.value for kb in kbs if kb.name != "Basis" and not kb.name.startswith("corr_")}

    # Capture B
    pose_b_fn(p)
    b_loc = {bn: p.pb[bn].location.copy() for bn in p.ctrl_bones}
    b_rot = {bn: p.pb[bn].rotation_euler.to_quaternion() for bn in p.ctrl_bones}
    b_prp = {pn: float(p.pb["ctrl_pelvis"][pn]) for pn in p.switch_props}
    b_sk = {kb.name: kb.value for kb in kbs if kb.name != "Basis" and not kb.name.startswith("corr_")}

    # Interpolate cleanly
    for bn in p.ctrl_bones:
        p.pb[bn].location = a_loc[bn].lerp(b_loc[bn], alpha)
        p.pb[bn].rotation_euler = a_rot[bn].slerp(b_rot[bn], alpha).to_euler("XYZ")
    for pn in p.switch_props:
        # Discrete attachment switches snap cleanly at 0.5 unless identical
        if "attach" in pn:
            p.prop(pn, a_prp[pn] if alpha < 0.5 else b_prp[pn])
        else:
            p.prop(pn, lerp(a_prp[pn], b_prp[pn], alpha))
    for kn in a_sk:
        kbs[kn].value = lerp(a_sk[kn], b_sk[kn], alpha)


# =============================================================================
# Individual Evaluators for ALL 96 Named Entries!
# =============================================================================

def make_clip_evaluator(spec: dict, dialogue_data: dict):
    cid = spec["id"]

    # --- 1. IDLES (3) ---
    if cid == "idle_relaxed":
        def ev(p: RigPoser, f: int, n: int):
            ph = (f % n) / n
            br = math.sin(ph * 2.0 * math.pi)
            sh = math.sin(ph * 2.0 * math.pi + 0.6)
            p.set_relaxed_stance(breath=br, weight_shift=sh)
            p.set_look_at(0.18 * math.sin(ph * 2.0 * math.pi), -1.4, 1.66 + 0.04 * br, eye_w=0.85, head_w=0.22)
            # Natural blink near phase 0.65
            blk = bell(ph, 0.65, 0.06)
            p.set_shape("eye_blink_l", blk); p.set_shape("eye_blink_r", blk)
            p.set_shape("mouth_smile_l", 0.14); p.set_shape("mouth_smile_r", 0.14)
        return ev

    if cid == "idle_combat":
        def ev(p: RigPoser, f: int, n: int):
            ph = (f % n) / n
            br = math.sin(ph * 2.0 * math.pi)
            p.set_combat_ready_stance(breath=br, blade=0.0)
            p.set_look_at(0.10 * math.sin(ph * 2.0 * math.pi), -1.6, 1.64, eye_w=0.90, head_w=0.15)
            blk = bell(ph, 0.72, 0.05)
            p.set_shape("eye_blink_l", blk); p.set_shape("eye_blink_r", blk)
        return ev

    if cid == "idle_wounded":
        def ev(p: RigPoser, f: int, n: int):
            ph = (f % n) / n
            br = math.sin(ph * 2.0 * math.pi)
            p.reset()
            p.move_world_delta("ctrl_pelvis", -0.045, 0.02, -0.095 + br * 0.014)
            p.rot_world_deg("ctrl_pelvis", 8.0, 9.0, -14.0)
            p.set_spine(18.0 - br * 4.5, 11.0, 12.0)
            p.set_neck_head(-12.0 + br * 2.0, -9.0, 4.0)
            # Favoring right leg slightly while staying grounded & alert
            p.set_foot_ik("l", (0.16, -0.10, 0.0), yaw_deg=14.0, knee_pole=(0.22, -0.54, 0.45))
            p.set_foot_ik("r", (-0.14, 0.09, 0.0), yaw_deg=-10.0, foot_roll_deg=10.0, knee_pole=(-0.18, -0.46, 0.45))
            # Left hand clutching injured right ribs; right cyber arm low but alert!
            p.set_hand_ik("l", (-0.06, -0.18, 1.13 + br * 0.012), pole=(0.32, 0.08, 1.06), rot_deg=(10.0, -35.0, -70.0), curl=0.55)
            p.set_hand_ik("r", (-0.28, -0.22, 1.04 + br * 0.010), pole=(-0.44, 0.16, 1.06), rot_deg=(12.0, 10.0, 42.0), curl=0.40)
            p.set_face_preset("pain", 0.62 + 0.12 * abs(br))
            p.set_look_at(0.0, -1.5, 1.56, eye_w=0.90, head_w=0.18)
        return ev

    # --- 2. 8-DIR WALKS (8), 8-DIR RUNS (8), FORWARD SPRINT (1) ---
    if cid.startswith("walk_") or cid.startswith("run_") or cid == "sprint_f":
        mode = "sprint" if cid == "sprint_f" else ("run" if cid.startswith("run_") else "walk")
        dir_deg = spec["dir_deg"]
        def ev(p: RigPoser, f: int, n: int):
            ph = (f % n) / n
            eval_directional_gait(p, dir_deg, mode, ph)
        return ev

    # --- 3. LOCOMOTION TRANSITIONS (6) ---
    if cid == "start_f":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            blend_poses(p, lambda q: q.set_combat_ready_stance(), lambda q: eval_directional_gait(q, 0.0, "run", t * 0.55), smoothstep(t))
            # Add authentic forward acceleration lean impulse!
            lean = bell(t, 0.45, 0.45) * 10.0
            p.rot_world_deg("ctrl_spine_02", lean, 0.0, 0.0)
        return ev

    if cid == "stop_f":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Brake hard on right heel then settle cleanly into combat ready stance!
            def brake_pose(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.06, -0.14)
                q.set_spine(-12.0, 0.0, 8.0)
                q.set_foot_ik("r", (-0.16, -0.28, 0.0), yaw_deg=-20.0, foot_roll_deg=-22.0, knee_pole=(-0.22, -0.68, 0.44))
                q.set_foot_ik("l", (0.16, 0.16, 0.0), yaw_deg=12.0, knee_pole=(0.20, -0.34, 0.44))
            if t < 0.45:
                blend_poses(p, lambda q: eval_directional_gait(q, 0.0, "run", 0.1 + t * 0.4), brake_pose, smoothstep(t / 0.45))
            else:
                blend_poses(p, brake_pose, lambda q: q.set_combat_ready_stance(), smoothstep((t - 0.45) / 0.55))
        return ev

    if cid in ("turn_l90", "turn_r90"):
        sgn = 1.0 if cid == "turn_l90" else -1.0
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Step-turn 90 degrees cleanly in-place with authentic foot lift & settle!
            yaw_body = lerp(0.0, 90.0 * sgn, smootherstep(t))
            # Keep final frame returning cleanly or holding turned? Standard in-place turn rotates body 90 deg from start!
            # Better: start at -90 deg offset and turn cleanly TO 0 deg (standard UE root-yaw-offset turn-in-place!),
            # OR turn 0 -> 90 deg smoothly with foot steps! Let's turn -90 -> 0? Wait: visually in an animation viewer,
            # starting facing front (0) -> turning 90 deg left/right reads unmistakably as turn_l90 / turn_r90!
            p.set_combat_ready_stance()
            r_rad = math.radians(yaw_body)
            c, s = math.cos(r_rad), math.sin(r_rad)
            def rot2(x, y): return (x * c - y * s, x * s + y * c)
            dip = -0.05 * math.sin(t * math.pi)
            p.move_world_delta("ctrl_pelvis", 0.0, 0.0, -0.045 + dip)
            p.rot_world_deg("ctrl_pelvis", 4.0, 0.0, yaw_body - 10.0)
            p.set_spine(6.0, 0.0, 10.0 + 18.0 * sgn * math.sin(t * math.pi))
            p.set_neck_head(-4.0, 0.0, 22.0 * sgn * math.sin(t * math.pi))
            # Lead foot steps first (t in 0.1..0.55), trail foot follows (t in 0.45..0.90)
            u1 = smoothstep((t - 0.08) / 0.48)
            u2 = smoothstep((t - 0.44) / 0.48)
            y_l = lerp(0.0, 90.0 * sgn, u1 if sgn > 0 else u2)
            y_r = lerp(0.0, 90.0 * sgn, u2 if sgn > 0 else u1)
            z_l = 0.09 * math.sin((u1 if sgn > 0 else u2) * math.pi)
            z_r = 0.09 * math.sin((u2 if sgn > 0 else u1) * math.pi)
            lx, ly = (0.145 * math.cos(math.radians(y_l)) + 0.105 * math.sin(math.radians(y_l)),
                      0.145 * math.sin(math.radians(y_l)) - 0.105 * math.cos(math.radians(y_l)))
            rx, ry = (-0.155 * math.cos(math.radians(y_r)) - 0.115 * math.sin(math.radians(y_r)),
                      -0.155 * math.sin(math.radians(y_r)) + 0.115 * math.cos(math.radians(y_r)))
            p.set_foot_ik("l", (lx, ly, z_l), yaw_deg=y_l + 10.0, knee_pole=(*rot2(0.20, -0.56), 0.48))
            p.set_foot_ik("r", (rx, ry, z_r), yaw_deg=y_r - 18.0, knee_pole=(*rot2(-0.22, -0.42), 0.48))
            p.set_hand_ik("l", (*rot2(0.26, -0.26), 1.18 + dip), pole=(*rot2(0.44, 0.18), 1.18), rot_deg=(12.0, -25.0, yaw_body - 35.0), curl=0.22)
            p.set_hand_ik("r", (*rot2(-0.24, -0.34), 1.24 + dip), pole=(*rot2(-0.44, 0.14), 1.16), rot_deg=(8.0, 15.0, yaw_body + 58.0), curl=0.35)
        return ev

    if cid in ("pivot_l180", "pivot_r180"):
        sgn = 1.0 if cid == "pivot_l180" else -1.0
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Dynamic moving 180-degree plant-and-whip direction reversal!
            yaw = lerp(0.0, 180.0 * sgn, smootherstep(t))
            rad = math.radians(yaw)
            c, s = math.cos(rad), math.sin(rad)
            def rot2(x, y): return (x * c - y * s, x * s + y * c)
            crouch = -0.15 * math.sin(t * math.pi)
            p.reset()
            p.move_world_delta("ctrl_pelvis", 0.0, 0.0, -0.06 + crouch)
            p.rot_world_deg("ctrl_pelvis", 14.0, -14.0 * sgn * math.sin(t * math.pi), yaw)
            p.set_spine(12.0, -10.0 * sgn * math.sin(t * math.pi), 24.0 * sgn * math.sin(t * math.pi))
            p.set_neck_head(-14.0, 0.0, 28.0 * sgn * math.sin(t * math.pi))
            u1 = smoothstep(t / 0.55)
            u2 = smoothstep((t - 0.35) / 0.60)
            p.set_foot_ik("l", (*rot2(0.16, -0.16 * math.cos(t * math.pi)), 0.12 * math.sin(u1 * math.pi)), yaw_deg=yaw + 10.0, knee_pole=(*rot2(0.22, -0.58), 0.44))
            p.set_foot_ik("r", (*rot2(-0.16, 0.16 * math.cos(t * math.pi)), 0.12 * math.sin(u2 * math.pi)), yaw_deg=yaw - 14.0, knee_pole=(*rot2(-0.22, -0.45), 0.44))
            p.set_hand_ik("l", (*rot2(0.32, -0.26), 1.12 + crouch), pole=(*rot2(0.48, 0.18), 1.12), rot_deg=(14.0, -20.0, yaw - 30.0), curl=0.45)
            p.set_hand_ik("r", (*rot2(-0.30, -0.32), 1.18 + crouch), pole=(*rot2(-0.48, 0.14), 1.12), rot_deg=(10.0, 15.0, yaw + 55.0), curl=0.45)
            p.set_face_preset("focus", 0.85)
        return ev

    # --- 4. JUMP / AIR / FALL / LAND (5) ---
    def pose_air_apex(q: RigPoser, ph: float = 0.0):
        sw = math.sin(ph * 2.0 * math.pi)
        q.reset()
        q.move_world_delta("ctrl_pelvis", 0.0, 0.0, 0.16 + sw * 0.025)
        q.rot_world_deg("ctrl_pelvis", 8.0, 0.0, -10.0)
        q.set_spine(10.0, 0.0, 10.0)
        q.set_neck_head(-12.0, 0.0, 0.0)
        # Athletic tucked airborne posture (left knee higher than right!)
        q.set_foot_ik("l", (0.16, -0.16, 0.42 + sw * 0.03), yaw_deg=10.0, pitch_deg=26.0, knee_pole=(0.22, -0.68, 0.78))
        q.set_foot_ik("r", (-0.17, 0.14, 0.24 - sw * 0.03), yaw_deg=-14.0, pitch_deg=34.0, knee_pole=(-0.22, -0.44, 0.58))
        q.set_hand_ik("l", (0.36, -0.28, 1.48 + sw * 0.03), pole=(0.56, 0.16, 1.32), rot_deg=(-12.0, -20.0, -25.0), curl=0.35)
        q.set_hand_ik("r", (-0.34, -0.34, 1.44 - sw * 0.03), pole=(-0.56, 0.12, 1.28), rot_deg=(-8.0, 15.0, 48.0), curl=0.40)
        q.set_face_preset("focus", 0.80)

    def pose_long_fall(q: RigPoser, ph: float = 0.0):
        fl = math.sin(ph * 2.0 * math.pi)
        q.reset()
        q.move_world_delta("ctrl_pelvis", 0.0, 0.04, 0.08 + fl * 0.02)
        q.rot_world_deg("ctrl_pelvis", -12.0, fl * 5.0, 0.0)
        q.set_spine(-10.0, -fl * 6.0, fl * 8.0)
        q.set_neck_head(22.0, 0.0, 0.0)  # Looking down toward ground!
        # Distinct long-fall windmill balance posture (arms raised wide & high, legs bicycling/extended!)
        q.set_foot_ik("l", (0.20, -0.14 + fl * 0.08, 0.18 + fl * 0.05), yaw_deg=12.0, pitch_deg=32.0, knee_pole=(0.28, -0.58, 0.56))
        q.set_foot_ik("r", (-0.22, 0.16 - fl * 0.08, 0.26 - fl * 0.05), yaw_deg=-16.0, pitch_deg=36.0, knee_pole=(-0.28, -0.42, 0.62))
        q.set_hand_ik("l", (0.48, -0.14 + fl * 0.08, 1.72 - fl * 0.06), pole=(0.58, 0.22, 1.48), curl=0.10)
        q.set_hand_ik("r", (-0.48, -0.14 - fl * 0.08, 1.70 + fl * 0.06), pole=(-0.58, 0.22, 1.46), curl=0.10)
        q.set_face_preset("surprise", 0.55)

    if cid == "jump_start":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def crouch(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.05, -0.26)
                q.set_spine(24.0, 0.0, 6.0)
                q.set_hand_ik("l", (0.30, 0.10, 0.88), pole=(0.46, 0.34, 1.05), curl=0.55)
                q.set_hand_ik("r", (-0.30, 0.08, 0.90), pole=(-0.46, 0.34, 1.05), curl=0.55)
            if t < 0.38:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), crouch, smoothstep(t / 0.38))
            else:
                blend_poses(p, crouch, lambda q: pose_air_apex(q, 0.0), smoothstep((t - 0.38) / 0.62))
        return ev

    if cid == "jump_air":
        return lambda p, f, n: pose_air_apex(p, (f % n) / n)

    if cid == "jump_land":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def compress(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.04, -0.22)
                q.set_spine(18.0, 0.0, 8.0)
                q.set_hand_ik("l", (0.32, -0.24, 0.96), pole=(0.48, 0.20, 1.02), curl=0.35)
                q.set_hand_ik("r", (-0.30, -0.30, 1.00), pole=(-0.48, 0.18, 1.02), curl=0.35)
            if t < 0.30:
                blend_poses(p, lambda q: pose_air_apex(q, 0.0), compress, smoothstep(t / 0.30))
            else:
                blend_poses(p, compress, lambda q: q.set_combat_ready_stance(), smoothstep((t - 0.30) / 0.70))
        return ev

    if cid == "fall":
        return lambda p, f, n: pose_long_fall(p, (f % n) / n)

    if cid == "land_heavy":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def deep_impact(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.06, -0.46)
                q.rot_world_deg("ctrl_pelvis", 18.0, 0.0, -14.0)
                q.set_spine(34.0, 0.0, 14.0)
                q.set_neck_head(-18.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.20, -0.22, 0.0), yaw_deg=14.0, knee_pole=(0.28, -0.66, 0.42))
                q.set_foot_ik("r", (-0.22, 0.24, 0.0), yaw_deg=-20.0, foot_roll_deg=38.0, knee_pole=(-0.28, -0.26, 0.28))
                # Left palm slaps ground for 3-point heavy absorption!
                q.set_hand_ik("l", (0.14, -0.42, 0.05), pole=(0.44, -0.10, 0.44), rot_deg=(75.0, 0.0, 0.0), curl=0.08)
                q.set_hand_ik("r", (-0.38, 0.06, 0.76), pole=(-0.54, 0.34, 0.88), curl=0.75)
                q.set_face_preset("pain", 0.65)
            if t < 0.22:
                blend_poses(p, lambda q: pose_long_fall(q, 0.0), deep_impact, smoothstep(t / 0.22))
            elif t < 0.42:
                deep_impact(p)
            else:
                blend_poses(p, deep_impact, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.42) / 0.58))
        return ev

    # --- 5. ROOT-MOTION DASHES (2.00 m nominal horizontal ctrl_root translation!) (4) ---
    if cid.startswith("dash_"):
        dx, dy, _ = spec["dash_vec"]  # (0,-2,0) F, (0,2,0) B, (2,0,0) L, (-2,0,0) R
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            u_move = ease_out_pow(t, 2.2)
            mid_aero = bell(t, 0.42, 0.42)
            p.set_combat_ready_stance()
            # TRUE ROOT MOTION: ctrl_root moves 2.00 m horizontally!
            p.move_world_delta("ctrl_root", dx * u_move, dy * u_move, 0.0)
            # Aerodynamic crouch & lean into dash vector (keeps legs athletic & clear of floor, never kneeling!)
            lean_p = 24.0 * mid_aero if dy < 0 else (-18.0 * mid_aero if dy > 0 else 12.0 * mid_aero)
            lean_r = -18.0 * mid_aero if dx > 0 else (18.0 * mid_aero if dx < 0 else 0.0)
            p.move_world_delta("ctrl_pelvis", 0.0, 0.0, -0.045 - 0.11 * mid_aero)
            p.set_spine(6.0 + lean_p, lean_r, 10.0)
            p.set_neck_head(-lean_p * 0.75, -lean_r * 0.6, 0.0)
            # Athletic low glide stride: front knee high, back leg trailing cleanly off ground!
            lift = 0.24 * math.sin(clamp((t - 0.08) / 0.78, 0.0, 1.0) * math.pi)
            trail_x = -dx * 0.14 * mid_aero
            trail_y = -dy * 0.14 * mid_aero
            p.set_foot_ik("l", (0.16 + trail_x * 0.4, -0.18 + trail_y * 0.4, lift * 1.05), yaw_deg=10.0, knee_pole=(0.24, -0.68, 0.62))
            p.set_foot_ik("r", (-0.16 + trail_x * 1.1, 0.22 + trail_y * 1.1, lift * 0.75), yaw_deg=-16.0, knee_pole=(-0.24, -0.34, 0.56))
            p.set_hand_ik("l", (0.32 + trail_x * 0.4, -0.18 + trail_y * 0.4, 1.12 - 0.08 * mid_aero), pole=(0.50, 0.24, 1.12), curl=0.65)
            p.set_hand_ik("r", (-0.30 + trail_x * 0.4, -0.26 + trail_y * 0.4, 1.16 - 0.08 * mid_aero), pole=(-0.50, 0.22, 1.12), curl=0.65)
            p.set_face_preset("focus", 0.95)
        return ev

    # --- 6. BLINK OUT / BLINK IN (in_place; teleport is an event, NOT baked travel!) (2) ---
    if cid == "blink_out":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def coil(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.04, -0.24)
                q.rot_world_deg("ctrl_pelvis", 14.0, 0.0, -24.0)
                q.set_spine(24.0, 0.0, -14.0)
                q.set_neck_head(-18.0, 0.0, 32.0)
                q.set_foot_ik("l", (0.16, -0.18, 0.0), yaw_deg=14.0, foot_roll_deg=35.0, knee_pole=(0.22, -0.64, 0.44))
                q.set_foot_ik("r", (-0.16, 0.16, 0.0), yaw_deg=-20.0, foot_roll_deg=42.0, knee_pole=(-0.22, -0.34, 0.42))
                q.set_hand_ik("l", (0.04, -0.28, 1.04), pole=(0.38, 0.10, 1.02), curl=0.80)
                q.set_hand_ik("r", (-0.06, -0.32, 1.08), pole=(-0.38, 0.08, 1.02), curl=0.80)
                q.set_face_preset("focus", 1.0)
            blend_poses(p, lambda q: q.set_combat_ready_stance(), coil, smootherstep(t))
        return ev

    if cid == "blink_in":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def arrive(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, -0.04, -0.20)
                q.rot_world_deg("ctrl_pelvis", 10.0, 0.0, 12.0)
                q.set_spine(18.0, 0.0, -12.0)
                q.set_neck_head(-16.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.20, -0.22, 0.0), yaw_deg=12.0, knee_pole=(0.26, -0.66, 0.44))
                q.set_foot_ik("r", (-0.20, 0.20, 0.0), yaw_deg=-22.0, knee_pole=(-0.26, -0.32, 0.44))
                q.set_hand_ik("l", (0.38, -0.26, 1.08), pole=(0.52, 0.18, 1.06), curl=0.25)
                q.set_hand_ik("r", (-0.34, -0.36, 1.12), pole=(-0.52, 0.14, 1.08), curl=0.35)
                q.set_face_preset("focus", 0.90)
            blend_poses(p, arrive, lambda q: q.set_combat_ready_stance(), smootherstep(t))
        return ev

    # --- 7. MELEE COMBO 1 / 2 / 3 (Retractable Forearm Blade Extended!) (3) ---
    if cid == "melee_1":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Diagonal high-right to low-left forearm-blade slash!
            def windup(q: RigPoser):
                q.set_combat_ready_stance(blade=1.0)
                q.move_world_delta("ctrl_pelvis", -0.04, 0.06, -0.09)
                q.rot_world_deg("ctrl_pelvis", 6.0, 0.0, -34.0)
                q.set_spine(4.0, -6.0, -28.0)
                q.set_neck_head(-4.0, 4.0, 56.0)
                q.set_hand_ik("r", (-0.44, -0.04, 1.54), pole=(-0.54, 0.30, 1.32), rot_deg=(-20.0, 25.0, -15.0), curl=0.85)
                q.set_hand_ik("l", (0.22, -0.34, 1.24), pole=(0.44, 0.08, 1.16), curl=0.55)
                q.set_face_preset("anger", 0.65)
            def follow(q: RigPoser):
                q.set_combat_ready_stance(blade=1.0)
                q.move_world_delta("ctrl_pelvis", 0.05, -0.10, -0.14)
                q.rot_world_deg("ctrl_pelvis", 12.0, 0.0, 32.0)
                q.set_spine(18.0, 8.0, 34.0)
                q.set_neck_head(-14.0, -6.0, -56.0)
                q.set_foot_ik("r", (-0.12, -0.26, 0.0), yaw_deg=-10.0, knee_pole=(-0.16, -0.66, 0.44))
                q.set_hand_ik("r", (0.34, -0.52, 0.94), pole=(-0.10, -0.28, 1.12), rot_deg=(28.0, -30.0, 128.0), curl=0.90)
                q.set_hand_ik("l", (0.38, 0.14, 1.14), pole=(0.52, 0.40, 1.16), curl=0.65)
                q.set_face_preset("anger", 0.85)
            if t < 0.28:
                blend_poses(p, lambda q: q.set_combat_ready_stance(blade=smoothstep(t / 0.28)), windup, smoothstep(t / 0.28))
            elif t < 0.56:
                blend_poses(p, windup, follow, ease_out_pow((t - 0.28) / 0.28, 2.6))
            else:
                blend_poses(p, follow, lambda q: q.set_combat_ready_stance(blade=1.0 - smoothstep((t - 0.72) / 0.28)), smoothstep((t - 0.56) / 0.44))
        return ev

    if cid == "melee_2":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Reverse cross-body backhand slash (low-left to high-right, different weight shift!)
            def windup(q: RigPoser):
                q.set_combat_ready_stance(blade=1.0)
                q.move_world_delta("ctrl_pelvis", 0.06, 0.04, -0.14)
                q.rot_world_deg("ctrl_pelvis", 10.0, 0.0, 36.0)
                q.set_spine(16.0, 8.0, 32.0)
                q.set_neck_head(-10.0, -6.0, -60.0)
                q.set_hand_ik("r", (0.32, -0.36, 0.96), pole=(0.04, -0.18, 1.06), rot_deg=(24.0, -25.0, 120.0), curl=0.88)
                q.set_hand_ik("l", (0.38, 0.10, 1.14), pole=(0.52, 0.36, 1.14), curl=0.60)
                q.set_face_preset("anger", 0.75)
            def follow(q: RigPoser):
                q.set_combat_ready_stance(blade=1.0)
                q.move_world_delta("ctrl_pelvis", -0.05, -0.12, -0.08)
                q.rot_world_deg("ctrl_pelvis", 8.0, 0.0, -40.0)
                q.set_spine(6.0, -8.0, -34.0)
                q.set_neck_head(-6.0, 6.0, 64.0)
                q.set_foot_ik("l", (0.14, -0.28, 0.0), yaw_deg=14.0, knee_pole=(0.18, -0.68, 0.45))
                q.set_hand_ik("r", (-0.54, -0.44, 1.50), pole=(-0.56, 0.06, 1.24), rot_deg=(-25.0, 35.0, 10.0), curl=0.90)
                q.set_hand_ik("l", (0.28, -0.30, 1.20), pole=(0.48, 0.12, 1.14), curl=0.60)
                q.set_face_preset("anger", 0.90)
            if t < 0.30:
                blend_poses(p, lambda q: q.set_combat_ready_stance(blade=1.0), windup, smoothstep(t / 0.30))
            elif t < 0.58:
                blend_poses(p, windup, follow, ease_out_pow((t - 0.30) / 0.28, 2.5))
            else:
                blend_poses(p, follow, lambda q: q.set_combat_ready_stance(blade=1.0 - smoothstep((t - 0.75) / 0.25)), smoothstep((t - 0.58) / 0.42))
        return ev

    if cid == "melee_3":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Committed heavy lunge overhead-to-ground cleaving finisher!
            def windup(q: RigPoser):
                q.set_combat_ready_stance(blade=1.0)
                q.move_world_delta("ctrl_pelvis", -0.02, 0.10, 0.02)
                q.rot_world_deg("ctrl_pelvis", -8.0, 0.0, -24.0)
                q.set_spine(-18.0, -6.0, -22.0)
                q.set_neck_head(10.0, 0.0, 38.0)
                q.set_hand_ik("r", (-0.20, -0.04, 1.88), pole=(-0.44, -0.06, 1.58), rot_deg=(-55.0, 15.0, 45.0), curl=0.92)
                q.set_hand_ik("l", (0.24, -0.38, 1.38), pole=(0.48, 0.02, 1.22), curl=0.65)
                q.set_face_preset("anger", 0.90)
            def cleave(q: RigPoser):
                q.set_combat_ready_stance(blade=1.0)
                q.move_world_delta("ctrl_pelvis", 0.04, -0.18, -0.26)
                q.rot_world_deg("ctrl_pelvis", 22.0, 0.0, 28.0)
                q.set_spine(32.0, 6.0, 28.0)
                q.set_neck_head(-24.0, 0.0, -48.0)
                q.set_foot_ik("r", (-0.16, -0.36, 0.0), yaw_deg=-12.0, knee_pole=(-0.20, -0.74, 0.40))
                q.set_foot_ik("l", (0.18, 0.24, 0.0), yaw_deg=18.0, foot_roll_deg=32.0, knee_pole=(0.24, -0.24, 0.42))
                q.set_hand_ik("r", (0.12, -0.62, 0.56), pole=(-0.22, -0.36, 0.92), rot_deg=(48.0, -15.0, 95.0), curl=0.95)
                q.set_hand_ik("l", (0.42, 0.16, 1.12), pole=(0.56, 0.42, 1.16), curl=0.70)
                q.set_face_preset("anger", 1.0)
                q.set_shape("jaw_open", 0.28)
            if t < 0.34:
                blend_poses(p, lambda q: q.set_combat_ready_stance(blade=1.0), windup, smoothstep(t / 0.34))
            elif t < 0.58:
                blend_poses(p, windup, cleave, ease_out_pow((t - 0.34) / 0.24, 2.8))
            elif t < 0.72:
                cleave(p)
            else:
                blend_poses(p, cleave, lambda q: q.set_combat_ready_stance(blade=1.0 - smoothstep((t - 0.72) / 0.28)), smootherstep((t - 0.72) / 0.28))
        return ev

    # --- 8. RANGED FIRE / BURST / RELOAD (3) ---
    if cid == "ranged_fire":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            kick = bell(t, 0.28, 0.25)
            p.set_combat_ready_stance()
            # Wrist-emitter extended forward with crisp muzzle kick & recovery (upper-body layering friendly!)
            p.set_spine(6.0 - kick * 7.0, 0.0, 10.0 - kick * 8.0)
            p.set_hand_ik("r", (-0.16, -0.56 + kick * 0.09, 1.32 + kick * 0.07), pole=(-0.44, -0.06, 1.18),
                          rot_deg=(-kick * 22.0, 12.0, 74.0), curl=0.35)
            p.set_hand_ik("l", (0.24, -0.28, 1.18), pole=(0.44, 0.16, 1.16), curl=0.28)
            p.set_face_preset("focus", 0.85)
        return ev

    if cid == "ranged_burst":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # 3 distinct crisp recoil impulses aligned strictly to frames 3, 8, 13!
            k1 = bell(f, 3.5, 2.4)
            k2 = bell(f, 8.5, 2.4)
            k3 = bell(f, 13.5, 2.8)
            kick = max(k1, k2, k3 * 1.2)
            p.set_combat_ready_stance()
            p.set_spine(6.0 - kick * 8.0, 0.0, 10.0 - kick * 7.0)
            p.set_hand_ik("r", (-0.15, -0.56 + kick * 0.095, 1.32 + kick * 0.08), pole=(-0.44, -0.06, 1.18),
                          rot_deg=(-kick * 24.0, 12.0, 74.0), curl=0.40)
            p.set_hand_ik("l", (0.14, -0.34, 1.24 + kick * 0.03), pole=(0.40, 0.04, 1.14), curl=0.40)
            p.set_face_preset("focus", 0.90)
        return ev

    if cid == "reload":
        def ev(p: RigPoser, f: int, n: int):
            # 54 frames (1.80s): physical emitter Power Cell manipulation with 100% locked hand_l contact!
            #   f0..12:  raise right emitter across chest + reach hand_l squarely onto power cell bay!
            #   f12:     grab cell (cell_attach_emitter=0, cell_attach_hand_l=1)
            #   f12..24: pull spent cell cleanly out & down to left belt pouch (swap fresh cell!)
            #   f24..34: bring fresh cell cleanly back up into right emitter bay!
            #   f34:     seat cell (cell_attach_hand_l=0, cell_attach_emitter=1)
            #   f34..44: crisp palm-slap lock on emitter housing
            #   f44..54: return smoothly to combat ready stance!
            p.set_combat_ready_stance()
            # Keep right forearm held steady in front of chest during f8..44!
            hold_w = window_blend(f, 8, 44, ramp=7.0)
            r_pos = Vector((-0.24, -0.34, 1.24)).lerp(Vector((-0.04, -0.34, 1.30)), hold_w)
            p.set_hand_ik("r", tuple(r_pos), pole=(-0.42, 0.04, 1.12), rot_deg=(12.0 * hold_w, 42.0 * hold_w, lerp(58.0, 82.0, hold_w)), curl=0.35)
            p.set_neck_head(lerp(-5.0, 18.0, hold_w), 0.0, lerp(2.0, -6.0, hold_w))
            p.set_look_at(-0.04, -0.38, 1.28, eye_w=0.95, head_w=0.25 * hold_w)

            # Update scene briefly to read EXACT live world position of right emitter cell bay!
            bpy.context.view_layer.update()
            bay_pos = p.pb["mch_cell_dock_emitter"].head.copy()
            pouch_pos = Vector((0.18, -0.14, 0.98))
            ready_l = Vector((0.26, -0.26, 1.18))
            slap_pos = bay_pos + Vector((0.02, -0.04, 0.07))

            if f < 12:
                u = smoothstep(f / 12.0)
                hl = ready_l.lerp(bay_pos, u)
                curl = lerp(0.22, 0.82, smoothstep((f - 6) / 6.0))
                p.prop("cell_attach_emitter", 1.0); p.prop("cell_attach_hand_l", 0.0)
            elif f < 24:
                u = smoothstep((f - 12) / 12.0)
                hl = bay_pos.lerp(pouch_pos, u)
                curl = 0.85
                p.prop("cell_attach_emitter", 0.0); p.prop("cell_attach_hand_l", 1.0)
            elif f < 34:
                u = smoothstep((f - 24) / 10.0)
                hl = pouch_pos.lerp(bay_pos, u)
                curl = 0.85
                p.prop("cell_attach_emitter", 0.0); p.prop("cell_attach_hand_l", 1.0)
            elif f < 44:
                # Seat cell at f34, slight lift then crisp palm tap at f42!
                tap = bell(f, 39.0, 4.0)
                hl = bay_pos + Vector((0.03 * tap, -0.02, 0.08 * tap))
                curl = lerp(0.75, 0.15, smoothstep((f - 34) / 6.0))
                p.prop("cell_attach_emitter", 1.0); p.prop("cell_attach_hand_l", 0.0)
            else:
                u = smoothstep((f - 44) / 10.0)
                hl = bay_pos.lerp(ready_l, u)
                curl = 0.22
                p.prop("cell_attach_emitter", 1.0); p.prop("cell_attach_hand_l", 0.0)

            p.set_hand_ik("l", tuple(hl), pole=(0.40, 0.06, 1.12), rot_deg=(10.0, -25.0, -55.0), curl=curl)
            p.set_face_preset("focus", 0.80)
        return ev

    # --- 9. CASTS (3) ---
    if cid == "cast_directional":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def prep(q: RigPoser):
                q.set_combat_ready_stance()
                q.set_spine(-6.0, 0.0, -16.0)
                q.set_hand_ik("r", (-0.28, -0.14, 1.30), pole=(-0.48, 0.24, 1.18), curl=0.65)
                q.set_hand_ik("l", (0.20, -0.22, 1.28), pole=(0.44, 0.18, 1.18), curl=0.45)
            def release(q: RigPoser):
                q.set_combat_ready_stance()
                q.set_spine(14.0, 0.0, 22.0)
                q.set_hand_ik("r", (-0.06, -0.66, 1.36), pole=(-0.38, -0.12, 1.22), rot_deg=(0.0, 8.0, 78.0), curl=0.05)
                q.set_hand_ik("l", (0.14, -0.58, 1.32), pole=(0.42, -0.08, 1.20), rot_deg=(0.0, -10.0, -72.0), curl=0.05)
                q.set_face_preset("anger", 0.55)
            if t < 0.32:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), prep, smoothstep(t / 0.32))
            elif t < 0.52:
                blend_poses(p, prep, release, ease_out_pow((t - 0.32) / 0.20, 2.5))
            else:
                blend_poses(p, release, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.52) / 0.48))
        return ev

    if cid == "cast_ground":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def raise_up(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.04, 0.02)
                q.set_spine(-10.0, 0.0, 4.0)
                q.set_neck_head(14.0, 0.0, 0.0)
                q.set_hand_ik("r", (-0.18, -0.34, 1.72), pole=(-0.44, 0.02, 1.44), curl=0.55)
                q.set_hand_ik("l", (0.18, -0.34, 1.70), pole=(0.44, 0.02, 1.44), curl=0.55)
            def slam(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, -0.06, -0.30)
                q.set_spine(32.0, 0.0, 12.0)
                q.set_neck_head(10.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.18, -0.26, 0.0), yaw_deg=12.0, knee_pole=(0.24, -0.68, 0.42))
                q.set_hand_ik("r", (-0.12, -0.52, 0.62), pole=(-0.40, -0.14, 0.94), rot_deg=(45.0, 0.0, 65.0), curl=0.05)
                q.set_hand_ik("l", (0.12, -0.52, 0.62), pole=(0.40, -0.14, 0.94), rot_deg=(45.0, 0.0, -65.0), curl=0.05)
                q.set_look_at(0.0, -1.2, 0.0, eye_w=0.95, head_w=0.35)
                q.set_face_preset("anger", 0.70)
            if t < 0.34:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), raise_up, smoothstep(t / 0.34))
            elif t < 0.54:
                blend_poses(p, raise_up, slam, ease_out_pow((t - 0.34) / 0.20, 2.6))
            else:
                blend_poses(p, slam, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.54) / 0.46))
        return ev

    if cid == "cast_self":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def cross_in(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.02, -0.10)
                q.set_spine(12.0, 0.0, 0.0)
                q.set_hand_ik("l", (-0.08, -0.28, 1.24), pole=(0.38, -0.02, 1.12), curl=0.75)
                q.set_hand_ik("r", (0.08, -0.32, 1.26), pole=(-0.38, -0.02, 1.12), curl=0.75)
            def burst_out(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, -0.02, 0.02)
                q.set_spine(-12.0, 0.0, 0.0)
                q.set_neck_head(-10.0, 0.0, 0.0)
                q.set_hand_ik("l", (0.58, -0.12, 1.38), pole=(0.56, 0.28, 1.22), curl=0.05)
                q.set_hand_ik("r", (-0.58, -0.12, 1.38), pole=(-0.56, 0.28, 1.22), curl=0.05)
                q.set_face_preset("focus", 0.95)
            if t < 0.35:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), cross_in, smoothstep(t / 0.35))
            elif t < 0.56:
                blend_poses(p, cross_in, burst_out, ease_out_pow((t - 0.35) / 0.21, 2.4))
            else:
                blend_poses(p, burst_out, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.56) / 0.44))
        return ev

    # --- 10. CHANNEL (4) ---
    if cid == "channel_start":
        return lambda p, f, n: blend_poses(p, lambda q: q.set_combat_ready_stance(), lambda q: pose_channel_hold(q, 0.0), smootherstep(f / max(1, n)))
    if cid == "channel_loop":
        return lambda p, f, n: pose_channel_hold(p, (f % n) / n)
    if cid == "channel_end":
        return lambda p, f, n: blend_poses(p, lambda q: pose_channel_hold(q, 0.0), lambda q: q.set_combat_ready_stance(), smootherstep(f / max(1, n)))
    if cid == "channel_interrupt":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def recoil(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.14, -0.06)
                q.set_spine(-22.0, 8.0, -18.0)
                q.set_neck_head(-18.0, -8.0, 12.0)
                q.set_hand_ik("r", (-0.52, -0.12, 1.48), pole=(-0.56, 0.26, 1.26), curl=0.08)
                q.set_hand_ik("l", (0.50, -0.18, 1.42), pole=(0.54, 0.24, 1.24), curl=0.08)
                q.set_face_preset("pain", 0.85)
            if t < 0.35:
                blend_poses(p, lambda q: pose_channel_hold(q, 0.0), recoil, ease_out_pow(t / 0.35, 2.5))
            else:
                blend_poses(p, recoil, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.35) / 0.65))
        return ev

    # --- 11. CHARGE (4) ---
    if cid == "charge_start":
        return lambda p, f, n: blend_poses(p, lambda q: q.set_combat_ready_stance(), lambda q: pose_charge_hold(q, 0.0), smootherstep(f / max(1, n)))
    if cid == "charge_hold":
        return lambda p, f, n: pose_charge_hold(p, (f % n) / n)
    if cid == "charge_release":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def blast(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.04, -0.14, -0.12)
                q.rot_world_deg("ctrl_pelvis", 10.0, 0.0, 22.0)
                q.set_spine(18.0, 0.0, 24.0)
                q.set_neck_head(-14.0, 0.0, -34.0)
                q.set_foot_ik("l", (0.16, -0.28, 0.0), yaw_deg=12.0, knee_pole=(0.20, -0.68, 0.44))
                q.set_hand_ik("r", (-0.04, -0.68, 1.34), pole=(-0.38, -0.16, 1.20), rot_deg=(-8.0, 10.0, 82.0), curl=0.05)
                q.set_hand_ik("l", (0.38, 0.12, 1.18), pole=(0.54, 0.38, 1.16), curl=0.55)
                q.set_face_preset("anger", 0.85)
                q.set_shape("jaw_open", 0.25)
            if t < 0.30:
                blend_poses(p, lambda q: pose_charge_hold(q, 0.0), blast, ease_out_pow(t / 0.30, 2.8))
            else:
                blend_poses(p, blast, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.30) / 0.70))
        return ev
    if cid == "charge_cancel":
        return lambda p, f, n: blend_poses(p, lambda q: pose_charge_hold(q, 0.0), lambda q: q.set_combat_ready_stance(), smootherstep(f / max(1, n)))

    # --- 12. DEPLOY BEACON (1) ---
    if cid == "deploy":
        def ev(p: RigPoser, f: int, n: int):
            # 42 frames (1.40s): reach to hip dock (f8) -> kneel & place beacon squarely at Z=0 (f22) -> release & stand (f42)!
            p.set_combat_ready_stance()
            # Kneel weight peaks at f22
            kneel_w = window_blend(f, 16, 26, ramp=9.0)
            p.move_world_delta("ctrl_pelvis", 0.02 * kneel_w, -0.04 * kneel_w, lerp(-0.042, -0.44, kneel_w))
            p.rot_world_deg("ctrl_pelvis", lerp(4.0, 18.0, kneel_w), 0.0, lerp(-10.0, -6.0, kneel_w))
            p.set_spine(lerp(6.0, 28.0, kneel_w), 0.0, lerp(10.0, 6.0, kneel_w))
            p.set_neck_head(lerp(-5.0, 18.0, kneel_w), 0.0, 0.0)
            p.set_foot_ik("l", (0.16, lerp(-0.105, -0.26, kneel_w), 0.0), yaw_deg=12.0, knee_pole=(0.22, -0.66, lerp(0.48, 0.42, kneel_w)))
            p.set_foot_ik("r", (-0.16, lerp(0.115, 0.28, kneel_w), 0.0), yaw_deg=-16.0, foot_roll_deg=55.0 * kneel_w, knee_pole=(-0.22, -0.20, lerp(0.48, 0.14, kneel_w)))
            p.set_hand_ik("r", (-0.26, -0.28, lerp(1.24, 0.72, kneel_w)), pole=(-0.44, 0.14, lerp(1.16, 0.84, kneel_w)), curl=0.35)
            p.set_look_at(0.10, -0.44, lerp(1.60, 0.05, kneel_w), eye_w=0.95, head_w=0.30 * kneel_w)

            bpy.context.view_layer.update()
            hip_dock = p.pb["mch_beacon_dock_hip"].head.copy()
            place_pos = Vector((0.10, -0.42, 0.08))
            ready_l = Vector((0.26, -0.26, 1.18))

            if f < 8:
                u = smoothstep(f / 8.0)
                hl = ready_l.lerp(hip_dock + Vector((0.02, -0.02, 0.02)), u)
                curl = lerp(0.22, 0.78, u)
                p.prop("beacon_attach_hip", 1.0); p.prop("beacon_attach_hand_l", 0.0)
            elif f < 22:
                u = smootherstep((f - 8) / 14.0)
                hl = hip_dock.lerp(place_pos, u)
                curl = 0.80
                p.prop("beacon_attach_hip", 0.0); p.prop("beacon_attach_hand_l", 1.0)
            else:
                # Released upright on exact ground floor (0.10, -0.42, 0.000)!
                u = smoothstep((f - 22) / 18.0)
                hl = place_pos.lerp(ready_l, u)
                curl = lerp(0.15, 0.22, u)
                p.prop("beacon_attach_hip", 0.0); p.prop("beacon_attach_hand_l", 0.0)
                p.move_world_pos("ctrl_beacon", 0.10, -0.42, 0.000)
                p.rot_world_deg("ctrl_beacon", 0.0, 0.0, 0.0)

            p.set_hand_ik("l", tuple(hl), pole=(0.42, -0.04, lerp(1.14, 0.50, kneel_w)), curl=curl)
            p.set_face_preset("focus", 0.80)
        return ev

    # --- 13. UPLINK / RECALL (4) ---
    if cid == "uplink_start":
        return lambda p, f, n: blend_poses(p, lambda q: q.set_combat_ready_stance(), lambda q: pose_uplink_hold(q, 0.0), smootherstep(f / max(1, n)))
    if cid == "uplink_loop":
        return lambda p, f, n: pose_uplink_hold(p, (f % n) / n)
    if cid == "uplink_end":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def confirm(q: RigPoser):
                pose_uplink_hold(q, 0.0)
                q.set_hand_ik("l", (0.14, -0.42, 1.38), pole=(0.42, 0.04, 1.18), curl=0.85)
                q.set_face_preset("joy_confidence", 0.65)
            if t < 0.45:
                blend_poses(p, lambda q: pose_uplink_hold(q, 0.0), confirm, smoothstep(t / 0.45))
            else:
                blend_poses(p, confirm, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.45) / 0.55))
        return ev
    if cid == "uplink_cancel":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            blend_poses(p, lambda q: pose_uplink_hold(q, 0.0), lambda q: q.set_combat_ready_stance(), ease_out_pow(t, 2.0))
        return ev

    # --- 14. ADDITIVE DIRECTIONAL HIT REACTIONS (4) ---
    # Authored strictly as delta over rest pose: legs & pelvis translation 100% neutral so planted feet NEVER snap!
    if cid in ("hit_f", "hit_b", "hit_l", "hit_r"):
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Fast impact impulse peaking at t=0.22, clean damped return to 0 at t=1.0!
            imp = (smoothstep(t / 0.22) if t < 0.22 else (1.0 - smootherstep((t - 0.22) / 0.78)))
            p.reset()
            p.prop("ik_fk_arm_l", 0.0); p.prop("ik_fk_arm_r", 0.0)  # FK arms for clean additive local deltas!
            p.prop("ik_fk_leg_l", 0.0); p.prop("ik_fk_leg_r", 0.0)  # Legs strictly 0.000 neutral!
            p.prop("look_at_eyes", 0.0); p.prop("look_at_head", 0.0)
            p.prop("hand_curl_l", 0.0); p.prop("hand_curl_r", 0.0)
            if cid == "hit_f":    # Hit from front -> torso & head whip BACKWARD!
                p.set_spine(-26.0 * imp, 0.0, 6.0 * imp)
                p.set_neck_head(-24.0 * imp, 0.0, 0.0)
                p.rot_world_deg("ctrl_upperarm_fk_l", -18.0 * imp, 0.0, -14.0 * imp)
                p.rot_world_deg("ctrl_upperarm_fk_r", -18.0 * imp, 0.0, 14.0 * imp)
            elif cid == "hit_b":  # Hit from back -> torso & head snap FORWARD!
                p.set_spine(26.0 * imp, 0.0, -6.0 * imp)
                p.set_neck_head(24.0 * imp, 0.0, 0.0)
                p.rot_world_deg("ctrl_upperarm_fk_l", 18.0 * imp, 0.0, 12.0 * imp)
                p.rot_world_deg("ctrl_upperarm_fk_r", 18.0 * imp, 0.0, -12.0 * imp)
            elif cid == "hit_l":  # Hit from left -> torso & head recoil RIGHT!
                p.set_spine(6.0 * imp, 24.0 * imp, -22.0 * imp)
                p.set_neck_head(4.0 * imp, 20.0 * imp, -18.0 * imp)
                p.rot_world_deg("ctrl_upperarm_fk_l", 0.0, 18.0 * imp, 16.0 * imp)
            else:                 # Hit from right -> torso & head recoil LEFT!
                p.set_spine(6.0 * imp, -24.0 * imp, 22.0 * imp)
                p.set_neck_head(4.0 * imp, -20.0 * imp, 18.0 * imp)
                p.rot_world_deg("ctrl_upperarm_fk_r", 0.0, -18.0 * imp, -16.0 * imp)
            p.set_face_preset("pain", 0.85 * imp)
        return ev

    # --- 15. DISABLES / CC / RECOVERY (15) ---
    if cid == "stun_start":
        return lambda p, f, n: blend_poses(p, lambda q: q.set_combat_ready_stance(), lambda q: pose_stun_hold(q, 0.0), ease_out_pow(f / max(1, n), 2.0))
    if cid == "stun_loop":
        return lambda p, f, n: pose_stun_hold(p, (f % n) / n)
    if cid == "stun_end":
        return lambda p, f, n: blend_poses(p, lambda q: pose_stun_hold(q, 0.0), lambda q: q.set_combat_ready_stance(), smootherstep(f / max(1, n)))

    if cid == "knockback":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def pushed(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.14, -0.14)
                q.rot_world_deg("ctrl_pelvis", -16.0, 0.0, 0.0)
                q.set_spine(-22.0, 0.0, -12.0)
                q.set_neck_head(-18.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.18, -0.14, 0.0), yaw_deg=12.0, foot_roll_deg=-26.0, knee_pole=(0.24, -0.58, 0.44))
                q.set_foot_ik("r", (-0.18, 0.18, 0.0), yaw_deg=-16.0, foot_roll_deg=-22.0, knee_pole=(-0.24, -0.36, 0.44))
                q.set_hand_ik("l", (0.42, -0.36, 1.38), pole=(0.56, 0.14, 1.20), curl=0.10)
                q.set_hand_ik("r", (-0.42, -0.34, 1.36), pole=(-0.56, 0.14, 1.20), curl=0.10)
                q.set_face_preset("pain", 0.90)
            if t < 0.30:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), pushed, ease_out_pow(t / 0.30, 2.5))
            elif t < 0.58:
                pushed(p)
            else:
                blend_poses(p, pushed, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.58) / 0.42))
        return ev

    def pose_knockup_air(q: RigPoser, ph: float = 0.0):
        fl = math.sin(ph * 2.0 * math.pi)
        q.reset()
        q.move_world_delta("ctrl_pelvis", 0.0, 0.0, 0.24 + fl * 0.04)
        q.rot_world_deg("ctrl_pelvis", -46.0 + fl * 6.0, fl * 8.0, 0.0)
        q.set_spine(-18.0, -fl * 8.0, fl * 10.0)
        q.set_neck_head(-20.0, 0.0, 0.0)
        q.set_foot_ik("l", (0.22, -0.44, 0.62 + fl * 0.06), yaw_deg=14.0, pitch_deg=-35.0, knee_pole=(0.28, -0.54, 0.92))
        q.set_foot_ik("r", (-0.22, -0.30, 0.44 - fl * 0.06), yaw_deg=-18.0, pitch_deg=-25.0, knee_pole=(-0.28, -0.42, 0.78))
        q.set_hand_ik("l", (0.50, 0.22 + fl * 0.08, 1.62), pole=(0.58, 0.42, 1.38), curl=0.05)
        q.set_hand_ik("r", (-0.50, 0.22 - fl * 0.08, 1.58), pole=(-0.58, 0.42, 1.36), curl=0.05)
        q.set_face_preset("pain", 0.70)
        q.set_face_preset("surprise", 0.40, additive=True)

    if cid == "knockup_start":
        return lambda p, f, n: blend_poses(p, lambda q: q.set_combat_ready_stance(), lambda q: pose_knockup_air(q, 0.0), ease_out_pow(f / max(1, n), 2.2))
    if cid == "knockup_air":
        return lambda p, f, n: pose_knockup_air(p, (f % n) / n)

    if cid == "knockdown_front":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def mid_fall(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, -0.06, -0.42)
                q.rot_world_deg("ctrl_pelvis", 52.0, 0.0, 0.0)
                q.set_spine(18.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.16, 0.34, 0.10), pitch_deg=45.0, knee_pole=(0.20, -0.10, 0.34))
                q.set_foot_ik("r", (-0.16, 0.38, 0.08), pitch_deg=45.0, knee_pole=(-0.20, -0.08, 0.32))
                q.set_hand_ik("l", (0.28, -0.46, 0.32), pole=(0.46, -0.14, 0.48), curl=0.10)
                q.set_hand_ik("r", (-0.28, -0.46, 0.32), pole=(-0.46, -0.14, 0.48), curl=0.10)
                q.set_face_preset("pain", 0.85)
            if t < 0.48:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), mid_fall, smoothstep(t / 0.48))
            else:
                blend_poses(p, mid_fall, lambda q: pose_prone_front(q, 0.0, dead=False), ease_out_pow((t - 0.48) / 0.52, 2.0))
        return ev

    if cid == "knockdown_back":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def mid_fall(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.08, -0.44)
                q.rot_world_deg("ctrl_pelvis", -52.0, 0.0, 0.0)
                q.set_spine(-16.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.18, -0.34, 0.14), pitch_deg=-32.0, knee_pole=(0.24, -0.38, 0.50))
                q.set_foot_ik("r", (-0.18, -0.42, 0.10), pitch_deg=-42.0, knee_pole=(-0.24, -0.44, 0.40))
                q.set_hand_ik("l", (0.36, 0.24, 0.34), pole=(0.48, 0.36, 0.50), curl=0.15)
                q.set_hand_ik("r", (-0.36, 0.24, 0.34), pole=(-0.48, 0.36, 0.50), curl=0.15)
                q.set_face_preset("pain", 0.85)
            if t < 0.48:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), mid_fall, smoothstep(t / 0.48))
            else:
                blend_poses(p, mid_fall, lambda q: pose_prone_back(q, 0.0, dead=False), ease_out_pow((t - 0.48) / 0.52, 2.0))
        return ev

    if cid == "prone_front":
        return lambda p, f, n: pose_prone_front(p, (f % n) / n, dead=False)
    if cid == "prone_back":
        return lambda p, f, n: pose_prone_back(p, (f % n) / n, dead=False)

    if cid == "getup_front":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Plausible supporting contacts: push-up on planted palms -> one-knee lunge -> stand!
            def pushup(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.02, -0.54)
                q.rot_world_deg("ctrl_pelvis", 46.0, 0.0, 0.0)
                q.set_spine(12.0, 0.0, 0.0)
                q.set_neck_head(-28.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.16, 0.42, 0.02), foot_roll_deg=60.0, knee_pole=(0.20, -0.10, 0.16))
                q.set_foot_ik("r", (-0.16, 0.44, 0.02), foot_roll_deg=60.0, knee_pole=(-0.20, -0.10, 0.16))
                q.set_hand_ik("l", (0.24, -0.44, 0.04), pole=(0.44, -0.18, 0.36), rot_deg=(75.0, 0.0, 0.0), curl=0.05)
                q.set_hand_ik("r", (-0.24, -0.44, 0.04), pole=(-0.44, -0.18, 0.36), rot_deg=(75.0, 0.0, 0.0), curl=0.05)
                q.set_face_preset("focus", 0.70)
            def knee_lunge(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.0, -0.34)
                q.rot_world_deg("ctrl_pelvis", 18.0, 0.0, -8.0)
                q.set_spine(20.0, 0.0, 8.0)
                q.set_neck_head(-18.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.16, -0.22, 0.0), yaw_deg=10.0, knee_pole=(0.22, -0.64, 0.44))
                q.set_foot_ik("r", (-0.16, 0.24, 0.0), yaw_deg=-14.0, foot_roll_deg=44.0, knee_pole=(-0.22, -0.22, 0.22))
                q.set_hand_ik("l", (0.18, -0.26, 0.68), pole=(0.40, 0.08, 0.84), curl=0.25)
                q.set_hand_ik("r", (-0.28, -0.26, 0.74), pole=(-0.44, 0.14, 0.86), curl=0.35)
                q.set_face_preset("focus", 0.75)
            if t < 0.36:
                blend_poses(p, lambda q: pose_prone_front(q, 0.0, dead=False), pushup, smoothstep(t / 0.36))
            elif t < 0.68:
                blend_poses(p, pushup, knee_lunge, smoothstep((t - 0.36) / 0.32))
            else:
                blend_poses(p, knee_lunge, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.68) / 0.32))
        return ev

    if cid == "getup_back":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Plausible supine getup: sit up with right hand planted behind -> deep crouch -> stand!
            def sit_prop(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.06, -0.68)
                q.rot_world_deg("ctrl_pelvis", -24.0, 0.0, 12.0)
                q.set_spine(24.0, 6.0, -12.0)
                q.set_neck_head(12.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.16, -0.34, 0.0), yaw_deg=12.0, knee_pole=(0.24, -0.44, 0.44))
                q.set_foot_ik("r", (-0.18, -0.22, 0.0), yaw_deg=-16.0, knee_pole=(-0.26, -0.38, 0.40))
                q.set_hand_ik("r", (-0.28, 0.28, 0.04), pole=(-0.42, 0.36, 0.34), rot_deg=(70.0, 0.0, 0.0), curl=0.08)
                q.set_hand_ik("l", (0.20, -0.32, 0.56), pole=(0.40, 0.04, 0.64), curl=0.25)
                q.set_face_preset("focus", 0.70)
            def rise_crouch(q: RigPoser):
                q.set_combat_ready_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.02, -0.34)
                q.set_spine(24.0, 0.0, 8.0)
                q.set_hand_ik("l", (0.26, -0.30, 0.76), pole=(0.44, 0.12, 0.88), curl=0.30)
                q.set_hand_ik("r", (-0.26, -0.30, 0.78), pole=(-0.44, 0.12, 0.88), curl=0.35)
            if t < 0.38:
                blend_poses(p, lambda q: pose_prone_back(q, 0.0, dead=False), sit_prop, smoothstep(t / 0.38))
            elif t < 0.70:
                blend_poses(p, sit_prop, rise_crouch, smoothstep((t - 0.38) / 0.32))
            else:
                blend_poses(p, rise_crouch, lambda q: q.set_combat_ready_stance(), smootherstep((t - 0.70) / 0.30))
        return ev

    if cid == "sleep_start":
        return lambda p, f, n: blend_poses(p, lambda q: q.set_combat_ready_stance(), lambda q: pose_sleep_hold(q, 0.0), smootherstep(f / max(1, n)))
    if cid == "sleep_loop":
        return lambda p, f, n: pose_sleep_hold(p, (f % n) / n)
    if cid == "sleep_end":
        return lambda p, f, n: blend_poses(p, lambda q: pose_sleep_hold(q, 0.0), lambda q: q.set_combat_ready_stance(), smootherstep(f / max(1, n)))

    # --- 16. DEATH FRONT/BACK + HELD DEAD POSES + RESPAWN (5) ---
    if cid == "death_front":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def stagger(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.02, 0.02, -0.36)
                q.rot_world_deg("ctrl_pelvis", 32.0, 6.0, -8.0)
                q.set_spine(28.0, 8.0, 6.0)
                q.set_neck_head(24.0, 12.0, -14.0)
                q.set_foot_ik("l", (0.16, 0.16, 0.0), foot_roll_deg=44.0, knee_pole=(0.22, -0.30, 0.24))
                q.set_foot_ik("r", (-0.16, 0.12, 0.0), foot_roll_deg=38.0, knee_pole=(-0.22, -0.34, 0.28))
                q.set_hand_ik("l", (0.28, -0.32, 0.56), pole=(0.46, 0.04, 0.72), curl=0.25)
                q.set_hand_ik("r", (-0.28, -0.28, 0.52), pole=(-0.46, 0.08, 0.70), curl=0.25)
                q.set_face_preset("pain", 1.0)
            if t < 0.40:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), stagger, smoothstep(t / 0.40))
            elif t < 0.82:
                blend_poses(p, stagger, lambda q: pose_prone_front(q, 0.0, dead=True), ease_out_pow((t - 0.40) / 0.42, 2.2))
            else:
                pose_prone_front(p, 0.0, dead=True)  # Exact match with dead_front!
        return ev

    if cid == "death_back":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def buckle(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", -0.02, 0.10, -0.34)
                q.rot_world_deg("ctrl_pelvis", -34.0, -8.0, 10.0)
                q.set_spine(-24.0, -8.0, -10.0)
                q.set_neck_head(-26.0, -12.0, 18.0)
                q.set_foot_ik("l", (0.18, -0.22, 0.0), foot_roll_deg=-24.0, knee_pole=(0.24, -0.52, 0.42))
                q.set_foot_ik("r", (-0.18, -0.12, 0.0), foot_roll_deg=-18.0, knee_pole=(-0.24, -0.44, 0.40))
                q.set_hand_ik("l", (0.44, -0.04, 0.88), pole=(0.54, 0.28, 0.92), curl=0.20)
                q.set_hand_ik("r", (-0.46, 0.06, 0.94), pole=(-0.56, 0.32, 0.98), curl=0.20)
                q.set_face_preset("pain", 1.0)
            if t < 0.38:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), buckle, smoothstep(t / 0.38))
            elif t < 0.82:
                blend_poses(p, buckle, lambda q: pose_prone_back(q, 0.0, dead=True), ease_out_pow((t - 0.38) / 0.44, 2.2))
            else:
                pose_prone_back(p, 0.0, dead=True)  # Exact match with dead_back!
        return ev

    if cid == "dead_front":
        return lambda p, f, n: pose_prone_front(p, 0.0, dead=True)
    if cid == "dead_back":
        return lambda p, f, n: pose_prone_back(p, 0.0, dead=True)

    if cid == "respawn":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            # Reconstruct / activate from low floating hover crouch -> firm landing -> cyber-blade power check -> ready!
            def init_hover(q: RigPoser):
                q.reset()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.0, -0.34)
                q.rot_world_deg("ctrl_pelvis", 16.0, 0.0, 0.0)
                q.set_spine(26.0, 0.0, 0.0)
                q.set_neck_head(28.0, 0.0, 0.0)
                q.set_foot_ik("l", (0.14, -0.08, 0.06), pitch_deg=18.0, knee_pole=(0.20, -0.58, 0.44))
                q.set_foot_ik("r", (-0.14, 0.08, 0.06), pitch_deg=18.0, knee_pole=(-0.20, -0.44, 0.44))
                q.set_hand_ik("l", (0.18, -0.22, 0.72), pole=(0.42, 0.10, 0.84), curl=0.65)
                q.set_hand_ik("r", (-0.18, -0.22, 0.72), pole=(-0.42, 0.10, 0.84), curl=0.65)
                q.set_shape("eye_blink_l", 1.0); q.set_shape("eye_blink_r", 1.0)
            def activate_rise(q: RigPoser):
                q.set_combat_ready_stance(blade=0.75)
                q.move_world_delta("ctrl_pelvis", 0.0, 0.0, 0.01)
                q.set_spine(-10.0, 0.0, 0.0)
                q.set_neck_head(-8.0, 0.0, 0.0)
                q.set_hand_ik("l", (0.44, -0.18, 1.32), pole=(0.56, 0.22, 1.22), curl=0.10)
                q.set_hand_ik("r", (-0.44, -0.22, 1.34), pole=(-0.56, 0.20, 1.22), curl=0.25)
                q.set_face_preset("focus", 0.90)
            if t < 0.52:
                blend_poses(p, init_hover, activate_rise, smootherstep(t / 0.52))
            else:
                blend_poses(p, activate_rise, lambda q: q.set_combat_ready_stance(blade=0.0), smootherstep((t - 0.52) / 0.48))
        return ev

    # --- 17. SOCIAL / NARRATIVE (greet, victory, defeat) (3) ---
    if cid == "greet":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            w_raise = window_blend(t, 0.22, 0.72, ramp=0.18)
            wave = math.sin(clamp((t - 0.22) / 0.50, 0.0, 1.0) * 4.0 * math.pi) * w_raise
            p.set_relaxed_stance(breath=math.sin(t * 2.0 * math.pi) * 0.4)
            p.set_spine(2.0 - 4.0 * w_raise, -3.0 * w_raise, -6.0 * w_raise)
            p.set_neck_head(-3.0 * w_raise, 6.0 * w_raise, 4.0 * w_raise)
            # Organic left hand raises into friendly open-palm cyberpunk wave!
            hl = Vector((0.255, -0.055, 0.94)).lerp(Vector((0.36 + wave * 0.08, -0.24, 1.56)), w_raise)
            p.set_hand_ik("l", tuple(hl), pole=(0.50, 0.14, 1.28), rot_deg=(-12.0 * w_raise, -20.0 * w_raise, -20.0 * w_raise), curl=lerp(0.18, 0.04, w_raise))
            p.set_face_preset("joy_confidence", 0.82 * w_raise)
            p.set_look_at(0.0, -1.5, 1.66, eye_w=0.95, head_w=0.20)
        return ev

    if cid == "victory":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def triumph(q: RigPoser):
                q.set_relaxed_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, -0.02, 0.01)
                q.set_spine(-10.0, -4.0, -10.0)
                q.set_neck_head(-10.0, 4.0, 8.0)
                q.set_foot_ik("l", (0.18, -0.08, 0.0), yaw_deg=14.0, knee_pole=(0.24, -0.54, 0.49))
                q.set_foot_ik("r", (-0.18, 0.06, 0.0), yaw_deg=-16.0, knee_pole=(-0.24, -0.48, 0.49))
                # Confident right cyber-arm fist pump high + left hand on hip!
                q.set_hand_ik("r", (-0.34, -0.22, 1.86), pole=(-0.54, 0.06, 1.48), rot_deg=(-25.0, 15.0, 20.0), curl=0.92)
                q.set_hand_ik("l", (0.20, -0.04, 1.00), pole=(0.44, 0.14, 1.18), curl=0.55)
                q.set_face_preset("joy_confidence", 1.0)
            if t < 0.30:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), triumph, smootherstep(t / 0.30))
            elif t < 0.72:
                triumph(p)
                # Celebratory bounce!
                b = math.sin(((t - 0.30) / 0.42) * 2.0 * math.pi) * 0.03
                p.move_world_delta("ctrl_pelvis", 0.0, -0.02, 0.01 + b)
            else:
                blend_poses(p, triumph, lambda q: q.set_relaxed_stance(), smootherstep((t - 0.72) / 0.28))
        return ev

    if cid == "defeat":
        def ev(p: RigPoser, f: int, n: int):
            t = f / max(1, n)
            def slumped(q: RigPoser):
                q.set_relaxed_stance()
                q.move_world_delta("ctrl_pelvis", 0.0, 0.04, -0.10)
                q.set_spine(22.0, 0.0, 0.0)
                q.set_neck_head(24.0, 4.0, 14.0 * math.sin(t * 4.0 * math.pi))  # Disappointed head shake!
                q.set_hand_ik("l", (0.22, -0.14, 0.86), pole=(0.36, 0.22, 1.06), curl=0.30)
                q.set_hand_ik("r", (-0.22, -0.14, 0.86), pole=(-0.36, 0.22, 1.06), curl=0.30)
                q.set_face_preset("concern_sadness", 0.92)
            if t < 0.35:
                blend_poses(p, lambda q: q.set_combat_ready_stance(), slumped, smootherstep(t / 0.35))
            elif t < 0.78:
                slumped(p)
            else:
                blend_poses(p, slumped, lambda q: q.set_relaxed_stance(), smootherstep((t - 0.78) / 0.22))
        return ev

    # --- 18. SYNCHRONIZED SPOKEN PERFORMANCE (`dialogue`, 492 frames = 16.41s) ---
    if cid == "dialogue":
        phonemes = dialogue_data["phonemes"]
        phrases = dialogue_data["phrases"]
        fps = dialogue_data["fps"]

        def ev(p: RigPoser, f: int, n: int):
            t_sec = f / float(fps)
            # Base natural alive standing weight shift & breathing
            br = math.sin(t_sec * 1.65)
            wshift = math.sin(t_sec * 0.65)
            p.set_relaxed_stance(breath=br, weight_shift=wshift)

            # Determine active phrase emotion, gaze, and expressive hand acting!
            # Phrase timings:
            #   0 [0.35 - 3.91]: focus           | emitter_check    | hold_palm ("Relay three is drifting off-phase. Hold the center lane.")
            #   1 [4.23 - 6.37]: surprise        | look_left_alert  | alert_recoil ("Wait, feedback spike on the north trunk!")
            #   2 [6.64 - 9.06]: concern_sadness | emitter_work     | console_swipe ("Rerouting power through the backup conduit now.")
            #   3 [9.38 - 12.45]: joy_confidence | camera_confident | confirm_fist ("There! Signal locked, network stabilized.")
            #   4 [12.73 - 15.76]: joy_confidence| camera_direct    | forward_point ("This sector is ours. Push forward on my mark.")
            w_p0 = window_blend(t_sec, 0.35, 3.85, ramp=0.30)
            w_p1 = window_blend(t_sec, 4.15, 6.35, ramp=0.22)
            w_p2 = window_blend(t_sec, 6.60, 9.05, ramp=0.28)
            w_p3 = window_blend(t_sec, 9.35, 12.45, ramp=0.30)
            w_p4 = window_blend(t_sec, 12.70, 15.85, ramp=0.32)

            # Smooth body & head acting + intentional gaze targets!
            torso_yaw = -6.0 * w_p0 + 14.0 * w_p1 - 4.0 * w_p2 + 4.0 * w_p3 - 6.0 * w_p4
            torso_pitch = 4.0 * w_p0 - 7.0 * w_p1 + 9.0 * w_p2 - 4.0 * w_p3 + 5.0 * w_p4
            head_yaw = -5.0 * w_p0 + 26.0 * w_p1 - 4.0 * w_p2 + 2.0 * w_p3 + 0.0 * w_p4
            head_pitch = 10.0 * w_p0 - 6.0 * w_p1 + 14.0 * w_p2 - 4.0 * w_p3 - 2.0 * w_p4
            # Natural subtle speech head nods synchronized to cadence
            head_pitch += 2.6 * math.sin(t_sec * 5.2) * (1.0 - 0.7 * (t_sec > 15.8))

            p.set_spine(2.0 + torso_pitch, wshift * 2.5, 4.0 + torso_yaw)
            p.set_neck_head(head_pitch, -wshift * 2.0 + 4.0 * w_p3, head_yaw)

            # Gaze target transitions cleanly: emitter -> camera -> sharp left alert -> emitter -> direct camera!
            gx = lerp(0.0, -0.18, w_p0 * (t_sec < 2.1)) + 0.95 * w_p1 - 0.12 * w_p2
            gz = 1.66 - 0.34 * w_p0 * (t_sec < 2.1) + 0.08 * w_p1 - 0.32 * w_p2
            p.set_look_at(gx, -1.35, gz, eye_w=0.95, head_w=0.22)

            # Expressive Hand Gestures (completely distinct per beat!)
            hl = Vector((0.255, -0.055, 0.94))
            hr = Vector((-0.255, -0.065, 0.95))
            curl_l, curl_r = 0.18, 0.22

            if w_p0 > 0.01:
                # Raise right wrist emitter to inspect drift; left open palm "Hold the center lane"
                hold_beat = window_blend(t_sec, 1.9, 3.85, ramp=0.25)
                hr = hr.lerp(Vector((-0.14, -0.34, 1.28)), w_p0)
                hl = hl.lerp(Vector((0.24, -0.44, 1.28 + 0.02 * math.sin(t_sec * 4.0))), hold_beat)
                curl_l = lerp(curl_l, 0.05, hold_beat)
            if w_p1 > 0.01:
                # Alert surprised recoil on feedback spike!
                hr = hr.lerp(Vector((-0.34, -0.26, 1.38)), w_p1)
                hl = hl.lerp(Vector((0.36, -0.30, 1.40)), w_p1)
                curl_l = lerp(curl_l, 0.12, w_p1); curl_r = lerp(curl_r, 0.15, w_p1)
            if w_p2 > 0.01:
                # Left fingers actively swiping holographic console over right wrist emitter!
                sw = math.sin(t_sec * 8.5) * 0.045
                hr = hr.lerp(Vector((-0.10, -0.35, 1.25)), w_p2)
                hl = hl.lerp(Vector((0.06 + sw, -0.36, 1.30 + abs(sw) * 0.4)), w_p2)
                curl_l = lerp(curl_l, 0.35, w_p2)
            if w_p3 > 0.01:
                # Triumphant confident fist-clench beat on "There! Signal locked, network stabilized."
                hr = hr.lerp(Vector((-0.24, -0.32, 1.28)), w_p3)
                hl = hl.lerp(Vector((0.26, -0.36, 1.34 + 0.03 * math.sin(t_sec * 5.0))), w_p3)
                curl_l = lerp(curl_l, 0.85, w_p3); curl_r = lerp(curl_r, 0.45, w_p3)
            if w_p4 > 0.01:
                # Decisive forward command point on "Push forward on my mark."
                pt_beat = window_blend(t_sec, 13.7, 15.7, ramp=0.28)
                hr = hr.lerp(Vector((-0.24, -0.34, 1.24)), w_p4)
                hl = hl.lerp(Vector((0.18, -0.56, 1.34)), pt_beat)
                curl_l = lerp(curl_l, 0.25, pt_beat)

            p.set_hand_ik("l", tuple(hl), pole=(0.44, 0.12, 1.15), rot_deg=(10.0, -20.0, -30.0), curl=curl_l)
            p.set_hand_ik("r", tuple(hr), pole=(-0.44, 0.10, 1.15), rot_deg=(10.0, 22.0, 56.0), curl=curl_r)

            # Clear Emotional Shift on Face (never fights visemes!)
            p.clear_face()
            if w_p0 > 0.01: p.set_face_preset("focus", 0.65 * w_p0, additive=True)
            if w_p1 > 0.01:
                # Surprise brows & wide eyes (don't add static jaw_open so visemes stay crisp!)
                p.set_shape("brow_up_inner_l", 0.90 * w_p1); p.set_shape("brow_up_inner_r", 0.90 * w_p1)
                p.set_shape("brow_up_outer_l", 0.85 * w_p1); p.set_shape("brow_up_outer_r", 0.85 * w_p1)
                p.set_shape("eye_wide_l", 0.80 * w_p1); p.set_shape("eye_wide_r", 0.80 * w_p1)
            if w_p2 > 0.01:
                p.set_shape("brow_up_inner_l", clamp(p.lod0.data.shape_keys.key_blocks["brow_up_inner_l"].value + 0.65 * w_p2, 0.0, 1.0))
                p.set_shape("brow_up_inner_r", clamp(p.lod0.data.shape_keys.key_blocks["brow_up_inner_r"].value + 0.65 * w_p2, 0.0, 1.0))
                p.set_shape("brow_down_l", 0.30 * w_p2); p.set_shape("brow_down_r", 0.30 * w_p2)
            if w_p3 + w_p4 > 0.01:
                jw = clamp(w_p3 + w_p4, 0.0, 1.0)
                p.set_shape("mouth_smile_l", 0.48 * jw); p.set_shape("mouth_smile_r", 0.44 * jw)
                p.set_shape("cheek_raise_l", 0.55 * jw); p.set_shape("cheek_raise_r", 0.55 * jw)
                p.set_shape("brow_up_outer_l", 0.35 * jw); p.set_shape("brow_up_outer_r", 0.28 * jw)

            # Natural Blinks on gaze shifts & breathing pauses!
            blink_times = [0.25, 2.05, 4.05, 6.50, 9.25, 12.60, 15.95]
            blk = max((bell(t_sec, bt, 0.11) for bt in blink_times), default=0.0)
            p.set_shape("eye_blink_l", blk); p.set_shape("eye_blink_r", blk)

            # Exact Co-Articulated Lip-Sync from dialogue_alignment.json!
            vis_acc: dict[str, float] = {}
            jaw_boost = 0.0
            tongue_tip = 0.0
            for ph in phonemes:
                ts, te = ph["start"], ph["end"]
                # Smooth 55ms anticipation/overlap window for realistic human co-articulation!
                if t_sec < ts - 0.055 or t_sec > te + 0.055:
                    continue
                vname = ph["viseme"]
                amp = ph["amplitude"]
                if vname == "vis_sil" or amp <= 0.01:
                    continue
                # Trapezoid with smooth cosine ramps
                dur = max(0.03, te - ts)
                mid = 0.5 * (ts + te)
                hw = 0.5 * dur + 0.045
                wt = bell(t_sec, mid, hw) * amp
                vis_acc[vname] = max(vis_acc.get(vname, 0.0), wt)
                if vname in ("vis_AA", "vis_OO"):
                    jaw_boost = max(jaw_boost, wt * 0.40)
                if vname in ("vis_TH", "vis_DD"):
                    tongue_tip = max(tongue_tip, wt)

            for vname, val in vis_acc.items():
                p.set_shape(vname, clamp(val * 0.95, 0.0, 1.0))
            # Subtle coupled jaw & tongue bone motion reinforcing morph targets!
            p.rot_world_deg("ctrl_jaw", jaw_boost * 10.0, 0.0, 0.0)
            p.rot_world_deg("ctrl_tongue_02", -tongue_tip * 18.0, 0.0, 0.0)
        return ev

    # --- 19. 9 CALIBRATED AIM GRID STATIC POSES (Yaw -60/0/+60 deg, Pitch -35/0/+35 deg) ---
    if cid.startswith("aim_"):
        yaw_deg = spec["yaw"]      # -60 = Aim Left (+X), 0 = Center (-Y), +60 = Aim Right (-X)
        pitch_deg = spec["pitch"]  # -35 = Aim Down, 0 = Level, +35 = Aim Up
        def ev(p: RigPoser, f: int, n: int):
            # Legs & pelvis stay 100% strictly neutral/grounded so upper-body AimOffset NEVER rotates legs through floor!
            p.reset()
            p.prop("ik_fk_leg_l", 1.0); p.prop("ik_fk_leg_r", 1.0)
            p.set_foot_ik("l", (0.145, -0.105, 0.0), yaw_deg=10.0, knee_pole=(0.20, -0.58, 0.48))
            p.set_foot_ik("r", (-0.155, 0.115, 0.0), yaw_deg=-18.0, knee_pole=(-0.22, -0.42, 0.48))
            p.move_world_delta("ctrl_pelvis", 0.0, 0.0, -0.042)
            p.rot_world_deg("ctrl_pelvis", 0.0, 0.0, 0.0)

            # In Blender space: +Z yaw turns LEFT (+X), so negate spec yaw (+60 right -> -60 deg Z)!
            # +X pitch tilts DOWN (-Z), so negate spec pitch (+35 up -> -35 deg X)!
            z_yaw = -yaw_deg
            x_pitch = -pitch_deg

            # Distribute smoothly across spine (60%) + neck/head (40%) -> total matches exact target direction!
            p.set_spine(x_pitch * 0.55, 0.0, z_yaw * 0.58)
            p.set_neck_head(x_pitch * 0.45, 0.0, z_yaw * 0.42)

            # Compute exact aim target ray from right shoulder to position cybernetic wrist emitter cleanly!
            yr = math.radians(z_yaw)
            pr = math.radians(x_pitch)
            aim_dir = Vector((-math.sin(yr) * math.cos(pr), -math.cos(yr) * math.cos(pr), -math.sin(pr)))
            sh_pivot = Vector((-0.18, -0.02, 1.38))
            hand_r_pos = sh_pivot + aim_dir * 0.52
            pole_r = sh_pivot + Vector((-0.34 * math.cos(yr), 0.22 - 0.20 * math.sin(yr), -0.18))
            p.set_hand_ik("r", tuple(hand_r_pos), pole=tuple(pole_r), rot_deg=(x_pitch * 0.65, 10.0, z_yaw + 76.0), curl=0.32)

            # Organic left support/guard arm tracks smoothly with torso without collapsing shoulder!
            l_off = Vector((0.26 * math.cos(yr * 0.6) - (-0.28) * math.sin(yr * 0.6),
                            0.26 * math.sin(yr * 0.6) + (-0.28) * math.cos(yr * 0.6),
                            1.18 - 0.14 * math.sin(pr)))
            p.set_hand_ik("l", tuple(l_off), pole=(0.44, 0.16, 1.14), rot_deg=(x_pitch * 0.3, -20.0, z_yaw * 0.55 - 30.0), curl=0.25)
            look_t = Vector((0.0, 0.0, 1.66)) + aim_dir * 2.2
            p.set_look_at(look_t.x, look_t.y, look_t.z, eye_w=0.95, head_w=0.10)
            p.set_face_preset("focus", 0.65)
        return ev

    raise ValueError(f"No animation evaluator defined for '{cid}'")


def main():
    bpy.ops.wm.open_mainfile(filepath=str(BLEND_PATH))
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.render.fps_base = 1.0

    arm = bpy.data.objects["Armature"]
    lod0 = bpy.data.objects["Operative_LOD0"]
    poser = RigPoser(arm, lod0)

    dialogue_data = json.loads(ALIGN_PATH.read_text(encoding="utf-8"))

    manifest_entries = []
    for idx, spec in enumerate(ANIMATION_SPECS, 1):
        cid = spec["id"]
        n_frames = int(spec["frames"])
        is_loop = (spec["form"] == "loop")
        is_add = (spec["form"] == "additive")
        markers = spec.get("markers", [])

        ev_fn = make_clip_evaluator(spec, dialogue_data)
        ctrl_act, def_act = record_clip_ctrl_and_bake_def(
            poser, cid, n_frames, is_loop, markers, ev_fn, is_additive=is_add
        )

        # Build 1-to-1 animation_manifest.json entry
        dur_sec = round(n_frames / 30.0, 4) if spec["form"] != "pose" else 0.0667
        manifest_entries.append({
            "id": cid,
            "form": spec["form"],
            "root_movement": spec["root_movement"],
            "blender_ctrl_action": ctrl_act.name,
            "blender_baked_action": def_act.name,
            "export_fbx": f"export/animations/{cid}.fbx",
            "unreal_asset_path": f"/Game/Operative/Animations/{cid}.{cid}",
            "frame_start": 0,
            "frame_end": n_frames,
            "frame_count": n_frames + 1,
            "sample_rate_fps": 30,
            "duration_seconds": dur_sec,
            "loop": is_loop,
            "layer": spec["layer"],
            "nominal_speed_cm_s": spec["speed"],
            "entry_state": spec["entry"],
            "exit_state": spec["exit"],
            "event_markers": [
                {"frame": int(mf), "time_seconds": round(mf / 30.0, 4), "name": mname, "category": mcat}
                for mf, mname, mcat in markers
            ],
            "authoring_method": "procedural_ik_fk_control_rig_scripted",
        })
        if idx % 16 == 0 or idx == len(ANIMATION_SPECS):
            print(f"Authored & baked {idx}/{len(ANIMATION_SPECS)} clips (latest: {cid}, {n_frames}f)")

    # Reset scene cleanly to neutral combat idle on save so Operative.blend opens clean!
    poser.reset()
    bpy.context.view_layer.update()
    if arm.animation_data:
        arm.animation_data.action = bpy.data.actions["CTRL_idle_combat"]
        arm.animation_data.action_slot = arm.animation_data.action.slots[0]
    if lod0.data.shape_keys.animation_data:
        lod0.data.shape_keys.animation_data.action = bpy.data.actions["CTRL_idle_combat"]
        if len(bpy.data.actions["CTRL_idle_combat"].slots) > 1:
            lod0.data.shape_keys.animation_data.action_slot = bpy.data.actions["CTRL_idle_combat"].slots[1]
    scene.frame_start = 0
    scene.frame_end = 90
    scene.frame_set(0)

    # Save completed Operative.blend with all 96 CTRL_* + 96 baked DEF actions!
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH), compress=True)
    print(f"Saved {BLEND_PATH} with {len(bpy.data.actions)} actions ({BLEND_PATH.stat().st_size / (1024*1024):.2f} MB)")

    manifest = {
        "asset": "Operative (Kestrel)",
        "total_entries": len(manifest_entries),
        "motion_entries": sum(1 for e in manifest_entries if e["form"] != "pose"),
        "static_pose_entries": sum(1 for e in manifest_entries if e["form"] == "pose"),
        "sample_rate_fps": 30,
        "aim_grid_conventions": {
            "yaw_degrees": [-60, 0, 60],
            "yaw_sign": "negative = aim left (+X Blender), positive = aim right (-X Blender)",
            "pitch_degrees": [-35, 0, 35],
            "pitch_sign": "negative = aim down (-Z), positive = aim up (+Z)",
        },
        "root_motion_policy": {
            "in_place": "root bone fixed at (0,0,0); capsule locomotion driven by Unreal CharacterMovementComponent",
            "root_motion": "dash_f/b/l/r translate root bone by 200 cm horizontally; EnableRootMotion=true drives capsule directly",
        },
        "animations": manifest_entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {MANIFEST_PATH} ({len(manifest_entries)} entries)")


if __name__ == "__main__":
    main()
