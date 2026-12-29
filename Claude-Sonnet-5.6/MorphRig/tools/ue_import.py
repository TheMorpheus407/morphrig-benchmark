"""Import the exported Operative into the Unreal project and build the showroom.

    UnrealEditor-Cmd <repo>/unreal/MorphRig.uproject -run=pythonscript -script=<repo>/tools/ue_import.py
        -unattended -nopause -nosplash -nullrhi

Reads export/ (written by tools/export_and_bake.py) and source/audio/, rebuilds /Game/MorphRig from scratch and
writes unreal/Saved/MorphImport/report.txt. The MorphRig editor module must be compiled first.
"""
import json
import os
import time

import unreal

PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
ROOT = os.path.dirname(PROJECT)
EXPORT = os.path.join(ROOT, "export")
AUDIO = os.path.join(ROOT, "source", "audio")
GAME = "/Game/MorphRig"

DATA = json.load(open(os.path.join(EXPORT, "unreal_import.json")))
REPORT = []
PROBLEMS = []

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary


def note(text):
    REPORT.append(text)
    unreal.log_warning("[import] " + text)


def problem(text):
    PROBLEMS.append(text)
    unreal.log_error("[import] PROBLEM " + text)


def save(asset):
    EAL.save_loaded_asset(asset, False)


def import_file(path, destination, name, options=None, factory=None):
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", path)
    task.set_editor_property("destination_path", destination)
    task.set_editor_property("destination_name", name)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", False)
    if options is not None:
        task.set_editor_property("options", options)
    if factory is not None:
        task.set_editor_property("factory", factory)
    asset_tools.import_asset_tasks([task])
    asset = unreal.load_asset("%s/%s.%s" % (destination, name, name))
    if asset is None:
        problem("import failed: %s" % path)
    return asset


# ---------------------------------------------------------------- textures
def import_textures():
    textures = {}
    folder = os.path.join(EXPORT, "textures")
    for filename in sorted(os.listdir(folder)):
        if not filename.endswith(".png"):
            continue
        name = filename[:-4]
        tex = import_file(os.path.join(folder, filename), GAME + "/Textures", name)
        if tex is None:
            continue
        if name.endswith("_Normal"):
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            tex.set_editor_property("srgb", False)
            tex.set_editor_property("flip_green_channel", True)  # source maps use the +Y convention
        elif name.endswith("_ORM") or name.endswith("_Mask"):
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
            tex.set_editor_property("srgb", False)
        save(tex)
        textures[name] = tex
    note("textures: %d" % len(textures))
    return textures


# ---------------------------------------------------------------- materials
def new_material(name, two_sided=False, skeletal=True, shading=None, blend=None):
    mat = asset_tools.create_asset(name, GAME + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
    mat.set_editor_property("two_sided", two_sided)
    if shading is not None:
        mat.set_editor_property("shading_model", shading)
    if blend is not None:
        mat.set_editor_property("blend_mode", blend)
    if skeletal:
        mat.set_editor_property("used_with_skeletal_mesh", True)
        mat.set_editor_property("used_with_morph_targets", True)
    return mat


def expr(mat, cls, x, y, **props):
    node = MEL.create_material_expression(mat, cls, x, y)
    for key, value in props.items():
        node.set_editor_property(key, value)
    return node


def link(a, out, b, pin):
    if not MEL.connect_material_expressions(a, out, b, pin):
        problem("material link %s.%s -> %s.%s" % (a.get_name(), out, b.get_name(), pin))


def output(node, out, prop):
    if not MEL.connect_material_property(node, out, prop):
        problem("material output %s.%s -> %s" % (node.get_name(), out, prop))


def constant(mat, value, x, y):
    return expr(mat, unreal.MaterialExpressionConstant, x, y, r=value)


def colour(mat, rgb, x, y):
    return expr(mat, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1))


def custom(mat, code, inputs, output_type, x, y):
    node = expr(mat, unreal.MaterialExpressionCustom, x, y)
    pins = []
    for pin in inputs:
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", pin)
        pins.append(entry)
    node.set_editor_property("inputs", pins)
    node.set_editor_property("code", code)
    node.set_editor_property("output_type", output_type)
    return node


def finish(mat):
    MEL.layout_material_expressions(mat)
    MEL.recompile_material(mat)
    save(mat)
    return mat


