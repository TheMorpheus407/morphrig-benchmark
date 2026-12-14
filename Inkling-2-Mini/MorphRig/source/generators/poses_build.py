"""Author all non-gait animations for the Operative (the remaining ~68 entries)."""
import sys
import os
import math
import random

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector, Matrix, Euler, Quaternion

import pose_applier
import clip_builder
import leg_ik
import gait_gen

FPS = 30


def sway(builder, t, **kwargs):
    """Set a pose with simple breathing sway."""
    pose_applier.set_full_pose(builder, kwargs.get("gait", default_gait(0.0)))


def default_gait(phase):
    return gait_gen.gait_state(phase % 1.0, "f", "walk", speed_scale=0.0)


def build_idle(arm, name, duration=3.0, wounded=False, combat=False):
    """Idle cycle with breathing, weight shift."""
    builder = clip_builder.ClipBuilder(arm, duration=duration, fps=FPS, loop=True, name=name)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = builder.n_frames
    scene.frame_set(1)
    n_frames = builder.n_frames

    def pose_fn(f, builder):
        phase = f / n_frames
        t = phase * 2 * math.pi
        # breathing
        breath = math.sin(t * 1.0)  # 1 per cycle? Actually 2 cycles per duration looks natural
        breath = math.sin(t)
        chest_lean = {
            "relaxed": 0.03 + 0.05 * (0.5 + 0.5 * breath),
            "combat": 0.13 + 0.03 * (0.5 + 0.5 * breath),
            "wounded": 0.20 + 0.04 * (0.5 + 0.5 * breath),
        }["combat" if combat else ("wounded" if wounded else "relaxed")]
        # weight shift (pelvis x)
        shift = {
            "relaxed": 0.045 * math.sin(t),
            "combat": 0.0,
            "wounded": -0.02 * math.sin(t * 0.5),
        }["combat" if combat else ("wounded" if wounded else "relaxed")]
        pelvis_z = {
            "relaxed": 0.92 + 0.01 * breath,
            "combat": 0.90 + 0.01 * breath,
            "wounded": 0.895 + 0.01 * breath,
        }["combat" if combat else ("wounded" if wounded else "relaxed")]
        # arms
        if combat:
            upper = (-0.45 + 0.02 * breath, 0, 0)  # arms forward-ish
            lower = (-0.62, 0, 0)
            hand = (-0.20, 0, 0)
            clav_l = (0.12, 0, 0.18)  # shoulders slight back
            clav_r = (0.12, 0, -0.18)
        elif wounded:
            tremble = 0.04 * math.sin(t * 5.0)
            upper = (-0.12 + tremble, 0, 0)
            lower = (-0.22 + tremble, 0, 0)
            hand = (0, 0, 0)
            clav_l = (0, 0, 0)
            clav_r = (0, 0, 0)
        else:
            upper = (-0.05 - 0.02 * breath, 0, 0)
            lower = (-0.30, 0, 0)
            hand = (-0.15, 0, 0)
            clav_l = (0, 0, 0)
            clav_r = (0, 0, 0)
        # head slight sway
        head_yaw = 0.03 * math.sin(t * 0.7 + 0.6)
        head_pitch = -0.02 * breath if not wounded else 0.12  # wounded: head droop
        # feet planted (no gait legs)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, torso_twist=0.0,
                        head_pitch=head_pitch, head_yaw=head_yaw,
                        jaw=0.0,
                        clav_l=clav_l, clav_r=clav_r,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        hand_l=hand, hand_r=hand,
                        thigh_l=(-0.07, 0, 0), thigh_r=(-0.07, 0, 0),
                        shin_l=(0.18, 0, 0), shin_r=(0.18, 0, 0),
                        pelvis_z=(0, 0, pelvis_z))
        builder.arm.pose.bones["pelvis"].location = Vector((shift, pelvis_z - 0.92, 0.0))

    action = builder.build(pose_fn)
    return builder, action


import leg_ik

def set_static_pose(builder, root_yaw=0.0, chest_lean=0.0, torso_twist=0.0,
                    head_pitch=0.0, head_yaw=0.0, head_roll=0.0, jaw=0.0,
                    clav_l=(0,0,0), clav_r=(0,0,0),
                    upper_arm_l=(0,0,0), upper_arm_r=(0,0,0),
                    lower_arm_l=(0,0,0), lower_arm_r=(0,0,0),
                    hand_l=(0,0,0), hand_r=(0,0,0),
                    foot_l_tilt=0.0, foot_r_tilt=0.0,
                    thigh_l=None, thigh_r=None,
                    shin_l=None, shin_r=None,
                    pelvis_z=None, fingers=None, brow=None, lid=None, eye_yaw=None,
                    root_loc=None, head_pitch_extra=None,
                    leg_ik_mode=False, ankle_offset_l=(0.0, 0.0, 0.10), ankle_offset_r=(0.0, 0.0, 0.10),
                    pelvis_x=0.0, pelvis_y=0.0):
    arm = builder.arm
    root_bone = arm.pose.bones["root"]
    root_bone.rotation_euler = Euler((0, 0, root_yaw), "XYZ")
    if root_loc is not None:
        root_bone.location = root_loc
    else:
        root_bone.location = Vector((0, 0, 0.001))
    pelvis_bone = arm.pose.bones["pelvis"]
    pelvis_bone.rotation_euler = Euler((0, 0, 0), "XYZ")
    # pelvis location in bone's local frame: x = character right, y = character up, z = character forward
    # pelvis_z is the target pelvis rest height (world z) — convert to bob (delta from 0.92)
    if pelvis_z is None:
        target_h = 0.92
    elif isinstance(pelvis_z, (int, float)):
        target_h = pelvis_z
    else:
        target_h = pelvis_z[2] if len(pelvis_z) >= 3 else pelvis_z
    bob = target_h - 0.92
    # forward/back offset (character-forward motion) — in bone-local X/Z
    # pelvis_x: world-character shift in X (right)
    # pelvis_y: forward/back offset (world Y change → local -Z)
    fwd = pelvis_y if pelvis_y is not None else 0.0
    # side_sway (character right = local X)
    pelvis_bone.location = Vector((pelvis_x, bob, -fwd))
    pelvis_loc = pelvis_bone.location.copy()

    builder.set_euler("spine_01", Euler((chest_lean * 0.3, 0, 0), "XYZ"))
    builder.set_euler("spine_02", Euler((chest_lean * 0.6, 0, torso_twist * 0.5), "XYZ"))
    builder.set_euler("chest", Euler((chest_lean, 0, torso_twist), "XYZ"))
    builder.set_euler("neck", Euler((chest_lean * 0.15, 0, 0), "XYZ"))
    hp = head_pitch if head_pitch_extra is None else head_pitch + head_pitch_extra
    builder.set_euler("head", Euler((hp, head_yaw, head_roll), "XYZ"))
    builder.set_euler("jaw", Euler((jaw, 0, 0), "XYZ"))

    builder.set_euler("clavicle_l", Euler(clav_l, "XYZ"))
    builder.set_euler("clavicle_r", Euler(clav_r, "XYZ"))
    builder.set_euler("upper_arm_l", Euler(upper_arm_l, "XYZ"))
    builder.set_euler("upper_arm_r", Euler(upper_arm_r, "XYZ"))
    builder.set_euler("lower_arm_l", Euler(lower_arm_l, "XYZ"))
    builder.set_euler("lower_arm_r", Euler(lower_arm_r, "XYZ"))
    builder.set_euler("hand_l", Euler(hand_l, "XYZ"))
    builder.set_euler("hand_r", Euler(hand_r, "XYZ"))

    if leg_ik_mode:
        # solve leg IK for both legs so feet stay planted
        root_world_offset = root_loc if root_loc is not None else Vector((0, 0, 0))
        # bone-local convention: X=character right(world +X), Y=character up(world +Z), Z=character forward(world -Y)
        # pelvis local location = (side_sway, bob, fwd) — fwd is forward shift in local Z
        # ankle_offset (ax_off[0], ax_off[1], ax_off[2]): world-ish ankle offset
        # (x=lateral, y=world forward, z=world up)
        for side, ax_off, az_off in (("l", ankle_offset_l, 0.10), ("r", ankle_offset_r, 0.10)):
            side_x = -0.115 if side == "l" else 0.115
            # world pelvis position = (pelvis_loc_x, -pelvis_loc_z, 0.92 + pelvis_loc_y)
            # root motion in bone-local root frame is applied as translation
            root_world_y = -(root_world_offset.z)  # world -Y is character forward
            hip_world = Vector((side_x + root_world_offset.x + pelvis_loc.x,
                                root_world_y + pelvis_loc.z,
                                0.92 + pelvis_loc.y + root_world_offset.y))
            ankle_world = Vector((side_x + root_world_offset.x + pelvis_loc.x + ax_off[0],
                                  root_world_y + pelvis_loc.z + ax_off[1],
                                  ax_off[2] + root_world_offset.y))
            thigh_e, shin_e, foot_e = leg_ik.leg_eulers(hip_world, ankle_world)
            builder.set_euler(f"thigh_{side}", thigh_e)
            builder.set_euler(f"shin_{side}", shin_e)
            tilt = foot_l_tilt if side == "l" else foot_r_tilt
            builder.set_euler(f"foot_{side}", Euler((foot_e.x + tilt, foot_e.y, foot_e.z), "XYZ"))
    else:
        builder.set_euler("thigh_l", Euler(thigh_l or (0, 0, 0), "XYZ"))
        builder.set_euler("thigh_r", Euler(thigh_r or (0, 0, 0), "XYZ"))
        builder.set_euler("shin_l", Euler(shin_l or (0, 0, 0), "XYZ"))
        builder.set_euler("shin_r", Euler(shin_r or (0, 0, 0), "XYZ"))
        builder.set_euler("foot_l", Euler((foot_l_tilt, 0, 0), "XYZ"))
        builder.set_euler("foot_r", Euler((foot_r_tilt, 0, 0), "XYZ"))
    builder.set_euler("toe_l", Euler((0, 0, 0), "XYZ"))
    builder.set_euler("toe_r", Euler((0, 0, 0), "XYZ"))

    if fingers:
        for fname, eulers in fingers.items():
            for idx, e in enumerate(eulers):
                name = f"{fname}_{idx + 1}"
                if arm.pose.bones.get(name):
                    builder.set_euler(name, Euler(e, "XYZ"))
    if brow:
        for side in ("l", "r"):
            b = brow.get(side)
            if b is not None:
                builder.set_euler(f"brow_{side}", Euler(b, "XYZ"))
    if lid:
        for side in ("l", "r"):
            l = lid.get(side)
            if l is not None:
                builder.set_euler(f"lid_{side}", Euler(l, "XYZ"))
    if eye_yaw is not None:
        for side in ("l", "r"):
            builder.set_euler(f"eye_{side}", Euler(eye_yaw, "XYZ"))


