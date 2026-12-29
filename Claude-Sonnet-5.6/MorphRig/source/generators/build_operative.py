"""Build source/Operative.blend from scratch.

    blender -b --factory-startup -P build_operative.py -- [--no-bake] [--no-anim] [--out PATH]
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy

import mg_params
import mg_skeleton
import mg_character
import mg_blender
import mg_morphs
import mg_textures
import mg_unwrap
import mg_materials
import mg_rig


def log(*a):
    print("[build]", *a, flush=True)


def arg(name, default=None):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if name in argv:
        i = argv.index(name)
        if default is None:
            return True
        return argv[i + 1]
    return False if default is None else default


def new_collection(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def main():
    t0 = time.time()
    source = os.path.normpath(os.path.join(HERE, ".."))
    out = arg("--out", os.path.join(source, "Operative.blend"))
    texdir = os.path.join(source, "textures")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0      # no .blend1 backups next to the deliverable
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    sc.render.fps = mg_params.FPS
    sc.frame_start = 0
    sc.frame_end = 90

    col_char = new_collection("Operative")
    col_lod = new_collection("LODs", col_char)
    col_rig = new_collection("Rig")
    col_wgt = new_collection("Widgets")

    deform = mg_skeleton.build_armature(bpy, "Operative_Deform", col_char)
    meshes = {}
    stats = {}
    uv_layout = None
    for lod in (0, 1, 2):
        M, info = mg_character.build_mesh(lod)
        # every UV island gets its own texture space; LOD0 defines the layout shared by all LODs
        if uv_layout is None:
            uv_layout = mg_unwrap.layout(M)
            bpy.data.texts.new("morphrig_uv_layout.json").write(json.dumps(uv_layout))
        else:
            mg_unwrap.apply(M, uv_layout)
        ob = mg_blender.to_object(M, "SK_Operative_LOD%d" % lod, col_lod if lod else col_char, armature=deform)
        shapes = mg_morphs.compute(M)
        mg_morphs.apply_shape_keys(ob, M, shapes)
        meshes[lod] = ob
        stats[lod] = dict(triangles=M.tri_count(), vertices=len(M.co),
                          max_influences=max(len(w) for w in M.w))
        log("LOD%d" % lod, stats[lod])
        if lod == 0:
            if not arg("--no-bake"):
                mg_textures.bake_all(bpy, M, texdir)
                log("textures baked")
    mg_materials.build(texdir)
    log("materials")

    rig = mg_rig.build_control_rig(col_rig)
    mg_rig.widgets(rig, col_wgt)
    mg_rig.constrain_deform(deform, rig)
    for ob in meshes.values():
        mg_rig.drive_shape_keys(ob, rig)
    log("rig")

    deform.hide_set(True)
    col_wgt.hide_viewport = True
    col_wgt.hide_render = True
    for lod in (1, 2):
        meshes[lod].hide_set(True)
        meshes[lod].hide_render = True

    ui = os.path.join(HERE, "morphrig_ui.py")
    if os.path.exists(ui):
        txt = bpy.data.texts.new("morphrig_ui.py")
        with open(ui) as fh:
            txt.write(fh.read())
        txt.use_module = True

    if not arg("--no-anim"):
        import anim_build
        anim_build.build_all(bpy, rig, deform, meshes)
        log("animations")

    # the floor settling pass shows the low detail mesh: leave only LOD0 and the control rig visible
    deform.hide_set(True)
    for lod in (1, 2):
        meshes[lod].hide_set(True)

    # the default workspaces contain a file browser that remembers the build machine's home folder
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "FILE_BROWSER" and space.params:
                    # a fixed-size buffer keeps old bytes behind the terminator: overwrite all of it first
                    space.params.directory = b"x" * 1000
                    space.params.directory = b"//"

    bpy.context.view_layer.objects.active = rig
    for o in bpy.context.selected_objects:
        o.select_set(False)
    rig.select_set(True)
    rig.show_in_front = True
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    bpy.ops.file.make_paths_relative()
    # path fields are fixed-size buffers: the shorter relative path leaves the end of the absolute one behind it
    for image in bpy.data.images:
        path = image.filepath_raw
        if path:
            image.filepath_raw = "x" * 1000
            image.filepath_raw = path
    for sound in bpy.data.sounds:
        path = sound.filepath
        if path:
            sound.filepath = "x" * 1000
            sound.filepath = path
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    log("saved", out, "in %.1f s" % (time.time() - t0))


main()
