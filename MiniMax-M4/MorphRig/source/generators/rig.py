"""Build the Operative control rig in Blender.

Deform / socket / prop bones keep the exported hierarchy; control bones form a
parallel hierarchy and drive them through constraints and drivers:
  * root, pelvis, spine, neck, head, clavicles, hair/cable chains: copy transforms / rotation
  * arms and legs: FK copy-rotation plus an IK chain with pole targets; the
    'ik' property on the IK control blends between them (both sides are kept
    pose-matched by the solver, so switching never pops)
  * forearm twist: locked-track twist extraction, 33 % / 66 % distribution
  * shoulder_def / hip_def: 45 % follow of the upper arm / thigh
  * foot roll: heel pivot (toe lift) and ball pivot (heel lift) mechanism bones
  * fingers, face channels, blade and prop attachments: drivers on custom properties
"""
import math

import bpy
import numpy as np
from mathutils import Vector

import rig_def as R
import skeleton_def as S
from mathutil import mat_to_quat, quat_to_mat

EXPORTED = [b["name"] for b in S.BONES]
DRIVEN = set(R.FACE_BONES_DRIVEN) | {b for s in "lr" for b in R.FINGER_TABLES[s]} | {"blade_01"}


def _shape(name, verts, edges, coll):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, edges, [])
    me.update()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob.hide_render = True
    return ob


def _ring(n=24, r=1.0, plane="xz"):
    v = []
    for k in range(n):
        a = 2 * math.pi * k / n
        c, s = r * math.cos(a), r * math.sin(a)
        v.append((c, 0, s) if plane == "xz" else (c, s, 0))
    return v, [(k, (k + 1) % n) for k in range(n)]


