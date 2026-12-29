"""Shared proportions, palette and LOD configuration for the MorphRig Operative.

Units: Blender metres. Axes: +X = character left, -Y = character front, +Z = up.
Standing height (crown of hair) = 1.80 m.
"""
from mathutils import Vector

CHARACTER_NAME = "Relay"          # operative callsign
HEIGHT = 1.80
FPS = 30

# ---------------------------------------------------------------- joints (left side; right = mirrored X)
def V(x, y, z):
    return Vector((x, y, z))

J = {
    # spine / head
    "root": V(0, 0, 0),
    "pelvis": V(0, 0.004, 0.965),
    "spine_01": V(0, 0.004, 1.055),
    "spine_02": V(0, 0.010, 1.170),
    "spine_03": V(0, 0.016, 1.295),
    "neck_01": V(0, 0.020, 1.492),
    "head": V(0, 0.010, 1.580),
    "head_end": V(0, 0.006, 1.790),
    # arm (A-pose, 40 degrees below horizontal)
    "clavicle": V(0.022, 0.002, 1.452),
    "upperarm": V(0.166, 0.016, 1.424),
    "lowerarm": V(0.3830, 0.0300, 1.2405),
    "hand": V(0.5800, 0.0160, 1.0750),
    # leg
    "thigh": V(0.090, 0.002, 0.935),
    "calf": V(0.096, -0.001, 0.515),
    "foot": V(0.100, 0.020, 0.088),
    "ball": V(0.103, -0.108, 0.028),
    "toe_end": V(0.104, -0.178, 0.026),
    # face
    "jaw": V(0, 0.012, 1.628),
    "jaw_end": V(0, -0.070, 1.575),
    "eye": V(0.0310, -0.0590, 1.6680),
    "tongue_01": V(0, -0.032, 1.5960),
    "tongue_end": V(0, -0.070, 1.6000),
    # ponytail
    "pony_01": V(0, 0.083, 1.742),
    "pony_02": V(0, 0.130, 1.712),
    "pony_03": V(0, 0.146, 1.645),
    "pony_end": V(0, 0.140, 1.565),
}

EYE_RADIUS = 0.0128

# ---------------------------------------------------------------- hand layout (left hand, local frame)
# f = along fingers, s = toward thumb side (index), n = palm normal (out of the palm)
def hand_frame():
    f = (J["hand"] - J["lowerarm"]).normalized()
    s = V(0, -1, 0)
    s = (s - f * s.dot(f)).normalized()
    n = f.cross(s).normalized()
    if n.z > 0:
        n.negate()
    return f, s, n


# name, base (f, s, n) offsets from wrist, phalanx lengths, radius
FINGERS = [
    ("index", (0.086, 0.0290, -0.001), (0.0380, 0.0250, 0.0215), 0.0094),
    ("middle", (0.090, 0.0095, 0.000), (0.0420, 0.0285, 0.0230), 0.0096),
    ("ring", (0.085, -0.0100, -0.001), (0.0390, 0.0270, 0.0215), 0.0090),
    ("pinky", (0.076, -0.0285, -0.002), (0.0310, 0.0205, 0.0200), 0.0080),
]
THUMB_BASE = (0.022, 0.0270, 0.0085)
THUMB_DIR = (0.66, 0.70, 0.27)      # (f, s, n) direction of the thumb chain
THUMB_LENGTHS = (0.040, 0.031, 0.025)
THUMB_RADIUS = 0.0112

# ---------------------------------------------------------------- level of detail
LODS = {
    0: dict(torso=32, limb=20, crotch=3, patch=(5, 5), finger=8, palm=20,
            ring_scale=1.0, head_scale=1.0, hair_scale=1.0, small_parts=True, eye=(24, 16)),
    1: dict(torso=20, limb=12, crotch=1, patch=(3, 3), finger=6, palm=12,
            ring_scale=0.62, head_scale=0.62, hair_scale=0.6, small_parts=True, eye=(14, 10)),
    2: dict(torso=16, limb=10, crotch=1, patch=(3, 2), finger=4, palm=10,
            ring_scale=0.45, head_scale=0.62, hair_scale=0.42, small_parts=False, eye=(12, 8)),
}

# ---------------------------------------------------------------- palette (sRGB 0..1)
def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

PAL = {
    "skin": hexc("#c38a6c"),
    "skin_warm": hexc("#b8735a"),
    "lip": hexc("#a4534e"),
    "brow": hexc("#4a241a"),
    "hair": hexc("#8e3b1f"),
    "hair_hi": hexc("#c8652f"),
    "iris": hexc("#3f8f7a"),
    "suit": hexc("#252a35"),
    "suit_alt": hexc("#323846"),
    "suit_trim": hexc("#15171d"),
    "boot": hexc("#1d1f26"),
    "armor": hexc("#c3c6cb"),
    "armor_dark": hexc("#474c57"),
    "metal": hexc("#7d828c"),
    "cyber_core": hexc("#23262d"),
    "teeth": hexc("#e3dccb"),
    "gum": hexc("#b0605f"),
    "tongue": hexc("#b4625e"),
    "mouth": hexc("#4a1f21"),
}

TEAM = {
    "A": dict(color=hexc("#16d2e0"), icon="triangle", label="Team A (cyan / triangle)"),
    "B": dict(color=hexc("#ff9417"), icon="rings", label="Team B (amber / double ring)"),
}

# material slots (order is the slot order on the exported mesh)
MATERIALS = ["M_Skin", "M_Suit", "M_Armor", "M_Accent", "M_Hair", "M_Eyes", "M_Mouth"]
MAT = {n: i for i, n in enumerate(MATERIALS)}
TEXSIZE = {"M_Skin": 2048, "M_Suit": 2048, "M_Armor": 2048, "M_Accent": 512,
           "M_Hair": 1024, "M_Eyes": 512, "M_Mouth": 512}
