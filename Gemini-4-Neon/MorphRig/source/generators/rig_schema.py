#!/usr/bin/env python3
"""Single source of truth for MorphRig Operative proportions, skeleton hierarchy, sockets, and facial rig schema."""

import math
from dataclasses import dataclass

# Global coordinate conventions:
#   Blender: 1.0 unit = 1.0 meter, Right-handed, -Y Forward, +X Character-Left, +Z Up.
#   Standing neutral height = exact 1.800 m (boot soles at Z = 0.000, crown of hair at Z = 1.800).
#   Unreal Engine 5: 1.0 unit = 1.0 cm (180.0 cm tall), imported cleanly at scale 1.0.

CHARACTER_HEIGHT_M = 1.800

# Key anatomical landmarks (in meters, Blender space: +X = Character Left, -X = Character Right, -Y = Front, +Z = Up)
EYE_CENTER_L = (0.0315, -0.0815, 1.690)
EYE_CENTER_R = (-0.0315, -0.0815, 1.690)
EYE_RADIUS = 0.0128
MOUTH_CENTER = (0.0, -0.092, 1.628)
JAW_PIVOT = (0.0, -0.020, 1.648)
HEAD_CENTER = (0.0, -0.008, 1.690)

# A-Pose limb coordinates (30 deg downward arm angle for clean shoulder & elbow topology)
SHOULDER_L = (0.192, 0.012, 1.452)
ELBOW_L = (0.432, 0.030, 1.318)
WRIST_L = (0.654, -0.002, 1.192)

SHOULDER_R = (-0.192, 0.012, 1.452)
ELBOW_R = (-0.432, 0.030, 1.318)
WRIST_R = (-0.654, -0.002, 1.192)

HIP_L = (0.096, 0.000, 0.922)
KNEE_L = (0.098, -0.018, 0.495)
ANKLE_L = (0.102, 0.012, 0.090)
BALL_L = (0.105, -0.118, 0.028)
TOE_L = (0.106, -0.188, 0.022)

HIP_R = (-0.096, 0.000, 0.922)
KNEE_R = (-0.098, -0.018, 0.495)
ANKLE_R = (-0.102, 0.012, 0.090)
BALL_R = (-0.105, -0.118, 0.028)
TOE_R = (-0.106, -0.188, 0.022)


def _arm_basis(side: float):
    """Return unit vectors (along_arm, dorsal_up, forward_front) for forearm/hand on side (+1=L, -1=R)."""
    elbow = ELBOW_L if side > 0 else ELBOW_R
    wrist = WRIST_L if side > 0 else WRIST_R
    dx = wrist[0] - elbow[0]
    dy = wrist[1] - elbow[1]
    dz = wrist[2] - elbow[2]
    L = math.sqrt(dx * dx + dy * dy + dz * dz)
    ax = (dx / L, dy / L, dz / L)
    # Forward palm-edge / thumb side points roughly toward -Y
    fwd_raw = (0.0, -1.0, 0.0)
    # dorsal (back of hand) = cross(fwd, ax) * side -> points generally +Z
    def cross(a, b):
        return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])
    def norm(v):
        n = math.sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2]) + 1e-12
        return (v[0]/n, v[1]/n, v[2]/n)
    dorsal = norm(cross(fwd_raw, ax)) if side > 0 else norm(cross(ax, fwd_raw))
    # Re-orthogonalize thumb/anterior direction (-Y-ish)
    front = norm(cross(ax, dorsal)) if side > 0 else norm(cross(dorsal, ax))
    return ax, dorsal, front


def _pt_add(p, v, s=1.0):
    return (p[0] + v[0]*s, p[1] + v[1]*s, p[2] + v[2]*s)


def _lerp3(a, b, t):
    return (a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t, a[2] + (b[2]-a[2])*t)


