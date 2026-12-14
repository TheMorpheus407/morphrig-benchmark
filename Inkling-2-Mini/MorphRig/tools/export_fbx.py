"""Export per-LOD skeleton/mesh FBX files and per-action animation FBXs.

Usage:
  blender -b <blend_file> --factory-startup -noaudio -P export_fbx.py -- <out_prefix>
"""
import bpy
import sys
import os

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0]

LOD_NAMES = ["LOD0", "LOD1", "LOD2"]


def clear_and_rest():
    arm = bpy.data.objects["OperativeSkeleton"]
    arm.animation_data_clear()
    for pb in arm.pose.bones:
        pb.rotation_euler = (0.0, 0.0, 0.0)
    # set rest locations (pelvis is baked into the bones; do not override)
    bpy.context.view_layer.update()


def hide_all_other():
    for obj in bpy.data.objects:
        obj.select_set(False)


def export_lod(lod_name, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    clear_and_rest()
    for obj in bpy.data.objects:
        if obj.name.startswith("Mesh_Character_"):
            obj.hide_viewport = True
            obj.hide_render = True
    mesh = bpy.data.objects["Mesh_Character_" + lod_name]
    mesh.hide_viewport = False
    mesh.hide_render = False
    bpy.ops.object.select_all(action="DESELECT")
    mesh.select_set(True)
    arm = bpy.data.objects["OperativeSkeleton"]
    arm.select_set(True)
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.export_scene.fbx(filepath=out_path, use_selection=True, add_leaf_bones=False)


def export_action(action, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    arm = bpy.data.objects["OperativeSkeleton"]
    # bind the armature to the targeted action only
    arm.animation_data_clear()
    arm.animation_data_create()
    arm.animation_data.action = action
    try:
        arm.animation_data.action_slot = arm.animation_data.action_suitable_slots[0]
    except Exception:
        pass
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=out_path, use_selection=True, add_leaf_bones=False)
    clear_and_rest()
    # restore visible LOD0
    for obj in bpy.data.objects:
        if obj.name.startswith("Mesh_Character_"):
            obj.hide_viewport = False
            obj.hide_render = False


def main():
    scene = bpy.context.scene
    action_names = sorted(a.name for a in bpy.data.actions)

    # 1. Static LOD exports (neutral pose, no animation)
    for lod_name in LOD_NAMES:
        out_path = f"{OUT}_{lod_name}.fbx"
        export_lod(lod_name, out_path)
        print("EXPORTED", out_path)

    # 2. Per-action animation exports
    anim_dir = f"{OUT}_animations"
    os.makedirs(anim_dir, exist_ok=True)
    for action_name in action_names:
        action = bpy.data.actions.get(action_name)
        if action is None:
            continue
        out_path = os.path.join(anim_dir, f"{action_name}.fbx")
        export_action(action, out_path)
        print("EXPORTED", out_path)


if __name__ == "__main__":
    main()
