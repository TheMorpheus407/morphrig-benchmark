"""Render the frame sequences behind presentation/*.mp4 in one Blender session.

The scene (LOD0 mesh, props, control rig, studio) is built once; every clip is
baked from the same generators the export driver uses and rendered with Cycles.
tools/make_videos.py turns the frames into the three MP4 files.

usage:
    blender -b --factory-startup -P tools/render_showcase.py -- [options]

options:
    --out DIR          output directory (default _scratch/video)
    --only a,b         subset of turntable,motion,face,grid (default all four)
    --res WxH          motion / face resolution (default 1280x720)
    --tt-res WxH       turntable resolution (default 1920x1080)
    --grid-res WxH     grid cell resolution (default 480x270)
    --samples N        samples for motion / face / turntable (default 32)
    --grid-samples N   samples for the grid cells (default 16)
    --turntable N      turntable frames (default 180)
    --motion-frames N  frames rendered per clip in the motion montage (default 45)
    --grid-frames N    frames rendered per clip in the grid (default 36)
    --clips a,b        override the motion montage clip list
    --device gpu|cpu   default gpu

Each part writes a sidecar <part>.json (clip id -> rendered frame count and
metadata) and skips clips whose frames already exist, so an interrupted run
can simply be started again.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "source", "generators"))
sys.path.insert(0, HERE)

import bpy  # noqa: E402

import armature_util  # noqa: E402
import bake  # noqa: E402
import character  # noqa: E402
import clipdef  # noqa: E402
import export_and_bake as EB  # noqa: E402
import render_views as RV  # noqa: E402
import rig  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

# the motion montage: one representative clip per behaviour family
MOTION_CLIPS = [
    "idle_relaxed", "idle_combat", "idle_wounded",
    "walk_f", "walk_l", "walk_b", "walk_r", "walk_fl", "walk_br",
    "run_f", "run_fl", "run_b", "sprint_f",
    "start_f", "stop_f", "turn_l90", "pivot_l180",
    "jump_start", "jump_air", "jump_land", "fall", "land_heavy",
    "dash_f", "dash_b", "blink_out", "blink_in",
    "melee_1", "melee_2", "melee_3", "ranged_fire", "ranged_burst", "reload",
    "cast_directional", "cast_ground", "cast_self",
    "channel_loop", "channel_interrupt", "charge_release", "charge_cancel",
    "deploy", "uplink_loop", "uplink_cancel",
    "hit_f", "hit_b", "stun_loop", "knockback", "knockup_air",
    "knockdown_front", "knockdown_back", "getup_front", "getup_back",
    "sleep_loop", "death_front", "death_back", "respawn",
    "greet", "victory", "defeat", "aim_level_center",
]


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


def log(*a):
    print("[showcase]", *a)
    sys.stdout.flush()


def main():
    t0 = time.time()
    out = arg("--out", os.path.join(ROOT, "_scratch", "video"))
    os.makedirs(out, exist_ok=True)
    only = (arg("--only") or "turntable,motion,face,grid").split(",")
    res = tuple(int(c) for c in arg("--res", "1280x720").lower().split("x"))
    tt_res = tuple(int(c) for c in arg("--tt-res", "1920x1080").lower().split("x"))
    grid_res = tuple(int(c) for c in arg("--grid-res", "480x270").lower().split("x"))
    samples = int(arg("--samples", "32"))
    grid_samples = int(arg("--grid-samples", "16"))
    tt_frames = int(arg("--turntable", "180"))
    motion_frames = int(arg("--motion-frames", "45"))
    grid_frames = int(arg("--grid-frames", "36"))
    device = arg("--device", "gpu")
    motion_list = arg("--clips")
    motion_list = motion_list.split(",") if motion_list else list(MOTION_CLIPS)

    with open(os.path.join(ROOT, "docs", "animation_manifest.json")) as fh:
        manifest = {c["id"]: c for c in json.load(fh)["clips"]}

    sc = RV.setup_scene(samples, res, device, "Standard")
    col = bpy.data.collections.new("Operative")
    sc.collection.children.link(col)
    materials = {name: EB.make_material(name) for name in EB.MAT_ORDER}
    geo = character.build(1.0)
    meshes = []
    ob, rep = EB.build_mesh(geo, "LOD0_Operative", EB.CHAR_GROUPS, col, materials)
    meshes.append(ob)
    for group in EB.PROPS:
        pob, _ = EB.build_mesh(geo, group, (group,), col, materials)
        meshes.append(pob)
    log("LOD0 %d tris" % rep["triangles"])
    rig_ob = rig.build_rig("OperativeRig", shapes=True)
    exp_ob = armature_util.build_armature("Operative")
    for m in meshes:
        armature_util.bind(m, rig_ob)
    baker = bake.Baker(rig_ob, exp_ob)
    cam = RV.setup_studio(sc, col)
    for o in bpy.data.objects:                       # rig widget shapes never render
        if o.type == "MESH" and o.name.startswith("WGT_"):
            o.hide_render = True
    clipdef.load_all()
    RV.VIEWS["face"] = ((0.0, -0.02, 1.60), 2.1, 14.0, 2.0, 85.0)

    def set_res(r, s):
        sc.render.resolution_x, sc.render.resolution_y = r
        sc.cycles.samples = s

    def render(path):
        sc.render.filepath = path
        for attempt in range(30):
            try:
                bpy.ops.render.render(write_still=True)
                return
            except RuntimeError as exc:
                # Cycles reports a transient device allocation failure (for example
                # while another process briefly owns the GPU) as a RuntimeError
                log("render failed: %s -- retry %d in 30 s"
                    % (str(exc).splitlines()[0][:100], attempt + 1))
                time.sleep(30)
        raise RuntimeError("render kept failing for " + path)

    def sidecar(name):
        p = os.path.join(out, name + ".json")
        if os.path.exists(p):
            with open(p) as fh:
                return json.load(fh)
        return {}

    def save_sidecar(name, data):
        with open(os.path.join(out, name + ".json"), "w") as fh:
            json.dump(data, fh, indent=1)

    def frame_path(part, cid, i):
        return os.path.join(out, "%s_%s_%04d.png" % (part, cid, i))

    def render_clip(part, cid, view, nmax, even):
        data = sidecar(part)
        clip = clipdef.CLIPS[cid]
        info = baker.bake_clip(clip)
        n = len(info["frames"])
        if even and n > nmax:
            idx = [int(round(i * (n - 1) / float(nmax - 1))) for i in range(nmax)]
        else:
            idx = list(range(min(n, nmax)))
        prev = data.get(cid)
        if prev and prev.get("rendered") == len(idx) and \
                all(os.path.exists(frame_path(part, cid, i)) for i in range(len(idx))):
            return False
        bake.assign_action(rig_ob, bpy.data.actions[info["action"]])
        t1 = time.time()
        for i, f in enumerate(idx):
            sc.frame_set(info["frames"][0] + f)
            RV.aim_camera(cam, view)
            render(frame_path(part, cid, i))
        man = manifest.get(cid, {})
        data[cid] = dict(id=cid, form=clip.form, loop=bool(clip.loop), root_motion=clip.root_motion,
                         source_frames=n, rendered=len(idx), sampled=bool(even and n > nmax),
                         duration_s=man.get("duration_s", round((n - 1) / 30.0, 4)),
                         layer=man.get("layer"), nominal_speed_cm_s=man.get("nominal_speed_cm_s"),
                         events=[e["name"] for e in man.get("events", [])][:6],
                         view=view)
        save_sidecar(part, data)
        log("%-7s %-18s %3d/%3d frames  %.1fs  (%.2fs/frame, total %.0fs)"
            % (part, cid, len(idx), n, time.time() - t1, (time.time() - t1) / max(1, len(idx)), time.time() - t0))
        return True

    if "turntable" in only:
        set_res(tt_res, samples)
        bake.assign_action(rig_ob, None)
        rig.reset_pose(rig_ob)
        data = sidecar("turntable")
        n = tt_frames
        done = data.get("frames") == n and all(
            os.path.exists(os.path.join(out, "turntable_%04d.png" % f)) for f in range(n))
        if not done:
            t1 = time.time()
            for f in range(n):
                RV.aim_camera(cam, "front", az_offset=360.0 * f / float(n))
                render(os.path.join(out, "turntable_%04d.png" % f))
                if f % 15 == 0:
                    log("turntable frame %d/%d  %.1fs" % (f, n, time.time() - t1))
            data.update(frames=n, res=list(tt_res), samples=samples, view="front", pose="rest")
            save_sidecar("turntable", data)
            log("turntable done %d frames %.1fs" % (n, time.time() - t1))

    if "motion" in only:
        set_res(res, samples)
        for cid in motion_list:
            render_clip("motion", cid, "q34", motion_frames, even=False)

    if "face" in only:
        set_res(res, samples)
        render_clip("face", "dialogue", "face", 10 ** 6, even=False)

    if "grid" in only:
        set_res(grid_res, grid_samples)
        for row in EB.required_clips():
            render_clip("grid", row["id"], "q34", grid_frames, even=True)

    log("done in %.1fs" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
