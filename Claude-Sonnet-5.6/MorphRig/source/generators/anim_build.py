"""Turn clip descriptions into editable control actions plus baked deform actions.

For every clip:  <id>       keys on the control rig (edit these)
                 BAKE_<id>  plain bone transforms on Operative_Deform (exported)
The clip table (events, contacts, layers, facial curves) is stored in the text block morphrig_clips.json."""
import json
import math
import time
import zlib
import random

import bpy
from mathutils import Vector, Matrix, Quaternion

import anim_core
import anim_clearance
import anim_secondary
import anim_util
import mg_morphs
import mg_rig
from mg_params import FPS


class Context:
    def __init__(self, rig, deform):
        self.rig = rig
        self.deform = deform
        self.posing = anim_core.Posing(rig)
        self.meshes = []

    def probe(self, pose):
        """Evaluate a single pose and return armature-space matrices of the control rig's bones."""
        act, slot = anim_core.write_action(self.posing, self.rig, "__probe", [(0, pose, None)])
        anim_core.assign(self.rig, act, slot)
        bpy.context.scene.frame_set(0)
        bpy.context.view_layer.update()
        ev = self.rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        out = {pb.name: pb.matrix.copy() for pb in ev.pose.bones}
        self.rig.animation_data.action = None
        bpy.data.actions.remove(act)
        anim_core.reset_rig(self.rig)
        return out


def with_knees(ctx, pose):
    """Make every IK foot's knee direction explicit so that it interpolates continuously."""
    pose = anim_core.merge(pose, {})
    M = ctx.posing.torso(pose, {})
    for side in ("l", "r"):
        spec = pose.get("foot_" + side)
        if spec is not None and spec.get("knee") is None:
            yaw = spec.get("yaw", (1 if side == "l" else -1) * 6.0)
            spec["knee"] = tuple(ctx.posing.default_knee(M, side, yaw))
    return pose


def add_blinks(clip):
    """Deterministic, sparse blinks on the CTRL_face controls for clips that do not author their own."""
    if not clip.blinks or clip.form in ("pose",) or clip.frames < 12:
        return []
    rng = random.Random(zlib.crc32(clip.id.encode()))
    out = []
    f = rng.randint(10, 40)
    step = (70, 120)
    if clip.form == "loop" and clip.frames < 45:
        return []
    while f < clip.frames - 6:
        out.append(f)
        f += rng.randint(*step)
    return out


def apply_blinks(cb, frames):
    if not frames:
        return
    for name in ("blink_L", "blink_R"):
        path = 'pose.bones["CTRL_face"]["%s"]' % name
        old = cb.fcurves.find(path)
        base = []
        if old:
            base = [(k.co.x, k.co.y) for k in old.keyframe_points]
            existing = max(v for _, v in base)
            if existing > 0.5:
                continue        # the clip already controls the lids
            cb.fcurves.remove(old)

        def base_at(f):
            if not base:
                return 0.0
            prev = base[0]
            for k in base:
                if k[0] >= f:
                    if k[0] == prev[0]:
                        return k[1]
                    t = (f - prev[0]) / (k[0] - prev[0])
                    return prev[1] + (k[1] - prev[1]) * t
                prev = k
            return base[-1][1]

        keys = dict(base) if base else {0: 0.0}
        for f in frames:
            for df, v in ((-3, None), (0, 1.0), (1, 1.0), (4, None)):
                keys[f + df] = base_at(f + df) if v is None else v
        ks = sorted(keys.items())
        anim_core.fill_curve(cb, path, -1, [k for k, _ in ks], [v for _, v in ks], [("LINEAR", None)] * len(ks))


def morph_weights(props):
    """Same combination the shape-key drivers compute."""
    w = {n: props.get(n, 0.0) for n in mg_morphs.MORPHS}
    jaw = props.get("jawOpen", 0.0)
    for table in (mg_morphs.VISEMES, mg_morphs.EXPRESSIONS):
        for name, t in table.items():
            v = props.get(name, 0.0)
            if v:
                for k, x in t.items():
                    if k == "jawOpen":
                        jaw += x * v
                    else:
                        w[k] += x * v
    for s in ("L", "R"):
        p = props.get("eye_pitch_" + s, 0.0)
        w["lidDown_" + s] += max(p, 0.0) * 0.034
        w["lidUp_" + s] += max(-p, 0.0) * 0.040
    out = {k: round(max(0.0, min(1.0, v)), 4) for k, v in w.items()}
    out["jawOpen"] = round(max(0.0, min(1.0, jaw)), 4)
    return out


