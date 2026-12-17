"""Import the authored interchange asset and save the runnable showcase map."""
import json
from pathlib import Path
import shutil
import traceback

import unreal as ue


ROOT = Path(__file__).resolve().parents[1]
GAME = "/Game/Operative"
EXPORT = ROOT / "export"
ASSETS = ue.EditorAssetLibrary
TOOLS = ue.AssetToolsHelpers.get_asset_tools()
REPORT = {"animations": [], "face_poses": [], "lods": [], "textures": []}


def settings(obj, **properties):
    for key, value in properties.items():
        obj.set_editor_property(key, value)
    return obj


def imported(filename, destination, name, options=None, factory=None):
    if not filename.is_file():
        raise RuntimeError(f"Missing input {filename.relative_to(ROOT)}")
    task = settings(
        ue.AssetImportTask(), filename=str(filename), destination_path=destination,
        destination_name=name, automated=True, replace_existing=True, save=True,
    )
    if options is not None:
        task.set_editor_property("options", options)
    if factory is not None:
        task.set_editor_property("factory", factory)
    TOOLS.import_asset_tasks([task])
    paths = list(task.get_editor_property("imported_object_paths"))
    wanted = f"{destination}/{name}.{name}"
    if wanted not in paths and not ASSETS.does_asset_exist(wanted):
        raise RuntimeError(f"Import of {filename.name} did not create {wanted}: {paths}")
    return ASSETS.load_asset(wanted)


def fbx_options(animation=False, skeleton=None):
    mesh_type = (
        ue.FBXImportType.FBXIT_ANIMATION if animation
        else ue.FBXImportType.FBXIT_SKELETAL_MESH
    )
    ui = settings(
        ue.FbxImportUI(), automated_import_should_detect_type=False,
        mesh_type_to_import=mesh_type, original_import_type=mesh_type,
        import_as_skeletal=True, import_mesh=not animation,
        import_animations=animation, skeleton=skeleton,
        import_materials=False, import_textures=False, create_physics_asset=False,
    )
    component = ui.get_editor_property(
        "anim_sequence_import_data" if animation else "skeletal_mesh_import_data"
    )
    settings(component, convert_scene=True, force_front_x_axis=True, convert_scene_unit=True)
    if animation:
        settings(
            component, use_default_sample_rate=True, import_bone_tracks=True,
            import_custom_attribute=True, preserve_local_transform=False,
        )
    else:
        settings(
            component, import_morph_targets=True, import_mesh_lods=False,
            normal_import_method=ue.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
        )
    return ui


