#!/usr/bin/env python3
"""Import MORPHRIG exported assets into Unreal Engine 5.8 via UnrealEditor-Cmd Python.
Run:
  ue-exec '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' <uproject> \
     -run=pythonscript -script=<this file> -unattended -nosplash -nullrhi -stdout -FullStdOutLogOutput
"""
import unreal, os, json, time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
EXPORT = os.path.join(ROOT, "export")
DOCS = os.path.join(ROOT, "docs")
DEST = "/Game/Operative"
T0 = time.time()

def log(*a):
    print("[IMPORT]", *a, flush=True)

def safe_set(obj, prop, val):
    try:
        obj.set_editor_property(prop, val)
        return True
    except Exception as e:
        log("setprop warn", prop, e)
        return False

def main():
    # Ensure Interchange pipeline is active and used
    unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.Enable 1")
    unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 1")
    # Clean previous import / test folders
    eal = unreal.EditorAssetLibrary
    for path in ["/Game/Operative", "/Game/Test", "/Game/TestInter", "/Game/TestInter2", "/Game/TestMat", "/Game/TestRoot", "/Game/LegacyChar", "/Game/AnimTestA", "/Game/AnimTestB", "/Game/AnimTestC"]:
        if eal.does_directory_exist(path):
            eal.delete_directory(path)
    atools = unreal.AssetToolsHelpers.get_asset_tools()

    # ---------------- Textures ----------------
    tex_tasks = []
    tex_names = []
    tex_files = sorted([f for f in os.listdir(os.path.join(EXPORT, "textures")) if f.lower().endswith(".png")])
    for fn in tex_files:
        name = os.path.splitext(fn)[0]
        t = unreal.AssetImportTask()
        t.filename = os.path.join(EXPORT, "textures", fn)
        t.destination_path = DEST + "/Textures"
        t.destination_name = name
        t.automated = True
        t.save = True
        t.replace_existing = True
        tex_tasks.append(t)
        tex_names.append(name)
    atools.import_asset_tasks(tex_tasks)
    log("textures imported", len(tex_tasks), "t=%.1f" % (time.time() - T0))
    tex = {}
    for name in tex_names:
        tx = unreal.load_asset(DEST + "/Textures/" + name)
        if not tx:
            log("MISSING TEX", name)
            continue
        tex[name] = tx
        if name.endswith("_BaseColor") or name.endswith("_Emissive"):
            safe_set(tx, "compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
            safe_set(tx, "srgb", True)
        elif name.endswith("_Normal"):
            safe_set(tx, "compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            safe_set(tx, "srgb", False)
        elif name.endswith("_ORM") or name.endswith("_Roughness"):
            safe_set(tx, "compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
            safe_set(tx, "srgb", False)
        # keep quality settings decent
        safe_set(tx, "mip_gen_settings", unreal.TextureMipGenSettings.TMGS_FROM_TEXTURE_GROUP)
    log("textures processed", len(tex))

    # ---------------- Materials ----------------
    mel = unreal.MaterialEditingLibrary

    def make_material(name, base_key, orm_key, normal_key, tint=None, emissive_key=None, emissive_color=None):
        full = DEST + "/Materials/" + name
        mat = unreal.load_asset(full)
        if mat:
            eal.delete_asset(full)
        mat = atools.create_asset(name, DEST + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
        def E(cls, x, y, **kw):
            e = mel.create_material_expression(mat, cls, x, y)
            for k, v in kw.items():
                try:
                    e.set_editor_property(k, v)
                except Exception as ex:
                    log("expr prop err", cls, k, ex)
            return e
        # base color
        btex = tex.get(base_key)
        if btex is not None:
            tb = E(unreal.MaterialExpressionTextureSample, -760, -260, texture=btex)
            if tint is not None:
                c = E(unreal.MaterialExpressionConstant3Vector, -760, -40, constant=unreal.LinearColor(tint[0], tint[1], tint[2], 1.0))
                mul = E(unreal.MaterialExpressionMultiply, -420, -180)
                mel.connect_material_expressions(tb, "RGB", mul, "A")
                mel.connect_material_expressions(c, "", mul, "B")
                mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)
            else:
                mel.connect_material_property(tb, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
        # ORM
        otex = tex.get(orm_key)
        if otex is not None:
            to = E(unreal.MaterialExpressionTextureSample, -760, 200, texture=otex,
                   sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
            mel.connect_material_property(to, "G", unreal.MaterialProperty.MP_ROUGHNESS)
            mel.connect_material_property(to, "B", unreal.MaterialProperty.MP_METALLIC)
        # Normal
        ntex = tex.get(normal_key)
        if ntex is not None:
            tn = E(unreal.MaterialExpressionTextureSample, -760, 520, texture=ntex,
                   sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
            mel.connect_material_property(tn, "RGB", unreal.MaterialProperty.MP_NORMAL)
        # Emissive
        if emissive_key is not None and emissive_color is not None:
            etex = tex.get(emissive_key)
            if etex is not None:
                te = E(unreal.MaterialExpressionTextureSample, -760, 820, texture=etex)
                ec = E(unreal.MaterialExpressionConstant3Vector, -760, 1040,
                       constant=unreal.LinearColor(emissive_color[0], emissive_color[1], emissive_color[2], 1.0))
                emul = E(unreal.MaterialExpressionMultiply, -420, 900)
                mel.connect_material_expressions(te, "RGB", emul, "A")
                mel.connect_material_expressions(ec, "", emul, "B")
                mel.connect_material_property(emul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        safe_set(mat, "used_with_skeletal_mesh", True)
        safe_set(mat, "used_with_static_mesh", True)
        safe_set(mat, "used_with_morph_targets", True)
        safe_set(mat, "two_sided", True)
        mel.layout_material_expressions(mat)
        mel.recompile_material(mat)
        eal.save_asset(full)
        return mat

    mats = {}
    mats["M_Skin"] = make_material("M_Skin", "T_Skin_BaseColor", "T_Skin_ORM", "T_Skin_Normal")
    mats["M_Suit"] = make_material("M_Suit", "T_Suit_BaseColor", "T_Suit_ORM", "T_Suit_Normal")
    mats["M_Armor"] = make_material("M_Armor", "T_Armor_BaseColor", "T_Armor_ORM", "T_Armor_Normal")
    mats["M_CyberMetal"] = make_material("M_CyberMetal", "T_CyberMetal_BaseColor", "T_CyberMetal_ORM", "T_CyberMetal_Normal")
    mats["M_Hair"] = make_material("M_Hair", "T_Hair_BaseColor", "T_Hair_ORM", "T_Hair_Normal")
    mats["M_EyeTeeth"] = make_material("M_EyeTeeth", "T_EyeTeeth_BaseColor", "T_EyeTeeth_ORM", "T_EyeTeeth_Normal")
    mats["M_Mouth"] = make_material("M_Mouth", "T_Mouth_BaseColor", "T_Mouth_ORM", "T_Mouth_Normal")
    # Accent has two team variants sharing pattern textures, distinguished by colour & emission
    mats["M_Accent_Cyan"] = make_material("M_Accent_Cyan", "T_Accent_BaseColor", "T_Accent_ORM", "T_Accent_Normal",
                                          tint=(0.02, 0.55, 0.80), emissive_key="T_Accent_Emissive",
                                          emissive_color=(0.04, 1.10, 1.70))
    mats["M_Accent_Amber"] = make_material("M_Accent_Amber", "T_Accent_BaseColor", "T_Accent_ORM", "T_Accent_Normal",
                                           tint=(0.85, 0.30, 0.03), emissive_key="T_Accent_Emissive",
                                           emissive_color=(1.70, 0.55, 0.03))

    def make_solid_material(name, color, roughness, metallic, emission=None, emission_strength=1.0):
        full = DEST + "/Materials/" + name
        if unreal.load_asset(full):
            eal.delete_asset(full)
        mat = atools.create_asset(name, DEST + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
        def E(cls, x, y, **kw):
            e = mel.create_material_expression(mat, cls, x, y)
            for k, v in kw.items():
                try:
                    e.set_editor_property(k, v)
                except Exception as ex:
                    log("solid expr err", cls, k, ex)
            return e
        c = E(unreal.MaterialExpressionConstant3Vector, -400, -100, constant=unreal.LinearColor(color[0], color[1], color[2], 1.0))
        mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
        r = E(unreal.MaterialExpressionConstant, -400, 120, r=roughness)
        mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
        m = E(unreal.MaterialExpressionConstant, -400, 220, r=metallic)
        mel.connect_material_property(m, "", unreal.MaterialProperty.MP_METALLIC)
        if emission is not None:
            e = E(unreal.MaterialExpressionConstant3Vector, -400, 340, constant=unreal.LinearColor(emission[0]*emission_strength, emission[1]*emission_strength, emission[2]*emission_strength, 1.0))
            mel.connect_material_property(e, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        safe_set(mat, "used_with_static_mesh", True)
        safe_set(mat, "used_with_skeletal_mesh", True)
        safe_set(mat, "used_with_morph_targets", True)
        mel.recompile_material(mat)
        eal.save_asset(full)
        return mat

    mats["M_RoomFloor"] = make_solid_material("M_RoomFloor", (0.065, 0.075, 0.090), 0.72, 0.05)
    mats["M_RoomWall"] = make_solid_material("M_RoomWall", (0.022, 0.028, 0.040), 0.85, 0.02)
    mats["M_Target"] = make_solid_material("M_Target", (0.38, 0.44, 0.50), 0.38, 0.65)
    log("materials created", list(mats.keys()), "t=%.1f" % (time.time() - T0))

    # ---------------- Character skeletal mesh ----------------
    t = unreal.AssetImportTask()
    t.filename = os.path.join(EXPORT, "Operative.fbx")
    t.destination_path = DEST + "/Meshes"
    t.destination_name = "Operative"
    t.automated = True
    t.save = True
    t.replace_existing = True
    opts = unreal.FbxImportUI()
    opts.import_mesh = True
    opts.import_as_skeletal = True
    opts.import_animations = False
    opts.import_materials = False
    opts.import_textures = False
    opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_SKELETAL_MESH
    smd = opts.skeletal_mesh_import_data
    smd.set_editor_property("import_morph_targets", True)
    smd.set_editor_property("import_mesh_lods", False)
    smd.set_editor_property("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
    t.options = opts
    atools.import_asset_tasks([t])
    mesh = unreal.load_asset(DEST + "/Meshes/Operative")
    skel = unreal.load_asset(DEST + "/Meshes/Operative_Skeleton")
    log("character imported", mesh, skel)
    if not mesh or not skel:
        raise RuntimeError("Character import failed")
    # Assign materials by slot name
    mesh_mats = list(mesh.get_editor_property("materials"))
    for i, sm in enumerate(mesh_mats):
        slot_name = str(sm.get_editor_property("material_slot_name"))
        mat = mats.get(slot_name)
        if mat:
            sm.set_editor_property("material_interface", mat)
            mesh_mats[i] = sm
    mesh.set_editor_property("materials", mesh_mats)
    eal.save_asset(DEST + "/Meshes/Operative")
    # Sockets (metadata + engine sockets at key bones for convenience)
    # Name & parent from skeleton reference pose names
    ref_bones = list(skel.get_reference_pose().get_bone_names())
    log("skeleton bones", len(ref_bones), ref_bones[:6], "morphs", len(mesh.get_editor_property("morph_targets")))
    # Import LODs 1 and 2 into the same skeletal mesh
    sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
    lod_results = []
    for lod_i, fname in [(1, "Operative_LOD1.fbx"), (2, "Operative_LOD2.fbx")]:
        try:
            rc = sub.import_lod(mesh, lod_i, os.path.join(EXPORT, fname))
            lod_results.append((lod_i, fname, rc))
            log("import_lod", lod_i, "rc", rc)
        except Exception as e:
            log("import_lod ERR", lod_i, e)
            lod_results.append((lod_i, fname, str(e)))
    try:
        lod_count = sub.get_lod_count(mesh)
        log("lod_count after import_lod", lod_count)
        if lod_count < 3:
            log("regenerating LODs to 3")
            sub.regenerate_lod(mesh, 3)
            log("lod_count after regenerate", sub.get_lod_count(mesh))
    except Exception as e:
        log("lod count err", e)
    eal.save_asset(DEST + "/Meshes/Operative")

    # ---------------- Static props ----------------
    for pname in ("PowerCell", "Beacon"):
        st = unreal.AssetImportTask()
        st.filename = os.path.join(EXPORT, pname + ".fbx")
        st.destination_path = DEST + "/Meshes"
        st.destination_name = pname
        st.automated = True
        st.save = True
        st.replace_existing = True
        so = unreal.FbxImportUI()
        so.import_mesh = True
        so.import_as_skeletal = False
        so.import_animations = False
        so.import_materials = False
        so.import_textures = False
        so.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH
        st.options = so
        atools.import_asset_tasks([st])
        sm = unreal.load_asset(DEST + "/Meshes/" + pname)
        log("prop imported", pname, sm, list(st.imported_object_paths))
        if sm:
            try:
                pm = list(sm.get_editor_property("static_materials"))
                for i, s in enumerate(pm):
                    sn = str(s.get_editor_property("material_slot_name"))
                    pm_mat = mats.get(sn) or mats.get("M_CyberMetal")
                    s.set_editor_property("material_interface", pm_mat)
                    pm[i] = s
                sm.set_editor_property("static_materials", pm)
                eal.save_asset(DEST + "/Meshes/" + pname)
            except Exception as e:
                log("prop mat err", pname, e)

    # ---------------- Animations ----------------
    with open(os.path.join(DOCS, "animation_manifest.json")) as f:
        manifest = json.load(f)
    entries = manifest["entries"]
    imported_anims = []
    failed = []
    for i, e in enumerate(entries):
        cid = e["id"]
        at = unreal.AssetImportTask()
        at.filename = os.path.join(EXPORT, "animations", cid + ".fbx")
        at.destination_path = DEST + "/Animations"
        at.destination_name = cid
        at.automated = True
        at.save = True
        at.replace_existing = True
        ao = unreal.FbxImportUI()
        ao.import_mesh = False
        ao.import_as_skeletal = True
        ao.import_animations = True
        ao.import_materials = False
        ao.import_textures = False
        ao.mesh_type_to_import = unreal.FBXImportType.FBXIT_ANIMATION
        ao.skeleton = skel
        at.options = ao
        try:
            atools.import_asset_tasks([at])
            anim = unreal.load_asset(DEST + "/Animations/" + cid)
            if not anim:
                failed.append((cid, list(at.imported_object_paths)))
            else:
                imported_anims.append((cid, round(anim.get_play_length(), 4)))
        except Exception as ex:
            failed.append((cid, str(ex)))
        if (i + 1) % 16 == 0:
            log("animations", i + 1, "/", len(entries), "t=%.1f" % (time.time() - T0))
    log("animations imported", len(imported_anims), "failed", len(failed), failed[:5])

    # ---------------- Audio ----------------
    wt = unreal.AssetImportTask()
    wt.filename = os.path.join(ROOT, "source", "audio", "dialogue.wav")
    wt.destination_path = DEST + "/Audio"
    wt.destination_name = "dialogue"
    wt.automated = True
    wt.save = True
    wt.replace_existing = True
    atools.import_asset_tasks([wt])
    log("audio imported", list(wt.imported_object_paths))

    # ---------------- Create showcase map ----------------
    try:
        les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
        ok = les.new_level(DEST + "/ShowcaseMap")
        log("new_level", ok)
        les.save_current_level()
    except Exception as e:
        log("map err", e)
        # fallback duplicate engine entry map? try save_current_level into path via editor level utils
        try:
            els = unreal.EditorLevelLibrary
            els.new_level(DEST + "/ShowcaseMap")
            els.save_current_level()
            log("map fallback ok")
        except Exception as e2:
            log("map fallback err", e2)

    # Save all
    eal.save_directory(DEST, only_if_is_dirty=False, recursive=True)

    # ---------------- Report ----------------
    report = {
        "unreal_engine": unreal.SystemLibrary.get_engine_version(),
        "meshes": {
            "Operative": {"morph_targets": len(mesh.get_editor_property("morph_targets")),
                          "morph_names": list(mesh.get_all_morph_target_names()),
                          "material_slots": [str(m.material_slot_name) for m in mesh.get_editor_property("materials")],
                          "lod_count": sub.get_lod_count(mesh),
                          "skeleton": skel.get_path_name(),
                          "skeleton_bone_count": len(ref_bones),
                          "skeleton_bones_preview": [str(b) for b in ref_bones[:10]],
                          "bounds_extent_cm": [round(mesh.get_bounds().box_extent.x, 2), round(mesh.get_bounds().box_extent.y, 2), round(mesh.get_bounds().box_extent.z, 2)],
                          "lod_import_results": lod_results},
        },
        "materials": sorted(mats.keys()),
        "textures_imported": len(tex),
        "animations_imported": len(imported_anims),
        "animations_failed": failed,
        "animation_lengths": imported_anims,
        "dialogue_audio": "imported" if unreal.load_asset(DEST + "/Audio/dialogue") else "failed",
        "import_seconds": round(time.time() - T0, 1),
    }
    with open(os.path.join(DOCS, "ue_import_report.json"), "w") as f:
        json.dump(report, f, indent=2)
    log("DONE", "animations", len(imported_anims), "failed", len(failed), "t=%.1f" % (time.time() - T0))

if __name__ == "__main__":
    main()
