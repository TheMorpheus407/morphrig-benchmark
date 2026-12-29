"""Animator control rig ("Operative_Rig") driving the export skeleton ("Operative_Deform").

Layers:  CTRL_*  animator controls
         ORG_*   one bone per deform bone (blends FK/IK, adds twist and half-angle correctives)
         MCH_*   IK chains, reverse-foot pivots, prop followers
The deform armature copies the ORG bones in world space, so baking is a plain visual-transform bake.
Only simple driver expressions are used, so the file works without enabling Python auto-run."""
import math
import bpy
from mathutils import Vector, Matrix, Euler

from mg_params import J, V
from mg_skeleton import bone_defs, mx, finger_chain, FINGER_NAMES, emitter_frame, blade_frame
import mg_morphs

DEG = math.pi / 180.0
KNEE_PUSH = 0.0130      # metres per radian of knee flexion beyond KNEE_START
KNEE_START = 0.80
SIDES = ("l", "r")
FINGERS = FINGER_NAMES

FACE_PROPS = (["jawOpen"] + mg_morphs.MORPHS + list(mg_morphs.VISEMES) + list(mg_morphs.EXPRESSIONS))
EYE_PROPS = ["eye_yaw_L", "eye_pitch_L", "eye_yaw_R", "eye_pitch_R", "look_target"]
HAND_PROPS = ["ik_fk", "curl", "curl_thumb", "curl_index", "curl_middle", "curl_ring", "curl_pinky", "spread",
              "thumb_out"]
FOOT_PROPS = ["ik_fk", "roll", "heel_twist", "toe_twist", "toe_bend"]


def defs():
    return {d[0]: d for d in bone_defs()}


# ------------------------------------------------------------------ edit-bone helpers
class Builder:
    def __init__(self, arm):
        self.arm = arm
        self.coll = {}

    def bone(self, name, head, tail, zref, parent=None, coll="Mechanism", deform=False):
        eb = self.arm.edit_bones.new(name)
        eb.head = head
        eb.tail = tail
        eb.align_roll(Vector(zref))
        if parent:
            eb.parent = self.arm.edit_bones[parent]
        eb.use_deform = deform
        self.coll[name] = coll
        return name


def make_armature(name, collection):
    arm = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, arm)
    collection.objects.link(ob)
    return ob


