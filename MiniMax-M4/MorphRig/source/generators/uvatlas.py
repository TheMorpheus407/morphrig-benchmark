"""UV atlas layout shared by the mesh generators and the texture painter.

Every island owns one rectangle in the atlas of its material.  The painter
uses the same rectangles (and the islands' param_u/param_v) so painted detail
lands exactly on the geometry.
"""

MARGIN = 0.012

SUIT = {
    "torso":      (0.020, 0.020, 0.980, 0.300),
    "arm_l":      (0.020, 0.325, 0.490, 0.600),
    "arm_r":      (0.510, 0.325, 0.980, 0.600),
    "leg_l":      (0.020, 0.625, 0.490, 0.860),
    "leg_r":      (0.510, 0.625, 0.980, 0.860),
    "boot_l":     (0.020, 0.880, 0.490, 0.985),
    "boot_r":     (0.510, 0.880, 0.980, 0.985),
    "cable":      (0.020, 0.305, 0.300, 0.320),
    "strap":      (0.320, 0.305, 0.980, 0.320),
}

SKIN = {
    "head":       (0.020, 0.300, 0.980, 0.985),
    "hand_l":     (0.020, 0.020, 0.600, 0.270),
    "ear":        (0.640, 0.020, 0.980, 0.270),
}

HAIR = {
    "hair_cap":   (0.020, 0.300, 0.980, 0.985),
    "ponytail":   (0.020, 0.020, 0.600, 0.270),
}

EYES = {
    "eyeball":    (0.020, 0.520, 0.480, 0.980),
    "teeth_up":   (0.520, 0.800, 0.980, 0.980),
    "teeth_low":  (0.520, 0.620, 0.980, 0.800),
    "tongue":     (0.020, 0.300, 0.480, 0.500),
    "mouth_in":   (0.520, 0.020, 0.980, 0.600),
}

# hard-surface parts: (name, relative width, relative height, shared?)
ARMOR_PARTS = [
    ("chest_plate", 0.42, 0.26, False),
    ("back_unit", 0.34, 0.34, False),
    ("pauldron_l", 0.30, 0.22, False),
    ("collar", 0.40, 0.10, False),
    ("belt", 0.60, 0.08, False),
    ("hip_plate", 0.20, 0.16, True),
    ("thigh_strap", 0.30, 0.08, False),
    ("beacon_dock", 0.12, 0.12, False),
    ("knee_guard", 0.16, 0.20, True),
    ("shin_guard", 0.16, 0.30, True),
    ("boot_sole", 0.20, 0.34, True),
    ("ankle_guard", 0.14, 0.10, True),
    ("bracer_l", 0.28, 0.20, False),
    ("cyber_elbow", 0.16, 0.16, False),
    ("cyber_forearm", 0.44, 0.26, False),
    ("cyber_wrist", 0.14, 0.12, False),
    ("cyber_palm", 0.20, 0.20, False),
    ("cyber_finger", 0.20, 0.10, True),
    ("emitter", 0.24, 0.18, False),
    ("blade_housing", 0.34, 0.12, False),
    ("blade", 0.40, 0.10, False),
    ("cell", 0.16, 0.14, False),
    ("beacon", 0.20, 0.20, False),
    ("cable_plug", 0.10, 0.10, False),
]


def _pack(parts, margin=MARGIN):
    """Shelf-pack rectangles into the unit square (scaled to fit)."""
    items = sorted(parts, key=lambda p: -p[2])
    total_area = sum(w * h for _, w, h, _ in items)
    scale = (1.0 / total_area) ** 0.5 * 0.92
    x = margin
    y = margin
    row_h = 0.0
    out = {}
    width = 1.0
    for name, w, h, _ in items:
        w *= scale
        h *= scale
        if x + w + margin > width:
            x = margin
            y += row_h + margin
            row_h = 0.0
        out[name] = (x, y, x + w, y + h)
        x += w + margin
        row_h = max(row_h, h)
    # normalise vertically if we overflowed
    ymax = y + row_h + margin
    if ymax > 1.0:
        k = (1.0 - margin) / (ymax - margin)
        out = {n: (r[0], margin + (r[1] - margin) * k, r[2], margin + (r[3] - margin) * k)
               for n, r in out.items()}
    return out


ARMOR = _pack(ARMOR_PARTS)

ATLAS = {"Suit": SUIT, "Skin": SKIN, "Hair": HAIR, "Eyes": EYES, "Armor": ARMOR}


def rect(material, name):
    return ATLAS[material][name]


def all_rects():
    for mat, d in ATLAS.items():
        for name, r in d.items():
            yield mat, name, r


if __name__ == "__main__":
    for mat, name, r in all_rects():
        print(f"{mat:6s} {name:14s} ({r[0]:.3f},{r[1]:.3f})-({r[2]:.3f},{r[3]:.3f})")