def build_clip(arm, name, duration, loop, pose_fn, markers=None, fps=FPS):
    builder = clip_builder.ClipBuilder(arm, duration=duration, fps=fps, loop=loop, markers=markers, name=name)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = builder.n_frames
    scene.frame_set(1)
    action = builder.build(pose_fn)
    return builder, action


def apply_walk_pose(builder, phase, gait_dict):
    """Apply a gait frame (from gait_gen) via set_full_pose."""
    pose_applier.set_full_pose(builder, gait_dict)


def use_gait(builder, phase, dir_code, kind="walk", speed=1.0):
    gait = gait_gen.gait_state(phase, dir_code, kind, speed_scale=speed)
    pose_applier.set_full_pose(builder, gait)


def build_idle_wounded(arm):
    return build_idle(arm, "idle_wounded", duration=3.5, wounded=True)


def build_idle_combat(arm):
    return build_idle(arm, "idle_combat", duration=3.0, combat=True)


def build_idle_relaxed(arm):
    return build_idle(arm, "idle_relaxed", duration=3.0)


def build_start_f(arm):
    dur = 0.7

    def pose_fn(f, builder):
        phase = f / 21.0
        # anticipation (0-0.4): bend knees, slight back lean; take-off (0.4-1): forward lean + foot thrust
        if phase < 0.4:
            s = smoothstep(phase / 0.4)
            chest_lean = lerp(-0.10, -0.03, s)
            thigh_l = thigh_r = (0, 0, 0)
            thigh_l = thigh_r = (-0.3 * s, 0, 0)
            shin_l = shin_r = (0.45 * s, 0, 0)
            pelvis_z = 0.92 - 0.10 * s
            upper = (-0.30, 0, 0)
            lower = (-0.45, 0, 0)
        else:
            s = smoothstep((phase - 0.4) / 0.6)
            chest_lean = lerp(-0.03, 0.25, s)
            thigh_l = (-0.15, 0, 0)
            thigh_r = (0.30 * s, 0, 0)
            shin_l = (0.50, 0, 0)
            shin_r = (0.25, 0, 0)
            pelvis_z = lerp(0.82, 0.92, s)
            upper = (-0.5, 0, 0)
            lower = (-0.7, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "start_f", dur, False, pose_fn)


def build_stop_f(arm):
    dur = 0.55

    def pose_fn(f, builder):
        phase = f / 17.0
        s = smoothstep(phase)
        chest_lean = lerp(0.28, 0.02, s)
        thigh_l = (-0.15 * (1 - s), 0, 0)
        thigh_r = (-0.15 * (1 - s), 0, 0)
        shin_l = (0.45 * (1 - s), 0, 0)
        shin_r = (0.45 * (1 - s), 0, 0)
        pelvis_z = lerp(0.84, 0.92, s)
        upper = (-0.45 * (1 - s), 0, 0)
        lower = (-0.65 * (1 - s), 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "stop_f", dur, False, pose_fn)


def build_turn_l90(arm):
    dur = 0.7

    def pose_fn(f, builder):
        phase = f / 21.0
        s = smoothstep(phase)
        yaw = math.radians(-90.0) * s  # turn left (yaw negative: character rotates toward character-left... test)
        root_yaw = yaw
        # slight weight shift right then settle
        pelvis_x = 0.03 * math.sin(s * math.pi)
        chest_lean = 0.10
        pelvis_z = 0.90 - 0.03 * s
        set_static_pose(builder, leg_ik_mode=True, root_yaw=root_yaw, chest_lean=chest_lean,
                        upper_arm_l=(-0.3, 0, 0), upper_arm_r=(-0.5, 0, 0),
                        lower_arm_l=(-0.5, 0, 0), lower_arm_r=(-0.6, 0, 0),
                        thigh_l=(-0.25, 0, 0), thigh_r=(-0.25, 0, 0),
                        shin_l=(0.4, 0, 0), shin_r=(0.4, 0, 0),
                        pelvis_z=(0, 0, pelvis_z))
        builder.arm.pose.bones["pelvis"].location = Vector((pelvis_x, pelvis_z - 0.92, 0.0))

    return build_clip(arm, "turn_l90", dur, False, pose_fn)