def head_matrices(ctx, frames):
    sc = bpy.context.scene
    mats = []
    for f in frames:
        sc.frame_set(f)
        ev = ctx.rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mats.append(ev.pose.bones["ORG_head"].matrix.copy())
    return mats


def bake(ctx, clip):
    """Sample the constrained deform armature and write BAKE_<id>; returns facial curves."""
    sc = bpy.context.scene
    deform = ctx.deform
    bones = [b for b in deform.data.bones]
    rest = {b.name: b.matrix_local.copy() for b in bones}
    rel = {b.name: (rest[b.parent.name].inverted() @ rest[b.name]) if b.parent else rest[b.name] for b in bones}
    frames = list(range(clip.frames + 1))
    loc = {b.name: [] for b in bones}
    quat = {b.name: [] for b in bones}
    face = []
    for f in frames:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = deform.evaluated_get(dg)
        pose = {pb.name: pb.matrix.copy() for pb in ev.pose.bones}
        for b in bones:
            if b.parent:
                base = pose[b.parent.name] @ rel[b.name]
            else:
                base = rel[b.name]
            basis = base.inverted() @ pose[b.name]
            l, q, s = basis.decompose()
            if quat[b.name]:
                q.make_compatible(quat[b.name][-1])
            loc[b.name].append(l)
            quat[b.name].append(q)
        fp = ctx.rig.evaluated_get(dg).pose.bones["CTRL_face"]
        props = {k: fp[k] for k in mg_rig.FACE_PROPS + mg_rig.EYE_PROPS if k in fp}
        face.append(morph_weights(props))
    act, slot, cb = anim_core.new_action(deform, "BAKE_" + clip.id)
    for b in bones:
        base = 'pose.bones["%s"]' % b.name
        for i in range(3):
            col = [v[i] for v in loc[b.name]]
            if max(abs(c) for c in col) < 2e-6:
                continue
            anim_core.fill_curve(cb, base + ".location", i, frames, col, [("LINEAR", None)] * len(frames))
        if all(abs(abs(q.w) - 1) < 1e-7 for q in quat[b.name]):
            continue
        for i in range(4):
            anim_core.fill_curve(cb, base + ".rotation_quaternion", i, frames, [q[i] for q in quat[b.name]],
                                 [("LINEAR", None)] * len(frames))
    act.frame_start = 0
    act.frame_end = clip.frames
    act.use_frame_range = True
    act.use_cyclic = clip.form == "loop"
    curves = {}
    for name in mg_morphs.MORPHS + ["jawOpen"]:
        col = [w[name] for w in face]
        if max(col) > 0.001:
            curves[name] = col
    return curves


def collect(ctx, only=None):
    import anim_gait
    import anim_util
    anim_util.set_posing(ctx.posing)
    clips = anim_gait.build()
    for modname in ("anim_moves", "anim_combat", "anim_reactions", "anim_social", "anim_aim"):
        try:
            mod = __import__(modname)
        except ModuleNotFoundError as err:
            if err.name != modname:
                raise
            print("[anim] module not present:", modname)
            continue
        clips += mod.build(ctx)
    if only:
        clips = [c for c in clips if c.id in only]
    ids = [c.id for c in clips]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise RuntimeError("duplicate clips %s" % dupes)
    return clips


def hold_last_frame(channelbag, source):
    """Give a held dead pose exactly the final frame of its death clip, as solved and simulated there."""
    layer = source.layers[0].strips[0].channelbag(source.slots[0])
    end = source.frame_range[1]
    for fc in channelbag.fcurves:
        other = layer.fcurves.find(fc.data_path, index=fc.array_index)
        if other is None:
            continue
        value = other.evaluate(end)
        for point in fc.keyframe_points:
            point.co.y = point.handle_left.y = point.handle_right.y = value
        fc.update()


