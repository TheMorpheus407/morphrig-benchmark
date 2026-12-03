"""Procedural construction of the MORPHRIG Operative character.

Everything in this module is authored from mesh data / primitives generated here;
no third party character geometry, skeleton or motion is used.
"""
import math
import os
import bpy
from mathutils import Vector

MAT_NAMES = [
    "M_Skin", "M_Suit", "M_Armor", "M_Accent",
    "M_Cyber", "M_Eye", "M_Hair", "M_Prop",
]
MAT_INDEX = {n: i for i, n in enumerate(MAT_NAMES)}

SHAPE_NAMES = [
    "blink_L", "blink_R", "squint_L", "squint_R",
    "brow_up_L", "brow_up_R", "brow_down_L", "brow_down_R",
    "cheek_L", "cheek_R", "jaw_open", "lip_closure", "smile", "frown",
    "wide", "pucker", "funnel", "tongue_out",
    "vis_MBP", "vis_FV", "vis_open", "vis_wide", "vis_round",
    "vis_tongue_teeth", "vis_consonant", "blade_extend",
]

# Joint positions in metres, Blender Z up, character faces -Y.
J = {
    "root": (0, 0, 0), "pelvis": (0, 0, 0.94),
    "spine_01": (0, 0, 1.04), "spine_02": (0, 0, 1.19),
    "chest": (0, 0, 1.35), "neck": (0, 0, 1.51),
    "head": (0, 0, 1.61), "head_top": (0, 0, 1.80),
    "jaw": (0, -0.055, 1.610), "tongue": (0, -0.06, 1.600),
    "eye_L": (0.046, -0.093, 1.692), "eye_R": (-0.046, -0.093, 1.692),
    "brow_L": (0.047, -0.104, 1.722), "brow_R": (-0.047, -0.104, 1.722),
}
for s, sign in (("L", 1), ("R", -1)):
    J["clavicle_" + s] = (sign * 0.075, 0, 1.445)
    J["upperarm_" + s] = (sign * 0.195, 0, 1.425)
    J["elbow_" + s] = (sign * 0.330, -0.008, 1.155)
    J["wrist_" + s] = (sign * 0.448, -0.022, 0.910)
    J["palm_" + s] = (sign * 0.487, -0.030, 0.838)
    J["finger_tip_" + s] = (sign * 0.512, -0.040, 0.665)
    J["thigh_" + s] = (sign * 0.105, 0, 0.905)
    J["knee_" + s] = (sign * 0.112, -0.010, 0.505)
    J["ankle_" + s] = (sign * 0.116, 0.005, 0.092)
    J["ball_" + s] = (sign * 0.116, -0.125, 0.046)
    J["toe_" + s] = (sign * 0.116, -0.205, 0.040)
    J["emitter_" + s] = (sign * 0.452, -0.055, 0.925)
    J["blade_" + s] = (sign * 0.350, -0.030, 1.120)
    J["cell"] = (0.180, 0.075, 0.965)
    J["beacon"] = (0.0, 0.0, 0.02)

FINGERS = ["thumb", "index", "middle", "ring", "pinky"]
FINGER_BASE = {
    "thumb": (0.470, -0.055, 0.845),
    "index": (0.478, -0.050, 0.830),
    "middle": (0.490, -0.045, 0.822),
    "ring": (0.501, -0.040, 0.828),
    "pinky": (0.511, -0.036, 0.840),
}
FINGER_LEN = {"thumb": 0.062, "index": 0.098, "middle": 0.106, "ring": 0.098, "pinky": 0.078}


def bonename(side, part):
    return "%s_%s" % (part, side)


