"""Render the synchronized speech presentation from the delivered Blender asset."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

import bpy
from mathutils import Vector


PROJECT = Path(__file__).resolve().parents[1]
OUTPUT = PROJECT / ".work" / "face_performance"
FPS = 30


def arg_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stills", action="store_true", help="Render representative frames for inspection.")
    parser.add_argument("--size", default=1280, type=int, help="Render width, height follows a 16:9 aspect.")
    parser.add_argument("--cpu", action="store_true", help="Use CPU Cycles instead of local CUDA/OptiX.")
    parser.add_argument("--first-frame", type=int, default=1, help="Resume from this frame when prior PNGs are present.")
    parser.add_argument("--reuse-frames", action="store_true")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def srgb(color):
    return tuple(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in color)


def area(name, position, aim, energy, size, color, shape="DISK"):
    source = bpy.data.lights.new(name, "AREA")
    source.energy = energy
    source.color = color
    source.shape = shape
    source.size = size
    obj = bpy.data.objects.new(name, source)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(aim) - obj.location).to_track_quat("-Z", "Y").to_euler()


def cyc_wall():
    # A broad self-lit background keeps studio lighting independent from the subject.
    mesh = bpy.data.meshes.new("Portrait backdrop")
    mesh.from_pydata(((-7, .90, -2), (7, .90, -2), (7, .90, 7), (-7, .90, 7)), (), ((0, 1, 2, 3),))
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    material = bpy.data.materials.new("Night slate cyc")
    material.use_nodes = True
    node = material.node_tree.nodes
    link = material.node_tree.links
    node.clear()
    uv = node.new("ShaderNodeTexCoord")
    multiply = node.new("ShaderNodeVectorMath")
    multiply.operation = "MULTIPLY"
    multiply.inputs[1].default_value = (6.8, 1., 5.)
    center = node.new("ShaderNodeVectorMath")
    center.operation = "DISTANCE"
    center.inputs[1].default_value = (3.22, 0., 1.95)
    color = node.new("ShaderNodeValToRGB")
    color.color_ramp.elements[0].position = .01
    color.color_ramp.elements[1].position = .99
    color.color_ramp.elements[0].color = (*srgb((.13, .25, .27)), 1)
    color.color_ramp.elements[1].color = (*srgb((.035, .070, .087)), 1)
    emit = node.new("ShaderNodeEmission")
    emit.inputs[1].default_value = 1.0
    material_output = node.new("ShaderNodeOutputMaterial")
    link.new(uv.outputs["Generated"], multiply.inputs[0])
    link.new(multiply.outputs["Vector"], center.inputs[0])
    link.new(center.outputs["Value"], color.inputs["Fac"])
    link.new(color.outputs["Color"], emit.inputs[0])
    link.new(emit.outputs["Emission"], material_output.inputs["Surface"])
    mesh.materials.append(material)


def smoothstep(x):
    x = max(0, min(1, x))
    return x * x * (3 - 2 * x)


def position_camera(camera, t, beats):
    # The first and final gestures get head-and-torso framing.
    # The emotional turn pushes in enough to distinguish lids and visemes.
    relief = beats["relief"]
    point = beats["point_gate"]
    push = smoothstep((t - (relief - 1.45)) / 1.65) * (1 - smoothstep((t - (point - 1.75)) / 1.38))
    approach = .10 * smoothstep(t / 1.5)
    angle = math.radians(11 - 10.5 * push + 2.7 * math.sin(t * .29))
    distance = 2.81 - 1.15 * push - approach
    aim_x = .015 + .010 * math.sin(t * .31)
    aim_z = 1.367 + .198 * push
    camera.location = (aim_x + math.sin(angle) * distance, -math.cos(angle) * distance, aim_z + .03)
    camera.rotation_euler = (Vector((aim_x, -.02, aim_z)) - camera.location).to_track_quat("-Z", "Y").to_euler()


def lighting(scene):
    cyc_wall()
    scene.world.color = (.078, .086, .091)
    area("Warm portrait key", (-.63, -1.11, 2.33), (0, 0, 1.49), 55, .85, (1., .895, .757))
    area("Cool face fill", (.86, -.92, 1.69), (0, -.015, 1.47), 33, .79, (.72, .87, 1.))
    area("Tessera rim", (.31, .48, 2.03), (0, 0, 1.41), 36, .79, (.54, .91, 1.))
    area("Low return", (-.42, -.63, .99), (0, -.03, 1.37), 9, .64, (.88, .81, .70))


def configure_cycles(scene, use_cpu):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 14
    scene.cycles.adaptive_threshold = .055
    scene.cycles.use_denoising = True
    scene.render.use_persistent_data = True
    if use_cpu:
        return
    preferences = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            preferences.compute_device_type = backend
            preferences.get_devices()
        except RuntimeError:
            continue
        devices = [device for device in preferences.devices if device.type == backend]
        if devices:
            for device in preferences.devices:
                device.use = device.type == backend
            scene.cycles.device = "GPU"
            print(f"FACE RENDER using {backend}: {[device.name for device in devices]}", flush=True)
            return
    print("FACE RENDER using CPU", flush=True)


def ts(seconds):
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def subtitles(alignment):
    words = alignment["word_starts"]
    captions = (
        (0, 3, "Hold this lane."),
        (3, 11, "The network is dropping nodes, one by one."),
        (11, 14, "Breathe with me."),
        (14, 19, "There, the link is steady."),
        (19, 25, "Keep your eyes on the far gate."),
        (25, len(words), "When I give the signal, we move together."),
    )
    lines = []
    for i, (a, b, text) in enumerate(captions, 1):
        start = max(0, words[a]["start"] - .025)
        stop = words[b]["start"] - .055 if b < len(words) else alignment["duration_seconds"] - .20
        lines.extend([str(i), f"{ts(start)} --> {ts(stop)}", text, ""])
    path = OUTPUT / "caption.srt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def make_video(alignment):
    captions = subtitles(alignment)
    subprocess.run([
        "ffmpeg", "-v", "warning", "-y", "-framerate", str(FPS), "-start_number", "1",
        "-i", str(OUTPUT / "portrait_%04d.png"), "-i", str(PROJECT / "source/audio/dialogue.wav"),
        "-vf", f"subtitles={captions.name}:force_style='FontName=Noto Sans,Fontsize=15,MarginV=24,Outline=1,Shadow=0,OutlineColour=&H50111920'",
        "-frames:v", str(round(alignment["duration_seconds"] * FPS)), "-c:v", "libx264",
        "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
        "-b:a", "128k", "-movflags", "+faststart", str(PROJECT / "presentation/face_performance.mp4"),
    ], cwd=OUTPUT, check=True)


def main():
    opts = arg_parser()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    alignment = json.loads((PROJECT / "source/audio/dialogue_alignment.json").read_text(encoding="utf-8"))
    if opts.reuse_frames:
        make_video(alignment)
        return
    if not bpy.data.filepath:
        bpy.ops.wm.open_mainfile(filepath=str(PROJECT / "source/Operative.blend"))
    scene = bpy.context.scene
    rig = bpy.data.objects["OperativeRig"]
    action = bpy.data.actions["dialogue"]
    rig.animation_data.action = action
    rig.animation_data.action_slot = next(slot for slot in action.slots if slot.target_id_type == "OBJECT")
    for objects in (bpy.data.cameras, bpy.data.lights):
        for item in list(objects):
            objects.remove(item, do_unlink=True)
    camera = bpy.data.cameras.new("Dialogue portrait")
    camera.lens = 58
    camera.sensor_width = 36
    camera_obj = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(camera_obj)
    scene.camera = camera_obj
    lighting(scene)
    configure_cycles(scene, opts.cpu)
    scene.render.fps = FPS
    scene.render.resolution_x = opts.size
    scene.render.resolution_y = round(opts.size * 9 / 16)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False
    scene.render.use_sequencer = False
    scene.frame_start = opts.first_frame
    scene.frame_end = round(alignment["duration_seconds"] * FPS)
    beats = alignment["performance_beats"]
    if opts.stills:
        samples = [8, 36, 88, 154, 198, 218, 278, 355]
    else:
        samples = range(scene.frame_start, scene.frame_end + 1)
    for frame in samples:
        position_camera(camera_obj, (frame - 1) / FPS, beats)
        if opts.stills:
            scene.frame_set(frame)
            scene.render.filepath = str(OUTPUT / f"still_{frame:04d}.png")
            bpy.ops.render.render(write_still=True)
        else:
            camera_obj.keyframe_insert(data_path="location", frame=frame)
            camera_obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    if not opts.stills:
        scene.render.filepath = str(OUTPUT / "portrait_")
        bpy.ops.render.render(animation=True)
        make_video(alignment)


if __name__ == "__main__":
    main()