def build_control_rig(collection, name="Operative_Rig"):
    D = defs()
    ob = make_armature(name, collection)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    B = Builder(ob.data)
    FRONT = (0, -1, 0)
    UP = (0, 0, 1)

    def like(new, src, parent, coll="Mechanism"):
        _, _, head, tail, zref, _ = D[src]
        return B.bone(new, head, tail, zref, parent, coll)

    B.bone("CTRL_root", V(0, 0, 0), V(0, -0.30, 0), UP, None, "Root")
    pel = J["pelvis"]
    B.bone("CTRL_pelvis", pel, pel + V(0, -0.16, 0), UP, "CTRL_root", "Torso")
    like("CTRL_hips", "pelvis", "CTRL_pelvis", "Torso")
    like("ORG_pelvis", "pelvis", "CTRL_hips")
    like("CTRL_spine_01", "spine_01", "CTRL_pelvis", "Torso")
    like("CTRL_spine_02", "spine_02", "CTRL_spine_01", "Torso")
    like("CTRL_spine_03", "spine_03", "CTRL_spine_02", "Torso")
    for i in (1, 2, 3):
        like("ORG_spine_0%d" % i, "spine_0%d" % i, "CTRL_spine_0%d" % i)
    like("CTRL_neck", "neck_01", "ORG_spine_03", "Torso")
    like("ORG_neck_01", "neck_01", "CTRL_neck")
    like("CTRL_head", "head", "ORG_neck_01", "Torso")
    like("MCH_head", "head", "CTRL_head")
    like("ORG_head", "head", "CTRL_head")
    B.bone("CTRL_look", V(0, -1.4, 1.668), V(0, -1.4, 1.72), FRONT, "CTRL_root", "Face")
    like("CTRL_jaw", "jaw", "ORG_head", "Face")
    like("ORG_jaw", "jaw", "CTRL_jaw")
    like("CTRL_tongue", "tongue_01", "ORG_jaw", "Face")
    like("ORG_tongue_01", "tongue_01", "CTRL_tongue")
    for side in SIDES:
        e = mx(J["eye"], side)
        B.bone("MCH_eye_track_" + side, e, e + V(0, -0.03, 0), UP, "ORG_head")
        like("CTRL_eye_" + side, "eye_" + side, "MCH_eye_track_" + side, "Face")
        like("ORG_eye_" + side, "eye_" + side, "CTRL_eye_" + side)
        like("MCH_eye_rel_" + side, "eye_" + side, "ORG_head")  # eyeball rotation relative to the head, for the lids
    B.bone("CTRL_face", V(0.16, -0.05, 1.70), V(0.16, -0.05, 1.75), FRONT, "ORG_head", "Face")
    like("CTRL_pony_01", "pony_01", "ORG_head", "Secondary")
    like("CTRL_pony_02", "pony_02", "CTRL_pony_01", "Secondary")
    like("CTRL_pony_03", "pony_03", "CTRL_pony_02", "Secondary")
    for i in (1, 2, 3):
        like("ORG_pony_0%d" % i, "pony_0%d" % i, "CTRL_pony_0%d" % i)

    for side in SIDES:
        S = "_" + side
        sx = 1 if side == "l" else -1
        ua, la, hd = mx(J["upperarm"], side), mx(J["lowerarm"], side), mx(J["hand"], side)
        like("CTRL_clavicle" + S, "clavicle" + S, "ORG_spine_03", "Arm" + S.upper())
        like("ORG_clavicle" + S, "clavicle" + S, "CTRL_clavicle" + S)
        # FK
        like("CTRL_upperarm_fk" + S, "upperarm" + S, "ORG_clavicle" + S, "FK" + S.upper())
        like("CTRL_lowerarm_fk" + S, "lowerarm" + S, "CTRL_upperarm_fk" + S, "FK" + S.upper())
        like("CTRL_hand_fk" + S, "hand" + S, "CTRL_lowerarm_fk" + S, "FK" + S.upper())
        # IK
        like("MCH_upperarm_ik" + S, "upperarm" + S, "ORG_clavicle" + S)
        like("MCH_lowerarm_ik" + S, "lowerarm" + S, "MCH_upperarm_ik" + S)
        like("MCH_hand_ik" + S, "hand" + S, "MCH_lowerarm_ik" + S)
        like("CTRL_hand_ik" + S, "hand" + S, "CTRL_root", "Arm" + S.upper())
        pole = la + V(sx * 0.12, 0.45, -0.05)
        B.bone("CTRL_elbow_pole" + S, pole, pole + V(0, 0, 0.05), FRONT, "CTRL_root", "Arm" + S.upper())
        # result + correctives
        like("ORG_upperarm" + S, "upperarm" + S, "ORG_clavicle" + S)
        like("ORG_lowerarm" + S, "lowerarm" + S, "ORG_upperarm" + S)
        like("ORG_hand" + S, "hand" + S, "ORG_lowerarm" + S)
        like("ORG_upperarm_twist" + S, "upperarm_twist" + S, "ORG_upperarm" + S)
        like("ORG_lowerarm_twist" + S, "lowerarm_twist" + S, "ORG_lowerarm" + S)
        like("CTRL_corr_elbow" + S, "elbow_half" + S, "ORG_upperarm" + S, "Correctives")
        like("ORG_elbow_half" + S, "elbow_half" + S, "CTRL_corr_elbow" + S)
        like("CTRL_corr_shoulder" + S, "shoulder_half" + S, "ORG_clavicle" + S, "Correctives")
        like("ORG_shoulder_half" + S, "shoulder_half" + S, "CTRL_corr_shoulder" + S)
        like("CTRL_corr_wrist" + S, "lowerarm_twist" + S, "ORG_lowerarm" + S, "Correctives")
        ob.data.edit_bones["ORG_lowerarm_twist" + S].parent = ob.data.edit_bones["CTRL_corr_wrist" + S]
        # hand settings + fingers
        hp = hd + V(sx * 0.02, 0.0, 0.10)
        B.bone("CTRL_hand" + S, hp, hp + V(sx * 0.04, 0, 0), UP, "ORG_hand" + S, "Arm" + S.upper())
        for fn in FINGERS:
            parent = "ORG_hand" + S
            for i in (1, 2, 3):
                base = "%s_0%d%s" % (fn, i, S)
                like("MCH_curl_" + base, base, parent)
                like("CTRL_" + base, base, "MCH_curl_" + base, "Fingers" + S.upper())
                like("ORG_" + base, base, "CTRL_" + base)
                parent = "CTRL_" + base
    for side in SIDES:
        S = "_" + side
        sx = 1 if side == "l" else -1
        th, ca, ft = mx(J["thigh"], side), mx(J["calf"], side), mx(J["foot"], side)
        bl, te = mx(J["ball"], side), mx(J["toe_end"], side)
        like("CTRL_thigh_fk" + S, "thigh" + S, "ORG_pelvis", "FK" + S.upper())
        like("CTRL_calf_fk" + S, "calf" + S, "CTRL_thigh_fk" + S, "FK" + S.upper())
        like("CTRL_foot_fk" + S, "foot" + S, "CTRL_calf_fk" + S, "FK" + S.upper())
        like("CTRL_toe_fk" + S, "ball" + S, "CTRL_foot_fk" + S, "FK" + S.upper())
        like("MCH_thigh_ik" + S, "thigh" + S, "ORG_pelvis")
        like("MCH_calf_ik" + S, "calf" + S, "MCH_thigh_ik" + S)
        B.bone("CTRL_foot_ik" + S, ft, ft + V(0, -0.14, 0), UP, "CTRL_root", "Leg" + S.upper())
        heel = V(ft.x, ft.y + 0.050, 0.0)
        toe = V(bl.x, te.y - 0.01, 0.0)
        ballp = V(bl.x, bl.y, 0.0)
        B.bone("MCH_heel" + S, heel, heel + V(0.05, 0, 0), UP, "CTRL_foot_ik" + S)
        B.bone("MCH_toepivot" + S, toe, toe + V(0.05, 0, 0), UP, "MCH_heel" + S)
        B.bone("MCH_ballpivot" + S, ballp, ballp + V(0.05, 0, 0), UP, "MCH_toepivot" + S)
        B.bone("MCH_ankle" + S, ft, ft + V(0, 0, 0.05), FRONT, "MCH_ballpivot" + S)
        like("MCH_foot_ik" + S, "foot" + S, "MCH_ballpivot" + S)
        like("MCH_toe_ik" + S, "ball" + S, "MCH_toepivot" + S)
        kp = ca + V(sx * 0.03, -0.55, 0)
        B.bone("CTRL_knee_pole" + S, kp, kp + V(0, 0, 0.05), FRONT, "CTRL_root", "Leg" + S.upper())
        like("ORG_thigh" + S, "thigh" + S, "ORG_pelvis")
        like("ORG_calf" + S, "calf" + S, "ORG_thigh" + S)
        like("ORG_foot" + S, "foot" + S, "ORG_calf" + S)
        like("ORG_ball" + S, "ball" + S, "ORG_foot" + S)
        like("ORG_thigh_twist" + S, "thigh_twist" + S, "ORG_thigh" + S)
        like("CTRL_corr_knee" + S, "knee_half" + S, "ORG_thigh" + S, "Correctives")
        like("ORG_knee_half" + S, "knee_half" + S, "CTRL_corr_knee" + S)
        like("CTRL_corr_hip" + S, "hip_half" + S, "ORG_pelvis", "Correctives")
        like("ORG_hip_half" + S, "hip_half" + S, "CTRL_corr_hip" + S)

    # ---- props
    like("CTRL_cell", "cell_r", "ORG_lowerarm_twist_r", "Props")
    like("ORG_cell_r", "cell_r", "CTRL_cell")
    like("CTRL_blade", "blade_r", "ORG_lowerarm_twist_r", "Props")
    like("MCH_blade", "blade_r", "CTRL_blade")
    like("ORG_blade_r", "blade_r", "MCH_blade")
    like("CTRL_beacon", "beacon", "ORG_pelvis", "Props")
    like("ORG_beacon", "beacon", "CTRL_beacon")
    # grips: rest places the prop in the left palm; animation offsets them for exact contact
    hd = J["hand"]
    fdir = (J["hand"] - J["lowerarm"]).normalized()
    grip = hd + fdir * 0.070 + V(-0.012, -0.006, -0.028)
    B.bone("CTRL_grip_l", grip, grip + V(0, -0.05, 0), UP, "ORG_hand_l", "Props")
    for prop, src in (("cell", "cell_r"), ("beacon", "beacon")):
        _, _, head, tail, zref, _ = D[src]
        B.bone("MCH_%s_hand" % prop, head, tail, zref, "CTRL_grip_l")
        B.bone("MCH_%s_world" % prop, head, tail, zref, "CTRL_root")
    B.bone("CTRL_cell_world", J["root"] + V(0, -0.3, 0.02), V(0, -0.35, 0.02), UP, "CTRL_root", "Props")
    B.bone("CTRL_beacon_world", V(0.05, -0.45, 0.025), V(0.05, -0.45, 0.075), FRONT, "CTRL_root", "Props")
    bpy.ops.object.mode_set(mode="OBJECT")
    _collections(ob, B.coll)
    _setup_pose(ob)
    return ob


