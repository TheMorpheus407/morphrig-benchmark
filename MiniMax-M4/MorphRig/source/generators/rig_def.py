"""Control-rig definition (pure data) shared by the solver (pose.py) and the
Blender rig (rig.py): control/mechanism bones, driver tables for fingers, face
and foot roll, custom-property ranges, expression presets and visemes.

Nothing in here needs Blender.
"""
import math
import numpy as np

import skeleton_def as S
from skeleton_def import V, v_add, v_sub, v_mul, v_norm, mirror
from mathutil import (axis_angle, euler_xyz_to_mat, mat_to_euler_xyz, rest_rot)

FWD = V(0.0, -1.0, 0.0)
UP = V(0.0, 0.0, 1.0)

# ---------------------------------------------------------------------------
# control + mechanism bones
# ---------------------------------------------------------------------------


def _b(name, parent, head, tail, zh, kind="ctrl", note=""):
    return dict(name=name, parent=parent, head=tuple(float(c) for c in head),
                tail=tuple(float(c) for c in tail), z_hint=tuple(float(c) for c in zh),
                kind=kind, note=note)


def control_bones():
    """Control ('ctrl') and mechanism ('mch') bones.  Controls are never exported."""
    B = []
    B.append(_b("ctrl_root", None, V(0, 0, 0), V(0, 0.25, 0), UP,
                note="global root: translation / yaw / uniform scale of the whole character"))
    B.append(_b("ctrl_pelvis", "ctrl_root", S.PELVIS, S.SPINE1, FWD, note="centre of gravity"))
    B.append(_b("ctrl_spine_01", "ctrl_pelvis", S.SPINE1, S.SPINE2, FWD))
    B.append(_b("ctrl_spine_02", "ctrl_spine_01", S.SPINE2, S.SPINE3, FWD))
    B.append(_b("ctrl_spine_03", "ctrl_spine_02", S.SPINE3, S.NECK, FWD, note="chest"))
    B.append(_b("ctrl_neck", "ctrl_spine_03", S.NECK, S.HEAD, FWD))
    B.append(_b("ctrl_head", "ctrl_neck", S.HEAD, S.HEAD_TOP, FWD))
    B.append(_b("ctrl_face", "ctrl_head", V(0, -0.16, 1.66), V(0, -0.16, 1.71), FWD,
                note="carries the 31 face channel properties"))
    B.append(_b("ctrl_look", "ctrl_root", V(0, -0.60, 1.66), V(0, -0.60, 1.71), FWD,
                note="look-at target; property 'look_w' turns the head (1.0) and neck (0.4) toward it"))
    for i in (1, 2, 3):
        par = "ctrl_head" if i == 1 else f"ctrl_hair_0{i - 1}"
        h, t = S.BONE_BY_NAME[f"hair_0{i}"]["head"], S.BONE_BY_NAME[f"hair_0{i}"]["tail"]
        B.append(_b(f"ctrl_hair_0{i}", par, h, t, V(0, 1, 0), note="ponytail secondary motion (baked or simulated)"))
    for i in (1, 2, 3):
        par = "ctrl_spine_03" if i == 1 else f"ctrl_cable_0{i - 1}"
        h, t = S.BONE_BY_NAME[f"cable_0{i}"]["head"], S.BONE_BY_NAME[f"cable_0{i}"]["tail"]
        B.append(_b(f"ctrl_cable_0{i}", par, h, t, V(0, 1, 0), note="cable secondary motion (baked or simulated)"))
    B.append(_b("ctrl_devices", "ctrl_spine_03", V(-0.10, -0.20, 1.40), V(-0.10, -0.20, 1.46), FWD,
                note="carries blade / cell / beacon properties"))
    B.append(_b("ctrl_beacon_world", "ctrl_root", S.BEACON_DOCK, v_add(S.BEACON_DOCK, V(0, 0, 0.05)), FWD,
                note="where the deployed beacon sits (root space)"))
    for s in ("l", "r"):
        m = (lambda p: p) if s == "l" else mirror
        zh = S.HAND_Z if s == "l" else mirror(S.HAND_Z)
        adir = S.ARM_DIR if s == "l" else S.ARM_DIR_R
        B.append(_b(f"ctrl_clavicle_{s}", "ctrl_spine_03", m(S.CLAV), m(S.SHOULDER), zh))
        B.append(_b(f"ctrl_upperarm_{s}", f"ctrl_clavicle_{s}", m(S.SHOULDER), m(S.ELBOW), zh, note="FK upper arm"))
        B.append(_b(f"ctrl_lowerarm_{s}", f"ctrl_upperarm_{s}", m(S.ELBOW), m(S.WRIST), zh, note="FK forearm"))
        B.append(_b(f"ctrl_hand_{s}", f"ctrl_lowerarm_{s}", m(S.WRIST), v_add(m(S.WRIST), v_mul(m(S.ARM_DIR), S.HAND_LEN)), zh,
                    note="FK wrist"))
        B.append(_b(f"ctrl_fingers_{s}", f"ctrl_hand_{s}", m(S.WRIST), v_add(m(S.WRIST), v_mul(m(S.ARM_DIR), 0.04)), zh,
                    note="carries the finger curl / spread properties"))
        B.append(_b(f"ctrl_hand_ik_{s}", "ctrl_root", m(S.WRIST), v_add(m(S.WRIST), v_mul(m(S.ARM_DIR), S.HAND_LEN)), zh,
                    note="IK hand target (property 'ik' = IK/FK blend)"))
        B.append(_b(f"ctrl_elbow_pole_{s}", "ctrl_root", v_add(m(S.ELBOW), V(0, 0.30, 0)),
                    v_add(m(S.ELBOW), V(0, 0.35, 0)), UP, note="elbow pole vector"))
        B.append(_b(f"mch_hand_twist_{s}", f"lowerarm_{s}", m(S.ELBOW), m(S.WRIST), zh, kind="mch",
                    note="extracts the wrist twist for the forearm twist bones"))
        # props held in the left hand keep their own orientation, placed at the palm grip socket
        grip = S.BONE_BY_NAME["socket_hand_l"]["head"]
        B.append(_b("mch_cell_in_hand_l", "hand_l", grip, v_add(grip, v_mul(S.ARM_DIR_R, 0.035)), S.DORSAL_R, kind="mch",
                    note="power cell held in the left hand"))
        B.append(_b("mch_beacon_in_hand_l", "hand_l", grip, v_add(grip, V(0, 0, 0.05)), FWD, kind="mch",
                    note="beacon held in the left hand"))
        B.append(_b(f"ctrl_thigh_{s}", "ctrl_pelvis", m(S.HIP), m(S.KNEE), FWD, note="FK thigh"))
        B.append(_b(f"ctrl_calf_{s}", f"ctrl_thigh_{s}", m(S.KNEE), m(S.ANKLE), FWD, note="FK shin"))
        B.append(_b(f"ctrl_foot_{s}", f"ctrl_calf_{s}", m(S.ANKLE), m(S.BALL), UP, note="FK ankle"))
        B.append(_b(f"ctrl_ball_{s}", f"ctrl_foot_{s}", m(S.BALL), m(S.TOE), UP, note="FK toes"))
        B.append(_b(f"ctrl_foot_ik_{s}", "ctrl_root", m(S.ANKLE), m(S.BALL), UP,
                    note="IK foot target (properties: ik, heel_lift, toe_lift, toe_bend)"))
        heel = V(m(S.ANKLE)[0], m(S.ANKLE)[1] + 0.05, 0.0)
        B.append(_b(f"mch_heel_{s}", f"ctrl_foot_ik_{s}", heel, m(S.BALL), UP, kind="mch", note="toe-lift pivot (heel)"))
        B.append(_b(f"mch_ball_{s}", f"mch_heel_{s}", m(S.BALL), m(S.TOE), UP, kind="mch", note="heel-lift pivot (ball)"))
        B.append(_b(f"mch_ankle_{s}", f"mch_ball_{s}", m(S.ANKLE), m(S.BALL), UP, kind="mch", note="rolled ankle = leg IK target"))
        B.append(_b(f"mch_toe_{s}", f"mch_heel_{s}", m(S.BALL), m(S.TOE), UP, kind="mch", note="toes stay flat during heel lift"))
        B.append(_b(f"ctrl_knee_pole_{s}", "ctrl_root", v_add(m(S.KNEE), V(0, -0.35, 0)),
                    v_add(m(S.KNEE), V(0, -0.40, 0)), UP, note="knee pole vector"))
    return B


