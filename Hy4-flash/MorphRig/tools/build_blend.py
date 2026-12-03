"""Build the authoritative source/Operative.blend from the generators."""
import sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector
import lib_character as C
import lib_anim as A

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "source", "Operative.blend")
FPS = 30

# Every deform bone that animation keys touch (stable across all LODs).
ANIM_BONES = [
    "root", "pelvis", "spine_01", "spine_02", "chest", "neck", "head",
    "jaw", "tongue", "eye_L", "eye_R", "brow_L", "brow_R",
    "eyelid_up_L", "eyelid_up_R", "eyelid_lo_L", "eyelid_lo_R",
    "lip_upper", "lip_lower", "mouth_L", "mouth_R",
    "clavicle_L", "clavicle_R", "upperarm_L", "upperarm_R",
    "forearm_L", "forearm_R", "hand_L", "hand_R",
    "thigh_L", "thigh_R", "shin_L", "shin_R", "foot_L", "foot_R",
    "toe_L", "toe_R", "cell", "beacon", "hair_tip", "blade_L", "blade_R",
    "emitter_L", "emitter_R",
]
for _s in A.SIDES:
    for _f in A.FINGERS:
        for _k in range(1, 3 if _f == "thumb" else 4):
            ANIM_BONES.append("%s_%02d_%s" % (_f, _k, _s))


def face_bone_transforms(sd):
    """Translate facial shape values into bone motion so the export skeleton
    carries the expression/viseme performance into Unreal."""
    out = {}
    def loc(b, x=0, y=0, z=0):
        o = out.get(b, (0, 0, 0)); out[b] = (o[0] + x, o[1] + y, o[2] + z)
    def rot(b, x=0, y=0, z=0):
        o = out.get("R:" + b, (0, 0, 0))
        out["R:" + b] = (o[0] + x, o[1] + y, o[2] + z)
    v = sd.get
    loc("eyelid_up_L", z=-0.010 * v("blink_L", 0) - 0.004 * v("squint_L", 0))
    loc("eyelid_up_R", z=-0.010 * v("blink_R", 0) - 0.004 * v("squint_R", 0))
    loc("eyelid_lo_L", z=0.006 * v("blink_L", 0))
    loc("eyelid_lo_R", z=0.006 * v("blink_R", 0))
    loc("brow_L", z=0.010 * v("brow_up_L", 0) - 0.007 * v("brow_down_L", 0))
    loc("brow_R", z=0.010 * v("brow_up_R", 0) - 0.007 * v("brow_down_R", 0))
    loc("mouth_L", x=0.010 * v("smile", 0) - 0.007 * v("frown", 0)
                      + 0.008 * v("wide", 0) - 0.006 * v("pucker", 0))
    loc("mouth_R", x=-0.010 * v("smile", 0) + 0.007 * v("frown", 0)
                      - 0.008 * v("wide", 0) + 0.006 * v("pucker", 0))
    loc("lip_lower", z=-0.012 * v("jaw_open", 0) - 0.010 * v("vis_open", 0)
                         - 0.006 * v("vis_wide", 0) - 0.008 * v("vis_round", 0))
    loc("lip_upper", y=-0.004 * v("vis_FV", 0) - 0.006 * v("vis_MBP", 0))
    rot("jaw", x=14 * v("jaw_open", 0) + 7 * v("vis_open", 0)
               + 4 * v("vis_wide", 0) + 3 * v("vis_round", 0))
    loc("tongue", y=-0.012 * v("tongue_out", 0) - 0.008 * v("vis_tongue_teeth", 0))
    return out


def apply_pose(arm, mesh_objs, pose):
    for bn in ANIM_BONES:
        pb = arm.pose.bones.get(bn)
        if not pb:
            continue
        pb.rotation_euler = tuple(math.radians(x) for x in pose.r.get(bn, (0, 0, 0)))
        pb.location = pose.t.get(bn, (0, 0, 0))
    fbt = face_bone_transforms(pose.s)
    for k, v in fbt.items():
        if k.startswith("R:"):
            pb = arm.pose.bones.get(k[2:])
            if pb:
                pb.rotation_euler = tuple(math.radians(x) for x in v)
        else:
            pb = arm.pose.bones.get(k)
            if pb:
                pb.location = v
    for ob in mesh_objs:
        kb = ob.data.shape_keys
        if not kb:
            continue
        for k, block in kb.key_blocks.items():
            if k == "Basis":
                continue
            block.value = pose.s.get(k, 0.0)


def key_pose(arm, face_obj, frame, pose):
    for bn in ANIM_BONES:
        pb = arm.pose.bones.get(bn)
        if not pb:
            continue
        pb.keyframe_insert(data_path="rotation_euler", frame=frame, group=bn)
        pb.keyframe_insert(data_path="location", frame=frame, group=bn)
    kb = face_obj.data.shape_keys
    if kb:
        for k, block in kb.key_blocks.items():
            if k != "Basis":
                block.keyframe_insert(data_path="value", frame=frame,
                                      group="FaceShapes")


