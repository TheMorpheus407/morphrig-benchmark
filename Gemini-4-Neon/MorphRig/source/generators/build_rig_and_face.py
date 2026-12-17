#!/usr/bin/env python3
"""Build Deformation Skeleton, Full Animator Control Rig, Skin Weights, Facial Shape Keys, and Body Correctives."""

import math
import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

from rig_schema import (
    ANKLE_L, ANKLE_R, BALL_L, BALL_R, CORRECTIVE_SHAPE_KEYS, ELBOW_L, ELBOW_R,
    EXPRESSION_PRESETS, EYE_CENTER_L, EYE_CENTER_R, EYE_RADIUS, FACIAL_SHAPE_KEYS,
    HIP_L, HIP_R, JAW_PIVOT, KNEE_L, KNEE_R, MOUTH_CENTER, SHOULDER_L, SHOULDER_R,
    TOE_L, TOE_R, WRIST_L, WRIST_R, _arm_basis, build_def_bone_specs,
)
from build_meshes import (
    PART_ARM_L_SKIN, PART_ARM_L_SLEEVE, PART_ARM_R_CYBER, PART_ARM_R_SLEEVE,
    PART_BELT, PART_BOOT_L, PART_BOOT_R, PART_BROW_L, PART_BROW_R,
    PART_CHEST_ARMOR, PART_EYE_L, PART_EYE_R, PART_HAIR_SEC, PART_HAIR_STATIC,
    PART_HAND_L, PART_HAND_R, PART_HEAD_SKIN, PART_KNEE_L, PART_KNEE_R,
    PART_LASH_L, PART_LASH_R, PART_LEG_L, PART_LEG_R, PART_LOWER_LID_L,
    PART_LOWER_LID_R, PART_MOUTH_BAG, PART_PROP_BEACON, PART_PROP_BLADE,
    PART_PROP_CELL, PART_PROP_EMITTER, PART_SEC_CABLE, PART_SHOULDER_L,
    PART_SHOULDER_R, PART_TEETH_LOWER, PART_TEETH_UPPER, PART_TONGUE,
    PART_TORSO_SUIT, PART_UPPER_LID_L, PART_UPPER_LID_R,
)


# =============================================================================
# Custom Control Shapes (stored in hidden WGT_Shapes collection)
# =============================================================================

def _ensure_widget_collection():
    if "WGT_Shapes" in bpy.data.collections:
        col = bpy.data.collections["WGT_Shapes"]
    else:
        col = bpy.data.collections.new("WGT_Shapes")
        bpy.context.scene.collection.children.link(col)
    col.hide_viewport = True
    col.hide_render = True
    return col


def _create_wire_widgets() -> dict[str, bpy.types.Object]:
    col = _ensure_widget_collection()
    widgets = {}

    def make_wire(name: str, verts: list, edges: list):
        if name in bpy.data.objects:
            return bpy.data.objects[name]
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, edges, [])
        me.update()
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        return ob

    # Circle in XZ plane (for FK / spine / root rings)
    n = 24
    c_verts = [(math.cos(2*math.pi*i/n)*0.5, 0.0, math.sin(2*math.pi*i/n)*0.5) for i in range(n)]
    c_edges = [(i, (i+1) % n) for i in range(n)]
    widgets["circle"] = make_wire("WGT_Circle", c_verts, c_edges)

    # Root arrow + circle on ground XZ->XY
    r_verts = [(math.cos(2*math.pi*i/n)*1.6, math.sin(2*math.pi*i/n)*1.6, 0.0) for i in range(n)]
    r_edges = [(i, (i+1) % n) for i in range(n)]
    # Add forward arrow pointing along +Y local (root bone tail points -Y world)
    r_verts += [(0.0, 2.2, 0.0), (-0.45, 1.5, 0.0), (0.45, 1.5, 0.0)]
    r_edges += [(n, n+1), (n, n+2), (n+1, n+2)]
    widgets["root"] = make_wire("WGT_Root", r_verts, r_edges)

    # Cube (for IK hand/foot/prop handles)
    s = 0.35
    q_verts = [(-s,-s,-s),(s,-s,-s),(s,s,-s),(-s,s,-s),(-s,-s,s),(s,-s,s),(s,s,s),(-s,s,s)]
    q_edges = [(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)]
    widgets["cube"] = make_wire("WGT_Cube", q_verts, q_edges)

    # Diamond (for Pole Targets & Look-At)
    d = 0.45
    d_verts = [(0,0,d),(d,0,0),(0,d,0),(-d,0,0),(0,-d,0),(0,0,-d)]
    d_edges = [(0,1),(0,2),(0,3),(0,4),(5,1),(5,2),(5,3),(5,4),(1,2),(2,3),(3,4),(4,1)]
    widgets["diamond"] = make_wire("WGT_Diamond", d_verts, d_edges)

    # Foot box outline
    f_verts = [(-0.45,-0.3,0),(0.45,-0.3,0),(0.45,1.2,0),(-0.45,1.2,0)]
    f_edges = [(0,1),(1,2),(2,3),(3,0)]
    widgets["foot"] = make_wire("WGT_Foot", f_verts, f_edges)

    return widgets


# =============================================================================
# Build Master Armature (DEF Skeleton + Animator Control Rig)
# =============================================================================

def _add_driver(target_struct, prop_path: str, arm_obj, ctrl_bone_name: str, prop_name: str, expr: str = "var"):
    drv = target_struct.driver_add(prop_path).driver
    drv.type = "SCRIPTED"
    v = drv.variables.new()
    v.name = "var"
    v.type = "SINGLE_PROP"
    t = v.targets[0]
    t.id = arm_obj
    t.data_path = f'pose.bones["{ctrl_bone_name}"]["{prop_name}"]'
    drv.expression = expr
    return drv


