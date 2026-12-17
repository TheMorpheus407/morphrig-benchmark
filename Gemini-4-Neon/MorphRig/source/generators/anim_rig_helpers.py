#!/usr/bin/env python3
"""Reusable world-space posing, biomechanics, 8-dir gait, spring secondary motion,
and Blender 5.1 Slotted Action authoring & DEF baking helpers for MorphRig."""

import math
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

from rig_schema import (
    ANKLE_L, ANKLE_R, ELBOW_L, ELBOW_R, EXPRESSION_PRESETS,
    FACIAL_SHAPE_KEYS, CORRECTIVE_SHAPE_KEYS, SHOULDER_L, SHOULDER_R,
    WRIST_L, WRIST_R, build_def_bone_specs,
)

DEF_BONE_NAMES = [b["name"] for b in build_def_bone_specs()]


# =============================================================================
# Smooth Math & Easing Helpers
# =============================================================================

def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else (hi if x > hi else x)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smootherstep(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def ease_out_pow(t: float, p: float = 2.4) -> float:
    t = clamp(t, 0.0, 1.0)
    return 1.0 - ((1.0 - t) ** p)


def bell(t: float, center: float, width: float) -> float:
    """Smooth raised-cosine bell peaking at 1.0 at center with support [center-width, center+width]."""
    d = abs(t - center) / max(1e-5, width)
    if d >= 1.0:
        return 0.0
    return 0.5 * (1.0 + math.cos(d * math.pi))


def window_blend(t: float, t0: float, t1: float, ramp: float = 0.12) -> float:
    """Smooth plateau [t0, t1] with cosine ramps."""
    if t <= t0 - ramp or t >= t1 + ramp:
        return 0.0
    if t < t0:
        return smoothstep((t - (t0 - ramp)) / max(1e-5, ramp))
    if t > t1:
        return 1.0 - smoothstep((t - t1) / max(1e-5, ramp))
    return 1.0


# =============================================================================
# World-Space Control Rig Posing API (Zero Local-Axis Sign Confusion!)
# =============================================================================

class RigPoser:
    """Clean high-level animator interface over Operative's Blender Control Rig."""

    def __init__(self, arm_obj: bpy.types.Object, lod0_obj: bpy.types.Object):
        self.arm = arm_obj
        self.lod0 = lod0_obj
        self.pb = arm_obj.pose.bones
        self.bones = arm_obj.data.bones
        self._rest_rot_inv: dict[str, Matrix] = {}
        self._rest_head: dict[str, Vector] = {}
        for b in self.bones:
            self._rest_rot_inv[b.name] = b.matrix_local.to_3x3().inverted()
            self._rest_head[b.name] = b.head_local.copy()
        self.ctrl_bones = [
            b.name for b in self.bones
            if b.name.startswith("ctrl_")
        ]
        self.switch_props = [
            "ik_fk_arm_l", "ik_fk_arm_r", "ik_fk_leg_l", "ik_fk_leg_r",
            "look_at_eyes", "look_at_head",
            "hand_curl_l", "hand_spread_l", "hand_curl_r", "hand_spread_r",
            "blade_extend",
            "cell_attach_emitter", "cell_attach_hand_l",
            "beacon_attach_hip", "beacon_attach_hand_l",
        ]

    def reset(self) -> None:
        for bn in self.ctrl_bones:
            p = self.pb[bn]
            p.location = (0.0, 0.0, 0.0)
            p.rotation_euler = (0.0, 0.0, 0.0)
            p.scale = (1.0, 1.0, 1.0)
        cp = self.pb["ctrl_pelvis"]
        cp["ik_fk_arm_l"] = 1.0   # Default IK arms for crisp world-space aiming & prop contact!
        cp["ik_fk_arm_r"] = 1.0
        cp["ik_fk_leg_l"] = 1.0   # Default IK legs for zero-slide planted feet!
        cp["ik_fk_leg_r"] = 1.0
        cp["look_at_eyes"] = 0.85
        cp["look_at_head"] = 0.15
        cp["hand_curl_l"] = 0.12
        cp["hand_spread_l"] = 0.0
        cp["hand_curl_r"] = 0.12
        cp["hand_spread_r"] = 0.0
        cp["blade_extend"] = 0.0
        cp["cell_attach_emitter"] = 1.0
        cp["cell_attach_hand_l"] = 0.0
        cp["beacon_attach_hip"] = 1.0
        cp["beacon_attach_hand_l"] = 0.0
        self.clear_face()

    def clear_face(self) -> None:
        if not self.lod0.data.shape_keys:
            return
        for kb in self.lod0.data.shape_keys.key_blocks:
            if kb.name != "Basis" and not kb.name.startswith("corr_"):
                kb.value = 0.0

    def set_face_preset(self, preset_name: str, weight: float = 1.0, additive: bool = False) -> None:
        if not additive:
            self.clear_face()
        vals = EXPRESSION_PRESETS.get(preset_name, {})
        kbs = self.lod0.data.shape_keys.key_blocks
        for k, v in vals.items():
            if k in kbs:
                if additive:
                    kbs[k].value = clamp(kbs[k].value + v * weight, 0.0, 1.0)
                else:
                    kbs[k].value = clamp(v * weight, 0.0, 1.0)

    def set_shape(self, name: str, val: float) -> None:
        kbs = self.lod0.data.shape_keys.key_blocks
        if name in kbs:
            kbs[name].value = clamp(val, 0.0, 1.0)

    def prop(self, name: str, val: float) -> None:
        self.pb["ctrl_pelvis"][name] = float(val)
        self.arm.update_tag()

    def move_world_delta(self, bname: str, dx: float, dy: float, dz: float) -> None:
        """Translate a root-level control bone by (dx, dy, dz) in world/character space."""
        self.pb[bname].location = self._rest_rot_inv[bname] @ Vector((dx, dy, dz))

    def move_world_pos(self, bname: str, x: float, y: float, z: float) -> None:
        """Place a root-level control bone's head at exact world position (x, y, z)."""
        d = Vector((x, y, z)) - self._rest_head[bname]
        self.move_world_delta(bname, d.x, d.y, d.z)

    def rot_world_deg(self, bname: str, pitch_x: float = 0.0, roll_y: float = 0.0, yaw_z: float = 0.0) -> None:
        """Apply intuitive character-space Euler rotation (degrees) cleanly into bone local frame:
        pitch_x (+ = lean forward / bow toward -Y; - = lean back)
        roll_y  (+ = bank/tilt right toward -X; - = bank left)
        yaw_z   (+ = turn left / CCW looking from +Z; - = turn right)
        """
        # World rotation matrix: Pitch around -X? Wait: in Right-Handed +X=Left, -Y=Front, +Z=Up:
        # Rotating a vector (0, 0, +1) around +X by +theta gives (0, -sin, cos) -> tilts FORWARD (-Y)! YES!
        # Rotating (0, -1, 0) around +Z by +theta gives (+sin, -cos, 0) -> turns toward +X (LEFT)! YES!
        # Rotating (0, 0, +1) around +Y by +theta gives (+sin, 0, cos) -> tilts toward +X (LEFT), so negate for right-bank!
        w_rot = (
            Matrix.Rotation(math.radians(yaw_z), 3, "Z")
            @ Matrix.Rotation(math.radians(pitch_x), 3, "X")
            @ Matrix.Rotation(math.radians(-roll_y), 3, "Y")
        )
        rest_3 = self.bones[bname].matrix_local.to_3x3()
        local_3 = rest_3.inverted() @ w_rot @ rest_3
        self.pb[bname].rotation_euler = local_3.to_euler("XYZ")

    def set_hand_ik(self, side: str, pos: tuple[float, float, float],
                    pole: tuple[float, float, float] | None = None,
                    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
                    curl: float | None = None,
                    aim_dir: tuple[float, float, float] | None = None) -> None:
        """Position IK hand cleanly and orient wrist naturally straight along forearm/aim_dir (zero wrist droop!)."""
        self.prop(f"ik_fk_arm_{side}", 1.0)
        bname = f"ctrl_hand_ik_{side}"
        self.move_world_pos(bname, *pos)
        if pole is not None:
            self.move_world_pos(f"ctrl_elbow_pole_{side}", *pole)

        # Compute clean natural wrist orientation aligning hand +Y axis smoothly along aim_dir (or forearm direction)!
        if aim_dir is not None:
            fwd = Vector(aim_dir).normalized()
        elif pole is not None:
            # Approximate forearm vector from elbow pole hint toward hand position
            p_h = Vector(pos)
            p_p = Vector(pole)
            est_el = p_h.lerp(p_p, 0.45)
            fwd = (p_h - est_el)
            fwd = fwd.normalized() if fwd.length > 1e-4 else Vector((0.0, -1.0, 0.0))
        else:
            fwd = Vector((0.0, -1.0, 0.0))

        # Construct orthonormal world basis matching hand bone rest convention:
        # In rest pose, hand bone's local +Y points along arm (wrist -> fingers), dorsal is +Z-ish!
        rest_mat = self.bones[bname].matrix_local.to_3x3()
        rest_y = (rest_mat @ Vector((0.0, 1.0, 0.0))).normalized()
        # Shortest-arc rotation from rest hand direction to desired forearm/aim direction!
        align_q = rest_y.rotation_difference(fwd)
        # Keep palm naturally oriented (prevent awkward wrist flip by aligning dorsal toward +Z / outward)
        dorsal_cur = align_q @ (rest_mat @ Vector((0.0, 0.0, 1.0)))
        desired_up = Vector((0.35 if side == "l" else -0.35, 0.0, 0.94)).normalized()
        d_proj = dorsal_cur - fwd * dorsal_cur.dot(fwd)
        u_proj = desired_up - fwd * desired_up.dot(fwd)
        if d_proj.length > 1e-4 and u_proj.length > 1e-4:
            twist_q = d_proj.normalized().rotation_difference(u_proj.normalized())
            align_q = twist_q @ align_q

        # Apply subtle optional extra wrist Euler tweak on top of natural forearm alignment
        extra_q = (
            Matrix.Rotation(math.radians(rot_deg[2] * 0.25), 3, "Z")
            @ Matrix.Rotation(math.radians(rot_deg[0] * 0.35), 3, "X")
            @ Matrix.Rotation(math.radians(-rot_deg[1] * 0.35), 3, "Y")
        ).to_quaternion()
        w_rot = (extra_q @ align_q).to_matrix()
        local_3 = rest_mat.inverted() @ w_rot @ rest_mat
        self.pb[bname].rotation_euler = local_3.to_euler("XYZ")

        if curl is not None:
            self.prop(f"hand_curl_{side}", curl)

    def set_foot_ik(self, side: str, pos: tuple[float, float, float],
                    yaw_deg: float = 0.0, pitch_deg: float = 0.0, roll_deg: float = 0.0,
                    foot_roll_deg: float = 0.0,
                    knee_pole: tuple[float, float, float] | None = None) -> None:
        self.prop(f"ik_fk_leg_{side}", 1.0)
        self.move_world_pos(f"ctrl_foot_ik_{side}", *pos)
        self.rot_world_deg(f"ctrl_foot_ik_{side}", pitch_deg, roll_deg, yaw_deg)
        self.pb[f"ctrl_foot_roll_{side}"].rotation_euler = (math.radians(foot_roll_deg), 0.0, 0.0)
        if knee_pole is not None:
            self.move_world_pos(f"ctrl_knee_pole_{side}", *knee_pole)

    def set_spine(self, pitch: float = 0.0, roll: float = 0.0, yaw: float = 0.0) -> None:
        """Distribute smooth organic spine bending across spine_01, spine_02, spine_03."""
        self.rot_world_deg("ctrl_spine_01", pitch * 0.34, roll * 0.34, yaw * 0.30)
        self.rot_world_deg("ctrl_spine_02", pitch * 0.36, roll * 0.36, yaw * 0.38)
        self.rot_world_deg("ctrl_spine_03", pitch * 0.30, roll * 0.30, yaw * 0.32)

    def set_neck_head(self, pitch: float = 0.0, roll: float = 0.0, yaw: float = 0.0) -> None:
        self.rot_world_deg("ctrl_neck_01", pitch * 0.25, roll * 0.25, yaw * 0.25)
        self.rot_world_deg("ctrl_neck_02", pitch * 0.25, roll * 0.25, yaw * 0.25)
        self.rot_world_deg("ctrl_head",    pitch * 0.50, roll * 0.50, yaw * 0.50)

    def set_look_at(self, x: float, y: float, z: float, eye_w: float = 0.85, head_w: float = 0.15) -> None:
        self.move_world_pos("ctrl_look_at", x, y, z)
        self.prop("look_at_eyes", eye_w)
        self.prop("look_at_head", head_w)

    def set_combat_ready_stance(self, breath: float = 0.0, blade: float = 0.0) -> None:
        """Signature athletic cyberpunk Operative ready stance (used as base for combat, casts, idles, transitions!)."""
        self.reset()
        self.move_world_delta("ctrl_pelvis", -0.01, 0.015, -0.042 + breath * 0.009)
        self.rot_world_deg("ctrl_pelvis", 4.0, 0.0, -10.0)
        self.set_spine(6.0 - breath * 2.0, 0.0, 10.0)
        self.set_neck_head(-5.0, 0.0, 2.0)

        # Planted athletic split stance (Z=0.000!)
        self.set_foot_ik("l", (0.145, -0.105, 0.0), yaw_deg=10.0, knee_pole=(0.20, -0.58, 0.48))
        self.set_foot_ik("r", (-0.155, 0.115, 0.0), yaw_deg=-18.0, knee_pole=(-0.22, -0.42, 0.48))

        # Left organic guard arm + Right cybernetic emitter arm poised forward!
        self.set_hand_ik("l", (0.26, -0.26, 1.18 + breath * 0.015), pole=(0.44, 0.18, 1.18), rot_deg=(12.0, -25.0, -35.0), curl=0.22)
        self.set_hand_ik("r", (-0.24, -0.34, 1.24 + breath * 0.015), pole=(-0.44, 0.14, 1.16), rot_deg=(8.0, 15.0, 58.0), curl=0.35)
        self.prop("blade_extend", blade)
        self.set_face_preset("focus", 0.55)

    def set_relaxed_stance(self, breath: float = 0.0, weight_shift: float = 0.0) -> None:
        """Relaxed attentive standing stance (used for idle_relaxed, greet, dialogue)."""
        self.reset()
        self.move_world_delta("ctrl_pelvis", weight_shift * 0.028, 0.005, -0.015 + breath * 0.008)
        self.rot_world_deg("ctrl_pelvis", 1.5, -weight_shift * 2.5, -4.0 + weight_shift * 3.0)
        self.set_spine(2.0 - breath * 1.8, weight_shift * 2.2, 4.0 - weight_shift * 2.5)
        self.set_neck_head(-1.5, -weight_shift * 1.5, 0.0)

        self.set_foot_ik("l", (0.125, -0.035, 0.0), yaw_deg=8.0, knee_pole=(0.15, -0.55, 0.49))
        self.set_foot_ik("r", (-0.125, 0.045, 0.0), yaw_deg=-12.0, knee_pole=(-0.15, -0.48, 0.49))

        # Relaxed arms hanging naturally with slight bend at elbows
        self.set_hand_ik("l", (0.255, -0.055, 0.94 + breath * 0.010), pole=(0.34, 0.25, 1.15), rot_deg=(0.0, 0.0, 0.0), curl=0.18)
        self.set_hand_ik("r", (-0.255, -0.065, 0.95 + breath * 0.010), pole=(-0.34, 0.25, 1.15), rot_deg=(0.0, 0.0, 0.0), curl=0.22)
        self.prop("blade_extend", 0.0)


# =============================================================================
# True 8-Directional Gait Engine (Walk 150 cm/s, Run 400 cm/s, Sprint 650 cm/s)
# =============================================================================

def eval_directional_gait(poser: RigPoser, dir_deg: float, speed_mode: str, phase: float) -> None:
    """Evaluate one biomechanically accurate locomotion frame at phase in [0, 1).
    dir_deg: 0=F(-Y), -45=FL, -90=L(+X), -135=BL, 180=B(+Y), +135=BR, +90=R(-X), +45=FR.
    Character ALWAYS keeps facing forward (-Y) with independent lower-body stride orientation!
    """
    poser.reset()
    rad = math.radians(dir_deg)
    # Unit travel direction vector in Blender XY (0 deg -> -Y forward, -90 deg -> +X left, +90 deg -> -X right)
    mv_x = -math.sin(rad)
    mv_y = -math.cos(rad)

    is_sprint = (speed_mode == "sprint")
    is_run = (speed_mode == "run")

    # Biomechanical stride parameters scaled to nominal speeds (150 / 400 / 650 cm/s)
    if is_sprint:
        stride_half = 0.62
        lift_h = 0.24
        stance_frac = 0.34  # flight phase!
        base_pelvis_z = -0.105
        bounce_amp = 0.058
        lean_fwd = 22.0
        arm_swing = 0.42
    elif is_run:
        stride_half = 0.46
        lift_h = 0.17
        stance_frac = 0.40
        base_pelvis_z = -0.075
        bounce_amp = 0.045
        lean_fwd = 13.0
        arm_swing = 0.28
    else:  # walk
        stride_half = 0.33
        lift_h = 0.085
        stance_frac = 0.56  # double support!
        base_pelvis_z = -0.032
        bounce_amp = 0.022
        lean_fwd = 5.0
        arm_swing = 0.14

    # Reduce stride length slightly on pure lateral/backward gaits so hips never hyperextend
    fwd_comp = -mv_y   # +1 forward, -1 backward
    lat_comp = mv_x    # +1 left, -1 right
    dir_scale = 0.78 + 0.22 * max(0.0, fwd_comp)
    if fwd_comp < -0.5:
        dir_scale = 0.80
    stride_half *= dir_scale

    # Pelvis yaw turns subtly toward diagonal travel while upper spine counter-twists cleanly back to 0 deg facing!
    if abs(dir_deg) <= 60.0:
        pelvis_base_yaw = -dir_deg * 0.52
    elif abs(dir_deg) >= 120.0:
        # Backward diagonal: turn pelvis slightly opposite so legs trail cleanly
        back_off = ((dir_deg + 180.0 + 180.0) % 360.0) - 180.0
        pelvis_base_yaw = back_off * 0.45
    else:
        # Pure strafe (-90 L or +90 R)
        pelvis_base_yaw = 24.0 if dir_deg < 0 else -24.0

    # Double-frequency vertical COM bob + single-frequency lateral hip sway over stance foot
    bob = -bounce_amp * math.cos(phase * 4.0 * math.pi)
    sway_lat = (0.028 if not is_run else 0.022) * math.sin(phase * 2.0 * math.pi)
    hip_twist = (9.0 if not is_sprint else 15.0) * math.sin(phase * 2.0 * math.pi)

    # Lean subtly into actual travel direction (forward lean when running F, slight lean back-counter when running B!)
    pitch_lean = lean_fwd * (0.35 + 0.65 * max(0.0, fwd_comp))
    if fwd_comp < -0.3:
        pitch_lean = 6.0 if not is_run else 10.0  # slight athletic forward crouch even when running backward!
    roll_lean = -lat_comp * (4.0 if not is_run else 9.0)

    poser.move_world_delta("ctrl_pelvis", sway_lat * 0.8, 0.015, base_pelvis_z + bob)
    poser.rot_world_deg("ctrl_pelvis", pitch_lean * 0.35, roll_lean * 0.4, pelvis_base_yaw + hip_twist)
    # Counter-rotate spine so chest & head stay solidly aimed forward (-Y)!
    poser.set_spine(pitch_lean * 0.65, roll_lean * 0.6, -pelvis_base_yaw - hip_twist * 1.15)
    poser.set_neck_head(-pitch_lean * 0.70, -roll_lean * 0.5, 0.0)

    # Evaluate Left (phase + 0.5) & Right (phase) foot trajectories with ZERO ground penetration!
    for side, sgn, f_phase in [("r", -1.0, phase % 1.0), ("l", 1.0, (phase + 0.5) % 1.0)]:
        # Stance window: [0, stance_frac] -> foot travels linearly backward relative to travel direction AT Z = 0.000!
        # Swing window:  [stance_frac, 1.0] -> smooth arc forward with knee lift!
        if f_phase < stance_frac:
            u = f_phase / stance_frac  # 0 = strike, 1 = push-off
            along = lerp(stride_half, -stride_half, u)
            fz = 0.0
            # Heel strike (-18 deg) -> flat (0 deg) -> ball push-off (+34 deg)!
            if fwd_comp >= -0.25:
                if u < 0.20:
                    froll = lerp(-18.0 if not is_sprint else -10.0, 0.0, u / 0.20)
                elif u > 0.68:
                    froll = lerp(0.0, 36.0 if not is_sprint else 46.0, (u - 0.68) / 0.32)
                else:
                    froll = 0.0
            else:
                # Backward gait: toe-first landing (+20 deg) -> flat -> heel release (-10 deg)!
                if u < 0.25:
                    froll = lerp(22.0, 0.0, u / 0.25)
                elif u > 0.72:
                    froll = lerp(0.0, -14.0, (u - 0.72) / 0.28)
                else:
                    froll = 0.0
        else:
            u = (f_phase - stance_frac) / (1.0 - stance_frac)  # 0 = toe-off, 1 = next strike
            along = lerp(-stride_half, stride_half, smootherstep(u))
            fz = lift_h * (math.sin(u * math.pi) ** 1.25)
            froll = lerp(32.0, -16.0, smoothstep(u)) if fwd_comp >= -0.25 else lerp(-10.0, 18.0, smoothstep(u))

        # Prevent leg-crossing collision on pure lateral strafes by staggering Y track cleanly!
        base_x = 0.125 * sgn
        base_y = (-0.045 if sgn > 0 else 0.045) * abs(lat_comp)
        fx = base_x + mv_x * along
        fy = base_y + mv_y * along

        # Slight clearance bump if lateral travel pulls foot near midline
        if abs(lat_comp) > 0.5 and f_phase >= stance_frac:
            fz += 0.03 * math.sin(u * math.pi)

        foot_yaw = pelvis_base_yaw * 0.65 + (6.0 * sgn)
        kp_x = fx + 0.06 * sgn + mv_x * 0.10
        kp_y = fy - 0.50
        kp_z = 0.48 + fz * 0.45
        poser.set_foot_ik(side, (fx, fy, fz), yaw_deg=foot_yaw, foot_roll_deg=froll, knee_pole=(kp_x, kp_y, kp_z))

    # Athletic Arms: pumping sprint vs combat-ready locomotion!
    s_l = math.sin((phase) * 2.0 * math.pi)       # Left arm forward when right leg forward!
    s_r = math.sin((phase + 0.5) * 2.0 * math.pi)
    if is_sprint:
        # Full-effort aggressive forward sprint pumping (distinct from walk/run!)
        poser.set_hand_ik("l", (0.28, -0.26 - s_l * arm_swing, 1.12 + max(0.0, s_l) * 0.16),
                          pole=(0.48, 0.24 - s_l * 0.18, 1.08), rot_deg=(20.0, -20.0, -35.0), curl=0.72)
        poser.set_hand_ik("r", (-0.28, -0.26 - s_r * arm_swing, 1.12 + max(0.0, s_r) * 0.16),
                          pole=(-0.48, 0.24 - s_r * 0.18, 1.08), rot_deg=(20.0, 20.0, 35.0), curl=0.72)
        poser.set_face_preset("focus", 0.85)
    else:
        # Keep right cyber-emitter arm ready for upper-body aim/fire layering while swinging naturally!
        poser.set_hand_ik("l", (0.27, -0.22 - s_l * arm_swing, 1.13 + bob * 0.6 + max(0.0, s_l) * 0.06),
                          pole=(0.45, 0.20, 1.14), rot_deg=(12.0, -20.0, -28.0), curl=0.30)
        poser.set_hand_ik("r", (-0.25, -0.30 - s_r * arm_swing * 0.55, 1.20 + bob * 0.6),
                          pole=(-0.44, 0.16, 1.14), rot_deg=(8.0, 12.0, 52.0), curl=0.38)
        poser.set_face_preset("focus", 0.45)


# =============================================================================
# Reproducible Damped-Spring Secondary Motion Solver (Hair Fringe + Neural Cable)
# =============================================================================

def solve_secondary_motion_for_clip(
    arm_obj: bpy.types.Object,
    ctrl_frames: list[dict],
    is_loop: bool,
    fps: float = 30.0,
) -> list[dict]:
    """Given evaluated world head & spine_03 positions per frame, compute smooth, stable,
    damped-spring local rotations for ctrl_sec_hair_01..03 and ctrl_sec_cable_01..04.
    Loop clips run 2 warm-up cycles so frame 0 == frame N with zero seam pop!
    """
    n = len(ctrl_frames)
    if n <= 2:
        return [{} for _ in range(n)]

    dt = 1.0 / fps
    # Simulate 2 independent 2D damped-oscillator pendulums (pitch X, lateral Z) driven by anchor acceleration
    def sim_chain(anchor_key: str, n_links: int, stiffness: float, damping: float, gain: float, max_rad: float):
        # Extract world anchor positions
        pts = [Vector(f[anchor_key]) for f in ctrl_frames]
        # Compute per-frame accelerations (wrap cleanly if loop)
        accs = []
        for i in range(n):
            ip = (i - 1) % n if is_loop else max(0, i - 1)
            inext = (i + 1) % n if is_loop else min(n - 1, i + 1)
            a = (pts[inext] - 2.0 * pts[i] + pts[ip]) / (dt * dt)
            # Clamp extreme teleport impulses
            if a.length > 35.0:
                a = a.normalized() * 35.0
            accs.append(a)

        # Integrate state (ax, az) and velocity (vx, vz) for each chain link with phase lag
        out_links = [[(0.0, 0.0) for _ in range(n_links)] for _ in range(n)]
        cycles = 3 if is_loop else 1
        for k in range(n_links):
            ang_x, ang_z = 0.0, 0.0
            vel_x, vel_z = 0.0, 0.0
            stiff_k = stiffness * (0.85 ** k)
            damp_k = damping * (0.92 ** k)
            gain_k = gain * (1.0 + 0.28 * k)
            for cyc in range(cycles):
                for i in range(n):
                    a = accs[i]
                    # Inertial drag opposes anchor acceleration (-a.y -> pitch X, -a.x -> swing Z)
                    fx = -a.y * gain_k - stiff_k * ang_x - damp_k * vel_x
                    fz = -a.x * gain_k - stiff_k * ang_z - damp_k * vel_z
                    vel_x += fx * dt
                    vel_z += fz * dt
                    ang_x = clamp(ang_x + vel_x * dt, -max_rad, max_rad)
                    ang_z = clamp(ang_z + vel_z * dt, -max_rad, max_rad)
                    if cyc == cycles - 1:
                        out_links[i][k] = (ang_x, ang_z)
        return out_links

    hair_sim = sim_chain("head_pos", 3, stiffness=42.0, damping=9.5, gain=0.055, max_rad=math.radians(22.0))
    cable_sim = sim_chain("chest_pos", 4, stiffness=32.0, damping=7.8, gain=0.075, max_rad=math.radians(26.0))

    result = []
    for i in range(n):
        d = {}
        for k in range(3):
            ax, az = hair_sim[i][k]
            d[f"ctrl_sec_hair_0{k+1}"] = (ax, 0.0, az)
        for k in range(4):
            ax, az = cable_sim[i][k]
            d[f"ctrl_sec_cable_0{k+1}"] = (ax, 0.0, az)
        result.append(d)
    return result


# =============================================================================
# Blender 5.1 Slotted Action Creation & Direct DEF + Shape-Key Baking
# =============================================================================

def create_slotted_action(name: str, arm_obj: bpy.types.Object, lod0_obj: bpy.types.Object | None = None):
    """Create a Blender 5.1 Slotted Action with an OBJECT slot for Armature and optional KEY slot for Shape Keys."""
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm_slot = act.slots.new(id_type="OBJECT", name=arm_obj.name)
    key_slot = None
    if lod0_obj and lod0_obj.data.shape_keys:
        key_slot = act.slots.new(id_type="KEY", name=lod0_obj.data.shape_keys.name)
    return act, arm_slot, key_slot


def bind_action_to_rig(act, arm_slot, key_slot, arm_obj, lod0_obj):
    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    arm_obj.animation_data.action = act
    arm_obj.animation_data.action_slot = arm_slot
    if key_slot and lod0_obj and lod0_obj.data.shape_keys:
        sk_id = lod0_obj.data.shape_keys
        if not sk_id.animation_data:
            sk_id.animation_data_create()
        sk_id.animation_data.action = act
        sk_id.animation_data.action_slot = key_slot


def write_fcurve_samples(act, datablock, data_path: str, index: int, frame_vals: list[tuple[int, float]]) -> None:
    """Fast bulk-write of frame samples into a Blender 5.1 Slotted Action FCurve."""
    fc = act.fcurve_ensure_for_datablock(datablock, data_path, index=index)
    n = len(frame_vals)
    fc.keyframe_points.add(n)
    flat = []
    for f, v in frame_vals:
        flat.append(float(f))
        flat.append(float(v))
    fc.keyframe_points.foreach_set("co", flat)
    fc.update()


def record_clip_ctrl_and_bake_def(
    poser: RigPoser,
    clip_id: str,
    n_frames: int,
    is_loop: bool,
    markers: list[tuple[int, str, str]],
    eval_frame_fn,
    is_additive: bool = False,
) -> tuple[bpy.types.Action, bpy.types.Action]:
    """Evaluate eval_frame_fn(poser, frame_idx, n_frames) for frame 0..n_frames:
    1) Pass 1: evaluate body/face/props per frame, capture anchor positions for secondary motion.
    2) Pass 2: run reproducible damped-spring secondary motion solver, write editable CTRL_<clip_id> action,
               AND capture exact evaluated local-to-parent DEF transforms (loc, quat, scale) + Shape Key values!
    3) Write clean baked DEF + Shape-Key Slotted Action '<clip_id>' with pose markers!
    Returns (ctrl_action, def_action).
    """
    arm = poser.arm
    lod0 = poser.lod0
    sk_id = lod0.data.shape_keys
    pb = arm.pose.bones
    bones = arm.data.bones

    # Precompute DEF bone rest matrices relative to parent for exact local matrix decomposition!
    def_parent_names = {bn: (bones[bn].parent.name if bones[bn].parent else None) for bn in DEF_BONE_NAMES}
    def_rest_rel_inv: dict[str, Matrix] = {}
    for bn in DEF_BONE_NAMES:
        b = bones[bn]
        if b.parent:
            rest_rel = b.parent.matrix_local.inverted() @ b.matrix_local
        else:
            rest_rel = b.matrix_local.copy()
        def_rest_rel_inv[bn] = rest_rel.inverted()

    # Detach active actions while evaluating live pose
    if arm.animation_data:
        arm.animation_data.action = None
    if sk_id and sk_id.animation_data:
        sk_id.animation_data.action = None

    # --- Pass 1: Sample anchor trajectory for secondary motion ---
    anchor_samples = []
    for f in range(n_frames + 1):
        eval_frame_fn(poser, f, n_frames)
        bpy.context.view_layer.update()
        anchor_samples.append({
            "head_pos": pb["head"].head.copy(),
            "chest_pos": pb["spine_03"].head.copy(),
        })

    sec_rotations = solve_secondary_motion_for_clip(arm, anchor_samples, is_loop=is_loop, fps=30.0)

    # --- Pass 2: Evaluate final pose with secondary motion & record BOTH CTRL curves and DEF baked transforms! ---
    # Track only CTRL bones/props/shape-keys that are non-default to keep Operative.blend super clean & fast!
    ctrl_loc: dict[str, list[tuple[int, Vector]]] = {bn: [] for bn in poser.ctrl_bones}
    ctrl_rot: dict[str, list[tuple[int, Euler]]] = {bn: [] for bn in poser.ctrl_bones}
    ctrl_props: dict[str, list[tuple[int, float]]] = {pn: [] for pn in poser.switch_props}

    def_loc: dict[str, list[tuple[int, Vector]]] = {bn: [] for bn in DEF_BONE_NAMES}
    def_quat: dict[str, list[tuple[int, Quaternion]]] = {bn: [] for bn in DEF_BONE_NAMES}
    prev_quat: dict[str, Quaternion | None] = {bn: None for bn in DEF_BONE_NAMES}

    all_sk_names = [kb.name for kb in sk_id.key_blocks if kb.name != "Basis"]
    sk_vals: dict[str, list[tuple[int, float]]] = {kn: [] for kn in all_sk_names}

    for f in range(n_frames + 1):
        eval_frame_fn(poser, f, n_frames)
        # Apply solved secondary motion cleanly onto CTRL secondary bones (unless additive hit clip!)
        if not is_additive:
            for sbn, (rx, ry, rz) in sec_rotations[f].items():
                pb[sbn].rotation_euler = (rx, ry, rz)
        bpy.context.view_layer.update()

        # Record CTRL state
        for bn in poser.ctrl_bones:
            ctrl_loc[bn].append((f, pb[bn].location.copy()))
            ctrl_rot[bn].append((f, pb[bn].rotation_euler.copy()))
        cp = pb["ctrl_pelvis"]
        for pn in poser.switch_props:
            ctrl_props[pn].append((f, float(cp[pn])))

        # Record exact evaluated DEF bone local-to-rest transforms (ready for constraint-free FBX export!)
        eval_mats = {bn: pb[bn].matrix.copy() for bn in DEF_BONE_NAMES}
        for bn in DEF_BONE_NAMES:
            p_name = def_parent_names[bn]
            if p_name:
                rel_mat = eval_mats[p_name].inverted() @ eval_mats[bn]
            else:
                rel_mat = eval_mats[bn]
            # Matrix relative to rest pose = rest_rel_inv @ rel_mat -> exact pose_bone.matrix_basis!
            basis_mat = def_rest_rel_inv[bn] @ rel_mat
            loc, quat, _scl = basis_mat.decompose()
            # Ensure hemisphere continuity (prevent quaternion double-cover flip jitter!)
            pq = prev_quat[bn]
            if pq is not None and quat.dot(pq) < 0.0:
                quat = -quat
            prev_quat[bn] = quat
            def_loc[bn].append((f, loc))
            def_quat[bn].append((f, quat))

        # Record evaluated Shape Keys (both facial morphs AND angle-driven body correctives!)
        # Note: read evaluated depsgraph values so corrective drivers are baked into export clips!
        deps = bpy.context.evaluated_depsgraph_get()
        eval_lod0 = lod0.evaluated_get(deps)
        eval_kbs = eval_lod0.data.shape_keys.key_blocks
        for kn in all_sk_names:
            sk_vals[kn].append((f, float(eval_kbs[kn].value)))

    # --- Build Editable Control-Rig Action: CTRL_<clip_id> ---
    ctrl_act, ctrl_arm_slot, ctrl_key_slot = create_slotted_action(f"CTRL_{clip_id}", arm, lod0)
    ctrl_act.use_frame_range = True
    ctrl_act.frame_start = 0.0
    ctrl_act.frame_end = float(n_frames)
    ctrl_act.use_cyclic = is_loop
    bind_action_to_rig(ctrl_act, ctrl_arm_slot, ctrl_key_slot, arm, lod0)

    for bn in poser.ctrl_bones:
        # Only write channels that actually move (keeps .blend lightweight & clean for animators!)
        locs = ctrl_loc[bn]
        if any(v.length > 1e-5 for _, v in locs):
            for ax in range(3):
                write_fcurve_samples(ctrl_act, arm, f'pose.bones["{bn}"].location', ax, [(f, v[ax]) for f, v in locs])
        rots = ctrl_rot[bn]
        if any(abs(e[0]) + abs(e[1]) + abs(e[2]) > 1e-5 for _, e in rots):
            for ax in range(3):
                write_fcurve_samples(ctrl_act, arm, f'pose.bones["{bn}"].rotation_euler', ax, [(f, e[ax]) for f, e in rots])
    for pn in poser.switch_props:
        pvals = ctrl_props[pn]
        write_fcurve_samples(ctrl_act, arm, f'pose.bones["ctrl_pelvis"]["{pn}"]', 0, pvals)
    for kn in all_sk_names:
        if kn.startswith("corr_"):
            continue  # Driven automatically on CTRL rig!
        vals = sk_vals[kn]
        if any(abs(v) > 1e-4 for _, v in vals):
            write_fcurve_samples(ctrl_act, sk_id, f'key_blocks["{kn}"].value', 0, vals)

    for mf, mname, _mcat in markers:
        pm = ctrl_act.pose_markers.new(mname)
        pm.frame = int(mf)

    # --- Build Baked Export Action: <clip_id> (DEF bones + ALL evaluated Shape Keys!) ---
    def_act, def_arm_slot, def_key_slot = create_slotted_action(clip_id, arm, lod0)
    def_act.use_frame_range = True
    def_act.frame_start = 0.0
    def_act.frame_end = float(n_frames)
    def_act.use_cyclic = is_loop
    bind_action_to_rig(def_act, def_arm_slot, def_key_slot, arm, lod0)

    for bn in DEF_BONE_NAMES:
        locs = def_loc[bn]
        quats = def_quat[bn]
        # Always key root, pelvis, and prop bones' location; key other bones' location only if translated
        if bn in ("root", "pelvis", "prop_blade_r", "prop_power_cell", "prop_beacon") or any(v.length > 1e-4 for _, v in locs):
            for ax in range(3):
                write_fcurve_samples(def_act, arm, f'pose.bones["{bn}"].location', ax, [(f, v[ax]) for f, v in locs])
        # Always key rotation_quaternion on all DEF bones so FBX animation takes are 100% self-contained!
        for ax in range(4):
            write_fcurve_samples(def_act, arm, f'pose.bones["{bn}"].rotation_quaternion', ax, [(f, q[ax]) for f, q in quats])

    for kn in all_sk_names:
        vals = sk_vals[kn]
        if any(abs(v) > 1e-4 for _, v in vals):
            write_fcurve_samples(def_act, sk_id, f'key_blocks["{kn}"].value', 0, vals)
        elif not kn.startswith("corr_"):
            # Explicit 0.0 anchor at start/end so switching actions in Blender/UE never leaks previous speech/expression!
            write_fcurve_samples(def_act, sk_id, f'key_blocks["{kn}"].value', 0, [(0, 0.0), (n_frames, 0.0)])

    for mf, mname, _mcat in markers:
        pm = def_act.pose_markers.new(mname)
        pm.frame = int(mf)

    return ctrl_act, def_act