# IK pole angles (degrees) calibrated so the Blender IK chains reproduce the solver's joint
# positions; see rig.calibrate_poles().  They depend only on the rest orientation of the chains.
POLE_ANGLE = {"lowerarm_l": -180.0, "lowerarm_r": 0.0, "calf_l": 90.0, "calf_r": 90.0}

CTRL = control_bones()
CTRL_BY_NAME = {b["name"]: b for b in CTRL}
CTRL_REST = {b["name"]: rest_rot(b) for b in CTRL}
CTRL_HEAD = {b["name"]: np.array(b["head"], dtype=float) for b in CTRL}
CTRL_PARENT = {b["name"]: b["parent"] for b in CTRL}

# ---------------------------------------------------------------------------
# foot roll
# ---------------------------------------------------------------------------
FOOT = dict(heel_back=0.05, toe_lift_deg=35.0, heel_lift_deg=60.0, toe_bend_deg=50.0)

# ---------------------------------------------------------------------------
# fingers
# ---------------------------------------------------------------------------
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
FINGER_CURL_DEG = {"thumb": (30.0, 45.0, 70.0), "index": (80.0, 100.0, 70.0),
                   "middle": (82.0, 100.0, 70.0), "ring": (80.0, 98.0, 68.0), "pinky": (75.0, 92.0, 64.0)}
