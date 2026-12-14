"""Export a single animation as FBX (bake animation baked to 2-frame step).

Usage:
  blender -b <blend_file> --factory-startup -noaudio -P export_one_action.py -- <action_name> <out_path>
"""
import bpy
import sys
import os

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
action_name = argv[0]
out_path = argv[1]

os.makedirs(os.path.dirname(out_path), exist_ok=True)

arm = bpy.data.objects["OperativeSkeleton"]
# remove all actions except the target one
for a in list(bpy.data.actions):
    if a.name != action_name:
        bpy.data.actions.remove(a)

action = bpy.data.actions[action_name]

arm.animation_data_clear()
arm.animation_data_create()
arm.animation_data.action = action
try:
    arm.animation_data.action_slot = arm.animation_data.action_suitable_slots[0]
except Exception:
    pass

# neutral rest pose for all bones before baking... but we don't want to clear the pose
# we keep the animation as-is; export handles the full timeline

# Unreal's importer recognizes Blender armatures by the node name
arm.name = "armature"

bpy.ops.object.select_all(action="DESELECT")
arm.select_set(True)
bpy.context.view_layer.objects.active = arm

bpy.ops.export_scene.fbx(
    filepath=out_path,
    use_selection=True,
    add_leaf_bones=False,
    armature_nodetype='LIMBNODE',
    bake_anim=True,
    bake_anim_step=4.0,
    use_mesh_modifiers=False,
)
print("EXPORTED", out_path)
