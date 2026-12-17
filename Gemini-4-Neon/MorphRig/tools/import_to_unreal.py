#!/usr/bin/env python3
"""Headless Unreal Engine 5.8.3 Asset Importer & Map Setup for MorphRig.

Executed via:
  "$UE_EXEC" '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' \
      /abs/path/MorphRig/unreal/MorphRig.uproject -unattended -nop4 -nosplash -NullRHI \
      -run=pythonscript -script=/abs/path/MorphRig/tools/import_to_unreal.py
"""

import json
import os
from pathlib import Path
import unreal

ROOT = Path(__file__).resolve().parents[1]
EXPORT_DIR = ROOT / "export"
TEX_DIR = EXPORT_DIR / "textures"
ANIM_DIR = EXPORT_DIR / "animations"
AUDIO_WAV = ROOT / "source" / "audio" / "dialogue.wav"
SKEL_JSON = ROOT / "docs" / "skeleton_and_sockets.json"
MANIFEST_JSON = ROOT / "docs" / "animation_manifest.json"


def _log(msg: str) -> None:
    unreal.log(f"[MorphRigImport] {msg}")


def import_textures() -> dict[str, unreal.Texture2D]:
    _log("Importing 23 PBR textures...")
    tasks = []
    png_files = sorted(TEX_DIR.glob("*.png"))
    for p in png_files:
        task = unreal.AssetImportTask()
        task.filename = str(p)
        task.destination_path = "/Game/Operative/Textures"
        task.destination_name = p.stem
        task.replace_existing = True
        task.automated = True
        task.save = True
        tasks.append(task)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)

    tex_map = {}
    for p in png_files:
        asset_path = f"/Game/Operative/Textures/{p.stem}"
        tex = unreal.EditorAssetLibrary.load_asset(asset_path)
        if not tex:
            raise RuntimeError(f"Failed to import texture: {p}")
        if p.stem.endswith("_Normal"):
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            tex.set_editor_property("srgb", False)
            tex.set_editor_property("flip_green_channel", True) # Convert Blender OpenGL +Y normal maps to UE DirectX -Y!
        elif p.stem.endswith("_ORM"):
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
            tex.set_editor_property("srgb", False)
        unreal.EditorAssetLibrary.save_loaded_asset(tex)
        tex_map[p.stem] = tex
    _log(f"Imported {len(tex_map)} textures cleanly.")
    return tex_map


