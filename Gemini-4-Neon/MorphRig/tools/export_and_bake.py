#!/usr/bin/env python3
"""Reproducible MorphRig bake & FBX export pipeline (Blender 5.1.1 -> Unreal Engine 5.8.3).

Usage:
  blender -b --factory-startup --python-exit-code 1 -P MorphRig/tools/export_and_bake.py
  blender -b --factory-startup --python-exit-code 1 -P MorphRig/tools/export_and_bake.py -- --rebake
"""

import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion

ROOT = Path(__file__).resolve().parents[1]
BLEND_PATH = ROOT / "source" / "Operative.blend"
MANIFEST_PATH = ROOT / "docs" / "animation_manifest.json"
EXPORT_DIR = ROOT / "export"
ANIM_EXPORT_DIR = EXPORT_DIR / "animations"

sys.path.insert(0, str(ROOT / "source" / "generators"))
from anim_rig_helpers import DEF_BONE_NAMES, create_slotted_action, bind_action_to_rig, write_fcurve_samples


def rebake_all_ctrl_actions(arm_obj: bpy.types.Object, lod0_obj: bpy.types.Object, manifest: dict) -> None:
    """Re-evaluate every editable CTRL_<id> action in Operative.blend and rebake its <id> DEF+ShapeKey action."""
    sk_id = lod0_obj.data.shape_keys
    pb = arm_obj.pose.bones
    bones = arm_obj.data.bones
    scene = bpy.context.scene

    def_parent_names = {bn: (bones[bn].parent.name if bones[bn].parent else None) for bn in DEF_BONE_NAMES}
    def_rest_rel_inv = {}
    for bn in DEF_BONE_NAMES:
        b = bones[bn]
        rest_rel = (b.parent.matrix_local.inverted() @ b.matrix_local) if b.parent else b.matrix_local.copy()
        def_rest_rel_inv[bn] = rest_rel.inverted()

    all_sk_names = [kb.name for kb in sk_id.key_blocks if kb.name != "Basis"]

    # Ensure DEF constraints are ACTIVE during CTRL evaluation!
    for bn in DEF_BONE_NAMES:
        for con in pb[bn].constraints:
            con.mute = False

    for idx, entry in enumerate(manifest["animations"], 1):
        cid = entry["id"]
        ctrl_name = entry["blender_ctrl_action"]
        n_frames = int(entry["frame_end"])
        is_loop = bool(entry["loop"])

        ctrl_act = bpy.data.actions.get(ctrl_name)
        if not ctrl_act:
            raise KeyError(f"Missing editable control action '{ctrl_name}' for rebake")

        # Bind CTRL action
        arm_slot = ctrl_act.slots[0]
        key_slot = ctrl_act.slots[1] if len(ctrl_act.slots) > 1 else None
        bind_action_to_rig(ctrl_act, arm_slot, key_slot, arm_obj, lod0_obj)

        def_loc = {bn: [] for bn in DEF_BONE_NAMES}
        def_quat = {bn: [] for bn in DEF_BONE_NAMES}
        prev_quat = {bn: None for bn in DEF_BONE_NAMES}
        sk_vals = {kn: [] for kn in all_sk_names}

        for f in range(n_frames + 1):
            scene.frame_set(f)
            bpy.context.view_layer.update()
            eval_mats = {bn: pb[bn].matrix.copy() for bn in DEF_BONE_NAMES}
            for bn in DEF_BONE_NAMES:
                pn = def_parent_names[bn]
                rel_mat = (eval_mats[pn].inverted() @ eval_mats[bn]) if pn else eval_mats[bn]
                loc, quat, _ = (def_rest_rel_inv[bn] @ rel_mat).decompose()
                pq = prev_quat[bn]
                if pq is not None and quat.dot(pq) < 0.0:
                    quat = -quat
                prev_quat[bn] = quat
                def_loc[bn].append((f, loc))
                def_quat[bn].append((f, quat))

            deps = bpy.context.evaluated_depsgraph_get()
            ekbs = lod0_obj.evaluated_get(deps).data.shape_keys.key_blocks
            for kn in all_sk_names:
                sk_vals[kn].append((f, float(ekbs[kn].value)))

        def_act, d_arm_slot, d_key_slot = create_slotted_action(cid, arm_obj, lod0_obj)
        def_act.use_frame_range = True
        def_act.frame_start = 0.0
        def_act.frame_end = float(n_frames)
        def_act.use_cyclic = is_loop
        bind_action_to_rig(def_act, d_arm_slot, d_key_slot, arm_obj, lod0_obj)

        for bn in DEF_BONE_NAMES:
            locs = def_loc[bn]
            if bn in ("root", "pelvis", "prop_blade_r", "prop_power_cell", "prop_beacon") or any(v.length > 1e-4 for _, v in locs):
                for ax in range(3):
                    write_fcurve_samples(def_act, arm_obj, f'pose.bones["{bn}"].location', ax, [(f, v[ax]) for f, v in locs])
            for ax in range(4):
                write_fcurve_samples(def_act, arm_obj, f'pose.bones["{bn}"].rotation_quaternion', ax, [(f, q[ax]) for f, q in def_quat[bn]])
        for kn in all_sk_names:
            vals = sk_vals[kn]
            if any(abs(v) > 1e-4 for _, v in vals):
                write_fcurve_samples(def_act, sk_id, f'key_blocks["{kn}"].value', 0, vals)
        for m in entry.get("event_markers", []):
            pm = def_act.pose_markers.new(m["name"])
            pm.frame = int(m["frame"])

        if idx % 24 == 0 or idx == len(manifest["animations"]):
            print(f"Rebaked {idx}/{len(manifest['animations'])} actions from editable CTRL curves")


