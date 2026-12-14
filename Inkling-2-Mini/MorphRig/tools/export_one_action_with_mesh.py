"""Export ONE action FBX as the skeleton + minimal LOD2 mesh + animation.

Usage:
  blender -b <blend_file> --factory-startup -noaudio -P export_one_action_with_mesh.py -- <action_name> <out_path>
"""
import bpy
import sys
import os

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
action_name = argv[0]
out_path = argv[1]

os.makedirs(os.path.dirname(out_path), exist_ok=True)

arm = bpy.data.objects["OperativeSkeleton"]
set_action = False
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

for pb in arm.pose.bones:
    pb.rotation_euler = (0.0, 0.0, 0.0)
    pb.location = (0.0, 0.0, 0.0)

# show only LOD0 mesh and the armature
for obj in bpy.data.objects:
    if obj.type == "MESH":
        obj.hide_viewport = True
        obj.hide_render = True
mesh = bpy.data.objects["Mesh_Character_LOD0"]
mesh.hide_viewport = False
mesh.hide_render = False

bpy.ops.object.select_all(action="DESELECT")
mesh.select_set(True)
arm.select_set(True)
bpy.context.view_layer.objects.active = mesh

bpy.ops.export_scene.fbx(
    filepath=out_path,
    use_selection=True,
    add_leaf_bones=False,
    bake_anim=True,
    bake_anim_step=4.0,
)
print("EXPORTED", out_path)