def build_all(bpy_, rig, deform, meshes, only=None):
    t0 = time.time()
    ctx = Context(rig, deform)
    ctx.meshes = list(meshes.values())
    hidden = [(o, o.hide_viewport) for o in ctx.meshes]
    for o, _ in hidden:
        o.hide_viewport = True
    deform_hidden = deform.hide_get()
    deform.hide_set(False)
    anim_core.reset_rig(rig)
    clips = collect(ctx, only)
    table = []
    rest_head = rig.data.bones["ORG_head"].matrix_local.copy()
    for clip in clips:
        anim_core.reset_rig(rig)
        keys = sorted(clip.keys, key=lambda k: k[0])
        if clip.form == "pose" and len(keys) == 1:
            keys = [keys[0], (1, keys[0][1], keys[0][2])]
            clip.frames = 1
        if keys[0][0] != 0 or keys[-1][0] != clip.frames:
            raise RuntimeError("%s: keys must cover 0..%d, got %d..%d" % (clip.id, clip.frames, keys[0][0],
                                                                         keys[-1][0]))
        if clip.form != "pose" and not clip.decimate and len(keys) > 1:
            # sample the key poses every frame (hand targets interpolate in their own space, not as
            # straight lines through the body); redundant keys are removed again when writing
            keys = [(f, with_knees(ctx, p), e) for f, p, e in keys]
            keys = [(f, anim_util.sample(keys, f), "linear") for f in range(clip.frames + 1)]
            clip.decimate = True
        if clip.ground and clip.form != "pose":
            import anim_reactions
            poses = [p for _, p, _ in keys]
            if clip.form == "loop":
                poses = anim_reactions.ground_frames(ctx, poses[:-1])
                poses.append(poses[0])
            else:
                poses = anim_reactions.ground_frames(ctx, poses)
            keys = [(f, p, e) for (f, _, e), p in zip(keys, poses)]
        if clip.id in anim_clearance.CLIPS:
            keys = anim_clearance.clear_body(ctx, clip, keys)
        act, slot = anim_core.write_action(ctx.posing, rig, clip.id, keys, loop=clip.form == "loop",
                                           last_frame=clip.frames, decimate=clip.decimate)
        anim_core.assign(rig, act, slot)
        cb = act.layers[0].strips[0].channelbag(slot)
        if clip.form == "pose" and clip.entry in ("death_front", "death_back"):
            hold_last_frame(cb, bpy_.data.actions[clip.entry])
        blinks = add_blinks(clip)
        apply_blinks(cb, blinks)
        if clip.pony == "simulate":
            frames = list(range(clip.frames + 1))
            mats = head_matrices(ctx, frames)
            parts = anim_secondary.simulate(mats, rest_head, clip.form == "loop", clip.air_drag)
            anim_secondary.apply(ctx.posing, cb, mats, parts, frames)
        curves = bake(ctx, clip)
        travel = None
        if clip.travel:
            travel = [[round(v, 5) for v in clip.travel(f)] for f in range(clip.frames + 1)]
        table.append(dict(id=clip.id, frames=clip.frames, fps=FPS, duration=round(clip.frames / FPS, 4),
                          form=clip.form, root=clip.root, layer=clip.layer, entry=clip.entry, exit=clip.exit,
                          interrupt=clip.interrupt, notes=clip.notes, speed_cm_s=round(clip.speed, 1),
                          direction_deg=clip.direction,
                          events=sorted([[f, n] for f, n in clip.events]),
                          contacts={s: clip.contacts[s] for s in ("l", "r")}, nominal_travel=travel,
                          face_curves=curves, blinks=blinks))
    if only is None:
        import anim_rigtest
        anim_rigtest.add_action(ctx, rig)
    anim_core.reset_rig(rig)
    rig.animation_data.action = None
    deform.animation_data_create()
    deform.animation_data.action = None
    for pb in deform.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
    for o, h in hidden:
        o.hide_viewport = h
    deform.hide_set(deform_hidden)
    txt = bpy.data.texts.get("morphrig_clips.json") or bpy.data.texts.new("morphrig_clips.json")
    txt.clear()
    txt.write(json.dumps(table, separators=(",", ":")))
    bpy.context.scene.frame_set(0)
    print("[anim] %d clips in %.1f s" % (len(table), time.time() - t0), flush=True)
    return table