def make_material_variant():
    pass


def build_dialogue_audio():
    """Synthesize word-by-word so word timings are exact."""
    import subprocess, wave, struct, shutil
    root = os.path.join(ROOT, "source", "audio")
    os.makedirs(root, exist_ok=True)
    espeak = ("/nix/store/8yki348vv0fv6akc69gy82zay7had89d-espeak-ng-1.52.0.1-"
              "unstable-2025-09-09/bin/espeak-ng")
    if not os.path.exists(espeak):
        espeak = "espeak-ng"
    line = ("Hold the lane. I am stabilizing the network. Keep the signal "
            "steady. Anchor here. We will bring the grid back online.")
    words = line.replace(".", " . ").split()
    chunks = []
    cursor = 0.0
    rate = 165
    for i, w in enumerate(words):
        path = os.path.join("/tmp/opencode", "word_%03d.wav" % i)
        subprocess.run([espeak, "-v", "en-us", "-s", str(rate), "-w", path, w],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with wave.open(path, "rb") as f:
            frames = f.readframes(f.getnframes())
            params = f.getparams()
        dur = len(frames) / 2 / params.framerate
        chunks.append((cursor, cursor + dur, w, frames))
        cursor += dur + (0.14 if w == "." else 0.05)
    total = cursor + 0.35
    sr = params.framerate
    out = bytearray(int(total * sr) * 2)
    for start, end, w, frames in chunks:
        off = int(start * sr) * 2
        out[off:off + len(frames)] = frames
    wavpath = os.path.join(root, "dialogue.wav")
    with wave.open(wavpath, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes(bytes(out))
    with open(os.path.join(root, "dialogue.txt"), "w") as f:
        f.write("OPERATIVE // dialogue performance (12-18 s)\n\n" + line + "\n")
    VIS_MAP = {
        "the": "vis_consonant", "hold": "vis_open", "lane": "vis_wide",
        "i": "vis_wide", "am": "vis_MBP", "stabilizing": "vis_wide",
        "network": "vis_consonant", "keep": "vis_consonant", "your": "vis_round",
        "channel": "vis_wide", "steady": "vis_consonant", "and": "vis_open",
        "do": "vis_round", "not": "vis_open", "let": "vis_consonant",
        "signal": "vis_wide", "fall": "vis_consonant", "anchor": "vis_open",
        "here": "vis_wide", "with": "vis_FV", "me": "vis_consonant",
        "together": "vis_consonant", "we": "vis_wide", "will": "vis_consonant",
        "bring": "vis_MBP", "grid": "vis_wide", "back": "vis_MBP",
        "online": "vis_wide", ".": "vis_MBP",
    }
    align = []
    for start, end, w, _ in chunks:
        key = w.lower().strip(".,!?")
        shape = VIS_MAP.get(key, "vis_consonant")
        align.append(dict(start=round(start, 3), end=round(end, 3),
                          word=w, viseme=shape,
                          intensity=0.75 if shape in ("vis_open", "vis_wide") else 0.55))
    align.append(dict(start=round(total - 0.35, 3), end=round(total, 3),
                      word="<silence>", viseme="vis_MBP", intensity=0.0))
    with open(os.path.join(root, "dialogue_alignment.json"), "w") as f:
        json.dump(dict(text=line, sample_rate=sr, duration=round(total, 3),
                       units="seconds", viseme_scheme="documented_8_shape_local",
                       words=align), f, indent=2)
    vis = [(a["start"], a["end"], a["viseme"], a["intensity"])
           for a in align if a["word"] != "<silence>"]
    return total, vis, line


def add_stage():
    sc = bpy.context.scene
    # neutral floor
    bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, -0.005))
    floor = bpy.context.object; floor.name = "Stage_Floor"
    m = bpy.data.materials.new("M_StageFloor")
    m.diffuse_color = (0.28, 0.30, 0.33, 1)
    floor.data.materials.append(m)
    # ramp (11.3 degrees) and 0.15 m step
    bpy.ops.mesh.primitive_cube_add(size=1, location=(2.2, -1.5, 0.22))
    ramp = bpy.context.object; ramp.name = "Stage_Ramp"
    ramp.dimensions = (2.0, 1.6, 0.30); ramp.rotation_euler.y = math.radians(-11.3)
    ramp.data.materials.append(m)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-2.2, -1.5, 0.075))
    step = bpy.context.object; step.name = "Stage_Step"
    step.dimensions = (1.6, 1.2, 0.15)
    step.data.materials.append(m)
    for loc, energy, size in (((3, -4, 5), 1100, 4), ((-3, -2, 3), 600, 3),
                              ((0, 4, 5), 900, 5)):
        bpy.ops.object.light_add(type="AREA", location=loc)
        l = bpy.context.object
        l.data.energy = energy; l.data.shape = "DISK"; l.data.size = size
        l.rotation_euler = (Vector((0, 0, 0.95)) - l.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.camera_add(location=(2.7, -3.8, 1.55))
    cam = bpy.context.object; cam.name = "Inspect_Camera"
    cam.rotation_euler = (Vector((0, 0, 0.95)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 48
    sc.camera = cam
    sc.world = bpy.data.worlds.new("Stage_World")
    sc.world.color = (0.16, 0.18, 0.21)
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.render.resolution_x = 960; sc.render.resolution_y = 1080
    sc.render.fps = FPS
    sc.frame_start = 1; sc.frame_end = 120
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0


def add_text_blocks(inv):
    txt = bpy.data.texts.new("RIG_README")
    txt.write("MORPHRIG Operative - editable source\n"
              "Deform skeleton: Operative_Rig (exported). Controls: Operative_Controls.\n"
              "96 named actions are on Operative_Rig; facial shape keys are on\n"
              "Operative_LOD0. All motion was authored by tools/lib_anim.py.\n"
              "Reset pose: set every pose bone rotation/location to 0; see\n"
              "tools/reset_pose.py. Bake controls: tools/bake_from_controls.py.\n")
    txt = bpy.data.texts.new("ANIMATION_METADATA")
    txt.write(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "fn"}
                          for k, v in inv.items()}, indent=1, default=str))


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    imgs = C.make_textures(os.path.join(ROOT, "source", "textures"))
    mats = C.make_materials(imgs)
    arm = C.build_armature()
    ctrl = C.build_control_rig(arm)
    C.connect_controls(arm, ctrl)
    mesh_objs = []
    tri_counts = {}
    for lod in (0, 1, 2):
        B = C.build_character_mesh(detail=1.0, lod=lod)
        ob = B.to_object("Operative_LOD%d" % lod)
        for bn in [b[0] for b in C.bone_list()]:
            vg = ob.vertex_groups.new(name=bn)
            for i, ws in enumerate(B.w):
                if bn in ws:
                    vg.add([i], ws[bn], "REPLACE")
        mod = ob.modifiers.new("Skin_Deform", "ARMATURE")
        mod.object = arm
        mod.use_deform_preserve_volume = True
        ob["lod_index"] = lod
        tri_counts[lod] = sum(len(f) - 2 for f in B.f)
        if lod > 0:
            ob.hide_render = True
            ob.hide_viewport = True
        else:
            mesh_objs.append(ob)
    add_stage()
    total, vis, line = build_dialogue_audio()
    inv = A.build_inventory(dialogue_frames=int(total * FPS), dialogue_visemes=vis)
    arm.animation_data_create()

    counts = {}
    for name, spec in inv.items():
        dur = spec["duration"]
        nframes = max(1, round(dur * FPS)) if dur > 0 else 1
        stride = 3 if dur > 4 else 2
        act = bpy.data.actions.new(name)
        arm.animation_data.action = act
        face_obj = bpy.data.objects["Operative_LOD0"]
        sk = face_obj.data.shape_keys
        sk.animation_data_create()
        sk.animation_data.action = bpy.data.actions.new(name + "_Face")
        act.use_fake_user = True
        sk.animation_data.action.use_fake_user = True
        frames = list(range(1, nframes + 1, stride))
        if frames[-1] != nframes:
            frames.append(nframes)
        for fr in frames:
            t = min(dur if dur > 0 else 0, (fr - 1) / FPS)
            pose = spec["fn"](t)
            apply_pose(arm, mesh_objs, pose)
            key_pose(arm, face_obj, fr, pose)
        act.use_frame_range = True
        act.frame_start = 1
        act.frame_end = nframes
        act["id"] = name
        act["form"] = "pose" if dur == 0 else ("loop" if spec["loop"] else
                       "additive" if spec["additive"] else "one_shot")
        act["duration_s"] = round(dur, 4)
        act["frame_count"] = nframes
        act["fps"] = FPS
        act["loop"] = bool(spec["loop"])
        act["root_motion"] = bool(spec["root_motion"])
        act["layer"] = spec["layer"]
        act["additive"] = bool(spec["additive"])
        act["nominal_speed_cm_s"] = spec["nominal_speed"] * 100
        act["events"] = json.dumps([[e[0], round(e[1], 4)] for e in spec["events"]])
        counts[name] = nframes
    arm.animation_data.action = None
    add_text_blocks(inv)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    report = dict(lod_triangles=tri_counts, bones=len(arm.data.bones),
                  control_bones=len(ctrl.data.bones), actions=len(inv),
                  frames=counts, dialogue_seconds=total,
                  materials=len(C.MAT_NAMES), texture_count=len(imgs))
    with open(os.path.join(ROOT, "source", "generators", "build_report.json"), "w") as f:
        json.dump(report, f, indent=2)
    print("BUILD_REPORT", json.dumps(report))


if __name__ == "__main__":
    main()