def build_turn_r90(arm):
    dur = 0.7

    def pose_fn(f, builder):
        phase = f / 21.0
        s = smoothstep(phase)
        yaw = math.radians(90.0) * s
        root_yaw = yaw
        pelvis_x = -0.03 * math.sin(s * math.pi)
        chest_lean = 0.10
        pelvis_z = 0.90 - 0.03 * s
        set_static_pose(builder, leg_ik_mode=True, root_yaw=root_yaw, chest_lean=chest_lean,
                        upper_arm_l=(-0.3, 0, 0), upper_arm_r=(-0.5, 0, 0),
                        lower_arm_l=(-0.5, 0, 0), lower_arm_r=(-0.6, 0, 0),
                        thigh_l=(-0.25, 0, 0), thigh_r=(-0.25, 0, 0),
                        shin_l=(0.4, 0, 0), shin_r=(0.4, 0, 0),
                        pelvis_z=(0, 0, pelvis_z))
        builder.arm.pose.bones["pelvis"].location = Vector((pelvis_x, pelvis_z - 0.92, 0.0))

    return build_clip(arm, "turn_r90", dur, False, pose_fn)


def build_pivot_l180(arm):
    dur = 0.9

    def pose_fn(f, builder):
        phase = f / 27.0
        s = smoothstep(phase)
        yaw = math.radians(-180.0) * s
        chest_lean = 0.08 + 0.06 * math.sin(s * math.pi * 2)
        pelvis_z = 0.88 - 0.04 * math.sin(s * math.pi)
        set_static_pose(builder, leg_ik_mode=True, root_yaw=yaw, chest_lean=chest_lean,
                        upper_arm_l=(-0.35, 0, 0), upper_arm_r=(-0.45, 0, 0),
                        lower_arm_l=(-0.55, 0, 0), lower_arm_r=(-0.65, 0, 0),
                        thigh_l=(-0.3, 0, 0), thigh_r=(-0.3, 0, 0),
                        shin_l=(0.45, 0, 0), shin_r=(0.45, 0, 0),
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "pivot_l180", dur, False, pose_fn)


def build_pivot_r180(arm):
    dur = 0.9

    def pose_fn(f, builder):
        phase = f / 27.0
        s = smoothstep(phase)
        yaw = math.radians(180.0) * s
        chest_lean = 0.08 + 0.06 * math.sin(s * math.pi * 2)
        pelvis_z = 0.88 - 0.04 * math.sin(s * math.pi)
        set_static_pose(builder, leg_ik_mode=True, root_yaw=yaw, chest_lean=chest_lean,
                        upper_arm_l=(-0.35, 0, 0), upper_arm_r=(-0.45, 0, 0),
                        lower_arm_l=(-0.55, 0, 0), lower_arm_r=(-0.65, 0, 0),
                        thigh_l=(-0.3, 0, 0), thigh_r=(-0.3, 0, 0),
                        shin_l=(0.45, 0, 0), shin_r=(0.45, 0, 0),
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "pivot_r180", dur, False, pose_fn)


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def build_jump_start(arm):
    dur = 0.55

    def pose_fn(f, builder):
        phase = f / 17.0
        if phase < 0.5:
            s = smoothstep(phase / 0.5)
            pelvis_z = 0.92 - 0.14 * s
            chest_lean = -0.08 + 0.13 * s
            thigh_l = thigh_r = (-0.35 * s, 0, 0)
            shin_l = shin_r = (0.5 * s, 0, 0)
            upper = (-0.40, 0, 0)
            lower = (-0.55, 0, 0)
        else:
            s = smoothstep((phase - 0.5) / 0.5)
            pelvis_z = 0.78 + 0.14 * s
            chest_lean = 0.05 + 0.18 * s
            thigh_l = (-0.3, 0, 0)
            thigh_r = (0.1 * s, 0, 0)
            shin_l = (0.5, 0, 0)
            shin_r = (0.30, 0, 0)
            upper = (-0.6, 0, 0)
            lower = (-0.75, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "jump_start", dur, False, pose_fn)


def build_jump_air(arm):
    dur = 0.8

    def pose_fn(f, builder):
        phase = f / 24.0
        # airborne: slight squat, arms out
        breath = math.sin(phase * math.pi * 2)
        chest_lean = 0.10 + 0.03 * breath
        pelvis_z = 0.84
        upper = (-0.75 + 0.03 * breath, 0, 0)
        lower = (-0.45, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=(-0.30, 0, 0), thigh_r=(-0.30, 0, 0),
                        shin_l=(0.55, 0, 0), shin_r=(0.55, 0, 0),
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "jump_air", dur, True, pose_fn)


def build_jump_land(arm):
    dur = 0.55

    def pose_fn(f, builder):
        phase = f / 17.0
        s = smoothstep(phase)
        chest_lean = 0.20 - 0.18 * s
        pelvis_z = 0.80 + 0.12 * s
        upper = (-0.5 + 0.2 * s, 0, 0)
        lower = (-0.55 - 0.15 * s, 0, 0)
        thigh_l = (-0.35 + 0.22 * s, 0, 0)
        thigh_r = (-0.35 + 0.22 * s, 0, 0)
        shin_l = (0.55 - 0.20 * s, 0, 0)
        shin_r = (0.55 - 0.20 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "jump_land", dur, False, pose_fn)


def build_fall(arm):
    dur = 0.9

    def pose_fn(f, builder):
        phase = f / 27.0
        breath = math.sin(phase * math.pi * 2)
        chest_lean = 0.18 + 0.05 * breath
        upper = (-0.95 + 0.05 * breath, 0, 0)
        lower = (-0.55, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=(-0.35, 0, 0), thigh_r=(-0.35, 0, 0),
                        shin_l=(0.60, 0, 0), shin_r=(0.60, 0, 0),
                        pelvis_z=(0, 0, 0.80))

    return build_clip(arm, "fall", dur, True, pose_fn)


def build_land_heavy(arm):
    dur = 0.55

    def pose_fn(f, builder):
        phase = f / 17.0
        s = smoothstep(phase)
        chest_lean = 0.35 - 0.30 * s
        pelvis_z = 0.72 + 0.20 * s
        upper = (-0.8 + 0.3 * s, 0, 0)
        lower = (-0.7 - 0.1 * s, 0, 0)
        thigh_l = (-0.45 + 0.30 * s, 0, 0)
        thigh_r = (-0.45 + 0.30 * s, 0, 0)
        shin_l = (0.70 - 0.20 * s, 0, 0)
        shin_r = (0.70 - 0.20 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "land_heavy", dur, False, pose_fn)


def build_dash(arm, dir_code):
    dur = 0.45

    def pose_fn(f, builder):
        phase = f / 14.0
        if phase < 0.35:
            s = smoothstep(phase / 0.35)
            chest_lean = 0.10 + 0.35 * s
            pelvis_z = 0.88 - 0.08 * s
            upper = (-0.85 * s, 0, 0)
            lower = (-0.55 * s, 0, 0)
        else:
            s = smoothstep((phase - 0.35) / 0.65)
            chest_lean = 0.45 - 0.42 * s
            pelvis_z = 0.80 + 0.08 * s
            upper = (-0.9 + 0.7 * s, 0, 0)
            lower = (-0.6 - 0.15 * s, 0, 0)
        # root travel: 2m over the clip (bone-local: x=right, y=up, z=forward)
        travel = phase * 2.0
        root_loc = Vector((dir_v_x(dir_code) * travel, 0.001, dir_v_y(dir_code) * travel))
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=(-0.25, 0, 0), thigh_r=(0.25, 0, 0),
                        shin_l=(0.40, 0, 0), shin_r=(0.25, 0, 0),
                        pelvis_z=(0, 0, pelvis_z),
                        root_loc=root_loc)

    return build_clip(arm, "dash_" + dir_code, dur, False, pose_fn)