def _collections(ob, coll_of):
    colls = {}
    for bname, cname in coll_of.items():
        c = colls.get(cname)
        if c is None:
            c = colls[cname] = ob.data.collections.new(cname)
        c.assign(ob.data.bones[bname])
    for cname, c in colls.items():
        c.is_visible = cname not in ("Mechanism", "FKL", "FKR", "Correctives")


# ------------------------------------------------------------------ constraints / drivers
def _copy(pb, target, tbone, influence=None, kind="COPY_TRANSFORMS", local=False, mix=None):
    c = pb.constraints.new(kind)
    c.target = target
    c.subtarget = tbone
    if local:
        c.target_space = "LOCAL"
        c.owner_space = "LOCAL"
    if mix and hasattr(c, "mix_mode"):
        c.mix_mode = mix
    if influence is not None:
        c.influence = influence
    return c


def add_driver(owner, path, expr, variables, index=-1, ident=None):
    fc = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    drv = fc.driver
    drv.type = "SCRIPTED"
    for name, kind, spec in variables:
        var = drv.variables.new()
        var.name = name
        if kind == "prop":
            var.type = "SINGLE_PROP"
            tg = var.targets[0]
            tg.id_type = "OBJECT"
            tg.id = spec[0]
            tg.data_path = 'pose.bones["%s"]["%s"]' % (spec[1], spec[2])
        elif kind == "twist":
            var.type = "TRANSFORMS"
            tg = var.targets[0]
            tg.id = spec[0]
            tg.bone_target = spec[1]
            tg.transform_type = "ROT_Y"
            tg.transform_space = "LOCAL_SPACE"
            tg.rotation_mode = "SWING_TWIST_Y"
        elif kind == "eye_rot":
            var.type = "TRANSFORMS"
            tg = var.targets[0]
            tg.id = spec[0]
            tg.bone_target = spec[1]
            tg.transform_type = "ROT_X"
            tg.transform_space = "LOCAL_SPACE"
            tg.rotation_mode = "XYZ"
    drv.expression = expr
    return fc