def build_def_bone_specs() -> list[dict]:
    """Return ordered list of all Deformation Skeleton (DEF) bone specs.
    Each entry: {name, parent, head, tail, roll, deform=True}.
    Single connected hierarchy under 'root' at ground origin (0, 0, 0).
    """
    bones: list[dict] = []

    def add(name, parent, head, tail, roll=0.0):
        bones.append({
            "name": name,
            "parent": parent,
            "head": tuple(round(c, 5) for c in head),
            "tail": tuple(round(c, 5) for c in tail),
            "roll": float(roll),
            "deform": True,
        })

    # Root at ground origin (independent from pelvis; drives root motion on dashes only)
    add("root", None, (0.0, 0.0, 0.0), (0.0, -0.18, 0.0), 0.0)

    # Core Torso / Spine / Head
    add("pelvis", "root", (0.0, 0.000, 0.960), (0.0, 0.000, 1.070), 0.0)
    add("spine_01", "pelvis", (0.0, 0.000, 1.070), (0.0, 0.005, 1.215), 0.0)
    add("spine_02", "spine_01", (0.0, 0.005, 1.215), (0.0, 0.008, 1.365), 0.0)
    add("spine_03", "spine_02", (0.0, 0.008, 1.365), (0.0, 0.002, 1.495), 0.0)
    add("neck_01", "spine_03", (0.0, 0.002, 1.495), (0.0, -0.004, 1.545), 0.0)
    add("neck_02", "neck_01", (0.0, -0.004, 1.545), (0.0, -0.006, 1.592), 0.0)
    add("head", "neck_02", (0.0, -0.006, 1.592), (0.0, -0.006, 1.790), 0.0)

    # Eyes, Jaw, Tongue (deformation bones under head)
    add("eye_l", "head", EYE_CENTER_L, (EYE_CENTER_L[0], EYE_CENTER_L[1] - 0.045, EYE_CENTER_L[2]), 0.0)
    add("eye_r", "head", EYE_CENTER_R, (EYE_CENTER_R[0], EYE_CENTER_R[1] - 0.045, EYE_CENTER_R[2]), 0.0)
    add("jaw", "head", JAW_PIVOT, (0.0, -0.094, 1.582), 0.0)
    add("tongue_01", "jaw", (0.0, -0.036, 1.623), (0.0, -0.064, 1.625), 0.0)
    add("tongue_02", "tongue_01", (0.0, -0.064, 1.625), (0.0, -0.086, 1.626), 0.0)

    # Secondary Motion: Short Side-Swept Cyber Hair Fringe (under head)
    add("sec_hair_01", "head", (0.058, -0.068, 1.756), (0.088, -0.072, 1.718), 0.0)
    add("sec_hair_02", "sec_hair_01", (0.088, -0.072, 1.718), (0.098, -0.066, 1.672), 0.0)
    add("sec_hair_03", "sec_hair_02", (0.098, -0.066, 1.672), (0.094, -0.056, 1.628), 0.0)

    # Secondary Motion: Neural Data-Cable / Tactical Shoulder Strap (under spine_03)
    add("sec_cable_01", "spine_03", (0.085, 0.072, 1.465), (0.125, 0.115, 1.405), 0.0)
    add("sec_cable_02", "sec_cable_01", (0.125, 0.115, 1.405), (0.132, 0.132, 1.320), 0.0)
    add("sec_cable_03", "sec_cable_02", (0.132, 0.132, 1.320), (0.118, 0.138, 1.235), 0.0)
    add("sec_cable_04", "sec_cable_03", (0.118, 0.138, 1.235), (0.102, 0.134, 1.155), 0.0)

    # Left & Right Arms + Twist Bones + All 5 Individual Fingers (3 Phalanges Each)
    for side, sfx in [(1.0, "l"), (-1.0, "r")]:
        sh = SHOULDER_L if side > 0 else SHOULDER_R
        el = ELBOW_L if side > 0 else ELBOW_R
        wr = WRIST_L if side > 0 else WRIST_R
        ax, dorsal, front = _arm_basis(side)

        clav_head = (0.042 * side, -0.012, 1.448)
        add(f"clavicle_{sfx}", "spine_03", clav_head, sh, 0.0)
        add(f"upperarm_{sfx}", f"clavicle_{sfx}", sh, el, 0.0)
        add(f"upperarm_twist_{sfx}", f"upperarm_{sfx}", _lerp3(sh, el, 0.45), _lerp3(sh, el, 0.92), 0.0)
        add(f"lowerarm_{sfx}", f"upperarm_{sfx}", el, wr, 0.0)
        add(f"lowerarm_twist_{sfx}", f"lowerarm_{sfx}", _lerp3(el, wr, 0.48), _lerp3(el, wr, 0.96), 0.0)

        hand_tip = _pt_add(wr, ax, 0.088)
        add(f"hand_{sfx}", f"lowerarm_{sfx}", wr, hand_tip, 0.0)

        # 5 fingers with realistic lengths, spread, and slight natural arch
        # Finger bases placed along palm end
        finger_defs = [
            # name, fwd_off, ax_off, dorsal_off, lengths (p1, p2, p3), spread_fwd
            ("index",  0.029, 0.085, 0.002, (0.036, 0.025, 0.020),  0.08),
            ("middle", 0.008, 0.088, 0.004, (0.041, 0.028, 0.021),  0.01),
            ("ring",  -0.013, 0.084, 0.002, (0.038, 0.025, 0.020), -0.05),
            ("pinky", -0.032, 0.076, -0.001, (0.030, 0.020, 0.017), -0.11),
        ]
        for fname, f_off, a_off, d_off, (l1, l2, l3), spr in finger_defs:
            p0 = _pt_add(_pt_add(_pt_add(wr, ax, a_off), front, f_off), dorsal, d_off)
            fdir = (
                ax[0] + front[0] * spr - dorsal[0] * 0.08,
                ax[1] + front[1] * spr - dorsal[1] * 0.08,
                ax[2] + front[2] * spr - dorsal[2] * 0.08,
            )
            fn = math.sqrt(sum(c*c for c in fdir))
            fdir = tuple(c / fn for c in fdir)
            p1 = _pt_add(p0, fdir, l1)
            # Slight natural curl on distal joints
            fdir2 = tuple((fdir[i] - dorsal[i] * 0.14) for i in range(3))
            fn2 = math.sqrt(sum(c*c for c in fdir2))
            fdir2 = tuple(c / fn2 for c in fdir2)
            p2 = _pt_add(p1, fdir2, l2)
            p3 = _pt_add(p2, fdir2, l3)
            add(f"{fname}_01_{sfx}", f"hand_{sfx}", p0, p1, 0.0)
            add(f"{fname}_02_{sfx}", f"{fname}_01_{sfx}", p1, p2, 0.0)
            add(f"{fname}_03_{sfx}", f"{fname}_02_{sfx}", p2, p3, 0.0)

        # Thumb: starts closer to wrist on anterior/palmar edge, angled ~42 deg forward & slightly palmar
        t0 = _pt_add(_pt_add(_pt_add(wr, ax, 0.026), front, 0.026), dorsal, -0.014)
        tdir1 = tuple(ax[i]*0.68 + front[i]*0.66 - dorsal[i]*0.32 for i in range(3))
        tn1 = math.sqrt(sum(c*c for c in tdir1))
        tdir1 = tuple(c / tn1 for c in tdir1)
        t1 = _pt_add(t0, tdir1, 0.035)
        tdir2 = tuple(ax[i]*0.78 + front[i]*0.55 - dorsal[i]*0.26 for i in range(3))
        tn2 = math.sqrt(sum(c*c for c in tdir2))
        tdir2 = tuple(c / tn2 for c in tdir2)
        t2 = _pt_add(t1, tdir2, 0.030)
        t3 = _pt_add(t2, tdir2, 0.024)
        add(f"thumb_01_{sfx}", f"hand_{sfx}", t0, t1, 0.0)
        add(f"thumb_02_{sfx}", f"thumb_01_{sfx}", t1, t2, 0.0)
        add(f"thumb_03_{sfx}", f"thumb_02_{sfx}", t2, t3, 0.0)

    # Retractable Forearm Blade on Cybernetic Right Forearm (ulnar/outer-back side of lowerarm_r)
    ax_r, dorsal_r, front_r = _arm_basis(-1.0)
    # Retracted position sits neatly along the forearm; extending slides +0.28m along ax_r!
    blade_base = _pt_add(_pt_add(_pt_add(ELBOW_R, ax_r, 0.055), front_r, -0.044), dorsal_r, 0.012)
    blade_tip = _pt_add(blade_base, ax_r, 0.240)
    add("prop_blade_r", "lowerarm_r", blade_base, blade_tip, 0.0)

    # Left & Right Legs + Thigh Twist + Foot + Ball/Toe
    for side, sfx in [(1.0, "l"), (-1.0, "r")]:
        hip = HIP_L if side > 0 else HIP_R
        knee = KNEE_L if side > 0 else KNEE_R
        ank = ANKLE_L if side > 0 else ANKLE_R
        ball = BALL_L if side > 0 else BALL_R
        toe = TOE_L if side > 0 else TOE_R
        add(f"thigh_{sfx}", "pelvis", hip, knee, 0.0)
        add(f"thigh_twist_{sfx}", f"thigh_{sfx}", _lerp3(hip, knee, 0.45), _lerp3(hip, knee, 0.92), 0.0)
        add(f"calf_{sfx}", f"thigh_{sfx}", knee, ank, 0.0)
        add(f"foot_{sfx}", f"calf_{sfx}", ank, ball, 0.0)
        add(f"ball_{sfx}", f"foot_{sfx}", ball, toe, 0.0)

    # Removable Power Cell (docked on dorsal/radial right cyber-emitter in rest pose; parented to root
    # so it can smoothly switch between emitter bay and left hand grip during reload!)
    cell_head = _pt_add(_pt_add(_pt_add(ELBOW_R, ax_r, 0.115), front_r, 0.020), dorsal_r, 0.046)
    cell_tail = _pt_add(cell_head, ax_r, 0.088)
    add("prop_power_cell", "root", cell_head, cell_tail, 0.0)

    # Deployable Recon Beacon / Micro-Drone (docked on left hip tactical belt mount in rest pose;
    # parented to root so it can smoothly transfer to left hand and plant on ground at Z=0 during deploy!)
    beacon_head = (0.168, 0.010, 0.955)
    beacon_tail = (0.168, 0.010, 1.045)
    add("prop_beacon", "root", beacon_head, beacon_tail, 0.0)

    return bones