def _box(r=0.5):
    v = [(sx * r, sy * r, sz * r) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    e = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
    return v, e


def _diamond(r=0.5):
    v = [(r, 0, 0), (-r, 0, 0), (0, r, 0), (0, -r, 0), (0, 0, r), (0, 0, -r)]
    e = [(0, 2), (0, 3), (0, 4), (0, 5), (1, 2), (1, 3), (1, 4), (1, 5), (2, 4), (4, 3), (3, 5), (5, 2)]
    return v, e


def _con(arm_ob, pb, kind, name, target, **kw):
    c = pb.constraints.new(kind)
    c.name = name
    c.target = arm_ob
    c.subtarget = target
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def build_rig(name="OperativeRig", shapes=True):
    arm = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for b in S.BONES:
        e = arm.edit_bones.new(b["name"])
        e.head, e.tail = Vector(b["head"]), Vector(b["tail"])
        e.align_roll(Vector(b["z_hint"]))
        # prop bones carry the Blender prop meshes (PropCell / PropBeacon), so they must deform too
        e.use_deform = b["role"] in ("deform", "prop")
        if b["parent"]:
            e.parent = eb[b["parent"]]
            e.use_connect = False
        eb[b["name"]] = e
    for b in R.CTRL:
        e = arm.edit_bones.new(b["name"])
        e.head, e.tail = Vector(b["head"]), Vector(b["tail"])
        e.align_roll(Vector(b["z_hint"]))
        e.use_deform = False
        if b["parent"]:
            e.parent = eb[b["parent"]]
            e.use_connect = False
        eb[b["name"]] = e
    bpy.ops.object.mode_set(mode="OBJECT")

    # collections
    cols = {}
    for cn in ("Deform", "Face", "Sockets", "Props", "Controls", "Mechanism"):
        cols[cn] = arm.collections.new(cn)
    for b in S.BONES:
        if b["name"] in S.FACE_BONES:
            cols["Face"].assign(arm.bones[b["name"]])
        elif b["role"] == "socket":
            cols["Sockets"].assign(arm.bones[b["name"]])
        elif b["role"] == "prop":
            cols["Props"].assign(arm.bones[b["name"]])
        else:
            cols["Deform"].assign(arm.bones[b["name"]])
    for b in R.CTRL:
        cols["Mechanism" if b["kind"] == "mch" else "Controls"].assign(arm.bones[b["name"]])
    # NB: hidden bone collections are skipped by the dependency graph, which would disable
    # the mechanism constraints, so mechanism/socket bones stay visible and are drawn as wire.
    for b in arm.bones:
        if b.name.startswith("mch_") or b.name.startswith("socket_"):
            b.display_type = "WIRE"

    # rotation modes and custom properties
    for pb in ob.pose.bones:
        pb.rotation_mode = "XYZ" if (pb.name in DRIVEN or pb.name.startswith("mch_")) else "QUATERNION"
    for bone, props in R.bone_properties().items():
        pb = ob.pose.bones[bone]
        for pn, (lo, hi, dv) in props.items():
            pb[pn] = dv
            pb.id_properties_ui(pn).update(min=lo, max=hi, soft_min=lo, soft_max=hi, default=dv)

    # constraints
    P = ob.pose.bones

    def con(pb, kind, name, target, **kw):
        return _con(ob, pb, kind, name, target, **kw)

    con(P["root"], "COPY_TRANSFORMS", "Root", "ctrl_root")
    con(P["pelvis"], "COPY_TRANSFORMS", "Pelvis", "ctrl_pelvis")
    for nm in ("spine_01", "spine_02", "spine_03", "neck_01", "head"):
        con(P[nm], "COPY_ROTATION", "FK", "ctrl_neck" if nm == "neck_01" else "ctrl_" + nm,
            target_space="LOCAL", owner_space="LOCAL")
    # look-at: the control bones' local +Z is the facing direction, so a damped track aims the
    # face at ctrl_look; 'look_w' (default 0) blends it in.  Baked clips never set look_w: the
    # solver writes the look into the neck/head keys instead.
    con(P["ctrl_head"], "DAMPED_TRACK", "LookAt", "ctrl_look", track_axis="TRACK_Z")
    con(P["ctrl_neck"], "DAMPED_TRACK", "LookAt", "ctrl_look", track_axis="TRACK_Z")
    for i in (1, 2, 3):
        con(P[f"hair_0{i}"], "COPY_ROTATION", "FK", f"ctrl_hair_0{i}", target_space="LOCAL", owner_space="LOCAL")
        con(P[f"cable_0{i}"], "COPY_ROTATION", "FK", f"ctrl_cable_0{i}", target_space="LOCAL", owner_space="LOCAL")
    for s in ("l", "r"):
        con(P[f"clavicle_{s}"], "COPY_ROTATION", "FK", f"ctrl_clavicle_{s}", target_space="LOCAL", owner_space="LOCAL")
        con(P[f"upperarm_{s}"], "COPY_ROTATION", "FK", f"ctrl_upperarm_{s}", target_space="LOCAL", owner_space="LOCAL")
        con(P[f"lowerarm_{s}"], "COPY_ROTATION", "FK", f"ctrl_lowerarm_{s}", target_space="LOCAL", owner_space="LOCAL")
        con(P[f"lowerarm_{s}"], "IK", "IK", f"ctrl_hand_ik_{s}", pole_target=ob, pole_subtarget=f"ctrl_elbow_pole_{s}",
             pole_angle=math.radians(R.POLE_ANGLE[f"lowerarm_{s}"]), chain_count=2, use_stretch=False, iterations=200)
        con(P[f"hand_{s}"], "COPY_ROTATION", "FK", f"ctrl_hand_{s}", target_space="LOCAL", owner_space="LOCAL")
        con(P[f"hand_{s}"], "COPY_TRANSFORMS", "IK", f"ctrl_hand_ik_{s}")
        # forearm twist: take the hand's orientation, then swing it back onto the forearm axis with the
        # minimal rotation (damped track to the wrist).  What is left is a pure rotation about the
        # forearm's own Y axis, i.e. the swing-twist decomposition's twist component.
        con(P[f"mch_hand_twist_{s}"], "COPY_ROTATION", "HandRot", f"hand_{s}")
        con(P[f"mch_hand_twist_{s}"], "DAMPED_TRACK", "Twist", f"hand_{s}", track_axis="TRACK_Y")
        for i, inf in ((1, 0.33), (2, 0.66)):
            # euler_order ZXY puts Y on the outside of the decomposition, so a pure Y rotation keeps its
            # full +-180 degree range (the default XYZ order folds angles beyond 90 degrees)
            con(P[f"lowerarm_twist_0{i}_{s}"], "COPY_ROTATION", "Twist", f"mch_hand_twist_{s}",
                 use_x=False, use_y=True, use_z=False, target_space="LOCAL", owner_space="LOCAL", influence=inf,
                 euler_order="ZXY")
        con(P[f"shoulder_def_{s}"], "COPY_ROTATION", "Follow", f"upperarm_{s}",
             target_space="LOCAL", owner_space="LOCAL", influence=0.45)
        con(P[f"thigh_{s}"], "COPY_ROTATION", "FK", f"ctrl_thigh_{s}", target_space="LOCAL", owner_space="LOCAL")
        con(P[f"calf_{s}"], "COPY_ROTATION", "FK", f"ctrl_calf_{s}", target_space="LOCAL", owner_space="LOCAL")
        con(P[f"calf_{s}"], "IK", "IK", f"mch_ankle_{s}", pole_target=ob, pole_subtarget=f"ctrl_knee_pole_{s}",
             pole_angle=math.radians(R.POLE_ANGLE[f"calf_{s}"]), chain_count=2, use_stretch=False, iterations=200)
        con(P[f"foot_{s}"], "COPY_TRANSFORMS", "Foot", f"mch_ankle_{s}")
        con(P[f"ball_{s}"], "COPY_TRANSFORMS", "Toes", f"mch_toe_{s}")
        con(P[f"hip_def_{s}"], "COPY_ROTATION", "Follow", f"thigh_{s}",
             target_space="LOCAL", owner_space="LOCAL", influence=0.45)
    con(P["prop_cell"], "COPY_TRANSFORMS", "CellInHand", "mch_cell_in_hand_l")
    con(P["prop_beacon"], "COPY_TRANSFORMS", "BeaconInHand", "mch_beacon_in_hand_l")
    con(P["prop_beacon"], "COPY_TRANSFORMS", "BeaconWorld", "ctrl_beacon_world")

    # drivers
    for bone, path, index, terms in R.drivers():
        _driver(ob, f'pose.bones["{bone}"].{path}', index, terms)
    for s in ("l", "r"):
        _driver(ob, f'pose.bones["lowerarm_{s}"].constraints["IK"].influence', -1,
                [("ik", f"ctrl_hand_ik_{s}", "ik", 1.0)])
        _driver(ob, f'pose.bones["hand_{s}"].constraints["IK"].influence', -1,
                [("ik", f"ctrl_hand_ik_{s}", "ik", 1.0)])
        _driver(ob, f'pose.bones["calf_{s}"].constraints["IK"].influence', -1,
                [("ik", f"ctrl_foot_ik_{s}", "ik", 1.0)])
    _driver(ob, 'pose.bones["ctrl_head"].constraints["LookAt"].influence', -1,
            [("v", "ctrl_look", "look_w", 1.0)])
    _driver(ob, 'pose.bones["ctrl_neck"].constraints["LookAt"].influence', -1,
            [("v", "ctrl_look", "look_w", 0.4)])
    _driver(ob, 'pose.bones["prop_cell"].constraints["CellInHand"].influence', -1,
            [("v", "ctrl_devices", "cell_in_hand", 1.0)])
    _driver(ob, 'pose.bones["prop_beacon"].constraints["BeaconInHand"].influence', -1,
            [("v", "ctrl_devices", "beacon_in_hand", 1.0)])
    _driver(ob, 'pose.bones["prop_beacon"].constraints["BeaconWorld"].influence', -1,
            [("v", "ctrl_devices", "beacon_deployed", 1.0)])

    if shapes:
        coll = bpy.data.collections.new("RigShapes")
        bpy.context.scene.collection.children.link(coll)
        coll.hide_viewport = True
        ring_xz = _shape("WGT_Ring", *_ring(24, 1.0, "xz"), coll)
        ring_xy = _shape("WGT_Ground", *_ring(24, 1.0, "xy"), coll)
        box = _shape("WGT_Box", *_box(0.5), coll)
        dia = _shape("WGT_Diamond", *_diamond(0.5), coll)
        use = {"ctrl_root": (ring_xy, 0.45), "ctrl_pelvis": (ring_xz, 0.17), "ctrl_spine_01": (ring_xz, 0.15),
               "ctrl_spine_02": (ring_xz, 0.15), "ctrl_spine_03": (ring_xz, 0.17), "ctrl_neck": (ring_xz, 0.07),
               "ctrl_head": (ring_xz, 0.12), "ctrl_face": (dia, 0.05), "ctrl_devices": (dia, 0.06), "ctrl_look": (dia, 0.06),
               "ctrl_beacon_world": (dia, 0.10)}
        for s in ("l", "r"):
            use.update({f"ctrl_hand_ik_{s}": (box, 0.10), f"ctrl_hand_{s}": (box, 0.07), f"ctrl_foot_ik_{s}": (box, 0.13),
                        f"ctrl_foot_{s}": (box, 0.09), f"ctrl_elbow_pole_{s}": (dia, 0.05), f"ctrl_knee_pole_{s}": (dia, 0.06),
                        f"ctrl_clavicle_{s}": (ring_xz, 0.06), f"ctrl_upperarm_{s}": (ring_xz, 0.055),
                        f"ctrl_lowerarm_{s}": (ring_xz, 0.05), f"ctrl_thigh_{s}": (ring_xz, 0.085),
                        f"ctrl_calf_{s}": (ring_xz, 0.07), f"ctrl_ball_{s}": (ring_xz, 0.05), f"ctrl_fingers_{s}": (dia, 0.03)})
        for bn, (shp, sc) in use.items():
            pb = P[bn]
            pb.custom_shape = shp
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (sc, sc, sc)
    return ob


def _driver(ob, path, index, terms):
    if path.endswith("rotation_euler"):
        # tables are authored in degrees; Blender's euler channels are radians
        terms = [(v, o, p, c * math.pi / 180.0) for v, o, p, c in terms]
    fc = ob.driver_add(path, index) if index >= 0 else ob.driver_add(path)
    d = fc.driver
    d.type = "SCRIPTED"
    for i, (var, owner, prop, coef) in enumerate(terms):
        v = d.variables.new()
        v.name = f"v{i}"
        v.type = "SINGLE_PROP"
        v.targets[0].id = ob
        v.targets[0].data_path = f'pose.bones["{owner}"]["{prop}"]'
    d.expression = R.driver_expression(terms)
    return fc


# ---------------------------------------------------------------------------
# pose helpers
# ---------------------------------------------------------------------------

def apply_ctrl(ob, sol):
    """Write a solved pose to the control bones (and custom properties)."""
    for nm, (loc, q) in sol.ctrl.items():
        pb = ob.pose.bones[nm]
        pb.location = [float(c) for c in loc]
        pb.rotation_quaternion = [float(c) for c in q]
    for bone, props in sol.props.items():
        pb = ob.pose.bones[bone]
        for k, v in props.items():
            pb[k] = float(v)


def reset_pose(ob):
    for pb in ob.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)
    for bone, props in R.bone_properties().items():
        pb = ob.pose.bones[bone]
        for pn, (_, _, dv) in props.items():
            pb[pn] = dv


