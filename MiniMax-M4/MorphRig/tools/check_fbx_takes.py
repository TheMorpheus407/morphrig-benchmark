"""Verify the exported FBX takes against the authored animation (run inside Blender).

usage:
    blender -b --factory-startup -P tools/check_fbx_takes.py -- [--json out.json] [take ids...]

Every export/animations/<id>.fbx is re-imported (animation offset 0, the importer's default
of 1.0 would shift every key by a frame) and evaluated frame by frame.  The armature-space
matrix of each exported bone is compared with the analytic solver (pose.solve) for the same
frame.  This is the end-to-end check that the shipped takes are the authored animation: it
sees everything that happens between the solver and the file - control keys, rig evaluation,
baked keys, channels a take does not key, and exporter state left over from the previous
take.

The control rig reproduces the solver to within 0.6 mm and 2.6 deg (the partial-influence
follow bones use a slerp where the solver uses a power map), so the limits are 1.0 mm and
3.0 deg.  Exit code 1 if a take fails or a file is missing.
"""
import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GEN = os.path.join(ROOT, "source", "generators")
sys.path.insert(0, GEN)

import clipdef  # noqa: E402
import pose as PS  # noqa: E402
import skeleton_def as S  # noqa: E402

FPS = 30
FACE_SWEEP_FRAMES = 30
MAX_POS_MM = 1.0
MAX_ROT_DEG = 3.0
ANIM_DIR = os.path.join(ROOT, "export", "animations")

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_JSON = ARGS[ARGS.index("--json") + 1] if "--json" in ARGS else None
ONLY = [a for a in ARGS if not a.startswith("--") and a != OUT_JSON]

clipdef.load_all()
CHANNEL_RANGE = {ch: (lo, hi) for ch, lo, hi, _ in S.FACE_CHANNELS}


def take_poses(cid):
    """(frames, poses) the take was baked from, or None for an unknown id."""
    clip = clipdef.CLIPS.get(cid)
    if clip is not None:
        frames = [0] if clip.form == "pose" else list(range(clip.frames + 1))
        return frames, [clip.at(f / float(FPS)) for f in frames]
    if cid.startswith("face_") and cid[5:] in CHANNEL_RANGE:
        lo, hi = CHANNEL_RANGE[cid[5:]]
        frames = list(range(FACE_SWEEP_FRAMES + 1))
        poses = []
        for f in frames:
            p = PS.Pose()
            p.face[cid[5:]] = lo + (hi - lo) * (f / float(FACE_SWEEP_FRAMES))
            poses.append(p)
        return frames, poses
    if cid == "additive_base" and "idle_combat" in clipdef.CLIPS:
        return [0], [clipdef.CLIPS["idle_combat"].at(0.0)]
    return None


def rot_deg(A, B):
    c = (np.trace(A[:3, :3].T @ B[:3, :3]) - 1.0) / 2.0
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def check_take(cid):
    path = os.path.join(ANIM_DIR, cid + ".fbx")
    if not os.path.exists(path):
        return dict(status="MISSING", issues=["no export file"])
    spec = take_poses(cid)
    if spec is None:
        return dict(status="UNKNOWN", issues=["no authored source for this take"])
    frames, poses = spec
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = FPS
    bpy.ops.import_scene.fbx(filepath=path, anim_offset=0.0)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if len(arms) != 1:
        return dict(status="FAIL", issues=["%d armatures in the file" % len(arms)])
    arm = arms[0]
    for o in list(bpy.data.objects):               # the bone matrices do not need the skinned mesh
        if o.type == "MESH":
            bpy.data.objects.remove(o)
    names = [b.name for b in arm.data.bones]
    missing = [nm for nm in PS.BONE_NAMES if nm not in names]
    extra = [nm for nm in names if nm not in PS.BONE_SET]
    if missing or extra:
        return dict(status="FAIL", issues=["bone set differs: missing %s extra %s" % (missing[:6], extra[:6])])
    worst_pos, worst_rot, worst_bone, worst_frame = 0.0, 0.0, "", 0
    for f, p in zip(frames, poses):
        bpy.context.scene.frame_set(f)
        sol = PS.solve(p)
        ev = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for nm in names:
            M = np.array(ev.pose.bones[nm].matrix)
            pe = float(np.linalg.norm(M[:3, 3] - sol.W[nm][:3, 3])) * 1000.0
            if pe > worst_pos:
                worst_pos, worst_bone, worst_frame = pe, nm, f
            worst_rot = max(worst_rot, rot_deg(M, sol.W[nm]))
    status = "PASS" if (worst_pos <= MAX_POS_MM and worst_rot <= MAX_ROT_DEG) else "FAIL"
    return dict(status=status, frames=len(frames), bones=len(names),
                max_pos_mm=round(worst_pos, 4), max_rot_deg=round(worst_rot, 4),
                bone=worst_bone, frame=worst_frame)


def main():
    ids = ONLY or sorted(f[:-4] for f in os.listdir(ANIM_DIR) if f.endswith(".fbx"))
    report = {"takes": {}, "limits": {"max_pos_mm": MAX_POS_MM, "max_rot_deg": MAX_ROT_DEG}}
    n_ok = n_bad = 0
    for cid in ids:
        res = check_take(cid)
        report["takes"][cid] = res
        ok = res["status"] == "PASS"
        n_ok += ok
        n_bad += not ok
        if ok:
            print("[fbx] PASS %-22s frames %3d  max pos %6.3f mm (%s f%d)  max rot %5.2f deg"
                  % (cid, res["frames"], res["max_pos_mm"], res["bone"], res["frame"], res["max_rot_deg"]))
        else:
            print("[fbx] %-4s %-22s %s" % (res["status"], cid, res.get("issues") or
                  "frames %d max pos %.3f mm (%s f%d) max rot %.2f deg" % (
                      res["frames"], res["max_pos_mm"], res["bone"], res["frame"], res["max_rot_deg"])))
        sys.stdout.flush()
    report["summary"] = {"takes": len(ids), "pass": n_ok, "fail": n_bad}
    print("[fbx] takes %d  pass %d  fail %d" % (len(ids), n_ok, n_bad))
    if OUT_JSON:
        with open(OUT_JSON, "w") as fh:
            json.dump(report, fh, indent=1)
        print("[fbx] wrote", OUT_JSON)
    return 1 if n_bad else 0


if __name__ == "__main__":
    sys.exit(main())
