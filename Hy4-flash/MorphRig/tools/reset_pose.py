"""Reset the Operative to a clean rest pose (Blender background or Text Editor).

Usage: blender -b source/Operative.blend -P tools/reset_pose.py [-- --save]
"""
import bpy, sys

bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath) if False else None
arm = bpy.data.objects.get("Operative_Rig")
if not arm:
    raise RuntimeError("Open source/Operative.blend first")
for pb in arm.pose.bones:
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = (0, 0, 0)
    pb.location = (0, 0, 0)
    pb.scale = (1, 1, 1)
for ob in bpy.data.objects:
    if ob.type == "MESH" and ob.data.shape_keys:
        for k in ob.data.shape_keys.key_blocks:
            if k.name != "Basis":
                k.value = 0.0
if arm.animation_data:
    arm.animation_data.action = None
print("MORPHRIG_POSE_RESET")
if "--save" in sys.argv:
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
