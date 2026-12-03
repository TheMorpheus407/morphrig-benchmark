"""Export the finished Blender asset: FBX mesh + named animation takes, LODs, textures."""
import sys, os, json, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "source", "Operative.blend")
EXP = os.path.join(ROOT, "export")

FBX_DEFAULTS = dict(
    use_selection=True, object_types={"ARMATURE", "MESH"},
    add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
    bake_anim_use_nla_strips=False, bake_anim_step=1.0,
    bake_anim_simplify_factor=0.0, bake_anim_force_startend_keying=True,
    apply_scale_options="FBX_SCALE_UNITS",
    axis_forward="-Z", axis_up="Y", mesh_smooth_type="FACE",
    use_mesh_modifiers=True, path_mode="COPY", embed_textures=False,
)


def select_only(names):
    bpy.ops.object.select_all(action="DESELECT")
    for n in names:
        ob = bpy.data.objects.get(n)
        if ob:
            ob.hide_viewport = False
            ob.hide_render = False
            ob.hide_set(False)
            ob.select_set(True)
    if names:
        bpy.context.view_layer.objects.active = bpy.data.objects[names[0]]


def export_fbx(path, names, actions=None, all_actions=False):
    kw = dict(FBX_DEFAULTS)
    kw["filepath"] = path
    if all_actions:
        kw["bake_anim_use_all_actions"] = True
    select_only(names)
    if actions:
        kw["bake_anim_use_all_actions"] = False
        kw["bake_anim"] = True
    bpy.ops.export_scene.fbx(**kw)
    return os.path.getsize(path)


def main():
    bpy.ops.wm.open_mainfile(filepath=SRC)
    sc = bpy.context.scene
    arm = bpy.data.objects["Operative_Rig"]
    anim_dir = os.path.join(EXP, "animations")
    os.makedirs(anim_dir, exist_ok=True)
    body_actions = [a for a in bpy.data.actions if not a.name.endswith("_Face")]
    face_actions = [a for a in bpy.data.actions if a.name.endswith("_Face")]

    # Main delivery FBX: LOD0 + skeleton + every named action as a take.
    for a in face_actions:
        bpy.data.actions.remove(a)
    sk = bpy.data.objects["Operative_LOD0"].data.shape_keys
    if sk and sk.animation_data:
        sk.animation_data.action = None
    size = export_fbx(os.path.join(EXP, "Operative.fbx"),
                      ["Operative_Rig", "Operative_LOD0"], all_actions=True)
    print("MAIN_FBX", size)

    # Separate LOD meshes (same skeleton, no animation) for UE LOD import.
    for lod in (1, 2):
        ob = bpy.data.objects["Operative_LOD%d" % lod]
        old = ob.name
        ob.name = "LOD%d_Operative" % lod
        export_fbx(os.path.join(EXP, "Operative_LOD%d.fbx" % lod),
                   ["Operative_Rig", ob.name])
        ob.name = old

    # One combined LOD FBX for UE's LODxx_Name auto-detection.
    for lod in (0, 1, 2):
        ob = bpy.data.objects["Operative_LOD%d" % lod]
        ob.name = "LOD%d_Operative" % lod
    export_fbx(os.path.join(EXP, "Operative_LODs.fbx"),
               ["Operative_Rig", "LOD0_Operative", "LOD1_Operative", "LOD2_Operative"])
    for lod in (0, 1, 2):
        bpy.data.objects["LOD%d_Operative" % lod].name = "Operative_LOD%d" % lod
    print("LOD_FBX_OK")

    # Named baked animation takes, one FBX per required ID (armature only).
    arm.animation_data_create()
    for a in body_actions:
        arm.animation_data.action = a
        a.use_fake_user = True
        fn = os.path.join(anim_dir, a.name + ".fbx")
        export_fbx(fn, ["Operative_Rig"])
    arm.animation_data.action = None

    # Textures
    texsrc = os.path.join(ROOT, "source", "textures")
    texdst = os.path.join(EXP, "textures")
    os.makedirs(texdst, exist_ok=True)
    for f in os.listdir(texsrc):
        if f.lower().endswith(".png"):
            shutil.copy2(os.path.join(texsrc, f), os.path.join(texdst, f))
    print("EXPORT_DONE", len(body_actions), "takes")


if __name__ == "__main__":
    main()