def bone_list():
    """Ordered list of (name, head, tail, parent, deform) for the export skeleton."""
    B = []
    def add(name, h=None, t=None, parent=None, deform=True):
        B.append((name, tuple(J.get(name, (0, 0, 0))) if h is None else tuple(h),
                  tuple(t) if t else None, parent, deform))
    add("root", (0, 0, 0), (0, 0, 0.10), None)
    add("pelvis", None, (0, 0, 1.04), "root")
    add("spine_01", None, (0, 0, 1.19), "pelvis")
    add("spine_02", None, (0, 0, 1.35), "spine_01")
    add("chest", None, (0, 0, 1.51), "spine_02")
    add("neck", None, (0, -0.005, 1.61), "chest")
    add("head", None, (0, -0.004, 1.775), "neck")
    for nm in ("jaw", "tongue", "eye_L", "eye_R", "brow_L", "brow_R"):
        add(nm, None, None, "head")
    for s in ("L", "R"):
        sg = 1 if s == "L" else -1
        add("clavicle_" + s, None, J["upperarm_" + s], "chest")
        add("upperarm_" + s, None, J["elbow_" + s], "clavicle_" + s)
        add("upperarm_twist_" + s, J["upperarm_" + s], J["elbow_" + s], "upperarm_" + s)
        add("forearm_" + s, J["elbow_" + s], J["wrist_" + s], "upperarm_" + s)
        add("forearm_twist_" + s, J["wrist_" + s], J["palm_" + s], "forearm_" + s)
        add("hand_" + s, J["wrist_" + s], J["palm_" + s], "forearm_" + s)
        for f in FINGERS:
            bx, by, bz = FINGER_BASE[f]
            n = 3 if f != "thumb" else 2
            prev = "hand_" + s
            for k in range(n):
                nm = "%s_%02d_%s" % (f, k + 1, s)
                frac0 = k / n
                frac1 = (k + 1) / n
                h = (sg * bx, by - frac0 * 0.020, bz - frac0 * FINGER_LEN[f])
                t = (sg * bx, by - frac1 * 0.020, bz - frac1 * FINGER_LEN[f])
                add(nm, h, t, prev)
                prev = nm
        add("thigh_" + s, None, J["knee_" + s], "pelvis")
        add("thigh_twist_" + s, J["thigh_" + s], J["knee_" + s], "thigh_" + s)
        add("shin_" + s, J["knee_" + s], J["ankle_" + s], "thigh_" + s)
        add("shin_twist_" + s, J["knee_" + s], J["ankle_" + s], "shin_" + s)
        add("foot_" + s, J["ankle_" + s], J["ball_" + s], "shin_" + s)
        add("toe_" + s, J["ball_" + s], J["toe_" + s], "foot_" + s)
        add("emitter_" + s, None, None, "hand_" + s)
        add("blade_" + s, None, None, "forearm_" + s)
    add("cell", None, None, "pelvis")
    add("beacon", None, None, "root")
    add("hair_tip", (0.130, 0.085, 1.620), (0.128, 0.090, 1.530), "head")
    # Face articulation bones
    face_heads = {
        "eyelid_up_L": (0.046, -0.103, 1.698),
        "eyelid_up_R": (-0.046, -0.103, 1.698),
        "eyelid_lo_L": (0.046, -0.103, 1.686),
        "eyelid_lo_R": (-0.046, -0.103, 1.686),
        "lip_upper": (0, -0.105, 1.624), "lip_lower": (0, -0.105, 1.610),
        "mouth_L": (0.031, -0.105, 1.617), "mouth_R": (-0.031, -0.105, 1.617),
    }
    for nm, par in (("eyelid_up_L", "head"), ("eyelid_up_R", "head"),
                    ("eyelid_lo_L", "head"), ("eyelid_lo_R", "head"),
                    ("lip_upper", "head"), ("lip_lower", "jaw"),
                    ("mouth_L", "head"), ("mouth_R", "head")):
        add(nm, face_heads[nm], None, par)
    return B


