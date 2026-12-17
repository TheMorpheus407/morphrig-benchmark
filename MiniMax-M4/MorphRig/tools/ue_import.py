"""MorphRig Unreal import script (runs headless inside the editor).

    ue-exec '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' <project>.uproject \
        -run=pythonscript -script=/abs/path/ue_import.py -- --source <dir>

Imports (from the Blender export, see tools/export_and_bake.py):
  * Operative.fbx            -> /Game/Operative/Operative  (skeletal mesh, 3 LODs)
  * animations/<id>.fbx      -> /Game/Operative/Anims/<id>
  * animations/face_<ch>.fbx -> /Game/Operative/Face/face_<ch>
  * props/SM_*.fbx           -> /Game/Operative/Props/SM_*
  * textures/T_*.png         -> /Game/Operative/Textures/T_*
  * 5 character materials + TeamA/TeamB instances + team icon material
  * /Game/Maps/Showcase

The script is re-runnable and tolerates a partially authored export (missing
clips are logged and skipped).
"""

import json
import math
import os
import shutil
import sys

import unreal

ASSET_ROOT = "/Game/Operative"
ANIM_PATH = ASSET_ROOT + "/Anims"
FACE_PATH = ASSET_ROOT + "/Face"
PROP_PATH = ASSET_ROOT + "/Props"
TEX_PATH = ASSET_ROOT + "/Textures"
MAT_PATH = ASSET_ROOT + "/Materials"
AUDIO_PATH = ASSET_ROOT + "/Audio"
MAP_PATH = "/Game/Maps/Showcase"

# The export directory is derived from the location of this script so the
# project can be imported from any checkout; MORPHRIG_SOURCE overrides it.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SOURCE = os.path.join(_PROJECT_ROOT, "export")

ARGV = []
if "--" in sys.argv:
    ARGV = sys.argv[sys.argv.index("--") + 1:]


def arg_value(name, default=None):
    if name in ARGV:
        index = ARGV.index(name)
        if index + 1 < len(ARGV):
            return ARGV[index + 1]
    for item in ARGV:
        if item.startswith(name + "="):
            return item.split("=", 1)[1]
    return default


SOURCE_DIR = arg_value("--source", os.environ.get("MORPHRIG_SOURCE", DEFAULT_SOURCE))
MANIFEST_PATH = arg_value("--manifest", os.environ.get("MORPHRIG_MANIFEST", os.path.join(SOURCE_DIR, "animation_manifest.json")))

log = unreal.log
log("[MorphRigImport] source   = %s" % SOURCE_DIR)
log("[MorphRigImport] manifest = %s" % MANIFEST_PATH)

# Unreal 5.8 routes FBX through Interchange by default, which ignores the
# FbxImportUI options used below.  Force the classic FBX importer.
for _cvar in ("Interchange.FeatureFlags.Import.FBX 0",
              "Interchange.FeatureFlags.Import.FBX.ToLevel 0",
              "Interchange.FeatureFlags.Import.OBJ 0"):
    try:
        unreal.SystemLibrary.execute_console_command(None, _cvar)
    except Exception as _exc:
        log("[MorphRigImport] could not set %s (%s)" % (_cvar, _exc))


def ensure_dir(path):
    if not unreal.EditorAssetLibrary.does_directory_exist(path):
        unreal.EditorAssetLibrary.make_directory(path)


def set_prop(obj, name, value):
    """Set an editor property if this engine version exposes it."""
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception as exc:
        log("[MorphRigImport] property %s not available (%s)" % (name, exc))
        return False


def import_task(filename, destination, options, replace=True):
    if not os.path.exists(filename):
        log("[MorphRigImport] MISSING %s" % filename)
        return []
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", filename)
    task.set_editor_property("destination_path", destination)
    task.set_editor_property("automated", True)
    task.set_editor_property("save", True)
    task.set_editor_property("replace_existing", replace)
    if options is not None:
        task.set_editor_property("options", options)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    paths = list(task.get_editor_property("imported_object_paths"))
    log("[MorphRigImport] imported %s -> %s" % (os.path.basename(filename), paths))
    return paths


def delete_asset(path):
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
        return True
    return False


def find_asset(needle, asset_class=None):
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    for asset in registry.get_assets_by_path(ASSET_ROOT, recursive=True):
        package = str(asset.get_editor_property("package_name"))
        if needle in package:
            obj = asset.get_asset()
            if asset_class is None or isinstance(obj, asset_class):
                return obj
    return None