def build_socket_specs() -> list[dict]:
    """Exported Unreal Engine sockets with local offsets relative to parent bone head (in meters; converted to cm in UE)."""
    ax_r, dorsal_r, front_r = _arm_basis(-1.0)
    ax_l, dorsal_l, front_l = _arm_basis(1.0)
    muzzle_world = _pt_add(_pt_add(_pt_add(ELBOW_R, ax_r, 0.255), dorsal_r, 0.042), front_r, 0.012)
    blade_base_w = _pt_add(_pt_add(_pt_add(ELBOW_R, ax_r, 0.055), front_r, -0.044), dorsal_r, 0.012)
    blade_tip_w = _pt_add(blade_base_w, ax_r, 0.340)

    return [
        {
            "name": "socket_hand_r",
            "parent_bone": "hand_r",
            "world_pos_m": [round(c, 5) for c in _pt_add(_pt_add(WRIST_R, ax_r, 0.065), dorsal_r, -0.024)],
            "purpose": "Right hand palm grip anchor",
        },
        {
            "name": "socket_hand_l",
            "parent_bone": "hand_l",
            "world_pos_m": [round(c, 5) for c in _pt_add(_pt_add(WRIST_L, ax_l, 0.065), dorsal_l, -0.024)],
            "purpose": "Left hand palm grip anchor (power cell / beacon manipulation)",
        },
        {
            "name": "socket_emitter_muzzle",
            "parent_bone": "lowerarm_r",
            "world_pos_m": [round(c, 5) for c in muzzle_world],
            "purpose": "Integrated right wrist emitter projectile/beam muzzle origin",
        },
        {
            "name": "socket_blade_base",
            "parent_bone": "prop_blade_r",
            "world_pos_m": [round(c, 5) for c in blade_base_w],
            "purpose": "Retractable forearm blade base / trail root",
        },
        {
            "name": "socket_blade_tip",
            "parent_bone": "prop_blade_r",
            "world_pos_m": [round(c, 5) for c in blade_tip_w],
            "purpose": "Retractable forearm blade tip / melee hit-trace & trail tip",
        },
        {
            "name": "socket_power_cell_bay",
            "parent_bone": "lowerarm_r",
            "world_pos_m": [round(c, 5) for c in _pt_add(_pt_add(_pt_add(ELBOW_R, ax_r, 0.145), front_r, 0.020), dorsal_r, 0.046)],
            "purpose": "Right forearm emitter power cell dock",
        },
        {
            "name": "socket_beacon_dock",
            "parent_bone": "pelvis",
            "world_pos_m": [0.168, 0.010, 0.955],
            "purpose": "Left hip tactical belt beacon dock",
        },
        {
            "name": "socket_chest_fx",
            "parent_bone": "spine_02",
            "world_pos_m": [0.0, -0.125, 1.325],
            "purpose": "Torso/cast/shield VFX center anchor",
        },
        {
            "name": "socket_head_fx",
            "parent_bone": "head",
            "world_pos_m": [0.0, -0.010, 1.840],
            "purpose": "Status icon / team indicator overhead anchor",
        },
        {
            "name": "socket_foot_l",
            "parent_bone": "foot_l",
            "world_pos_m": [0.104, -0.055, 0.000],
            "purpose": "Left foot ground contact VFX/audio anchor",
        },
        {
            "name": "socket_foot_r",
            "parent_bone": "foot_r",
            "world_pos_m": [-0.104, -0.055, 0.000],
            "purpose": "Right foot ground contact VFX/audio anchor",
        },
    ]


