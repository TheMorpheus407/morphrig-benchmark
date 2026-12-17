#!/usr/bin/env python3
"""Build base MorphRig/source/Operative.blend (LOD0/1/2, Armature, Skin Weights, Facial Morphs, Embedded UI)
and export docs/skeleton_and_sockets.json + docs/material_and_lod_report.json."""

import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
from mathutils import Vector

from rig_schema import (
    CHARACTER_HEIGHT_M, CORRECTIVE_SHAPE_KEYS, EXPRESSION_PRESETS,
    FACIAL_SHAPE_KEYS, MATERIAL_SLOTS, build_def_bone_specs, build_socket_specs,
)
from build_meshes import (
    build_operative_mesh_lod, build_standalone_beacon_mesh, create_pbr_materials,
)
from build_rig_and_face import (
    assign_operative_weights, build_operative_armature, build_shape_keys,
)

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "source"
DOCS_DIR = ROOT / "docs"
TEX_DIR = SRC_DIR / "textures"


def setup_scene_units():
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = "METERS"
    scene.render.fps = 30
    scene.render.fps_base = 1.0


def embed_rig_ui():
    ui_path = Path(__file__).resolve().parent / "operative_rig_ui.py"
    txt = bpy.data.texts.new("operative_rig_ui.py")
    txt.from_string(ui_path.read_text(encoding="utf-8"))
    txt.use_module = True


def export_skeleton_and_sockets_json(arm_obj: bpy.types.Object) -> None:
    def_specs = build_def_bone_specs()
    sockets = build_socket_specs()
    bmap = {b["name"]: b for b in def_specs}

    # Add local offset relative to parent bone head (in meters and cm)
    for sk in sockets:
        pb = bmap[sk["parent_bone"]]
        bh = pb["head"]
        wp = sk["world_pos_m"]
        local_m = [round(wp[i] - bh[i], 5) for i in range(3)]
        sk["local_offset_from_parent_head_m"] = local_m
        sk["local_offset_cm"] = [round(c * 100.0, 3) for c in local_m]

    doc = {
        "asset_name": "Operative (Kestrel)",
        "units": {"blender_source": "meters", "unreal_target": "centimeters"},
        "character_height_m": CHARACTER_HEIGHT_M,
        "character_height_cm": CHARACTER_HEIGHT_M * 100.0,
        "axes": {
            "blender": {"forward": "-Y", "up": "+Z", "left": "+X", "handedness": "right"},
            "fbx_export": {"axis_forward": "-Y", "axis_up": "Z", "global_scale": 1.0, "apply_unit_scale": True},
            "unreal_imported": {"up": "+Z", "forward_mesh_local": "+Y (Character Mesh Yaw=-90 -> +X Actor Forward)", "scale": 1.0},
        },
        "root_bone": "root",
        "pelvis_bone": "pelvis",
        "root_pelvis_separated": True,
        "deformation_bone_count": len(def_specs),
        "total_armature_bones_in_blend": len(arm_obj.data.bones),
        "facial_shape_keys": FACIAL_SHAPE_KEYS,
        "corrective_shape_keys": CORRECTIVE_SHAPE_KEYS,
        "bones": def_specs,
        "sockets": sockets,
    }
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / "skeleton_and_sockets.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")


