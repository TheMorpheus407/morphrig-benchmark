"""Bake and export the Operative from source/Operative.blend.

    blender -b source/Operative.blend -P tools/export_and_bake.py -- [--rebake [clip ...]] [--no-fbx]

--rebake     re-bake the deform actions (BAKE_<clip>) from the editable control actions first, then save
             the .blend. Without clip names every clip is re-baked. Use after editing a control action.
Output       export/Operative.fbx, export/Operative_LOD1.fbx, export/Operative_LOD2.fbx, export/SM_Beacon.fbx,
             export/animations/<clip>.fbx + <clip>.curves.json, export/textures/, export/unreal_import.json,
             docs/animation_manifest.json, docs/skeleton_and_sockets.json, docs/material_and_lod_report.json

FBX convention: data is converted to centimetres (scene unit 0.01) so Unreal imports without any scale
repair; -Y front in Blender arrives as +Y front in Unreal (mannequin convention), +X stays character left."""
import json
import math
import os
import shutil
import sys

import bpy
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "source", "generators"))

import mg_params
import mg_skeleton
import mg_morphs
import mg_gear
import mg_meshlib
import mg_unwrap
import mg_blender
import anim_build

EXPORT = os.path.join(ROOT, "export")
ANIMS = os.path.join(EXPORT, "animations")
DOCS = os.path.join(ROOT, "docs")
UE_ANIM = "/Game/MorphRig/Animations"

FBX_COMMON = dict(use_selection=True, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
                  global_scale=1.0, axis_forward="-Z", axis_up="Y", add_leaf_bones=False,
                  primary_bone_axis="Y", secondary_bone_axis="X", use_armature_deform_only=False,
                  mesh_smooth_type="FACE", use_mesh_modifiers=False, use_tspace=False, use_triangles=True,
                  bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False, bake_anim_simplify_factor=0.0,
                  bake_anim_step=1.0, path_mode="AUTO")


def log(*a):
    print("[export]", *a, flush=True)


def argv():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def to_ue(v):
    """Blender metres -> Unreal component space centimetres."""
    return [round(v[0] * 100, 4), round(-v[1] * 100, 4), round(v[2] * 100, 4)]


def clip_table():
    return json.loads(bpy.data.texts["morphrig_clips.json"].as_string())


def rebake(names):
    rig = bpy.data.objects["Operative_Rig"]
    deform = bpy.data.objects["Operative_Deform"]
    meshes = [o for o in bpy.data.objects if o.name.startswith("SK_Operative")]
    for o in meshes:
        o.hide_viewport = True
    deform.hide_set(False)
    ctx = anim_build.Context(rig, deform)
    table = clip_table()
    for c in table:
        if names and c["id"] not in names:
            continue
        act = bpy.data.actions[c["id"]]
        for pb in rig.pose.bones:
            pb.location = (0, 0, 0)
            pb.rotation_quaternion = (1, 0, 0, 0)
        rig.animation_data_create()
        rig.animation_data.action = act
        rig.animation_data.action_slot = act.slots[0]

        class Info:
            pass
        info = Info()
        info.id, info.frames, info.form = c["id"], int(act.frame_end), c["form"]
        c["face_curves"] = anim_build.bake(ctx, info)
        c["frames"] = info.frames
        c["duration"] = round(info.frames / c["fps"], 4)
        log("rebaked", c["id"])
    rig.animation_data.action = None
    for o in meshes:
        o.hide_viewport = False
    txt = bpy.data.texts["morphrig_clips.json"]
    txt.clear()
    txt.write(json.dumps(table, separators=(",", ":")))
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_mainfile()
    log("saved re-baked blend")


def select_only(objs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.hide_set(False)
        o.hide_viewport = False
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def reset_pose(arm):
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)


def to_centimetres(arm, meshes):
    """Scale all export data by 100 and tell Blender one unit is a centimetre."""
    S = Matrix.Scale(100.0, 4)
    bpy.context.scene.unit_settings.scale_length = 0.01
    arm.data.transform(S)
    for o in meshes:
        o.data.transform(S, shape_keys=True)
    for act in bpy.data.actions:
        if not act.name.startswith("BAKE_"):
            continue
        cb = act.layers[0].strips[0].channelbag(act.slots[0])
        for fc in cb.fcurves:
            if fc.data_path.endswith(".location"):
                for kp in fc.keyframe_points:
                    kp.co.y *= 100.0
                    kp.handle_left.y *= 100.0
                    kp.handle_right.y *= 100.0