def dir_v_x(dir_code):
    from gait_gen import DIRS
    import math as m
    theta = m.radians(DIRS[dir_code])
    return m.sin(theta)


def dir_v_y(dir_code):
    from gait_gen import DIRS
    import math as m
    theta = m.radians(DIRS[dir_code])
    return m.cos(theta)


def build_blink_out(arm):
    dur = 0.35

    def pose_fn(f, builder):
        phase = f / 11.0
        s = smoothstep(phase)
        chest_lean = 0.20 + 0.15 * s
        upper = (-0.6 * s, 0, 0)
        lower = (-0.7 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.86))

    return build_clip(arm, "blink_out", dur, False, pose_fn)


def build_blink_in(arm):
    dur = 0.4

    def pose_fn(f, builder):
        phase = f / 12.0
        s = smoothstep(phase)
        chest_lean = 0.25 - 0.23 * s
        upper = (-0.75 + 0.65 * s, 0, 0)
        lower = (-0.75 + 0.30 * s, 0, 0)
        thigh_l = (-0.30 + 0.30 * s, 0, 0)
        thigh_r = (-0.30 + 0.30 * s, 0, 0)
        shin_l = (0.50 - 0.40 * s, 0, 0)
        shin_r = (0.50 - 0.40 * s, 0, 0)
        pelvis_z = 0.86 + 0.06 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "blink_in", dur, False, pose_fn)


def build_melee_1(arm):
    return build_melee(arm, "melee_1", sweep_dir=1.0, finisher=False)


def build_melee_2(arm):
    return build_melee(arm, "melee_2", sweep_dir=-1.0, finisher=False)


def build_melee_3(arm):
    return build_melee(arm, "melee_3", sweep_dir=1.0, finisher=True)


def build_melee(arm, name, sweep_dir, finisher):
    dur = 0.7 if not finisher else 0.9
    markers = [(0.45, "hit_window"), (0.95, "recovery")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        if phase < 0.35:
            # wind-up
            s = smoothstep(phase / 0.35)
            chest_lean = 0.10 - 0.22 * s
            torso_twist = sweep_dir * (-0.55 * s)
            upper = (-0.9 * s, 0, sweep_dir * 0.3 * s)
            lower = (-0.5, 0, 0)
            hand = (0, 0, sweep_dir * 0.35 * s)
        elif phase < 0.60:
            # strike
            s = smoothstep((phase - 0.35) / 0.25)
            chest_lean = -0.12 + 0.30 * s
            torso_twist = sweep_dir * (-0.55 + 1.15 * s)
            upper = (-0.5 + 0.5 * s, 0, sweep_dir * (0.3 - 0.6 * s))
            lower = (-0.2 - 0.4 * s, 0, 0)
            hand = (-0.3, 0, 0)
        else:
            # recover
            s = smoothstep((phase - 0.60) / 0.40)
            chest_lean = 0.18 - 0.15 * s
            torso_twist = sweep_dir * (0.6 - 0.55 * s)
            upper = (-0.2, 0, 0)
            lower = (-0.5, 0, 0)
            hand = (0, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, torso_twist=torso_twist,
                        upper_arm_l=(0, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(0, 0, 0), lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.92),
                        fingers={"thumb_l_1": [(0.4, 0, 0)], "thumb_r_1": [(0.4, 0, 0)]})
        # arm on the blade side (left) holds blade forward; right arm is the attack arm?
        # hold blade in LEFT hand (cybernetic arm) — so melee anims act left arm; other arm guards.
        # redo: use LEFT arm as the attack arm
        set_static_pose(builder,
                        clav_l=(0.10, 0, 0), clav_r=(0.05, 0, 0),
                        upper_arm_l=upper, upper_arm_r=(0.12, 0, 0),
                        lower_arm_l=lower, lower_arm_r=(-0.45, 0, 0),
                        hand_l=hand, hand_r=(0, 0, 0),
                        pelvis_z=(0, 0, 0.92),
                        foot_l_tilt=0.05, foot_r_tilt=0.05,
                        thigh_l=(-0.12, 0, 0), thigh_r=(-0.12, 0, 0),
                        shin_l=(0.25, 0, 0), shin_r=(0.25, 0, 0))

    return build_clip(arm, name, dur, False, pose_fn, markers=markers)


def build_ranged_fire(arm):
    dur = 0.4
    markers = [(0.10, "muzzle_fire")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        # raise right arm forward with emitter (2-handed aim)
        if phase < 0.35:
            s = smoothstep(phase / 0.35)
            upper = (-0.85 * s - 0.05, 0, 0)
            lower = (-0.45 * s, 0, 0)
            hand = (0, 0, 0)
        elif phase < 0.60:
            s = smoothstep((phase - 0.35) / 0.25)
            upper = (-0.88, 0, 0)
            lower = (-0.45, 0, 0)
            hand = (0, 0, 0)
            recoil = -0.08 * math.sin(s * math.pi)
            shoulders = 0.3 * math.sin(s * math.pi)
        else:
            s = smoothstep((phase - 0.60) / 0.40)
            upper = (-0.88 + 0.55 * s, 0, 0)
            lower = (-0.45 + 0.35 * s, 0, 0)
            hand = (0, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=0.08,
                        upper_arm_l=(-0.6, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.5, 0, 0), lower_arm_r=lower,
                        hand_l=(0, 0, 0), hand_r=hand,
                        pelvis_z=(0, 0, 0.89),
                        thigh_l=(-0.15, 0, 0), thigh_r=(-0.15, 0, 0),
                        shin_l=(0.30, 0, 0), shin_r=(0.30, 0, 0))

    return build_clip(arm, "ranged_fire", dur, False, pose_fn, markers=markers)


def build_ranged_burst(arm):
    dur = 0.55
    markers = [(0.10, "muzzle_1"), (0.30, "muzzle_2"), (0.50, "muzzle_3")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        # 3 shots with recoil
        recoil = 0.0
        for shot_phase in (0.18, 0.38, 0.58):
            d = abs(phase - shot_phase)
            if d < 0.06:
                recoil = -0.12 * math.sin((1.0 - d / 0.06) * math.pi)
        upper = (-0.88 + recoil, 0, 0)
        chest_lean = 0.12 + 0.10 * (0 if phase > 0.65 else 1)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.6, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.5, 0, 0), lower_arm_r=(-0.45 + recoil * 0.5, 0, 0),
                        pelvis_z=(0, 0, 0.89),
                        thigh_l=(-0.15, 0, 0), thigh_r=(-0.15, 0, 0),
                        shin_l=(0.30, 0, 0), shin_r=(0.30, 0, 0))

    return build_clip(arm, "ranged_burst", dur, False, pose_fn, markers=markers)


def build_reload(arm):
    dur = 1.6
    markers = [(0.30, "cell_handoff"), (0.90, "cell_seated")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        if phase < 0.30:
            # reach down — cell out
            s = smoothstep(phase / 0.30)
            upper = (-0.2 - 0.35 * s, 0, 0)
            lower = (-0.3 - 0.4 * s, 0, 0)
            hand = (0, 0, 0)
            chest_lean = 0.08 + 0.15 * s
            jaw = 0.10 * s
        elif phase < 0.70:
            # manipulate cell
            s = smoothstep((phase - 0.30) / 0.40)
            upper = (-0.5, 0, 0)
            lower = (-0.62 - 0.18 * s, 0, 0)
            hand = (0.15, 0, 0)
            chest_lean = 0.22 - 0.05 * s
            jaw = 0.18 + 0.05 * s
        else:
            # close + sweep up
            s = smoothstep((phase - 0.70) / 0.30)
            upper = (-0.5 + 0.55 * s, 0, 0)
            lower = (-0.6 + 0.45 * s, 0, 0)
            hand = (0.15 - 0.15 * s, 0, 0)
            chest_lean = 0.17 - 0.09 * s
            jaw = 0.20 - 0.18 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.55, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.5, 0, 0), lower_arm_r=lower,
                        hand_l=(0, 0, 0), hand_r=hand,
                        pelvis_z=(0, 0, 0.90),
                        jaw=jaw,
                        thigh_l=(-0.12, 0, 0), thigh_r=(-0.12, 0, 0),
                        shin_l=(0.25, 0, 0), shin_r=(0.25, 0, 0))

    return build_clip(arm, "reload", dur, False, pose_fn, markers=markers)