FINGER_SPREAD_DEG = {"index": 12.0, "middle": 2.0, "ring": -10.0, "pinky": -22.0}
THUMB_OPP_DEG = 45.0


def finger_defaults():
    d = {"curl": 0.15, "thumb": 0.15, "spread": 0.0, "thumb_opp": 0.0}
    for f in FINGERS:
        if f != "thumb":
            d[f] = 0.0
        for i in (1, 2, 3):
            d[f"{f}_0{i}"] = 0.0
    return d


def _build_finger_tables():
    tabs = {}
    for side in ("l", "r"):
        sgn = 1.0 if side == "l" else -1.0
        hy = V(*(S.HAND_Y if side == "l" else mirror(S.HAND_Y)))
        hz = V(*(S.HAND_Z if side == "l" else mirror(S.HAND_Z)))
        t = {}

        def add(bone, param, axis, deg):
            e = mat_to_euler_xyz(axis_angle(axis, deg))
            t.setdefault(bone, []).append((param, tuple(float(c) for c in e)))

        for f in FINGERS:
            for i in (1, 2, 3):
                bone = f"{f}_0{i}_{side}"
                c = FINGER_CURL_DEG[f][i - 1]
                if f == "thumb":
                    add(bone, "thumb", (1, 0, 0), -c)
                else:
                    add(bone, "curl", (1, 0, 0), -c)
                    add(bone, f, (1, 0, 0), -c)
                add(bone, f"{f}_0{i}", (1, 0, 0), -c)
                rr = rest_rot(S.BONE_BY_NAME[bone])
                if i == 1 and f != "thumb":
                    add(bone, "spread", rr.T @ hz, -sgn * FINGER_SPREAD_DEG[f])
                if i == 1 and f == "thumb":
                    add(bone, "thumb_opp", rr.T @ hy, sgn * THUMB_OPP_DEG)
        tabs[side] = t
    return tabs


FINGER_TABLES = _build_finger_tables()