# Complete list of Facial Shape Keys (Morph Targets) exported to UE5
FACIAL_SHAPE_KEYS = [
    # Eyelids & Eyes (independent L/R)
    "eye_blink_l",
    "eye_blink_r",
    "eye_wide_l",
    "eye_wide_r",
    "eye_squint_l",
    "eye_squint_r",
    # Brows (independent L/R)
    "brow_up_inner_l",
    "brow_up_inner_r",
    "brow_up_outer_l",
    "brow_up_outer_r",
    "brow_down_l",
    "brow_down_r",
    # Cheeks & Nose (independent L/R)
    "cheek_raise_l",
    "cheek_raise_r",
    "cheek_puff_l",
    "cheek_puff_r",
    "nose_sneer_l",
    "nose_sneer_r",
    # Jaw & Lips (independent L/R + global lip closure)
    "jaw_open",
    "jaw_left",
    "jaw_right",
    "mouth_close",
    "mouth_smile_l",
    "mouth_smile_r",
    "mouth_frown_l",
    "mouth_frown_r",
    "mouth_wide_l",
    "mouth_wide_r",
    "mouth_pucker",
    "mouth_funnel",
    "mouth_upper_up_l",
    "mouth_upper_up_r",
    "mouth_lower_down_l",
    "mouth_lower_down_r",
    "mouth_press_l",
    "mouth_press_r",
    "mouth_stretch_l",
    "mouth_stretch_r",
    # Documented Viseme Shape Keys (12 shapes including vis_sil)
    "vis_PP",   # Bilabial closure: P, B, M (sealed lips, zero gap)
    "vis_FF",   # Labiodental: F, V (lower lip tucked to upper teeth)
    "vis_TH",   # Tongue-to-teeth: TH, DH (slight parted lips, tongue forward)
    "vis_DD",   # Alveolar: T, D, N, L
    "vis_kk",   # Velar: K, G, NG
    "vis_CH",   # Postalveolar: CH, JH, SH, ZH
    "vis_SS",   # Sibilant: S, Z
    "vis_RR",   # Rhotic: R
    "vis_AA",   # Open vowel: AA, AE, AH
    "vis_EE",   # Wide vowel: IY, IH, EY, EH
    "vis_OO",   # Rounded vowel: OW, UW, AO, UH, W
]

