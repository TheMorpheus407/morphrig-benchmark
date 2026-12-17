"""Bake authored poses to deform-bone actions through the Blender control rig.

The rig is the source of truth: for every frame the solver's control-bone keys
are applied to the rig, the rig is evaluated, and the resulting armature-space
matrices are converted into bone-local keys for the exported skeleton.

Two actions are written per clip:
  * one for the control rig (control-bone keys and custom properties only), so
    the delivered .blend plays back with the rig live and the controls drive the
    mesh exactly as the solver intended;
  * one for the export armature (baked deform keys only), which is what the FBX
    exporter writes as the animation take.  Assign it to OperativeRig with the
    constraints muted (rig.set_rig_live(ob, False)) to inspect the baked result.

The deform bones are never keyed in the control-rig action: several of them
(shoulder_def, hip_def, forearm twist) follow their parent with a partial
influence, so a baked key on them would be fed back into the constraint stack
and the live rig would drift away from the baked export.

Channels that never leave their rest value are not keyed per frame, which keeps the
actions small; both actions give those channels one constant key at the rest value
so that neither switching actions in the .blend nor the FBX exporter (which bakes
the whole armature and never resets it between takes) can leave the previous
clip's values on a bone, a control or a custom property.
"""
import bpy
import numpy as np

import rig
import rig_def as R
import pose as PS
from mathutil import mat_to_quat

FPS = 30
EPS = 1e-7


def frame_numbers(clip):
    """Frame numbers to key: 0..frames inclusive, or a single frame 0 for poses."""
    if clip.form == "pose":
        return [0]
    return list(range(clip.frames + 1))


def clip_poses(clip, frames=None):
    frames = frames or frame_numbers(clip)
    return frames, [clip.at(f / FPS) for f in frames]


def _fcurve(act, db, path, index, frames, values):
    fc = act.fcurve_ensure_for_datablock(db, path, index=index) if index >= 0 else \
        act.fcurve_ensure_for_datablock(db, path)
    n = len(frames)
    fc.keyframe_points.add(n)
    co = np.empty(n * 2, dtype=np.float64)
    co[0::2] = frames
    co[1::2] = values
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [1] * n)          # LINEAR
    fc.update()
    return fc


def _const(act, db, path, index, frame, value):
    """One constant key: holds a channel at a value for the whole action."""
    fc = act.fcurve_ensure_for_datablock(db, path, index=index) if index >= 0 else \
        act.fcurve_ensure_for_datablock(db, path)
    fc.keyframe_points.add(1)
    fc.keyframe_points[0].co = (frame, value)
    fc.keyframe_points[0].interpolation = "CONSTANT"
    fc.extrapolation = "CONSTANT"
    fc.update()
    return fc


def _needs(values, rest):
    return bool(np.abs(np.asarray(values, dtype=float) - rest).max() > EPS)