def build_cast_directional(arm):
    dur = 0.6
    markers = [(0.55, "cast_release")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        if phase < 0.5:
            s = smoothstep(phase / 0.5)
            chest_lean = 0.05 + 0.15 * s
            upper = (-0.9 * s, 0, 0)
            torso_twist = 0.35 * s
        else:
            s = smoothstep((phase - 0.5) / 0.5)
            chest_lean = 0.20 - 0.20 * s
            upper = (-0.9 + 0.6 * s, 0, 0)
            torso_twist = 0.35 - 0.30 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, torso_twist=torso_twist,
                        upper_arm_l=(0.15, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.3, 0, 0), lower_arm_r=(-0.3, 0, 0),
                        pelvis_z=(0, 0, 0.90),
                        thigh_l=(-0.12, 0, 0), thigh_r=(-0.12, 0, 0),
                        shin_l=(0.25, 0, 0), shin_r=(0.25, 0, 0))

    return build_clip(arm, "cast_directional", dur, False, pose_fn, markers=markers)


def build_cast_ground(arm):
    dur = 0.9
    markers = [(0.65, "cast_release")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        if phase < 0.6:
            s = smoothstep(phase / 0.6)
            chest_lean = 0.1 + 0.30 * s
            upper = (-0.5 + 0.3 * s, 0, 0)
            pelvis_z = 0.88 - 0.06 * s
        else:
            s = smoothstep((phase - 0.6) / 0.4)
            chest_lean = 0.40 - 0.30 * s
            upper = (-0.2 + 0.1 * s, 0, 0)
            pelvis_z = 0.82 + 0.08 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(0.2, 0, 0), upper_arm_r=(-0.5 + 0.6 * phase, 0, 0),
                        lower_arm_l=(-0.4, 0, 0), lower_arm_r=(-0.9, 0, 0),
                        hand_l=(0, 0, 0), hand_r=(0, 0, 0),
                        pelvis_z=(0, 0, pelvis_z),
                        thigh_l=(-0.20, 0, 0), thigh_r=(-0.20, 0, 0),
                        shin_l=(0.35, 0, 0), shin_r=(0.35, 0, 0))

    return build_clip(arm, "cast_ground", dur, False, pose_fn, markers=markers)


def build_cast_self(arm):
    dur = 0.7
    markers = [(0.55, "cast_release")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        if phase < 0.5:
            s = smoothstep(phase / 0.5)
            upper = (-0.4 + 0.25 * s, 0, 0)
            lower = (-0.9 * s, 0, 0)
            chest_lean = 0.10 - 0.05 * s
        else:
            s = smoothstep((phase - 0.5) / 0.5)
            upper = (-0.15 + 0.25 * s, 0, 0)
            lower = (-0.65 + 0.45 * s, 0, 0)
            chest_lean = 0.05 + 0.12 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.90),
                        thigh_l=(-0.12, 0, 0), thigh_r=(-0.12, 0, 0),
                        shin_l=(0.25, 0, 0), shin_r=(0.25, 0, 0))

    return build_clip(arm, "cast_self", dur, False, pose_fn, markers=markers)


def build_channel_start(arm):
    dur = 0.4
    markers = [(0.85, "channel_begin")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.10 + 0.25 * s
        upper = (-0.8 * s, 0, 0)
        lower = (-0.75 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.7, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.65, 0, 0), lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.89),
                        thigh_l=(-0.15, 0, 0), thigh_r=(-0.15, 0, 0),
                        shin_l=(0.28, 0, 0), shin_r=(0.28, 0, 0))

    return build_clip(arm, "channel_start", dur, False, pose_fn, markers=markers)


def build_channel_loop(arm):
    dur = 1.4

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * 2 * math.pi)
        chest_lean = 0.35 + 0.02 * breath
        upper = (-0.80, 0, 0)
        lower = (-0.78 + 0.02 * breath, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.72, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.72, 0, 0), lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.89),
                        thigh_l=(-0.15, 0, 0), thigh_r=(-0.15, 0, 0),
                        shin_l=(0.28, 0, 0), shin_r=(0.28, 0, 0))

    return build_clip(arm, "channel_loop", dur, True, pose_fn)


def build_channel_end(arm):
    dur = 0.35
    markers = [(0.30, "channel_release")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.35 - 0.30 * s
        upper = (-0.80 + 0.55 * s, 0, 0)
        lower = (-0.78 + 0.50 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.72 + 0.45 * s, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.72 + 0.45 * s, 0, 0), lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.89 + 0.02 * s))

    return build_clip(arm, "channel_end", dur, False, pose_fn, markers=markers)


def build_channel_interrupt(arm):
    dur = 0.25
    markers = [(0.25, "channel_interrupt")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        chest_lean = 0.35 - 0.30 * phase
        upper = (-0.80 + 0.55 * phase, 0, 0)
        lower = (-0.78 + 0.50 * phase, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.72 + 0.45 * phase, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.72 + 0.45 * phase, 0, 0), lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.90))

    return build_clip(arm, "channel_interrupt", dur, False, pose_fn, markers=markers)


def build_charge_start(arm):
    dur = 0.5
    markers = [(0.85, "charge_begin")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        upper = (-0.4 - 0.35 * s, 0, 0)
        lower = (-0.3 - 0.35 * s, 0, 0)
        chest_lean = 0.08 + 0.14 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.90),
                        thigh_l=(-0.12, 0, 0), thigh_r=(-0.12, 0, 0),
                        shin_l=(0.25, 0, 0), shin_r=(0.25, 0, 0))

    return build_clip(arm, "charge_start", dur, False, pose_fn, markers=markers)


def build_charge_hold(arm):
    dur = 1.0

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * 2 * math.pi * 2)
        upper = (-0.75 + 0.04 * breath, 0, 0)
        lower = (-0.65 + 0.05 * breath, 0, 0)
        chest_lean = 0.22 + 0.03 * breath
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.89),
                        thigh_l=(-0.12, 0, 0), thigh_r=(-0.12, 0, 0),
                        shin_l=(0.26, 0, 0), shin_r=(0.26, 0, 0))

    return build_clip(arm, "charge_hold", dur, True, pose_fn)


def build_charge_release(arm):
    dur = 0.45
    markers = [(0.30, "charge_release")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.25 - 0.30 * s
        upper = (-0.75 + 0.95 * s, 0, 0)
        lower = (-0.65 + 0.55 * s, 0, 0)
        pelvis_z = 0.89 - 0.06 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, pelvis_z),
                        thigh_l=(-0.12 - 0.06 * s, 0, 0), thigh_r=(-0.12 - 0.06 * s, 0, 0),
                        shin_l=(0.30, 0, 0), shin_r=(0.30, 0, 0))

    return build_clip(arm, "charge_release", dur, False, pose_fn, markers=markers)