def pbr_master(name, textures, two_sided):
    mat = new_material(name, two_sided=two_sided)
    base = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, -200, parameter_name="BaseColor",
                texture=textures["T_Skin_BaseColor"])
    orm = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 100, parameter_name="ORM",
               texture=textures["T_Skin_ORM"], sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    normal = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 400, parameter_name="Normal",
                  texture=textures["T_Skin_Normal"], sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    specular = expr(mat, unreal.MaterialExpressionScalarParameter, -300, 500, parameter_name="Specular", default_value=0.4)
    lift = expr(mat, unreal.MaterialExpressionScalarParameter, -600, -360, parameter_name="SelfLight", default_value=0.0)
    glow = expr(mat, unreal.MaterialExpressionMultiply, -300, -300)
    link(base, "RGB", glow, "A")
    link(lift, "", glow, "B")
    output(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    output(base, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    output(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    output(orm, "G", unreal.MaterialProperty.MP_ROUGHNESS)
    output(orm, "B", unreal.MaterialProperty.MP_METALLIC)
    output(normal, "RGB", unreal.MaterialProperty.MP_NORMAL)
    output(specular, "", unreal.MaterialProperty.MP_SPECULAR)
    return finish(mat)


def instance(name, parent, textures, short, specular, self_light=0.0):
    mi = asset_tools.create_asset(name, GAME + "/Materials", unreal.MaterialInstanceConstant,
                                  unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, parent)
    for parameter, suffix in (("BaseColor", "BaseColor"), ("ORM", "ORM"), ("Normal", "Normal")):
        MEL.set_material_instance_texture_parameter_value(mi, parameter, textures["T_%s_%s" % (short, suffix)])
    MEL.set_material_instance_scalar_parameter_value(mi, "Specular", specular)
    MEL.set_material_instance_scalar_parameter_value(mi, "SelfLight", self_light)
    MEL.update_material_instance(mi)
    save(mi)
    return mi


def accent_material(textures):
    mat = new_material("M_Accent")
    mask = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, 0, parameter_name="Mask",
                texture=textures["T_Accent_Mask"], sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    team = expr(mat, unreal.MaterialExpressionVectorParameter, -900, 300, parameter_name="TeamColor",
                default_value=unreal.LinearColor(0.0080, 0.6445, 0.7454, 1))
    select = expr(mat, unreal.MaterialExpressionScalarParameter, -900, 450, parameter_name="IconSelect", default_value=0.0)
    mix = custom(mat, "return max(lerp(M.r, M.g, S), M.b);", ["M", "S"], unreal.CustomMaterialOutputType.CMOT_FLOAT1, -550, 100)
    link(mask, "RGB", mix, "M")
    link(select, "", mix, "S")
    base = custom(mat, "return lerp(float3(0.0076, 0.0093, 0.0135), C, m);", ["C", "m"],
                  unreal.CustomMaterialOutputType.CMOT_FLOAT3, -300, -100)
    link(team, "", base, "C")
    link(mix, "", base, "m")
    glow = custom(mat, "return C * m * 1.6;", ["C", "m"], unreal.CustomMaterialOutputType.CMOT_FLOAT3, -300, 200)
    link(team, "", glow, "C")
    link(mix, "", glow, "m")
    output(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
    output(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    output(constant(mat, 0.35, -300, 400), "", unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(mat)


def outline_material():
    """Inverted hull: only back faces of an expanded copy are drawn. Team B's outline is dashed."""
    mat = new_material("M_Outline", two_sided=True, shading=unreal.MaterialShadingModel.MSM_UNLIT,
                       blend=unreal.BlendMode.BLEND_MASKED)
    color = expr(mat, unreal.MaterialExpressionVectorParameter, -700, -200, parameter_name="Color",
                 default_value=unreal.LinearColor(0.0080, 0.6445, 0.7454, 1))
    dashed = expr(mat, unreal.MaterialExpressionScalarParameter, -900, 250, parameter_name="Dashed", default_value=0.0)
    width = expr(mat, unreal.MaterialExpressionScalarParameter, -900, 500, parameter_name="Width", default_value=0.9)
    side = expr(mat, unreal.MaterialExpressionTwoSidedSign, -900, 100)
    position = expr(mat, unreal.MaterialExpressionWorldPosition, -900, 350)
    mask = custom(mat, "float back = Side < 0 ? 1 : 0; float dash = D < 0.5 ? 1 : step(0.42, frac((P.z + P.x + P.y) / 7.0)); "
                       "return back * dash;", ["Side", "D", "P"], unreal.CustomMaterialOutputType.CMOT_FLOAT1, -500, 150)
    link(side, "", mask, "Side")
    link(dashed, "", mask, "D")
    link(position, "", mask, "P")
    normal = expr(mat, unreal.MaterialExpressionVertexNormalWS, -900, 650)
    offset = expr(mat, unreal.MaterialExpressionMultiply, -500, 550)
    link(normal, "", offset, "A")
    link(width, "", offset, "B")
    boost = expr(mat, unreal.MaterialExpressionMultiply, -450, -200)
    link(color, "", boost, "A")
    boost.set_editor_property("const_b", 1.4)
    output(boost, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    output(mask, "", unreal.MaterialProperty.MP_OPACITY_MASK)
    output(offset, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    return finish(mat)


def inspection_materials():
    clay = new_material("M_Clay")
    output(colour(clay, (0.32, 0.31, 0.30), -300, 0), "", unreal.MaterialProperty.MP_BASE_COLOR)
    output(constant(clay, 0.62, -300, 150), "", unreal.MaterialProperty.MP_ROUGHNESS)
    finish(clay)

    normals = new_material("M_Normals", two_sided=False, shading=unreal.MaterialShadingModel.MSM_UNLIT)
    vector = expr(normals, unreal.MaterialExpressionPixelNormalWS, -600, 0)
    encode = custom(normals, "return pow(abs(N * 0.5 + 0.5), 2.2);", ["N"], unreal.CustomMaterialOutputType.CMOT_FLOAT3, -300, 0)
    link(vector, "", encode, "N")
    output(encode, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    finish(normals)

    wire = new_material("M_Wireframe", two_sided=True, shading=unreal.MaterialShadingModel.MSM_UNLIT)
    wire.set_editor_property("wireframe", True)
    output(colour(wire, (0.25, 0.9, 1.0), -300, 0), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    finish(wire)


def effect_and_room_materials():
    fx = new_material("M_FX", two_sided=True, skeletal=False, shading=unreal.MaterialShadingModel.MSM_UNLIT,
                      blend=unreal.BlendMode.BLEND_ADDITIVE)
    color = expr(fx, unreal.MaterialExpressionVectorParameter, -700, -200, parameter_name="Color",
                 default_value=unreal.LinearColor(0.02, 0.65, 0.75, 1))
    opacity = expr(fx, unreal.MaterialExpressionScalarParameter, -700, 100, parameter_name="Opacity", default_value=1.0)
    ring = expr(fx, unreal.MaterialExpressionScalarParameter, -700, 250, parameter_name="Ring", default_value=0.0)
    uv = expr(fx, unreal.MaterialExpressionTextureCoordinate, -700, 400)
    glow = custom(fx, "float d = length(UV - 0.5) * 2.0; float m = R < 0.5 ? 1.0 : "
                      "smoothstep(0.72, 0.86, d) * (1.0 - smoothstep(0.93, 1.0, d)); return C * m * O;",
                  ["C", "O", "R", "UV"], unreal.CustomMaterialOutputType.CMOT_FLOAT3, -350, 0)
    link(color, "", glow, "C")
    link(opacity, "", glow, "O")
    link(ring, "", glow, "R")
    link(uv, "", glow, "UV")
    output(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    finish(fx)

    room = new_material("M_Room", skeletal=False)
    tint = expr(room, unreal.MaterialExpressionVectorParameter, -700, -100, parameter_name="Color",
                default_value=unreal.LinearColor(0.16, 0.17, 0.19, 1))
    grid = expr(room, unreal.MaterialExpressionScalarParameter, -700, 150, parameter_name="Grid", default_value=0.0)
    position = expr(room, unreal.MaterialExpressionWorldPosition, -700, 300)
    base = custom(room,
                  "float2 a = abs(frac(P.xy / 100.0) - 0.5); float2 b = abs(frac(P.xy / 25.0) - 0.5); "
                  "float major = max(a.x, a.y) > 0.488 ? 1.0 : 0.0; float minor = max(b.x, b.y) > 0.475 ? 1.0 : 0.0; "
                  "float3 col = C.rgb; if (G > 0.5) { col = lerp(col, col * 1.5, minor * 0.6); col = lerp(col, float3(0.45, 0.47, 0.5), major); } "
                  "return col;", ["C", "G", "P"], unreal.CustomMaterialOutputType.CMOT_FLOAT3, -350, 0)
    link(tint, "", base, "C")
    link(grid, "", base, "G")
    link(position, "", base, "P")
    output(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
    output(constant(room, 0.82, -350, 200), "", unreal.MaterialProperty.MP_ROUGHNESS)
    output(constant(room, 0.25, -350, 300), "", unreal.MaterialProperty.MP_SPECULAR)
    finish(room)

    back = new_material("M_Backdrop", two_sided=True, skeletal=False, shading=unreal.MaterialShadingModel.MSM_UNLIT)
    position = expr(back, unreal.MaterialExpressionWorldPosition, -700, 0)
    sweep = custom(back, "float h = saturate(normalize(P).z * 2.2); return lerp(float3(0.135, 0.145, 0.165), float3(0.028, 0.032, 0.045), h);",
                   ["P"], unreal.CustomMaterialOutputType.CMOT_FLOAT3, -350, 0)
    link(position, "", sweep, "P")
    output(sweep, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    finish(back)


def build_materials(textures):
    master = pbr_master("M_PBR", textures, False)
    master_two = pbr_master("M_PBR_TwoSided", textures, True)
    slots = {
        "M_Skin": instance("MI_Skin", master, textures, "Skin", 0.35),
        "M_Suit": instance("MI_Suit", master, textures, "Suit", 0.35),
        "M_Armor": instance("MI_Armor", master, textures, "Armor", 0.5),
        "M_Hair": instance("MI_Hair", master_two, textures, "Hair", 0.3),
        # the eyes and the inside of the mouth sit in deep shadow: a little self light keeps them readable
        "M_Eyes": instance("MI_Eyes", master, textures, "Eyes", 0.6, 0.06),
        "M_Mouth": instance("MI_Mouth", master, textures, "Mouth", 0.25, 0.16),
        "M_Accent": accent_material(textures),
    }
    outline_material()
    inspection_materials()
    effect_and_room_materials()
    note("materials: %d character slots + inspection, outline, effect and room materials" % len(slots))
    return slots


# ---------------------------------------------------------------- meshes
def fbx_options(kind, skeleton=None):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("automated_import_should_detect_type", False)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("create_physics_asset", False)
    if kind == "skeletal":
        ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
        ui.set_editor_property("import_mesh", True)
        ui.set_editor_property("import_as_skeletal", True)
        ui.set_editor_property("import_animations", False)
        data = ui.get_editor_property("skeletal_mesh_import_data")
        data.set_editor_property("import_morph_targets", True)
        data.set_editor_property("use_t0_as_ref_pose", True)
        data.set_editor_property("preserve_smoothing_groups", True)
        data.set_editor_property("import_meshes_in_bone_hierarchy", True)
        data.set_editor_property("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
        data.set_editor_property("convert_scene", True)
    elif kind == "static":
        ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
        ui.set_editor_property("import_mesh", True)
        ui.set_editor_property("import_as_skeletal", False)
        data = ui.get_editor_property("static_mesh_import_data")
        data.set_editor_property("combine_meshes", True)
        data.set_editor_property("generate_lightmap_u_vs", False)
        data.set_editor_property("auto_generate_collision", False)
    else:
        ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
        ui.set_editor_property("import_mesh", False)
        ui.set_editor_property("import_as_skeletal", True)
        ui.set_editor_property("import_animations", True)
        ui.set_editor_property("skeleton", skeleton)
        data = ui.get_editor_property("anim_sequence_import_data")
        data.set_editor_property("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
        data.set_editor_property("use_default_sample_rate", False)
        data.set_editor_property("custom_sample_rate", 30)
        data.set_editor_property("remove_redundant_keys", False)
        data.set_editor_property("snap_to_closest_frame_boundary", True)
    return ui


def assign_materials(mesh, slots, property_name, entry_class, slot_field="material_slot_name"):
    entries = list(mesh.get_editor_property(property_name))
    names = []
    for i, entry in enumerate(entries):
        name = str(entry.get_editor_property(slot_field))
        names.append(name)
        key = name if name in slots else str(entry.get_editor_property("imported_material_slot_name"))
        if key in slots:
            entry.set_editor_property("material_interface", slots[key])
            entry.set_editor_property(slot_field, unreal.Name(key))
            entries[i] = entry
        else:
            problem("no material for slot %s" % name)
    mesh.set_editor_property(property_name, entries)
    return names


def build_character(slots):
    mesh = import_file(os.path.join(EXPORT, "Operative.fbx"), GAME + "/Character", "SK_Operative", fbx_options("skeletal"))
    if mesh is None:
        raise RuntimeError("character import failed")
    skeletal = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
    for lod, filename in ((1, "Operative_LOD1.fbx"), (2, "Operative_LOD2.fbx")):
        index = skeletal.import_lod(mesh, lod, os.path.join(EXPORT, filename))
        if index != lod:
            problem("LOD%d import returned %s" % (lod, index))
    names = assign_materials(mesh, slots, "materials", unreal.SkeletalMaterial)
    note("mesh material slots (%d): %s" % (len(names), ", ".join(names)))

    for socket in DATA["sockets"]:
        p = socket["position_cm_ue"]
        f = socket["forward_ue"]
        ok = unreal.MorphImportLibrary.add_socket_from_component_space(
            mesh, socket["name"], socket["bone"], unreal.Vector(p[0], p[1], p[2]), unreal.Vector(f[0], f[1], f[2]))
        if not ok:
            problem("socket %s on %s" % (socket["name"], socket["bone"]))

    # LOD1 from about 7 m, LOD2 from about 20 m: the top-down gameplay view (26 m) shows LOD2
    sizes = unreal.MorphImportLibrary.set_lod_screen_sizes(mesh, [1.0, 0.6, 0.24])
    note("LOD screen sizes %s" % ", ".join("%.2f" % v for v in sizes))

    skeleton = mesh.get_editor_property("skeleton")
    save(mesh)
    save(skeleton)
    bounds = mesh.get_bounds()
    extent = bounds.box_extent
    origin = bounds.origin
    note("LOD count %d, bounds z %.1f .. %.1f cm" % (skeletal.get_lod_count(mesh), origin.z - extent.z, origin.z + extent.z))
    note("morph targets: %d" % len(mesh.get_editor_property("morph_targets")))
    head = unreal.MorphImportLibrary.get_bone_component_transform(mesh, "head").translation
    eye = unreal.MorphImportLibrary.get_bone_component_transform(mesh, "eye_l").translation
    left = unreal.MorphImportLibrary.get_bone_component_transform(mesh, "hand_l").translation
    note("head bone at z=%.1f, eye_l at (%.1f, %.1f, %.1f), hand_l x=%.1f (character left is +X)" % (head.z, eye.x, eye.y, eye.z, left.x))
    if eye.y <= 0 or left.x <= 0 or not 150 < head.z < 175:
        problem("unexpected orientation or scale")
    bones = unreal.MorphImportLibrary.describe_skeleton(mesh)
    note("skeleton bones: %d" % len(bones))
    return mesh, skeleton, list(bones)


def build_beacon(slots):
    mesh = import_file(os.path.join(EXPORT, "SM_Beacon.fbx"), GAME + "/Props", "SM_Beacon", fbx_options("static"))
    if mesh is None:
        return
    assign_materials(mesh, slots, "static_materials", unreal.StaticMaterial)
    save(mesh)
    note("beacon height %.1f cm" % (mesh.get_bounds().box_extent.z * 2))


# ---------------------------------------------------------------- animations
def build_animations(skeleton):
    sequences = {}
    library = unreal.AnimationLibrary
    for index, clip in enumerate(DATA["clips"]):
        cid = clip["id"]
        seq = import_file(os.path.join(EXPORT, "animations", cid + ".fbx"), GAME + "/Animations", "A_" + cid,
                          fbx_options("animation", skeleton))
        if seq is None:
            continue
        # facial curves, all in one edit: the compression running in the background reads them
        with open(os.path.join(EXPORT, "animations", cid + ".curves.json")) as handle:
            curves = json.load(handle)["curves"]
        unreal.MorphImportLibrary.begin_sequence_edit(seq)
        for name, values in curves.items():
            library.add_curve(seq, name, unreal.RawCurveTrackTypes.RCT_FLOAT, False)
            times = [i / 30.0 for i in range(len(values))]
            library.add_float_curve_keys(seq, name, times, values)
        unreal.MorphImportLibrary.end_sequence_edit(seq)
        # markers
        if clip["events"]:
            library.add_animation_notify_track(seq, "Markers")
            length = seq.get_play_length()
            for frame, event in clip["events"]:
                notify = library.add_animation_notify_event(seq, "Markers", min(frame / 30.0, length), unreal.MorphAnimNotify)
                if notify is None:
                    problem("notify %s on %s" % (event, cid))
                else:
                    notify.set_editor_property("event_name", event)
        if clip["root"] == "root_motion":
            seq.set_editor_property("enable_root_motion", True)
        if clip["form"] == "additive":
            seq.set_editor_property("additive_anim_type", unreal.AdditiveAnimationType.AAT_LOCAL_SPACE_BASE)
            seq.set_editor_property("ref_pose_type", unreal.AdditiveBasePoseType.ABPT_ANIM_FRAME)
            seq.set_editor_property("ref_pose_seq", seq)
            seq.set_editor_property("ref_frame_index", 0)
        save(seq)
        sequences[cid] = seq
        if index % 16 == 0:
            note("animations %d/%d" % (index + 1, len(DATA["clips"])))
    note("animation sequences: %d" % len(sequences))
    return sequences


def build_audio():
    wave = import_file(os.path.join(AUDIO, "dialogue.wav"), GAME + "/Audio", "SW_Dialogue")
    if wave is not None:
        save(wave)
        note("dialogue audio %.2f s" % wave.get_editor_property("duration"))


# ---------------------------------------------------------------- data asset
def build_library(sequences):
    factory = unreal.DataAssetFactory()
    factory.set_editor_property("data_asset_class", unreal.MorphClipLibrary)
    library = asset_tools.create_asset("DA_Clips", GAME + "/Data", unreal.MorphClipLibrary, factory)
    clips = []
    for clip in DATA["clips"]:
        entry = unreal.MorphClip()
        frames = clip["frames"]
        entry.set_editor_property("id", clip["id"])
        entry.set_editor_property("sequence", sequences.get(clip["id"]))
        entry.set_editor_property("frames", frames)
        entry.set_editor_property("duration", frames / 30.0)
        entry.set_editor_property("form", clip["form"])
        entry.set_editor_property("layer", clip["layer"])
        entry.set_editor_property("loop", clip["form"] == "loop")
        entry.set_editor_property("root_motion", clip["root"] == "root_motion")
        entry.set_editor_property("speed_cm_s", float(clip["speed"] or 0.0))
        entry.set_editor_property("direction_deg", float(clip["direction"] or 0.0))
        events = []
        for frame, name in clip["events"]:
            event = unreal.MorphEvent()
            event.set_editor_property("name", name)
            event.set_editor_property("time", frame / 30.0)
            event.set_editor_property("frame", frame)
            events.append(event)
        entry.set_editor_property("events", events)
        for side, prop in (("l", "contacts_l"), ("r", "contacts_r")):
            spans = []
            for start, end in (clip["contacts"] or {}).get(side, []):
                span = unreal.MorphSpan()
                span.set_editor_property("start", start / 30.0)
                span.set_editor_property("end", end / 30.0)
                spans.append(span)
            entry.set_editor_property(prop, spans)
        travel = []
        for x, y, yaw in clip["travel"] or []:
            # Blender (x left, y back, yaw ccw) -> actor axes (X forward, Y right, yaw cw)
            travel.append(unreal.Vector(-100.0 * y, -100.0 * x, -yaw))
        entry.set_editor_property("travel", travel)
        entry.set_editor_property("curves", [unreal.Name(c) for c in clip["curves"]])
        clips.append(entry)
    library.set_editor_property("clips", clips)
    library.set_editor_property("morphs", [unreal.Name(m) for m in DATA["morphs"]])
    for prop, table in (("visemes", DATA["visemes"]), ("expressions", DATA["expressions"])):
        result = {}
        for name, weights in table.items():
            value = unreal.MorphWeights()
            value.set_editor_property("weights", {unreal.Name(k): float(v) for k, v in weights.items()})
            result[unreal.Name(name)] = value
        library.set_editor_property(prop, result)
    library.set_editor_property("jaw_degrees", float(DATA["jaw_degrees"]))
    save(library)
    note("clip library: %d entries, %d morphs, %d visemes, %d expressions" %
         (len(clips), len(DATA["morphs"]), len(DATA["visemes"]), len(DATA["expressions"])))


# ---------------------------------------------------------------- showroom
def build_showroom():
    levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if not levels.new_level(GAME + "/Maps/Showroom"):
        problem("could not create the showroom level")
        return
    cube = unreal.load_asset("/Engine/BasicShapes/Cube.Cube")
    cylinder = unreal.load_asset("/Engine/BasicShapes/Cylinder.Cylinder")
    sphere = unreal.load_asset("/Engine/BasicShapes/Sphere.Sphere")
    room = unreal.load_asset(GAME + "/Materials/M_Room.M_Room")

    def tinted(name, rgb, grid=0.0):
        mi = asset_tools.create_asset(name, GAME + "/Materials", unreal.MaterialInstanceConstant,
                                      unreal.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(mi, room)
        MEL.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1))
        MEL.set_material_instance_scalar_parameter_value(mi, "Grid", grid)
        MEL.update_material_instance(mi)
        save(mi)
        return mi

    floor_mat = tinted("MI_Floor", (0.075, 0.08, 0.09), 1.0)
    ramp_mat = tinted("MI_Ramp", (0.11, 0.125, 0.15), 1.0)
    prop_mat = tinted("MI_Station", (0.05, 0.055, 0.065))
    mark_mat = tinted("MI_Marking", (0.02, 0.22, 0.26))

    def block(label, centre, size, material, mesh=cube, rotation=None, collide=True):
        actor = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*centre),
                                              rotation or unreal.Rotator(0, 0, 0))
        actor.set_actor_label(label)
        component = actor.get_editor_property("static_mesh_component")
        component.set_static_mesh(mesh)
        component.set_material(0, material)
        actor.set_actor_scale3d(unreal.Vector(size[0] / 100.0, size[1] / 100.0, size[2] / 100.0))
        if label not in ("Floor", "ViewerPad", "Backdrop"):
            actor.set_editor_property("tags", [unreal.Name("Set")])  # hidden for the neutral turntable
        if not collide:
            component.set_collision_profile_name("NoCollision")
            component.set_editor_property("cast_shadow", False)
        return actor

    def text(label, at, yaw, size=28.0):
        actor = actors.spawn_actor_from_class(unreal.TextRenderActor, unreal.Vector(*at), unreal.Rotator(roll=0, pitch=0, yaw=yaw))
        component = actor.get_editor_property("text_render")
        component.set_editor_property("text", label)
        component.set_editor_property("world_size", size)
        component.set_editor_property("horizontal_alignment", unreal.HorizTextAligment.EHTA_CENTER)
        component.set_editor_property("text_render_color", unreal.Color(r=90, g=220, b=235, a=255))
        actor.set_actor_label("Label " + label)
        actor.set_editor_property("tags", [unreal.Name("Set")])

    block("Floor", (0, 0, -10), (3200, 3200, 20), floor_mat)
    block("ViewerPad", (0, 0, -0.4), (170, 170, 1.0), mark_mat, cylinder, collide=False)

    # 20 degree ramp up to a platform (walking +X)
    import math
    rise = 300.0 * math.tan(math.radians(20.0))
    length = 300.0 / math.cos(math.radians(20.0))
    nx, nz = -math.sin(math.radians(20.0)), math.cos(math.radians(20.0))
    block("Ramp20", (-100.0 - nx * 10.0, 650.0, rise / 2 - nz * 10.0), (length, 220, 20), ramp_mat,
          rotation=unreal.Rotator(roll=0, pitch=20, yaw=0))
    block("RampTop", (175.0, 650.0, rise / 2), (250, 220, rise), ramp_mat)
    text("RAMP 20 deg", (-300, 790, 60), -90)  # faces the side camera

    # five 20 cm steps (walking +X) with a platform on top
    for i in range(5):
        height = 20.0 * (i + 1)
        block("Step%d" % (i + 1), (-150.0 + 35.0 * i + 17.5, -620.0, height / 2), (35, 220, height), ramp_mat)
    block("StepsTop", (150.0, -620.0, 50.0), (250, 220, 100), ramp_mat)
    text("STEPS 20 cm", (-260, -500, 40), -90)

    # prop-contact station: a console desk with a lit screen
    block("StationDesk", (-600, -420, 46), (60, 150, 92), prop_mat)
    block("StationTop", (-596, -420, 94), (70, 164, 4), mark_mat)
    block("StationScreen", (-622, -420, 128), (4, 90, 48), mark_mat, collide=False)
    text("PROP STATION", (-618, -420, 172), 0, 22.0)

    # studio backdrop
    block("Backdrop", (0, 0, 0), (22000, 22000, 22000), unreal.load_asset(GAME + "/Materials/M_Backdrop.M_Backdrop"),
          sphere, collide=False)

    def directional(label, pitch, yaw, intensity, color, shadows, priority=0):
        actor = actors.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 600),
                                              unreal.Rotator(roll=0, pitch=pitch, yaw=yaw))
        actor.set_actor_label(label)
        component = actor.get_editor_property("light_component")
        component.set_mobility(unreal.ComponentMobility.MOVABLE)
        component.set_intensity(intensity)
        component.set_light_color(unreal.LinearColor(color[0], color[1], color[2], 1))
        component.set_cast_shadows(shadows)
        component.set_editor_property("forward_shading_priority", priority)
        component.set_editor_property("atmosphere_sun_light", False)

    # yaw is the direction the light travels; the character faces +X
    directional("KeyLight", -40, 158, 3.0, (1.0, 0.96, 0.91), True, 1)
    directional("FillLight", -10, 222, 1.6, (0.78, 0.85, 1.0), False)
    directional("RimLight", -28, 20, 2.2, (0.72, 0.86, 1.0), False)
    directional("BackFill", -35, -60, 0.6, (0.9, 0.9, 1.0), False)

    sky = actors.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 500))
    component = sky.get_editor_property("light_component")
    component.set_mobility(unreal.ComponentMobility.MOVABLE)
    component.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
    component.set_editor_property("cubemap", unreal.load_asset("/Engine/MapTemplates/Sky/DaylightAmbientCubemap.DaylightAmbientCubemap"))
    component.set_editor_property("intensity", 0.8)

    volume = actors.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
    volume.set_editor_property("unbound", True)
    settings = volume.get_editor_property("settings")
    for key, value in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL),
                       ("auto_exposure_apply_physical_camera_exposure", False), ("auto_exposure_bias", 0.0),
                       ("bloom_intensity", 0.35), ("motion_blur_amount", 0.0), ("vignette_intensity", 0.2)):
        settings.set_editor_property("override_" + key, True)
        settings.set_editor_property(key, value)
    volume.set_editor_property("settings", settings)

    if not levels.save_current_level():
        problem("could not save the showroom level")
    note("showroom map saved")


def forget_import_sources():
    """The editor records where each asset was imported from: keep the build machine's folders out of the content."""
    cleared = 0
    for path in EAL.list_assets(GAME, True, False):
        if path.startswith(GAME + "/Maps/"):
            continue  # the level carries no import records, and loading it would replace the open world
        asset = EAL.load_asset(path)
        if asset is not None and unreal.MorphImportLibrary.forget_import_sources(asset):
            save(asset)
            cleared += 1
    note("import records emptied: %d assets" % cleared)


def check_for_source_paths():
    """No saved asset may name the folder it was built from."""
    folder_name = os.path.basename(ROOT)
    needles = [("%s/%s" % (folder_name, part)).encode(encoding)
               for part in ("export", "source") for encoding in ("utf-8", "utf-16-le")]
    found = 0
    for folder, _, files in os.walk(os.path.join(PROJECT, "Content")):
        for name in sorted(files):
            with open(os.path.join(folder, name), "rb") as handle:
                data = handle.read()
            if any(needle in data for needle in needles):
                found += 1
                problem("source path recorded in %s" % name)
    note("assets naming a source folder: %d" % found)


def main():
    unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX False")
    if EAL.does_directory_exist(GAME):
        # leave the level first so that it can be removed
        unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level("/Temp/ImportScratch%d" % int(time.time()))
        EAL.delete_directory(GAME)
    textures = import_textures()
    slots = build_materials(textures)
    mesh, skeleton, bones = build_character(slots)
    build_beacon(slots)
    sequences = build_animations(skeleton)
    build_audio()
    build_library(sequences)
    build_showroom()
    EAL.save_directory(GAME, True, True)
    forget_import_sources()
    check_for_source_paths()
    note("problems: %d" % len(PROBLEMS))
    folder = os.path.join(PROJECT, "Saved", "MorphImport")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "report.txt"), "w") as handle:
        handle.write("\n".join(REPORT + ["PROBLEM " + p for p in PROBLEMS]) + "\n")
    with open(os.path.join(folder, "skeleton.csv"), "w") as handle:
        handle.write("bone,parent,x_cm,y_cm,z_cm\n" + "\n".join(bones) + "\n")


main()