class Baker:
    """Evaluates the rig and writes actions for the rig and the export armature."""

    def __init__(self, rig_ob, export_ob=None):
        self.ob = rig_ob
        self.export = export_ob
        B = rig_ob.data.bones
        self.names = [n for n in rig.EXPORTED if n in B]
        self.parent = {n: (B[n].parent.name if B[n].parent else None) for n in self.names}
        rest = {n: np.array(B[n].matrix_local) for n in self.names}
        self.pre = {}
        for n in self.names:
            p = self.parent[n]
            self.pre[n] = np.linalg.inv(rest[n]) @ (rest[p] if p else np.eye(4))
        self.prop_default = {b: {k: v[2] for k, v in d.items()} for b, d in R.bone_properties().items()}
        self.stats = {"frames": 0, "clips": 0, "fcurves": 0}

    # ------------------------------------------------------------------ evaluation
    def evaluate(self, poses):
        """Run the rig over a list of poses.

        Returns (baked, ctrl, props): baked[bone] = (loc[n,3], quat[n,4]) for the exported
        skeleton, ctrl[bone] = the same for the control bones, props[(bone, key)] = values[n].
        """
        n = len(poses)
        baked = {nm: (np.zeros((n, 3)), np.zeros((n, 4))) for nm in self.names}
        ctrl = {}
        props = {}
        for i, p in enumerate(poses):
            sol = PS.solve(p)
            rig.apply_ctrl(self.ob, sol)
            bpy.context.view_layer.update()
            ev = self.ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
            M = {nm: np.array(ev.pose.bones[nm].matrix) for nm in self.names}
            inv = {}
            for nm in self.names:
                par = self.parent[nm]
                if par is None:
                    Bm = self.pre[nm] @ M[nm]
                else:
                    if par not in inv:
                        inv[par] = np.linalg.inv(M[par])
                    Bm = self.pre[nm] @ inv[par] @ M[nm]
                q = mat_to_quat(Bm[:3, :3])
                if i > 0 and float(np.dot(q, baked[nm][1][i - 1])) < 0.0:
                    q = -q
                baked[nm][0][i] = Bm[:3, 3]
                baked[nm][1][i] = q
            for nm, (loc, q) in sol.ctrl.items():
                c = ctrl.setdefault(nm, (np.zeros((n, 3)), np.zeros((n, 4))))
                if i > 0 and float(np.dot(q, c[1][i - 1])) < 0.0:
                    q = -q
                c[0][i] = loc
                c[1][i] = q
            for bone, d in sol.props.items():
                for k, v in d.items():
                    props.setdefault((bone, k), np.zeros(n))[i] = float(v)
        self.stats["frames"] += n
        return baked, ctrl, props

    # ------------------------------------------------------------------ writing
    def _write(self, act, db, frames, baked, ctrl=None, props=None):
        n_fc = 0
        keyed = set()
        for nm, (loc, quat) in baked.items():
            for i in range(3):
                if _needs(loc[:, i], 0.0):
                    _fcurve(act, db, 'pose.bones["%s"].location' % nm, i, frames, loc[:, i])
                    keyed.add((nm, "location", i))
                    n_fc += 1
            for i, rest in enumerate((1.0, 0.0, 0.0, 0.0)):
                if _needs(quat[:, i], rest):
                    _fcurve(act, db, 'pose.bones["%s"].rotation_quaternion' % nm, i, frames, quat[:, i])
                    keyed.add((nm, "rotation_quaternion", i))
                    n_fc += 1
        if ctrl is not None:
            for nm, (loc, quat) in ctrl.items():
                for i in range(3):
                    if _needs(loc[:, i], 0.0):
                        _fcurve(act, db, 'pose.bones["%s"].location' % nm, i, frames, loc[:, i])
                        keyed.add((nm, "location", i))
                        n_fc += 1
                for i, rest in enumerate((1.0, 0.0, 0.0, 0.0)):
                    if _needs(quat[:, i], rest):
                        _fcurve(act, db, 'pose.bones["%s"].rotation_quaternion' % nm, i, frames, quat[:, i])
                        keyed.add((nm, "rotation_quaternion", i))
                        n_fc += 1
        if props is not None:
            for (bone, key), vals in props.items():
                rest = self.prop_default.get(bone, {}).get(key, 0.0)
                if _needs(vals, rest):
                    _fcurve(act, db, 'pose.bones["%s"]["%s"]' % (bone, key), -1, frames, vals)
                    keyed.add((bone, key, -1))
                    n_fc += 1
        if ctrl is not None:
            # Pin every control channel and property the clip does not animate to its rest
            # value with a single constant key.  Without it a channel that stays at rest is
            # not written by the action at all, so in the .blend the pose bone keeps whatever
            # the previously played clip left there (a tongue still raised after a face
            # sweep, an arm left in FK, ...).  One key per channel costs almost nothing.
            for nm in ctrl:
                for i in range(3):
                    if (nm, "location", i) not in keyed:
                        _const(act, db, 'pose.bones["%s"].location' % nm, i, frames[0], 0.0)
                        n_fc += 1
                for i, rest in enumerate((1.0, 0.0, 0.0, 0.0)):
                    if (nm, "rotation_quaternion", i) not in keyed:
                        _const(act, db, 'pose.bones["%s"].rotation_quaternion' % nm, i, frames[0], rest)
                        n_fc += 1
            for bone, key in props:
                if (bone, key, -1) not in keyed:
                    _const(act, db, 'pose.bones["%s"]["%s"]' % (bone, key), -1, frames[0],
                           self.prop_default.get(bone, {}).get(key, 0.0))
                    n_fc += 1
        else:
            # Export action: pin every channel the take does not animate to its rest value.
            # The FBX exporter bakes the pose of the whole armature and never resets it
            # between takes, and an unkeyed channel keeps whatever the previous take left
            # there, so an unpinned action ships the previous clip's expression, prop
            # offset, hair pose or root position inside this one.  Every exported bone is
            # pinned, so a take that animates only a few bones (a face sweep) still carries a
            # complete, self-contained pose.
            for nm in baked:
                for i in range(3):
                    if (nm, "location", i) not in keyed:
                        _const(act, db, 'pose.bones["%s"].location' % nm, i, frames[0], 0.0)
                        n_fc += 1
                for i, rest in enumerate((1.0, 0.0, 0.0, 0.0)):
                    if (nm, "rotation_quaternion", i) not in keyed:
                        _const(act, db, 'pose.bones["%s"].rotation_quaternion' % nm, i, frames[0], rest)
                        n_fc += 1
        self.stats["fcurves"] += n_fc
        return n_fc

    def bake(self, name, frames, poses):
        """Bake a pose list into the actions called name (rig + export armature)."""
        # An assigned action is re-evaluated by the depsgraph and would overwrite the control
        # values of the first frame with the previous clip's keys, so start from no action.
        for ob in (self.ob, self.export):
            if ob is not None and ob.animation_data is not None:
                ob.animation_data.action = None
        baked, ctrl, props = self.evaluate(poses)
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        act.use_frame_range = True
        act.frame_start, act.frame_end = float(frames[0]), float(frames[-1])
        assign_action(self.ob, act)          # fcurve_ensure_for_datablock needs the action assigned
        self._write(act, self.ob, frames, {}, ctrl, props)
        exp = None
        if self.export is not None:
            exp = bpy.data.actions.new(name + "__export")
            exp.use_fake_user = True
            exp.use_frame_range = True
            exp.frame_start, exp.frame_end = float(frames[0]), float(frames[-1])
            assign_action(self.export, exp)
            self._write(exp, self.export, frames, baked)
        self.stats["clips"] += 1
        return act, exp, baked

    def bake_clip(self, clip):
        frames, poses = clip_poses(clip)
        act, exp, baked = self.bake(clip.id, frames, poses)
        root = baked["root"][0]
        return dict(action=act.name, export_action=exp.name if exp else None, frames=frames,
                    root_start=[float(c) for c in root[0]], root_end=[float(c) for c in root[-1]])


def assign_action(ob, act):
    """Assign an action (and its first slot) to an object."""
    ad = ob.animation_data or ob.animation_data_create()
    ad.action = act
    if act is not None and hasattr(ad, "action_slot") and len(act.slots):
        try:
            ad.action_slot = act.slots[0]
        except Exception:
            pass
    return ad