def build_charge_cancel(arm):
    dur = 0.35
    markers = [(0.45, "charge_cancel")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.22 - 0.18 * s
        upper = (-0.75 + 0.55 * s, 0, 0)
        lower = (-0.65 + 0.45 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.91),
                        thigh_l=(-0.10, 0, 0), thigh_r=(-0.10, 0, 0),
                        shin_l=(0.24, 0, 0), shin_r=(0.24, 0, 0))

    return build_clip(arm, "charge_cancel", dur, False, pose_fn, markers=markers)


def build_deploy(arm):
    dur = 1.2
    markers = [(0.35, "beacon_place")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        if phase < 0.4:
            s = smoothstep(phase / 0.4)
            upper = (-0.4 - 0.55 * s, 0, 0)
            lower = (-0.6 * s, 0, 0)
            hand = (0.25 * s, 0, 0)
            chest_lean = 0.15 + 0.18 * s
            pelvis_z = 0.92 - 0.07 * s
        else:
            s = smoothstep((phase - 0.4) / 0.6)
            upper = (-0.95 + 0.65 * s, 0, 0)
            lower = (-0.6 + 0.45 * s, 0, 0)
            hand = (0.25 - 0.25 * s, 0, 0)
            chest_lean = 0.33 - 0.29 * s
            pelvis_z = 0.85 + 0.07 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.30, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.35, 0, 0), lower_arm_r=lower,
                        hand_l=(0, 0, 0), hand_r=hand,
                        pelvis_z=(0, 0, pelvis_z),
                        thigh_l=(-0.20, 0, 0), thigh_r=(-0.20, 0, 0),
                        shin_l=(0.32, 0, 0), shin_r=(0.32, 0, 0))

    return build_clip(arm, "deploy", dur, False, pose_fn, markers=markers)


def build_uplink_start(arm):
    dur = 0.5
    markers = [(0.80, "uplink_begin")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.05 + 0.12 * s
        upper = (-0.5 * s, 0, 0)
        lower = (-0.4 - 0.35 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.4, 0, 0), upper_arm_r=upper,
                        lower_arm_l=(-0.55, 0, 0), lower_arm_r=lower,
                        hand_l=(0, 0, 0), hand_r=(0.1 * s, 0, 0),
                        pelvis_z=(0, 0, 0.92),
                        thigh_l=(-0.10, 0, 0), thigh_r=(-0.10, 0, 0),
                        shin_l=(0.22, 0, 0), shin_r=(0.22, 0, 0))

    return build_clip(arm, "uplink_start", dur, False, pose_fn, markers=markers)


def build_uplink_loop(arm):
    dur = 1.4

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * 2 * math.pi * 1.5)
        chest_lean = 0.18 + 0.02 * breath
        hand_l = (0.14, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.40, 0, 0), upper_arm_r=(-0.52, 0, 0),
                        lower_arm_l=(-0.65, 0, 0), lower_arm_r=(-0.72, 0, 0),
                        hand_l=(0.05, 0, 0), hand_r=(0.12, 0, 0),
                        pelvis_z=(0, 0, 0.91),
                        thigh_l=(-0.10, 0, 0), thigh_r=(-0.10, 0, 0),
                        shin_l=(0.22, 0, 0), shin_r=(0.22, 0, 0))

    return build_clip(arm, "uplink_loop", dur, True, pose_fn)


def build_uplink_end(arm):
    dur = 0.4
    markers = [(0.60, "uplink_success")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.18 - 0.14 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.40 + 0.25 * s, 0, 0), upper_arm_r=(-0.52 + 0.30 * s, 0, 0),
                        lower_arm_l=(-0.65 + 0.40 * s, 0, 0), lower_arm_r=(-0.72 + 0.42 * s, 0, 0),
                        hand_l=(0.05 - 0.05 * s, 0, 0), hand_r=(0.12 - 0.12 * s, 0, 0),
                        pelvis_z=(0, 0, 0.92),
                        thigh_l=(-0.10 + 0.08 * s, 0, 0), thigh_r=(-0.10 + 0.08 * s, 0, 0),
                        shin_l=(0.22 - 0.18 * s, 0, 0), shin_r=(0.22 - 0.18 * s, 0, 0))

    return build_clip(arm, "uplink_end", dur, False, pose_fn, markers=markers)


def build_uplink_cancel(arm):
    dur = 0.35
    markers = [(0.40, "uplink_cancel")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.18 - 0.13 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.40 + 0.25 * s, 0, 0), upper_arm_r=(-0.52 + 0.30 * s, 0, 0),
                        lower_arm_l=(-0.65 + 0.40 * s, 0, 0), lower_arm_r=(-0.72 + 0.42 * s, 0, 0),
                        hand_l=(0.05 - 0.05 * s, 0, 0), hand_r=(0.12 - 0.12 * s, 0, 0),
                        pelvis_z=(0, 0, 0.92),
                        thigh_l=(-0.10 + 0.08 * s, 0, 0), thigh_r=(-0.10 + 0.08 * s, 0, 0),
                        shin_l=(0.22 - 0.18 * s, 0, 0), shin_r=(0.22 - 0.18 * s, 0, 0))

    return build_clip(arm, "uplink_cancel", dur, False, pose_fn, markers=markers)


def build_hit(arm, direction):
    """hit_f/hit_b/hit_l/hit_r — additive upper-body reaction."""
    dur = 0.30

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        # recoil: backward push, arms out
        push = 1.0 - phase
        chest_lean = -0.18 * push
        upper = (-0.30 * push, 0, 0)
        lower = (-0.20 * push, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean,
                        upper_arm_l=(-0.4 * push, 0, 0), upper_arm_r=(-0.4 * push, 0, 0),
                        lower_arm_l=(-0.5 * push, 0, 0), lower_arm_r=(-0.5 * push, 0, 0),
                        pelvis_z=(0, 0, 0.90),
                        thigh_l=(-0.10, 0, 0), thigh_r=(-0.10, 0, 0),
                        shin_l=(0.22, 0, 0), shin_r=(0.22, 0, 0),
                        torso_twist=(0.12 * push if direction == "l" else -0.12 * push if direction == "r" else 0.0))

    return build_clip(arm, "hit_" + direction, dur, False, pose_fn)


def build_stun_start(arm):
    dur = 0.5

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.25 + 0.20 * s
        head_pitch = 0.35 * s
        upper = (-0.2 - 0.25 * s, 0, 0)
        lower = (-0.3 - 0.15 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.90 - 0.04 * s))

    return build_clip(arm, "stun_start", dur, False, pose_fn)


def build_stun_loop(arm):
    dur = 2.5

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * 2 * math.pi * 2)
        chest_lean = 0.40 + 0.03 * breath
        head_pitch = 0.38 + 0.04 * breath
        upper = (-0.25 + 0.02 * breath, 0, 0)
        lower = (-0.40, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.86))

    return build_clip(arm, "stun_loop", dur, True, pose_fn)


def build_stun_end(arm):
    dur = 0.5

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.40 - 0.38 * s
        head_pitch = 0.38 - 0.36 * s
        upper = (-0.25 + 0.20 * s, 0, 0)
        lower = (-0.40 + 0.30 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.86 + 0.06 * s))

    return build_clip(arm, "stun_end", dur, False, pose_fn)


def build_knockback(arm):
    dur = 0.6

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = -0.30 + 0.32 * s
        head_pitch = -0.30 + 0.30 * s
        upper = (-0.6 + 0.5 * s, 0, 0)
        lower = (-0.5 + 0.4 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.84 + 0.05 * s),
                        thigh_l=(-0.25, 0, 0), thigh_r=(-0.25, 0, 0),
                        shin_l=(0.45, 0, 0), shin_r=(0.45, 0, 0))

    return build_clip(arm, "knockback", dur, False, pose_fn)