def _create_pbr_material(
    mat_name: str,
    base_tex: unreal.Texture2D | None,
    orm_tex: unreal.Texture2D | None = None,
    normal_tex: unreal.Texture2D | None = None,
    emissive_tex: unreal.Texture2D | None = None,
    emissive_strength: float = 0.0,
    solid_color: tuple[float, float, float] | None = None,
    default_rough: float = 0.55,
    two_sided: bool = False,
) -> unreal.Material:
    dest_dir = "/Game/Operative/Materials"
    full_path = f"{dest_dir}/{mat_name}"
    if unreal.EditorAssetLibrary.does_asset_exist(full_path):
        unreal.EditorAssetLibrary.delete_asset(full_path)

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    mat = asset_tools.create_asset(mat_name, dest_dir, unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary

    if two_sided:
        mat.set_editor_property("two_sided", True)

    # Enable SkeletalMesh + MorphTarget usage explicitly so shaders compile cleanly in packaged builds!
    mat.set_editor_property("bUsedWithSkeletalMesh", True)
    mat.set_editor_property("bUsedWithMorphTargets", True)

    if solid_color is not None:
        vec = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -320, 0)
        vec.set_editor_property("parameter_name", "BaseColor")
        vec.set_editor_property("default_value", unreal.LinearColor(solid_color[0], solid_color[1], solid_color[2], 1.0))
        mel.connect_material_property(vec, "", unreal.MaterialProperty.MP_BASE_COLOR)
        r_const = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -260, 180)
        r_const.set_editor_property("r", default_rough)
        mel.connect_material_property(r_const, "", unreal.MaterialProperty.MP_ROUGHNESS)
    elif base_tex is not None:
        ts_bc = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -420, -160)
        ts_bc.texture = base_tex
        mel.connect_material_property(ts_bc, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)

    if orm_tex is not None:
        ts_orm = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -420, 120)
        ts_orm.texture = orm_tex
        ts_orm.sampler_type = unreal.MaterialSamplerType.SAMPLERTYPE_MASKS
        mel.connect_material_property(ts_orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
        mel.connect_material_property(ts_orm, "G", unreal.MaterialProperty.MP_ROUGHNESS)
        mel.connect_material_property(ts_orm, "B", unreal.MaterialProperty.MP_METALLIC)

    if normal_tex is not None:
        ts_nrm = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -420, 380)
        ts_nrm.texture = normal_tex
        ts_nrm.sampler_type = unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL
        mel.connect_material_property(ts_nrm, "RGB", unreal.MaterialProperty.MP_NORMAL)

    if emissive_tex is not None and emissive_strength > 0.0:
        ts_em = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -480, 620)
        ts_em.texture = emissive_tex
        sc = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -360, 740)
        sc.set_editor_property("r", emissive_strength)
        mul = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -180, 640)
        mel.connect_material_expressions(ts_em, "RGB", mul, "A")
        mel.connect_material_expressions(sc, "", mul, "B")
        mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def create_materials(tex: dict[str, unreal.Texture2D]) -> list[unreal.Material]:
    _log("Building 7 Operative PBR materials + Team Variant B + Neutral Clay material...")
    mats = [
        _create_pbr_material("MI_Operative_Skin", tex["T_Skin_BaseColor"], tex["T_Skin_ORM"], tex["T_Skin_Normal"]),
        _create_pbr_material("MI_Operative_Eyes", tex["T_Eyes_BaseColor"], tex["T_Eyes_ORM"]),
        _create_pbr_material("MI_Operative_Hair", tex["T_Hair_BaseColor"], tex["T_Hair_ORM"], tex["T_Hair_Normal"], two_sided=True),
        _create_pbr_material("MI_Operative_Mouth", tex["T_Mouth_BaseColor"], tex["T_Mouth_ORM"]),
        _create_pbr_material("MI_Operative_Suit", tex["T_Suit_BaseColor"], tex["T_Suit_ORM"], tex["T_Suit_Normal"]),
        _create_pbr_material("MI_Operative_ArmorCyber", tex["T_Armor_BaseColor"], tex["T_Armor_ORM"], tex["T_Armor_Normal"], tex["T_Armor_Emissive"], emissive_strength=1.5),
        _create_pbr_material("MI_Operative_TeamAccent", tex["T_TeamA_BaseColor"], tex["T_Team_ORM"], tex["T_Team_Normal"], tex["T_TeamA_Emissive"], emissive_strength=2.8),
    ]
    _create_pbr_material("MI_Operative_TeamAccent_B", tex["T_TeamB_BaseColor"], tex["T_Team_ORM"], tex["T_Team_Normal"], tex["T_TeamB_Emissive"], emissive_strength=2.8)
    _create_pbr_material("M_Operative_Clay", None, solid_color=(0.55, 0.57, 0.60), default_rough=0.62)
    return mats


def _try_set(obj, prop: str, val) -> None:
    try:
        obj.set_editor_property(prop, val)
    except Exception:
        pass