def create_material(name, color, roughness, metalness, texture=None, packed=None, normal=None, detail=False):
    library = ue.MaterialEditingLibrary
    path = f"{GAME}/Materials/{name}.{name}"
    material = ASSETS.load_asset(path) if ASSETS.does_asset_exist(path) else TOOLS.create_asset(
        name, f"{GAME}/Materials", ue.Material, ue.MaterialFactoryNew()
    )
    library.delete_all_material_expressions(material)

    def expr(kind, x, y):
        return library.create_material_expression(material, kind, x, y)

    tint = expr(ue.MaterialExpressionVectorParameter, -650, -160)
    settings(tint, parameter_name="Tint", default_value=ue.LinearColor(*color, 1))
    uv = expr(ue.MaterialExpressionTextureCoordinate, -1220, -170) if detail else None
    if uv:
        settings(uv, coordinate_index=1)
    if name == "M_normal_view":
        world = expr(ue.MaterialExpressionPixelNormalWS, -625, -160)
        multiply = expr(ue.MaterialExpressionMultiply, -420, -160)
        half = expr(ue.MaterialExpressionConstant, -620, -35)
        settings(half, r=0.5)
        add = expr(ue.MaterialExpressionAdd, -220, -160)
        library.connect_material_expressions(world, "", multiply, "A")
        library.connect_material_expressions(half, "", multiply, "B")
        library.connect_material_expressions(multiply, "", add, "A")
        library.connect_material_expressions(half, "", add, "B")
        settings(material, shading_model=ue.MaterialShadingModel.MSM_UNLIT)
        library.connect_material_property(add, "", ue.MaterialProperty.MP_EMISSIVE_COLOR)
    elif texture:
        sample = expr(ue.MaterialExpressionTextureSample, -970, -300)
        settings(sample, texture=texture)
        if uv:
            library.connect_material_expressions(uv, "", sample, "UVs")
        multiply = expr(ue.MaterialExpressionMultiply, -350, -260)
        library.connect_material_expressions(sample, "RGB", multiply, "A")
        library.connect_material_expressions(tint, "", multiply, "B")
        library.connect_material_property(multiply, "", ue.MaterialProperty.MP_BASE_COLOR)
    else:
        library.connect_material_property(tint, "", ue.MaterialProperty.MP_BASE_COLOR)

    if packed:
        sample = expr(ue.MaterialExpressionTextureSample, -550, 150)
        settings(sample, texture=packed, sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
        if uv:
            library.connect_material_expressions(uv, "", sample, "UVs")
        for channel, output in [
            ("R", ue.MaterialProperty.MP_AMBIENT_OCCLUSION),
            ("G", ue.MaterialProperty.MP_ROUGHNESS),
            ("B", ue.MaterialProperty.MP_METALLIC),
        ]:
            library.connect_material_property(sample, channel, output)
    else:
        for index, (prop, value) in enumerate([
            (ue.MaterialProperty.MP_ROUGHNESS, roughness),
            (ue.MaterialProperty.MP_METALLIC, metalness),
        ]):
            constant = expr(ue.MaterialExpressionConstant, -550, 40 + index * 120)
            settings(constant, r=value)
            library.connect_material_property(constant, "", prop)

    if normal:
        sample = expr(ue.MaterialExpressionTextureSample, -490, 355)
        settings(sample, texture=normal, sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        if uv:
            library.connect_material_expressions(uv, "", sample, "UVs")
        library.connect_material_property(sample, "RGB", ue.MaterialProperty.MP_NORMAL)

    if name in {"M_accent", "M_signal_teal", "M_signal_red", "M_signal_white"}:
        strength = expr(ue.MaterialExpressionConstant, -575, 420)
        settings(strength, r=3.2 if name != "M_accent" else 1.7)
        multiply = expr(ue.MaterialExpressionMultiply, -280, 410)
        library.connect_material_expressions(tint, "", multiply, "A")
        library.connect_material_expressions(strength, "", multiply, "B")
        library.connect_material_property(multiply, "", ue.MaterialProperty.MP_EMISSIVE_COLOR)

    if name in {"M_skin", "M_fabric", "M_armor", "M_trim", "M_accent", "M_dark", "M_face", "M_rubber", "M_normal_view"}:
        material.set_editor_property("used_with_skeletal_mesh", True)
    library.recompile_material(material)
    ASSETS.save_loaded_asset(material, only_if_is_dirty=False)
    return material


def surface_materials():
    palette = {
        "skin": ((0.39, 0.19, 0.12), 0.62, 0.0),
        "fabric": ((0.023, 0.041, 0.051), 0.76, 0.0),
        "armor": ((0.12, 0.16, 0.18), 0.34, 0.48),
        "trim": ((0.32, 0.28, 0.19), 0.41, 0.65),
        "accent": ((0.018, 0.62, 0.45), 0.26, 0.27),
        "dark": ((0.016, 0.025, 0.034), 0.5, 0.12),
        "face": ((1, 1, 1), 0.49, 0.0),
        "rubber": ((0.029, 0.036, 0.044), 0.89, 0.0),
        "normal_view": ((0.5, 0.5, 0.5), 0.53, 0.0),
        "floor": ((0.10, 0.15, 0.18), 0.86, 0.04),
        "panel": ((0.049, 0.081, 0.103), 0.62, 0.12),
        "stripe": ((0.48, 0.30, 0.12), 0.53, 0.12),
        "signal_teal": ((0.02, 0.76, 0.46), 0.25, 0.1),
        "signal_red": ((0.98, 0.18, 0.05), 0.25, 0.1),
        "signal_white": ((0.63, 0.78, 0.85), 0.25, 0.1),
    }
    custom = ROOT / "docs" / "material_and_lod_report.json"
    if custom.exists():
        data = json.loads(custom.read_text())
        for name, material in data.get("materials", {}).items():
            color = material.get("base_color_linear")
            if color is None:
                color = [
                    c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                    for c in material["base_color_srgb"][:3]
                ]
            palette[name] = (tuple(color[:3]), material["roughness"], material["metallic"])

    textures = {}
    for filename in sorted((EXPORT / "textures").glob("*.png")):
        texture = imported(filename, f"{GAME}/Textures", filename.stem)
        if filename.stem.lower().endswith(("_orm", "_roughness", "_metallic")):
            settings(texture, srgb=False, compression_settings=ue.TextureCompressionSettings.TC_MASKS)
        if filename.stem.lower().endswith("_normal"):
            settings(texture, srgb=False, compression_settings=ue.TextureCompressionSettings.TC_NORMALMAP, flip_green_channel=True)
        ASSETS.save_loaded_asset(texture, only_if_is_dirty=False)
        textures[filename.stem.lower()] = texture
        REPORT["textures"].append(texture.get_path_name())

    materials = {}
    for name, (color, roughness, metalness) in palette.items():
        texture = textures.get(f"{name}_basecolor") or textures.get(f"{name}_base_color")
        packed = textures.get(f"{name}_orm")
        normal = textures.get(f"{name}_normal")
        if texture and name == "face":
            color = (1, 1, 1)
        materials[name] = create_material(
            "M_" + name, color, roughness, metalness, texture, packed, normal, name in {"armor", "fabric"},
        )
    return materials


def assign_materials(mesh, materials):
    slots = list(mesh.get_editor_property("materials"))
    for slot in slots:
        name = str(slot.get_editor_property("imported_material_slot_name")).lower()
        name = name.removeprefix("m_").removeprefix("mr_")
        if name not in materials:
            name = str(slot.get_editor_property("material_slot_name")).lower()
        if name not in materials:
            ue.log_warning(f"MorphRig: unmatched material slot {name}")
            continue
        settings(slot, material_interface=materials[name])
    mesh.set_editor_property("materials", slots)


def create_range():
    path = "/Game/Showcase/Range"
    if ASSETS.does_asset_exist(path):
        return
    subsystem = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    if not subsystem.new_level(path):
        raise RuntimeError(f"Could not create {path}")
    if not subsystem.save_current_level():
        raise RuntimeError(f"Could not save {path}")


def assign_sockets(mesh, skeleton):
    source = ROOT / "docs" / "skeleton_and_sockets.json"
    authored = json.loads(source.read_text())["sockets"]
    generated = sum(
        ue.MorphAssetTools.add_attachment_socket(mesh, info["name"], info["bone"])
        or ue.MorphAssetTools.add_attachment_socket(mesh, info["name"], info["bone"].replace(".", "_"))
        for info in authored
    )
    if generated != len(authored):
        raise RuntimeError(f"Only {generated}/{len(authored)} authored sockets matched the imported skeleton")
    REPORT["sockets"] = generated
    ASSETS.save_loaded_asset(skeleton, only_if_is_dirty=False)


def import_prop(name, materials):
    source = EXPORT / f"{name}.fbx"
    if not source.is_file():
        return
    ui = settings(
        ue.FbxImportUI(), automated_import_should_detect_type=False,
        mesh_type_to_import=ue.FBXImportType.FBXIT_STATIC_MESH,
        original_import_type=ue.FBXImportType.FBXIT_STATIC_MESH,
        import_mesh=True, import_as_skeletal=False, import_animations=False,
        import_materials=False, import_textures=False,
    )
    settings(
        ui.get_editor_property("static_mesh_import_data"), convert_scene=True, force_front_x_axis=True,
        convert_scene_unit=True, combine_meshes=True, auto_generate_collision=False,
        normal_import_method=ue.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
    )
    prop = imported(source, f"{GAME}/Props", name, ui)
    slots = list(prop.get_editor_property("static_materials"))
    for slot in slots:
        material = str(slot.get_editor_property("imported_material_slot_name")).lower()
        if material in materials:
            settings(slot, material_interface=materials[material])
    prop.set_editor_property("static_materials", slots)
    ASSETS.save_loaded_asset(prop, only_if_is_dirty=False)
    REPORT.setdefault("props", []).append(prop.get_path_name())


def write_animation(animation, root_motion=False):
    multiplier = ue.MorphAssetTools.restore_animation_root_binding(animation, root_motion)
    if multiplier <= 0:
        raise RuntimeError(f"Indeterminate root unit binding for {animation.get_path_name()}")
    if root_motion:
        settings(animation, use_normalized_root_motion_scale=False)
    ASSETS.save_loaded_asset(animation, only_if_is_dirty=False)
    return multiplier


def normalize_existing_animations():
    data = json.loads((ROOT / "docs" / "animation_manifest.json").read_text())
    counts = {}
    poses = ASSETS.list_assets(f"{GAME}/Face", recursive=False)
    paths = [
        (entry["unreal_asset"], entry["root_motion_policy"] == "root_motion")
        for entry in data["animations"]
    ] + [(path, False) for path in poses]
    for path, root_motion in paths:
        animation = ASSETS.load_asset(path)
        factor = write_animation(animation, root_motion)
        counts[factor] = counts.get(factor, 0) + 1
    ue.log(f"MORPHRIG_ANIMATION_UNITS {counts} for {len(paths)} native assets")
    report = ROOT / ".work" / "ue" / "animation_units.json"
    report.write_text(json.dumps({"asset_count": len(paths), "applied_root_binding_multiplier": counts}) + "\n")


def import_project():
    create_range()
    args = ue.SystemLibrary.get_command_line()
    if "-MorphNormalizeAnimations" in args:
        normalize_existing_animations()
        return
    if "-MorphMaterialsOnly" in args:
        surface_materials()
        ue.log("MORPHRIG_MATERIALS updated")
        return
    if "-MorphSocketsOnly" in args:
        mesh = ASSETS.load_asset(f"{GAME}/Operative.Operative")
        assign_sockets(mesh, mesh.get_editor_property("skeleton"))
        ASSETS.save_loaded_asset(mesh, only_if_is_dirty=False)
        ue.log(f"MORPHRIG_SOCKETS {REPORT['sockets']}")
        return
    if not (EXPORT / "Operative.fbx").is_file():
        raise RuntimeError("Range saved. Character FBX is still awaiting export.")
    materials = surface_materials()
    mesh = imported(EXPORT / "Operative.fbx", GAME, "Operative", fbx_options())
    skeleton = mesh.get_editor_property("skeleton")
    assign_sockets(mesh, skeleton)
    for name in ("Beacon", "Cell"):
        import_prop(name, materials)
    lod_subsystem = ue.get_editor_subsystem(ue.SkeletalMeshEditorSubsystem)
    for index in (1, 2):
        filename = EXPORT / f"Operative_LOD{index}.fbx"
        if filename.exists():
            value = lod_subsystem.import_lod(mesh, index, str(filename))
            REPORT["lods"].append({"index": index, "imported": int(value) == index})
            if int(value) != index:
                ue.log_error(f"MorphRig: could not import LOD{index}")
    assign_materials(mesh, materials)
    ASSETS.save_loaded_asset(mesh, only_if_is_dirty=False)

    bounds = mesh.get_bounds()
    REPORT["bounds_cm"] = [float(v) * 2 for v in (
        bounds.box_extent.x, bounds.box_extent.y, bounds.box_extent.z,
    )]
    REPORT["material_slots"] = [
        str(slot.get_editor_property("material_slot_name"))
        for slot in mesh.get_editor_property("materials")
    ]
    REPORT["skeleton"] = skeleton.get_path_name()
    REPORT["mesh"] = mesh.get_path_name()
    ue.log(f"MORPHRIG MESH {REPORT['bounds_cm']} slots {REPORT['material_slots']}; LODs {REPORT['lods']}")
    report = ROOT / ".work" / "ue" / "import_report.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    if "-MorphMeshOnly" in ue.SystemLibrary.get_command_line():
        report.write_text(json.dumps(REPORT, indent=2) + "\n")
        return

    manifest = ROOT / "docs" / "animation_manifest.json"
    data = json.loads(manifest.read_text())
    staged = ROOT / "unreal" / "Content" / "MorphRigData"
    staged.mkdir(parents=True, exist_ok=True)
    shutil.copy2(manifest, staged / manifest.name)
    names = set()
    errors = []
    for entry in data["animations"]:
        name = entry["id"]
        if name in names:
            raise RuntimeError(f"Duplicate animation: {name}")
        names.add(name)
        try:
            animation = imported(
                ROOT / entry["export_file"], f"{GAME}/Animations", name,
                fbx_options(animation=True, skeleton=skeleton),
            )
            is_root_motion = entry["root_motion_policy"] == "root_motion"
            settings(animation, enable_root_motion=is_root_motion)
            if is_root_motion:
                settings(animation, root_motion_root_lock=ue.RootMotionRootLock.ANIM_FIRST_FRAME)
            multiplier = write_animation(animation, is_root_motion)
            REPORT["animations"].append({
                "id": name, "path": animation.get_path_name(),
                "duration_seconds": float(animation.get_play_length()),
                "root_binding_multiplier": multiplier,
            })
        except Exception as error:
            errors.append(f"{name}: {error}")
    face_controls = []
    for filename in sorted((EXPORT / "face").glob("face_*.fbx")):
        try:
            asset = imported(
                filename, f"{GAME}/Face", filename.stem,
                fbx_options(animation=True, skeleton=skeleton),
            )
            write_animation(asset)
            REPORT["face_poses"].append(asset.get_path_name())
            face_controls.append(filename.stem)
        except Exception as error:
            errors.append(f"{filename.name}: {error}")
    (staged / "face_controls.txt").write_text("\n".join(face_controls) + "\n")
    wav = ROOT / "source" / "audio" / "dialogue.wav"
    if wav.exists():
        asset = imported(wav, f"{GAME}/Audio", "dialogue")
        REPORT["dialogue"] = asset.get_path_name()
        shutil.copy2(wav.with_suffix(".txt"), staged / "dialogue.txt")
    optional = ROOT / "source" / "audio" / "dialogue_alignment.json"
    if optional.exists():
        shutil.copy2(optional, staged / optional.name)

    REPORT["skeleton"] = skeleton.get_path_name()
    REPORT["mesh"] = mesh.get_path_name()
    REPORT["errors"] = errors
    report.write_text(json.dumps(REPORT, indent=2) + "\n")
    ue.log(f"MORPHRIG_IMPORT imported {len(REPORT['animations'])} clips and {len(REPORT['face_poses'])} face poses")
    if len(names) != 96 or errors:
        raise RuntimeError(f"Import was incomplete: {len(names)} manifest entries. Errors: {errors}")


try:
    import_project()
except Exception:
    ue.log_error(traceback.format_exc())
    raise