# ---------------------------------------------------------------------------
# face: channel -> bone deltas
# ---------------------------------------------------------------------------
# Authored as rest-pose armature-space values: rotation = XYZ euler in armature
# axes (x: +pitch tips forward/down, y: +roll tips up-vector toward +X (left),
# z: +yaw turns toward the character's left), loc = metres in armature axes.
# Converted to bone-local XYZ euler / local translation below.
FACE_WORLD = {
    "eye_l_yaw": [("eye_l", (0, 0, 30), None)],
    "eye_l_pitch": [("eye_l", (-25, 0, 0), None), ("eyelid_upper_l", (-10, 0, 0), None), ("eyelid_lower_l", (-6, 0, 0), None)],
    "eye_r_yaw": [("eye_r", (0, 0, 30), None)],
    "eye_r_pitch": [("eye_r", (-25, 0, 0), None), ("eyelid_upper_r", (-10, 0, 0), None), ("eyelid_lower_r", (-6, 0, 0), None)],
    "blink_l": [("eyelid_upper_l", (38, 0, 0), None), ("eyelid_lower_l", (-6, 0, 0), None)],
    "blink_r": [("eyelid_upper_r", (38, 0, 0), None), ("eyelid_lower_r", (-6, 0, 0), None)],
    "squint_l": [("eyelid_lower_l", (-14, 0, 0), None), ("cheek_l", None, (0, 0, 0.003))],
    "squint_r": [("eyelid_lower_r", (-14, 0, 0), None), ("cheek_r", None, (0, 0, 0.003))],
    "brow_up_l": [("brow_inner_l", None, (0, 0, 0.006)), ("brow_mid_l", None, (0, 0, 0.007)), ("brow_outer_l", None, (0, 0, 0.006))],
    "brow_up_r": [("brow_inner_r", None, (0, 0, 0.006)), ("brow_mid_r", None, (0, 0, 0.007)), ("brow_outer_r", None, (0, 0, 0.006))],
    "brow_down_l": [("brow_inner_l", None, (0, 0, -0.006)), ("brow_mid_l", None, (0, 0, -0.005)), ("brow_outer_l", None, (0, 0, -0.002))],
    "brow_down_r": [("brow_inner_r", None, (0, 0, -0.006)), ("brow_mid_r", None, (0, 0, -0.005)), ("brow_outer_r", None, (0, 0, -0.002))],
    "brow_inner_up_l": [("brow_inner_l", None, (0, 0, 0.007)), ("brow_mid_l", None, (0, 0, 0.003))],
    "brow_inner_up_r": [("brow_inner_r", None, (0, 0, 0.007)), ("brow_mid_r", None, (0, 0, 0.003))],
    "brow_outer_up_l": [("brow_outer_l", None, (0, 0, 0.007)), ("brow_mid_l", None, (0, 0, 0.003))],
    "brow_outer_up_r": [("brow_outer_r", None, (0, 0, 0.007)), ("brow_mid_r", None, (0, 0, 0.003))],
    "cheek_raise_l": [("cheek_l", None, (0, -0.001, 0.005))],
    "cheek_raise_r": [("cheek_r", None, (0, -0.001, 0.005))],
    "jaw_open": [("jaw", (24, 0, 0), None)],
    "jaw_side": [("jaw", None, (0.004, 0, 0))],
    "lip_upper_raise": [("lip_upper", None, (0, 0, 0.005))],
    "lip_lower_drop": [("lip_lower", None, (0, 0, -0.005))],
    "lip_corner_l": [("lip_corner_l", None, (0.004, 0.003, 0.006))],
    "lip_corner_r": [("lip_corner_r", None, (-0.004, 0.003, 0.006))],
    "lip_width": [("lip_corner_l", None, (0.004, 0, 0)), ("lip_corner_r", None, (-0.004, 0, 0))],
    "lip_pucker": [("lip_corner_l", None, (-0.006, -0.005, 0)), ("lip_corner_r", None, (0.006, -0.005, 0)),
                   ("lip_upper", None, (0, -0.004, 0)), ("lip_lower", None, (0, -0.004, 0))],
    "lip_funnel": [("lip_corner_l", None, (-0.004, -0.004, 0)), ("lip_corner_r", None, (0.004, -0.004, 0)),
                   ("lip_upper", None, (0, -0.004, 0.002)), ("lip_lower", None, (0, -0.004, -0.002))],
    "lips_press": [("lip_upper", None, (0, 0.002, -0.002)), ("lip_lower", None, (0, 0.002, 0.002))],
    "tongue_up": [("tongue_01", (-20, 0, 0), None), ("tongue_02", (-20, 0, 0), None), ("tongue_03", (-25, 0, 0), None)],
    "tongue_down": [("tongue_01", (20, 0, 0), None), ("tongue_02", (20, 0, 0), None), ("tongue_03", (20, 0, 0), None)],
    "tongue_out": [("tongue_01", None, (0, -0.012, 0)), ("tongue_02", None, (0, -0.006, 0))],
}