def set_rig_live(ob, live=True):
    """live=True: constraints and drivers drive the deform bones.
    live=False: everything is muted so baked actions on the deform bones play back."""
    for pb in ob.pose.bones:
        for c in pb.constraints:
            c.mute = not live
    ad = ob.animation_data
    if ad:
        for fc in ad.drivers:
            fc.mute = not live


def evaluated_matrices(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    return {nm: np.array(ev.pose.bones[nm].matrix) for nm in EXPORTED}


def calibrate_poles(ob, poses):
    """Choose the IK pole angle of each limb so the rig reproduces the solver's joint positions.

    poses: list of Pose objects with clearly bent limbs (e.g. the combat stance).
    """
    from pose import solve
    P = ob.pose.bones
    limbs = [("lowerarm_l", "l"), ("lowerarm_r", "r"), ("calf_l", "l"), ("calf_r", "r")]
    best = {nm: (0.0, 1e9) for nm, _ in limbs}

    def err_at(c, nm, s, sol, ang):
        c.pole_angle = math.radians(ang)
        bpy.context.view_layer.update()
        got = np.array(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones[nm].matrix.translation)
        mid = "lowerarm" if nm.startswith("lowerarm") else "calf"
        return float(np.linalg.norm(got - sol.P[f"{mid}_{s}"]))

    for p in poses:
        sol = solve(p)
        apply_ctrl(ob, sol)
        for nm, s in limbs:
            c = P[nm].constraints["IK"]
            for ang in range(-180, 180, 3):
                err = err_at(c, nm, s, sol, ang)
                if err < best[nm][1]:
                    best[nm] = (float(ang), err)
    sol = solve(poses[0])
    apply_ctrl(ob, sol)
    for nm, s in limbs:
        c = P[nm].constraints["IK"]
        a0 = best[nm][0]
        for k in range(-30, 31):
            a = a0 + k * 0.1
            err = err_at(c, nm, s, sol, a)
            if err < best[nm][1]:
                best[nm] = (a, err)
        c.pole_angle = math.radians(best[nm][0])
    reset_pose(ob)
    bpy.context.view_layer.update()
    return best
