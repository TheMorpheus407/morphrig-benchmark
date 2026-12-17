"""Assemble, bake and export the MorphRig Operative (run inside Blender).

usage:
    blender -b --factory-startup -P tools/export_and_bake.py -- [options]

options:
    --clips a,b,c   only bake/export these clip ids (default: every clip in
                    required_animations.csv that is registered)
    --no-fbx        build the .blend and the manifests only
    --no-save       do not write source/Operative.blend
    --blend FILE    write the .blend here instead of source/Operative.blend
    --report FILE   also write the run report as JSON

Steps
  1. geometry   character.build(1.0 / 0.5 / 0.25) -> LOD0_Operative,
                LOD1_Operative, LOD2_Operative (character islands only) plus the
                props PropCell / PropBeacon
  2. materials  five slots (Skin, Suit, Armor, Hair, Eyes) wired to the painted
                textures in source/textures
  3. rig        OperativeRig (control rig) and Operative (102 exported bones)
  4. bake       every clip -> <id> (rig) and <id>__export (export armature),
                31 face channel sweeps, additive_base
  5. save       source/Operative.blend
  6. FBX        export/Operative.fbx (three LODs), export/animations/<id>.fbx
                (+ face_<channel>, additive_base), export/props/SM_*.fbx
  7. manifests  export/animation_manifest.json, export/face_rig.json,
                docs/animation_manifest.json, docs/face_rig.json,
                docs/material_and_lod_report.json
"""
import csv
import json
import math
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                       # .../MorphRig
GEN = os.path.join(ROOT, "source", "generators")
sys.path.insert(0, GEN)
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import armature_util  # noqa: E402
import bake  # noqa: E402
import character  # noqa: E402
import clipdef  # noqa: E402
import pose as PS  # noqa: E402
import rig  # noqa: E402
import rig_def as R  # noqa: E402
import skeleton_def as S  # noqa: E402
from meshlib import normalize_weights  # noqa: E402

FPS = 30
MAT_ORDER = ["Skin", "Suit", "Armor", "Hair", "Eyes"]
CHAR_GROUPS = ("Body", "Skin", "Hair", "Eyes", "Outfit", "CyberArm")
PROPS = {"PropCell": ("SM_Cell", "socket_cell"), "PropBeacon": ("SM_Beacon", "socket_beacon_dock")}
LODS = [(1.0, 80000), (0.5, 40000), (0.25, 20000)]
FACE_SWEEP_FRAMES = 30
ACCENT = (0.05, 0.85, 1.0, 1.0)
EMISSIVE_STRENGTH = 4.0

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


def log(*a):
    print("[export]", *a)
    sys.stdout.flush()


# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------
def make_material(name):
    """Principled material wired to T_<name>_{BC,ORM,N,E}.png."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]

    def img(suffix, colorspace, x, y):
        path = os.path.join(ROOT, "source", "textures", "T_%s_%s.png" % (name, suffix))
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(path, check_existing=True)
        n.image.colorspace_settings.name = colorspace
        n.location = (x, y)
        return n

    bc = img("BC", "sRGB", -900, 300)
    orm = img("ORM", "Non-Color", -900, 0)
    nrm = img("N", "Non-Color", -900, -300)
    emi = img("E", "Non-Color", -900, -600)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-600, 0)
    nt.links.new(orm.outputs["Color"], sep.inputs["Color"])

    def multiply(a, b, x, y):
        n = nt.nodes.new("ShaderNodeVectorMath")
        n.operation = "MULTIPLY"
        n.location = (x, y)
        nt.links.new(a, n.inputs[0])
        nt.links.new(b, n.inputs[1])
        return n.outputs[0]

    # a little occlusion in the base colour: the AO map is authored for the ambient
    # term, the Blender preview should not turn it into painted shadow
    ao = nt.nodes.new("ShaderNodeMath")
    ao.operation = "MULTIPLY_ADD"
    ao.location = (-600, 250)
    nt.links.new(sep.outputs["Red"], ao.inputs[0])
    ao.inputs[1].default_value = 0.3
    ao.inputs[2].default_value = 0.7
    nt.links.new(multiply(bc.outputs["Color"], ao.outputs[0], -350, 250), bsdf.inputs["Base Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (-600, -300)
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    accent = nt.nodes.new("ShaderNodeRGB")
    accent.name = accent.label = "AccentColor"
    accent.outputs[0].default_value = ACCENT
    accent.location = (-600, -700)
    nt.links.new(multiply(emi.outputs["Color"], accent.outputs[0], -350, -600), bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = EMISSIVE_STRENGTH
    return m


def embed_rig_tools():
    """Store the rig panel/operators inside the .blend as a registered text block."""
    path = os.path.join(GEN, "rig_tools.py")
    with open(path) as fh:
        src = fh.read()
    presets = dict(R.EXPRESSIONS)
    presets.update(R.VISEMES)
    src = src.replace("PRESETS = {}", "PRESETS = " + json.dumps(presets, sort_keys=True))
    txt = bpy.data.texts.new("morphrig_rig_tools.py")
    txt.write(src)
    txt.use_module = True


# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------
def build_mesh(geo, name, groups, collection, materials):
    """One mesh object from every island whose obj is in groups."""
    used = sorted({v for isl in geo.islands if isl.obj in groups for f in isl.faces for v in f})
    remap = {v: i for i, v in enumerate(used)}
    verts = [tuple(float(c) for c in geo.verts[v]) for v in used]
    faces, uvs, mats = [], [], []
    for isl in geo.islands:
        if isl.obj not in groups:
            continue
        mi = MAT_ORDER.index(isl.material)
        for f, uv in zip(isl.faces, isl.uvs):
            faces.append([remap[v] for v in f])
            uvs.append(uv)
            mats.append(mi)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", [c for uv in uvs for pair in uv for c in pair])
    for m in MAT_ORDER:
        me.materials.append(materials[m])
    me.polygons.foreach_set("material_index", mats)
    me.polygons.foreach_set("use_smooth", [True] * len(faces))
    angles = [isl.sharp_angle for isl in geo.islands if isl.obj in groups and isl.sharp_angle]
    if angles:
        me.set_sharp_from_angle(angle=math.radians(min(angles)))
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    bones = {}
    for v in used:
        for b, val in normalize_weights(geo.weights[v], 8).items():
            bones.setdefault(b, []).append((remap[v], val))
    for b, items in bones.items():
        vg = ob.vertex_groups.new(name=b)
        for idx, val in items:
            vg.add([idx], val, "REPLACE")
    tris = sum(len(f) - 2 for f in faces)
    return ob, dict(name=name, triangles=tris, vertices=len(used),
                    influences_max=max((len(normalize_weights(geo.weights[v], 8)) for v in used), default=0))


def required_clips():
    path = os.path.join(os.path.dirname(ROOT), "required_animations.csv")
    rows = []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# FBX
# ---------------------------------------------------------------------------
def select_only(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def fbx_common():
    # armature_nodetype="NULL" keeps the armature object itself out of the bone
    # hierarchy: with the default "LIMBNODE" Unreal imports the armature node
    # as an extra root bone above "root" (103 bones instead of 102).
    return dict(use_selection=True, add_leaf_bones=False, use_armature_deform_only=False,
                armature_nodetype="NULL",
                primary_bone_axis="Y", secondary_bone_axis="X", use_custom_props=False,
                colors_type="NONE", path_mode="AUTO", axis_forward="-Y", axis_up="Z")


def export_mesh(path, meshes, arm):
    select_only(list(meshes) + [arm])
    bpy.ops.export_scene.fbx(
        filepath=path, object_types={"ARMATURE", "MESH"}, bake_anim=False,
        mesh_smooth_type="FACE", use_tspace=True, use_mesh_modifiers=True, **fbx_common())
    log("mesh", os.path.relpath(path, ROOT), os.path.getsize(path), "bytes")


def export_take(path, arm, clip_id, action, frame_start, mesh=None):
    """One FBX with exactly one AnimStack named clip_id (NLA strip trick).

    The smallest LOD is written next to the armature because Unreal's FBX
    importer rejects files that carry no geometry ("Can't detect import type").
    The mesh is exported in its rest shape and is only there to carry the
    skinning; the animation import ignores it (import_mesh = False).
    """
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = None
    # The exporter bakes the pose of every bone and never resets it between takes, so start
    # from the rest pose.  The export actions pin their unkeyed channels (bake.py), this only
    # makes the result independent of whatever the previous take left on the armature.
    for pb in arm.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
    track = ad.nla_tracks.new()
    track.name = "export"
    strip = track.strips.new(clip_id, int(frame_start), action)
    strip.name = clip_id
    objs = [arm]
    mod = mesh.modifiers.get("Armature") if mesh is not None else None
    if mod is not None:
        mod.object = arm
    if mesh is not None:
        objs.append(mesh)
    select_only(objs)
    bpy.ops.export_scene.fbx(
        filepath=path, object_types={"ARMATURE", "MESH"} if mesh is not None else {"ARMATURE"},
        bake_anim=True, bake_anim_use_all_bones=True,
        bake_anim_use_nla_strips=True, bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=True, bake_anim_step=1.0, bake_anim_simplify_factor=0.0,
        **fbx_common())
    ad.nla_tracks.remove(track)
    return os.path.getsize(path)


def export_prop(path, src_ob, pivot, name):
    """Static mesh with its origin at the socket the prop attaches to."""
    me = src_ob.data.copy()
    for v in me.vertices:
        v.co.x -= pivot[0]
        v.co.y -= pivot[1]
        v.co.z -= pivot[2]
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    select_only([ob])
    bpy.ops.export_scene.fbx(filepath=path, object_types={"MESH"}, bake_anim=False,
                             mesh_smooth_type="FACE", use_tspace=True, **fbx_common())
    bpy.data.objects.remove(ob)
    log("prop", os.path.relpath(path, ROOT), os.path.getsize(path), "bytes")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    t0 = time.time()
    only = arg("--clips")
    only = set(only.split(",")) if only else None
    do_fbx = "--no-fbx" not in ARGS
    do_save = "--no-save" not in ARGS

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    sc.render.fps = FPS
    col = bpy.data.collections.new("Operative")
    sc.collection.children.link(col)

    materials = {name: make_material(name) for name in MAT_ORDER}

    # ---- geometry ---------------------------------------------------------
    lod_meshes, lod_report = [], []
    props = {}
    for li, (detail, budget) in enumerate(LODS):
        geo = character.build(detail)
        ob, rep = build_mesh(geo, "LOD%d_Operative" % li, CHAR_GROUPS, col, materials)
        rep["detail"] = detail
        rep["budget"] = budget
        rep["within_budget"] = rep["triangles"] <= budget
        lod_report.append(rep)
        lod_meshes.append(ob)
        if li == 0:
            for group, (sm_name, socket) in PROPS.items():
                pob, prep = build_mesh(geo, group, (group,), col, materials)
                prep["name"] = sm_name
                prep["socket"] = socket
                prep["pivot_blender"] = [float(c) for c in S.BONE_BY_NAME[socket]["head"]]
                props[group] = (pob, prep)
        log("LOD%d %d tris, %d verts (budget %d)" % (li, rep["triangles"], rep["vertices"], budget))

    # ---- rig --------------------------------------------------------------
    rig_ob = rig.build_rig("OperativeRig", shapes=True)
    # Unreal skips the Blender armature dummy node only when it is named
    # "armature" (UnFbx::FFbxImporter::GetRootSkeleton).  Any other name is
    # imported as an extra root bone above "root" (103 bones instead of 102).
    exp_ob = armature_util.build_armature("armature")
    embed_rig_tools()
    for ob in lod_meshes + [p[0] for p in props.values()]:
        armature_util.bind(ob, rig_ob)
    exp_ob.hide_render = True

    # ---- bake -------------------------------------------------------------
    clipdef.load_all()
    baker = bake.Baker(rig_ob, exp_ob)
    rows = required_clips()
    ids = [r["id"] for r in rows]
    if only:
        ids = [i for i in ids if i in only]
    manifest, missing = [], []
    takes = []                      # (clip id, export action, first frame)
    for cid in ids:
        clip = clipdef.CLIPS.get(cid)
        if clip is None:
            missing.append(cid)
            continue
        info = baker.bake_clip(clip)
        frames = info["frames"]
        takes.append((cid, bpy.data.actions[info["export_action"]], frames[0]))
        d = np.array(info["root_end"]) - np.array(info["root_start"])
        dist = float(np.linalg.norm(d))
        events = [dict(name=e["name"], frame=int(round(e["t"] * FPS)), time_s=round(float(e["t"]), 4),
                       data=e.get("data") or {}) for e in sorted(clip.events, key=lambda e: e["t"])]
        manifest.append(dict(
            id=cid, form=clip.form, root_motion=clip.root_motion,
            source_action=clip.id, source_file="source/Operative.blend",
            export_file="export/animations/%s.fbx" % cid,
            unreal_asset="/Game/Operative/Anims/%s" % cid,
            frame_start=int(frames[0]), frame_end=int(frames[-1]), frame_count=len(frames),
            sample_rate=FPS, duration_s=round((frames[-1] - frames[0]) / float(FPS), 4),
            loop=bool(clip.loop), layer=clip.layer,
            root_distance_m=round(dist, 4),
            root_direction_blender=[round(float(c), 4) for c in (d / dist)] if dist > 1e-6 else [0.0, 0.0, 0.0],
            nominal_speed_cm_s=float(clip.speed or 0.0),
            playback_rate_range=[0.5, 1.5],
            blend_in_s=float(clip.blend_in), blend_out_s=float(clip.blend_out),
            entry_state=clip.entry, exit_state=clip.exit,
            additive_base="additive_base" if clip.form == "additive" else None,
            events=events, notes=clip.notes))
        log("baked %-18s %3d frames  root %.2f m  events %d" % (cid, len(frames), dist, len(events)))
    for cid in missing:
        manifest.append(dict(
            id=cid, form="one_shot", root_motion="in_place", source_action=None,
            source_file="source/Operative.blend", export_file=None,
            unreal_asset="/Game/Operative/Anims/%s" % cid, placeholder_source="idle_combat",
            frame_start=0, frame_end=0, frame_count=1, sample_rate=FPS, duration_s=0.0, loop=False,
            layer="full_body", root_distance_m=0.0, root_direction_blender=[0.0, 0.0, 0.0],
            nominal_speed_cm_s=0.0, playback_rate_range=[0.5, 1.5], blend_in_s=0.15, blend_out_s=0.2,
            entry_state="any", exit_state="any", additive_base=None, events=[],
            notes="PLACEHOLDER: clip not authored yet"))
    manifest.sort(key=lambda c: ids.index(c["id"]))

    # face channel sweeps + additive base
    # A sweep is a complete take: the body stays in the default pose and every bone is written,
    # so the export action and the control-rig action show the same pose.
    base = PS.Pose()
    frames = list(range(FACE_SWEEP_FRAMES + 1))
    face_channels = []
    for ch, lo, hi, desc in S.FACE_CHANNELS:
        poses = []
        for f in frames:
            p = base.copy()
            p.face[ch] = lo + (hi - lo) * (f / float(FACE_SWEEP_FRAMES))
            poses.append(p)
        act, exp, _ = baker.bake("face_" + ch, frames, poses)
        takes.append(("face_" + ch, exp, frames[0]))
        face_channels.append(dict(name=ch, min=lo, max=hi, description=desc,
                                  unreal_asset="/Game/Operative/Face/face_%s" % ch,
                                  export_file="export/animations/face_%s.fbx" % ch,
                                  frames=len(frames), duration_s=FACE_SWEEP_FRAMES / float(FPS)))
    if "idle_combat" in clipdef.CLIPS:
        act, exp, _ = baker.bake("additive_base", [0], [clipdef.CLIPS["idle_combat"].at(0.0)])
        takes.append(("additive_base", exp, 0))
    log("bake done: %d clips, %d frames, %d fcurves, %.1fs"
        % (baker.stats["clips"], baker.stats["frames"], baker.stats["fcurves"], time.time() - t0))

    # ---- save -------------------------------------------------------------
    blend_path = os.path.abspath(arg("--blend", os.path.join(ROOT, "source", "Operative.blend")))
    if do_save:
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        tex_dir = os.path.join(ROOT, "source", "textures")
        for image in bpy.data.images:
            if image.filepath and os.path.basename(image.filepath):
                image.filepath = "//" + os.path.relpath(tex_dir, os.path.dirname(blend_path)).replace(os.sep, "/") \
                    + "/" + os.path.basename(image.filepath)
        bpy.ops.wm.save_mainfile()
        log("saved", os.path.relpath(blend_path, ROOT), os.path.getsize(blend_path), "bytes")

    # ---- FBX --------------------------------------------------------------
    fbx_report = {}
    if do_fbx:
        os.makedirs(os.path.join(ROOT, "export", "animations"), exist_ok=True)
        os.makedirs(os.path.join(ROOT, "export", "props"), exist_ok=True)
        for ob in lod_meshes + [p[0] for p in props.values()]:
            ob.modifiers["Armature"].object = exp_ob
        export_mesh(os.path.join(ROOT, "export", "Operative.fbx"), lod_meshes, exp_ob)
        for ob in lod_meshes + [p[0] for p in props.values()]:
            ob.modifiers["Armature"].object = rig_ob
        for group, (pob, prep) in props.items():
            export_prop(os.path.join(ROOT, "export", "props", prep["name"] + ".fbx"), pob,
                        prep["pivot_blender"], prep["name"])
        for cid, action, first in takes:
            path = os.path.join(ROOT, "export", "animations", cid + ".fbx")
            fbx_report[cid] = export_take(path, exp_ob, cid, action, first, lod_meshes[2])
        for ob in lod_meshes + [p[0] for p in props.values()]:
            ob.modifiers["Armature"].object = rig_ob
        log("exported %d animation takes" % len(takes))

    # ---- dialogue audio ----------------------------------------------------
    # the speech sample is part of the export so the Unreal import has a single
    # source directory (export/); source/audio stays the authoritative copy
    audio_src = os.path.join(ROOT, "source", "audio")
    audio_dst = os.path.join(ROOT, "export", "audio")
    if os.path.isdir(audio_src):
        os.makedirs(audio_dst, exist_ok=True)
        for nm in ("dialogue.wav", "dialogue.txt", "dialogue_alignment.json"):
            if os.path.exists(os.path.join(audio_src, nm)):
                shutil.copyfile(os.path.join(audio_src, nm), os.path.join(audio_dst, nm))

    # ---- manifests --------------------------------------------------------
    doc = dict(schema="morphrig.animations/1", sample_rate=FPS, fps=FPS,
               skeleton="/Game/Operative/Operative_Skeleton",
               additive_base="/Game/Operative/Anims/additive_base",
               face_path="/Game/Operative/Face",
               root_motion_convention="root bone translation, Blender axes (x left, -y forward, z up)",
               event_names=sorted({e["name"] for c in manifest for e in c["events"]}),
               clips=manifest)
    os.makedirs(os.path.join(ROOT, "export"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    for dest in (os.path.join(ROOT, "export", "animation_manifest.json"),
                 os.path.join(ROOT, "docs", "animation_manifest.json")):
        with open(dest, "w") as fh:
            json.dump(doc, fh, indent=1)

    face_doc = dict(schema="morphrig.face/1", channels=face_channels,
                    presets=R.EXPRESSIONS, visemes=R.VISEMES,
                    composition="clip face pose + sum of channel deltas (local-space additive) + preset/viseme weights")
    if "dialogue" in clipdef.CLIPS:
        dclip = clipdef.CLIPS["dialogue"]
        keys = []
        for f in range(dclip.frames + 1):
            p = dclip.at(f / float(FPS))
            w = {k: round(float(v), 4) for k, v in p.face.items() if abs(float(v)) > 1e-4}
            if w:
                keys.append(dict(t=round(f / float(FPS), 4), frame=f, weights=w))
        face_doc["dialogue"] = dict(audio="source/audio/dialogue.wav",
                                    alignment="source/audio/dialogue_alignment.json",
                                    duration_s=dclip.dur, keyframes=keys)
    for dest in (os.path.join(ROOT, "export", "face_rig.json"),
                 os.path.join(ROOT, "docs", "face_rig.json")):
        with open(dest, "w") as fh:
            json.dump(face_doc, fh, indent=1)

    tex_report = {}
    tp = os.path.join(ROOT, "docs", "texture_report.json")
    if os.path.exists(tp):
        with open(tp) as fh:
            tex_report = json.load(fh)
    mat_report = dict(
        schema="morphrig.materials/1",
        material_slots=MAT_ORDER,
        textures=tex_report.get("maps", []),
        texture_memory_estimate_mb=tex_report.get("texture_memory_estimate_mb"),
        texture_convention=tex_report.get("convention"),
        deformation_bones=len(S.DEFORM), exported_bones=len(rig.EXPORTED),
        face_bones=len(S.FACE_BONES), face_channels=len(S.FACE_CHANNELS),
        lods=[dict(level=i, object=r["name"], triangles=r["triangles"], vertices=r["vertices"],
                   budget=r["budget"], within_budget=r["within_budget"],
                   max_influences=r["influences_max"]) for i, r in enumerate(lod_report)],
        props=[dict(object=p[1]["name"], socket=p[1]["socket"], triangles=p[1]["triangles"],
                    pivot_blender=p[1]["pivot_blender"]) for p in props.values()],
        missing_clips=missing)
    with open(os.path.join(ROOT, "docs", "material_and_lod_report.json"), "w") as fh:
        json.dump(mat_report, fh, indent=1)

    rep = dict(clips=len(manifest), baked=len(manifest) - len(missing), missing=missing,
               takes=len(takes), fbx=fbx_report, lods=lod_report,
               seconds=round(time.time() - t0, 1))
    out = arg("--report")
    if out:
        with open(out, "w") as fh:
            json.dump(rep, fh, indent=1)
    log("DONE %d/%d clips baked, %d missing, %d takes, %.1fs"
        % (rep["baked"], rep["clips"], len(missing), len(takes), rep["seconds"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