def _select_only(objs: list[bpy.types.Object]) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[0]


def _mute_def_constraints_and_drivers(arm_obj: bpy.types.Object, lod0_obj: bpy.types.Object) -> None:
    """Mute CTRL->DEF constraints and corrective drivers so baked DEF actions drive the skeleton directly."""
    pb = arm_obj.pose.bones
    for bn in DEF_BONE_NAMES:
        p = pb[bn]
        p.rotation_mode = "QUATERNION"
        for con in p.constraints:
            con.mute = True
    if arm_obj.animation_data and arm_obj.animation_data.drivers:
        for d in arm_obj.animation_data.drivers:
            d.mute = True
    sk_id = lod0_obj.data.shape_keys
    if sk_id and sk_id.animation_data and sk_id.animation_data.drivers:
        for d in sk_id.animation_data.drivers:
            d.mute = True


def _reset_def_pose(arm_obj: bpy.types.Object, lod_objs: list[bpy.types.Object]) -> None:
    if arm_obj.animation_data:
        arm_obj.animation_data.action = None
    for p in arm_obj.pose.bones:
        p.location = (0.0, 0.0, 0.0)
        p.rotation_euler = (0.0, 0.0, 0.0)
        p.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        p.scale = (1.0, 1.0, 1.0)
    for ob in lod_objs:
        sk_id = ob.data.shape_keys
        if sk_id:
            if sk_id.animation_data:
                sk_id.animation_data.action = None
            for kb in sk_id.key_blocks:
                if kb.name != "Basis":
                    kb.value = 0.0
    bpy.context.view_layer.update()


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebake", action="store_true", help="Rebake all DEF actions from editable CTRL_* actions before export")
    parser.add_argument("--only", type=str, default="", help="Optional comma-separated clip IDs to export (default: all 96)")
    args = parser.parse_args(argv)

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    ANIM_EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(BLEND_PATH))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    arm = bpy.data.objects["Armature"]
    lod0 = bpy.data.objects["Operative_LOD0"]
    lod1 = bpy.data.objects["Operative_LOD1"]
    lod2 = bpy.data.objects["Operative_LOD2"]
    beacon = bpy.data.objects["SM_Operative_Beacon"]
    lod_objs = [lod0, lod1, lod2]

    if args.rebake:
        rebake_all_ctrl_actions(arm, lod0, manifest)
        bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH), compress=True)

    # Prepare clean constraint-free DEF skeleton for deterministic FBX export (in-memory only; never overwrites .blend!)
    _mute_def_constraints_and_drivers(arm, lod0)
    _reset_def_pose(arm, lod_objs)

    fbx_common = dict(
        use_selection=True,
        global_scale=1.0,
        apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_NONE",
        use_space_transform=True,
        bake_space_transform=False,
        axis_forward="-Y",
        axis_up="Z",
        primary_bone_axis="Y",
        secondary_bone_axis="X",
        use_armature_deform_only=True,
        add_leaf_bones=False,
        mesh_smooth_type="FACE",
        use_tspace=True,
        use_mesh_modifiers=False,  # CRITICAL: keep Shape Keys intact for Unreal Morph Targets!
        path_mode="RELATIVE",
        embed_textures=False,
    )

    if not args.only:
        # 1) Export SkeletalMesh LOD0 (primary Operative.fbx), LOD1, LOD2
        for lod_obj, out_name in [
            (lod0, "Operative.fbx"),
            (lod1, "Operative_LOD1.fbx"),
            (lod2, "Operative_LOD2.fbx"),
        ]:
            _reset_def_pose(arm, lod_objs)
            _select_only([arm, lod_obj])
            out_p = EXPORT_DIR / out_name
            bpy.ops.export_scene.fbx(
                filepath=str(out_p),
                object_types={"ARMATURE", "MESH"},
                bake_anim=False,
                **fbx_common,
            )
            print(f"Exported mesh {out_p.name} ({out_p.stat().st_size / 1024:.1f} KB)")

        # 2) Export standalone deployable Beacon prop StaticMesh
        _select_only([beacon])
        bp = EXPORT_DIR / "SM_Operative_Beacon.fbx"
        bpy.ops.export_scene.fbx(
            filepath=str(bp),
            object_types={"MESH"},
            bake_anim=False,
            **fbx_common,
        )
        print(f"Exported prop {bp.name} ({bp.stat().st_size / 1024:.1f} KB)")

    # 3) Export all 96 named baked animation FBX clips (with skeletal + facial/corrective morph curves!)
    filter_ids = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.render.fps_base = 1.0

    exported_count = 0
    for idx, entry in enumerate(manifest["animations"], 1):
        cid = entry["id"]
        if filter_ids and cid not in filter_ids:
            continue
        act = bpy.data.actions.get(cid)
        if not act:
            raise KeyError(f"Missing baked DEF action '{cid}' in Operative.blend")

        _reset_def_pose(arm, lod_objs)
        arm_slot = act.slots[0]
        key_slot = act.slots[1] if len(act.slots) > 1 else None
        bind_action_to_rig(act, arm_slot, key_slot, arm, lod0)

        scene.frame_start = int(entry["frame_start"])
        scene.frame_end = int(entry["frame_end"])
        scene.frame_set(scene.frame_start)
        bpy.context.view_layer.update()

        # Check if this clip actually has animated Shape Keys; include LOD0 mesh so FBX exports morph curves!
        has_sk = False
        if key_slot:
            from bpy_extras import anim_utils
            cb = anim_utils.action_get_channelbag_for_slot(act, key_slot)
            has_sk = (cb is not None and len(cb.fcurves) > 0)

        # Include LOD0 when morph curves exist (exports DeformPercent morph animation cleanly into UE5!);
        # otherwise export pure Armature skeleton animation for ultra-fast lightweight clips!
        if has_sk:
            _select_only([arm, lod0])
            obj_types = {"ARMATURE", "MESH"}
        else:
            _select_only([arm])
            obj_types = {"ARMATURE"}

        out_fbx = ANIM_EXPORT_DIR / f"{cid}.fbx"
        bpy.ops.export_scene.fbx(
            filepath=str(out_fbx),
            object_types=obj_types,
            bake_anim=True,
            bake_anim_use_all_bones=True,
            bake_anim_use_nla_strips=False,
            bake_anim_use_all_actions=False,
            bake_anim_force_startend_keying=True,
            bake_anim_step=1.0,
            bake_anim_simplify_factor=0.0,
            **fbx_common,
        )
        exported_count += 1
        if exported_count % 24 == 0 or idx == len(manifest["animations"]):
            print(f"Exported {exported_count} animation FBX clips (latest: {cid}.fbx, has_morphs={has_sk})")

    print(f"Export complete! Total animation FBX files exported: {exported_count}")


if __name__ == "__main__":
    main()
