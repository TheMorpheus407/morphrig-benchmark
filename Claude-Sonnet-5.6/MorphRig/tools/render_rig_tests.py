"""Render the deformation stress poses (action rig_deformation_test) to one labelled contact sheet.

    blender -b source/Operative.blend -P tools/render_rig_tests.py -- [out.png]"""
import math
import os
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Vector

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(argv[0]) if argv else os.path.join(ROOT, "docs", "rig_deformation_tests.png")

rig = bpy.data.objects["Operative_Rig"]
rig.hide_render = True
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x, scene.render.resolution_y = 420, 560
scene.view_settings.view_transform = "Standard"
shading = scene.display.shading
shading.light, shading.color_type = "STUDIO", "TEXTURE"
world = scene.world or bpy.data.worlds.new("sheet_world")
scene.world = world
world.color = (0.2, 0.21, 0.24)
scene.display.render_aa = "8"

camera = bpy.data.cameras.new("sheet_camera")
camera.type, camera.ortho_scale = "ORTHO", 2.55
cam = bpy.data.objects.new("sheet_camera", camera)
scene.collection.objects.link(cam)
scene.camera = cam

floor = bpy.data.meshes.new("sheet_floor")
floor.from_pydata([(-2, -2, -0.003), (2, -2, -0.003), (2, 2, -0.003), (-2, 2, -0.003)], [], [(0, 1, 2, 3)])
material = bpy.data.materials.new("sheet_floor")
material.diffuse_color = (0.1, 0.11, 0.13, 1)
floor.materials.append(material)
scene.collection.objects.link(bpy.data.objects.new("sheet_floor", floor))

font = bpy.data.curves.new("sheet_label", "FONT")
font.size, font.align_x = 0.11, "CENTER"
white = bpy.data.materials.new("sheet_label")
white.diffuse_color = (0.95, 0.95, 0.95, 1)
font.materials.append(white)
label = bpy.data.objects.new("sheet_label", font)
scene.collection.objects.link(label)

act = bpy.data.actions["rig_deformation_test"]
rig.animation_data_create()
rig.animation_data.action = act
rig.animation_data.action_slot = act.slots[0]
markers = sorted(act.pose_markers, key=lambda m: m.frame)
tmp = os.path.join(tempfile.mkdtemp(), "tile.png")
columns = []
for marker in markers:
    scene.frame_set(marker.frame + 7)
    tiles = []
    for yaw in (0.0, 45.0, 90.0):
        angle = math.radians(yaw)
        direction = Vector((math.sin(angle), -math.cos(angle), 0.08)).normalized()
        cam.location = Vector((0, 0, 1.08)) + direction * 4.0
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (-direction).to_track_quat("-Z", "Y")
        font.body = marker.name.replace("_", " ") if yaw == 0.0 else ""
        label.location = Vector((0, -0.6, 2.24))
        label.rotation_euler = (math.radians(90), 0, 0)
        scene.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(tmp, check_existing=False)
        w, h = image.size
        pixels = np.empty(w * h * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        bpy.data.images.remove(image)
        tiles.append(pixels.reshape(h, w, 4)[::-1].copy())
    column = np.concatenate(tiles, axis=0)
    column[:, :3, :3] = 0.6
    columns.append(column)
sheet = np.concatenate(columns, axis=1)
h, w = sheet.shape[:2]
result = bpy.data.images.new("sheet", w, h, alpha=True)
result.pixels.foreach_set(np.ascontiguousarray(sheet[::-1]).ravel())
result.filepath_raw, result.file_format = OUT, "PNG"
result.save()
print("wrote", OUT)