# Body volume-preservation corrective shape keys (driven by joint angles in Blender, baked into UE animations)
CORRECTIVE_SHAPE_KEYS = [
    "corr_shoulder_up_l",
    "corr_shoulder_up_r",
    "corr_elbow_bend_l",
    "corr_elbow_bend_r",
    "corr_hip_flex_l",
    "corr_hip_flex_r",
    "corr_knee_bend_l",
    "corr_knee_bend_r",
]

# Neutral + 6 Required Readable Expression Presets (Section 7)
EXPRESSION_PRESETS: dict[str, dict[str, float]] = {
    "neutral": {},
    "joy_confidence": {
        "mouth_smile_l": 0.78,
        "mouth_smile_r": 0.72,
        "cheek_raise_l": 0.62,
        "cheek_raise_r": 0.62,
        "eye_squint_l": 0.24,
        "eye_squint_r": 0.24,
        "brow_up_outer_l": 0.35,
        "brow_up_outer_r": 0.28,
        "brow_up_inner_l": 0.15,
        "brow_up_inner_r": 0.15,
        "jaw_open": 0.08,
    },
    "anger": {
        "brow_down_l": 0.92,
        "brow_down_r": 0.92,
        "eye_squint_l": 0.52,
        "eye_squint_r": 0.52,
        "nose_sneer_l": 0.65,
        "nose_sneer_r": 0.65,
        "mouth_frown_l": 0.58,
        "mouth_frown_r": 0.58,
        "mouth_press_l": 0.55,
        "mouth_press_r": 0.55,
        "mouth_lower_down_l": 0.22,
        "mouth_lower_down_r": 0.22,
    },
    "concern_sadness": {
        "brow_up_inner_l": 0.85,
        "brow_up_inner_r": 0.85,
        "brow_down_l": 0.20,
        "brow_down_r": 0.20,
        "eye_blink_l": 0.18,
        "eye_blink_r": 0.18,
        "mouth_frown_l": 0.68,
        "mouth_frown_r": 0.68,
        "mouth_pucker": 0.22,
    },
    "surprise": {
        "brow_up_inner_l": 0.95,
        "brow_up_inner_r": 0.95,
        "brow_up_outer_l": 0.92,
        "brow_up_outer_r": 0.92,
        "eye_wide_l": 0.88,
        "eye_wide_r": 0.88,
        "jaw_open": 0.52,
        "mouth_funnel": 0.42,
    },
    "pain": {
        "eye_squint_l": 0.88,
        "eye_squint_r": 0.72,
        "eye_blink_l": 0.45,
        "eye_blink_r": 0.25,
        "brow_down_l": 0.72,
        "brow_down_r": 0.55,
        "brow_up_inner_l": 0.58,
        "brow_up_inner_r": 0.58,
        "nose_sneer_l": 0.75,
        "nose_sneer_r": 0.60,
        "mouth_stretch_l": 0.78,
        "mouth_stretch_r": 0.65,
        "mouth_upper_up_l": 0.55,
        "mouth_upper_up_r": 0.42,
        "jaw_open": 0.26,
    },
    "focus": {
        "brow_down_l": 0.48,
        "brow_down_r": 0.48,
        "eye_squint_l": 0.36,
        "eye_squint_r": 0.36,
        "mouth_press_l": 0.42,
        "mouth_press_r": 0.42,
        "mouth_close": 0.25,
    },
}

# Material slot names (exact 7 slots <= 8 limit)
MATERIAL_SLOTS = [
    "MI_Operative_Skin",
    "MI_Operative_Eyes",
    "MI_Operative_Hair",
    "MI_Operative_Mouth",
    "MI_Operative_Suit",
    "MI_Operative_ArmorCyber",
    "MI_Operative_TeamAccent",
]