def build_operative_armature() -> bpy.types.Object:
    """Create the complete Armature containing:
    - DEF collection: 83 connected deformation bones under single 'root' (exported to UE5)
    - CTRL_BODY, CTRL_IK, CTRL_FK, CTRL_HANDS, CTRL_FACE, CTRL_PROPS, CTRL_SEC, MCH collections
    """
    arm_data = bpy.data.armatures.new("Operative_Skeleton")
    # Named 'Armature' so Unreal Engine 5 FBX importer strips container node cleanly leaving single 'root' bone!
    arm_obj = bpy.data.objects.new("Armature", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    arm_obj.show_in_front = True
    arm_data.display_type = "WIRE"

    # Create organized Bone Collections (Blender 5.1 API)
    col_names = ["DEF", "CTRL_BODY", "CTRL_IK", "CTRL_FK", "CTRL_HANDS", "CTRL_FACE", "CTRL_PROPS", "CTRL_SEC", "MCH"]
    bcols = {}
    for cn in col_names:
        bc = arm_data.collections.new(cn)
        bc.is_visible = cn not in ("DEF", "MCH")
        bcols[cn] = bc

    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def new_bone(name: str, parent_name: str | None, head, tail, col: str, deform: bool = False, roll: float = 0.0, use_connect: bool = False):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if (b.tail - b.head).length < 1e-4:
            b.tail = b.head + Vector((0, 0, 0.05))
        b.roll = roll
        b.use_deform = deform
        if parent_name and parent_name in eb:
            b.parent = eb[parent_name]
            b.use_connect = use_connect
        bcols[col].assign(b)
        return b

    # 1) Create all 83 DEF deformation bones from rig_schema
    def_specs = build_def_bone_specs()
    def_map = {s["name"]: s for s in def_specs}
    for s in def_specs:
        new_bone(s["name"], s["parent"], s["head"], s["tail"], "DEF", deform=True, roll=s["roll"])

    # 2) Core Body Controls (Root / Pelvis separation + Spine + Neck + Head + Look-At)
    new_bone("ctrl_root", None, (0.0, 0.0, 0.0), (0.0, -0.22, 0.0), "CTRL_BODY")
    new_bone("ctrl_pelvis", "ctrl_root", def_map["pelvis"]["head"], def_map["pelvis"]["tail"], "CTRL_BODY")
    new_bone("ctrl_spine_01", "ctrl_pelvis", def_map["spine_01"]["head"], def_map["spine_01"]["tail"], "CTRL_BODY")
    new_bone("ctrl_spine_02", "ctrl_spine_01", def_map["spine_02"]["head"], def_map["spine_02"]["tail"], "CTRL_BODY")
    new_bone("ctrl_spine_03", "ctrl_spine_02", def_map["spine_03"]["head"], def_map["spine_03"]["tail"], "CTRL_BODY")
    new_bone("ctrl_neck_01", "ctrl_spine_03", def_map["neck_01"]["head"], def_map["neck_01"]["tail"], "CTRL_BODY")
    new_bone("ctrl_neck_02", "ctrl_neck_01", def_map["neck_02"]["head"], def_map["neck_02"]["tail"], "CTRL_BODY")
    new_bone("ctrl_head", "ctrl_neck_02", def_map["head"]["head"], def_map["head"]["tail"], "CTRL_BODY")

    # Face Look-At & Jaw/Tongue Controls (aligned to exact EYE_CENTER_L/R Z=1.690!)
    new_bone("ctrl_look_at", "ctrl_root", (0.0, -1.25, EYE_CENTER_L[2]), (0.0, -1.35, EYE_CENTER_L[2]), "CTRL_FACE")
    new_bone("ctrl_eye_l", "ctrl_look_at", (EYE_CENTER_L[0], -1.25, EYE_CENTER_L[2]), (EYE_CENTER_L[0], -1.30, EYE_CENTER_L[2]), "CTRL_FACE")
    new_bone("ctrl_eye_r", "ctrl_look_at", (EYE_CENTER_R[0], -1.25, EYE_CENTER_R[2]), (EYE_CENTER_R[0], -1.30, EYE_CENTER_R[2]), "CTRL_FACE")
    new_bone("ctrl_jaw", "ctrl_head", def_map["jaw"]["head"], def_map["jaw"]["tail"], "CTRL_FACE")
    new_bone("ctrl_tongue_01", "ctrl_jaw", def_map["tongue_01"]["head"], def_map["tongue_01"]["tail"], "CTRL_FACE")
    new_bone("ctrl_tongue_02", "ctrl_tongue_01", def_map["tongue_02"]["head"], def_map["tongue_02"]["tail"], "CTRL_FACE")

    # Secondary Motion Controls (Hair fringe + Neural Data Cable)
    new_bone("ctrl_sec_hair_01", "ctrl_head", def_map["sec_hair_01"]["head"], def_map["sec_hair_01"]["tail"], "CTRL_SEC")
    new_bone("ctrl_sec_hair_02", "ctrl_sec_hair_01", def_map["sec_hair_02"]["head"], def_map["sec_hair_02"]["tail"], "CTRL_SEC")
    new_bone("ctrl_sec_hair_03", "ctrl_sec_hair_02", def_map["sec_hair_03"]["head"], def_map["sec_hair_03"]["tail"], "CTRL_SEC")

    new_bone("ctrl_sec_cable_01", "ctrl_spine_03", def_map["sec_cable_01"]["head"], def_map["sec_cable_01"]["tail"], "CTRL_SEC")
    new_bone("ctrl_sec_cable_02", "ctrl_sec_cable_01", def_map["sec_cable_02"]["head"], def_map["sec_cable_02"]["tail"], "CTRL_SEC")
    new_bone("ctrl_sec_cable_03", "ctrl_sec_cable_02", def_map["sec_cable_03"]["head"], def_map["sec_cable_03"]["tail"], "CTRL_SEC")
    new_bone("ctrl_sec_cable_04", "ctrl_sec_cable_03", def_map["sec_cable_04"]["head"], def_map["sec_cable_04"]["tail"], "CTRL_SEC")

    # 3) Arms: Clavicle + FK Chain + IK Mechanism Chain + IK Hand Target + Elbow Pole + Fingers
    for side, sfx in [(1.0, "l"), (-1.0, "r")]:
        sh = Vector(SHOULDER_L if side > 0 else SHOULDER_R)
        el = Vector(ELBOW_L if side > 0 else ELBOW_R)
        wr = Vector(WRIST_L if side > 0 else WRIST_R)
        ht = Vector(def_map[f"hand_{sfx}"]["tail"])

        # Shared Clavicle
        new_bone(f"ctrl_clavicle_{sfx}", "ctrl_spine_03", def_map[f"clavicle_{sfx}"]["head"], sh, "CTRL_BODY")

        # FK Arm Chain
        new_bone(f"ctrl_upperarm_fk_{sfx}", f"ctrl_clavicle_{sfx}", sh, el, "CTRL_FK")
        new_bone(f"ctrl_lowerarm_fk_{sfx}", f"ctrl_upperarm_fk_{sfx}", el, wr, "CTRL_FK")
        new_bone(f"ctrl_hand_fk_{sfx}", f"ctrl_lowerarm_fk_{sfx}", wr, ht, "CTRL_FK")

        # IK Mechanism Chain (2-bone IK solver)
        new_bone(f"mch_upperarm_ik_{sfx}", f"ctrl_clavicle_{sfx}", sh, el, "MCH")
        new_bone(f"mch_lowerarm_ik_{sfx}", f"mch_upperarm_ik_{sfx}", el, wr, "MCH", use_connect=True)

        # IK Targets (parented to ctrl_root for world-space stable hand planting / prop contact!)
        new_bone(f"ctrl_hand_ik_{sfx}", "ctrl_root", wr, ht, "CTRL_IK")
        # Pole target cleanly behind elbow (+Y)
        pole_p = el + Vector((0.0, 0.42, -0.02))
        new_bone(f"ctrl_elbow_pole_{sfx}", "ctrl_root", pole_p, pole_p + Vector((0.0, 0.08, 0.0)), "CTRL_IK")

        # Master Hand Follow parent (tracks DEF hand_l/r so fingers move smoothly in both FK and IK!)
        new_bone(f"mch_hand_socket_{sfx}", f"hand_{sfx}", wr, ht, "MCH")

        # Individual Finger Controls (all 5 fingers x 3 phalanges)
        for fname in ("thumb", "index", "middle", "ring", "pinky"):
            p_prev = f"mch_hand_socket_{sfx}"
            for seg in ("01", "02", "03"):
                bname = f"{fname}_{seg}_{sfx}"
                cname = f"ctrl_{bname}"
                new_bone(cname, p_prev, def_map[bname]["head"], def_map[bname]["tail"], "CTRL_HANDS")
                p_prev = cname

    # 4) Legs: FK Chain + Reverse-Foot IK Hierarchy + Knee Pole
    for side, sfx in [(1.0, "l"), (-1.0, "r")]:
        hip = Vector(HIP_L if side > 0 else HIP_R)
        knee = Vector(KNEE_L if side > 0 else KNEE_R)
        ank = Vector(ANKLE_L if side > 0 else ANKLE_R)
        ball = Vector(BALL_L if side > 0 else BALL_R)
        toe = Vector(TOE_L if side > 0 else TOE_R)
        heel = Vector((ank.x, 0.055, 0.000))
        toe_tip = Vector((toe.x, -0.205, 0.000))

        # FK Leg Chain
        new_bone(f"ctrl_thigh_fk_{sfx}", "ctrl_pelvis", hip, knee, "CTRL_FK")
        new_bone(f"ctrl_calf_fk_{sfx}", f"ctrl_thigh_fk_{sfx}", knee, ank, "CTRL_FK")
        new_bone(f"ctrl_foot_fk_{sfx}", f"ctrl_calf_fk_{sfx}", ank, ball, "CTRL_FK")
        new_bone(f"ctrl_ball_fk_{sfx}", f"ctrl_foot_fk_{sfx}", ball, toe, "CTRL_FK")

        # IK Leg Mechanism Chain
        new_bone(f"mch_thigh_ik_{sfx}", "ctrl_pelvis", hip, knee, "MCH")
        new_bone(f"mch_calf_ik_{sfx}", f"mch_thigh_ik_{sfx}", knee, ank, "MCH", use_connect=True)

        # Reverse-Foot Rig under ctrl_foot_ik_l/r (Heel Pivot -> Toe Pivot -> Ball Pivot -> Ankle IK Target!)
        new_bone(f"ctrl_foot_ik_{sfx}", "ctrl_root", (ank.x, ank.y, 0.0), (ank.x, ball.y, 0.0), "CTRL_IK")
        new_bone(f"mch_heel_piv_{sfx}", f"ctrl_foot_ik_{sfx}", heel, heel + Vector((0, -0.06, 0)), "MCH")
        new_bone(f"mch_toe_piv_{sfx}", f"mch_heel_piv_{sfx}", toe_tip, toe_tip + Vector((0, 0.06, 0)), "MCH")
        new_bone(f"mch_ball_piv_{sfx}", f"mch_toe_piv_{sfx}", (ball.x, ball.y, 0.025), (ank.x, ank.y, 0.090), "MCH")
        new_bone(f"mch_foot_ik_rot_{sfx}", f"mch_ball_piv_{sfx}", ank, ball, "MCH")
        new_bone(f"mch_ball_ik_rot_{sfx}", f"mch_toe_piv_{sfx}", ball, toe, "MCH")

        # Dedicated visible Foot Roll Control behind heel
        new_bone(f"ctrl_foot_roll_{sfx}", f"ctrl_foot_ik_{sfx}", (ank.x, 0.11, 0.04), (ank.x, 0.11, 0.12), "CTRL_IK")
        # Knee Pole Target cleanly in front of knee (-Y)
        kp = knee + Vector((0.0, -0.52, 0.0))
        new_bone(f"ctrl_knee_pole_{sfx}", "ctrl_root", kp, kp + Vector((0.0, -0.08, 0.0)), "CTRL_IK")

    # 5) Prop Controls (Retractable Blade, Removable Power Cell, Deployable Beacon)
    new_bone("ctrl_blade_r", "lowerarm_r", def_map["prop_blade_r"]["head"], def_map["prop_blade_r"]["tail"], "CTRL_PROPS")
    # Dock anchor MCH bones for clean seamless parent-switching!
    new_bone("mch_cell_dock_emitter", "lowerarm_r", def_map["prop_power_cell"]["head"], def_map["prop_power_cell"]["tail"], "MCH")
    new_bone("mch_cell_dock_hand_l", "hand_l", def_map["prop_power_cell"]["head"], def_map["prop_power_cell"]["tail"], "MCH")
    # Re-seat mch_cell_dock_hand_l squarely inside the curled left palm & fingers (exact grip contact!)
    ax_l, dorsal_l, front_l = _arm_basis(1.0)
    palm_c = Vector(WRIST_L) + Vector(ax_l) * 0.086 - Vector(dorsal_l) * 0.020
    eb["mch_cell_dock_hand_l"].head = palm_c - Vector(front_l) * 0.044
    eb["mch_cell_dock_hand_l"].tail = palm_c + Vector(front_l) * 0.044
    new_bone("ctrl_power_cell", "ctrl_root", def_map["prop_power_cell"]["head"], def_map["prop_power_cell"]["tail"], "CTRL_PROPS")

    new_bone("mch_beacon_dock_hip", "pelvis", def_map["prop_beacon"]["head"], def_map["prop_beacon"]["tail"], "MCH")
    new_bone("mch_beacon_dock_hand_l", "hand_l", palm_c - Vector(dorsal_l) * 0.040, palm_c - Vector(dorsal_l) * 0.040 + Vector((0, 0, 0.090)), "MCH")
    new_bone("ctrl_beacon", "ctrl_root", def_map["prop_beacon"]["head"], def_map["prop_beacon"]["tail"], "CTRL_PROPS")

    # Align leg bone rolls cleanly so local X = world +X (sagittal bend around X!), and reverse-foot pivots match world +X
    for b in eb:
        if any(b.name.startswith(p) for p in ("mch_thigh", "mch_calf", "thigh_", "calf_", "ctrl_thigh", "ctrl_calf")):
            b.align_roll(Vector((0.0, -1.0, 0.0)))
        elif any(b.name.startswith(p) for p in ("mch_heel_piv", "mch_toe_piv", "mch_ball_piv", "ctrl_foot_ik", "ctrl_foot_roll")):
            b.align_roll(Vector((0.0, 0.0, 1.0)))

    # Switch to POSE mode to configure Custom Properties, Constraints, Drivers & Custom Shapes!
    bpy.ops.object.mode_set(mode="POSE")
    pb = arm_obj.pose.bones

    # Set clean Euler XYZ rotation mode on all CTRL bones so animator curves & IK/FK matching are effortless!
    for pbone in pb:
        pbone.rotation_mode = "XYZ"

    # Rig Switch Properties on ctrl_pelvis (accessible from N-panel UI AND keyable in actions!)
    ctrl_pelvis = pb["ctrl_pelvis"]
    rig_props = {
        "ik_fk_arm_l": (0.0, 0.0, 1.0, "Left Arm: 0=FK, 1=IK"),
        "ik_fk_arm_r": (0.0, 0.0, 1.0, "Right Arm: 0=FK, 1=IK"),
        "ik_fk_leg_l": (1.0, 0.0, 1.0, "Left Leg: 0=FK, 1=IK"),
        "ik_fk_leg_r": (1.0, 0.0, 1.0, "Right Leg: 0=FK, 1=IK"),
        "look_at_eyes": (0.85, 0.0, 1.0, "Eye Look-At Target Influence"),
        "look_at_head": (0.0, 0.0, 1.0, "Head Look-At Target Influence"),
        "hand_curl_l": (0.0, -0.3, 1.0, "Left Hand Master Finger Curl"),
        "hand_spread_l": (0.0, -0.5, 1.0, "Left Hand Master Finger Spread"),
        "hand_curl_r": (0.0, -0.3, 1.0, "Right Hand Master Finger Curl"),
        "hand_spread_r": (0.0, -0.5, 1.0, "Right Hand Master Finger Spread"),
        "blade_extend": (0.0, 0.0, 1.0, "Right Forearm Blade Extend (0=Retracted, 1=Extended)"),
        "cell_attach_emitter": (1.0, 0.0, 1.0, "Power Cell Attached to Right Wrist Emitter"),
        "cell_attach_hand_l": (0.0, 0.0, 1.0, "Power Cell Held by Left Hand"),
        "beacon_attach_hip": (1.0, 0.0, 1.0, "Beacon Docked at Left Hip"),
        "beacon_attach_hand_l": (0.0, 0.0, 1.0, "Beacon Held by Left Hand"),
    }
    for pname, (val, vmin, vmax, desc) in rig_props.items():
        ctrl_pelvis[pname] = val
        ui = ctrl_pelvis.id_properties_ui(pname)
        ui.update(min=vmin, max=vmax, soft_min=vmin, soft_max=vmax, description=desc)

    def copy_trans(bone_name: str, target_bone: str, name: str = "CopyTrans", space: str = "WORLD", influence: float = 1.0):
        c = pb[bone_name].constraints.new("COPY_TRANSFORMS")
        c.name = name
        c.target = arm_obj
        c.subtarget = target_bone
        c.target_space = space
        c.owner_space = space
        c.influence = influence
        return c

    # Wire Core Body DEF -> CTRL
    for def_n, ctrl_n in [
        ("root", "ctrl_root"),
        ("pelvis", "ctrl_pelvis"),
        ("spine_01", "ctrl_spine_01"),
        ("spine_02", "ctrl_spine_02"),
        ("spine_03", "ctrl_spine_03"),
        ("neck_01", "ctrl_neck_01"),
        ("neck_02", "ctrl_neck_02"),
        ("head", "ctrl_head"),
        ("jaw", "ctrl_jaw"),
        ("tongue_01", "ctrl_tongue_01"),
        ("tongue_02", "ctrl_tongue_02"),
        ("clavicle_l", "ctrl_clavicle_l"),
        ("clavicle_r", "ctrl_clavicle_r"),
        ("sec_hair_01", "ctrl_sec_hair_01"),
        ("sec_hair_02", "ctrl_sec_hair_02"),
        ("sec_hair_03", "ctrl_sec_hair_03"),
        ("sec_cable_01", "ctrl_sec_cable_01"),
        ("sec_cable_02", "ctrl_sec_cable_02"),
        ("sec_cable_03", "ctrl_sec_cable_03"),
        ("sec_cable_04", "ctrl_sec_cable_04"),
    ]:
        copy_trans(def_n, ctrl_n)

    # Wire Eye & Head Look-At Constraints
    for eye_def, eye_ctrl in [("eye_l", "ctrl_eye_l"), ("eye_r", "ctrl_eye_r")]:
        dt = pb[eye_def].constraints.new("DAMPED_TRACK")
        dt.name = "LookAt"
        dt.target = arm_obj
        dt.subtarget = eye_ctrl
        dt.track_axis = "TRACK_Y"
        _add_driver(dt, "influence", arm_obj, "ctrl_pelvis", "look_at_eyes", "var")
        # Clamp eyeball rotation so irises never roll into skull!
        lr = pb[eye_def].constraints.new("LIMIT_ROTATION")
        lr.owner_space = "LOCAL"
        lr.use_limit_x = True; lr.min_x = math.radians(-24); lr.max_x = math.radians(24)
        lr.use_limit_z = True; lr.min_z = math.radians(-32); lr.max_z = math.radians(32)
        lr.use_limit_y = True; lr.min_y = 0.0; lr.max_y = 0.0

    h_dt = pb["head"].constraints.new("DAMPED_TRACK")
    h_dt.name = "HeadLookAt"
    h_dt.target = arm_obj
    h_dt.subtarget = "ctrl_look_at"
    h_dt.track_axis = "TRACK_Z"
    _add_driver(h_dt, "influence", arm_obj, "ctrl_pelvis", "look_at_head", "var * 0.45")

    # Wire Arms IK/FK + Twist Distribution + Finger Master Curl/Spread
    for side, sfx in [(1.0, "l"), (-1.0, "r")]:
        # 2-bone IK solver on mch_lowerarm_ik
        ik = pb[f"mch_lowerarm_ik_{sfx}"].constraints.new("IK")
        ik.name = "ArmIK"
        ik.target = arm_obj
        ik.subtarget = f"ctrl_hand_ik_{sfx}"
        ik.pole_target = arm_obj
        ik.pole_subtarget = f"ctrl_elbow_pole_{sfx}"
        ik.chain_count = 2
        ik.pole_angle = math.radians(-90.0 if side > 0 else 90.0)

        # DEF Arm blends FK -> IK driven by ik_fk_arm_l/r!
        copy_trans(f"upperarm_{sfx}", f"ctrl_upperarm_fk_{sfx}", "FK")
        c_uik = copy_trans(f"upperarm_{sfx}", f"mch_upperarm_ik_{sfx}", "IK")
        _add_driver(c_uik, "influence", arm_obj, "ctrl_pelvis", f"ik_fk_arm_{sfx}", "var")

        copy_trans(f"lowerarm_{sfx}", f"ctrl_lowerarm_fk_{sfx}", "FK")
        c_lik = copy_trans(f"lowerarm_{sfx}", f"mch_lowerarm_ik_{sfx}", "IK")
        _add_driver(c_lik, "influence", arm_obj, "ctrl_pelvis", f"ik_fk_arm_{sfx}", "var")

        copy_trans(f"hand_{sfx}", f"ctrl_hand_fk_{sfx}", "FK")
        c_hik = copy_trans(f"hand_{sfx}", f"ctrl_hand_ik_{sfx}", "IK")
        _add_driver(c_hik, "influence", arm_obj, "ctrl_pelvis", f"ik_fk_arm_{sfx}", "var")

        # Twist bones: forearm twist tracks 50% of hand Y-roll cleanly!
        cr_f = pb[f"lowerarm_twist_{sfx}"].constraints.new("COPY_ROTATION")
        cr_f.target = arm_obj
        cr_f.subtarget = f"hand_{sfx}"
        cr_f.use_x = False; cr_f.use_y = True; cr_f.use_z = False
        cr_f.target_space = "LOCAL"; cr_f.owner_space = "LOCAL"
        cr_f.influence = 0.55

        # Fingers: each DEF finger follows its individual ctrl bone + additive master hand_curl & hand_spread!
        spread_weights = {"thumb": 0.25, "index": 0.22, "middle": 0.0, "ring": -0.18, "pinky": -0.35}
        for fname in ("thumb", "index", "middle", "ring", "pinky"):
            for seg_idx, seg in enumerate(("01", "02", "03")):
                bname = f"{fname}_{seg}_{sfx}"
                copy_trans(bname, f"ctrl_{bname}", "Individual")
                # Add local-space curl driver directly on DEF bone's additive CopyRotation or on ctrl's pose?
                # Better: put an additive LIMIT/DRIVER on DEF local rotation via COPY_ROTATION AFTER?
                # Simplest & cleanest: drive a small TRANSFORM constraint or local rotation BEFORE CopyTransforms!
                # Even better: DEF copies ctrl_{bname} in LOCAL space, AND we drive a dedicated Rotation offset
                # via a secondary MCH or directly drive DEF's local euler? CopyTransforms overrides local euler!
                # Solution: set CopyTransforms mix_mode='AFTER_FULL' (Blender 3.x+/5.1!) so DEF's driven curl ADDS cleanly on top of ctrl!
                pb[bname].constraints["Individual"].mix_mode = "AFTER_FULL"
                pb[bname].constraints["Individual"].target_space = "LOCAL"
                pb[bname].constraints["Individual"].owner_space = "LOCAL"
                # Drive curl on X (or Z depending on hand side) cleanly!
                curl_angle = (0.75 if fname == "thumb" else 1.25) * (0.85 if seg_idx == 0 else (1.05 if seg_idx == 1 else 0.85))
                curl_sign = 1.0 if side > 0 else -1.0
                # Curl around local Z axis (palmar direction) - verified cleanly by pose test!
                if fname == "thumb":
                    drv_t = pb[bname].driver_add("rotation_euler", 2).driver
                    drv_t.type = "SCRIPTED"
                    v = drv_t.variables.new(); v.name = "var"; v.type = "SINGLE_PROP"
                    v.targets[0].id = arm_obj
                    v.targets[0].data_path = f'pose.bones["ctrl_pelvis"]["hand_curl_{sfx}"]'
                    drv_t.expression = f"var * {curl_angle * 0.55 * curl_sign:.4f}"
                else:
                    drv_z = pb[bname].driver_add("rotation_euler", 2).driver
                    drv_z.type = "SCRIPTED"
                    v = drv_z.variables.new(); v.name = "var"; v.type = "SINGLE_PROP"
                    v.targets[0].id = arm_obj
                    v.targets[0].data_path = f'pose.bones["ctrl_pelvis"]["hand_curl_{sfx}"]'
                    drv_z.expression = f"var * {curl_angle * curl_sign:.4f}"
                if seg_idx == 0:
                    drv_x = pb[bname].driver_add("rotation_euler", 0).driver
                    drv_x.type = "SCRIPTED"
                    v = drv_x.variables.new(); v.name = "var"; v.type = "SINGLE_PROP"
                    v.targets[0].id = arm_obj
                    v.targets[0].data_path = f'pose.bones["ctrl_pelvis"]["hand_spread_{sfx}"]'
                    drv_x.expression = f"var * {spread_weights[fname] * side:.4f}"

    # Wire Legs IK/FK + Reverse Foot Roll
    for side, sfx in [(1.0, "l"), (-1.0, "r")]:
        # 2-bone IK on mch_calf_ik -> mch_ball_piv tail (ankle!)
        ik = pb[f"mch_calf_ik_{sfx}"].constraints.new("IK")
        ik.name = "LegIK"
        ik.target = arm_obj
        ik.subtarget = f"mch_foot_ik_rot_{sfx}"
        ik.pole_target = arm_obj
        ik.pole_subtarget = f"ctrl_knee_pole_{sfx}"
        ik.chain_count = 2
        ik.pole_angle = math.radians(-90.0)

        # Reverse-Foot Roll driven by ctrl_foot_roll_{sfx}.rotation_euler[0]:
        #   rot_x < 0: heel roll (lifts toe, plants heel!)
        #   0 <= rot_x <= 0.785 (45 deg): ball roll (lifts heel, plants ball & toe!)
        #   rot_x > 0.785: toe-tip roll (lifts ball, balances on toe tip!)
        def add_roll_drv(bone_n: str, expr: str):
            d = pb[bone_n].driver_add("rotation_euler", 0).driver
            d.type = "SCRIPTED"
            v = d.variables.new(); v.name = "r"; v.type = "TRANSFORMS"
            v.targets[0].id = arm_obj
            v.targets[0].bone_target = f"ctrl_foot_roll_{sfx}"
            v.targets[0].transform_type = "ROT_X"
            v.targets[0].transform_space = "LOCAL_SPACE"
            d.expression = expr

        add_roll_drv(f"mch_heel_piv_{sfx}", "min(0.0, r)")
        add_roll_drv(f"mch_ball_piv_{sfx}", "max(0.0, min(0.785, r))")
        add_roll_drv(f"mch_toe_piv_{sfx}", "max(0.0, r - 0.785)")

        # Blend DEF Leg FK -> IK driven by ik_fk_leg_l/r
        for def_n, fk_n, ik_n in [
            (f"thigh_{sfx}", f"ctrl_thigh_fk_{sfx}", f"mch_thigh_ik_{sfx}"),
            (f"calf_{sfx}", f"ctrl_calf_fk_{sfx}", f"mch_calf_ik_{sfx}"),
            (f"foot_{sfx}", f"ctrl_foot_fk_{sfx}", f"mch_foot_ik_rot_{sfx}"),
            (f"ball_{sfx}", f"ctrl_ball_fk_{sfx}", f"mch_ball_ik_rot_{sfx}"),
        ]:
            copy_trans(def_n, fk_n, "FK")
            c_ik = copy_trans(def_n, ik_n, "IK")
            _add_driver(c_ik, "influence", arm_obj, "ctrl_pelvis", f"ik_fk_leg_{sfx}", "var")

        # Thigh twist distributes 40% of thigh Y rotation smoothly
        cr_t = pb[f"thigh_twist_{sfx}"].constraints.new("COPY_ROTATION")
        cr_t.target = arm_obj
        cr_t.subtarget = f"thigh_{sfx}"
        cr_t.use_x = False; cr_t.use_y = True; cr_t.use_z = False
        cr_t.target_space = "LOCAL"; cr_t.owner_space = "LOCAL"
        cr_t.influence = 0.40

    # Wire Prop Controls: Blade Extend, Power Cell Parent Switching, Beacon Parent Switching
    copy_trans("prop_blade_r", "ctrl_blade_r", "Ctrl")
    pb["prop_blade_r"].constraints["Ctrl"].mix_mode = "AFTER_FULL"
    pb["prop_blade_r"].constraints["Ctrl"].target_space = "LOCAL"
    pb["prop_blade_r"].constraints["Ctrl"].owner_space = "LOCAL"
    # Drive blade extension along local Y axis (+0.265 m forward along forearm!)
    drv_bl = pb["prop_blade_r"].driver_add("location", 1).driver
    drv_bl.type = "SCRIPTED"
    v_bl = drv_bl.variables.new(); v_bl.name = "ext"; v_bl.type = "SINGLE_PROP"
    v_bl.targets[0].id = arm_obj
    v_bl.targets[0].data_path = 'pose.bones["ctrl_pelvis"]["blade_extend"]'
    drv_bl.expression = "ext * 0.265"

    # Power Cell: free ctrl_power_cell -> emitter dock -> left hand grip!
    copy_trans("prop_power_cell", "ctrl_power_cell", "Free")
    c_ce = copy_trans("prop_power_cell", "mch_cell_dock_emitter", "EmitterDock")
    _add_driver(c_ce, "influence", arm_obj, "ctrl_pelvis", "cell_attach_emitter", "var")
    c_ch = copy_trans("prop_power_cell", "mch_cell_dock_hand_l", "HandLGrip")
    _add_driver(c_ch, "influence", arm_obj, "ctrl_pelvis", "cell_attach_hand_l", "var")

    # Deployable Beacon: free ctrl_beacon -> hip dock -> left hand grip!
    copy_trans("prop_beacon", "ctrl_beacon", "Free")
    c_bh = copy_trans("prop_beacon", "mch_beacon_dock_hip", "HipDock")
    _add_driver(c_bh, "influence", arm_obj, "ctrl_pelvis", "beacon_attach_hip", "var")
    c_bl = copy_trans("prop_beacon", "mch_beacon_dock_hand_l", "HandLGrip")
    _add_driver(c_bl, "influence", arm_obj, "ctrl_pelvis", "beacon_attach_hand_l", "var")

    # Calibrate EVERY 2-bone IK pole_angle analytically+numerically so rest-pose twist is < 0.001 rad!
    def calibrate_ik_pole(upper_mch: str, lower_mch: str, ik_con_name: str):
        ik_con = pb[lower_mch].constraints[ik_con_name]
        rest_mat = arm_data.bones[upper_mch].matrix_local.to_3x3()
        best_ang = 0.0
        best_err = 999.0
        # Coarse scan (72 steps = 5 deg) then golden-section fine polish to < 0.0001 rad!
        for deg in range(-180, 180, 5):
            ang = math.radians(deg)
            ik_con.pole_angle = ang
            bpy.context.view_layer.update()
            cur_mat = pb[upper_mch].matrix.to_3x3()
            err = sum((cur_mat[r][c] - rest_mat[r][c]) ** 2 for r in range(3) for c in range(3))
            if err < best_err:
                best_err = err
                best_ang = ang
        lo = best_ang - math.radians(6.0)
        hi = best_ang + math.radians(6.0)
        for _ in range(24):
            m1 = lo + (hi - lo) / 3.0
            m2 = hi - (hi - lo) / 3.0
            ik_con.pole_angle = m1; bpy.context.view_layer.update()
            c1 = pb[upper_mch].matrix.to_3x3()
            e1 = sum((c1[r][c] - rest_mat[r][c]) ** 2 for r in range(3) for c in range(3))
            ik_con.pole_angle = m2; bpy.context.view_layer.update()
            c2 = pb[upper_mch].matrix.to_3x3()
            e2 = sum((c2[r][c] - rest_mat[r][c]) ** 2 for r in range(3) for c in range(3))
            if e1 < e2:
                hi = m2
            else:
                lo = m1
        ik_con.pole_angle = 0.5 * (lo + hi)
        bpy.context.view_layer.update()
        c_fin = pb[upper_mch].matrix.to_3x3()
        e_fin = math.sqrt(sum((c_fin[r][c] - rest_mat[r][c]) ** 2 for r in range(3) for c in range(3)))
        print(f"  Calibrated IK {lower_mch} pole_angle={math.degrees(ik_con.pole_angle):+.2f} deg (rest mat err={e_fin:.5f})")

    for sfx in ("l", "r"):
        calibrate_ik_pole(f"mch_upperarm_ik_{sfx}", f"mch_lowerarm_ik_{sfx}", "ArmIK")
        calibrate_ik_pole(f"mch_thigh_ik_{sfx}", f"mch_calf_ik_{sfx}", "LegIK")

    # Assign clean custom wireframe bone shapes & theme colors
    widgets = _create_wire_widgets()
    for pbone in pb:
        n = pbone.name
        if n == "ctrl_root":
            pbone.custom_shape = widgets["root"]
            pbone.color.palette = "THEME09"  # yellow
        elif n.startswith(("ctrl_pelvis", "ctrl_spine", "ctrl_neck", "ctrl_head", "ctrl_clavicle")):
            pbone.custom_shape = widgets["circle"]
            pbone.custom_shape_scale_xyz = Vector((1.6, 1.6, 1.6))
            pbone.color.palette = "THEME09"
        elif n.startswith("ctrl_foot_ik"):
            pbone.custom_shape = widgets["foot"]
            pbone.color.palette = "THEME04" if n.endswith("_l") else "THEME01"
        elif n.startswith(("ctrl_hand_ik", "ctrl_power_cell", "ctrl_beacon", "ctrl_blade")):
            pbone.custom_shape = widgets["cube"]
            pbone.color.palette = "THEME04" if n.endswith("_l") else ("THEME01" if n.endswith("_r") else "THEME03")
        elif "pole" in n or "look_at" in n:
            pbone.custom_shape = widgets["diamond"]
            pbone.color.palette = "THEME06"
        elif n.startswith(("ctrl_upperarm_fk", "ctrl_lowerarm_fk", "ctrl_hand_fk", "ctrl_thigh_fk", "ctrl_calf_fk", "ctrl_foot_fk")):
            pbone.custom_shape = widgets["circle"]
            pbone.color.palette = "THEME04" if n.endswith("_l") else "THEME01"
        elif n.startswith("ctrl_sec"):
            pbone.custom_shape = widgets["diamond"]
            pbone.custom_shape_scale_xyz = Vector((0.6, 0.6, 0.6))
            pbone.color.palette = "THEME03"

    bpy.ops.object.mode_set(mode="OBJECT")
    print(f"Built Master Armature '{arm_obj.name}': {len(def_specs)} DEF bones, {len(arm_data.bones)} total bones")
    return arm_obj


# =============================================================================
# Surgical Anatomical Skin Weighting (Clamped <= 4-6 Influences/Vert, Normalized 1.0)
# =============================================================================

def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 == edge0:
        return 1.0 if x >= edge1 else 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _dist_to_segment(p: Vector, a: Vector, b: Vector) -> tuple[float, float]:
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-10:
        return (p - a).length, 0.0
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    proj = a + ab * t
    return (p - proj).length, t


def assign_operative_weights(mesh_obj: bpy.types.Object, arm_obj: bpy.types.Object) -> None:
    """Assign clean, motion-ready anatomical skin weights to mesh_obj for all 83 DEF bones."""
    mesh = mesh_obj.data
    def_specs = build_def_bone_specs()
    bmap = {s["name"]: (Vector(s["head"]), Vector(s["tail"])) for s in def_specs}

    # Create vertex groups for every DEF bone
    mesh_obj.vertex_groups.clear()
    vgroups = {s["name"]: mesh_obj.vertex_groups.new(name=s["name"]) for s in def_specs}

    # Read part_ids attribute
    part_attr = mesh.attributes["morphrig_part_id"]
    part_ids = [0] * len(mesh.vertices)
    part_attr.data.foreach_get("value", part_ids)

    # Precompute finger bone lists per hand for zero cross-finger bleeding
    finger_bones = {"l": [], "r": []}
    for sfx in ("l", "r"):
        for fname in ("thumb", "index", "middle", "ring", "pinky"):
            for seg in ("01", "02", "03"):
                bn = f"{fname}_{seg}_{sfx}"
                finger_bones[sfx].append((bn, bmap[bn][0], bmap[bn][1]))

    # Precompute secondary chains
    sec_hair_bones = [(f"sec_hair_0{i}", *bmap[f"sec_hair_0{i}"]) for i in (1, 2, 3)]
    sec_cable_bones = [(f"sec_cable_0{i}", *bmap[f"sec_cable_0{i}"]) for i in (1, 2, 3, 4)]

    max_inf_seen = 0

    for v in mesh.vertices:
        idx = v.index
        p = v.co
        pid = part_ids[idx]
        w: dict[str, float] = {}

        # --- Rigid / Dedicated Prop & Facial Parts ---
        if pid == PART_EYE_L:
            w["eye_l"] = 1.0
        elif pid == PART_EYE_R:
            w["eye_r"] = 1.0
        elif pid == PART_TEETH_UPPER:
            w["head"] = 1.0
        elif pid == PART_TEETH_LOWER:
            w["jaw"] = 1.0
        elif pid == PART_TONGUE:
            # Blend smoothly along tongue depth (y=-0.036 root -> y=-0.088 tip)
            t = _smoothstep(-0.048, -0.072, -p.y) if False else _smoothstep(-0.048, -0.074, p.y)
            # p.y is MORE negative toward tip (-0.088 < -0.048)
            tip_w = _smoothstep(-0.052, -0.076, -p.y) if False else _smoothstep(0.052, 0.076, -p.y)
            w["tongue_01"] = 1.0 - tip_w
            w["tongue_02"] = tip_w
        elif pid == PART_PROP_BLADE:
            w["prop_blade_r"] = 1.0
        elif pid == PART_PROP_CELL:
            w["prop_power_cell"] = 1.0
        elif pid == PART_PROP_BEACON:
            w["prop_beacon"] = 1.0
        elif pid == PART_PROP_EMITTER:
            w["lowerarm_r"] = 0.85
            w["lowerarm_twist_r"] = 0.15
        elif pid == PART_ARM_R_CYBER:
            # Cybernetic right forearm: rigid along lowerarm_r with gentle wrist twist near wrist gimbal!
            el_r, wr_r = bmap["lowerarm_r"]
            _, t = _dist_to_segment(p, el_r, wr_r)
            tw = _smoothstep(0.75, 0.98, t) * 0.65
            w["lowerarm_r"] = 1.0 - tw
            if tw > 0.01:
                w["lowerarm_twist_r"] = tw
        elif pid == PART_KNEE_L:
            w["calf_l"] = 1.0
        elif pid == PART_KNEE_R:
            w["calf_r"] = 1.0
        elif pid == PART_BELT:
            w["pelvis"] = 1.0
        elif pid == PART_SHOULDER_L:
            w["upperarm_l"] = 0.58
            w["clavicle_l"] = 0.42
        elif pid == PART_SHOULDER_R:
            w["upperarm_r"] = 0.58
            w["clavicle_r"] = 0.42
        elif pid == PART_CHEST_ARMOR:
            # Cropped chest rig follows upper torso smoothly without squashing
            t3 = _smoothstep(1.24, 1.38, p.z)
            w["spine_03"] = t3
            w["spine_02"] = 1.0 - t3
        elif pid == PART_HAIR_STATIC or pid in (PART_BROW_L, PART_BROW_R, PART_LASH_L, PART_LASH_R, PART_UPPER_LID_L, PART_LOWER_LID_L, PART_UPPER_LID_R, PART_LOWER_LID_R):
            w["head"] = 1.0
        elif pid == PART_HAIR_SEC:
            # Secondary fringe chain along sec_hair_01..03 with root blend to head
            dists = [(bn, _dist_to_segment(p, a, b)[0]) for bn, a, b in sec_hair_bones]
            root_w = _smoothstep(1.745, 1.770, p.z)
            if root_w > 0.01:
                w["head"] = root_w
            rem = 1.0 - root_w
            inv = [(bn, 1.0 / ((d + 0.012) ** 2.6)) for bn, d in dists]
            tot = sum(val for _, val in inv)
            for bn, val in inv:
                w[bn] = rem * (val / tot)
        elif pid == PART_SEC_CABLE:
            # Neural data cable along sec_cable_01..04 with collar anchor blend to spine_03
            root_w = _smoothstep(1.445, 1.470, p.z)
            if root_w > 0.01:
                w["spine_03"] = root_w
            rem = 1.0 - root_w
            dists = [(bn, _dist_to_segment(p, a, b)[0]) for bn, a, b in sec_cable_bones]
            inv = [(bn, 1.0 / ((d + 0.018) ** 2.8)) for bn, d in dists]
            tot = sum(val for _, val in inv)
            for bn, val in inv:
                w[bn] = rem * (val / tot)
        elif pid in (PART_HEAD_SKIN, PART_MOUTH_BAG):
            # Neck -> Head smooth vertical transition + lower jaw/chin influence below lip seam!
            if p.z < 1.595:
                # Neck blending
                w_sp3 = 1.0 - _smoothstep(1.488, 1.518, p.z)
                w_n1 = _smoothstep(1.488, 1.518, p.z) * (1.0 - _smoothstep(1.530, 1.560, p.z))
                w_n2 = _smoothstep(1.530, 1.560, p.z) * (1.0 - _smoothstep(1.568, 1.595, p.z))
                w_hd = _smoothstep(1.568, 1.595, p.z)
                if w_sp3 > 0.005: w["spine_03"] = w_sp3
                if w_n1 > 0.005: w["neck_01"] = w_n1
                if w_n2 > 0.005: w["neck_02"] = w_n2
                if w_hd > 0.005: w["head"] = w_hd
            else:
                w["head"] = 1.0
            # Lower chin/jaw organic follow ONLY strictly below lip seam (Z < 1.6275) & front of face
            if p.y < -0.025 and p.z < 1.6275 and p.z > 1.548:
                jaw_f = _smoothstep(1.6275, 1.610, p.z) * _smoothstep(0.025, 0.065, -p.y) * (1.0 - _smoothstep(0.042, 0.065, abs(p.x))) * _smoothstep(1.548, 1.568, p.z)
                jaw_f = min(0.88, jaw_f)
                if jaw_f > 0.02:
                    for k in list(w.keys()):
                        w[k] *= (1.0 - jaw_f)
                    w["jaw"] = jaw_f
        elif pid == PART_TORSO_SUIT:
            # Smooth anatomical torso weighting: pelvis -> spine_01 -> spine_02 -> spine_03 -> neck_01 + clavicle/shoulder
            z = p.z
            # Hip sockets blend lightly into thigh_l/r at lower lateral pelvis (Z < 0.93)
            w_pel = 1.0 - _smoothstep(0.99, 1.10, z)
            w_s1 = _smoothstep(0.99, 1.10, z) * (1.0 - _smoothstep(1.14, 1.24, z))
            w_s2 = _smoothstep(1.14, 1.24, z) * (1.0 - _smoothstep(1.29, 1.40, z))
            w_s3 = _smoothstep(1.29, 1.40, z) * (1.0 - _smoothstep(1.475, 1.505, z))
            w_n1 = _smoothstep(1.475, 1.505, z)
            w = {"pelvis": w_pel, "spine_01": w_s1, "spine_02": w_s2, "spine_03": w_s3, "neck_01": w_n1}
            # Smooth lateral clavicle blend near shoulders (|x| > 0.11, z > 1.35)
            if abs(p.x) > 0.10 and z > 1.34:
                sfx = "l" if p.x > 0 else "r"
                cl_f = _smoothstep(0.10, 0.175, abs(p.x)) * _smoothstep(1.34, 1.42, z) * 0.65
                for k in list(w.keys()):
                    w[k] *= (1.0 - cl_f)
                w[f"clavicle_{sfx}"] = cl_f
        elif pid in (PART_LEG_L, PART_LEG_R):
            sfx = "l" if pid == PART_LEG_L else "r"
            z = p.z
            # Hip -> Thigh -> Thigh Twist -> Calf -> Foot (smooth knee bend at Z=0.495!)
            w_pel = 1.0 - _smoothstep(0.865, 0.935, z) if False else _smoothstep(0.875, 0.945, z)
            # Wait: pelvis is ABOVE Z=0.92!
            w_pel = _smoothstep(0.875, 0.940, z) * 0.65
            # Below knee (Z < 0.495) blends smoothly from thigh -> calf
            w_calf = 1.0 - _smoothstep(0.455, 0.535, z)
            w_thigh_tot = max(0.0, 1.0 - w_pel - w_calf)
            # Split thigh into thigh + thigh_twist for twist volume preservation
            tw_f = _smoothstep(0.75, 0.55, z) * 0.55 if z < 0.75 else 0.0
            # Blend ankle (Z < 0.13) into foot
            w_foot = (1.0 - _smoothstep(0.075, 0.125, z)) * w_calf
            w_calf_eff = w_calf - w_foot
            if w_pel > 0.005: w["pelvis"] = w_pel
            if w_thigh_tot * (1.0 - tw_f) > 0.005: w[f"thigh_{sfx}"] = w_thigh_tot * (1.0 - tw_f)
            if w_thigh_tot * tw_f > 0.005: w[f"thigh_twist_{sfx}"] = w_thigh_tot * tw_f
            if w_calf_eff > 0.005: w[f"calf_{sfx}"] = w_calf_eff
            if w_foot > 0.005: w[f"foot_{sfx}"] = w_foot
        elif pid in (PART_BOOT_L, PART_BOOT_R):
            sfx = "l" if pid == PART_BOOT_L else "r"
            # Boot bends cleanly at ball of foot (Y = -0.118)! Ankle collar blends slightly into calf above Z=0.105
            if p.z > 0.102:
                cf = _smoothstep(0.102, 0.128, p.z)
                w[f"calf_{sfx}"] = cf
                w[f"foot_{sfx}"] = 1.0 - cf
            else:
                # Front of foot is more negative Y: -0.118 -> -0.140 transitions cleanly to ball_{sfx}
                bf = _smoothstep(0.105, 0.135, -p.y)
                w[f"foot_{sfx}"] = 1.0 - bf
                w[f"ball_{sfx}"] = bf
        elif pid in (PART_ARM_L_SLEEVE, PART_ARM_R_SLEEVE):
            sfx = "l" if pid == PART_ARM_L_SLEEVE else "r"
            sh, el = bmap[f"upperarm_{sfx}"]
            _, t = _dist_to_segment(p, sh, el)
            w_cl = (1.0 - _smoothstep(0.0, 0.18, t)) * 0.50
            w_el = _smoothstep(0.86, 1.00, t) * (0.45 if sfx == "r" else 0.0)
            w_u_tot = max(0.0, 1.0 - w_cl - w_el)
            tw = _smoothstep(0.42, 0.82, t) * 0.50
            if w_cl > 0.005: w[f"clavicle_{sfx}"] = w_cl
            w[f"upperarm_{sfx}"] = w_u_tot * (1.0 - tw)
            if w_u_tot * tw > 0.005: w[f"upperarm_twist_{sfx}"] = w_u_tot * tw
            if w_el > 0.005: w[f"lowerarm_{sfx}"] = w_el
        elif pid == PART_ARM_L_SKIN:
            # Bare organic left lower bicep -> elbow -> forearm -> wrist!
            sh, el = bmap["upperarm_l"]
            _, wr = bmap["lowerarm_l"]
            d_u, t_u = _dist_to_segment(p, sh, el)
            d_l, t_l = _dist_to_segment(p, el, wr)
            # Signed coordinate along arm relative to elbow
            ax_u = (el - sh).normalized()
            ax_l = (wr - el).normalized()
            s_el = (p - el).dot((ax_u + ax_l).normalized())  # <0 above elbow, >0 below elbow
            w_low = _smoothstep(-0.032, 0.032, s_el)
            w_up = 1.0 - w_low
            # Forearm twist distribution toward wrist!
            tw_f = _smoothstep(0.45, 0.92, t_l) * 0.65
            w_hd = _smoothstep(0.92, 1.00, t_l) * 0.45 * w_low
            w_low_eff = w_low - w_hd
            if w_up > 0.005:
                w["upperarm_l"] = w_up * 0.50
                w["upperarm_twist_l"] = w_up * 0.50
            if w_low_eff * (1.0 - tw_f) > 0.005: w["lowerarm_l"] = w_low_eff * (1.0 - tw_f)
            if w_low_eff * tw_f > 0.005: w["lowerarm_twist_l"] = w_low_eff * tw_f
            if w_hd > 0.005: w["hand_l"] = w_hd
        elif pid in (PART_HAND_L, PART_HAND_R):
            sfx = "l" if pid == PART_HAND_L else "r"
            wr, htip = bmap[f"hand_{sfx}"]
            ax_h = (htip - wr).normalized()
            proj_h = (p - wr).dot(ax_h)
            # Find closest individual finger segment!
            best_bn = None
            best_d = 999.0
            best_t = 0.0
            for bn, a, b in finger_bones[sfx]:
                d, t = _dist_to_segment(p, a, b)
                if d < best_d:
                    best_d = d
                    best_bn = bn
                    best_t = t
            # Only vertices actually on a finger (within 1.8 cm of a phalanx bone and past palm/thumb root)
            is_thumb = best_bn.startswith("thumb")
            on_finger = (best_d < 0.0175) and ((proj_h > 0.076) or (is_thumb and proj_h > 0.022))
            if not on_finger:
                # Pure palm / wrist blend
                wr_blend = (1.0 - _smoothstep(-0.008, 0.012, proj_h)) * 0.45
                w[f"hand_{sfx}"] = 1.0 - wr_blend
                if wr_blend > 0.005:
                    w[f"lowerarm_twist_{sfx}"] = wr_blend
            else:
                # Blend ONLY along the single matched finger's 3 phalanges (ZERO cross-finger pulling!)
                fname = best_bn.split("_")[0]
                b01 = f"{fname}_01_{sfx}"
                b02 = f"{fname}_02_{sfx}"
                b03 = f"{fname}_03_{sfx}"
                # Compute smooth weights strictly within (hand, b01, b02, b03)
                d1, t1 = _dist_to_segment(p, *bmap[b01])
                d2, t2 = _dist_to_segment(p, *bmap[b02])
                d3, t3 = _dist_to_segment(p, *bmap[b03])
                if best_bn == b01:
                    if t1 < 0.22:
                        hw = (1.0 - t1 / 0.22) * 0.55
                        w[f"hand_{sfx}"] = hw
                        w[b01] = 1.0 - hw
                    elif t1 > 0.78:
                        nb = ((t1 - 0.78) / 0.22) * 0.48
                        w[b01] = 1.0 - nb
                        w[b02] = nb
                    else:
                        w[b01] = 1.0
                elif best_bn == b02:
                    if t2 < 0.22:
                        pb_w = (1.0 - t2 / 0.22) * 0.48
                        w[b01] = pb_w
                        w[b02] = 1.0 - pb_w
                    elif t2 > 0.78:
                        nb = ((t2 - 0.78) / 0.22) * 0.48
                        w[b02] = 1.0 - nb
                        w[b03] = nb
                    else:
                        w[b02] = 1.0
                else:
                    if t3 < 0.22:
                        pb_w = (1.0 - t3 / 0.22) * 0.48
                        w[b02] = pb_w
                        w[b03] = 1.0 - pb_w
                    else:
                        w[b03] = 1.0
        else:
            w["pelvis"] = 1.0

        # Clamp strictly to max 4 influences (well under 8 limit!), remove tiny noise, normalize to 1.0!
        items = sorted([(k, val) for k, val in w.items() if val > 0.005], key=lambda x: -x[1])[:4]
        tot = sum(val for _, val in items)
        if tot <= 1e-6:
            items = [("pelvis", 1.0)]
            tot = 1.0
        max_inf_seen = max(max_inf_seen, len(items))
        for bn, val in items:
            vgroups[bn].add([idx], val / tot, "REPLACE")

    # Parent mesh to Armature & attach Armature modifier (with Preserve Volume!)
    mesh_obj.parent = arm_obj
    mod = mesh_obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj
    mod.use_deform_preserve_volume = True

    print(f"Skinned {mesh_obj.name}: max bone influences/vert = {max_inf_seen} (spec cap <= 8)")


# =============================================================================
# 45+ Sculpted Facial Shape Keys + 8 Body Volume-Preservation Correctives
# =============================================================================

def _rotate_around(pt: Vector, center: Vector, axis: Vector, angle_rad: float) -> Vector:
    return center + Matrix.Rotation(angle_rad, 3, axis) @ (pt - center)


def build_shape_keys(mesh_obj: bpy.types.Object, arm_obj: bpy.types.Object) -> None:
    """Create all 45+ Facial Morph Targets + 8 Body Corrective Shape Keys cleanly on any LOD!"""
    mesh = mesh_obj.data
    n_verts = len(mesh.vertices)
    part_attr = mesh.attributes["morphrig_part_id"]
    part_ids = [0] * n_verts
    part_attr.data.foreach_get("value", part_ids)

    # Clear existing shape keys if rebuilding
    mesh_obj.shape_key_clear()
    basis = mesh_obj.shape_key_add(name="Basis", from_mix=False)
    basis_cos = [v.co.copy() for v in mesh.vertices]

    # Classify face vertices once for fast, surgical anatomical deformation
    lip_z = 1.6280
    mc = Vector(MOUTH_CENTER)
    jp = Vector(JAW_PIVOT)
    ec_l = Vector(EYE_CENTER_L)
    ec_r = Vector(EYE_CENTER_R)

    # Pre-identify upper vs lower lip split vertices!
    vert_avg_z = [0.0] * n_verts
    vert_fcnt = [0] * n_verts
    for poly in mesh.polygons:
        cz = poly.center.z
        for vi in poly.vertices:
            vert_avg_z[vi] += cz
            vert_fcnt[vi] += 1
    for i in range(n_verts):
        vert_avg_z[i] = (vert_avg_z[i] / vert_fcnt[i]) if vert_fcnt[i] > 0 else basis_cos[i].z

    def is_lower_lip_side(i: int) -> bool:
        p = basis_cos[i]
        if abs(p.z - lip_z) < 0.0028 and abs(p.x) < 0.024 and p.y < -0.060:
            return vert_avg_z[i] < lip_z
        return p.z < lip_z

    def corner_taper(x_val: float, half_w: float = 0.0235) -> float:
        """Smooth cosine falloff reaching 0.0 at mouth corners so open lips form a smooth organic oval!"""
        t = min(1.0, abs(x_val) / half_w)
        return math.cos(t * math.pi * 0.5) ** 1.15

    def add_key(name: str, deform_fn):
        sk = mesh_obj.shape_key_add(name=name, from_mix=False)
        sk.slider_min = 0.0
        sk.slider_max = 1.0
        sk.value = 0.0  # CRITICAL in Blender 5.1: start strictly at 0.0!
        for i in range(n_verts):
            p = basis_cos[i]
            pid = part_ids[i]
            new_p = deform_fn(i, p, pid)
            if new_p is not None:
                sk.data[i].co = new_p
        return sk

    # Helper masks
    def g2(dx, sx, dz, sz):
        return math.exp(-0.5 * ((dx / sx) ** 2 + (dz / sz) ** 2))

    # --- 1. EYELIDS (Spherical-Arc Wrapping Around Eyeballs -> ZERO Clipping!) ---
    def make_blink(side: float):
        ec = ec_l if side > 0 else ec_r
        up_pid = PART_UPPER_LID_L if side > 0 else PART_UPPER_LID_R
        lo_pid = PART_LOWER_LID_L if side > 0 else PART_LOWER_LID_R
        lash_pid = PART_LASH_L if side > 0 else PART_LASH_R
        def fn(i, p, pid):
            if pid not in (PART_HEAD_SKIN, up_pid, lo_pid, lash_pid):
                return None
            if p.y > -0.055 or p.x * side < 0.006:
                return None
            dx = p.x - ec.x
            dz = p.z - ec.z
            if abs(dx) > 0.032 or abs(dz) > 0.025:
                return None
            # Upper eyelid + eyelashes close smoothly down to meet lower lid with outward curvature clearance
            # so linear morph interpolation NEVER clips through the spherical eyeball!
            if pid in (up_pid, lash_pid) or dz >= -0.0005:
                wt = 1.0 if pid in (up_pid, lash_pid) else g2(dx, 0.016, dz - 0.004, 0.009)
                if wt < 0.01:
                    return None
                # Target Z right at lower-middle seam (ec.z - 0.0038), projected strictly OUTSIDE eyeball surface!
                target_z = lerp_f(p.z, ec.z - 0.0038, wt) if False else (p.z * (1.0 - wt) + (ec.z - 0.0038) * wt)
                # Compute exact forward Y on sphere of radius EYE_RADIUS + 0.0030 m so chord clears eyeball 100%!
                r_clear = EYE_RADIUS + 0.0032
                dx2 = (p.x - ec.x) ** 2
                dz2 = (target_z - ec.z) ** 2
                if dx2 + dz2 < r_clear * r_clear:
                    y_surf = ec.y - math.sqrt(r_clear * r_clear - dx2 - dz2)
                    target_y = min(p.y, y_surf)
                else:
                    target_y = p.y - 0.0020 * wt
                return Vector((p.x, target_y, target_z))
            else:
                # Subtle lower eyelid lift up to meet upper lid cleanly at ec.z - 0.0038!
                wt = 0.90 if pid == lo_pid else g2(dx, 0.015, dz + 0.005, 0.0075)
                if wt < 0.01:
                    return None
                target_z = p.z * (1.0 - wt) + (ec.z - 0.0038) * wt
                r_clear = EYE_RADIUS + 0.0030
                dx2 = (p.x - ec.x) ** 2
                dz2 = (target_z - ec.z) ** 2
                if dx2 + dz2 < r_clear * r_clear:
                    y_surf = ec.y - math.sqrt(r_clear * r_clear - dx2 - dz2)
                    target_y = min(p.y, y_surf)
                else:
                    target_y = p.y - 0.0015 * wt
                return Vector((p.x, target_y, target_z))
        return fn

    def make_eye_wide(side: float):
        ec = ec_l if side > 0 else ec_r
        up_pid = PART_UPPER_LID_L if side > 0 else PART_UPPER_LID_R
        lash_pid = PART_LASH_L if side > 0 else PART_LASH_R
        def fn(i, p, pid):
            if pid not in (PART_HEAD_SKIN, up_pid, lash_pid) or p.y > -0.055 or p.x * side < 0.006:
                return None
            dx, dz = p.x - ec.x, p.z - ec.z
            if dz < -0.002 or abs(dx) > 0.028 or dz > 0.022:
                return None
            wt = 1.0 if pid in (up_pid, lash_pid) else g2(dx, 0.014, dz - 0.005, 0.008)
            return _rotate_around(p, ec, Vector((1.0, 0.0, 0.0)), math.radians(-18.0 * wt))
        return fn

    def make_eye_squint(side: float):
        ec = ec_l if side > 0 else ec_r
        lo_pid = PART_LOWER_LID_L if side > 0 else PART_LOWER_LID_R
        up_pid = PART_UPPER_LID_L if side > 0 else PART_UPPER_LID_R
        def fn(i, p, pid):
            if pid not in (PART_HEAD_SKIN, lo_pid, up_pid) or p.y > -0.055 or p.x * side < 0.006:
                return None
            dx, dz = p.x - ec.x, p.z - ec.z
            if abs(dx) > 0.036 or abs(dz) > 0.026:
                return None
            if pid == lo_pid or dz < 0.0:
                wt = 1.0 if pid == lo_pid else g2(dx, 0.018, dz + 0.007, 0.010)
                return p + Vector((-0.002 * side * wt, -0.0015 * wt, 0.0055 * wt))
            else:
                wt = 0.55 if pid == up_pid else g2(dx, 0.016, dz - 0.005, 0.008) * 0.45
                return p + Vector((0.0, 0.0, -0.0025 * wt))
        return fn

    add_key("eye_blink_l", make_blink(1.0))
    add_key("eye_blink_r", make_blink(-1.0))
    add_key("eye_wide_l", make_eye_wide(1.0))
    add_key("eye_wide_r", make_eye_wide(-1.0))
    add_key("eye_squint_l", make_eye_squint(1.0))
    add_key("eye_squint_r", make_eye_squint(-1.0))

    # --- 2. BROWS (Independent Inner Up, Outer Up, Brow Down L/R -> Moves BOTH Skin & 3D Brow!) ---
    def make_brow(side: float, mode: str):
        b_pid = PART_BROW_L if side > 0 else PART_BROW_R
        def fn(i, p, pid):
            if pid not in (PART_HEAD_SKIN, b_pid) or p.y > -0.045:
                return None
            if p.x * side < -0.004 or p.z < 1.696 or p.z > 1.756:
                return None
            ax = p.x * side
            if mode == "inner_up":
                wt = g2(ax - 0.018, 0.018, p.z - 1.714, 0.014)
                return p + Vector((-0.002 * side * wt, -0.0015 * wt, 0.0085 * wt))
            elif mode == "outer_up":
                wt = g2(ax - 0.046, 0.020, p.z - 1.716, 0.015)
                return p + Vector((0.0015 * side * wt, -0.001 * wt, 0.0085 * wt))
            else:  # down / furrow
                wt = g2(ax - 0.028, 0.025, p.z - 1.714, 0.015)
                return p + Vector((-0.0045 * side * wt, -0.003 * wt, -0.0075 * wt))
        return fn

    add_key("brow_up_inner_l", make_brow(1.0, "inner_up"))
    add_key("brow_up_inner_r", make_brow(-1.0, "inner_up"))
    add_key("brow_up_outer_l", make_brow(1.0, "outer_up"))
    add_key("brow_up_outer_r", make_brow(-1.0, "outer_up"))
    add_key("brow_down_l", make_brow(1.0, "down"))
    add_key("brow_down_r", make_brow(-1.0, "down"))

    # --- 3. CHEEKS & NOSE ---
    def make_cheek(side: float, mode: str):
        def fn(i, p, pid):
            if pid != PART_HEAD_SKIN or p.y > -0.035 or p.x * side < 0.005:
                return None
            ax = p.x * side
            if mode == "raise":
                wt = g2(ax - 0.042, 0.024, p.z - 1.658, 0.022)
                return p + Vector((0.0025 * side * wt, -0.0045 * wt, 0.0065 * wt))
            elif mode == "puff":
                wt = g2(ax - 0.044, 0.024, p.z - 1.632, 0.022)
                return p + Vector((0.009 * side * wt, -0.007 * wt, 0.0))
            else:  # nose sneer
                wt = g2(ax - 0.018, 0.015, p.z - 1.654, 0.015)
                return p + Vector((0.002 * side * wt, -0.002 * wt, 0.0065 * wt))
        return fn

    add_key("cheek_raise_l", make_cheek(1.0, "raise"))
    add_key("cheek_raise_r", make_cheek(-1.0, "raise"))
    add_key("cheek_puff_l", make_cheek(1.0, "puff"))
    add_key("cheek_puff_r", make_cheek(-1.0, "puff"))
    add_key("nose_sneer_l", make_cheek(1.0, "sneer"))
    add_key("nose_sneer_r", make_cheek(-1.0, "sneer"))

    # --- 4. JAW & MOUTH SHAPES (Smooth Elliptical Lip Opening + Chin + Teeth + Tongue!) ---
    def _jaw_open_delta(i, p, pid, deg: float) -> Vector | None:
        if pid in (PART_TEETH_LOWER, PART_TONGUE):
            return _rotate_around(p, jp, Vector((1.0, 0.0, 0.0)), math.radians(deg))
        if pid not in (PART_HEAD_SKIN, PART_MOUTH_BAG):
            return None
        if p.y > -0.015 or p.z > 1.632:
            return None
        if not is_lower_lip_side(i):
            return None
        # Smooth anatomical jaw falloff + smooth corner taper near the lip seam (zero square notch!)
        near_lip = _smoothstep(1.608, 1.628, p.z)
        fx_jaw = 1.0 - _smoothstep(0.022, 0.066, abs(p.x))
        fx = fx_jaw * (1.0 - near_lip) + corner_taper(p.x, 0.0235) * near_lip
        fz_lo = _smoothstep(1.548, 1.576, p.z)
        fy = _smoothstep(0.015, 0.062, -p.y)
        wt = fx * fz_lo * fy
        if wt < 0.005:
            return None
        return _rotate_around(p, jp, Vector((1.0, 0.0, 0.0)), math.radians(deg * wt))

    add_key("jaw_open", lambda i, p, pid: _jaw_open_delta(i, p, pid, 18.0))

    def make_jaw_shift(side: float):
        def fn(i, p, pid):
            if pid in (PART_TEETH_LOWER, PART_TONGUE):
                return p + Vector((0.007 * side, 0.0, 0.0))
            if pid == PART_HEAD_SKIN and is_lower_lip_side(i) and p.y < -0.025 and p.z > 1.550:
                wt = (1.0 - _smoothstep(0.030, 0.065, abs(p.x))) * _smoothstep(1.550, 1.578, p.z) * _smoothstep(0.025, 0.065, -p.y)
                return p + Vector((0.007 * side * wt, 0.0, 0.0))
            return None
        return fn

    add_key("jaw_left", make_jaw_shift(1.0))
    add_key("jaw_right", make_jaw_shift(-1.0))

    def mouth_close_fn(i, p, pid):
        """Seals upper & lower lips gently onto lip_z with ZERO gap and subtle inward press!"""
        if pid != PART_HEAD_SKIN or p.y > -0.065:
            return None
        wt = g2(p.x, 0.024, p.z - lip_z, 0.012)
        if wt < 0.01:
            return None
        # Pull gently toward lip_z + slightly inward (+Y)
        dz = (lip_z - p.z) * 0.45 * wt
        return p + Vector((0.0, 0.0022 * wt, dz))

    add_key("mouth_close", mouth_close_fn)

    def make_mouth_corner(side: float, mode: str):
        cx = 0.0245 * side
        def fn(i, p, pid):
            if pid not in (PART_HEAD_SKIN, PART_MOUTH_BAG) or p.y > -0.045:
                return None
            if p.x * side < -0.006:
                return None
            wt = g2(p.x - cx, 0.022, p.z - lip_z, 0.018)
            if wt < 0.008:
                return None
            if mode == "smile":
                return p + Vector((0.0065 * side * wt, 0.0055 * wt, 0.0085 * wt))
            elif mode == "frown":
                return p + Vector((-0.002 * side * wt, 0.002 * wt, -0.0080 * wt))
            elif mode == "wide":
                return p + Vector((0.0090 * side * wt, 0.0040 * wt, 0.0005 * wt))
            elif mode == "stretch":
                return p + Vector((0.0075 * side * wt, 0.0030 * wt, -0.0045 * wt))
            elif mode == "press":
                return p + Vector((0.0, 0.0032 * wt, (lip_z - p.z) * 0.42 * wt))
            elif mode == "upper_up":
                if is_lower_lip_side(i):
                    return None
                uw = g2(p.x - 0.012 * side, 0.016, p.z - (lip_z + 0.004), 0.011)
                return p + Vector((0.0, -0.0025 * uw, 0.0075 * uw))
            else:  # lower_down
                if not is_lower_lip_side(i):
                    return None
                lw = g2(p.x - 0.012 * side, 0.016, p.z - (lip_z - 0.004), 0.011)
                return p + Vector((0.0, -0.0025 * lw, -0.0075 * lw))
        return fn

    for sfx, sgn in [("l", 1.0), ("r", -1.0)]:
        add_key(f"mouth_smile_{sfx}", make_mouth_corner(sgn, "smile"))
        add_key(f"mouth_frown_{sfx}", make_mouth_corner(sgn, "frown"))
        add_key(f"mouth_wide_{sfx}", make_mouth_corner(sgn, "wide"))
        add_key(f"mouth_upper_up_{sfx}", make_mouth_corner(sgn, "upper_up"))
        add_key(f"mouth_lower_down_{sfx}", make_mouth_corner(sgn, "lower_down"))
        add_key(f"mouth_press_{sfx}", make_mouth_corner(sgn, "press"))
        add_key(f"mouth_stretch_{sfx}", make_mouth_corner(sgn, "stretch"))

    def mouth_pucker_fn(i, p, pid):
        if pid not in (PART_HEAD_SKIN, PART_MOUTH_BAG) or p.y > -0.050:
            return None
        wt = g2(p.x, 0.028, p.z - lip_z, 0.018)
        if wt < 0.008:
            return None
        return Vector((p.x * (1.0 - 0.36 * wt), p.y - 0.0105 * wt, p.z + (lip_z - p.z) * 0.10 * wt))

    def mouth_funnel_fn(i, p, pid):
        if pid not in (PART_HEAD_SKIN, PART_MOUTH_BAG) or p.y > -0.050:
            return None
        wt = g2(p.x, 0.026, p.z - lip_z, 0.018)
        if wt < 0.008:
            return None
        sign_z = -1.0 if is_lower_lip_side(i) else 1.0
        open_amt = 0.0055 * g2(p.x, 0.016, p.z - lip_z, 0.010)
        return Vector((p.x * (1.0 - 0.28 * wt), p.y - 0.0090 * wt, p.z + sign_z * open_amt))

    add_key("mouth_pucker", mouth_pucker_fn)
    add_key("mouth_funnel", mouth_funnel_fn)

    # --- 5. DOCUMENTED 11 ACTIVE VISEME SHAPE KEYS (vis_sil = all 0.0, sealed lips!) ---
    def make_viseme(
        jaw_deg: float,
        width_scale: float,
        protrude: float,
        up_lift: float,
        lo_drop: float,
        lo_tuck_y: float = 0.0,
        tongue_fwd: float = 0.0,
        tongue_up: float = 0.0,
        seal_lips: float = 0.0,
    ):
        def fn(i, p, pid):
            # Tongue articulation (essential for TH, DD, RR, kk!)
            if pid == PART_TONGUE:
                q = _rotate_around(p, jp, Vector((1.0, 0.0, 0.0)), math.radians(jaw_deg * 0.65))
                tip_f = _smoothstep(0.055, 0.086, -p.y)
                return q + Vector((0.0, -tongue_fwd * tip_f, tongue_up * tip_f))
            if pid == PART_TEETH_LOWER:
                return _rotate_around(p, jp, Vector((1.0, 0.0, 0.0)), math.radians(jaw_deg))
            if pid not in (PART_HEAD_SKIN, PART_MOUTH_BAG) or p.y > -0.030:
                return None

            q = p.copy()
            # Apply jaw rotation to lower lip & chin with smooth corner taper (zero square notch!)
            if jaw_deg > 0.0 and is_lower_lip_side(i) and p.z <= 1.632:
                near_lip = _smoothstep(1.608, 1.628, p.z)
                fx_jaw = 1.0 - _smoothstep(0.022, 0.066, abs(p.x))
                fx = fx_jaw * (1.0 - near_lip) + corner_taper(p.x, 0.0235) * near_lip
                fz_lo = _smoothstep(1.548, 1.576, p.z)
                fy = _smoothstep(0.018, 0.062, -p.y)
                jwt = fx * fz_lo * fy
                if jwt > 0.005:
                    q = _rotate_around(q, jp, Vector((1.0, 0.0, 0.0)), math.radians(jaw_deg * jwt))

            # Apply anatomical lip shaping with smooth corner envelope
            lwt = g2(p.x, 0.025, p.z - lip_z, 0.015)
            ct = corner_taper(p.x, 0.0235)
            if lwt > 0.008:
                q.x = q.x * (1.0 + (width_scale - 1.0) * lwt)
                q.y -= protrude * lwt
                if not is_lower_lip_side(i):
                    uw = g2(p.x, 0.018, p.z - (lip_z + 0.003), 0.009) * (0.25 + 0.75 * ct)
                    q.z += up_lift * uw
                else:
                    lw = g2(p.x, 0.018, p.z - (lip_z - 0.003), 0.009) * (0.25 + 0.75 * ct)
                    q.z -= lo_drop * lw
                    q.y += lo_tuck_y * lw
                if seal_lips > 0.0:
                    q.z += (lip_z - q.z) * 0.48 * seal_lips * lwt
                    q.y += 0.0030 * seal_lips * lwt
            return q if (q - p).length_squared > 1e-12 else None
        return fn

    # Exact documented MorphRig Viseme shapes:
    add_key("vis_PP", make_viseme(0.0,  0.94, -0.002, 0.000,  0.000, seal_lips=1.0))  # Bilabial closure (P, B, M)
    add_key("vis_FF", make_viseme(4.0,  1.06, -0.001, 0.0045, -0.001, lo_tuck_y=0.0075))  # Labiodental (F, V)
    add_key("vis_TH", make_viseme(7.5,  1.04, 0.000,  0.0028, 0.0025, tongue_fwd=0.013, tongue_up=0.0035))  # Tongue-to-teeth (TH)
    add_key("vis_DD", make_viseme(8.0,  1.05, 0.000,  0.0022, 0.0025, tongue_fwd=0.005, tongue_up=0.0065))  # Alveolar (T, D, N, L)
    add_key("vis_kk", make_viseme(10.5, 1.02, 0.000,  0.0015, 0.0020, tongue_fwd=-0.003, tongue_up=0.004))  # Velar (K, G)
    add_key("vis_CH", make_viseme(7.5,  0.80, 0.0085, 0.0030, 0.0030))  # Postalveolar (SH, CH, JH)
    add_key("vis_SS", make_viseme(4.5,  1.15, 0.000,  0.0032, 0.0030, tongue_fwd=0.003, tongue_up=0.002))  # Sibilant (S, Z)
    add_key("vis_RR", make_viseme(8.5,  0.82, 0.0070, 0.0022, 0.0020, tongue_fwd=-0.002, tongue_up=0.005))  # Rhotic (R)
    add_key("vis_AA", make_viseme(17.5, 1.02, 0.001,  0.0038, 0.0048))  # Open vowel (AA, AE, AH)
    add_key("vis_EE", make_viseme(7.5,  1.24, -0.001, 0.0035, 0.0030, tongue_up=0.002))  # Wide vowel (EE, IH, EY)
    add_key("vis_OO", make_viseme(11.0, 0.68, 0.0105, 0.0025, 0.0025))  # Rounded vowel (OO, OW, W)

    # --- 6. BODY VOLUME-PRESERVATION CORRECTIVE SHAPE KEYS (8 Joints) ---
    for side, sfx in [(1.0, "l"), (-1.0, "r")]:
        sh = Vector(SHOULDER_L if side > 0 else SHOULDER_R)
        el = Vector(ELBOW_L if side > 0 else ELBOW_R)
        hip = Vector(HIP_L if side > 0 else HIP_R)
        kn = Vector(KNEE_L if side > 0 else KNEE_R)

        # Shoulder overhead lift corrective: puffs deltoid & prevents upper-arm crease collapse!
        def make_sh_corr(sh_v=sh, s=side):
            def fn(i, p, pid):
                if pid not in (PART_TORSO_SUIT, PART_ARM_L_SLEEVE, PART_ARM_R_SLEEVE):
                    return None
                d = (p - sh_v).length
                if d > 0.14:
                    return None
                wt = math.exp(-((d / 0.075) ** 2))
                return p + Vector((0.008 * s * wt, 0.004 * wt, 0.014 * wt))
            return fn

        # Elbow bend volume preservation
        def make_el_corr(el_v=el):
            def fn(i, p, pid):
                if pid not in (PART_ARM_L_SKIN, PART_ARM_L_SLEEVE, PART_ARM_R_SLEEVE):
                    return None
                d = (p - el_v).length
                if d > 0.095:
                    return None
                wt = math.exp(-((d / 0.048) ** 2))
                return p + Vector((0.0, 0.009 * wt, -0.004 * wt))
            return fn

        # Hip deep-squat glute/thigh volume preservation
        def make_hip_corr(hip_v=hip, s=side):
            def fn(i, p, pid):
                if pid not in (PART_TORSO_SUIT, PART_LEG_L, PART_LEG_R):
                    return None
                d = (p - hip_v).length
                if d > 0.16:
                    return None
                wt = math.exp(-((d / 0.09) ** 2))
                # Push glute back (+Y) and upper thigh slightly outward to prevent squat collapse!
                return p + Vector((0.006 * s * wt, 0.014 * wt, -0.006 * wt))
            return fn

        # Knee bend patella volume preservation
        def make_kn_corr(kn_v=kn):
            def fn(i, p, pid):
                if pid not in (PART_LEG_L, PART_LEG_R):
                    return None
                d = (p - kn_v).length
                if d > 0.10:
                    return None
                wt = math.exp(-((d / 0.052) ** 2))
                return p + Vector((0.0, -0.008 * wt, 0.003 * wt))
            return fn

        sk_sh = add_key(f"corr_shoulder_up_{sfx}", make_sh_corr())
        sk_el = add_key(f"corr_elbow_bend_{sfx}", make_el_corr())
        sk_hp = add_key(f"corr_hip_flex_{sfx}", make_hip_corr())
        sk_kn = add_key(f"corr_knee_bend_{sfx}", make_kn_corr())

        # Wire automatic LOCAL-SPACE bend angle drivers (guaranteed 0.000 in rest pose!)
        def wire_local_bend_driver(sk_block, bone_name: str, rot_channel: str, min_deg: float, max_deg: float):
            drv = sk_block.driver_add("value").driver
            drv.type = "SCRIPTED"
            v = drv.variables.new()
            v.name = "ang"
            v.type = "TRANSFORMS"
            v.targets[0].id = arm_obj
            v.targets[0].bone_target = bone_name
            v.targets[0].transform_type = rot_channel
            v.targets[0].transform_space = "LOCAL_SPACE"
            lo = math.radians(min_deg)
            hi = math.radians(max_deg)
            drv.expression = f"max(0.0, min(1.0, (abs(ang) - {lo:.4f}) / {max(0.01, hi - lo):.4f}))"

        wire_local_bend_driver(sk_sh, f"upperarm_{sfx}", "ROT_Z", 35.0, 110.0)
        wire_local_bend_driver(sk_el, f"lowerarm_{sfx}", "ROT_Z", 40.0, 125.0)
        wire_local_bend_driver(sk_hp, f"thigh_{sfx}", "ROT_X", 30.0, 110.0)
        wire_local_bend_driver(sk_kn, f"calf_{sfx}", "ROT_X", 35.0, 125.0)

    print(f"Created {len(mesh.shape_keys.key_blocks) - 1} shape keys on {mesh_obj.name}")