# --------------------------------------------------------------------------
# 1. the character
# --------------------------------------------------------------------------
def import_character():
    fbx = os.path.join(SOURCE_DIR, "Operative.fbx")
    options = unreal.FbxImportUI()
    set_prop(options, "import_mesh", True)
    set_prop(options, "import_as_skeletal", True)
    set_prop(options, "import_animations", False)
    set_prop(options, "mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
    set_prop(options, "original_import_type", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
    set_prop(options, "create_physics_asset", False)
    set_prop(options, "import_materials", False)
    set_prop(options, "import_textures", False)
    set_prop(options, "automated_import_should_detect_type", False)
    # name the imported mesh after the file ("Operative")
    set_prop(options, "override_full_name", True)

    mesh_data = options.skeletal_mesh_import_data
    set_prop(mesh_data, "import_mesh_lods", True)
    set_prop(mesh_data, "import_morph_targets", False)
    set_prop(mesh_data, "update_skeleton_reference_pose", False)
    set_prop(mesh_data, "use_t0_as_ref_pose", False)
    set_prop(mesh_data, "preserve_smoothing_groups", True)
    set_prop(mesh_data, "import_meshes_in_bone_hierarchy", False)
    # The FBX is authored in metres: let Unreal convert the scene to cm.
    set_prop(mesh_data, "convert_scene_unit", True)

    return import_task(fbx, ASSET_ROOT, options)


CHARACTER_PATHS = import_character()


def move_asset(source, target):
    if not unreal.EditorAssetLibrary.does_asset_exist(source):
        return False
    if unreal.EditorAssetLibrary.does_asset_exist(target):
        unreal.EditorAssetLibrary.delete_asset(target)
    return unreal.EditorAssetLibrary.rename_asset(source, target)


# Unreal names the imported mesh after the FBX mesh node; fall back to a
# rename when the full name override was ignored.
if not unreal.EditorAssetLibrary.does_asset_exist(ASSET_ROOT + "/Operative"):
    move_asset(ASSET_ROOT + "/LOD0_Operative", ASSET_ROOT + "/Operative")
if not unreal.EditorAssetLibrary.does_asset_exist(ASSET_ROOT + "/Operative_Skeleton"):
    move_asset(ASSET_ROOT + "/LOD0_Operative_Skeleton", ASSET_ROOT + "/Operative_Skeleton")

SKEL_MESH = unreal.load_asset(ASSET_ROOT + "/Operative.Operative")
SKEL_ASSET = unreal.load_asset(ASSET_ROOT + "/Operative_Skeleton.Operative_Skeleton")
log("[MorphRigImport] skeletal mesh = %s" % (SKEL_MESH.get_path_name() if SKEL_MESH else "NONE"))
log("[MorphRigImport] skeleton     = %s" % (SKEL_ASSET.get_path_name() if SKEL_ASSET else "NONE"))

# The FBX importer creates the skeleton in memory next to the mesh but does
# not write its package: the import task only saves the imported object.  The
# 159 animation sequences reference that skeleton, and a cook of a package
# whose dependency does not exist aborts ("... has a dependency on package
# /Game/Operative/Operative_Skeleton which does not exist"), so the skeleton
# has to be saved explicitly.
if SKEL_ASSET:
    skeleton_saved = False
    try:
        skeleton_saved = bool(unreal.EditorAssetLibrary.save_loaded_asset(SKEL_ASSET))
    except Exception as exc:
        log("[MorphRigImport] save_loaded_asset(skeleton) failed (%s)" % exc)
    if not skeleton_saved:
        try:
            skeleton_saved = bool(unreal.EditorAssetLibrary.save_asset(
                ASSET_ROOT + "/Operative_Skeleton", only_if_is_dirty=False))
        except Exception as exc:
            log("[MorphRigImport] save_asset(skeleton) failed (%s)" % exc)
    log("[MorphRigImport] V_SKELETON_SAVED %s" % skeleton_saved)

if SKEL_MESH:
    try:
        lod_count = unreal.MorphRigImportLibrary.get_mesh_lod_count(SKEL_MESH)
        lod_sizes = unreal.MorphRigImportLibrary.get_mesh_lod_screen_sizes(SKEL_MESH)
        log("[MorphRigImport] MESH_LODS %d sizes %s" % (lod_count, [round(float(s), 3) for s in lod_sizes]))
    except Exception as exc:
        log("[MorphRigImport] MESH_LODS unknown (%s)" % exc)
    bounds = SKEL_MESH.get_bounds()
    log("[MorphRigImport] MESH_HEIGHT_CM %.2f" % (bounds.box_extent.z * 2.0))
    log("[MorphRigImport] MESH_BOUNDS origin %s extent %s" % (bounds.origin, bounds.box_extent))

if SKEL_ASSET:
    bone_names = unreal.MorphRigImportLibrary.get_mesh_bone_names(SKEL_MESH) if SKEL_MESH else []
    log("[MorphRigImport] BONE_COUNT %d" % len(bone_names))
    if bone_names:
        log("[MorphRigImport] BONE_FIRST %s" % bone_names[0])
    probe = ["root", "pelvis", "foot_l", "ball_l", "foot_r", "ball_r", "head", "eye_l"]
    if SKEL_MESH:
        poses = unreal.MorphRigImportLibrary.get_mesh_bone_local_positions(SKEL_MESH, probe)
        for name in probe:
            value = poses.get(name)
            log("[MorphRigImport] BONE %-8s %s" % (name, ("%.3f %.3f %.3f" % (value.x, value.y, value.z)) if value else "MISSING"))
        if "foot_l" in poses and "ball_l" in poses:
            forward = poses["ball_l"] - poses["foot_l"]
            length = math.sqrt(forward.x * forward.x + forward.y * forward.y + forward.z * forward.z)
            if length > 1e-6:
                forward = unreal.Vector(forward.x / length, forward.y / length, forward.z / length)
            log("[MorphRigImport] MESH_FORWARD %.3f %.3f %.3f" % (forward.x, forward.y, forward.z))

# --------------------------------------------------------------------------
# 2. animations
# --------------------------------------------------------------------------
def import_animation(fbx_path, destination, clip_id):
    """Import one take and make sure the asset ends up as <clip_id>."""
    if not os.path.exists(fbx_path):
        return None
    options = unreal.FbxImportUI()
    set_prop(options, "import_mesh", False)
    set_prop(options, "import_as_skeletal", False)
    set_prop(options, "import_animations", True)
    set_prop(options, "mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
    set_prop(options, "original_import_type", unreal.FBXImportType.FBXIT_ANIMATION)
    set_prop(options, "automated_import_should_detect_type", False)
    set_prop(options, "create_physics_asset", False)
    set_prop(options, "override_full_name", True)
    if SKEL_ASSET:
        set_prop(options, "skeleton", SKEL_ASSET)
    anim_data = options.anim_sequence_import_data
    set_prop(anim_data, "import_bone_tracks", True)
    set_prop(anim_data, "import_custom_attribute", False)
    set_prop(anim_data, "remove_redundant_keys", True)
    set_prop(anim_data, "use_default_sample_rate", True)
    set_prop(anim_data, "convert_scene_unit", True)

    paths = import_task(fbx_path, destination, options)
    sequence = None
    for path in paths:
        candidate = unreal.load_asset(path)
        if isinstance(candidate, unreal.AnimSequence):
            sequence = candidate
            break
    if sequence is None:
        return None

    # Unreal may name the sequence after the object or the take: force the
    # contract name so /Game/Operative/Anims/<id> always exists.
    wanted = destination + "/" + clip_id
    current = sequence.get_path_name()
    if not current.startswith(wanted + "."):
        if unreal.EditorAssetLibrary.does_asset_exist(wanted):
            unreal.EditorAssetLibrary.delete_asset(wanted)
        if unreal.EditorAssetLibrary.rename_asset(current, wanted):
            sequence = unreal.load_asset(wanted)
            log("[MorphRigImport] renamed %s -> %s" % (current, wanted))
        else:
            log("[MorphRigImport] could not rename %s to %s" % (current, wanted))
    try:
        frames = unreal.MorphRigImportLibrary.get_anim_number_of_keys(sequence)
    except Exception:
        frames = -1
    try:
        play_length = sequence.get_play_length()
    except Exception:
        play_length = -1.0
    log("[MorphRigImport] anim %-22s frames=%s length=%.3f" % (clip_id, frames, play_length))
    return sequence


ANIM_DIR = os.path.join(SOURCE_DIR, "animations")
ensure_dir(ANIM_PATH)
ensure_dir(FACE_PATH)

IMPORTED_ANIMS = {}
if os.path.isdir(ANIM_DIR):
    for name in sorted(os.listdir(ANIM_DIR)):
        if not name.lower().endswith(".fbx"):
            continue
        clip_id = name[:-4]
        destination = FACE_PATH if clip_id.startswith("face_") else ANIM_PATH
        sequence = import_animation(os.path.join(ANIM_DIR, name), destination, clip_id)
        if sequence is not None:
            IMPORTED_ANIMS[clip_id] = sequence.get_path_name()

log("[MorphRigImport] imported %d animation assets" % len(IMPORTED_ANIMS))


# --------------------------------------------------------------------------
# 3. props and textures
# --------------------------------------------------------------------------
def import_static_mesh(fbx_path, destination):
    if not os.path.exists(fbx_path):
        return []
    options = unreal.FbxImportUI()
    set_prop(options, "import_mesh", True)
    set_prop(options, "import_as_skeletal", False)
    set_prop(options, "import_animations", False)
    set_prop(options, "mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
    set_prop(options, "original_import_type", unreal.FBXImportType.FBXIT_STATIC_MESH)
    set_prop(options, "automated_import_should_detect_type", False)
    set_prop(options, "import_materials", False)
    set_prop(options, "import_textures", False)
    set_prop(options, "override_full_name", True)
    return import_task(fbx_path, destination, options)


ensure_dir(PROP_PATH)
PROP_DIR = os.path.join(SOURCE_DIR, "props")
if os.path.isdir(PROP_DIR):
    for name in sorted(os.listdir(PROP_DIR)):
        if name.lower().endswith(".fbx"):
            import_static_mesh(os.path.join(PROP_DIR, name), PROP_PATH)

# The dialogue speech sample.  The contract path is
# /Game/Operative/Audio/dialogue; the export may or may not carry it, so the
# source folder is used as a fallback.
ensure_dir(AUDIO_PATH)
AUDIO_CANDIDATES = [os.path.join(SOURCE_DIR, "audio", "dialogue.wav"),
                    os.path.join(os.path.dirname(SOURCE_DIR), "source", "audio", "dialogue.wav")]
for candidate in AUDIO_CANDIDATES:
    if os.path.exists(candidate):
        for path in import_task(candidate, AUDIO_PATH, None):
            log("[MorphRigImport] imported audio %s -> %s" % (os.path.basename(candidate), path))
        break
else:
    log("[MorphRigImport] no dialogue audio found (looked for %s)" % ", ".join(AUDIO_CANDIDATES))

def compression_setting(name):
    """Look up a TextureCompressionSettings value by name."""
    enum = getattr(unreal, "TextureCompressionSettings", None)
    if enum is None:
        return None
    for candidate in (name, name.upper()):
        if hasattr(enum, candidate):
            return getattr(enum, candidate)
    return None


ensure_dir(TEX_PATH)
TEX_DIR = os.path.join(SOURCE_DIR, "textures")
if os.path.isdir(TEX_DIR):
    for name in sorted(os.listdir(TEX_DIR)):
        if not name.lower().endswith(".png"):
            continue
        paths = import_task(os.path.join(TEX_DIR, name), TEX_PATH, None)
        for path in paths:
            tex = unreal.load_asset(path)
            if tex is None:
                continue
            # base colour and the team glyphs are sRGB, ORM / normal /
            # emissive mask are linear
            is_color = name.endswith("_BC.png") or "Accent_Icon" in name
            set_prop(tex, "srgb", is_color)
            if name.endswith("_N.png"):
                # the exported normal maps use the OpenGL convention (+Y = +V)
                set_prop(tex, "flip_green_channel", True)
                set_prop(tex, "compression_settings", compression_setting("TC_Normal"))
            elif name.endswith("_ORM.png") or name.endswith("_E.png"):
                set_prop(tex, "compression_settings", compression_setting("TC_Masks"))
            try:
                tex.modify()
            except Exception:
                pass
            # The import task already saved the texture with its default
            # settings (sRGB, default compression).  The sampler type of the
            # asset has to match the sampler type of the material node, or
            # the material does not compile for Vulkan ("Sampler type is
            # Masks, should be Color"), so the changes have to be saved.
            if not unreal.EditorAssetLibrary.save_loaded_asset(tex):
                log("[MorphRigImport] could not save the texture %s" % path)

# --------------------------------------------------------------------------
# 4. materials
# --------------------------------------------------------------------------
ensure_dir(MAT_PATH)
MEL = unreal.MaterialEditingLibrary

# The FBX carries the material slots in this order.
MATERIAL_SETS = ["Skin", "Suit", "Armor", "Hair", "Eyes"]

TEAM_A_COLOR = unreal.LinearColor(0.05, 0.85, 1.0, 1.0)
TEAM_B_COLOR = unreal.LinearColor(1.0, 0.62, 0.05, 1.0)
EMISSIVE_STRENGTH = 4.0


def sampler_type(value):
    """unreal.MaterialSamplerType member lookup (the python API strips the
    common "SAMPLERTYPE_" prefix, but be tolerant about it)."""
    enum = getattr(unreal, "MaterialSamplerType", None)
    if enum is None:
        return None
    for candidate in (value, value.replace("SAMPLERTYPE_", ""), value.upper()):
        if hasattr(enum, candidate):
            return getattr(enum, candidate)
    return None


def tex_asset(name):
    path = TEX_PATH + "/" + name
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return unreal.load_asset(path)
    return None


# Team glyphs (chevron for team A, hexagon for team B).
ICON_A = tex_asset("T_Accent_Icon")
ICON_B = tex_asset("T_Accent_Icon_B")


def create_material(name):
    delete_asset(MAT_PATH + "/" + name)
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    factory = unreal.MaterialFactoryNew()
    return asset_tools.create_asset(name, MAT_PATH, unreal.Material, factory)


def build_character_material(name):
    """Skin / Suit / Armor / Hair / Eyes.

    ORM uses the glTF packing: R = ambient occlusion, G = roughness,
    B = metallic.  The emissive map is a grayscale mask and is modulated by
    AccentColor and EmissiveStrength.
    """
    mat = create_material(name)
    if mat is None:
        return None

    bc_tex = tex_asset("T_" + name.replace("M_Operative_", "") + "_BC")
    orm_tex = tex_asset("T_" + name.replace("M_Operative_", "") + "_ORM")
    n_tex = tex_asset("T_" + name.replace("M_Operative_", "") + "_N")
    e_tex = tex_asset("T_" + name.replace("M_Operative_", "") + "_E")

    if bc_tex:
        bc = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -900, -250)
        bc.set_editor_property("texture", bc_tex)
        bc.set_editor_property("sampler_type", sampler_type("SAMPLERTYPE_Color"))
        MEL.connect_material_property(bc, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)

    if orm_tex:
        orm = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -900, 50)
        orm.set_editor_property("texture", orm_tex)
        orm.set_editor_property("sampler_type", sampler_type("SAMPLERTYPE_Masks"))

        ao = MEL.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -600, -20)
        ao.set_editor_property("r", True)
        ao.set_editor_property("g", False)
        ao.set_editor_property("b", False)
        ao.set_editor_property("a", False)
        MEL.connect_material_expressions(orm, "R", ao, "")
        MEL.connect_material_property(ao, "", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)

        rough = MEL.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -600, 160)
        rough.set_editor_property("r", False)
        rough.set_editor_property("g", True)
        rough.set_editor_property("b", False)
        rough.set_editor_property("a", False)
        MEL.connect_material_expressions(orm, "G", rough, "")
        MEL.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)

        metal = MEL.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -600, 340)
        metal.set_editor_property("r", False)
        metal.set_editor_property("g", False)
        metal.set_editor_property("b", True)
        metal.set_editor_property("a", False)
        MEL.connect_material_expressions(orm, "B", metal, "")
        MEL.connect_material_property(metal, "", unreal.MaterialProperty.MP_METALLIC)

    if n_tex:
        nrm = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -900, 560)
        nrm.set_editor_property("texture", n_tex)
        nrm.set_editor_property("sampler_type", sampler_type("SAMPLERTYPE_Normal"))
        MEL.connect_material_property(nrm, "RGB", unreal.MaterialProperty.MP_NORMAL)

    accent = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -600, 760)
    accent.set_editor_property("parameter_name", "AccentColor")
    accent.set_editor_property("default_value", TEAM_A_COLOR)

    strength = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -600, 900)
    strength.set_editor_property("parameter_name", "EmissiveStrength")
    strength.set_editor_property("default_value", EMISSIVE_STRENGTH)

    outline = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -600, 1040)
    outline.set_editor_property("parameter_name", "Outline")
    outline.set_editor_property("default_value", 0.0)

    if e_tex:
        emi = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -900, 760)
        emi.set_editor_property("texture", e_tex)
        emi.set_editor_property("sampler_type", sampler_type("SAMPLERTYPE_Masks"))
        tinted = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 760)
        MEL.connect_material_expressions(emi, "RGB", tinted, "A")
        MEL.connect_material_expressions(accent, "", tinted, "B")
        scaled = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -60, 760)
        MEL.connect_material_expressions(tinted, "", scaled, "A")
        MEL.connect_material_expressions(strength, "", scaled, "B")
        MEL.connect_material_property(scaled, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    # The team glyph is a parameter on every team instance.  It does not
    # modulate the character itself (contract: only the floating icon uses
    # the glyph), it only identifies the team in the asset browser.
    icon = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 1180)
    icon.set_editor_property("parameter_name", "AccentIcon")
    icon.set_editor_property("texture", ICON_A if ICON_A else unreal.Texture2D())
    icon.set_editor_property("sampler_type", sampler_type("SAMPLERTYPE_Color"))

    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


