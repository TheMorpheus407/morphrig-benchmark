"""Create and bind a Blender armature from skeleton_def.BONES.

Used by rig.py (production rig), by the assembly/export tools and by the
inspection previews that pose the generated meshes with real bone transforms.
"""
import bpy
from mathutils import Vector

import skeleton_def as S


def build_armature(name="OperativeRig", bones=None, collection=None, deform_only=False):
    """Create an armature object with one edit bone per skeleton_def entry.

    Bone local axes: +Y head->tail, +Z aligned to z_hint.  Returns the object.
    """
    arm = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, arm)
    (collection or bpy.context.scene.collection).objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for b in (bones if bones is not None else S.BONES):
        if deform_only and b["role"] != "deform":
            continue
        e = arm.edit_bones.new(b["name"])
        e.head = Vector(b["head"])
        e.tail = Vector(b["tail"])
        e.align_roll(Vector(b["z_hint"]))
        e.use_deform = b["role"] in ("deform", "prop")
        if b["parent"]:
            e.parent = eb[b["parent"]]
            e.use_connect = False
        eb[b["name"]] = e
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob


def bind(mesh_ob, arm_ob):
    """Parent a mesh (with vertex groups named after bones) to the armature."""
    mesh_ob.parent = arm_ob
    mod = mesh_ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_ob
    return mod


def reset_pose(arm_ob):
    for pb in arm_ob.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)


def pose_rot(arm_ob, bone, axis, deg):
    """Rotate a pose bone about one of its local axes (degrees)."""
    from mathutils import Quaternion
    import math
    pb = arm_ob.pose.bones[bone]
    pb.rotation_mode = "QUATERNION"
    q = Quaternion((1, 0, 0), 0)
    ax = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[axis.upper()]
    pb.rotation_quaternion = q.__class__(ax, math.radians(deg)) @ pb.rotation_quaternion


def pose_world_rot(arm_ob, bone, world_axis, deg):
    """Rotate a pose bone about an armature-space axis through its head."""
    from mathutils import Quaternion, Matrix
    import math
    pb = arm_ob.pose.bones[bone]
    pb.rotation_mode = "QUATERNION"
    rest = pb.bone.matrix_local.to_3x3()
    local_axis = rest.inverted() @ Vector(world_axis)
    q = Quaternion(local_axis, math.radians(deg))
    # express the armature-space rotation in the bone's rest frame
    pb.rotation_quaternion = (rest.inverted() @ q.to_matrix() @ rest).to_quaternion() @ pb.rotation_quaternion
