"""Headless Unreal Editor script: import the FBX asset and build the showcase map."""
import unreal
import os

ROOT = "/home/candidate/workspace/MorphRig"
MESH_DIR = "/Game/MorphRig/Meshes"
ANIM_DIR = "/Game/MorphRig/Animations"
MAT_DIR = "/Game/MorphRig/Materials"
MAP_DIR = "/Game/MorphRig/Maps"
AUDIO_DIR = "/Game/MorphRig/Audio"


def log(*a):
    unreal.log("MORPH_IMPORT " + " ".join(str(x) for x in a))


def ensure(path):
    if not unreal.EditorAssetLibrary.does_directory_exist(path):
        unreal.EditorAssetLibrary.make_directory(path)


def import_task(filename, destination, options, name=None):
    t = unreal.AssetImportTask()
    t.filename = filename
    t.destination_path = destination
    t.automated = True
    t.save = True
    t.replace_existing = True
    if name:
        t.destination_name = name
    if options:
        t.options = options
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    return list(t.imported_object_paths)


def pipeline_options(skeleton=None):
    p = unreal.InterchangeGenericAssetsPipeline()
    p.mesh_pipeline.import_morph_targets = True
    p.mesh_pipeline.import_static_meshes = False
    p.common_skeletal_meshes_and_animations_properties.try_auto_select_skeleton = True
    if skeleton:
        p.common_skeletal_meshes_and_animations_properties.skeleton = skeleton
    return p


def clean_anim_name(name):
    for prefix in ("OperativeOperative_Rig_", "Operative_", "Operative_Rig_",
                   "LOD1_Fresh_", "LOD2_Fresh_"):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def main():
    if unreal.EditorAssetLibrary.does_directory_exist("/Game/MorphRig"):
        unreal.EditorAssetLibrary.delete_directory("/Game/MorphRig")
    for p in (MESH_DIR, ANIM_DIR, MAT_DIR, MAP_DIR, AUDIO_DIR):
        ensure(p)

    main_fbx = os.path.join(ROOT, "export", "Operative.fbx")
    paths = import_task(main_fbx, MESH_DIR, pipeline_options(), name="Operative")
    log("IMPORTED_MAIN", len(paths))
    mesh = unreal.load_asset(MESH_DIR + "/Operative")
    skeleton = mesh.get_editor_property("skeleton") if mesh else None
    if not mesh or not skeleton:
        log("FATAL_NO_MESH")
        return
    log("MESH", mesh.get_name(), "SKELETON", skeleton.get_name(),
        "MORPHS", len(mesh.get_all_morph_target_names()),
        "BOUNDS_CM", mesh.get_bounds().box_extent.z * 2)

    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    anim_assets = [a for a in reg.get_assets_by_path(MESH_DIR, recursive=True)
                   if str(a.asset_class_path.asset_name) == "AnimSequence"]
    for a in anim_assets:
        obj = a.get_asset()
        clean = clean_anim_name(obj.get_name())
        dest = ANIM_DIR + "/" + clean
        try:
            unreal.EditorAssetLibrary.rename_asset(obj.get_path_name(), dest)
        except Exception as e:
            log("RENAME_FAIL", clean, str(e))
    log("ANIMS", len(anim_assets))

    for lod in (1, 2):
        f = os.path.join(ROOT, "export", "Operative_LOD%d.fbx" % lod)
        p = pipeline_options(skeleton)
        p.mesh_pipeline.frame_start = 0
        p.mesh_pipeline.frame_end = 0
        import_task(f, MESH_DIR, p, name="Operative_LOD%d" % lod)
        m = unreal.load_asset(MESH_DIR + "/Operative_LOD%d" % lod)
        log("LOD_ASSET", lod, m.get_name() if m else "NONE",
            "MORPHS", len(m.get_all_morph_target_names()) if m else -1)

    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        "M_Accent_TeamB", MAT_DIR, unreal.Material,
        unreal.MaterialFactoryNew())
    if mat:
        base = unreal.MaterialEditingLibrary.create_material_expression(
            mat, unreal.MaterialExpressionVectorParameter, -300, 0)
        base.set_editor_property("parameter_name", "Tint")
        base.set_editor_property("default_value",
                                 unreal.LinearColor(0.10, 0.62, 0.95, 1))
        unreal.MaterialEditingLibrary.connect_material_property(
            base, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
        unreal.MaterialEditingLibrary.recompile_material(mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mat)
        log("MATERIAL", mat.get_path_name())

    wav = os.path.join(ROOT, "source", "audio", "dialogue.wav")
    if os.path.exists(wav):
        log("AUDIO", import_task(wav, AUDIO_DIR, None, name="dialogue")[:2])
    build_map()
    log("DONE")


def spawn(eas, cls, loc, rot=None, scale=None):
    a = eas.spawn_actor_from_class(cls, unreal.Vector(*loc))
    if rot:
        a.set_actor_rotation(unreal.Rotator(*rot), False)
    if scale:
        a.set_actor_scale3d(unreal.Vector(*scale))
    return a


def make_cube(eas, loc, scale):
    a = spawn(eas, unreal.load_class(None, "/Script/Engine.StaticMeshActor"), loc)
    a.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube"))
    a.set_actor_scale3d(unreal.Vector(*scale))
    return a


def build_map():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.new_level(MAP_DIR + "/ShowcaseRoom")
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    make_cube(eas, (0, 0, -10), (30, 30, 20))
    make_cube(eas, (260, -160, 12), (200, 160, 24))
    ramp = make_cube(eas, (350, 180, 20), (220, 180, 40))
    ramp.set_actor_rotation(unreal.Rotator(0, -11.3, 0), False)
    make_cube(eas, (-300, 180, 7.5), (160, 120, 15))
    make_cube(eas, (-350, 270, 15), (160, 120, 30))
    for i in range(4):
        target = spawn(eas, unreal.load_class(None, "/Script/Engine.StaticMeshActor"),
                       (120 + i * 70, 260, 90))
        target.static_mesh_component.set_static_mesh(
            unreal.load_asset("/Engine/BasicShapes/Sphere"))
        target.set_actor_scale3d(unreal.Vector(18, 18, 18))
    station = spawn(eas, unreal.load_class(None, "/Script/Engine.StaticMeshActor"),
                    (-260, -220, 50))
    station.static_mesh_component.set_static_mesh(
        unreal.load_asset("/Engine/BasicShapes/Cylinder"))
    station.set_actor_scale3d(unreal.Vector(40, 40, 50))
    spawn(eas, unreal.load_class(None, "/Script/Engine.PlayerStart"), (0, 0, 95))
    for loc, intensity in (((400, -500, 700), 65), ((-400, -300, 600), 40),
                           ((0, 500, 800), 50)):
        light = spawn(eas, unreal.DirectionalLight, loc)
        light.set_actor_rotation(unreal.Rotator(-55, 30, 0), False)
        light.light_component.set_editor_property("intensity", intensity)
    cam = spawn(eas, unreal.CameraActor, (-330, 0, 240))
    cam.set_actor_rotation(unreal.Rotator(-15, 0, 0), False)
    les.save_current_level()
    log("MAP_SAVED")


if __name__ == "__main__":
    main()
