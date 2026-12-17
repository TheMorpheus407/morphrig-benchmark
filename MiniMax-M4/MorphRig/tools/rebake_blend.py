"""Rebake edited control-rig actions from source/Operative.blend to the export skeleton.

usage:
    blender -b source/Operative.blend -P tools/rebake_blend.py -- [--clips a,b] [--no-fbx] [--save]

Use this after changing keys directly in the .blend (control bones, custom
properties, the MorphRig sidebar panel).  tools/export_and_bake.py rebuilds the
whole asset from the generators and overwrites the .blend; this tool keeps the
.blend as the source and only refreshes what the export needs:

  * <id>__export                baked deform-bone keys on the "Operative" armature
  * export/animations/<id>.fbx  one AnimStack per clip, named by the clip id
  * docs/animation_manifest.json and export/animation_manifest.json
                                frame range / duration / root travel of every clip

Every rig action that has a matching <id>__export action is rebaked, which
includes the 31 face channel sweeps and additive_base.  Event markers and the
root-motion flag are not stored in the .blend actions, so the manifest keeps the
values of the last full export; the tool prints every clip whose frame range
changed and every clip whose keys differ from the previous export.  The rig must
be live (constraints and drivers enabled).

Each clip is evaluated from a reset pose, and face channel sweeps are written with
the face bones only, so a rebake of an unedited .blend reproduces the previous
export key for key.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GEN = os.path.join(ROOT, "source", "generators")
sys.path.insert(0, GEN)
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import bake  # noqa: E402
import export_and_bake as EB  # noqa: E402
import rig  # noqa: E402
import skeleton_def as S  # noqa: E402
from mathutil import mat_to_quat  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


def log(*a):
    print("[rebake]", *a)
    sys.stdout.flush()


def _fcurves(act):
    """All F-curves of an action (layered actions in Blender 4.4+ / 5.x have no Action.fcurves)."""
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    out = []
    for layer in act.layers:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out.extend(bag.fcurves)
    return out


def _keys(act):
    out = {}
    for fc in _fcurves(act):
        out[(fc.data_path, fc.array_index)] = np.array([kp.co[1] for kp in fc.keyframe_points], dtype=float)
    return out


def _controls_only(act, exported):
    """Copy of a rig action without deform-bone keys.

    Deform bones that follow their parent with a partial influence must start
    from their rest value, otherwise the live rig drifts away from the bake.
    """
    tmp = act.copy()
    tmp.name = act.name + "__controls"
    for layer in tmp.layers:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                for fc in list(bag.fcurves):
                    if fc.data_path.startswith('pose.bones["') and \
                            fc.data_path.split('"')[1] in exported and \
                            not fc.data_path.endswith('"]'):
                        bag.fcurves.remove(fc)
    return tmp


def _rest(data_path, index):
    """Rest value of a pose channel: identity quaternion, zero for everything else."""
    if data_path.endswith("rotation_quaternion"):
        return (1.0, 0.0, 0.0, 0.0)[index]
    return 0.0


def _delta(old, new):
    """Largest key difference between two actions and the channel it happens on.

    A channel that only one of the two actions keys is compared with its rest value, so an
    unkeyed channel that sits at rest in both is not reported as a difference.  Quaternions
    are compared up to sign (q and -q are the same rotation).
    """
    worst, where = 0.0, None
    for key in set(old) | set(new):
        a = old.get(key)
        b = new.get(key)
        path, index = key
        if a is None or b is None:
            d = float(np.abs((a if b is None else b) - _rest(path, index)).max(initial=0.0))
        elif len(a) != len(b):
            d = float("inf")
        elif path.endswith("rotation_quaternion"):
            d = float(np.minimum(np.abs(a - b), np.abs(a + b)).max(initial=0.0))
        else:
            d = float(np.abs(a - b).max(initial=0.0))
        if d > worst:
            worst, where = d, key
    return worst, where


def main():
    sc = bpy.context.scene
    rig_ob = bpy.data.objects.get("OperativeRig")
    exp_ob = bpy.data.objects.get("Operative")
    lod2 = bpy.data.objects.get("LOD2_Operative")
    if rig_ob is None or exp_ob is None:
        log("OperativeRig / Operative armature not found - open source/Operative.blend")
        return 2
    only = arg("--clips")
    only = set(only.split(",")) if only else None
    do_fbx = "--no-fbx" not in ARGS

    B = rig_ob.data.bones
    names = [n for n in rig.EXPORTED if n in B]
    parent = {n: (B[n].parent.name if B[n].parent else None) for n in names}
    rest = {n: np.array(B[n].matrix_local) for n in names}
    pre = {}
    for n in names:
        p = parent[n]
        pre[n] = np.linalg.inv(rest[n]) @ (rest[p] if p else np.eye(4))
    baker = bake.Baker(rig_ob, exp_ob)

    ids = sorted(a.name for a in bpy.data.actions
                 if not a.name.endswith("__export") and bpy.data.actions.get(a.name + "__export"))
    if only:
        ids = [i for i in ids if i in only]
    log("rebaking %d actions" % len(ids))

    manifest_paths = [os.path.join(ROOT, "docs", "animation_manifest.json"),
                      os.path.join(ROOT, "export", "animation_manifest.json")]
    doc = None
    if os.path.exists(manifest_paths[0]):
        with open(manifest_paths[0]) as fh:
            doc = json.load(fh)
    by_id = {c["id"]: c for c in doc["clips"]} if doc else {}
    changed = []
    differing = []

    for cid in ids:
        act = bpy.data.actions[cid]
        frames = list(range(int(round(act.frame_start)), int(round(act.frame_end)) + 1))
        ctrl_act = _controls_only(act, set(names))
        bake.assign_action(rig_ob, ctrl_act)        # the rig is live: controls drive the deform bones
        # Channels the action does not key keep whatever the previous clip left on the pose
        # bones (custom properties included), so every clip starts from the rest pose.
        rig.reset_pose(rig_ob)
        n = len(frames)
        baked = {nm: (np.zeros((n, 3)), np.zeros((n, 4))) for nm in names}
        for i, f in enumerate(frames):
            sc.frame_set(f)
            ev = rig_ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
            M = {nm: np.array(ev.pose.bones[nm].matrix) for nm in names}
            inv = {}
            for nm in names:
                par = parent[nm]
                if par is None:
                    Bm = pre[nm] @ M[nm]
                else:
                    if par not in inv:
                        inv[par] = np.linalg.inv(M[par])
                    Bm = pre[nm] @ inv[par] @ M[nm]
                q = mat_to_quat(Bm[:3, :3])
                if i > 0 and float(np.dot(q, baked[nm][1][i - 1])) < 0.0:
                    q = -q
                baked[nm][0][i] = Bm[:3, 3]
                baked[nm][1][i] = q
        bpy.data.actions.remove(ctrl_act)
        old = bpy.data.actions.get(cid + "__export")
        old_keys = _keys(old) if old is not None else {}
        if old is not None:
            bpy.data.actions.remove(old)
        exp = bpy.data.actions.new(cid + "__export")
        exp.use_fake_user = True
        exp.use_frame_range = True
        exp.frame_start, exp.frame_end = float(frames[0]), float(frames[-1])
        bake.assign_action(exp_ob, exp)
        # face channel sweeps carry the face bones only, exactly like the full export
        only_bones = set(S.FACE_BONES) if cid.startswith("face_") else None
        n_fc = baker._write(exp, exp_ob, frames, baked, None, None, only_bones)
        delta, where = _delta(old_keys, _keys(exp))
        if delta > 1e-4:
            differing.append(cid)
        root = baked["root"][0]
        travel = float(np.linalg.norm(root[-1] - root[0]))
        log("%-22s %3d frames  %4d fcurves  max key delta %.6f  root travel %.3f m"
            % (cid, n, n_fc, delta, travel))
        if delta > 1e-4:
            log("  largest difference on", where)
        c = by_id.get(cid)
        if c is not None:
            if (c["frame_start"], c["frame_end"]) != (frames[0], frames[-1]):
                changed.append(cid)
            c["frame_start"], c["frame_end"], c["frame_count"] = frames[0], frames[-1], n
            c["duration_s"] = round((frames[-1] - frames[0]) / float(EB.FPS), 4)
            c["root_distance_m"] = round(travel, 4)
        if do_fbx:
            os.makedirs(os.path.join(ROOT, "export", "animations"), exist_ok=True)
            path = os.path.join(ROOT, "export", "animations", cid + ".fbx")
            size = EB.export_take(path, exp_ob, cid, exp, frames[0], lod2)
            log("  wrote %s (%d bytes)" % (os.path.relpath(path, ROOT), size))

    bake.assign_action(rig_ob, None)
    bake.assign_action(exp_ob, None)
    for ob in bpy.data.objects:
        mod = ob.modifiers.get("Armature") if ob.type == "MESH" else None
        if mod is not None:
            mod.object = rig_ob
    if doc is not None:
        for path in manifest_paths:
            with open(path, "w") as fh:
                json.dump(doc, fh, indent=1)
        log("manifest updated; clips whose frame range changed:", changed or "none")
    log("clips whose keys differ from the previous export:", differing or "none")
    if "--save" in ARGS:
        bpy.ops.wm.save_mainfile()
        log("saved", bpy.data.filepath)
    return 0


if __name__ == "__main__":
    sys.exit(main())