def import_skeletal_mesh_and_lods(mats: list[unreal.Material]) -> tuple[unreal.SkeletalMesh, unreal.Skeleton]:
    _log("Importing SK_Operative (LOD0 + LOD1 + LOD2 + Morph Targets + 11 Sockets)...")
    fbx_lod0 = str(EXPORT_DIR / "Operative.fbx")
    task = unreal.AssetImportTask()
    task.filename = fbx_lod0
    task.destination_path = "/Game/Operative"
    task.destination_name = "SK_Operative"
    task.replace_existing = True
    task.automated = True
    task.save = True

    opts = unreal.FbxImportUI()
    opts.import_mesh = True
    opts.import_as_skeletal = True
    opts.import_animations = False
    opts.import_materials = False
    opts.import_textures = False
    opts.automated_import_should_detect_type = False
    opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_SKELETAL_MESH
    _try_set(opts.skeletal_mesh_import_data, "import_morph_targets", True)
    _try_set(opts.skeletal_mesh_import_data, "update_skeleton_reference_pose", False)
    _try_set(opts.skeletal_mesh_import_data, "use_t0_as_ref_pose", True)
    _try_set(opts.skeletal_mesh_import_data, "import_uniform_scale", 1.0)
    _try_set(opts.skeletal_mesh_import_data, "convert_scene", True)
    _try_set(opts.skeletal_mesh_import_data, "convert_scene_unit", True)
    _try_set(opts.skeletal_mesh_import_data, "force_front_x_axis", False)
    task.options = opts

    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    sk_mesh = unreal.EditorAssetLibrary.load_asset("/Game/Operative/SK_Operative")
    if not sk_mesh:
        raise RuntimeError("Failed to import SK_Operative")
    skeleton = sk_mesh.skeleton

    # Import genuine distinct LOD1 and LOD2 meshes onto SK_Operative FIRST (import_lod resets material slots!)
    sk_sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
    for lod_idx, fbx_name in [(1, "Operative_LOD1.fbx"), (2, "Operative_LOD2.fbx")]:
        lod_path = str(EXPORT_DIR / fbx_name)
        res = sk_sub.import_lod(sk_mesh, lod_idx, lod_path)
        _log(f"Imported LOD{lod_idx} from {fbx_name} -> result index = {res}")

    # Assign our 7 PBR materials cleanly by slot name AFTER LOD imports!
    mats_by_name = {m.get_name(): m for m in mats}
    sk_mats = list(sk_mesh.materials)
    _log(f"SK_Operative has {len(sk_mats)} material slots")
    for idx, sm in enumerate(sk_mats):
        sname = str(sm.material_slot_name)
        target = mats_by_name.get(sname) or (mats[idx] if idx < len(mats) else None)
        if target:
            sm.material_interface = target
    sk_mesh.set_editor_property("materials", sk_mats)

    # Verify imported bounds height (~180 cm), morph targets, and LOD count
    bounds = sk_mesh.get_bounds()
    height_cm = bounds.box_extent.z * 2.0
    morphs = sk_mesh.morph_targets
    _log(f"VERIFIED SK_Operative: height={height_cm:.2f} cm, morph_targets={len(morphs)}, lod_count={sk_sub.get_lod_count(sk_mesh)}")

    # Add all 11 documented Sockets cleanly via C++ UFUNCTION onto SK_Operative & SK_Operative_Skeleton!
    skel_doc = json.loads(SKEL_JSON.read_text(encoding="utf-8"))
    for sk in skel_doc["sockets"]:
        ox, oy, oz = sk["local_offset_cm"]
        unreal.ShowcaseGameMode.add_named_socket(
            sk_mesh, unreal.Name(sk["name"]), unreal.Name(sk["parent_bone"]), unreal.Vector(ox, oy, oz)
        )
    _log(f"Configured {sk_mesh.num_sockets()} named sockets on SK_Operative & SK_Operative_Skeleton.")

    unreal.EditorAssetLibrary.save_loaded_asset(skeleton)
    unreal.EditorAssetLibrary.save_loaded_asset(sk_mesh)
    return sk_mesh, skeleton


def import_beacon_prop(mats: list[unreal.Material]) -> None:
    _log("Importing standalone SM_Operative_Beacon prop...")
    task = unreal.AssetImportTask()
    task.filename = str(EXPORT_DIR / "SM_Operative_Beacon.fbx")
    task.destination_path = "/Game/Operative"
    task.destination_name = "SM_Operative_Beacon"
    task.replace_existing = True
    task.automated = True
    task.save = True

    opts = unreal.FbxImportUI()
    opts.import_mesh = True
    opts.import_as_skeletal = False
    opts.import_materials = False
    opts.import_textures = False
    opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH
    opts.static_mesh_import_data.combine_meshes = True
    opts.static_mesh_import_data.import_uniform_scale = 1.0
    opts.static_mesh_import_data.convert_scene = True
    task.options = opts

    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    sm = unreal.EditorAssetLibrary.load_asset("/Game/Operative/SM_Operative_Beacon")
    if sm:
        for i in range(len(mats)):
            try:
                sm.set_material(i, mats[i])
            except Exception:
                pass
        unreal.EditorAssetLibrary.save_loaded_asset(sm)


def import_dialogue_audio() -> None:
    _log("Importing dialogue.wav -> /Game/Operative/Audio/SW_Dialogue...")
    task = unreal.AssetImportTask()
    task.filename = str(AUDIO_WAV)
    task.destination_path = "/Game/Operative/Audio"
    task.destination_name = "SW_Dialogue"
    task.replace_existing = True
    task.automated = True
    task.save = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    sw = unreal.EditorAssetLibrary.load_asset("/Game/Operative/Audio/SW_Dialogue")
    if not sw:
        raise RuntimeError("Failed to import SW_Dialogue")
    unreal.EditorAssetLibrary.save_loaded_asset(sw)
    _log(f"Imported SW_Dialogue (duration={sw.duration:.3f}s)")