def build_knockup_start(arm):
    dur = 0.4

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = -0.3 * s
        upper = (-1.0 - 0.2 * s, 0, 0)
        lower = (-0.5 - 0.2 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.78 + 0.10 * s),
                        thigh_l=(-0.4, 0, 0), thigh_r=(-0.4, 0, 0),
                        shin_l=(0.55, 0, 0), shin_r=(0.55, 0, 0))

    return build_clip(arm, "knockup_start", dur, False, pose_fn)


def build_knockup_air(arm):
    dur = 0.9

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * math.pi * 2)
        chest_lean = 0.10 + 0.04 * breath
        upper = (-0.95 + 0.05 * breath, 0, 0)
        lower = (-0.55, 0, 0)
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.78),
                        thigh_l=(-0.40, 0, 0), thigh_r=(-0.40, 0, 0),
                        shin_l=(0.60, 0, 0), shin_r=(0.60, 0, 0))

    return build_clip(arm, "knockup_air", dur, True, pose_fn)


def build_knockdown_front(arm):
    dur = 0.7

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        # fall face down; arms reach forward
        chest_lean = -0.3 * s + 0.9 * s  # rotate torso down
        chest_lean = 1.05 * s
        head_pitch = 0.5 * s
        upper = (-1.3, 0, 0)
        lower = (-0.6, 0, 0)
        thigh_l = (-0.95, 0, 0)
        thigh_r = (-0.95, 0, 0)
        shin_l = (-0.55, 0, 0)
        shin_r = (-0.55, 0, 0)
        foot_l_tilt = -0.3 * s
        foot_r_tilt = -0.3 * s
        pelvis_z = 0.92 - 0.55 * s
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        foot_l_tilt=foot_l_tilt, foot_r_tilt=foot_r_tilt,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "knockdown_front", dur, False, pose_fn)


def build_knockdown_back(arm):
    dur = 0.7

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        # fall face up on back
        chest_lean = -0.7 * s
        thigh_l = (0.15, 0, 0)
        thigh_r = (0.15, 0, 0)
        shin_l = (0.95, 0, 0)
        shin_r = (0.95, 0, 0)
        foot_l_tilt = 0.6 * s
        foot_r_tilt = 0.6 * s
        upper = (-0.35, 0, 0)
        lower = (-0.35, 0, 0)
        pelvis_z = 0.92 - 0.65 * s
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        foot_l_tilt=foot_l_tilt, foot_r_tilt=foot_r_tilt,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "knockdown_back", dur, False, pose_fn)


def build_prone_front(arm):
    dur = 2.5

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * 2 * math.pi * 2)
        chest_lean = 1.0 + 0.03 * breath
        head_pitch = 0.5 + 0.02 * breath
        upper = (-1.3 + 0.02 * breath, 0, 0)
        lower = (-0.6, 0, 0)
        pelvis_z = 0.38
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=(-0.95, 0, 0), thigh_r=(-0.95, 0, 0),
                        shin_l=(-0.55, 0, 0), shin_r=(-0.55, 0, 0),
                        foot_l_tilt=-0.3, foot_r_tilt=-0.3,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "prone_front", dur, True, pose_fn)


def build_prone_back(arm):
    dur = 2.5

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * 2 * math.pi * 2)
        chest_lean = -0.7 - 0.02 * breath
        thigh_l = (0.15, 0, 0)
        thigh_r = (0.15, 0, 0)
        shin_l = (0.95, 0, 0)
        shin_r = (0.95, 0, 0)
        foot_l_tilt = 0.6 + 0.05 * breath
        foot_r_tilt = 0.6 + 0.05 * breath
        upper = (-0.4, 0, 0)
        lower = (-0.4, 0, 0)
        pelvis_z = 0.30
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        foot_l_tilt=foot_l_tilt, foot_r_tilt=foot_r_tilt,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "prone_back", dur, True, pose_fn)


def build_getup_front(arm):
    dur = 0.8

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 1.05 - 0.97 * s
        head_pitch = 0.5 - 0.35 * s
        upper = (-1.3 + 1.1 * s, 0, 0)
        lower = (-0.6 + 0.55 * s, 0, 0)
        thigh_l = (-0.95 + 0.78 * s, 0, 0)
        thigh_r = (-0.95 + 0.78 * s, 0, 0)
        shin_l = (-0.55 + 0.75 * s, 0, 0)
        shin_r = (-0.55 + 0.75 * s, 0, 0)
        foot_l_tilt = -0.3 + 0.3 * s
        foot_r_tilt = -0.3 + 0.3 * s
        pelvis_z = 0.38 + 0.54 * s
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        foot_l_tilt=foot_l_tilt, foot_r_tilt=foot_r_tilt,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "getup_front", dur, False, pose_fn)


def build_getup_back(arm):
    dur = 0.8

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = -0.7 + 0.65 * s
        thigh_l = (0.15 - 0.20 * s, 0, 0)
        thigh_r = (0.15 - 0.20 * s, 0, 0)
        shin_l = (0.95 - 0.74 * s, 0, 0)
        shin_r = (0.95 - 0.74 * s, 0, 0)
        foot_l_tilt = 0.6 - 0.6 * s
        foot_r_tilt = 0.6 - 0.6 * s
        upper = (-0.35 + 0.25 * s, 0, 0)
        lower = (-0.35 + 0.25 * s, 0, 0)
        pelvis_z = 0.30 + 0.62 * s
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        foot_l_tilt=foot_l_tilt, foot_r_tilt=foot_r_tilt,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "getup_back", dur, False, pose_fn)


def build_sleep_start(arm):
    dur = 0.8

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.1 + 0.75 * s
        head_pitch = 0.15 + 0.40 * s
        upper = (-0.4 - 0.55 * s, 0, 0)
        lower = (-0.4 - 0.40 * s, 0, 0)
        thigh_l = (-0.20 - 0.35 * s, 0, 0)
        thigh_r = (-0.20 - 0.35 * s, 0, 0)
        shin_l = (0.45 + 0.50 * s, 0, 0)
        shin_r = (0.45 + 0.50 * s, 0, 0)
        pelvis_z = 0.92 - 0.45 * s
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "sleep_start", dur, False, pose_fn)


def build_sleep_loop(arm):
    dur = 3.0

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * 2 * math.pi * 1.5)
        chest_lean = 0.85 + 0.04 * breath
        head_pitch = 0.55 + 0.03 * breath
        upper = (-0.95 + 0.02 * breath, 0, 0)
        lower = (-0.80, 0, 0)
        thigh_l = (-0.55, 0, 0)
        thigh_r = (-0.55, 0, 0)
        shin_l = (0.95, 0, 0)
        shin_r = (0.95, 0, 0)
        pelvis_z = 0.44
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "sleep_loop", dur, True, pose_fn)


def build_sleep_end(arm):
    dur = 0.7

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.85 - 0.80 * s
        head_pitch = 0.55 - 0.50 * s
        upper = (-0.95 + 0.80 * s, 0, 0)
        lower = (-0.80 + 0.60 * s, 0, 0)
        thigh_l = (-0.55 + 0.45 * s, 0, 0)
        thigh_r = (-0.55 + 0.45 * s, 0, 0)
        shin_l = (0.95 - 0.65 * s, 0, 0)
        shin_r = (0.95 - 0.65 * s, 0, 0)
        pelvis_z = 0.44 + 0.48 * s
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "sleep_end", dur, False, pose_fn)