CHARACTER_MATERIALS = []
for set_name in MATERIAL_SETS:
    mat = build_character_material("M_Operative_" + set_name)
    if mat:
        CHARACTER_MATERIALS.append(mat)
        log("[MorphRigImport] material %s" % mat.get_path_name())


def create_team_instance(name, parent, accent, icon):
    delete_asset(MAT_PATH + "/" + name)
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    factory = unreal.MaterialInstanceConstantFactoryNew()
    instance = asset_tools.create_asset(name, MAT_PATH, unreal.MaterialInstanceConstant, factory)
    if instance is None:
        return None
    instance.set_editor_property("parent", parent)
    try:
        MEL.set_material_instance_vector_parameter_value(instance, "AccentColor", accent)
    except Exception as exc:
        log("[MorphRigImport] accent parameter failed on %s (%s)" % (name, exc))
    if icon is not None:
        try:
            MEL.set_material_instance_texture_parameter_value(instance, "AccentIcon", icon)
        except Exception as exc:
            log("[MorphRigImport] accent icon parameter failed on %s (%s)" % (name, exc))
    unreal.EditorAssetLibrary.save_loaded_asset(instance)
    return instance


for set_name in MATERIAL_SETS:
    parent = unreal.load_asset(MAT_PATH + "/M_Operative_" + set_name)
    if parent is None:
        continue
    create_team_instance("MI_Operative_" + set_name + "_TeamA", parent, TEAM_A_COLOR, ICON_A)
    create_team_instance("MI_Operative_" + set_name + "_TeamB", parent, TEAM_B_COLOR, ICON_B)