def _build_face_table():
    tab = {}
    for ch, entries in FACE_WORLD.items():
        d = {}
        for bone, rot, loc in entries:
            rr = rest_rot(S.BONE_BY_NAME[bone])
            r = (0.0, 0.0, 0.0)
            if rot is not None:
                r = tuple(float(c) for c in mat_to_euler_xyz(rr.T @ euler_xyz_to_mat(rot) @ rr))
            l = (0.0, 0.0, 0.0)
            if loc is not None:
                l = tuple(float(c) for c in (rr.T @ np.array(loc, dtype=float)))
            d[bone] = (r, l)
        tab[ch] = d
    return tab


FACE_TABLE = _build_face_table()
FACE_BONES_DRIVEN = sorted({b for d in FACE_TABLE.values() for b in d})

# expression presets and visemes: channel -> weight
EXPRESSIONS = {
    "expr_neutral": {},
    "expr_joy": {"lip_corner_l": 0.85, "lip_corner_r": 0.85, "cheek_raise_l": 0.6, "cheek_raise_r": 0.6,
                 "squint_l": 0.35, "squint_r": 0.35, "brow_up_l": 0.25, "brow_up_r": 0.25,
                 "jaw_open": 0.12, "lip_width": 0.4},
    "expr_anger": {"brow_down_l": 1.0, "brow_down_r": 1.0, "squint_l": 0.5, "squint_r": 0.5,
                   "lip_corner_l": -0.55, "lip_corner_r": -0.55, "lips_press": 0.4, "jaw_open": 0.05},
    "expr_concern": {"brow_inner_up_l": 1.0, "brow_inner_up_r": 1.0, "brow_down_l": 0.2, "brow_down_r": 0.2,
                     "lip_corner_l": -0.45, "lip_corner_r": -0.45, "jaw_open": 0.05, "blink_l": 0.15, "blink_r": 0.15},
    "expr_surprise": {"brow_up_l": 1.0, "brow_up_r": 1.0, "brow_outer_up_l": 0.6, "brow_outer_up_r": 0.6,
                      "jaw_open": 0.55, "lip_funnel": 0.2, "eye_l_pitch": 0.25, "eye_r_pitch": 0.25},
    "expr_pain": {"squint_l": 0.9, "squint_r": 0.9, "brow_down_l": 0.7, "brow_down_r": 0.7,
                  "brow_inner_up_l": 0.5, "brow_inner_up_r": 0.5, "lip_corner_l": -0.6, "lip_corner_r": -0.6,
                  "lips_press": 0.5, "jaw_open": 0.15, "cheek_raise_l": 0.5, "cheek_raise_r": 0.5},
    "expr_focus": {"brow_down_l": 0.6, "brow_down_r": 0.6, "squint_l": 0.35, "squint_r": 0.35,
                   "lips_press": 0.3, "lip_width": -0.1},
}
VISEMES = {
    "vis_sil": {},
    "vis_PP": {"lips_press": 1.0},
    "vis_FF": {"lip_lower_drop": 0.25, "lip_upper_raise": 0.3, "jaw_open": 0.08, "lips_press": 0.3},
    "vis_AA": {"jaw_open": 0.75, "lip_upper_raise": 0.2, "lip_lower_drop": 0.3, "tongue_down": 0.3},
    "vis_EE": {"jaw_open": 0.3, "lip_width": 0.7, "lip_corner_l": 0.3, "lip_corner_r": 0.3, "tongue_up": 0.4},
    "vis_OO": {"jaw_open": 0.35, "lip_pucker": 0.8, "lip_funnel": 0.3},
    "vis_TH": {"jaw_open": 0.2, "tongue_out": 0.35, "tongue_up": 0.3},
    "vis_DD": {"jaw_open": 0.18, "tongue_up": 0.8},
    "vis_KK": {"jaw_open": 0.3, "tongue_down": 0.2, "lip_width": 0.2},
    "vis_CH": {"jaw_open": 0.2, "lip_funnel": 0.7, "lip_pucker": 0.3},
    "vis_RR": {"jaw_open": 0.2, "lip_funnel": 0.5, "tongue_up": 0.3},
}