class MeshBuilder:
    """Accumulates quads/triangles, UVs, per-material indices and skin weights."""
    def __init__(self, seg=12, detail=1.0):
        self.seg = seg
        self.detail = detail
        self.v = []
        self.f = []
        self.fmat = []
        self.uv = []
        self.mat = []
        self.w = []
        self.shapes = {n: {} for n in SHAPE_NAMES}

    def vert(self, p, uv=(0, 0), mat=0, weights=None, shape_delta=None):
        i = len(self.v)
        self.v.append(tuple(float(x) for x in p))
        self.uv.append(tuple(uv))
        self.mat.append(mat)
        self.w.append(dict(weights or {}))
        if shape_delta:
            for k, d in shape_delta.items():
                if k in self.shapes and any(abs(x) > 1e-8 for x in d):
                    self.shapes[k][i] = tuple(float(x) for x in d)
        return i

    def face(self, ids, mat=0):
        self.f.append(tuple(ids))
        self.fmat.append(mat)

    def tube(self, points, radii, mat, bone_ranges, nseg=None, cap=True, shape_fn=None):
        """Loft a tube along points. bone_ranges: [(start_u, end_u, bone)] in 0..1."""
        nseg = nseg or self.seg
        rings = []
        for i, (p, r) in enumerate(zip(points, radii)):
            u = i / max(1, len(points) - 1)
            tangent = Vector(points[min(i + 1, len(points) - 1)]) - Vector(points[max(i - 1, 0)])
            if tangent.length < 1e-6:
                tangent = Vector((0, 0, 1))
            tangent.normalize()
            a = Vector((1, 0, 0))
            if abs(tangent.dot(a)) > 0.9:
                a = Vector((0, 1, 0))
            uaxis = a - tangent * a.dot(tangent)
            uaxis.normalize()
            vaxis = tangent.cross(uaxis).normalized()
            weights = {}
            for s, e, bone in bone_ranges:
                if s <= u <= e:
                    w = 1.0
                    margin = 0.07
                    if u < s + margin and s > 0:
                        w = min(w, 0.5 + (u - s) / (2 * margin))
                    if u > e - margin and e < 1:
                        w = min(w, 0.5 + (e - u) / (2 * margin))
                    weights[bone] = max(weights.get(bone, 0), w)
            if not weights:
                weights = {bone_ranges[0][2]: 1.0}
            total = sum(weights.values())
            weights = {k: v / total for k, v in weights.items() if v > 0.001}
            ring = []
            rx, ry = r if isinstance(r, (tuple, list)) else (r, r)
            for j in range(nseg):
                th = 2 * math.pi * j / nseg
                off = uaxis * (rx * math.cos(th)) + vaxis * (ry * math.sin(th))
                pos = Vector(p) + off
                sd = shape_fn(i, j, u, pos) if shape_fn else None
                ring.append(self.vert(pos, (j / nseg, u), mat, weights, sd))
            rings.append(ring)
        for a, b in zip(rings[:-1], rings[1:]):
            for j in range(nseg):
                k = (j + 1) % nseg
                self.face((a[j], a[k], b[k], b[j]), mat)
        if cap:
            self.face(tuple(reversed(rings[0])), mat)
            self.face(tuple(rings[-1]), mat)

    def ellipsoid(self, center, radii, mat, weights, nlat=14, nlon=20,
                  shape_fn=None, front_bias=0.0):
        cx, cy, cz = center
        rx, ry, rz = radii
        rings = []
        for i in range(1, nlat):
            phi = math.pi * i / nlat
            ring = []
            for j in range(nlon):
                th = 2 * math.pi * j / nlon
                p = Vector((cx + rx * math.sin(phi) * math.cos(th),
                            cy - ry * math.sin(phi) * math.sin(th) + front_bias * math.sin(phi) ** 2,
                            cz + rz * math.cos(phi)))
                sd = shape_fn(i, j, phi / math.pi, p) if shape_fn else None
                ring.append(self.vert(p, (j / nlon, i / nlat), mat, weights, sd))
            rings.append(ring)
        top = self.vert((cx, cy, cz + rz), (0.5, 0), mat, weights)
        bot = self.vert((cx, cy, cz - rz), (0.5, 1), mat, weights)
        for j in range(nlon):
            k = (j + 1) % nlon
            self.face((top, rings[0][j], rings[0][k]), mat)
            self.face((bot, rings[-1][k], rings[-1][j]), mat)
        for a, b in zip(rings[:-1], rings[1:]):
            for j in range(nlon):
                k = (j + 1) % nlon
                self.face((a[j], a[k], b[k], b[j]), mat)

    def box(self, center, size, mat, weights, shape_fn=None):
        cx, cy, cz = center
        sx, sy, sz = [x * 0.5 for x in size]
        corners = [Vector((cx + dx * sx, cy + dy * sy, cz + dz * sz))
                   for dz in (-1, 1) for dy in (-1, 1) for dx in (-1, 1)]
        idx = [self.vert(p, (i % 2, i // 2 % 2), mat, weights,
                         shape_fn(i, p) if shape_fn else None)
               for i, p in enumerate(corners)]
        for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
                  (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            self.face(tuple(idx[i] for i in q), mat)

    def to_object(self, name):
        me = bpy.data.meshes.new(name + "_Mesh")
        me.from_pydata(self.v, [], self.f)
        me.update()
        uv = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            poly.material_index = self.fmat[poly.index]
            for li in poly.loop_indices:
                uv.data[li].uv = self.uv[me.loops[li].vertex_index]
        for nm in MAT_NAMES:
            me.materials.append(bpy.data.materials[nm])
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        for name, mapping in self.shapes.items():
            if not mapping:
                continue
            if not me.shape_keys:
                ob.shape_key_add(name="Basis", from_mix=False)
            if me.shape_keys.key_blocks.get(name):
                continue
            k = ob.shape_key_add(name=name, from_mix=False)
            for i, d in mapping.items():
                k.data[i].co = Vector(self.v[i]) + Vector(d)
        return ob


def build_character_mesh(detail=1.0, lod=0):
    """detail scales segment counts; lod 1/2 use progressively fewer rings."""
    seg = max(5, int(round((20 if lod == 0 else 14 if lod == 1 else 9) * detail)))
    lat = 22 if lod == 0 else 16 if lod == 1 else 11
    lon = 30 if lod == 0 else 20 if lod == 1 else 13
    B = MeshBuilder(seg=seg, detail=detail)

    skin = MAT_INDEX["M_Skin"]
    suit = MAT_INDEX["M_Suit"]
    armor = MAT_INDEX["M_Armor"]
    accent = MAT_INDEX["M_Accent"]
    cyber = MAT_INDEX["M_Cyber"]
    eye = MAT_INDEX["M_Eye"]
    hair = MAT_INDEX["M_Hair"]
    prop = MAT_INDEX["M_Prop"]

    def face_mask(pos, center, radius, scale=1.0):
        d = Vector(pos) - Vector(center)
        f = max(0.0, 1.0 - d.length / radius)
        return f ** 2 * scale

    # ---- torso: pelvis, abdomen, chest. -------------------------------------
    torso_pts = [(0, 0, 0.90), (0, 0, 0.97), (0, 0, 1.05), (0, 0, 1.14),
                 (0, 0, 1.22), (0, 0, 1.31), (0, 0, 1.40), (0, 0, 1.47)]
    torso_r = [(0.150, 0.105), (0.166, 0.112), (0.145, 0.100), (0.132, 0.092),
               (0.144, 0.098), (0.176, 0.112), (0.190, 0.116), (0.150, 0.096)]
    torso_bones = [(0, 0.20, "pelvis"), (0.12, 0.40, "spine_01"),
                   (0.32, 0.62, "spine_02"), (0.55, 1.0, "chest")]
    B.tube(torso_pts, torso_r, suit, torso_bones)

    # chest armour plates (rigid to chest)
    for s, sg in (("L", 1), ("R", -1)):
        B.box((sg * 0.095, -0.108, 1.335), (0.145, 0.045, 0.175), armor,
              {"chest": 1.0})
        B.box((sg * 0.070, -0.115, 1.420), (0.100, 0.035, 0.035), accent,
              {"chest": 1.0})
        B.box((sg * 0.160, 0.0, 1.438), (0.100, 0.155, 0.052), armor,
              {"clavicle_" + s: 0.7, "chest": 0.3})
        # shoulder pauldron
        B.ellipsoid((sg * 0.208, 0.0, 1.435), (0.075, 0.085, 0.060), armor,
                    {"clavicle_" + s: 0.85, "upperarm_" + s: 0.15},
                    nlat=max(6, lat // 2), nlon=max(8, lon // 2))
    B.box((0, -0.106, 1.455), (0.060, 0.030, 0.070), accent, {"chest": 1.0})
    # belt / hip armour
    B.tube([(0, 0, 0.965), (0, 0, 0.995)], [(0.174, 0.120), (0.168, 0.114)],
           armor, [(0, 1, "pelvis")])
    B.box((0, -0.115, 0.982), (0.090, 0.030, 0.045), accent, {"pelvis": 1.0})

    # ---- head and face ------------------------------------------------------
    def head_shape(i, j, t, p):
        d = {}
        cx, cy, cz = p
        for s, sg in (("L", 1), ("R", -1)):
            ecc = face_mask(p, (sg * 0.047, -0.100, 1.716), 0.052)
            brow = face_mask(p, (sg * 0.047, -0.102, 1.722), 0.045)
            cheek = face_mask(p, (sg * 0.070, -0.082, 1.660), 0.055)
            eye = face_mask(p, (sg * 0.046, -0.096, 1.692), 0.035)
            mouth = face_mask(p, (0, -0.103, 1.618), 0.045)
            if brow:
                d["brow_up_" + s] = (0, 0, 0.014 * brow)
                d["brow_down_" + s] = (0, 0, -0.011 * brow)
            if cheek:
                d["cheek_" + s] = (0, -0.006 * cheek, 0.004 * cheek)
            if eye:
                d["squint_" + s] = (0, 0.003 * eye, -0.005 * eye)
            if mouth:
                d["smile"] = (sg * 0.010 * mouth, 0, 0.004 * mouth)
                d["frown"] = (-sg * 0.007 * mouth, 0, -0.004 * mouth)
                d["wide"] = (sg * 0.011 * mouth, 0, 0)
                d["pucker"] = (-p[0] * 0.22 * mouth, -0.010 * mouth, 0)
                d["funnel"] = (-p[0] * 0.14 * mouth, -0.013 * mouth, 0)
        jaw = face_mask(p, (0, -0.085, 1.605), 0.070)
        if jaw:
            d["jaw_open"] = (0, 0, -0.026 * jaw)
        return d

    B.ellipsoid((0, -0.004, 1.690), (0.108, 0.104, 0.114), skin,
                {"head": 1.0}, nlat=lat, nlon=lon, shape_fn=head_shape,
                front_bias=-0.012)
    # jaw / chin shell
    B.ellipsoid((0, -0.028, 1.622), (0.082, 0.078, 0.041), skin,
                {"head": 0.55, "jaw": 0.45}, nlat=max(8, lat // 2),
                nlon=max(10, lon // 2))
    # nose
    B.tube([(0, -0.098, 1.700), (0, -0.123, 1.676), (0, -0.114, 1.664)],
           [(0.012, 0.014), (0.014, 0.020), (0.016, 0.012)], skin,
           [(0, 1, "head")], nseg=8)
    # ears
    for s, sg in (("L", 1), ("R", -1)):
        B.ellipsoid((sg * 0.108, 0.0, 1.684), (0.014, 0.024, 0.038), skin,
                    {"head": 1.0}, nlat=6, nlon=10)
        B.box((sg * 0.115, -0.004, 1.682), (0.014, 0.016, 0.032), accent,
              {"head": 1.0})
    # eyebrows (dark strips)
    for s, sg in (("L", 1), ("R", -1)):
        B.box((sg * 0.047, -0.107, 1.723), (0.052, 0.010, 0.009), hair,
              {"head": 1.0},
              shape_fn=lambda i, p, s=s: {"brow_up_" + s: (0, 0, 0.014),
                                          "brow_down_" + s: (0, 0, -0.011)})
    # eyes (sclera + iris disc) and lids
    for s, sg in (("L", 1), ("R", -1)):
        ec = J["eye_" + s]
        B.ellipsoid((ec[0], ec[1] + 0.006, ec[2]), (0.020, 0.012, 0.011), eye,
                    {"eye_" + s: 1.0}, nlat=8, nlon=14)
        B.ellipsoid((ec[0], ec[1] - 0.004, ec[2]), (0.009, 0.003, 0.008),
                    prop, {"eye_" + s: 1.0}, nlat=6, nlon=12)
        B.ellipsoid((ec[0], ec[1] - 0.007, ec[2]), (0.004, 0.002, 0.004),
                    hair, {"eye_" + s: 1.0}, nlat=5, nlon=8)
        # upper / lower lid shells
        for side, zoff in (("up", 0.006), ("lo", -0.006)):
            def lid_shape(i, j, t, p, s=s):
                d = {}
                if side == "up":
                    d["blink_" + s] = (0, 0, -0.012)
                    d["squint_" + s] = (0, 0, -0.005)
                else:
                    d["blink_" + s] = (0, 0, 0.009)
                return d
            B.ellipsoid((ec[0], ec[1] - 0.010, ec[2] + zoff),
                        (0.021, 0.006, 0.007), skin,
                        {"eyelid_" + side + "_" + s: 1.0},
                        nlat=6, nlon=12, shape_fn=lid_shape)
    # mouth cavity (inset, never a hole), lips, teeth, tongue
    B.ellipsoid((0, -0.108, 1.615), (0.021, 0.005, 0.007), MAT_INDEX["M_Hair"],
                {"head": 1.0}, nlat=6, nlon=12)
    def lip_shape(i, j, t, p):
        d = {}
        if p[2] > 1.617:
            d["lip_closure"] = (0, 0, -0.006)
            d["vis_MBP"] = (0, 0, -0.004)
            d["smile"] = (0.006 * (1 if p[0] > 0 else -1), 0, 0.002)
            d["frown"] = (-0.006 * (1 if p[0] > 0 else -1), 0, -0.002)
        else:
            d["jaw_open"] = (0, 0, -0.010)
            d["vis_open"] = (0, 0, -0.014)
            d["vis_wide"] = (0.008 * (1 if p[0] > 0 else -1), 0, -0.008)
            d["vis_round"] = (-p[0] * 0.35, 0, -0.010)
            d["vis_FV"] = (0, 0, -0.003)
            d["lip_closure"] = (0, 0, 0.005)
        d["vis_consonant"] = (0, 0, 0.004 if p[2] < 1.617 else -0.004)
        return d
    for lip_z in (1.624, 1.610):
        B.tube([(-0.031, -0.105, lip_z), (0, -0.110, lip_z),
                (0.031, -0.105, lip_z)],
               [(0.006, 0.005), (0.007, 0.005), (0.006, 0.005)],
               skin, [(0, 1, "lip_upper" if lip_z > 1.617 else "lip_lower")],
               nseg=6, shape_fn=lambda i, j, u, p, lz=lip_z: lip_shape(i, j, u, p))
    for z in (1.621, 1.614):
        B.box((0, -0.108, z), (0.046, 0.006, 0.005), MAT_INDEX["M_Skin"],
              {"head" if z > 1.618 else "jaw": 1.0})
    B.ellipsoid((0, -0.100, 1.606), (0.013, 0.008, 0.004), MAT_INDEX["M_Skin"],
                {"tongue": 1.0}, nlat=6, nlon=10,
                shape_fn=lambda i, j, t, p: {"tongue_out": (0, -0.014, 0),
                                             "vis_tongue_teeth": (0, -0.008, 0)})

    # hair cap + a short secondary-motion strand/cable
    B.ellipsoid((0, 0.006, 1.742), (0.116, 0.110, 0.078), hair,
                {"head": 1.0}, nlat=max(9, lat // 2), nlon=max(14, lon // 2))
    for k in range(7):
        x = -0.092 + k * 0.031
        B.tube([(x, -0.072, 1.782), (x * 1.04, -0.100, 1.758),
                (x * 1.08, -0.108, 1.742 - 0.004 * (k % 3))],
               [0.006, 0.005, 0.002], hair, [(0, 1, "head")], nseg=5)
    B.box((0.0, 0.108, 1.710), (0.150, 0.020, 0.035), armor, {"head": 1.0})
    B.box((0.108, 0.0, 1.700), (0.014, 0.040, 0.045), accent, {"head": 1.0})
    hair_pts = [(0.085, 0.030, 1.760), (0.120, 0.065, 1.700),
                (0.135, 0.085, 1.620), (0.128, 0.090, 1.548)]
    B.tube(hair_pts, [0.014, 0.013, 0.010, 0.004], hair,
           [(0, 0.35, "head"), (0.40, 1, "hair_tip")], nseg=6)
    # neck
    B.tube([(0, 0, 1.475), (0, -0.005, 1.530), (0, -0.005, 1.585)],
           [(0.056, 0.052), (0.050, 0.046), (0.052, 0.048)], skin,
           [(0, 0.4, "chest"), (0.5, 1, "neck")])

    # ---- arms ---------------------------------------------------------------
    for s, sg in (("L", 1), ("R", -1)):
        sh = J["upperarm_" + s]; el = J["elbow_" + s]
        wr = J["wrist_" + s]; pa = J["palm_" + s]
        pts = [sh, tuple((Vector(sh) + Vector(el)) * 0.5), el,
               tuple((Vector(el) + Vector(wr)) * 0.5), wr]
        rad = [(0.064, 0.060), (0.058, 0.055), (0.050, 0.048),
               (0.043, 0.041), (0.037, 0.036)]
        mat_arm = skin if s == "L" else cyber
        B.tube(pts, rad, mat_arm,
               [(0, 0.44, "upperarm_" + s), (0.56, 1, "forearm_" + s)])
        # forearm bracer / cyber plates
        B.tube([tuple(Vector(el).lerp(Vector(wr), t)) for t in (0.15, 0.45)],
               [(0.056, 0.053), (0.049, 0.046)], armor if s == "L" else cyber,
               [(0, 1, "forearm_" + s)])
        B.box((sg * 0.385, -0.030, 1.075), (0.040, 0.014, 0.085), accent,
              {"forearm_" + s: 1.0})
        # elbow joint pad
        B.ellipsoid(el, (0.052, 0.050, 0.050), armor,
                    {"upperarm_" + s: 0.5, "forearm_" + s: 0.5},
                    nlat=6, nlon=10)
        # hand palm
        B.tube([wr, pa], [(0.038, 0.022), (0.045, 0.019)], skin,
               [(0, 0.3, "forearm_" + s), (0.6, 1, "hand_" + s)], nseg=8)
        for f in FINGERS:
            bx, by, bz = FINGER_BASE[f]
            n = 3 if f != "thumb" else 2
            L = FINGER_LEN[f]
            prev = "hand_" + s
            for k in range(n):
                h = (sg * bx, by - (k / n) * 0.020, bz - (k / n) * L)
                t = (sg * bx, by - ((k + 1) / n) * 0.020, bz - ((k + 1) / n) * L)
                nm = "%s_%02d_%s" % (f, k + 1, s)
                B.tube([h, t], [(0.009 if lod < 2 else 0.011, 0.009),
                                (0.008 if lod < 2 else 0.010, 0.008)],
                       skin, [(0, 1, nm)], nseg=6 if lod == 0 else 5, cap=True)
                prev = nm
        # wrist emitter on the organic (left) wrist
        if s == "L":
            B.box((sg * 0.457, -0.058, 0.926), (0.060, 0.052, 0.070), prop,
                  {"emitter_L": 0.8, "hand_L": 0.2})
            B.box((sg * 0.457, -0.090, 0.926), (0.026, 0.014, 0.026), accent,
                  {"emitter_L": 1.0})
            # removable power cell docked at the emitter
            B.tube([(sg * 0.457, -0.050, 0.900), (sg * 0.457, -0.050, 0.865)],
                   [(0.017, 0.017), (0.017, 0.017)], prop,
                   [(0, 1, "cell")], nseg=8)
        else:
            # retractable forearm blade on the cybernetic (right) forearm
            B.box((sg * 0.348, -0.055, 1.105), (0.070, 0.028, 0.135), cyber,
                  {"blade_R": 1.0})
            B.tube([(sg * 0.350, -0.075, 1.160), (sg * 0.350, -0.075, 0.960)],
                   [(0.012, 0.005), (0.003, 0.002)], prop,
                   [(0, 1, "blade_R")], nseg=4,
                   shape_fn=lambda i, j, u, p: {"blade_extend": (0, -0.05 * (1 - u), -0.14 * (1 - u))})

    # ---- legs ---------------------------------------------------------------
    for s, sg in (("L", 1), ("R", -1)):
        hp = J["thigh_" + s]; kn = J["knee_" + s]
        an = J["ankle_" + s]; ba = J["ball_" + s]
        B.tube([hp, tuple(Vector(hp).lerp(Vector(kn), 0.5)), kn,
                tuple(Vector(kn).lerp(Vector(an), 0.5)), an],
               [(0.092, 0.090), (0.082, 0.080), (0.068, 0.066),
                (0.058, 0.056), (0.046, 0.045)], suit,
               [(0, 0.44, "thigh_" + s), (0.56, 1, "shin_" + s)])
        B.ellipsoid(kn, (0.070, 0.068, 0.062), armor,
                    {"thigh_" + s: 0.5, "shin_" + s: 0.5},
                    nlat=6, nlon=10)
        B.box((sg * 0.110, -0.062, 0.545), (0.040, 0.012, 0.065), accent,
              {"shin_" + s: 1.0})
        # foot + toe
        B.tube([an, ba, J["toe_" + s]],
               [(0.050, 0.060), (0.052, 0.045), (0.042, 0.030)], armor,
               [(0, 0.5, "foot_" + s), (0.65, 1, "toe_" + s)], nseg=8)
        B.box((sg * 0.116, -0.130, 0.024), (0.080, 0.130, 0.020), suit,
              {"foot_" + s: 1.0})
        # thigh armour panel
        B.box((sg * 0.105, -0.072, 0.755), (0.100, 0.030, 0.150), armor,
              {"thigh_" + s: 1.0})

    # ---- deployable beacon / drone -----------------------------------------
    B.ellipsoid((0, 0, 0.02), (0.050, 0.050, 0.028), prop,
                {"beacon": 1.0}, nlat=6, nlon=10)
    for a in range(4):
        th = a * math.pi / 2
        B.box((0.052 * math.cos(th), 0.052 * math.sin(th), 0.028),
              (0.030, 0.010, 0.006), accent, {"beacon": 1.0})
    return B


def build_armature(include_controls=False):
    import bpy
    arm_data = bpy.data.armatures.new("Operative_Skeleton")
    arm = bpy.data.objects.new("Operative_Rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name, h, t, parent, deform in bone_list():
        if t is None:
            t = (h[0], h[1] - 0.04, h[2] + 0.03)
        eb = arm_data.edit_bones.new(name)
        eb.head = h
        eb.tail = t
        if parent:
            eb.parent = arm_data.edit_bones[parent]
        eb.use_deform = deform
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    arm.show_in_front = True
    arm_data.display_type = "STICK"
    return arm


def build_control_rig(deform_arm):
    import bpy
    ctrl_data = bpy.data.armatures.new("Operative_Control_Skeleton")
    ctrl = bpy.data.objects.new("Operative_Controls", ctrl_data)
    bpy.context.scene.collection.objects.link(ctrl)
    bpy.context.view_layer.objects.active = ctrl
    bpy.ops.object.mode_set(mode="EDIT")
    C = [
        ("CTRL_global", (0, 0, 0), (0, 0, 0.14), None),
        ("CTRL_pelvis", (0, 0, 0.94), (0, 0, 1.06), "CTRL_global"),
        ("CTRL_chest", (0, 0, 1.35), (0, 0, 1.49), "CTRL_pelvis"),
        ("CTRL_head", (0, 0.16, 1.61), (0, 0.16, 1.76), "CTRL_chest"),
        ("CTRL_look", (0, -0.30, 1.70), (0, -0.42, 1.70), "CTRL_head"),
        ("CTRL_ik_hand_L", (0.52, -0.10, 0.92), (0.60, -0.10, 0.92), "CTRL_global"),
        ("CTRL_ik_hand_R", (-0.52, -0.10, 0.92), (-0.60, -0.10, 0.92), "CTRL_global"),
        ("CTRL_pole_elbow_L", (0.55, -0.35, 1.20), (0.55, -0.42, 1.20), "CTRL_global"),
        ("CTRL_pole_elbow_R", (-0.55, -0.35, 1.20), (-0.55, -0.42, 1.20), "CTRL_global"),
        ("CTRL_ik_foot_L", (0.12, -0.10, 0.09), (0.12, -0.10, 0.20), "CTRL_global"),
        ("CTRL_ik_foot_R", (-0.12, -0.10, 0.09), (-0.12, -0.10, 0.20), "CTRL_global"),
        ("CTRL_pole_knee_L", (0.12, -0.32, 0.50), (0.12, -0.40, 0.50), "CTRL_global"),
        ("CTRL_pole_knee_R", (-0.12, -0.32, 0.50), (-0.12, -0.40, 0.50), "CTRL_global"),
        ("CTRL_finger_L", (0.50, -0.06, 0.82), (0.50, -0.06, 0.74), "CTRL_ik_hand_L"),
        ("CTRL_finger_R", (-0.50, -0.06, 0.82), (-0.50, -0.06, 0.74), "CTRL_ik_hand_R"),
        ("CTRL_face", (0, -0.22, 1.70), (0, -0.30, 1.70), "CTRL_head"),
    ]
    for n, h, t, p in C:
        eb = ctrl_data.edit_bones.new(n)
        eb.head = h; eb.tail = t
        if p:
            eb.parent = ctrl_data.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    ctrl["ik_blend"] = 0.0
    ctrl["fk_blend"] = 0.0
    ctrl["face_blend"] = 0.0
    ctrl["description"] = (
        "Animator control rig. IK/FK/pole/face controls drive the export "
        "skeleton through constraints whose influence is set by ik_blend / "
        "fk_blend / face_blend custom properties. Run tools/bake_from_controls.py "
        "to bake a control pose into a named deform action.")
    ctrl.show_in_front = True
    ctrl_data.display_type = "OCTAHEDRAL"
    return ctrl


def connect_controls(deform_arm, ctrl):
    """Add constraints to the deform rig driven by the control rig."""
    import bpy
    def cib(pb, typ, target, sub, influence):
        c = pb.constraints.new(typ)
        c.target = ctrl
        c.subtarget = sub
        c.influence = influence
        return c
    root = deform_arm.pose.bones["root"]
    cib(root, "COPY_TRANSFORMS", None, "CTRL_global", 1.0)
    for bn, cn in (("pelvis", "CTRL_pelvis"), ("chest", "CTRL_chest"),
                   ("head", "CTRL_head")):
        cib(deform_arm.pose.bones[bn], "COPY_ROTATION", None, cn, 0.0)
    for s in ("L", "R"):
        for bn, cn in (("forearm_" + s, "CTRL_ik_hand_" + s),
                       ("shin_" + s, "CTRL_ik_foot_" + s)):
            c = deform_arm.pose.bones[bn].constraints.new("IK")
            c.target = ctrl
            c.subtarget = cn
            c.chain_count = 2
            c.influence = 0.0
            c.pole_target = ctrl
            c.pole_subtarget = "CTRL_pole_elbow_" + s if "forearm" in bn else "CTRL_pole_knee_" + s
            c.pole_angle = math.radians(-90 if s == "L" else 90)
    deform_arm["control_rig"] = ctrl.name


def make_textures(outdir):
    """Generate editable procedural image textures (PNG) with Blender image API."""
    import bpy
    import random
    os.makedirs(outdir, exist_ok=True)
    random.seed(8731)
    specs = [
        ("skin_base", (0.74, 0.54, 0.46), 0.012, "flat"),
        ("suit_base", (0.055, 0.085, 0.100), 0.035, "weave"),
        ("armor_base", (0.16, 0.19, 0.22), 0.06, "panel"),
        ("cyber_base", (0.10, 0.14, 0.17), 0.05, "panel"),
        ("accent_base", (0.95, 0.29, 0.12), 0.03, "flat"),
        ("eye_base", (0.88, 0.90, 0.86), 0.01, "flat"),
        ("hair_base", (0.035, 0.055, 0.075), 0.02, "strand"),
        ("prop_base", (0.10, 0.32, 0.40), 0.05, "panel"),
        ("normal_fine", (0.50, 0.50, 1.0), 0.02, "fine"),
    ]
    made = {}
    N = 512
    for name, base, var, kind in specs:
        im = bpy.data.images.new(name, width=N, height=N, alpha=True)
        px = [0.0] * (N * N * 4)
        for y in range(N):
            for x in range(N):
                if kind == "weave":
                    n = 0.55 if ((x // 4 + y // 4) % 2 == 0) else 0.45
                elif kind == "panel":
                    n = 0.5 + (0.12 if x % 64 < 2 or y % 64 < 2 else 0.0)
                elif kind == "iris":
                    r = math.hypot(x - N / 2, y - N / 2) / (N / 2)
                    n = 0.6 + 0.35 * math.cos(r * 42) * (1 - r)
                elif kind == "strand":
                    n = 0.5 + 0.18 * math.sin(x * 0.35)
                else:
                    n = 0.5 + 0.5 * math.sin(x * 0.11) * math.sin(y * 0.13)
                jitter = (random.random() - 0.5) * var
                k = (y * N + x) * 4
                for c in range(3):
                    px[k + c] = max(0.0, min(1.0, base[c] * (0.85 + 0.3 * n) + jitter))
                px[k + 3] = 1.0
        im.pixels[:] = px
        im.filepath_raw = os.path.join(outdir, name + ".png")
        im.file_format = "PNG"
        im.save()
        made[name] = im
    return made


def make_materials(images):
    import bpy
    mats = {}
    cfg = {
        "M_Skin": ("skin_base", 0.62, 0.0, 0.0),
        "M_Suit": ("suit_base", 0.72, 0.05, 0.0),
        "M_Armor": ("armor_base", 0.38, 0.85, 0.0),
        "M_Accent": ("accent_base", 0.35, 0.20, 1.8),
        "M_Cyber": ("cyber_base", 0.30, 0.92, 0.0),
        "M_Eye": ("eye_base", 0.20, 0.10, 0.3),
        "M_Hair": ("hair_base", 0.55, 0.05, 0.0),
        "M_Prop": ("prop_base", 0.30, 0.55, 1.2),
    }
    for nm in MAT_NAMES:
        img, rough, metal, emit = cfg[nm]
        m = bpy.data.materials.new(nm)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = images[img]
        tex.location = (-400, 200)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if emit:
            bsdf.inputs["Emission Color"].default_value = ((1.0, 0.34, 0.10, 1)
                                                            if nm == "M_Accent"
                                                            else (0.10, 0.80, 1.0, 1))
            bsdf.inputs["Emission Strength"].default_value = emit
        m.diffuse_color = (0.4, 0.5, 0.6, 1)
        mats[nm] = m
    # team accent variant B (same mesh/rig, different accent material colour)
    alt = bpy.data.materials.new("M_Accent_TeamB")
    alt.use_nodes = True
    b = alt.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.10, 0.62, 0.95, 1)
    b.inputs["Emission Color"].default_value = (0.10, 0.62, 0.95, 1)
    b.inputs["Emission Strength"].default_value = 1.6
    mats["M_Accent_TeamB"] = alt
    return mats