def build_icon_material():
    """Material of the floating team icon above the head (glyph only)."""
    mat = create_material("M_Operative_TeamIcon")
    if mat is None:
        return None
    accent = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -700, -200)
    accent.set_editor_property("parameter_name", "AccentColor")
    accent.set_editor_property("default_value", TEAM_A_COLOR)

    strength = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -700, -40)
    strength.set_editor_property("parameter_name", "EmissiveStrength")
    strength.set_editor_property("default_value", EMISSIVE_STRENGTH)

    # NOTE: UMaterialExpressionTextureSampleParameter is abstract in 5.8, the
    # concrete node is the 2D variant.
    glyph = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 140)
    glyph.set_editor_property("parameter_name", "AccentIcon")
    glyph.set_editor_property("texture", ICON_A if ICON_A else unreal.Texture2D())
    glyph.set_editor_property("sampler_type", sampler_type("SAMPLERTYPE_Color"))

    tinted = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -320, 60)
    MEL.connect_material_expressions(glyph, "RGB", tinted, "A")
    MEL.connect_material_expressions(accent, "", tinted, "B")
    scaled = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -80, 60)
    MEL.connect_material_expressions(tinted, "", scaled, "A")
    MEL.connect_material_expressions(strength, "", scaled, "B")
    MEL.connect_material_property(scaled, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    black = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -320, -200)
    black.set_editor_property("constant", unreal.LinearColor(0.0, 0.0, 0.0, 1.0))
    MEL.connect_material_property(black, "", unreal.MaterialProperty.MP_BASE_COLOR)

    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


