"""MorphRig skeleton contract (single source of truth).

Blender coordinates, metres.  Character faces -Y, up is +Z, character LEFT is +X.
After FBX import into Unreal the same character faces +Y, up +Z, LEFT is +X
(Unreal maps Blender (x, y, z) -> (x, -y, z) and metres -> centimetres).

Every bone is described by head, tail, a Z-axis hint used for the bone roll,
a parent, and flags.  Deform bones are exported to Unreal; socket bones are
exported as well (they carry no weights) and are used as attach sockets.
Control bones are created by rig.py and never exported.
"""
import math

V = lambda *a: tuple(float(x) for x in a)


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def v_len(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def v_norm(a):
    l = v_len(a)
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-12 else (0.0, 0.0, 0.0)


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def mirror(p):
    return (-p[0], p[1], p[2])


# --------------------------------------------------------------------------
# key landmarks (left side; right side is mirrored in X)
# --------------------------------------------------------------------------
ARM_DOWN_DEG = 50.0                       # A-pose: 50 degrees below horizontal
ARM_DIR = V(math.cos(math.radians(ARM_DOWN_DEG)), 0.0, -math.sin(math.radians(ARM_DOWN_DEG)))
SHOULDER = V(0.185, 0.010, 1.455)
UPPERARM_LEN = 0.280
LOWERARM_LEN = 0.255
ELBOW = v_add(v_add(SHOULDER, v_mul(ARM_DIR, UPPERARM_LEN)), V(0.0, 0.010, 0.0))
WRIST = v_add(v_add(ELBOW, v_mul(ARM_DIR, LOWERARM_LEN)), V(0.0, -0.020, 0.0))
HAND_LEN = 0.096                          # wrist -> middle knuckle

# hand frame (left): Y along the fingers, Z out of the back of the hand,
# X toward the thumb/index side (which points forward, -Y world, in the A-pose)
HAND_Y = v_norm(ARM_DIR)
HAND_Z = v_norm(V(math.sin(math.radians(ARM_DOWN_DEG)), 0.0, math.cos(math.radians(ARM_DOWN_DEG))))
HAND_X = v_cross(HAND_Y, HAND_Z)
# thumb: the nail faces away from the palm centre, so its bones get their own roll
_td = v_norm((math.sin(math.radians(34.0)), math.cos(math.radians(34.0)), -0.18))
_n0 = (0.6, 0.0, 0.8)
_nd = sum(a * b for a, b in zip(_n0, _td))
_tn = v_norm(tuple(a - _nd * b for a, b in zip(_n0, _td)))
THUMB_Z = v_norm(v_add(v_add(v_mul(HAND_X, _tn[0]), v_mul(HAND_Y, _tn[1])), v_mul(HAND_Z, _tn[2])))

HIP = V(0.095, 0.000, 0.930)
KNEE = V(0.098, -0.012, 0.505)
ANKLE = V(0.095, 0.015, 0.085)
BALL = V(0.105, -0.115, 0.025)
TOE = V(0.112, -0.195, 0.018)

PELVIS = V(0.0, 0.010, 0.955)
SPINE1 = V(0.0, 0.010, 1.065)
SPINE2 = V(0.0, 0.012, 1.175)
SPINE3 = V(0.0, 0.016, 1.290)
NECK = V(0.0, 0.022, 1.500)
HEAD = V(0.0, 0.008, 1.615)
HEAD_TOP = V(0.0, 0.008, 1.800)
CLAV = V(0.022, -0.010, 1.470)

# face landmarks (left)
EYE_C = V(0.032, -0.066, 1.685)
EYE_R = 0.0140
BROW_IN = V(0.014, -0.094, 1.709)
BROW_MID = V(0.034, -0.093, 1.714)
BROW_OUT = V(0.053, -0.082, 1.707)
CHEEK = V(0.046, -0.074, 1.646)
LIP_UP = V(0.0, -0.099, 1.629)
LIP_LOW = V(0.0, -0.097, 1.611)
LIP_CORNER = V(0.027, -0.086, 1.620)
JAW = V(0.0, -0.005, 1.640)
CHIN = V(0.0, -0.082, 1.578)
TONGUE1 = V(0.0, -0.030, 1.598)
TONGUE2 = V(0.0, -0.048, 1.596)
TONGUE3 = V(0.0, -0.066, 1.594)
TONGUE_TIP = V(0.0, -0.082, 1.592)

# secondary motion
HAIR1 = V(0.0, 0.098, 1.700)
HAIR2 = V(0.0, 0.132, 1.660)
HAIR3 = V(0.0, 0.150, 1.600)
HAIR4 = V(0.0, 0.156, 1.540)
CABLE1 = V(-0.055, 0.128, 1.300)
CABLE2 = V(-0.060, 0.150, 1.220)
CABLE3 = V(-0.063, 0.156, 1.140)
CABLE4 = V(-0.066, 0.156, 1.060)

# right-arm devices (right forearm frame)
ARM_DIR_R = mirror(ARM_DIR)
DORSAL_R = v_norm(V(-math.sin(math.radians(ARM_DOWN_DEG)), 0.0, math.cos(math.radians(ARM_DOWN_DEG))))
ULNAR_R = V(0.0, 1.0, 0.0)                # right forearm ulnar side points backward
ELBOW_R = mirror(ELBOW)
WRIST_R = mirror(WRIST)
BLADE_LEN = 0.26
BLADE_RETRACT = 0.25                      # animated translation along ARM_DIR_R to extend
BLADE_OFF = v_add(v_mul(ULNAR_R, 0.034), v_mul(DORSAL_R, 0.006))
BLADE_HEAD = v_add(v_add(ELBOW_R, v_mul(ARM_DIR_R, 0.010)), BLADE_OFF)
BLADE_MID = v_add(BLADE_HEAD, v_mul(ARM_DIR_R, BLADE_LEN * 0.5))
BLADE_TIP = v_add(BLADE_HEAD, v_mul(ARM_DIR_R, BLADE_LEN))
CELL_POS = v_add(v_add(ELBOW_R, v_mul(ARM_DIR_R, 0.125)), v_mul(DORSAL_R, 0.043))
MUZZLE_POS = v_add(v_add(WRIST_R, v_mul(ARM_DIR_R, 0.012)), v_mul(DORSAL_R, 0.047))
BEACON_DOCK = V(0.178, 0.020, 0.955)

FINGERS = {
    # name: (base in hand frame x,y,z, splay degrees toward +X, lengths)
    "thumb":  (V(0.030, 0.024, -0.010), 34.0, (0.044, 0.033, 0.027)),
    "index":  (V(0.030, 0.092, 0.000), 6.0, (0.045, 0.026, 0.022)),
    "middle": (V(0.008, 0.096, 0.000), 0.0, (0.050, 0.030, 0.024)),
    "ring":   (V(-0.014, 0.090, 0.000), -5.0, (0.046, 0.028, 0.023)),
    "pinky":  (V(-0.034, 0.080, 0.000), -11.0, (0.036, 0.021, 0.020)),
}


def hand_point(p, side):
    """Hand-frame point -> armature space for side 'l' or 'r'."""
    q = v_add(v_add(WRIST, v_mul(HAND_X, p[0])), v_add(v_mul(HAND_Y, p[1]), v_mul(HAND_Z, p[2])))
    return q if side == "l" else mirror(q)


def hand_dir(d, side):
    q = v_add(v_add(v_mul(HAND_X, d[0]), v_mul(HAND_Y, d[1])), v_mul(HAND_Z, d[2]))
    return v_norm(q) if side == "l" else mirror(v_norm(q))


def finger_chain(name, side):
    base, splay, lens = FINGERS[name]
    a = math.radians(splay)
    if name == "thumb":
        d = v_norm((math.sin(a), math.cos(a), -0.18))
    else:
        d = v_norm((math.sin(a), math.cos(a), -0.04))
    pts = [hand_point(base, side)]
    for L in lens:
        pts.append(v_add(pts[-1], v_mul(hand_dir(d, side), L)))
    return pts


def build_bones():
    """Return the ordered list of exported bones (deform + socket + prop)."""
    B = []

    def add(name, parent, head, tail, zhint, role="deform", **kw):
        b = dict(name=name, parent=parent, head=tuple(head), tail=tuple(tail),
                 z_hint=tuple(zhint), role=role)
        b.update(kw)
        B.append(b)

    FWD = V(0.0, -1.0, 0.0)
    UP = V(0.0, 0.0, 1.0)

    # ---- core -----------------------------------------------------------
    add("root", None, V(0, 0, 0), V(0, 0.10, 0), UP, note="stable root at ground origin; root-motion carrier")
    add("pelvis", "root", PELVIS, SPINE1, FWD)
    add("spine_01", "pelvis", SPINE1, SPINE2, FWD)
    add("spine_02", "spine_01", SPINE2, SPINE3, FWD)
    add("spine_03", "spine_02", SPINE3, NECK, FWD)
    add("neck_01", "spine_03", NECK, HEAD, FWD)
    add("head", "neck_01", HEAD, HEAD_TOP, FWD)

    # ---- face -----------------------------------------------------------
    add("jaw", "head", JAW, CHIN, UP)
    add("tongue_01", "jaw", TONGUE1, TONGUE2, UP)
    add("tongue_02", "tongue_01", TONGUE2, TONGUE3, UP)
    add("tongue_03", "tongue_02", TONGUE3, TONGUE_TIP, UP)
    for s, sx in (("l", 1.0), ("r", -1.0)):
        m = (lambda p: p) if s == "l" else mirror
        add(f"eye_{s}", "head", m(EYE_C), v_add(m(EYE_C), V(0, -0.020, 0)), UP)
        add(f"eyelid_upper_{s}", "head", m(EYE_C), v_add(m(EYE_C), V(0, -0.020, 0.006)), UP)
        add(f"eyelid_lower_{s}", "head", m(EYE_C), v_add(m(EYE_C), V(0, -0.020, -0.006)), UP)
        add(f"brow_inner_{s}", "head", m(BROW_IN), v_add(m(BROW_IN), V(0, -0.012, 0.006)), UP)
        add(f"brow_mid_{s}", "head", m(BROW_MID), v_add(m(BROW_MID), V(0, -0.012, 0.006)), UP)
        add(f"brow_outer_{s}", "head", m(BROW_OUT), v_add(m(BROW_OUT), V(0, -0.012, 0.004)), UP)
        add(f"cheek_{s}", "head", m(CHEEK), v_add(m(CHEEK), V(0, -0.012, 0.0)), UP)
        add(f"lip_corner_{s}", "head", m(LIP_CORNER), v_add(m(LIP_CORNER), V(0, -0.010, 0.0)), UP)
    add("lip_upper", "head", LIP_UP, v_add(LIP_UP, V(0, -0.010, 0.0)), UP)
    add("lip_lower", "jaw", LIP_LOW, v_add(LIP_LOW, V(0, -0.010, 0.0)), UP)

    # ---- secondary motion ----------------------------------------------
    add("hair_01", "head", HAIR1, HAIR2, V(0, 1, 0), secondary=True)
    add("hair_02", "hair_01", HAIR2, HAIR3, V(0, 1, 0), secondary=True)
    add("hair_03", "hair_02", HAIR3, HAIR4, V(0, 1, 0), secondary=True)
    add("cable_01", "spine_03", CABLE1, CABLE2, V(0, 1, 0), secondary=True)
    add("cable_02", "cable_01", CABLE2, CABLE3, V(0, 1, 0), secondary=True)
    add("cable_03", "cable_02", CABLE3, CABLE4, V(0, 1, 0), secondary=True)

    # ---- arms -----------------------------------------------------------
    for s in ("l", "r"):
        m = (lambda p: p) if s == "l" else mirror
        zh = HAND_Z if s == "l" else mirror(HAND_Z)
        add(f"clavicle_{s}", "spine_03", m(CLAV), m(SHOULDER), zh)
        add(f"upperarm_{s}", f"clavicle_{s}", m(SHOULDER), m(ELBOW), zh)
        add(f"lowerarm_{s}", f"upperarm_{s}", m(ELBOW), m(WRIST), zh)
        add(f"hand_{s}", f"lowerarm_{s}", m(WRIST), v_add(m(WRIST), v_mul(m(ARM_DIR), HAND_LEN)), zh)
        add(f"lowerarm_twist_01_{s}", f"lowerarm_{s}", v_lerp(m(ELBOW), m(WRIST), 0.30),
            v_lerp(m(ELBOW), m(WRIST), 0.62), zh, note="forearm twist 33%")
        add(f"lowerarm_twist_02_{s}", f"lowerarm_{s}", v_lerp(m(ELBOW), m(WRIST), 0.62),
            m(WRIST), zh, note="forearm twist 66%")
        add(f"shoulder_def_{s}", f"clavicle_{s}", m(SHOULDER), v_add(m(SHOULDER), v_mul(m(ARM_DIR), 0.09)),
            zh, note="deltoid corrective: follows 45% of upper-arm rotation")
        for fname in ("thumb", "index", "middle", "ring", "pinky"):
            pts = finger_chain(fname, s)
            for i in range(3):
                parent = f"hand_{s}" if i == 0 else f"{fname}_0{i}_{s}"
                add(f"{fname}_0{i + 1}_{s}", parent, pts[i], pts[i + 1],
                    THUMB_Z if (s == "l" and fname == "thumb") else (mirror(THUMB_Z) if fname == "thumb" else zh))

    # ---- legs -----------------------------------------------------------
    for s in ("l", "r"):
        m = (lambda p: p) if s == "l" else mirror
        add(f"hip_def_{s}", "pelvis", m(HIP), v_add(m(HIP), V(0, 0, -0.10)), FWD,
            note="hip corrective: follows 45% of thigh rotation")
        add(f"thigh_{s}", "pelvis", m(HIP), m(KNEE), FWD)
        add(f"calf_{s}", f"thigh_{s}", m(KNEE), m(ANKLE), FWD)
        add(f"foot_{s}", f"calf_{s}", m(ANKLE), m(BALL), UP)
        add(f"ball_{s}", f"foot_{s}", m(BALL), m(TOE), UP)

    # ---- devices -------------------------------------------------------
    add("blade_01", "lowerarm_r", BLADE_HEAD, BLADE_MID, DORSAL_R,
        note="retractable forearm blade; rest = retracted, translate +%.2f m along local +Y to extend" % BLADE_RETRACT)
    add("blade_02", "blade_01", BLADE_MID, BLADE_TIP, DORSAL_R)
    add("prop_cell", "lowerarm_r", CELL_POS, v_add(CELL_POS, v_mul(ARM_DIR_R, 0.035)), DORSAL_R, role="prop",
        note="removable power cell; follows the forearm, baked to follow the left hand between reload markers")
    add("prop_beacon", "pelvis", BEACON_DOCK, v_add(BEACON_DOCK, V(0, 0, 0.05)), FWD, role="prop",
        note="deployable beacon/drone; docked on the left hip, baked to follow the hand between deploy markers")

    # ---- sockets -------------------------------------------------------
    palm_l = hand_point(V(0.0, 0.070, -0.016), "l")
    palm_r = mirror(palm_l)
    add("socket_hand_l", "hand_l", palm_l, v_add(palm_l, v_mul(ARM_DIR, 0.04)), HAND_Z, role="socket",
        note="left palm grip point")
    add("socket_hand_r", "hand_r", palm_r, v_add(palm_r, v_mul(ARM_DIR_R, 0.04)), mirror(HAND_Z), role="socket",
        note="right palm grip point")
    add("socket_emitter_muzzle", "lowerarm_r", MUZZLE_POS, v_add(MUZZLE_POS, v_mul(ARM_DIR_R, 0.05)), DORSAL_R,
        role="socket", note="wrist emitter muzzle; local +Y is the firing direction")
    add("socket_blade_base", "blade_01", BLADE_HEAD, v_add(BLADE_HEAD, v_mul(ARM_DIR_R, 0.04)), DORSAL_R,
        role="socket", note="blade base anchor")
    add("socket_blade_tip", "blade_02", BLADE_TIP, v_add(BLADE_TIP, v_mul(ARM_DIR_R, 0.02)), DORSAL_R,
        role="socket", note="blade tip anchor")
    add("socket_cell", "lowerarm_r", CELL_POS, v_add(CELL_POS, v_mul(ARM_DIR_R, 0.03)), DORSAL_R, role="socket",
        note="power cell slot in the right forearm housing; local +Z is the pull-out direction")
    add("socket_beacon_dock", "pelvis", BEACON_DOCK, v_add(BEACON_DOCK, V(0, 0, 0.04)), FWD, role="socket",
        note="beacon dock on the left hip")
    add("socket_fx_core", "spine_03", V(0, -0.105, 1.330), V(0, -0.145, 1.330), UP, role="socket",
        note="chest effect anchor (self cast / channel)")
    add("socket_fx_ground", "root", V(0, 0, 0), V(0, 0, 0.10), FWD, role="socket",
        note="ground effect anchor under the root")
    return B


BONES = build_bones()
BONE_BY_NAME = {b["name"]: b for b in BONES}

SOCKETS = [b["name"] for b in BONES if b["role"] == "socket"]
DEFORM = [b["name"] for b in BONES if b["role"] == "deform"]
FACE_BONES = [b["name"] for b in BONES if b["name"] in (
    "jaw", "tongue_01", "tongue_02", "tongue_03", "eye_l", "eye_r",
    "eyelid_upper_l", "eyelid_lower_l", "eyelid_upper_r", "eyelid_lower_r",
    "brow_inner_l", "brow_mid_l", "brow_outer_l", "brow_inner_r", "brow_mid_r", "brow_outer_r",
    "cheek_l", "cheek_r", "lip_upper", "lip_lower", "lip_corner_l", "lip_corner_r")]

# face control channels (0..1 or -1..1); the Blender rig drives the face bones from
# these and the Unreal controller blends one sweep clip per channel.
FACE_CHANNELS = [
    ("eye_l_yaw", -1, 1, "left eye yaw (+ = character left)"),
    ("eye_l_pitch", -1, 1, "left eye pitch (+ = up); eyelids follow"),
    ("eye_r_yaw", -1, 1, "right eye yaw (+ = character left)"),
    ("eye_r_pitch", -1, 1, "right eye pitch (+ = up); eyelids follow"),
    ("blink_l", 0, 1, "left upper/lower lid closure"),
    ("blink_r", 0, 1, "right upper/lower lid closure"),
    ("squint_l", 0, 1, "left lower lid raise + cheek"),
    ("squint_r", 0, 1, "right lower lid raise + cheek"),
    ("brow_up_l", 0, 1, "left brow raise (inner+mid+outer)"),
    ("brow_up_r", 0, 1, "right brow raise"),
    ("brow_down_l", 0, 1, "left brow lower/furrow"),
    ("brow_down_r", 0, 1, "right brow lower/furrow"),
    ("brow_inner_up_l", 0, 1, "left inner brow raise (concern)"),
    ("brow_inner_up_r", 0, 1, "right inner brow raise"),
    ("brow_outer_up_l", 0, 1, "left outer brow raise (surprise)"),
    ("brow_outer_up_r", 0, 1, "right outer brow raise"),
    ("cheek_raise_l", 0, 1, "left cheek raise"),
    ("cheek_raise_r", 0, 1, "right cheek raise"),
    ("jaw_open", 0, 1, "jaw opening"),
    ("jaw_side", -1, 1, "jaw lateral shift (+ = character left)"),
    ("lip_upper_raise", 0, 1, "upper lip raise"),
    ("lip_lower_drop", 0, 1, "lower lip drop"),
    ("lip_corner_l", -1, 1, "left mouth corner (+ = up/out, - = down)"),
    ("lip_corner_r", -1, 1, "right mouth corner (+ = up/out, - = down)"),
    ("lip_width", -1, 1, "mouth width (+ = wide, - = narrow)"),
    ("lip_pucker", 0, 1, "rounded pucker"),
    ("lip_funnel", 0, 1, "open rounded funnel"),
    ("lips_press", 0, 1, "lip press / closure"),
    ("tongue_up", 0, 1, "tongue tip up to upper teeth"),
    ("tongue_down", 0, 1, "tongue tip down"),
    ("tongue_out", 0, 1, "tongue protrusion"),
]


if __name__ == "__main__":
    import json
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "skeleton_and_sockets.json"
    doc = {
        "schema": "morphrig.skeleton/1",
        "units": {"blender": "metres", "unreal": "centimetres", "blender_to_unreal_scale": 100.0},
        "axes": {
            "blender": {"up": "+Z", "forward_character": "-Y", "character_left": "+X", "handedness": "right"},
            "unreal": {"up": "+Z", "forward_character": "+Y", "character_left": "+X", "handedness": "left",
                       "mapping": "UE(x,y,z) = 100 * Blender(x,-y,z)"},
            "bone_local": "Blender bones point along local +Y (head->tail); roll set from z_hint",
        },
        "rest_pose": "A-pose, arms %.0f deg below horizontal, feet on z=0, ground origin at root" % ARM_DOWN_DEG,
        "character_height_m": 1.80,
        "counts": {"deform_bones": len(DEFORM), "socket_bones": len(SOCKETS),
                   "prop_bones": len([b for b in BONES if b["role"] == "prop"]),
                   "exported_bones": len(BONES), "face_bones": len(FACE_BONES),
                   "face_channels": len(FACE_CHANNELS)},
        "bones": [
            {"name": b["name"], "parent": b["parent"], "role": b["role"],
             "head": [round(c, 5) for c in b["head"]], "tail": [round(c, 5) for c in b["tail"]],
             "length": round(v_len(v_sub(b["tail"], b["head"])), 5),
             "z_hint": [round(c, 4) for c in b["z_hint"]],
             "unreal_head_cm": [round(b["head"][0] * 100, 3), round(-b["head"][1] * 100, 3), round(b["head"][2] * 100, 3)],
             **({"note": b["note"]} if "note" in b else {}),
             **({"secondary": True} if b.get("secondary") else {})}
            for b in BONES],
        "sockets": [
            {"name": b["name"], "bone": b["parent"], "note": b.get("note", ""),
             "position": [round(c, 5) for c in b["head"]],
             "axis": [round(c, 5) for c in v_norm(v_sub(b["tail"], b["head"]))]}
            for b in BONES if b["role"] == "socket"],
        "face_channels": [{"name": n, "min": lo, "max": hi, "description": d} for n, lo, hi, d in FACE_CHANNELS],
        "secondary_motion": {"hair": ["hair_01", "hair_02", "hair_03"], "cable": ["cable_01", "cable_02", "cable_03"]},
        "blade": {"bones": ["blade_01", "blade_02"], "extend_translation_m": BLADE_RETRACT,
                  "extend_axis": "blade_01 local +Y (along the right forearm)"},
    }
    with open(out, "w") as f:
        json.dump(doc, f, indent=1)
    print("wrote", out, "bones", len(BONES), "deform", len(DEFORM), "sockets", len(SOCKETS))
