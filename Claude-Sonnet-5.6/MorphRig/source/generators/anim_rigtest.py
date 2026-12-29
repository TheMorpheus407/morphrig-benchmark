"""Deformation stress poses required by the specification (kept in the .blend as 'rig_deformation_test')."""
from anim_core import merge
from anim_poses import RELAXED, hand, foot, ANKLE

FIST = dict(curl=1.0, thumb=-0.15)

POSES = [
    ("rest_relaxed", RELAXED),
    ("overhead_reach", merge(RELAXED, dict(
        pelvis=(0, 0, 0.012), spine=(-8, 0, 0), chest=(-6, 0, 0), head=(-18, 0, 0), neck=(-8, 0, 0),
        clav_l=(22, 0), clav_r=(22, 0),
        hand_l=hand((0.155, -0.075, 1.965), (0.05, -0.1, 1), (0, -1, 0), elbow=(1, 0.2, 0)),
        hand_r=hand((-0.155, -0.075, 1.965), (-0.05, -0.1, 1), (0, -1, 0), elbow=(-1, 0.2, 0)),
        fingers_l=dict(curl=0.0, spread=0.7), fingers_r=dict(curl=0.0, spread=0.7)))),
    ("deep_squat", merge(RELAXED, dict(
        pelvis=(0, 0.19, -0.50), pelvis_rot=(24, 0, 0), spine=(12, 0, 0), chest=(4, 0, 0), neck=(-12, 0, 0),
        head=(-18, 0, 0),
        hand_l=hand((0.13, -0.44, 1.26), (-0.05, -1, 0.05), (0, 0, -1), elbow=(0.8, 0.2, -0.6)),
        hand_r=hand((-0.13, -0.44, 1.26), (0.05, -1, 0.05), (0, 0, -1), elbow=(-0.8, 0.2, -0.6)),
        foot_l=foot((0.165, -0.02, ANKLE), yaw=22), foot_r=foot((-0.165, -0.02, ANKLE), yaw=-22)))),
    ("crossed_arm_reach", merge(RELAXED, dict(
        chest=(4, 0, 0), clav_l=(0, 20), clav_r=(0, 20),
        hand_l=hand((-0.215, -0.300, 1.330), (-0.85, -0.45, 0.2), (0.3, -0.2, -0.95), elbow=(0.6, -0.1, -0.9)),
        hand_r=hand((0.235, -0.245, 1.245), (0.85, -0.45, 0.2), (-0.3, -0.2, -0.95), elbow=(-0.6, -0.1, -0.9))))),
    ("torso_twist", merge(RELAXED, dict(
        pelvis_rot=(0, 20, 0), spine=(0, 40, 0), chest=(0, 18, 0), neck=(0, 6, 0), head=(0, 4, 0),
        hand_l=hand((0.36, 0.08, 1.20), (0.6, 0.55, -0.4), (0, 0, -1)),
        hand_r=hand((-0.12, -0.34, 1.22), (0.75, -0.6, -0.1), (0, 0, -1), elbow=(-1, 0.1, -0.5)),
        foot_l=foot((0.17, 0.0, ANKLE), yaw=25), foot_r=foot((-0.17, 0.06, ANKLE), yaw=-10)))),
    ("kneeling", merge(RELAXED, dict(
        pelvis=(0, 0.02, -0.405), pelvis_rot=(4, 0, 0), spine=(8, 0, 0), head=(-6, 0, 0),
        foot_l=foot((0.13, -0.30, ANKLE), yaw=6),
        foot_r=dict(pos=(-0.13, 0.415, 0.135), yaw=-4, roll=62, knee=(-0.05, -0.4, -1)),
        hand_l=dict(pos=(0.16, -0.33, 0.60), dir=(-0.15, -0.9, -0.3), palm=(0, 0, -1), space="world",
                    elbow=(0.8, 0.4, -0.3)),
        hand_r=dict(pos=(-0.265, -0.03, 0.50), dir=(0.0, -0.3, -1), palm=(1, 0, 0), space="world")))),
    ("planted_hand_support", merge(RELAXED, dict(
        pelvis=(0.06, 0.06, -0.50), pelvis_rot=(28, 0, 14), spine=(20, 0, 10), chest=(8, 0, 5), neck=(-14, 0, 0),
        head=(-22, 0, -8),
        foot_l=foot((0.20, -0.20, ANKLE), yaw=25),
        foot_r=dict(pos=(-0.19, 0.36, 0.135), yaw=-18, roll=60, knee=(-0.2, -0.4, -1)),
        hand_l=dict(pos=(0.335, -0.335, 0.062), dir=(0.25, -0.95, -0.05), palm=(0, 0, -1), space="world",
                    elbow=(1, 0.4, 0.3)),
        hand_r=dict(pos=(-0.20, -0.28, 0.66), dir=(0.1, -0.9, -0.3), palm=(0, 0, -1), space="world",
                    elbow=(-1, 0.3, -0.2)),
        fingers_l=dict(curl=0.0, spread=0.9, thumb_out=0.4)))),
    ("closed_grip", merge(RELAXED, dict(
        chest=(3, 0, 0), head=(8, 0, 0), neck=(4, 0, 0),
        hand_l=hand((0.075, -0.33, 1.20), (-0.55, -0.8, 0.2), (-0.8, 0.45, -0.3), elbow=(0.8, 0.3, -0.6)),
        hand_r=hand((-0.075, -0.33, 1.20), (0.55, -0.8, 0.2), (0.8, 0.45, -0.3), elbow=(-0.8, 0.3, -0.6)),
        fingers_l=FIST, fingers_r=FIST, blade=1.0))),
]


ACTION = "rig_deformation_test"


def add_action(ctx, rig):
    """Write the stress poses into one editable action with a marker per pose (not part of the export)."""
    import bpy
    import anim_build
    import anim_core
    old = bpy.data.actions.get(ACTION)
    if old:
        bpy.data.actions.remove(old)
    keys = []
    for i, (_, pose) in enumerate(POSES):
        resolved = anim_build.with_knees(ctx, pose)
        keys.append((i * 20, resolved, "linear"))
        keys.append((i * 20 + 14, resolved, "linear"))
    anim_core.reset_rig(rig)
    act, _ = anim_core.write_action(ctx.posing, rig, ACTION, keys, loop=False, last_frame=keys[-1][0])
    for i, (name, _) in enumerate(POSES):
        act.pose_markers.new(name).frame = i * 20
    act.use_fake_user = True
    anim_core.reset_rig(rig)
    return act
