"""Author the full animation inventory (96 entries) for the Operative.

Usage:
  python3 anim_gen.py --source <blend_file> --out <blend_file>
Creates the actions in the blend scene and saves it.
"""
import bpy
import sys
import math
import os
import json
import numpy as np
from mathutils import Vector, Matrix, Euler, Quaternion

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gait_gen
import leg_ik
import pose_applier
import clip_builder

FPS = 30


def set_static_pose(builder, root_yaw=0.0, pelvis_z="rest",
                    chest_lean=0.0, torso_twist=0.0, head_pitch=0.0, head_yaw=0.0, head_roll=0.0,
                    jaw=0.0, clav_l=(0,0,0), clav_r=(0,0,0),
                    upper_arm_l=(0,0,0), upper_arm_r=(0,0,0),
                    lower_arm_l=(0,0,0), lower_arm_r=(0,0,0),
                    foot_l_tilt=0.0, foot_r_tilt=0.0,
                    thigh_l=(0,0,0), thigh_r=(0,0,0),
                    shin_l=(0,0,0), shin_r=(0,0,0),
                    hand_l=(0,0,0), hand_r=(0,0,0),
                    fingers=None, brow=None, lid=None, eye_yaw=None,
                    root_loc=None):
    """Set a static (or near-static) pose for the frame."""
    arm = builder.arm

    root_bone = arm.pose.bones["root"]
    root_bone.rotation_euler = Euler((0, 0, root_yaw), "XYZ")
    if root_loc is not None:
        root_bone.location = root_loc
    else:
        root_bone.location = Vector((0, 0, 0.001))

    pelvis_bone = arm.pose.bones["pelvis"]
    pelvis_bone.rotation_euler = Euler((0, 0, 0), "XYZ")
    if pelvis_z == "rest":
        pelvis_bone.location = Vector((0, 0, 0.92))
    elif isinstance(pelvis_z, (int, float)):
        pelvis_bone.location = Vector((0, 0, pelvis_z))
    else:
        pelvis_bone.location = Vector((0, 0, pelvis_z[0] if len(pelvis_z) > 0 else 0.92))

    builder.set_euler("spine_01", Euler((chest_lean * 0.3, 0, 0), "XYZ"))
    builder.set_euler("spine_02", Euler((chest_lean * 0.6, 0, torso_twist * 0.5), "XYZ"))
    builder.set_euler("chest", Euler((chest_lean, 0, torso_twist), "XYZ"))
    builder.set_euler("neck", Euler((chest_lean * 0.15, 0, 0), "XYZ"))
    builder.set_euler("head", Euler((head_pitch, head_yaw, head_roll), "XYZ"))
    builder.set_euler("jaw", Euler((jaw, 0, 0), "XYZ"))

    builder.set_euler("clavicle_l", Euler(clav_l, "XYZ"))
    builder.set_euler("clavicle_r", Euler(clav_r, "XYZ"))
    builder.set_euler("upper_arm_l", Euler(upper_arm_l, "XYZ"))
    builder.set_euler("upper_arm_r", Euler(upper_arm_r, "XYZ"))
    builder.set_euler("lower_arm_l", Euler(lower_arm_l, "XYZ"))
    builder.set_euler("lower_arm_r", Euler(lower_arm_r, "XYZ"))
    builder.set_euler("hand_l", Euler(hand_l, "XYZ"))
    builder.set_euler("hand_r", Euler(hand_r, "XYZ"))

    builder.set_euler("thigh_l", Euler(thigh_l, "XYZ"))
    builder.set_euler("thigh_r", Euler(thigh_r, "XYZ"))
    builder.set_euler("shin_l", Euler(shin_l, "XYZ"))
    builder.set_euler("shin_r", Euler(shin_r, "XYZ"))
    builder.set_euler("foot_l", Euler((foot_l_tilt, 0, 0), "XYZ"))
    builder.set_euler("foot_r", Euler((foot_r_tilt, 0, 0), "XYZ"))
    builder.set_euler("toe_l", Euler((0, 0, 0), "XYZ"))
    builder.set_euler("toe_r", Euler((0, 0, 0), "XYZ"))

    # fingers (curls). fingers list of dicts: {name:(euler_x1,x2,x3)} or None default
    if fingers:
        for side in ("l", "r"):
            for name, eulers in fingers.get(side, []):
                pass
    # individual fingers:
    if fingers is not None:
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


def fp(name, duration, loop, markers=(), fps=FPS):
    """Helper to build a clip."""
    arm = bpy.data.objects["OperativeSkeleton"]
    builder = clip_builder.ClipBuilder(arm, duration=duration, fps=fps, loop=loop, markers=markers, name=name)
    return builder


def build_action_for(name, duration, loop, markers, pose_fn):
    builder = fp(name, duration, loop, markers)
    action = builder.build(pose_fn)
    return builder, action