def custom_prop(pb, name, default=0.0, lo=0.0, hi=1.0, desc=""):
    pb[name] = float(default)
    ui = pb.id_properties_ui(name)
    ui.update(min=lo, max=hi, soft_min=lo, soft_max=hi, default=float(default), description=desc)


def pole_angle(base, ik, pole_pos):
    """Pole angle that keeps the rest pose (bones given as data bones)."""
    pole_normal = (ik.tail_local - base.head_local).cross(pole_pos - base.head_local)
    projected = pole_normal.cross(base.tail_local - base.head_local)
    x_axis = base.matrix_local.to_3x3().col[0]
    ang = x_axis.angle(projected)
    if x_axis.cross(projected).angle((base.tail_local - base.head_local)) < math.pi / 2:
        ang = -ang
    return ang


def _setup_pose(ob):
    pb = ob.pose.bones
    for b in pb:
        b.rotation_mode = "QUATERNION"
    for b in ("CTRL_face", "CTRL_hand_l", "CTRL_hand_r"):
        pb[b].lock_location = (True,) * 3
        pb[b].lock_rotation = (True,) * 3
        pb[b].lock_scale = (True,) * 3

    face = pb["CTRL_face"]
    for name in FACE_PROPS:
        custom_prop(face, name, 0.0, 0.0, 1.0, "facial control")
    for name in EYE_PROPS[:4]:
        custom_prop(face, name, 0.0, -35.0, 35.0, "eye rotation in degrees (+yaw = character left, +pitch = down)")
    custom_prop(face, "look_target", 0.0, 0.0, 1.0, "eyes track CTRL_look")
    custom_prop(pb["CTRL_head"], "look_at", 0.0, 0.0, 1.0, "head tracks CTRL_look")

    for side in SIDES:
        S = "_" + side
        hand = pb["CTRL_hand" + S]
        custom_prop(hand, "ik_fk", 1.0, 0.0, 1.0, "arm: 0 = FK, 1 = IK")
        for n in HAND_PROPS[1:-2]:
            custom_prop(hand, n, 0.0, -0.5, 1.2, "finger curl")
        custom_prop(hand, "spread", 0.0, -1.0, 1.0, "finger spread")
        custom_prop(hand, "thumb_out", 0.0, -1.0, 1.0, "thumb abduction")
        foot = pb["CTRL_foot_ik" + S]
        custom_prop(foot, "ik_fk", 1.0, 0.0, 1.0, "leg: 0 = FK, 1 = IK")
        custom_prop(foot, "roll", 0.0, -60.0, 90.0, "foot roll in degrees: <0 heel, 0..40 ball, >40 toe tip")
        custom_prop(foot, "heel_twist", 0.0, -60.0, 60.0, "pivot about the heel (degrees)")
        custom_prop(foot, "toe_twist", 0.0, -60.0, 60.0, "pivot about the toe (degrees)")
        custom_prop(foot, "toe_bend", 0.0, -90.0, 90.0, "toe joint bend (degrees, + = toes up)")

        # IK chains
        for upper, lower, target, pole, key in (("MCH_upperarm_ik", "MCH_lowerarm_ik", "CTRL_hand_ik", "CTRL_elbow_pole", "arm"),
                                                ("MCH_thigh_ik", "MCH_calf_ik", "MCH_ankle", "CTRL_knee_pole", "leg")):
            c = pb[lower + S].constraints.new("IK")
            c.target = ob
            c.subtarget = target + S
            c.pole_target = ob
            c.pole_subtarget = pole + S
            c.chain_count = 2
            c.use_stretch = False
            c.iterations = 500
            c.pole_angle = pole_angle(ob.data.bones[upper + S], ob.data.bones[lower + S],
                                      ob.data.bones[pole + S].head_local)
        _copy(pb["MCH_hand_ik" + S], ob, "CTRL_hand_ik" + S, kind="COPY_ROTATION")

        # FK / IK blend into ORG
        def blend(org, fk, ik, prop_bone, prop="ik_fk"):
            _copy(pb[org + S], ob, fk + S)
            c = _copy(pb[org + S], ob, ik + S)
            add_driver(c, "influence", "v", [("v", "prop", (ob, prop_bone + S, prop))])

        blend("ORG_upperarm", "CTRL_upperarm_fk", "MCH_upperarm_ik", "CTRL_hand")
        blend("ORG_lowerarm", "CTRL_lowerarm_fk", "MCH_lowerarm_ik", "CTRL_hand")
        blend("ORG_hand", "CTRL_hand_fk", "MCH_hand_ik", "CTRL_hand")
        blend("ORG_thigh", "CTRL_thigh_fk", "MCH_thigh_ik", "CTRL_foot_ik")
        blend("ORG_calf", "CTRL_calf_fk", "MCH_calf_ik", "CTRL_foot_ik")
        blend("ORG_foot", "CTRL_foot_fk", "MCH_foot_ik", "CTRL_foot_ik")
        blend("ORG_ball", "CTRL_toe_fk", "MCH_toe_ik", "CTRL_foot_ik")

        # reverse foot
        def pivot(name, expr_x, twist=None):
            b = pb[name + S]
            b.rotation_mode = "XYZ"
            add_driver(b, "rotation_euler", expr_x, [("r", "prop", (ob, "CTRL_foot_ik" + S, "roll"))], index=1)
            if twist:
                add_driver(b, "rotation_euler", "t*0.0174533",
                           [("t", "prop", (ob, "CTRL_foot_ik" + S, twist))], index=2)

        pivot("MCH_heel", "min(r,0)*0.0174533", "heel_twist")
        pivot("MCH_toepivot", "max(r-40,0)*0.0174533", "toe_twist")
        pivot("MCH_ballpivot", "min(max(r,0),40)*0.0174533")
        toe = pb["MCH_toe_ik" + S]
        toe.rotation_mode = "XYZ"
        add_driver(toe, "rotation_euler", "b*0.0174533", [("b", "prop", (ob, "CTRL_foot_ik" + S, "toe_bend"))],
                   index=0)

        # twist bones
        for bone_name, source, factor in (("ORG_lowerarm_twist", "ORG_hand", 0.55),
                                          ("ORG_upperarm_twist", "ORG_upperarm", -0.55),
                                          ("ORG_thigh_twist", "ORG_thigh", -0.45)):
            b = pb[bone_name + S]
            b.rotation_mode = "XYZ"
            # sin() follows the twist closely for small angles and stays continuous across +-180 degrees
            add_driver(b, "rotation_euler", "sin(t)*%.3f" % factor, [("t", "twist", (ob, source + S))], index=1)
        # half-angle correctives: half of the child's swing (swing only, so it never flips when the
        # limb approaches 180 degrees from the rest pose)
        for half, source in (("ORG_elbow_half", "ORG_lowerarm"), ("ORG_knee_half", "ORG_calf"),
                             ("ORG_shoulder_half", "ORG_upperarm"), ("ORG_hip_half", "ORG_thigh")):
            c = pb[half + S].constraints.new("DAMPED_TRACK")
            c.target = ob
            c.subtarget = source + S
            c.head_tail = 1.0
            c.track_axis = "TRACK_Y"
            c.influence = 0.5

        # knee volume corrective: push the half bone out as the knee folds
        half = pb["ORG_knee_half" + S]
        fc = half.driver_add("location", 2)
        drv = fc.driver
        drv.type = "SCRIPTED"
        var = drv.variables.new()
        var.name = "a"
        var.type = "ROTATION_DIFF"
        var.targets[0].id = ob
        var.targets[0].bone_target = "ORG_thigh" + S
        var.targets[1].id = ob
        var.targets[1].bone_target = "ORG_calf" + S
        drv.expression = "%.4f*max(0,a-%.2f)" % (KNEE_PUSH, KNEE_START)

        # fingers: curl and spread
        sgn = 1.0 if side == "l" else -1.0
        for fn in FINGERS:
            for i in (1, 2, 3):
                b = pb["MCH_curl_%s_0%d%s" % (fn, i, S)]
                b.rotation_mode = "XYZ"
                curl_vars = [("a", "prop", (ob, "CTRL_hand" + S, "curl")),
                             ("c", "prop", (ob, "CTRL_hand" + S, "curl_" + fn))]
                if fn == "thumb":
                    deg = (18, 40, 52)[i - 1]
                else:
                    deg = (68, 88, 62)[i - 1]
                add_driver(b, "rotation_euler", "(a+c)*%.5f" % (deg * DEG), curl_vars, index=0)
                if i == 1:
                    if fn == "thumb":
                        add_driver(b, "rotation_euler", "(o*0.5-(a+c)*0.30)*%.3f" % sgn,
                                   [("o", "prop", (ob, "CTRL_hand" + S, "thumb_out")),
                                    ("a", "prop", (ob, "CTRL_hand" + S, "curl")),
                                    ("c", "prop", (ob, "CTRL_hand" + S, "curl_thumb"))], index=2)
                    else:
                        k = {"index": 0.16, "middle": 0.02, "ring": -0.12, "pinky": -0.26}[fn]
                        add_driver(b, "rotation_euler", "s*%.4f" % (k * sgn),
                                   [("s", "prop", (ob, "CTRL_hand" + S, "spread"))], index=2)

    # head look-at and eyes
    c = pb["MCH_head"].constraints.new("DAMPED_TRACK")
    c.target = ob
    c.subtarget = "CTRL_look"
    c.track_axis = "TRACK_Z"
    add_driver(c, "influence", "v", [("v", "prop", (ob, "CTRL_head", "look_at"))])
    _copy(pb["ORG_head"], ob, "MCH_head")
    for side in SIDES:
        t = pb["MCH_eye_track_" + side]
        c = t.constraints.new("DAMPED_TRACK")
        c.target = ob
        c.subtarget = "CTRL_look"
        c.track_axis = "TRACK_Y"
        add_driver(c, "influence", "v", [("v", "prop", (ob, "CTRL_face", "look_target"))])
        S = side.upper()
        e = pb["ORG_eye_" + side]
        e.rotation_mode = "XYZ"
        # eye bones point forward (-Y) with Z up: X = -character X, so pitch down is a negative X rotation
        add_driver(e, "rotation_euler", "p*%.6f" % (-DEG),
                   [("p", "prop", (ob, "CTRL_face", "eye_pitch_" + S))], index=0)
        add_driver(e, "rotation_euler", "y*%.6f" % DEG,
                   [("y", "prop", (ob, "CTRL_face", "eye_yaw_" + S))], index=2)
        # the lids follow whatever turns the eyeball: the sliders, the eye control or the look target
        _copy(pb["MCH_eye_rel_" + side], ob, "ORG_eye_" + side, kind="COPY_ROTATION")

    # jaw from the face controls
    jaw = pb["ORG_jaw"]
    jaw.rotation_mode = "XYZ"
    terms, variables = face_expression(ob, "jawOpen")
    add_driver(jaw, "rotation_euler", "(%s)*%.5f" % (terms, -mg_morphs.JAW_DEGREES * DEG), variables, index=0)
    # tongue follows jaw bone; its shapes are morphs

    # blade folding
    blade = pb["MCH_blade"]
    blade.rotation_mode = "XYZ"
    custom_prop(pb["CTRL_blade"], "deploy", 0.0, 0.0, 1.0, "0 folded along the forearm, 1 extended")
    add_driver(blade, "rotation_euler", "d*%.5f" % math.pi, [("d", "prop", (ob, "CTRL_blade", "deploy"))], index=0)

    # cell and beacon hand-over
    custom_prop(pb["CTRL_cell"], "hold", 0.0, 0.0, 1.0, "cell held by the left hand")
    custom_prop(pb["CTRL_cell"], "place", 0.0, 0.0, 1.0, "cell stays at CTRL_cell_world")
    custom_prop(pb["CTRL_beacon"], "hold", 0.0, 0.0, 1.0, "beacon held by the left hand")
    custom_prop(pb["CTRL_beacon"], "place", 0.0, 0.0, 1.0, "beacon stays at CTRL_beacon_world")
    _copy(pb["MCH_cell_world"], ob, "CTRL_cell_world", kind="COPY_TRANSFORMS")
    _copy(pb["MCH_beacon_world"], ob, "CTRL_beacon_world", kind="COPY_TRANSFORMS")
    for prop, org, ctrl in (("cell", "ORG_cell_r", "CTRL_cell"), ("beacon", "ORG_beacon", "CTRL_beacon")):
        c = _copy(pb[org], ob, "MCH_%s_hand" % prop)
        add_driver(c, "influence", "v", [("v", "prop", (ob, ctrl, "hold"))])
        c = _copy(pb[org], ob, "MCH_%s_world" % prop)
        add_driver(c, "influence", "v", [("v", "prop", (ob, ctrl, "place"))])