ICON_MATERIAL = build_icon_material()
if ICON_MATERIAL:
    create_team_instance("MI_Operative_TeamIcon_TeamA", ICON_MATERIAL, TEAM_A_COLOR, ICON_A)
    create_team_instance("MI_Operative_TeamIcon_TeamB", ICON_MATERIAL, TEAM_B_COLOR, ICON_B)


def build_outline_material():
    mat = create_material("M_Operative_Outline")
    if mat is None:
        return None
    base = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -400, 0)
    base.set_editor_property("parameter_name", "OutlineColor")
    base.set_editor_property("default_value", unreal.LinearColor(0.02, 0.02, 0.05, 1.0))
    MEL.connect_material_property(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


build_outline_material()

# Assign the materials to the skeletal mesh slots (Skin, Suit, Armor, Hair, Eyes).
if SKEL_MESH:
    try:
        written = unreal.MorphRigImportLibrary.set_mesh_materials(
            SKEL_MESH, CHARACTER_MATERIALS, MATERIAL_SETS)
        unreal.EditorAssetLibrary.save_loaded_asset(SKEL_MESH)
        log("[MorphRigImport] assigned %d character materials (slots %s)"
            % (written, ", ".join(MATERIAL_SETS[:written])))
    except Exception as exc:
        log("[MorphRigImport] could not assign material slots (%s)" % exc)

# --------------------------------------------------------------------------
# 5. manifest driven fix ups (duplicates, additive, root motion, notifies)
# --------------------------------------------------------------------------
MANIFEST = {}
if os.path.exists(MANIFEST_PATH):
    with open(MANIFEST_PATH, "r", encoding="utf-8") as handle:
        MANIFEST = json.load(handle)
else:
    log("[MorphRigImport] manifest not found at %s" % MANIFEST_PATH)

CLIPS = MANIFEST.get("clips", [])


def asset_path(clip):
    return clip.get("unreal_asset", "")


def duplicate_to(source_path, target_path):
    if not unreal.EditorAssetLibrary.does_asset_exist(source_path):
        return None
    if unreal.EditorAssetLibrary.does_asset_exist(target_path):
        return unreal.load_asset(target_path)
    package, name = target_path.rsplit(".", 1)
    unreal.EditorAssetLibrary.duplicate_asset(source_path, package)
    return unreal.load_asset(target_path)


NOTIFY_COUNT = 0
for clip in CLIPS:
    target = asset_path(clip)
    if not target:
        continue
    source_clip = clip.get("placeholder_source")
    if source_clip:
        source_path = ANIM_PATH + "/" + source_clip
        if not unreal.EditorAssetLibrary.does_asset_exist(source_path):
            source_path = FACE_PATH + "/" + source_clip
        if unreal.EditorAssetLibrary.does_asset_exist(source_path):
            duplicate_to(source_path, target)
            log("[MorphRigImport] placeholder %s <- %s" % (target, source_path))
        else:
            log("[MorphRigImport] placeholder source missing for %s (%s)" % (target, source_path))

    sequence = unreal.load_asset(target)
    if sequence is None or not isinstance(sequence, unreal.AnimSequence):
        continue

    if clip.get("root_motion") == "root_motion":
        try:
            unreal.MorphRigImportLibrary.set_root_motion_enabled(sequence, True)
        except Exception as exc:
            log("[MorphRigImport] root motion flag failed on %s (%s)" % (target, exc))

    if clip.get("form") == "additive":
        base = unreal.load_asset(ANIM_PATH + "/additive_base")
        try:
            unreal.MorphRigImportLibrary.mark_additive(sequence, base)
        except Exception as exc:
            log("[MorphRigImport] additive flag failed on %s (%s)" % (target, exc))

    specs = []
    for event in clip.get("events", []):
        specs.append(unreal.MorphRigNotifySpec(event_name=event.get("name", ""), time_s=float(event.get("time_s", 0.0))))
    if specs:
        try:
            NOTIFY_COUNT += unreal.MorphRigImportLibrary.add_event_notifies(sequence, specs)
        except Exception as exc:
            log("[MorphRigImport] notify write failed on %s (%s)" % (target, exc))

log("[MorphRigImport] wrote %d notify events" % NOTIFY_COUNT)


# --------------------------------------------------------------------------
# 6. runtime data (staged non-UFS)
# --------------------------------------------------------------------------
DATA_DIR = os.path.join(unreal.Paths.project_content_dir(), "Data")
if not os.path.isdir(DATA_DIR):
    os.makedirs(DATA_DIR)
for name, source in (("animation_manifest.json", MANIFEST_PATH),
                     ("face_rig.json", os.path.join(SOURCE_DIR, "face_rig.json"))):
    if os.path.exists(source):
        shutil.copyfile(source, os.path.join(DATA_DIR, name))
        log("[MorphRigImport] staged %s" % name)
    else:
        log("[MorphRigImport] missing runtime data %s" % source)


# --------------------------------------------------------------------------
# 7. the showcase map
# --------------------------------------------------------------------------
import struct
import zlib


def write_png(path, width, height, pixel_fn):
    rows = []
    for y in range(height):
        row = bytearray()
        for x in range(width):
            r, g, b = pixel_fn(x, y)
            row += bytes((r, g, b))
        rows.append(bytes(row))
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    with open(path, "wb") as handle:
        handle.write(blob)


GRID_PATH = os.path.join(unreal.Paths.project_saved_dir(), "T_Showcase_Grid.png")
write_png(GRID_PATH, 64, 64, lambda x, y: (200, 205, 215) if (x % 16 == 0 or y % 16 == 0) else (120, 126, 136))

GRID_ASSET = TEX_PATH + "/T_Showcase_Grid"
import_task(GRID_PATH, TEX_PATH, None)
GRID_TEX = unreal.load_asset(GRID_ASSET)
if GRID_TEX:
    set_prop(GRID_TEX, "srgb", True)
    try:
        GRID_TEX.modify()
    except Exception:
        pass


def build_grid_material():
    mat = create_material("M_Showcase_Grid")
    if mat is None:
        return None
    tex = unreal.load_asset(GRID_ASSET)
    uv = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -900, 0)
    # The tiling has to be a float2 (or a scalar): a float3 here does not
    # compile for Vulkan ("Arithmetic between types float2 and float3 are
    # undefined") and the material silently falls back to the default one.
    scale = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -900, 200)
    scale.set_editor_property("r", 24.0)
    mult = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -600, 0)
    MEL.connect_material_expressions(uv, "", mult, "A")
    MEL.connect_material_expressions(scale, "", mult, "B")
    if tex:
        sample = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -350, 0)
        sample.set_editor_property("texture", tex)
        MEL.connect_material_expressions(mult, "", sample, "UVs")
        MEL.connect_material_property(sample, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


GRID_MATERIAL = build_grid_material()

CUBE = unreal.load_asset("/Engine/BasicShapes/Cube.Cube")
CYLINDER = unreal.load_asset("/Engine/BasicShapes/Cylinder.Cylinder")


def spawn_box(name, location, scale, material=None, rotation=None, tag=None):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actor = eas.spawn_actor_from_class(
        unreal.StaticMeshActor, unreal.Vector(location[0], location[1], location[2]),
        unreal.Rotator(rotation[0], rotation[1], rotation[2]) if rotation else unreal.Rotator())
    if actor is None:
        return None
    actor.set_actor_label(name)
    component = actor.static_mesh_component
    if CUBE:
        component.set_static_mesh(CUBE)
    component.set_world_scale3d(unreal.Vector(scale[0], scale[1], scale[2]))
    if material:
        component.set_material(0, material)
    # StaticMeshActor components are WorldStatic with query and physics
    # collision by default, which is what the showcase room needs.
    component.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)
    if tag:
        try:
            actor.set_editor_property("tags", list(actor.get_editor_property("tags")) + [unreal.Name(tag)])
        except Exception as exc:
            log("[MorphRigImport] could not tag %s (%s)" % (name, exc))
    return actor


