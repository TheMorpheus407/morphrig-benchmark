"""Apply gait + pose state to the armature."""
import math
from mathutils import Vector, Matrix, Euler, Quaternion

import leg_ik

FINGER_NAMES_EDGE = None  # placeholder


def set_full_pose(builder, gait, yaw=0.0, root_loc=None, pelvis_x=None, pelvis_y=None, pelvis_z_base=0.92):
    """Set all pose bones for one frame given the computed gait state."""
    arm = builder.arm

    # root
    root_bone = arm.pose.bones["root"]
    root_bone.rotation_euler = Euler((0, 0, yaw), "XYZ")
    if root_loc is not None:
        root_bone.location = root_loc
    else:
        root_bone.location = Vector((0, 0, 0.001))

    # pelvis bob + movement
    bob = gait.get("pelvis_z", 0.0)
    side_sway = gait.get("side_sway_x", 0.0)
    fwd_sway = gait.get("fwd_sway_y", 0.0)
    pelvis_bone = arm.pose.bones["pelvis"]
    # pelvis location is in bone's local frame:
    # local X = character right (world +X), local Y = character up (world +Z),
    # local Z = character forward (world -Y)
    xp = pelvis_x if pelvis_x is not None else side_sway
    # forward sway -> bone local Z (character forward = world -Y)
    fwd = pelvis_y if pelvis_y is not None else fwd_sway
    # bob -> bone local Y (character up)
    pelvis_bone.location = Vector((xp, bob, fwd))
    pelvis_bone.rotation_euler = Euler((0, 0, 0), "XYZ")

    # spine chain
    lean = gait.get("torso_lean", 0.0)
    twist = gait.get("torso_yaw", 0.0)
    builder.set_euler("spine_01", Euler((lean * 0.3, 0, 0), "XYZ"))
    builder.set_euler("spine_02", Euler((lean * 0.6, 0, twist * 0.5), "XYZ"))
    builder.set_euler("chest", Euler((lean, 0, twist), "XYZ"))
    builder.set_euler("neck", Euler((lean * 0.2, 0, 0), "XYZ"))
    builder.set_euler("head", Euler((-lean * 0.3, 0, 0), "XYZ"))

    # arms
    arm_swing_right = gait.get("arm_swing_right", 0.0)
    arm_swing_left = gait.get("arm_swing_left", 0.0)
    # fwd swing = negative euler_x
    builder.set_euler("upper_arm_r", Euler((-arm_swing_right, 0, 0), "XYZ"))
    builder.set_euler("upper_arm_l", Euler((-arm_swing_left, 0, 0), "XYZ"))
    flex_r = 0.30 + 0.20 * max(0.0, arm_swing_right)
    flex_l = 0.30 + 0.20 * max(0.0, arm_swing_left)
    builder.set_euler("lower_arm_r", Euler((-flex_r, 0, 0), "XYZ"))
    builder.set_euler("lower_arm_l", Euler((-flex_l, 0, 0), "XYZ"))
    # hands stay relaxed
    builder.set_euler("hand_r", Euler((-flex_r * 0.4, 0, 0), "XYZ"))
    builder.set_euler("hand_l", Euler((-flex_l * 0.4, 0, 0), "XYZ"))

    # legs via IK
    for side in ("l", "r"):
        leg = gait["legs"][side]
        side_x = -0.115 if side == "l" else 0.115
        dir_v = gait["dir_v"]
        forward_comp = leg["forward_component"]
        lift = leg["lift"]
        z_foot = leg["z_foot"]
        # character-space foot target: side_x (right), y = forward component (character forward = -Y world)
        # convert character forward dir to world: world_y = -fwd_world
        fx = xp + side_x + dir_v.x * forward_comp
        # pelvis bone rest head is (0, 0, 0.92) world; location adds bone-local offsets:
        # local X = character right (world +X), local Y = up (world +Z), local Z = forward (world -Y)
        # world pelvis = (xp, -fwd, 0.92 + bob)
        hip_world = Vector((side_x + xp, -fwd, 0.92 + bob))
        # foot world position: same pelvis world frame, foot offset in character space
        # foot_world = pelvis_world + (dir_v.x * forward_comp, -dir_v.y * forward_comp, ...)
        ankle_world = Vector((fx, -fwd - (dir_v.y * forward_comp), z_foot))
        thigh_euler, shin_euler, foot_euler_base = leg_ik.leg_eulers(hip_world, ankle_world)
        # foot tilt during swing: heel rise, toe point (toe down)
        # foot tilt extra: positive euler_x = toe down. During swing, lift arc, toes point down
        if leg["swinging"]:
            foot_tilt = 0.25 * lift * 6.0 + 0.10
        else:
            foot_tilt = 0.0
        foot_euler = Euler((foot_euler_base.x + foot_tilt, foot_euler_base.y, foot_euler_base.z), "XYZ")
        builder.set_euler(f"thigh_{side}", thigh_euler)
        builder.set_euler(f"shin_{side}", shin_euler)
        builder.set_euler(f"foot_{side}", foot_euler)
        builder.set_euler(f"toe_{side}", Euler((0, 0, 0), "XYZ"))


def set_pelvis_yaw(builder, yaw):
    arm = builder.arm
    arm.pose.bones["root"].rotation_euler = Euler((0, 0, yaw), "XYZ")
    arm.pose.bones["root"].location = Vector((0, 0, 0.001))
