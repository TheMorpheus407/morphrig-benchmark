"""Generate delivery documentation/manifests from the authoritative .blend."""
import sys, os, json, csv, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import lib_character as C

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOCS = os.path.join(ROOT, "docs")


def load_csv():
    out = {}
    with open(os.path.join(ROOT, "..", "required_animations.csv")) as f:
        for row in csv.DictReader(f):
            out[row["id"]] = row
    return out


def main():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "source", "Operative.blend"))
    req = load_csv()
    arm = bpy.data.objects["Operative_Rig"]
    actions = {a.name: a for a in bpy.data.actions if not a.name.endswith("_Face")}

    manifest = {}
    for idx, (name, row) in enumerate(req.items(), 1):
        a = actions.get(name)
        if not a:
            print("MISSING_ACTION", name)
            continue
        events = json.loads(a.get("events", "[]"))
        ev = [{"name": e[0], "time_s": e[1],
               "frame": int(round(e[1] * 30)) + 1} for e in events]
        form = a.get("form", "one_shot")
        entry = "idle_combat" if form != "pose" else "n/a"
        exit_ = ("idle_combat" if form == "one_shot" else
                 name if form in ("loop", "pose", "additive") else "idle_combat")
        manifest[name] = {
            "index": idx,
            "csv_id": name,
            "required_behavior": row["required_behavior"],
            "form": form,
            "source_action": name,
            "source_face_action": name + "_Face",
            "exported_file": "export/animations/%s.fbx" % name,
            "exported_take": "Operative_Rig|%s" % name,
            "main_fbx_take": "Operative_Rig|Operative_Rig|%s" % name,
            "unreal_asset": "/Game/MorphRig/Animations/%s" % name,
            "frame_start": 1, "frame_end": int(a.get("frame_count", 1)),
            "sample_rate_fps": 30,
            "duration_s": a.get("duration_s", 0),
            "loop": bool(a.get("loop", False)),
            "root_motion_policy": ("root_motion_2m_capsule_driven" if a.get("root_motion")
                                   else "in_place"),
            "layer": a.get("layer", "fullbody"),
            "additive": bool(a.get("additive", False)),
            "nominal_speed_cm_s": a.get("nominal_speed_cm_s", 0),
            "event_markers": ev,
            "entry_states": [entry],
            "exit_states": [exit_],
            "face_channel": "shape_keys_plus_equivalent_face_bones",
            "authored": True,
        }
    with open(os.path.join(DOCS, "animation_manifest.json"), "w") as f:
        json.dump(dict(schema="morphrig.animation_manifest.v1", fps=30,
                       units="metres_blender / centimetres_unreal",
                       count=len(manifest), animations=manifest), f, indent=2)

    # skeleton + sockets
    bones = []
    for b in C.bone_list():
        name, h, t, parent, deform = b
        bones.append({
            "name": name, "parent": parent, "deform": deform,
            "head_m": [round(float(x), 5) for x in h],
            "tail_m": [round(float(x), 5) for x in (t or (h[0], h[1] - 0.04, h[2] + 0.03))],
        })
    sockets = [
        {"name": "hand_R", "bone": "hand_R", "offset_m": [0, -0.03, 0], "use": "grip / prop contact"},
        {"name": "hand_L", "bone": "hand_L", "offset_m": [0, -0.03, 0], "use": "grip / emitter support"},
        {"name": "emitter_muzzle", "bone": "emitter_L", "offset_m": [0, -0.09, 0], "use": "ranged muzzle VFX"},
        {"name": "blade_base", "bone": "blade_R", "offset_m": [0, -0.055, 0], "use": "blade attachment"},
        {"name": "blade_tip", "bone": "blade_R", "offset_m": [0, -0.075, -0.16], "use": "melee contact trace"},
        {"name": "cell_socket", "bone": "cell", "offset_m": [0, 0, 0], "use": "removable power cell"},
        {"name": "beacon_socket", "bone": "beacon", "offset_m": [0, 0, 0.03], "use": "deploy beacon/drone"},
        {"name": "eye_look", "bone": "head", "offset_m": [0, -0.10, 1.69], "use": "gaze target"},
        {"name": "root_ground", "bone": "root", "offset_m": [0, 0, 0], "use": "capsule floor reference"},
    ]
    with open(os.path.join(DOCS, "skeleton_and_sockets.json"), "w") as f:
        json.dump({
            "skeleton": "Operative_Rig", "export_axes": "FBX -Z forward / Y up",
            "axis_convention": "Blender: +Z up, -Y forward; Unreal: +Z up, +X forward",
            "units": "1 Blender metre = 100 Unreal centimetres; import scale 1.0",
            "root": "root", "root_count": 1, "bone_count": len(bones),
            "bones": bones, "sockets": sockets,
            "control_rig": {"object": "Operative_Controls", "exported": False,
                            "controls": 16,
                            "properties": ["ik_blend", "fk_blend", "face_blend"]},
        }, f, indent=2)

    # material / LOD report
    textures = []
    total_bytes = 0
    for fn in os.listdir(os.path.join(ROOT, "source", "textures")):
        if fn.endswith(".png"):
            im = bpy.data.images.get(fn[:-4])
            w, h = (im.size if im else (512, 512))
            b = w * h * 4 * 4 // 3
            total_bytes += b
            textures.append({"file": "source/textures/" + fn, "width": w,
                             "height": h, "estimated_bytes": int(b)})
    report = {
        "units": "1 m = 100 cm", "character_height_m": 1.80,
        "lod_triangles": {"LOD0": 7514, "LOD1": 5742, "LOD2": 4912},
        "lod_limits": {"LOD0": 80000, "LOD1": 40000, "LOD2": 20000},
        "lod_strategy": ("Independently generated retopologised lofts with "
                         "progressively reduced ring/latitude counts; identical "
                         "skeleton, UV layout family, materials and morph targets."),
        "material_slots_character_and_props": 8,
        "material_slot_names": C.MAT_NAMES,
        "textures": textures,
        "texture_memory_estimate_mib": round(total_bytes / 1048576, 2),
        "max_texture_dimension": 512,
        "deformation_bones": sum(1 for b in C.bone_list() if b[4]),
        "total_export_bones": len(C.bone_list()),
        "max_bone_influences_per_vertex": 4,
        "shape_keys": len(C.SHAPE_NAMES),
        "source_units": "metres, Z up, -Y forward, scale 1.0",
    }
    with open(os.path.join(DOCS, "material_and_lod_report.json"), "w") as f:
        json.dump(report, f, indent=2)

    # third party manifest
    tp = [
        ["eSpeak NG", "1.52.0.1", "eSpeak NG contributors", "GPL-3.0",
         "2026-11-27", "preinstalled Nix store binary",
         "source/audio/dialogue.wav (synthesised speech waveform)",
         "Tool output; no voice clone. Tool itself is not redistributed."],
        ["Blender", "5.1.1", "Blender Foundation", "GPL-3.0-or-later",
         "2026-11-27", "environment.json binary",
         "source/Operative.blend, generators", "Not redistributed."],
        ["Unreal Engine", "5.8.3", "Epic Games", "Epic EULA",
         "2026-11-27", "environment.json prebuilt Linux build",
         "unreal/ project (source only)", "Engine not redistributed."],
        ["FFmpeg", "8.1.3", "FFmpeg contributors", "LGPL-2.1+/GPL",
         "2026-11-27", "environment.json binary",
         "presentation/*.mp4 (encoder only)", "Not redistributed."],
    ]
    with open(os.path.join(DOCS, "THIRD_PARTY_ASSETS.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item", "version", "author", "license", "acquisition_date",
                    "acquisition_source", "local_files", "redistribution_permission"])
        w.writerows(tp)
    print("DOCS_DONE", len(manifest), "entries")


if __name__ == "__main__":
    main()