def build_showcase_map():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    ensure_dir("/Game/Maps")
    # new_level() refuses to overwrite an existing asset, so a re-run would
    # leave the level unsaved (and the map would keep the references of the
    # previous import).  Delete the old map first.
    if unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH):
        log("[MorphRigImport] deleting the old map %s" % MAP_PATH)
        unreal.EditorAssetLibrary.delete_asset(MAP_PATH)
    les.new_level(MAP_PATH)

    # Floor: 1200 x 1200 cm.
    spawn_box("Showcase_Floor", (0, 0, -10), (12.0, 12.0, 0.2), GRID_MATERIAL)

    # 20 degree ramp: 400 cm long.
    ramp_angle = 20.0
    ramp_length = 400.0
    rise = math.tan(math.radians(ramp_angle)) * ramp_length
    spawn_box("Showcase_Ramp", (0, 500, rise * 0.5), (4.0, ramp_length / 100.0, 0.2), GRID_MATERIAL,
              (0.0, ramp_angle, 0.0))

    # Steps with a 20 cm rise.
    for index in range(7):
        height = 20.0 * (index + 1)
        spawn_box("Showcase_Step_%d" % index, (-260, 380 + index * 40, height * 0.5),
                  (1.6, 0.4, height / 100.0), GRID_MATERIAL)

    # Prop contact station: pedestal for the beacon and a console stand.
    spawn_box("Showcase_Beacon_Pedestal", (330, 120, 45), (0.6, 0.6, 0.9), GRID_MATERIAL)
    spawn_box("Showcase_Console_Stand", (-330, -60, 50), (0.7, 0.7, 1.0), GRID_MATERIAL)

    # Back wall.
    spawn_box("Showcase_BackWall", (0, 760, 150), (12.0, 0.2, 3.0), GRID_MATERIAL)

    # Three movable aim targets.
    for index in range(3):
        target = spawn_box("AimTarget_%d" % index, (200 + index * 120, 380, 60), (0.4, 0.4, 1.2),
                           GRID_MATERIAL, tag="AimTarget")
        if target:
            target.static_mesh_component.set_simulate_physics(True)
            target.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)

    # Motion viewer: the marker the operative performs in.
    spawn_box("Showcase_MotionViewer", (0, -150, 1), (3.0, 3.0, 0.02), GRID_MATERIAL)

    # Player start.
    start = eas.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, -250, 100), unreal.Rotator())
    if start:
        start.set_actor_label("PlayerStart")

    # Lighting.
    sun = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 600), unreal.Rotator(-55, 35, 0))
    if sun:
        sun.set_actor_label("Showcase_Sun")
        sun.light_component.set_intensity(4.0)
    sky = eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 400), unreal.Rotator())
    if sky:
        sky.set_actor_label("Showcase_SkyLight")
        sky.light_component.set_intensity(1.0)

    saved = True
    try:
        saved = bool(les.save_current_level())
    except Exception as exc:
        saved = False
        log("[MorphRigImport] save_current_level failed (%s)" % exc)
    if saved:
        log("[MorphRigImport] map saved at %s" % MAP_PATH)
    else:
        log("[MorphRigImport] MAP_SAVE_FAILED %s" % MAP_PATH)