def export_beacon(path, deform):
    """The deployed beacon as a static mesh, legs unfolded, standing on the origin."""
    M = mg_meshlib.Mesh()
    mg_gear.build_beacon(M, mg_params.LODS[0], offset=(0, 0, 0), bone="x", unfolded=True)
    # same texture placement as the beacon on the belt
    mg_unwrap.apply(M, json.loads(bpy.data.texts["morphrig_uv_layout.json"].as_string()))
    low = min(p.z for p in M.co)
    for p in M.co:
        p.z -= low
        p *= 100.0
    ob = mg_blender.to_object(M, "SM_Beacon")
    used = sorted({poly.material_index for poly in ob.data.polygons})
    mats = [ob.data.materials[i] for i in used]
    remap = {old: new for new, old in enumerate(used)}
    indices = [remap[poly.material_index] for poly in ob.data.polygons]
    ob.data.materials.clear()          # this also resets the face indices, so they are assigned afterwards
    for m in mats:
        ob.data.materials.append(m)
    for poly, index in zip(ob.data.polygons, indices):
        poly.material_index = index
    select_only([ob])
    bpy.ops.export_scene.fbx(filepath=path, object_types={"MESH"}, bake_anim=False, **FBX_COMMON)
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    bpy.data.objects.remove(ob)
    return tris


def sockets(deform):
    """Attachment points in component space (metres, Blender axes) with their parent bone."""
    rest = {b.name: b for b in deform.data.bones}
    ef = mg_skeleton.emitter_frame()
    bf = mg_skeleton.blade_frame()
    out = []

    def add(name, bone, pos, forward, note):
        out.append(dict(name=name, bone=bone, position=[round(c, 5) for c in pos],
                        forward=[round(c, 5) for c in Vector(forward).normalized()], note=note))

    for side in ("l", "r"):
        h = rest["hand_" + side]
        mid = rest["middle_01_" + side].head_local
        palm = h.head_local.lerp(mid, 0.6)
        add("socket_hand_" + side, "hand_" + side, palm, mid - h.head_local, "grip point in the palm")
    add("socket_muzzle", "lowerarm_twist_r", ef["muzzle"], ef["d"], "wrist emitter muzzle (ranged, casts)")
    add("socket_blade_base", "blade_r", bf["hinge"] - ef["d"] * 0.03, -ef["d"], "blade root; rotates with the blade")
    add("socket_blade_tip", "blade_r", bf["hinge"] - ef["d"] * bf["length"], -ef["d"],
        "blade tip (folded position at rest, extended when the blade bone rotates 180 degrees)")
    add("socket_cell", "cell_r", ef["cell"], ef["d"], "removable power cell centre")
    add("socket_beacon_dock", "pelvis", mg_skeleton.beacon_frame()["pos"], (0, 1, 0), "belt dock of the beacon")
    add("fx_chest", "spine_03", Vector((0, -0.11, 1.36)), (0, -1, 0), "chest effect anchor (self casts, hits)")
    add("fx_back_node", "spine_03", Vector((0, 0.13, 1.355)), (0, 1, 0), "uplink node on the back plate")
    add("fx_head", "head", Vector((0, 0.0, 1.86)), (0, 0, 1), "status indicator anchor above the head")
    add("fx_ground", "root", Vector((0, 0, 0)), (0, -1, 0), "ground anchor (ground casts, blink)")
    return out


def bone_report(deform, meshes):
    rows = []
    weighted = set()
    for o in meshes:
        names = {g.index: g.name for g in o.vertex_groups}
        for v in o.data.vertices:
            for g in v.groups:
                if g.weight > 0:
                    weighted.add(names[g.group])
    for b in deform.data.bones:
        m = b.matrix_local
        local = (b.parent.matrix_local.inverted() @ m) if b.parent else m
        rows.append(dict(name=b.name, parent=b.parent.name if b.parent else None,
                         head_component_cm_ue=to_ue(b.head_local),
                         local_translation_cm=[round(c * 100, 4) for c in local.to_translation()],
                         length_cm=round(b.length * 100, 3), skinned=b.name in weighted))
    return rows, sorted(weighted)


