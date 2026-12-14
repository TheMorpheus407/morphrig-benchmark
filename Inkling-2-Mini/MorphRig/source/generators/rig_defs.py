"""Shared definitions: skeleton bones, radii, material names."""
import math

HEIGHT_TARGET = 1.80

# bone names (deformation skeleton), with (head, tail) segments in rest pose (z up)
# character forward = -Y, character right = +X
BONES = {
    "root": ((0.0, 0.0, 0.001), (0.0, 0.0, 0.05)),
    "pelvis": ((0.0, 0.0, 0.92), (0.0, 0.0, 1.00)),
    "spine_01": ((0.0, 0.0, 0.98), (0.0, 0.0, 1.08)),
    "spine_02": ((0.0, 0.0, 1.08), (0.0, 0.0, 1.22)),
    "chest": ((0.0, 0.0, 1.22), (0.0, 0.0, 1.36)),
    "neck": ((0.0, 0.0, 1.36), (0.0, 0.0, 1.47)),
    "head": ((0.0, 0.0, 1.47), (0.0, 0.0, 1.60)),
    "eye_l": ((-0.045, -0.05, 1.575), (-0.045, -0.16, 1.575)),
    "eye_r": ((0.045, -0.05, 1.575), (0.045, -0.16, 1.575)),
    "brow_l": ((-0.058, -0.055, 1.612), (-0.058, -0.10, 1.612)),
    "brow_r": ((0.058, -0.055, 1.612), (0.058, -0.10, 1.612)),
    "jaw": ((0.0, -0.02, 1.47), (0.0, -0.075, 1.425)),
    "tongue": ((0.0, -0.045, 1.455), (0.0, -0.095, 1.45)),
    # arms (l = -X, r = +X)
    "clavicle_l": ((-0.065, 0.0, 1.35), (-0.18, 0.0, 1.33)),
    "clavicle_r": ((0.065, 0.0, 1.35), (0.18, 0.0, 1.33)),
    "upper_arm_l": ((-0.18, 0.0, 1.33), (-0.225, 0.0, 1.08)),
    "upper_arm_r": ((0.18, 0.0, 1.33), (0.225, 0.0, 1.08)),
    "lower_arm_l": ((-0.225, 0.0, 1.08), (-0.245, 0.0, 0.905)),
    "lower_arm_r": ((0.225, 0.0, 1.08), (0.245, 0.0, 0.905)),
    "hand_l": ((-0.245, 0.0, 0.905), (-0.245, -0.115, 0.845)),
    "hand_r": ((0.245, 0.0, 0.905), (0.245, -0.115, 0.845)),
    # legs
    "thigh_l": ((-0.115, 0.0, 0.92), (-0.115, 0.0, 0.50)),
    "thigh_r": ((0.115, 0.0, 0.92), (0.115, 0.0, 0.50)),
    "shin_l": ((-0.115, 0.0, 0.50), (-0.115, 0.0, 0.11)),
    "shin_r": ((0.115, 0.0, 0.50), (0.115, 0.0, 0.11)),
    "foot_l": ((-0.115, 0.0, 0.11), (-0.115, -0.115, 0.055)),
    "foot_r": ((0.115, 0.0, 0.11), (0.115, -0.115, 0.055)),
    "toe_l": ((-0.115, -0.115, 0.055), (-0.115, -0.215, 0.028)),
    "toe_r": ((0.115, -0.115, 0.055), (0.115, -0.215, 0.028)),
}

# falloff radii per joint type
RADII = {
    "root": 0.24,
    "pelvis": 0.22,
    "spine_01": 0.17,
    "spine_02": 0.17,
    "chest": 0.155,
    "neck": 0.09,
    "head": 0.105,
    "jaw": 0.07,
    "tongue": 0.05,
    "clavicle_l": 0.12,
    "clavicle_r": 0.12,
    "upper_arm_l": 0.14,
    "upper_arm_r": 0.14,
    "lower_arm_l": 0.12,
    "lower_arm_r": 0.12,
    "hand_l": 0.10,
    "hand_r": 0.10,
    "thigh_l": 0.17,
    "thigh_r": 0.17,
    "shin_l": 0.13,
    "shin_r": 0.13,
    "foot_l": 0.09,
    "foot_r": 0.09,
    "toe_l": 0.06,
    "toe_r": 0.06,
    "eye_l": 0.05,
    "eye_r": 0.05,
    "brow_l": 0.05,
    "brow_r": 0.05,
    "tongue": 0.05,
}
# finger radii
for side in ("l", "r"):
    for i in range(4):
        for seg in (1, 2, 3):
            RADII[f"finger_{i}_{side}_{seg}"] = 0.045
    for seg in (1, 2, 3):
        RADII[f"thumb_{side}_{seg}"] = 0.05

# 4 fingers: index..pinky
FINGER_POSITIONS = {}
# hand wrist at (±0.245, -0.115→ forward). Fingers extend forward-down.
for side, sgn in (("l", -1.0), ("r", 1.0)):
    xs = [-0.30, -0.10, 0.10, 0.30]  # index..pinky, relative x units scaled by 0.10
    for i in range(4):
        fx = 0.245 * sgn + (xs[i] * 0.10)
        FINGER_POSITIONS[f"finger_{i}_{side}"] = fx

FINGERS = []
for i in range(4):
    FINGERS.append(f"finger_{i}")
FINGER_LENGTHS = [0.075, 0.085, 0.080, 0.065]
FINGER_RADII = [0.017, 0.018, 0.017, 0.015]

# material slot names (8)
MATERIAL_NAMES = [
    "Mat_Skin",
    "Mat_Cloth",
    "Mat_Armor",
    "Mat_Cyber",
    "Mat_Glow",
    "Mat_Metal",
    "Mat_White",
    "Mat_Dark",
]
