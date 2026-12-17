"""Render inspection stills and frame sequences of the Operative (Blender Cycles).

The same generated geometry, painted textures and baked rig that the export
driver assembles are used here, so what is rendered is the delivered asset.

usage:
    blender -b --factory-startup -P tools/render_views.py -- [options]

options:
    --views a,b          still views to render (default: the standard set)
    --out DIR            output directory (default: _scratch/render)
    --res WxH            resolution (default 1280x720)
    --samples N          Cycles samples (default 48)
    --device gpu|cpu     default gpu (falls back to cpu when no device is found)
    --lod N              0..2 (default 0)
    --clip ID            pose the character from a registered clip
    --frame F            frame inside the clip (default 0)
    --time T             time in seconds inside the clip (overrides --frame)
    --team A|B           accent colour variant (default A)
    --seq NAME           render a frame sequence of --clip instead of stills
    --frames A-B         frame range for --seq (default: the whole clip)
    --step N             frame step for --seq (default 1)
    --turntable N        render N frames of a 360 degree turntable
    --view NAME          camera view used for --seq / --turntable
    --view-transform X   Standard (default) or AgX
    --dist-scale F       multiply the camera distance of the view (default 1.0)
    --shading MODE       full (default), clay (grey, no textures: shows geometry and normals),
                         clayn (clay + normal map), clayr (clay + roughness/metalness),
                         albedo (raw base colour as emission), basecolor (base colour x AO as emission)
    --list               print the view names and exit

Views: the camera azimuth is measured from the character's front (the
character faces -Y, its left is +X), elevation is positive above the horizon.
"""
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GEN = os.path.join(ROOT, "source", "generators")
sys.path.insert(0, GEN)
sys.path.insert(0, HERE)

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import armature_util  # noqa: E402
import bake  # noqa: E402
import character  # noqa: E402
import clipdef  # noqa: E402
import export_and_bake as EB  # noqa: E402
import rig  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TEAM_ACCENT = {"A": (0.05, 0.85, 1.0, 1.0), "B": (1.0, 0.58, 0.05, 1.0)}

# name: (target xyz, distance, azimuth deg, elevation deg, lens mm)
VIEWS = {
    "front":     ((0.0, 0.0, 0.92), 6.2, 0.0, 4.0, 50.0),
    "q34":       ((0.0, 0.0, 0.92), 6.2, 35.0, 8.0, 50.0),
    "side":      ((0.0, 0.0, 0.92), 6.2, 90.0, 4.0, 50.0),
    "back":      ((0.0, 0.0, 0.92), 6.2, 180.0, 4.0, 50.0),
    "back34":    ((0.0, 0.0, 0.92), 6.2, 145.0, 8.0, 50.0),
    "top":       ((0.0, 0.0, 0.90), 7.5, 0.0, 55.0, 50.0),
    "bust":      ((0.0, 0.0, 1.48), 1.9, 20.0, 4.0, 70.0),
    "head":      ((0.0, -0.02, 1.675), 0.95, 0.0, 2.0, 85.0),
    "head34":    ((0.0, -0.02, 1.675), 0.95, 32.0, 4.0, 85.0),
    "head_side": ((0.0, -0.02, 1.675), 0.95, 90.0, 2.0, 85.0),
    "head_back": ((0.0, 0.0, 1.68), 0.95, 180.0, 6.0, 85.0),
    "eye":       ((0.0, -0.07, 1.685), 0.42, 12.0, 2.0, 85.0),
    "mouth":     ((0.0, -0.08, 1.62), 0.42, 15.0, 0.0, 85.0),
    "hand_l":    ((0.56, 0.0, 1.01), 0.75, 55.0, 18.0, 85.0),
    "hand_r":    ((-0.56, 0.0, 1.01), 0.75, -55.0, 18.0, 85.0),
    "arm_r":     ((-0.36, 0.0, 1.24), 1.5, -40.0, 8.0, 85.0),
    "legs":      ((0.0, 0.0, 0.48), 2.6, 25.0, 8.0, 60.0),
}
DEFAULT_VIEWS = ["front", "q34", "side", "back", "top", "bust", "head", "head34", "head_side",
                 "hand_l", "hand_r", "arm_r"]


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


