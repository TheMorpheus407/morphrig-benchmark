"""Render the three demonstration videos from the delivered Operative.blend."""
import bpy, os, sys, math, shutil
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TMP = "/tmp/opencode/morph_video"
PRES = os.path.join(ROOT, "presentation")
os.makedirs(PRES, exist_ok=True)
os.makedirs(TMP, exist_ok=True)


def setup(engine="CYCLES", w=640, h=720):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "source", "Operative.blend"))
    sc = bpy.context.scene
    sc.render.engine = engine
    sc.cycles.samples = 8
    sc.cycles.use_denoising = False
    sc.cycles.device = "CPU"
    sc.render.resolution_x = w
    sc.render.resolution_y = h
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    for ob in bpy.data.objects:
        if ob.name.startswith("Operative_LOD") and ob.name != "Operative_LOD0":
            ob.hide_render = True
    sc.frame_start = 1
    return sc


def camera(sc, loc, target, lens):
    cam = bpy.data.objects["Inspect_Camera"]
    cam.location = loc
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    sc.camera = cam


def frame_still(sc, path):
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def render_sequence(sc, action_name, start, end, prefix):
    arm = bpy.data.objects["Operative_Rig"]
    sk = bpy.data.objects["Operative_LOD0"].data.shape_keys
    arm.animation_data.action = bpy.data.actions.get(action_name)
    sk.animation_data.action = bpy.data.actions.get(action_name + "_Face")
    sc.frame_start = start
    sc.frame_end = end
    sc.render.filepath = prefix
    bpy.ops.render.render(animation=True)


def turntable():
    sc = setup(w=640, h=720)
    camera(sc, (2.8, -3.6, 1.55), (0, 0, 0.96), 46)
    arm = bpy.data.objects["Operative_Rig"]
    sk = bpy.data.objects["Operative_LOD0"].data.shape_keys
    arm.animation_data.action = bpy.data.actions["idle_combat"]
    sk.animation_data.action = bpy.data.actions["idle_combat_Face"]
    out = os.path.join(TMP, "turntable")
    os.makedirs(out, exist_ok=True)
    for i in range(180):
        f = i + 1
        sc.frame_set(f)
        arm.pose.bones["root"].rotation_euler.z = math.radians(i * 2.0)
        bpy.context.view_layer.update()
        frame_still(sc, os.path.join(out, "%04d.png" % f))
    print("TURNTABLE_FRAMES 180")


def motion():
    sc = setup(w=640, h=720)
    camera(sc, (2.8, -3.6, 1.55), (0, 0, 0.96), 46)
    clips = ["idle_combat", "walk_f", "run_f", "melee_1", "melee_3",
             "ranged_burst", "reload", "cast_directional", "channel_loop",
             "hit_f", "knockdown_front", "getup_front", "death_front",
             "respawn", "victory"]
    for name in clips:
        a = bpy.data.actions.get(name)
        if not a:
            continue
        n = min(42, int(a.get("frame_count", 30)))
        render_sequence(sc, name, 1, n, os.path.join(TMP, "motion", name + "_"))
    print("MOTION_CLIPS", len(clips))


def face():
    sc = setup(w=720, h=720)
    camera(sc, (0.0, -0.72, 1.685), (0, -0.03, 1.679), 58)
    a = bpy.data.actions["dialogue"]
    n = int(a.get("frame_count", 534))
    render_sequence(sc, "dialogue", 1, n, os.path.join(TMP, "face", "face_"))
    print("FACE_FRAMES", n)


if __name__ == "__main__":
    mode = sys.argv[-1]
    os.makedirs(os.path.join(TMP, "motion"), exist_ok=True)
    os.makedirs(os.path.join(TMP, "face"), exist_ok=True)
    {"turntable": turntable, "motion": motion, "face": face}[mode]()