def build_death_front(arm):
    dur = 2.5

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        # slump: slow fall, head drops, arms limp
        chest_lean = 0.1 + 0.85 * s
        head_pitch = 0.15 + 0.45 * s
        upper = (-0.4 - 0.6 * s, 0, 0)
        lower = (-0.4 - 0.5 * s, 0, 0)
        thigh_l = (-0.20 - 0.40 * s, 0, 0)
        thigh_r = (-0.20 - 0.40 * s, 0, 0)
        shin_l = (0.45 + 0.55 * s, 0, 0)
        shin_r = (0.45 + 0.55 * s, 0, 0)
        pelvis_z = 0.92 - 0.50 * s
        jaw = 0.45 * s
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch, jaw=jaw,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "death_front", dur, False, pose_fn)


def build_death_back(arm):
    dur = 2.5

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = -0.2 - 0.55 * s
        head_pitch = -0.1 - 0.3 * s
        upper = (-0.4 - 0.4 * s, 0, 0)
        lower = (-0.35 - 0.4 * s, 0, 0)
        thigh_l = (0.15 - 0.10 * s, 0, 0)
        thigh_r = (0.15 - 0.10 * s, 0, 0)
        shin_l = (0.50 + 0.60 * s, 0, 0)
        shin_r = (0.50 + 0.60 * s, 0, 0)
        pelvis_z = 0.92 - 0.55 * s
        jaw = 0.45 * s
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch, jaw=jaw,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "death_back", dur, False, pose_fn)


def build_dead_pose(arm, name):
    dur = 1.0

    def pose_fn(f, builder):
        s = 1.0
        if name.endswith("front"):
            chest_lean = 0.95
            head_pitch = 0.60
            upper = (-0.95, 0, 0)
            lower = (-0.85, 0, 0)
            thigh_l = thigh_r = (-0.55, 0, 0)
            shin_l = shin_r = (0.95, 0, 0)
            pelvis_z = 0.40
            jaw = 0.45
        else:
            chest_lean = -0.75
            head_pitch = -0.40
            upper = (-0.80, 0, 0)
            lower = (-0.75, 0, 0)
            thigh_l = thigh_r = (0.05, 0, 0)
            shin_l = shin_r = (1.10, 0, 0)
            pelvis_z = 0.37
            jaw = 0.45
        set_static_pose(builder, leg_ik_mode=False, chest_lean=chest_lean, head_pitch=head_pitch, jaw=jaw,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r,
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, name, dur, False, pose_fn)


def build_respawn(arm):
    dur = 1.6

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.35 - 0.33 * s
        pelvis_z = 0.75 + 0.17 * s
        upper = (-0.85 + 0.65 * s, 0, 0)
        lower = (-0.55 + 0.45 * s, 0, 0)
        head_pitch = 0.10 - 0.10 * s
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        thigh_l=(-0.25 + 0.22 * s, 0, 0), thigh_r=(-0.25 + 0.22 * s, 0, 0),
                        shin_l=(0.50 - 0.40 * s, 0, 0), shin_r=(0.50 - 0.40 * s, 0, 0),
                        pelvis_z=(0, 0, pelvis_z))

    return build_clip(arm, "respawn", dur, False, pose_fn)


def build_greet(arm):
    dur = 1.5

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        sway = math.sin(phase * math.pi * 2)
        chest_lean = 0.1 - 0.15 * sway
        head_yaw = 0.10 * sway
        upper = (-0.55 - 0.20 * sway, 0, 0)
        lower = (-0.45 - 0.35 * sway, 0, 0)
        hand = (0.45 * sway, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_yaw=head_yaw,
                        upper_arm_l=(-0.2, 0, 0), upper_arm_r=(-0.2, 0, 0),
                        lower_arm_l=(-0.35, 0, 0), lower_arm_r=(-0.35, 0, 0),
                        hand_r=hand,
                        jaw=0.15 + 0.15 * sway)

    return build_clip(arm, "greet", dur, False, pose_fn)


def build_victory(arm):
    dur = 1.6

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        raise_s = smoothstep(min(1.0, phase / 0.45))
        chest_lean = 0.05 - 0.20 * raise_s
        upper_l = (raise_s * -0.4, 0, raise_s * -0.85)
        upper_r = (raise_s * -0.4, 0, raise_s * 0.85)
        lower = (-0.30, 0, 0)
        head_pitch = -0.15 * raise_s
        jaw = 0.35 * (1.0 if phase > 0.3 else 0.0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_pitch=head_pitch, jaw=jaw,
                        upper_arm_l=upper_l, upper_arm_r=upper_r,
                        lower_arm_l=(-0.30 - 0.10 * raise_s, 0, 0), lower_arm_r=(-0.30 - 0.10 * raise_s, 0, 0),
                        pelvis_z=(0, 0, 0.90 + 0.02 * raise_s))

    return build_clip(arm, "victory", dur, False, pose_fn)


def build_defeat(arm):
    dur = 1.4

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        s = smoothstep(phase)
        chest_lean = 0.08 + 0.25 * s
        head_pitch = 0.12 + 0.28 * s
        upper = (-0.2 - 0.20 * s, 0, 0)
        lower = (-0.3 - 0.15 * s, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_pitch=head_pitch,
                        upper_arm_l=upper, upper_arm_r=upper,
                        lower_arm_l=lower, lower_arm_r=lower,
                        pelvis_z=(0, 0, 0.89),
                        jaw=0.10 * s)

    return build_clip(arm, "defeat", dur, False, pose_fn)


def build_aim_pose(arm, yaw_deg=0.0, pitch_deg=0.0, name="aim_level_center"):
    """Upper-body aim pose. yaw: left/right aim, pitch: up/down aim."""
    dur = 1.0

    def pose_fn(f, builder):
        phase = f / (dur * FPS)
        breath = math.sin(phase * 2 * math.pi * 0.5)
        # upper-body yaw for aim left/right; pitch for aim up/down
        yaw = math.radians(yaw_deg)
        pitch = math.radians(pitch_deg)
        chest_lean = 0.10 + 0.02 * breath
        head_pitch = -pitch + 0.03 * breath
        head_yaw = yaw * 0.6
        torso_yaw = yaw
        upper_l = (-1.55 * math.cos(pitch), 0, 0)
        upper_r = (-1.55 * math.cos(pitch), 0, 0)
        lower = (-1.0, 0, 0)
        hand = (0, 0, 0)
        thigh_l = (-0.08, 0, 0)
        thigh_r = (-0.08, 0, 0)
        shin_l = (0.22, 0, 0)
        shin_r = (0.22, 0, 0)
        set_static_pose(builder, leg_ik_mode=True, chest_lean=chest_lean, head_pitch=head_pitch,
                        head_yaw=head_yaw, torso_twist=yaw * 0.35,
                        upper_arm_l=upper_l, upper_arm_r=upper_r,
                        lower_arm_l=lower, lower_arm_r=lower,
                        hand_l=hand, hand_r=hand,
                        pelvis_z=(0, 0, 0.90),
                        thigh_l=thigh_l, thigh_r=thigh_r,
                        shin_l=shin_l, shin_r=shin_r)

    return build_clip(arm, name, dur, False, pose_fn)


def build_aim_pose_static(arm, name, yaw_deg, pitch_deg):
    """Static pose for the 9 aim samples."""
    return build_aim_pose(arm, yaw_deg=yaw_deg, pitch_deg=pitch_deg, name=name)


# aim grid
def build_all_aim(arm):
    results = []
    for pitch_deg, label in ((-35.0, "down"), (0.0, "level"), (35.0, "up")):
        for yaw_deg, label_yaw in ((-60.0, "left"), (0.0, "center"), (60.0, "right")):
            name = f"aim_{label}_{label_yaw}"
            b, a = build_aim_pose(arm, yaw_deg=yaw_deg, pitch_deg=pitch_deg, name=name)
            results.append((name, a))
    return results