def log(*a):
    print("[render]", *a)
    sys.stdout.flush()


# ---------------------------------------------------------------------------
# scene
# ---------------------------------------------------------------------------
def setup_scene(samples, res, device, view_transform):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    sc.render.fps = 30
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 2
    sc.cycles.transmission_bounces = 2
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = view_transform
    sc.render.threads_mode = "AUTO"
    used = "CPU"
    if device == "gpu":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = kind
                prefs.get_devices()
                devs = [d for d in prefs.devices if d.type == kind]
                if devs:
                    for d in prefs.devices:
                        d.use = d.type == kind
                    sc.cycles.device = "GPU"
                    used = kind
                    break
            except Exception as exc:                     # pragma: no cover
                log("device", kind, "unavailable:", exc)
    log("cycles device:", used)
    return sc


def setup_studio(sc, collection):
    world = bpy.data.worlds.new("Studio")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.34, 0.36, 0.40, 1.0)
    bg.inputs["Strength"].default_value = 0.40
    sc.world = world

    def area(name, loc, target, power, size, color=(1.0, 1.0, 1.0)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = power
        ld.size = size
        ld.color = color
        ob = bpy.data.objects.new(name, ld)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        collection.objects.link(ob)
        return ob

    area("Key", (2.2, -3.2, 3.2), (0.0, 0.0, 1.1), 420.0, 2.5, (1.0, 0.97, 0.93))
    area("Fill", (-3.0, -2.2, 1.8), (0.0, 0.0, 1.0), 150.0, 3.5, (0.90, 0.95, 1.0))
    area("Rim", (-1.5, 3.2, 2.8), (0.0, 0.0, 1.3), 330.0, 2.0, (0.85, 0.93, 1.0))

    # floor
    me = bpy.data.meshes.new("Floor")
    s = 12.0
    me.from_pydata([(-s, -s, 0.0), (s, -s, 0.0), (s, s, 0.0), (-s, s, 0.0)], [], [(0, 1, 2, 3)])
    me.update()
    mat = bpy.data.materials.new("FloorMat")
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.20, 0.21, 0.23, 1.0)
    b.inputs["Roughness"].default_value = 0.65
    me.materials.append(mat)
    floor = bpy.data.objects.new("Floor", me)
    collection.objects.link(floor)

    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    collection.objects.link(cam)
    sc.camera = cam
    return cam