def scrub_paths(files):
    """Blender writes absolute paths (the .blend, texture files) into FBX files. Unreal does not use them.
    They are overwritten with relative paths of exactly the same length, so the binary layout is unchanged."""
    root = (ROOT + os.sep).encode()
    relative = b"./" * (len(root) // 2) + b"/" * (len(root) % 2)
    for path in files:
        with open(path, "rb") as f:
            data = f.read()
        if root in data:
            with open(path, "wb") as f:
                f.write(data.replace(root, relative))


def texture_memory(texdir):
    """GPU memory estimate with full mip chains: BC7/BC5 = 1 byte per texel, BC1 = 0.5."""
    rows, total = [], 0
    for name in sorted(os.listdir(texdir)):
        if not name.endswith(".png"):
            continue
        img = bpy.data.images.load(os.path.join(texdir, name))
        w, h = img.size
        bpy.data.images.remove(img)
        bpp = 0.5 if name.endswith("_ORM.png") else 1.0
        size = int(w * h * bpp * 4 / 3)
        total += size
        rows.append(dict(texture=name, width=w, height=h, estimate_bytes=size,
                         format="BC1" if bpp == 0.5 else ("BC5" if "Normal" in name else "BC7")))
    return rows, total


def main():
    args = argv()
    os.makedirs(ANIMS, exist_ok=True)
    os.makedirs(DOCS, exist_ok=True)
    if "--rebake" in args:
        names = [a for a in args[args.index("--rebake") + 1:] if not a.startswith("--")]
        rebake(names)
    no_fbx = "--no-fbx" in args

    table = clip_table()
    deform = bpy.data.objects["Operative_Deform"]
    meshes = [bpy.data.objects["SK_Operative_LOD%d" % i] for i in range(3)]
    for pb in deform.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
    if deform.animation_data:
        deform.animation_data.action = None
    for m in meshes:
        if m.data.shape_keys:
            if m.data.shape_keys.animation_data:
                m.data.shape_keys.animation_data_clear()
            for kb in m.data.shape_keys.key_blocks:
                kb.value = 0.0
    reset_pose(deform)

    # ---- reports from the metre-scale data (before conversion)
    bones, skinned = bone_report(deform, meshes)
    socks = sockets(deform)
    lod_rows = []
    for i, m in enumerate(meshes):
        tris = sum(len(p.vertices) - 2 for p in m.data.polygons)
        used = sorted({p.material_index for p in m.data.polygons})
        influences = max(sum(1 for g in v.groups if g.weight > 0) for v in m.data.vertices)
        lod_rows.append(dict(lod=i, triangles=tris, vertices=len(m.data.vertices),
                             material_slots=[m.data.materials[k].name for k in used],
                             max_bone_influences=influences, morph_targets=len(m.data.shape_keys.key_blocks) - 1))
    zs = [v.co.z for v in meshes[0].data.vertices]
    body = [v.co.z for v in meshes[0].data.vertices if v.co.z > 1.7]
    height = dict(mesh_min_z_m=round(min(zs), 4), mesh_max_z_m=round(max(zs), 4), standing_height_m=round(max(body), 3))

    # ---- textures
    tex_src = os.path.join(ROOT, "source", "textures")
    tex_dst = os.path.join(EXPORT, "textures")
    if os.path.isdir(tex_dst):
        shutil.rmtree(tex_dst)
    shutil.copytree(tex_src, tex_dst)
    tex_rows, tex_total = texture_memory(tex_dst)

    scene = bpy.context.scene
    deform.name = "Armature"
    deform.data.name = "Armature"
    to_centimetres(deform, meshes)
    for m in meshes:
        m.data.update()

    beacon_tris = 0
    if not no_fbx:
        scene.frame_set(0)
        for i, m in enumerate(meshes):
            path = os.path.join(EXPORT, "Operative.fbx" if i == 0 else "Operative_LOD%d.fbx" % i)
            select_only([deform, m])
            bpy.ops.export_scene.fbx(filepath=path, object_types={"ARMATURE", "MESH"}, bake_anim=False,
                                     **FBX_COMMON)
            log("mesh", os.path.basename(path))
        beacon_tris = export_beacon(os.path.join(EXPORT, "SM_Beacon.fbx"), deform)

    # ---- animations
    deform.animation_data_create()
    for m in meshes:
        m.hide_viewport = True
    for c in table:
        act = bpy.data.actions["BAKE_" + c["id"]]
        reset_pose(deform)
        deform.animation_data.action = act
        deform.animation_data.action_slot = act.slots[0]
        scene.frame_start = 0
        scene.frame_end = c["frames"]
        scene.frame_set(0)
        if not no_fbx:
            select_only([deform])
            bpy.ops.export_scene.fbx(filepath=os.path.join(ANIMS, c["id"] + ".fbx"), object_types={"ARMATURE"},
                                     bake_anim=True, **FBX_COMMON)
        with open(os.path.join(ANIMS, c["id"] + ".curves.json"), "w") as f:
            json.dump(dict(id=c["id"], fps=c["fps"], frames=c["frames"], curves=c["face_curves"]), f,
                      separators=(",", ":"))
    log("animations", len(table))
    if not no_fbx:
        scrub_paths([os.path.join(d, n) for d in (EXPORT, ANIMS) for n in os.listdir(d) if n.endswith(".fbx")])

    # ---- manifest and documents
    manifest = dict(
        project="MorphRig", character=mg_params.CHARACTER_NAME, fps=mg_params.FPS, clip_count=len(table),
        conventions=dict(
            blender="metres, Z up, character faces -Y, +X is the character's left",
            unreal="centimetres, Z up, mesh faces +Y in component space (actor mesh rotated -90 yaw to face +X)",
            aim="yaw positive = character's right, pitch positive = up",
            travel="nominal_travel rows are [x_m, y_m, yaw_deg] per frame in Blender axes, applied by the host"),
        clips=[])
    for c in table:
        entry = dict(
            id=c["id"], form=c["form"], source_action=c["id"], baked_action="BAKE_" + c["id"],
            exported_file="export/animations/%s.fbx" % c["id"],
            face_curve_file="export/animations/%s.curves.json" % c["id"],
            unreal_asset="%s/A_%s.A_%s" % (UE_ANIM, c["id"], c["id"]),
            frame_start=0, frame_end=c["frames"], sample_rate=c["fps"], duration_seconds=c["duration"],
            loop=c["form"] == "loop", root_motion=c["root"], layer=c["layer"],
            additive=c["form"] == "additive", entry_state=c["entry"], exit_state=c["exit"],
            interrupt=c["interrupt"], events=[dict(frame=f, time=round(f / c["fps"], 4), name=n)
                                              for f, n in c["events"]],
            foot_contacts=c["contacts"], nominal_speed_cm_s=c["speed_cm_s"],
            travel_direction_deg=c["direction_deg"], notes=c["notes"],
            morph_curves=sorted(c["face_curves"]))
        if c["nominal_travel"]:
            entry["nominal_travel"] = c["nominal_travel"]
        manifest["clips"].append(entry)
    with open(os.path.join(DOCS, "animation_manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)

    hierarchy = dict(
        units="Blender source in metres; exported FBX in centimetres",
        axes=manifest["conventions"], root_bone="root", bone_count=len(bones), skinned_bone_count=len(skinned),
        bones=bones, sockets=[dict(s, position_cm_ue=to_ue(s["position"]),
                                   forward_ue=[s["forward"][0], -s["forward"][1], s["forward"][2]]) for s in socks])
    with open(os.path.join(DOCS, "skeleton_and_sockets.json"), "w") as f:
        json.dump(hierarchy, f, indent=1)

    report = dict(
        budgets=dict(lod0_triangles=80000, lod1_triangles=40000, lod2_triangles=20000, material_slots=8,
                     texture_max=4096, influences=8),
        lods=lod_rows, deployed_beacon_prop_triangles=beacon_tris,
        material_slots=mg_params.MATERIALS, material_slot_count=len(mg_params.MATERIALS),
        textures=tex_rows, texture_memory_estimate_bytes=tex_total,
        texture_memory_estimate_mib=round(tex_total / 1048576, 2),
        deformation_bone_count=len(skinned), skeleton_bone_count=len(bones), height=height,
        team_variants={k: v["label"] for k, v in mg_params.TEAM.items()})
    with open(os.path.join(DOCS, "material_and_lod_report.json"), "w") as f:
        json.dump(report, f, indent=1)

    # ---- data consumed by tools/ue_import.py
    ue = dict(
        clips=[dict(id=c["id"], frames=c["frames"], fps=c["fps"], form=c["form"], root=c["root"], layer=c["layer"],
                    events=c["events"], contacts=c["contacts"], speed=c["speed_cm_s"], direction=c["direction_deg"],
                    travel=c["nominal_travel"], curves=sorted(c["face_curves"]))
               for c in table],
        morphs=mg_morphs.MORPHS, visemes=mg_morphs.VISEMES, expressions=mg_morphs.EXPRESSIONS,
        jaw_degrees=mg_morphs.JAW_DEGREES, sockets=hierarchy["sockets"], materials=mg_params.MATERIALS,
        teams={k: dict(color=list(v["color"]), label=v["label"], icon=v["icon"]) for k, v in mg_params.TEAM.items()},
        lod_triangles=[r["triangles"] for r in lod_rows], bone_count=len(bones), skinned_bones=len(skinned))
    with open(os.path.join(EXPORT, "unreal_import.json"), "w") as f:
        json.dump(ue, f, separators=(",", ":"))
    log("done", "triangles", [r["triangles"] for r in lod_rows], "bones", len(bones), "skinned", len(skinned),
        "textures %.1f MiB" % (tex_total / 1048576))


main()