# ---------------------------------------------------------------------------
# custom properties on control bones: name -> (min, max, default)
# ---------------------------------------------------------------------------


def bone_properties():
    props = {"ctrl_face": {n: (float(lo), float(hi), 0.0) for n, lo, hi, _ in S.FACE_CHANNELS},
             "ctrl_devices": {"blade": (0.0, 1.0, 0.0), "cell_in_hand": (0.0, 1.0, 0.0),
                              "beacon_in_hand": (0.0, 1.0, 0.0), "beacon_deployed": (0.0, 1.0, 0.0)},
             "ctrl_look": {"look_w": (0.0, 1.0, 0.0)}}
    for s in ("l", "r"):
        fd = finger_defaults()
        props[f"ctrl_fingers_{s}"] = {
            k: ((-1.0, 1.0, v) if k in ("spread",) or k.endswith(("_01", "_02", "_03")) else (0.0, 1.3, v))
            for k, v in fd.items()}
        props[f"ctrl_hand_ik_{s}"] = {"ik": (0.0, 1.0, 1.0)}
        props[f"ctrl_foot_ik_{s}"] = {"ik": (0.0, 1.0, 1.0), "heel_lift": (0.0, 1.0, 0.0),
                                      "toe_lift": (0.0, 1.0, 0.0), "toe_bend": (0.0, 1.0, 0.0)}
    return props


# ---------------------------------------------------------------------------
# drivers: (bone, data_path, index, [(variable, owner_bone, property, coefficient)])
# ---------------------------------------------------------------------------


def drivers():
    out = []
    for s in ("l", "r"):
        for bone, params in FINGER_TABLES[s].items():
            for ax in range(3):
                terms = [(p, f"ctrl_fingers_{s}", p, c[ax]) for p, c in params if abs(c[ax]) > 1e-6]
                if terms:
                    out.append((bone, "rotation_euler", ax, terms))
        out.append((f"mch_heel_{s}", "rotation_euler", 0, [("toe_lift", f"ctrl_foot_ik_{s}", "toe_lift", FOOT["toe_lift_deg"])]))
        out.append((f"mch_ball_{s}", "rotation_euler", 0, [("heel_lift", f"ctrl_foot_ik_{s}", "heel_lift", -FOOT["heel_lift_deg"])]))
        out.append((f"mch_toe_{s}", "rotation_euler", 0, [("heel_lift", f"ctrl_foot_ik_{s}", "heel_lift", FOOT["heel_lift_deg"]),
                                                          ("toe_bend", f"ctrl_foot_ik_{s}", "toe_bend", FOOT["toe_bend_deg"])]))
    # one driver per (bone, path, index): accumulate the terms of every channel that touches it
    acc = {}
    for ch, d in FACE_TABLE.items():
        for bone, (rot, loc) in d.items():
            for ax in range(3):
                if abs(rot[ax]) > 1e-6:
                    acc.setdefault((bone, "rotation_euler", ax), []).append((ch, "ctrl_face", ch, rot[ax]))
                if abs(loc[ax]) > 1e-7:
                    acc.setdefault((bone, "location", ax), []).append((ch, "ctrl_face", ch, loc[ax]))
    out.extend((bone, path, ax, terms) for (bone, path, ax), terms in acc.items())
    out.append(("blade_01", "location", 1, [("blade", "ctrl_devices", "blade", S.BLADE_RETRACT)]))
    return out


def driver_expression(terms):
    return " + ".join(f"{c:.6f}*v{i}" for i, (_, _, _, c) in enumerate(terms))


if __name__ == "__main__":
    print("control bones", len(CTRL))
    print("finger table l", {k: len(v) for k, v in FINGER_TABLES["l"].items()})
    print("face bones driven", FACE_BONES_DRIVEN)
    print("drivers", len(drivers()))
    print("jaw_open", FACE_TABLE["jaw_open"])
    print("thumb_01_l", FINGER_TABLES["l"]["thumb_01_l"])
    print("index_01_l", FINGER_TABLES["l"]["index_01_l"])