build_showcase_map()


# --------------------------------------------------------------------------
# 8. verification report
# --------------------------------------------------------------------------
log("[MorphRigImport] === VERIFICATION ===")

if SKEL_MESH:
    bone_names = unreal.MorphRigImportLibrary.get_mesh_bone_names(SKEL_MESH)
    log("[MorphRigImport] V_BONE_COUNT %d" % len(bone_names))
    log("[MorphRigImport] V_BONE_FIRST %s" % (bone_names[0] if bone_names else "NONE"))
    log("[MorphRigImport] V_BONE_LAST %s" % (bone_names[-1] if bone_names else "NONE"))
    top_z = unreal.MorphRigImportLibrary.get_mesh_reference_top_z(SKEL_MESH)
    top_bone = unreal.MorphRigImportLibrary.get_mesh_reference_top_bone(SKEL_MESH)
    log("[MorphRigImport] V_SKELETON_TOP %.2f cm (%s)" % (top_z, top_bone))
    lod_count = unreal.MorphRigImportLibrary.get_mesh_lod_count(SKEL_MESH)
    lod_sizes = unreal.MorphRigImportLibrary.get_mesh_lod_screen_sizes(SKEL_MESH)
    log("[MorphRigImport] V_LODS %d sizes %s" % (lod_count, [round(float(s), 3) for s in lod_sizes]))
    cs = unreal.MorphRigImportLibrary.get_mesh_bone_component_positions(
        SKEL_MESH, ["root", "pelvis", "head", "foot_l", "foot_r", "ball_l", "ball_r", "eye_l", "eye_r"])
    for probe in ["root", "pelvis", "head", "foot_l", "foot_r", "ball_l", "ball_r", "eye_l", "eye_r"]:
        value = cs.get(probe)
        log("[MorphRigImport] V_CSPOS %-8s %s" % (probe, ("%.3f %.3f %.3f" % (value.x, value.y, value.z)) if value else "MISSING"))
    if "foot_l" in cs and "foot_r" in cs:
        log("[MorphRigImport] V_LEFT_FOOT_X %.3f (right %.3f)" % (cs["foot_l"].x, cs["foot_r"].x))
    # The skeleton has to agree with the mesh bounds: the top bone is the
    # head, the mesh is a bit taller because of the hair and the shoes.
    bounds = SKEL_MESH.get_bounds()
    mesh_height = bounds.box_extent.z * 2.0
    log("[MorphRigImport] V_MESH_HEIGHT_CM %.2f" % mesh_height)
    log("[MorphRigImport] V_SKELETON_VS_MESH %.2f cm skeleton top vs %.2f cm mesh" % (top_z, mesh_height))