def aim_camera(cam, view, az_offset=0.0, target_override=None, dist_scale=1.0):
    target, dist, az, el, lens = VIEWS[view]
    az = math.radians(az + az_offset)
    el = math.radians(el)
    t = Vector(target_override if target_override is not None else target)
    off = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * (dist * dist_scale)
    cam.location = t + off
    cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.clip_start = 0.05
    cam.data.clip_end = 100.0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    if "--list" in ARGS:
        for k, v in VIEWS.items():
            print("%-10s target %s dist %.2f az %.0f el %.0f lens %.0f" % (k, v[0], v[1], v[2], v[3], v[4]))
        return 0
    t0 = time.time()
    out = arg("--out", os.path.join(ROOT, "_scratch", "render"))
    os.makedirs(out, exist_ok=True)
    res = tuple(int(c) for c in arg("--res", "1280x720").lower().split("x"))
    samples = int(arg("--samples", "48"))
    device = arg("--device", "gpu")
    lod = int(arg("--lod", "0"))
    team = arg("--team", "A").upper()
    clip_id = arg("--clip")
    seq = arg("--seq")
    turntable = int(arg("--turntable", "0"))
    views = arg("--views")
    views = views.split(",") if views else list(DEFAULT_VIEWS)
    view_transform = arg("--view-transform", "Standard")
    dist_scale = float(arg("--dist-scale", "1.0"))

    sc = setup_scene(samples, res, device, view_transform)
    col = bpy.data.collections.new("Operative")
    sc.collection.children.link(col)

    materials = {name: EB.make_material(name) for name in EB.MAT_ORDER}
    for m in materials.values():
        m.node_tree.nodes["AccentColor"].outputs[0].default_value = TEAM_ACCENT.get(team, TEAM_ACCENT["A"])

    shading = arg("--shading", "full")
    if shading in ("clay", "clayn", "clayr", "albedo", "basecolor"):
        for m in materials.values():
            nt = m.node_tree
            b = nt.nodes["Principled BSDF"]
            if shading in ("clay", "clayn", "clayr"):
                drop = ["Base Color", "Emission Color"]
                if shading != "clayn":
                    drop.append("Normal")
                if shading != "clayr":
                    drop += ["Roughness", "Metallic"]
                for nm in drop:
                    for l in list(b.inputs[nm].links):
                        nt.links.remove(l)
                b.inputs["Base Color"].default_value = (0.55, 0.55, 0.55, 1.0)
                if shading != "clayr":
                    b.inputs["Roughness"].default_value = 0.55
                    b.inputs["Metallic"].default_value = 0.0
                b.inputs["Emission Strength"].default_value = 0.0
                continue
            if shading == "basecolor":
                src = b.inputs["Base Color"].links[0].from_socket
            else:
                src = next(n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and "_BC" in n.image.name).outputs["Color"]
            em = nt.nodes.new("ShaderNodeEmission")
            nt.links.new(src, em.inputs["Color"])
            nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
        log("shading", shading)

    detail = (1.0, 0.5, 0.25)[max(0, min(2, lod))]
    geo = character.build(detail)
    meshes = []
    ob, rep = EB.build_mesh(geo, "LOD%d_Operative" % lod, EB.CHAR_GROUPS, col, materials)
    meshes.append(ob)
    if lod == 0:
        for group in EB.PROPS:
            pob, _ = EB.build_mesh(geo, group, (group,), col, materials)
            meshes.append(pob)
    log("LOD%d %d tris" % (lod, rep["triangles"]))

    clip = None
    info = None
    if clip_id:
        clipdef.load_all()
        clip = clipdef.CLIPS.get(clip_id)
        if clip is None:
            log("unknown clip", clip_id)
            return 2
        rig_ob = rig.build_rig("OperativeRig", shapes=True)
        exp_ob = armature_util.build_armature("Operative")
        for m in meshes:
            armature_util.bind(m, rig_ob)
        baker = bake.Baker(rig_ob, exp_ob)
        info = baker.bake_clip(clip)
        bake.assign_action(rig_ob, bpy.data.actions[info["action"]])
        for o in bpy.data.objects:                      # rig widget shapes never render
            if o.type == "MESH" and o.name.startswith("WGT_"):
                o.hide_render = True
        log("clip %s frames %d..%d" % (clip_id, info["frames"][0], info["frames"][-1]))

    cam = setup_studio(sc, col)

    def render(path):
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)

    if seq or turntable:
        view = arg("--view", "q34")
        if turntable:
            frames = list(range(turntable))
            for f in frames:
                aim_camera(cam, view, az_offset=360.0 * f / float(turntable))
                if clip is not None:
                    sc.frame_set(info["frames"][0])
                render(os.path.join(out, "%s_%04d.png" % (seq or "turntable", f)))
                log("frame", f, "/", turntable, "%.1fs" % (time.time() - t0))
        else:
            a, b = 0, len(info["frames"]) - 1
            fr = arg("--frames")
            if fr:
                a, b = (int(c) for c in fr.split("-"))
            step = int(arg("--step", "1"))
            for f in range(a, b + 1, step):
                sc.frame_set(info["frames"][0] + f)
                aim_camera(cam, view)
                render(os.path.join(out, "%s_%04d.png" % (seq, f)))
                log("frame", f, "%.1fs" % (time.time() - t0))
        return 0

    frame = int(arg("--frame", "0"))
    if arg("--time") is not None:
        frame = int(round(float(arg("--time")) * 30.0))
    for v in views:
        if v not in VIEWS:
            log("unknown view", v)
            continue
        if clip is not None:
            sc.frame_set(info["frames"][0] + max(0, min(frame, len(info["frames"]) - 1)))
        aim_camera(cam, v, dist_scale=dist_scale)
        render(os.path.join(out, "%s.png" % v))
        log("view", v, "%.1fs" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
