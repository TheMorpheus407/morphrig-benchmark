"""Export per-animation FBX files with baked animation.

Usage:
  blender -b <blend_file> --factory-startup -noaudio -P export_animations.py -- <out_dir>
"""
import bpy
import sys
import os

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_DIR = argv[0]

os.makedirs(OUT_DIR, exist_ok=True)

arm = bpy.data.objects["OperativeSkeleton"]
action_snapshot = list(bpy.data.actions)
action_names = sorted(a.name for a in action_snapshot)
print(f"Exporting {len(action_names)} animations to {OUT_DIR}")

for i, action_name in enumerate(action_names):
    action = next(a for a in action_snapshot if a.name == action_name)
    # remove other actions to make the export path reliable
    for a in list(bpy.data.actions):
        if a.name != action_name:
            bpy.data.actions.remove(a)

    arm.animation_data_clear()
    arm.animation_data_create()
    arm.animation_data.action = action
    try:
        arm.animation_data.action_slot = arm.animation_data.action_suitable_slots[0]
    except Exception:
        pass

    for pb in arm.pose.bones:
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.location = (0.0, 0.0, 0.0)

    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm

    out_path = os.path.join(OUT_DIR, f"{action_name}.fbx")
    try:
        bpy.ops.export_scene.fbx(
            filepath=out_path,
            use_selection=True,
            add_leaf_bones=False,
            bake_anim=True,
            bake_anim_step=2.0,
        )
        print(f"  [{i + 1}/{len(action_names)}] exported {action_name}")
    except Exception as e:
        print(f"  [{i + 1}/{len(action_names)}] FAILED {action_name}: {e}")

print("DONE")