manifest_clips = {clip.get("id"): clip for clip in CLIPS}
face_ids = sorted([clip_id for clip_id in IMPORTED_ANIMS if clip_id.startswith("face_")])
body_ids = sorted([clip_id for clip_id in IMPORTED_ANIMS if not clip_id.startswith("face_")])
missing = sorted([clip_id for clip_id in manifest_clips if clip_id not in IMPORTED_ANIMS])
log("[MorphRigImport] V_MANIFEST_CLIPS %d" % len(manifest_clips))
log("[MorphRigImport] V_IMPORTED_BODY %d" % len(body_ids))
log("[MorphRigImport] V_IMPORTED_BODY_IDS %s" % body_ids)
log("[MorphRigImport] V_IMPORTED_FACE %d" % len(face_ids))
log("[MorphRigImport] V_MISSING_CLIPS %d %s" % (len(missing), missing))

additive_ok = []
additive_bad = []
rootmotion_ok = []
rootmotion_bad = []
frame_mismatch = []
notify_total = 0
for clip_id in sorted(manifest_clips.keys()):
    clip = manifest_clips[clip_id]
    sequence = unreal.load_asset(clip.get("unreal_asset", ""))
    if sequence is None:
        continue
    keys = unreal.MorphRigImportLibrary.get_anim_number_of_keys(sequence)
    notifies = unreal.MorphRigImportLibrary.get_anim_notify_count(sequence)
    notify_total += notifies
    expected = clip.get("frame_count")
    if expected is not None and int(expected) != int(keys):
        frame_mismatch.append("%s(%s!=%s)" % (clip_id, keys, expected))
    if clip.get("form") == "additive":
        if unreal.MorphRigImportLibrary.get_anim_additive_type(sequence) == 1:
            additive_ok.append(clip_id)
        else:
            additive_bad.append(clip_id)
    if clip.get("root_motion") == "root_motion":
        if unreal.MorphRigImportLibrary.get_anim_root_motion_enabled(sequence):
            rootmotion_ok.append(clip_id)
        else:
            rootmotion_bad.append(clip_id)

log("[MorphRigImport] V_ADDITIVE_OK %d %s" % (len(additive_ok), additive_ok))
log("[MorphRigImport] V_ADDITIVE_MISSING %d %s" % (len(additive_bad), additive_bad))
log("[MorphRigImport] V_ROOTMOTION_OK %d %s" % (len(rootmotion_ok), rootmotion_ok))
log("[MorphRigImport] V_ROOTMOTION_MISSING %d %s" % (len(rootmotion_bad), rootmotion_bad))
log("[MorphRigImport] V_FRAME_MISMATCH %d %s" % (len(frame_mismatch), frame_mismatch))
log("[MorphRigImport] V_NOTIFY_TOTAL %d" % notify_total)

# --------------------------------------------------------------------------
# 9. report
# --------------------------------------------------------------------------
registry = unreal.AssetRegistryHelpers.get_asset_registry()
all_assets = registry.get_assets_by_path(ASSET_ROOT, recursive=True)
log("[MorphRigImport] ASSET LIST (%d)" % len(all_assets))
for asset in all_assets:
    log("  %s [%s]" % (asset.get_editor_property("package_name"), asset.asset_class_path.asset_name))
log("[MorphRigImport] ANIM COUNT %d" % len(IMPORTED_ANIMS))
for clip_id in sorted(IMPORTED_ANIMS.keys()):
    log("  anim %s -> %s" % (clip_id, IMPORTED_ANIMS[clip_id]))
log("[MorphRigImport] IMPORT_DONE")