def face_expression(rig, target):
    """Simple driver expression combining the direct control with visemes and expressions."""
    terms = ["a"]
    variables = [("a", "prop", (rig, "CTRL_face", target))]
    k = 0
    for table in (mg_morphs.VISEMES, mg_morphs.EXPRESSIONS):
        for name, weights in table.items():
            w = weights.get(target, 0.0)
            if w:
                var = "v%d" % k
                k += 1
                terms.append("%s*%.3f" % (var, w))
                variables.append((var, "prop", (rig, "CTRL_face", name)))
    extra = ""
    if target in ("lidDown_L", "lidDown_R", "lidUp_L", "lidUp_R"):
        variables.append(("p", "eye_rot", (rig, "MCH_eye_rel_" + target[-1].lower())))  # radians, - = down
        per_radian = 0.034 / DEG if "Down" in target else 0.040 / DEG
        terms.append("max(%sp,0)*%.5f" % ("-" if "Down" in target else "", per_radian))
    return "min(1,max(0,%s))" % "+".join(terms), variables


def drive_shape_keys(mesh_ob, rig):
    for kb in mesh_ob.data.shape_keys.key_blocks[1:]:
        expr, variables = face_expression(rig, kb.name)
        add_driver(kb, "value", expr, variables)


def constrain_deform(deform, rig):
    """Every export bone copies its ORG bone."""
    for pb in deform.pose.bones:
        pb.rotation_mode = "QUATERNION"
        src = "CTRL_root" if pb.name == "root" else "ORG_" + pb.name
        if src not in rig.pose.bones:
            raise KeyError("no control bone for " + pb.name)
        c = _copy(pb, rig, src)
        c.name = "follow_rig"


