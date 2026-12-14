"""Export one LOD's skeleton+mesh as static neutral-pose FBX.

Usage:
  blender -b <blend_file> --factory-startup -noaudio -P export_one_lod.py -- <lod_name> <out_path>
"""
import bpy
import sys
import os

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
lod_name = argv[0]
out_path = argv[1]

os.makedirs(os.path.dirname(out_path), exist_ok=True)

mesh = bpy.data.objects["Mesh_Character_" + lod_name]
arm = bpy.data.objects["OperativeSkeleton"]

# neutral rest pose for all bones
arm.animation_data_clear()
for pb in arm.pose.bones:
    pb.rotation_euler = (0.0, 0.0, 0.0)
    pb.location = (0.0, 0.0, 0.0)

# Unreal's importer recognizes Blender armatures by the node name
arm.name = "armature"

bpy.ops.object.select_all(action="DESELECT")
mesh.select_set(True)
arm.select_set(True)
bpy.context.view_layer.objects.active = mesh

bpy.ops.export_scene.fbx(
    filepath=out_path,
    use_selection=True,
    bake_anim=False,
    use_mesh_modifiers=False,
    add_leaf_bones=False,
    armature_nodetype='LIMBNODE',
)
print("EXPORTED", out_path)