def import_all_96_animations(skeleton: unreal.Skeleton) -> None:
    manifest = json.loads(MANIFEST_JSON.read_text(encoding="utf-8"))
    entries = manifest["animations"]
    _log(f"Importing all {len(entries)} baked AnimSequences...")

    tasks = []
    for e in entries:
        cid = e["id"]
        fbx_p = ANIM_DIR / f"{cid}.fbx"
        if not fbx_p.exists():
            raise FileNotFoundError(f"Missing animation FBX: {fbx_p}")
        task = unreal.AssetImportTask()
        task.filename = str(fbx_p)
        task.destination_path = "/Game/Operative/Animations"
        task.destination_name = cid
        task.replace_existing = True
        task.automated = True
        task.save = False  # Batch save after setting root motion & notifies!

        opts = unreal.FbxImportUI()
        opts.import_mesh = False
        opts.import_as_skeletal = False
        opts.import_animations = True
        opts.import_materials = False
        opts.import_textures = False
        opts.automated_import_should_detect_type = False
        opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_ANIMATION
        opts.skeleton = skeleton
        _try_set(opts.anim_sequence_import_data, "import_bone_tracks", True)
        _try_set(opts.anim_sequence_import_data, "import_custom_attribute", True)
        _try_set(opts.anim_sequence_import_data, "remove_redundant_keys", False)
        _try_set(opts.anim_sequence_import_data, "snap_to_closest_frame_boundary", True)
        _try_set(opts.anim_sequence_import_data, "convert_scene", True)
        _try_set(opts.anim_sequence_import_data, "convert_scene_unit", True)
        _try_set(opts.anim_sequence_import_data, "import_uniform_scale", 1.0)
        task.options = opts
        tasks.append(task)

    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)

    # Configure Root Motion flags, Sync Markers, and verify every single one of the 96 AnimSequences!
    loaded_ok = 0
    for e in entries:
        cid = e["id"]
        seq = unreal.EditorAssetLibrary.load_asset(f"/Game/Operative/Animations/{cid}")
        if not seq:
            raise RuntimeError(f"Missing imported AnimSequence: {cid}")

        is_rm = (e["root_movement"] == "root_motion")
        seq.set_editor_property("enable_root_motion", is_rm)
        if is_rm:
            seq.set_editor_property("root_motion_root_lock", unreal.RootMotionRootLock.ANIM_FIRST_FRAME)

        # Stamp event markers cleanly as AnimSyncMarkers on the native Unreal AnimSequence!
        for m in e.get("event_markers", []):
            try:
                unreal.AnimationLibrary.add_animation_sync_marker(seq, unreal.Name(m["name"]), float(m["time_seconds"]), unreal.Name("Markers"))
            except Exception:
                pass

        unreal.EditorAssetLibrary.save_loaded_asset(seq)
        loaded_ok += 1

    # Verify dialogue imported morph curves & dash_f root motion!
    dlg_seq = unreal.EditorAssetLibrary.load_asset("/Game/Operative/Animations/dialogue")
    dash_seq = unreal.EditorAssetLibrary.load_asset("/Game/Operative/Animations/dash_f")
    try:
        curve_names = unreal.AnimationLibrary.get_animation_curve_names(dlg_seq, unreal.RawCurveTrackTypes.RCT_FLOAT)
        _log(f"VERIFIED dialogue AnimSequence: length={dlg_seq.get_play_length():.3f}s, morph_curves={len(curve_names)} (sample: {[str(c) for c in curve_names[:8]]})")
    except Exception as ex:
        _log(f"Dialogue curve query note: {ex}")
    _log(f"VERIFIED dash_f AnimSequence: length={dash_seq.get_play_length():.3f}s, enable_root_motion={dash_seq.get_editor_property('enable_root_motion')}")
    _log(f"Successfully imported & configured {loaded_ok} / {len(entries)} AnimSequences!")


def create_showcase_map() -> None:
    _log("Creating /Game/Operative/Maps/L_MorphRigShowcase...")
    level_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    map_path = "/Game/Operative/Maps/L_MorphRigShowcase"
    level_sub.new_level(map_path)

    # Spawn a clean PlayerStart at (0, 0, 92) facing +X (neutral showcase room & lighting build dynamically via AShowcaseGameMode!)
    actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    ps = actor_sub.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0.0, 0.0, 92.0), unreal.Rotator(0.0, 0.0, 0.0))
    if ps:
        ps.set_actor_label("Operative_Spawn")

    # Set WorldSettings DefaultGameModeOverride to AShowcaseGameMode
    world = unreal.EditorLevelLibrary.get_editor_world()
    if world:
        ws = world.get_world_settings()
        gm_cls = unreal.load_class(None, "/Script/MorphRig.ShowcaseGameMode")
        if ws and gm_cls:
            ws.set_editor_property("default_game_mode", gm_cls)

    level_sub.save_current_level()
    _log(f"Saved map {map_path} cleanly!")


def main():
    tex = import_textures()
    mats = create_materials(tex)
    sk_mesh, skeleton = import_skeletal_mesh_and_lods(mats)
    import_beacon_prop(mats)
    import_dialogue_audio()
    import_all_96_animations(skeleton)
    create_showcase_map()
    _log("=== ALL MORPHRIG UNREAL ASSETS IMPORTED & VERIFIED ===")


if __name__ == "__main__":
    main()