def export_material_and_lod_report(lod_objs: list[bpy.types.Object], arm_obj: bpy.types.Object) -> None:
    lod_stats = []
    for idx, obj in enumerate(lod_objs):
        me = obj.data
        tri_count = sum(max(1, len(p.vertices) - 2) for p in me.polygons)
        max_inf = max((len(v.groups) for v in me.vertices), default=0)
        z_vals = [v.co.z for v in me.vertices]
        lod_stats.append({
            "lod_index": idx,
            "object_name": obj.name,
            "vertices": len(me.vertices),
            "polygons": len(me.polygons),
            "triangles": tri_count,
            "spec_triangle_budget": [80000, 40000, 20000][idx],
            "within_budget": tri_count <= [80000, 40000, 20000][idx],
            "material_slots": len(me.materials),
            "shape_key_count": (len(me.shape_keys.key_blocks) - 1) if me.shape_keys else 0,
            "max_bone_influences_per_vertex": max_inf,
            "bounds_z_min_m": round(min(z_vals), 5),
            "bounds_z_max_m": round(max(z_vals), 5),
            "standing_height_m": round(max(z_vals) - min(z_vals), 5),
        })

    # Compute real texture dimensions & uncompressed + BC7/DXT5 GPU memory estimates
    tex_entries = []
    total_raw_mb = 0.0
    total_bc_mb = 0.0
    for png in sorted(TEX_DIR.glob("*.png")):
        img = bpy.data.images.load(str(png), check_existing=True)
        w, h = img.size[0], img.size[1]
        raw_mb = (w * h * 4) / (1024 * 1024)
        # With mipmaps (~1.33x) and BC7/BC5 GPU compression (1 byte/pixel)
        bc_mb = (w * h * 1.0 * 1.333) / (1024 * 1024)
        total_raw_mb += raw_mb
        total_bc_mb += bc_mb
        tex_entries.append({
            "file": f"textures/{png.name}",
            "width": w,
            "height": h,
            "within_4096_cap": max(w, h) <= 4096,
            "disk_kb": round(png.stat().st_size / 1024.0, 1),
            "uncompressed_rgba8_mb": round(raw_mb, 2),
            "estimated_gpu_bc7_mipmapped_mb": round(bc_mb, 2),
        })

    report = {
        "asset_name": "Operative (Kestrel)",
        "material_slot_count": len(MATERIAL_SLOTS),
        "spec_material_slot_cap": 8,
        "material_slots": MATERIAL_SLOTS,
        "team_variants": [
            {"id": "TeamA", "name": "Vanguard Cyan", "color_hex": "#00E0FF", "emblem": "Double-Chevron / Diamond", "material": "MI_Operative_TeamAccent"},
            {"id": "TeamB", "name": "Solar Amber", "color_hex": "#FF6C16", "emblem": "Split-Hex / Triple-Bar", "material": "MI_Operative_TeamAccent_B"},
        ],
        "deformation_bone_count": len(build_def_bone_specs()),
        "lods": lod_stats,
        "textures": tex_entries,
        "texture_memory_summary": {
            "texture_count": len(tex_entries),
            "uncompressed_rgba8_total_mb": round(total_raw_mb, 2),
            "estimated_gpu_bc7_mipmapped_total_mb": round(total_bc_mb, 2),
        },
    }
    (DOCS_DIR / "material_and_lod_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_scene_units()

    materials = create_pbr_materials()
    arm_obj = build_operative_armature()

    # Organize LODs into clean Collections
    col_lods = {}
    lod_objs = []
    for lod_idx in (0, 1, 2):
        cname = f"Operative_LOD{lod_idx}"
        col = bpy.data.collections.new(cname)
        bpy.context.scene.collection.children.link(col)
        col_lods[lod_idx] = col

        obj, _ = build_operative_mesh_lod(cname, materials, lod_idx)
        # Move into its dedicated LOD collection
        bpy.context.scene.collection.objects.unlink(obj)
        col.objects.link(obj)

        assign_operative_weights(obj, arm_obj)
        build_shape_keys(obj, arm_obj)

        # Hide LOD1 and LOD2 by default in viewport/render (LOD0 active!)
        if lod_idx > 0:
            obj.hide_viewport = True
            obj.hide_render = True
        lod_objs.append(obj)

    # Standalone Deployable Beacon prop mesh (in Props_Export collection, hidden by default)
    col_prop = bpy.data.collections.new("Standalone_Props")
    bpy.context.scene.collection.children.link(col_prop)
    beacon_obj = build_standalone_beacon_mesh(materials)
    col_prop.objects.link(beacon_obj)
    beacon_obj.hide_viewport = True
    beacon_obj.hide_render = True

    embed_rig_ui()
    export_skeleton_and_sockets_json(arm_obj)
    export_material_and_lod_report(lod_objs, arm_obj)

    # Automated Rest-Pose Zero-Drift Verification across ALL 75 DEF bones!
    bpy.context.view_layer.update()
    max_pos_err = 0.0
    max_rot_err = 0.0
    worst_bone = ""
    for b in arm_obj.data.bones:
        if not b.use_deform:
            continue
        pb = arm_obj.pose.bones[b.name]
        pe = (pb.matrix.translation - b.matrix_local.translation).length
        re = pb.matrix.to_quaternion().rotation_difference(b.matrix_local.to_quaternion()).angle
        if pe > max_pos_err:
            max_pos_err = pe
        if re > max_rot_err:
            max_rot_err = re
            worst_bone = b.name
    print(f"Rest-pose verification: max_pos_err={max_pos_err*1000:.3f}mm, max_rot_err={math.degrees(max_rot_err):.3f}deg (worst={worst_bone})")
    assert max_pos_err < 0.002, f"Rest pose position drift too large: {max_pos_err}m"
    assert math.degrees(max_rot_err) < 1.0, f"Rest pose rotation drift too large on {worst_bone}: {math.degrees(max_rot_err)}deg"

    # Save base Operative.blend (relative texture paths, zero missing files!)
    out_blend = SRC_DIR / "Operative.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    print(f"Saved base {out_blend} ({out_blend.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