def widgets(rig, collection):
    """Simple wire shapes for the animator controls."""
    def mesh(name, verts, edges):
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, edges, [])
        ob = bpy.data.objects.new(name, me)
        collection.objects.link(ob)
        ob.hide_viewport = True
        ob.hide_render = True
        return ob

    n = 24
    circle = mesh("WGT_circle", [(math.cos(2 * math.pi * i / n), 0, math.sin(2 * math.pi * i / n)) for i in range(n)],
                  [(i, (i + 1) % n) for i in range(n)])
    cube_v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    cube_e = [(a, b) for a in range(8) for b in range(a + 1, 8)
              if sum(abs(cube_v[a][k] - cube_v[b][k]) for k in range(3)) == 2]
    cube = mesh("WGT_cube", cube_v, cube_e)
    diamond = mesh("WGT_diamond", [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)],
                   [(0, 2), (2, 1), (1, 3), (3, 0), (0, 4), (4, 1), (1, 5), (5, 0), (2, 4), (4, 3), (3, 5), (5, 2)])
    for pb in rig.pose.bones:
        if not pb.name.startswith("CTRL_"):
            continue
        L = max(pb.bone.length, 0.02)
        shape, scale = circle, 0.35
        if "pole" in pb.name or pb.name == "CTRL_look":
            shape, scale = diamond, 0.6
        elif "_ik" in pb.name or pb.name in ("CTRL_face", "CTRL_hand_l", "CTRL_hand_r", "CTRL_cell", "CTRL_beacon",
                                             "CTRL_blade", "CTRL_grip_l") or "_world" in pb.name:
            shape, scale = cube, 0.30
        if pb.name == "CTRL_root":
            scale = 1.2
        elif pb.name == "CTRL_pelvis":
            scale = 1.4
        elif pb.name.startswith(("CTRL_spine", "CTRL_hips")):
            scale = 1.1
        pb.custom_shape = shape
        pb.custom_shape_scale_xyz = (scale, scale, scale)
        pb.use_custom_shape_bone_size = True
